#!/usr/bin/env python3
"""KULIPA Studio — a quiet, local writing room for your static journal.

    python studio.py             # http://127.0.0.1:8788  and opens the browser
    python studio.py --no-open   # do not launch a browser
    python studio.py --port 9000

The server only listens on the loopback interface. It edits the Markdown files
in ./content, previews your changes in real time, and (only when you press the
publish button) commits and pushes the repository to GitHub.
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import re
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
from urllib.parse import parse_qs, unquote, urlparse

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from build import BuildError, build_site  # noqa: E402
from kulipa.content_store import (  # noqa: E402
    AXES, AXIS_META, COLUMN_LABELS, ContentError, Post, create_post, delete_post,
    load_posts, load_site, published_posts, save_post, save_site, update_post,
    validate_for_publish,
)
from kulipa.markdown import reading_minutes, render_markdown  # noqa: E402
from kulipa.renderer import render_article  # noqa: E402
import publish as publishing  # noqa: E402
from publish import PublishError  # noqa: E402

MAX_BODY = 1_500_000
STUDIO_UI = ROOT / "studio_ui"
HOST = "127.0.0.1"


class StudioError(Exception):
    def __init__(self, message: str, status: int = 400, *, code: str = "bad_request") -> None:
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code


def _post_json(post: Post) -> Dict[str, Any]:
    return {
        "title": post.title, "slug": post.slug, "column": post.column, "axis": post.axis,
        "date": post.date, "updated": post.updated, "tags": list(post.tags),
        "summary": post.summary, "takeaway": post.takeaway, "status": post.status,
        "featured": post.featured, "sample": post.sample, "body": post.body,
        "excerpt": post.excerpt, "minutes": post.minutes, "url": post.href,
        "plain": post.plain, "is_intj": post.is_intj,
    }


def _post_summary(post: Post) -> Dict[str, Any]:
    data = _post_json(post)
    data.pop("body", None)
    data.pop("plain", None)
    return data


class Studio:
    """In-process application object. Keeps unit tests and the HTTP layer simple."""

    def __init__(self, root: Path = ROOT, *, allow_local_remote: bool = False) -> None:
        self.root = Path(root).resolve()
        self.allow_local_remote = allow_local_remote
        self._lock = threading.RLock()
        self._preview_assets: Dict[str, Tuple[float, bytes, str]] = {}
        self._last_activity = time.monotonic()

    def _posts(self):
        return load_posts(self.root)

    def state(self) -> Dict[str, Any]:
        with self._lock:
            try:
                posts = self._posts()
                site = load_site(self.root)
            except ContentError as exc:
                raise StudioError(str(exc), 409, code="content_error") from exc
            published = [p for p in posts if p.status == "published"]
            try:
                git = publishing.git_status(self.root)
            except PublishError as exc:
                git = {"is_repo": False, "error": str(exc), "git_available": False}
            return {
                "site": site,
                "posts": [_post_summary(p) for p in posts],
                "stats": {
                    "total": len(posts), "published": len(published), "drafts": len(posts) - len(published),
                    "notes": len([p for p in published if p.column == "notes"]),
                    "intj": len([p for p in published if p.column == "intj"]),
                    "samples": len([p for p in posts if p.sample]),
                    "axes": {a: len([p for p in published if p.column == "intj" and p.axis == a]) for a in AXES},
                },
                "meta": {"columns": COLUMN_LABELS, "axes": AXIS_META},
                "git": git,
                "studio": {"version": "1.0.0", "root": str(self.root), "now": time.strftime("%Y-%m-%d %H:%M")},
            }

    def get_post(self, slug: str) -> Dict[str, Any]:
        with self._lock:
            for post in self._posts():
                if post.slug == slug:
                    return _post_json(post)
            raise StudioError("找不到这篇文章，可能已经被删除。", 404, code="not_found")

    def create(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            try:
                post = create_post(payload, self.root)
            except ContentError as exc:
                raise StudioError(str(exc), 422, code="invalid_post") from exc
            return _post_json(post)

    def update(self, slug: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            try:
                old = next((p for p in self._posts() if p.slug == slug), None)
                if old is None:
                    raise StudioError("找不到这篇文章，可能已经被删除。", 404, code="not_found")
                candidate = dict(payload)
                # Editing a starter sample by hand makes it the author's own record.
                # Merely opening or toggling a setting does not remove the badge.
                if old.sample and "sample" not in candidate:
                    changed = any(
                        key not in ("status", "updated") and key in candidate and candidate[key] != getattr(old, key)
                        for key in candidate
                    )
                    if changed and candidate.get("status", old.status) == "published":
                        candidate["sample"] = False
                post = update_post(slug, candidate, self.root)
            except ContentError as exc:
                # update_post writes only after validation, so a failure changes nothing.
                raise StudioError(str(exc), 422, code="invalid_post") from exc
            return _post_json(post)

    def delete(self, slug: str) -> None:
        with self._lock:
            try:
                delete_post(slug, self.root)
            except ContentError as exc:
                raise StudioError(str(exc), 404, code="not_found") from exc

    def preview(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        body = str(payload.get("body", "") or "")
        if len(body) > 120_000:
            raise StudioError("正文太长了，先分篇来写吧。", 422)
        return {
            "html": render_markdown(body),
            "minutes": reading_minutes(body),
            "characters": len(re.sub(r"\s+", "", body)),
        }

    def article_preview(self, slug: str) -> Dict[str, Any]:
        with self._lock:
            posts = self._posts()
            post = next((p for p in posts if p.slug == slug), None)
            if not post:
                raise StudioError("这篇文章还没有保存，暂时无法打开整页预览。", 404, code="not_found")
            try:
                site = load_site(self.root)
            except ContentError as exc:
                raise StudioError(str(exc), 409, code="content_error") from exc
            return {"html": render_article(post, site, posts, preview=True), "slug": post.slug, "status": post.status}

    def save_site(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            try:
                updated = save_site(payload, self.root)
            except ContentError as exc:
                raise StudioError(str(exc), 422, code="invalid_site") from exc
            return {"site": updated}

    def build(self) -> Dict[str, Any]:
        with self._lock:
            try:
                result = build_site(self.root)
            except (BuildError, ContentError) as exc:
                raise StudioError(str(exc), 422, code="build_error") from exc
            return {"pages": len(result.pages), "posts": result.posts, "drafts": result.drafts, "output": str(result.output), "generatedAt": result.generated_at}

    def git_status(self) -> Dict[str, Any]:
        with self._lock:
            try:
                return publishing.git_status(self.root)
            except PublishError as exc:
                raise StudioError(str(exc), 409, code="git_error") from exc

    def git_connect(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            try:
                return publishing.connect_repository(
                    self.root, str(payload.get("remote", "")), str(payload.get("branch", "main") or "main"),
                    str(payload.get("name", "") or ""), str(payload.get("email", "") or ""),
                    allow_local=self.allow_local_remote,
                )
            except PublishError as exc:
                raise StudioError(str(exc), 422, code="git_error") from exc

    def git_publish(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            try:
                return publishing.publish_changes(
                    self.root, str(payload.get("message", "") or ""),
                    str(payload.get("name", "") or ""), str(payload.get("email", "") or ""),
                )
            except PublishError as exc:
                raise StudioError(str(exc), 422, code="publish_error") from exc

    # --- Preview assets: served from the live project (never from docs) ----
    def preview_asset(self, relative: str) -> Optional[Tuple[bytes, str]]:
        relative = unquote(relative).replace("\\", "/")
        if relative.startswith("assets/") or relative in ("feed.xml",):
            allowed = re.match(r"^assets/(css|fonts|img|js)/[A-Za-z0-9._/-]+$", relative) or relative == "feed.xml"
            if not allowed or ".." in relative or relative.startswith("/"):
                return None
            path = (self.root / relative).resolve()
            try:
                path.relative_to((self.root / "assets").resolve())
            except ValueError:
                return None
            if not path.is_file():
                return None
            mime = {
                ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                ".svg": "image/svg+xml", ".webp": "image/webp", ".png": "image/png",
                ".woff2": "font/woff2", ".xml": "application/rss+xml; charset=utf-8",
            }.get(path.suffix.lower()) or mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            return path.read_bytes(), mime
        return None


class StudioHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, handler, studio: Studio):
        self.studio = studio
        super().__init__(address, handler)


class Handler(BaseHTTPRequestHandler):
    server_version = "KulipaStudio/1.0"
    protocol_version = "HTTP/1.1"

    @property
    def studio(self) -> Studio:
        return self.server.studio  # type: ignore[attr-defined]

    def log_message(self, fmt: str, *args: Any) -> None:  # quieter terminal
        if getattr(self.server, "verbose", False):
            sys.stderr.write("[studio] %s\n" % (fmt % args))

    def _send(self, status: int, body: bytes, content_type: str, *, cache: str = "no-store") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        if content_type.startswith("text/html"):
            self.send_header("Content-Security-Policy", "frame-ancestors 'self'; base-uri 'none'; form-action 'self'")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status: int, data: Any) -> None:
        self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _error(self, status: int, message: str, code: str = "error") -> None:
        self._json(status, {"ok": False, "error": {"code": code, "message": message}})

    def _host_ok(self) -> bool:
        host = (self.headers.get("Host") or "").split(":")[0].lower()
        return host in ("127.0.0.1", "localhost", "[::1]", "::1")

    def _origin_ok(self) -> bool:
        """Reject cross-site browser writes (CSRF / DNS rebinding)."""
        origin = self.headers.get("Origin")
        if not origin:
            return True  # non-browser clients such as curl / tests
        parsed = urlparse(origin)
        return parsed.scheme in ("http", "https") and parsed.hostname in ("127.0.0.1", "localhost") and (parsed.port or 80) == self.server.server_port

    def _read_json(self) -> Dict[str, Any]:
        content_type = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if content_type != "application/json":
            raise StudioError("请求需要使用 application/json。", 415, code="unsupported_media_type")
        length_header = self.headers.get("Content-Length")
        try:
            length = int(length_header or "0")
        except ValueError as exc:
            raise StudioError("无效的请求长度。", 400) from exc
        if length < 0 or length > MAX_BODY:
            raise StudioError("这次提交的内容太大了，请缩短后再试。", 413, code="too_large")
        raw = self.rfile.read(length) if length else b"{}"
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise StudioError("无法解析提交的内容，请刷新后再试。", 400, code="invalid_json") from exc
        if not isinstance(data, dict):
            raise StudioError("提交的内容格式不正确。", 400, code="invalid_json")
        return data

    def _dispatch(self, method: str) -> None:
        if not self._host_ok():
            self._error(403, "写作台只接受本机访问。", "forbidden_host")
            return
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            if path.startswith("/api/"):
                if method in ("POST", "PUT", "DELETE", "PATCH") and not self._origin_ok():
                    self._error(403, "已拒绝来自其他网页的写入请求。", "forbidden_origin")
                    return
                self._api(method, path, self._read_json() if method in ("POST", "PUT", "PATCH") else {})
                return
            if method not in ("GET", "HEAD"):
                self._error(405, "不支持这个请求。", "method_not_allowed")
                return
            self._static(path, parsed.query)
        except StudioError as exc:
            self._error(exc.status, exc.message, exc.code)
        except ContentError as exc:
            self._error(422, str(exc), "content_error")
        except PublishError as exc:
            self._error(422, str(exc), "git_error")
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return
        except Exception as exc:  # keep server alive, do not leak internals
            sys.stderr.write(f"[studio] unexpected error: {type(exc).__name__}: {exc}\n")
            try:
                self._error(500, "写作台遇到一个意外问题，内容没有被修改。请重试或查看终端信息。", "internal_error")
            except OSError:
                pass

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_HEAD(self) -> None:
        self._dispatch("HEAD")

    def do_POST(self) -> None:
        self._dispatch("POST")

    def do_PUT(self) -> None:
        self._dispatch("PUT")

    def do_PATCH(self) -> None:
        self._dispatch("PATCH")

    def do_DELETE(self) -> None:
        self._dispatch("DELETE")

    # ---------- API routing ----------
    def _api(self, method: str, path: str, payload: Dict[str, Any]) -> None:
        studio = self.studio
        if method == "GET" and path == "/api/state":
            self._json(200, {"ok": True, "data": studio.state()})
            return
        if method == "POST" and path == "/api/posts":
            self._json(201, {"ok": True, "data": studio.create(payload)})
            return
        if method == "POST" and path == "/api/preview":
            self._json(200, {"ok": True, "data": studio.preview(payload)})
            return
        if method == "PUT" and path == "/api/site":
            self._json(200, {"ok": True, "data": studio.save_site(payload)})
            return
        if method == "POST" and path == "/api/build":
            self._json(200, {"ok": True, "data": studio.build()})
            return
        if method == "GET" and path == "/api/git/status":
            self._json(200, {"ok": True, "data": studio.git_status()})
            return
        if method == "POST" and path == "/api/git/connect":
            self._json(200, {"ok": True, "data": studio.git_connect(payload)})
            return
        if method == "POST" and path == "/api/git/publish":
            self._json(200, {"ok": True, "data": studio.git_publish(payload)})
            return
        m = re.match(r"^/api/posts/([a-z0-9][a-z0-9-]{1,78})$", path)
        if m:
            slug = m.group(1)
            if method == "GET":
                self._json(200, {"ok": True, "data": studio.get_post(slug)})
                return
            if method == "PUT":
                self._json(200, {"ok": True, "data": studio.update(slug, payload)})
                return
            if method == "DELETE":
                studio.delete(slug)
                self._json(200, {"ok": True, "data": {"deleted": slug}})
                return
        m = re.match(r"^/api/preview/article/([a-z0-9][a-z0-9-]{1,78})$", path)
        if m and method == "GET":
            self._json(200, {"ok": True, "data": studio.article_preview(m.group(1))})
            return
        self._error(404, "没有这个接口。", "not_found")

    # ---------- Studio files & live preview pages ----------
    def _static(self, path: str, query: str) -> None:
        if path in ("/", "/studio", "/studio/", "/studio.html"):
            file = STUDIO_UI / "studio.html"
            if not file.is_file():
                raise StudioError("写作台界面文件还没有准备好。", 404)
            self._send(200, file.read_bytes(), "text/html; charset=utf-8")
            return
        if path.startswith("/studio/"):
            relative = path[len("/studio/"):]
            if relative and re.match(r"^[A-Za-z0-9._-]+$", relative) and (STUDIO_UI / relative).is_file():
                mime = {".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml"}.get(Path(relative).suffix, "application/octet-stream")
                self._send(200, (STUDIO_UI / relative).read_bytes(), mime)
                return
        if path.startswith("/assets/"):
            asset = self.studio.preview_asset(path)
            if asset:
                self._send(200, asset[0], asset[1], cache="no-cache")
                return
        # Live preview routes mirror the final static URLs.
        if path in ("/index.html", "/notes.html", "/intj.html", "/about.html") or path in ("/preview", "/preview/"):
            with self.studio._lock:
                try:
                    result = self.studio.build()
                except (BuildError, ContentError) as exc:
                    raise StudioError(str(exc), 409, code="build_error") from exc
                self._send(200, (Path(result["output"]) / (path.lstrip("/") if path.endswith(".html") else "index.html")).read_bytes(), "text/html; charset=utf-8")
            return
        m = re.match(r"^/preview/([a-z0-9][a-z0-9-]{1,78})/?$", path)
        if m:
            self._send(200, self.studio.article_preview(m.group(1))["html"].encode("utf-8"), "text/html; charset=utf-8")
            return
        self._error(404, "页面不存在。", "not_found")


def make_server(port: int = 8788, host: str = HOST, root: Path = ROOT, *, allow_local_remote: bool = False, verbose: bool = False) -> StudioHTTPServer:
    if host not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("Studio 只监听本机地址。")
    studio = Studio(root, allow_local_remote=allow_local_remote)
    server = StudioHTTPServer((host, port), Handler, studio)
    server.verbose = verbose  # type: ignore[attr-defined]
    return server


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description="KULIPA 本地写作台：改字、预览，再一键发布到 GitHub。")
    parser.add_argument("--port", type=int, default=8788, help="本地端口（默认 8788）")
    parser.add_argument("--no-open", action="store_true", help="启动后不自动打开浏览器")
    parser.add_argument("--verbose", action="store_true", help="在终端显示每个请求")
    parser.add_argument("--check", action="store_true", help="只检查写作台能否启动，然后退出")
    args = parser.parse_args(argv)
    if not (1 <= args.port <= 65535):
        print("端口需要在 1–65535 之间。", file=sys.stderr)
        return 2
    try:
        server = make_server(args.port, verbose=args.verbose)
    except OSError as exc:
        print(f"写作台没有启动：端口 {args.port} 可能已经被占用。请换一个端口，例如：python studio.py --port {args.port + 1}", file=sys.stderr)
        return 1
    if args.check:
        server.server_close()
        print("写作台检查通过。")
        return 0
    url = f"http://{HOST}:{args.port}/"
    print("")
    print("  苦力怕.KULIPA · 本地写作台")
    print(f"  {url}")
    print("")
    print("  文字只保存在这台电脑的 content/ 文件夹里。")
    print("  只有按下「发布到 GitHub」才会提交并推送；关闭窗口或按 Ctrl+C 退出。")
    print("")
    if not args.no_open:
        threading.Timer(0.55, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已离开写作台。你的文字仍然安全地保存在 content/ 里。")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())