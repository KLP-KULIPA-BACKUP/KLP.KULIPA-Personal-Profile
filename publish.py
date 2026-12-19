"""Safe, small Git publishing helpers for KULIPA Studio.

Only the standard library is used. Publishing never force-pushes and never
stores a token: Git Credential Manager (or SSH) handles authentication.
"""
from __future__ import annotations

import os
import re
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlsplit

from build import BuildError, build_site
from kulipa.content_store import ContentError, load_site, save_site


class PublishError(Exception):
    """An error that can be shown to the writer in plain language."""


_GITHUB_HTTPS = re.compile(r"^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")
_GITHUB_SSH = re.compile(r"^(?:git@github\.com:|ssh://git@github\.com/)([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")
_BRANCH_BAD = re.compile(r"[\s~^:?*\[\\]|\.\.|^[-/]|/$|\.lock$|@\{")
_EMAIL = re.compile(r"^[^@\s<>]+@[^@\s<>]+\.[^@\s<>]+$")


def _env() -> Dict[str, str]:
    env = os.environ.copy()
    env.update({"GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never", "PYTHONIOENCODING": "utf-8"})
    return env


def _git(root: Path, args: List[str], *, timeout: int = 40, check: bool = False) -> subprocess.CompletedProcess:
    try:
        result = subprocess.run(
            ["git", *args], cwd=str(root), env=_env(), capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=timeout,
        )
    except FileNotFoundError as exc:
        raise PublishError("没有找到 Git。请先安装 Git for Windows，并重新打开终端。") from exc
    except subprocess.TimeoutExpired as exc:
        raise PublishError("Git 操作超时了。请检查网络或 GitHub 登录状态后再试。") from exc
    if check and result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip().splitlines()
        raise PublishError("Git 操作没有成功：" + (" / ".join(detail[-2:])[:280] or "未知错误"))
    return result


def parse_github_remote(remote: str) -> Optional[Tuple[str, str]]:
    """Return (owner, repo) for a GitHub URL; reject credentials in URLs."""
    remote = (remote or "").strip()
    if any(ch in remote for ch in "\r\n\t\x00") or len(remote) > 300:
        return None
    https = _GITHUB_HTTPS.match(remote)
    if https:
        if "@" in remote.split("github.com", 1)[0]:
            return None
        return https.group(1), https.group(2)
    ssh = _GITHUB_SSH.match(remote)
    if ssh:
        return ssh.group(1), ssh.group(2)
    return None


def validate_remote(remote: str, *, allow_local: bool = False) -> str:
    remote = (remote or "").strip()
    if allow_local and remote and not remote.startswith("-") and Path(remote).is_dir():
        return str(Path(remote).resolve())
    if parse_github_remote(remote) is None:
        raise PublishError("请填写 GitHub 仓库地址，例如 https://github.com/你的名字/仓库名.git（不要把令牌写进地址）。")
    return remote


def validate_branch(branch: str) -> str:
    branch = (branch or "main").strip()
    if not branch or len(branch) > 100 or _BRANCH_BAD.search(branch) or branch in ("HEAD", "@"):
        raise PublishError("分支名不合法。通常保留 main 即可。")
    return branch


def _remote_url(root: Path, remote: str = "origin") -> str:
    result = _git(root, ["remote", "get-url", remote])
    return result.stdout.strip() if result.returncode == 0 else ""


def _identity(root: Path) -> Tuple[str, str]:
    name = _git(root, ["config", "user.name"]).stdout.strip()
    email = _git(root, ["config", "user.email"]).stdout.strip()
    return name, email


def set_identity(root: Path, name: str, email: str) -> None:
    name = (name or "").strip()
    email = (email or "").strip()
    if not name or len(name) > 80 or any(ch in name for ch in "\r\n\t\x00"):
        raise PublishError("请填写一个简短的 Git 提交署名。")
    if not _EMAIL.match(email):
        raise PublishError("请填写有效的 Git 提交邮箱，例如你在 GitHub 验证过的邮箱。")
    _git(root, ["config", "--local", "user.name", name], check=True)
    _git(root, ["config", "--local", "user.email", email], check=True)


def pages_url_for(remote_url: str) -> str:
    parsed = parse_github_remote(remote_url)
    if not parsed:
        return ""
    owner, repo = parsed
    owner_l = owner.lower()
    repo_l = repo.lower()
    if repo_l == owner_l + ".github.io":
        return f"https://{owner_l}.github.io/"
    return f"https://{owner_l}.github.io/{repo}/"


def git_status(root: Path) -> Dict[str, Any]:
    root = Path(root)
    inside = _git(root, ["rev-parse", "--is-inside-work-tree"])
    is_repo = inside.returncode == 0 and inside.stdout.strip() == "true" and (root / ".git").exists()
    status: Dict[str, Any] = {
        "is_repo": is_repo, "branch": "", "remote_url": "", "remote_web": "", "pages_url": "",
        "owner_repo": "", "has_remote": False, "has_commits": False, "ahead": 0, "behind": 0,
        "upstream": "", "dirty": False, "changes": [], "needs_identity": True, "name": "", "email": "",
        "git_available": True,
    }
    if not is_repo:
        return status
    branch = _git(root, ["symbolic-ref", "--quiet", "--short", "HEAD"]).stdout.strip()
    if not branch:
        branch = _git(root, ["rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip()
    status["branch"] = "" if branch == "HEAD" else branch
    remote_url = _remote_url(root)
    status["remote_url"] = remote_url
    status["has_remote"] = bool(remote_url)
    parsed = parse_github_remote(remote_url)
    if parsed:
        status["owner_repo"] = f"{parsed[0]}/{parsed[1]}"
        status["remote_web"] = f"https://github.com/{parsed[0]}/{parsed[1]}"
        status["pages_url"] = pages_url_for(remote_url)
    count = _git(root, ["rev-list", "--count", "HEAD"])
    status["has_commits"] = count.returncode == 0 and count.stdout.strip().isdigit() and int(count.stdout.strip()) > 0
    status["has_commits"] = bool(status["has_commits"])
    upstream = _git(root, ["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"])
    if upstream.returncode == 0 and upstream.stdout.strip():
        status["upstream"] = upstream.stdout.strip()
        counts = _git(root, ["rev-list", "--left-right", "--count", "@{u}...HEAD"])
        parts = counts.stdout.split()
        if counts.returncode == 0 and len(parts) == 2 and all(part.isdigit() for part in parts):
            status["behind"], status["ahead"] = int(parts[0]), int(parts[1])
    elif status["has_commits"]:
        status["ahead"] = int(count.stdout.strip())
    porcelain = _git(root, ["status", "--porcelain=v1", "--untracked-files=all"])
    changes: List[Dict[str, str]] = []
    for line in porcelain.stdout.splitlines():
        if len(line) < 4:
            continue
        code, path = line[:2].strip(), line[3:].strip()
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        if path.startswith('"') and path.endswith('"'):
            path = path[1:-1]
        changes.append({"code": code, "path": path})
    status["changes"] = changes
    status["dirty"] = bool(changes)
    name, email = _identity(root)
    status["name"], status["email"] = name, email
    status["needs_identity"] = not (name and email)
    return status


def connect_repository(root: Path, remote: str, branch: str = "main", name: str = "", email: str = "", *, allow_local: bool = False) -> Dict[str, Any]:
    root = Path(root).resolve()
    remote = validate_remote(remote, allow_local=allow_local)
    branch = validate_branch(branch)
    if name or email:
        if not (name and email):
            raise PublishError("提交署名和邮箱需要一起填写。")
        set_identity(root, name, email)
    if not (root / ".git").exists():
        _git(root, ["init", "-b", branch], check=True)
        actual_branch = branch
    else:
        current = _git(root, ["symbolic-ref", "--quiet", "--short", "HEAD"]).stdout.strip()
        actual_branch = current or branch
        has_head = _git(root, ["rev-parse", "--verify", "HEAD"]).returncode == 0
        if not current and not has_head:
            # An empty repository initialised without -b: point HEAD to the wanted branch.
            _git(root, ["symbolic-ref", "HEAD", f"refs/heads/{actual_branch}"], check=True)
    if _remote_url(root):
        _git(root, ["remote", "set-url", "origin", remote], check=True)
    else:
        _git(root, ["remote", "add", "origin", remote], check=True)
    site = load_site(root)
    updates: Dict[str, Any] = {"branch": actual_branch}
    parsed = parse_github_remote(remote)
    if parsed:
        updates["repository"] = f"{parsed[0]}/{parsed[1]}"
        if not site.get("siteUrl"):
            updates["siteUrl"] = pages_url_for(remote)
    save_site(updates, root)
    return git_status(root)


def _friendly_git_error(detail: str) -> str:
    lower = detail.lower()
    if "authentication failed" in lower or "could not read username" in lower or "terminal prompts disabled" in lower or "permission denied (publickey)" in lower or "invalid username or token" in lower:
        return "GitHub 登录没有通过。请先在终端运行 gh auth login，或打开 Git Credential Manager 完成一次登录，然后回来重试。"
    if "repository not found" in lower or "does not appear to be a git repository" in lower:
        return "找不到远程仓库。请确认 GitHub 上已经创建了这个空仓库，并且地址和登录账号有推送权限。"
    if "non-fast-forward" in lower or "fetch first" in lower or "updates were rejected" in lower or ("rejected" in lower and "fetch" in lower) or "behind its remote counterpart" in lower:
        return "远程仓库里有你本地还没有的提交。为了不覆盖它，这次没有强制推送。请先在本地同步远程（例如 git pull --rebase），再回来发布。"
    if "src refspec" in lower or "has no upstream" in lower:
        return "推送分支失败，请确认分支名和远程仓库设置。"
    if "unable to access" in lower or "could not resolve host" in lower or "connection timed out" in lower or "failed to connect" in lower:
        return "连接不到 GitHub。请检查网络或代理后重试。"
    if "please tell me who you are" in lower or "empty ident" in lower:
        return "还没有设置 Git 提交署名。请填写署名和邮箱后再发布。"
    lines = [line.strip() for line in detail.splitlines() if line.strip()]
    return "Git 操作没有成功：" + (" / ".join(lines[-2:])[:280] if lines else "未知错误")


def publish_changes(root: Path, message: str = "", *, name: str = "", email: str = "", timeout: int = 120) -> Dict[str, Any]:
    root = Path(root).resolve()
    if not (root / ".git").exists():
        raise PublishError("还没有连接 GitHub 仓库。请先填写仓库地址并完成连接。")
    if _git(root, ["remote", "get-url", "origin"]).returncode != 0:
        raise PublishError("还没有设置 origin 远程仓库，请先完成连接。")
    if name or email:
        if not (name and email):
            raise PublishError("提交署名和邮箱需要一起填写。")
        set_identity(root, name, email)
    author_name, author_email = _identity(root)
    if not (author_name and author_email):
        raise PublishError("还没有设置 Git 提交署名。请填写署名和邮箱后再发布。")
    branch = _git(root, ["symbolic-ref", "--quiet", "--short", "HEAD"]).stdout.strip()
    if not branch:
        raise PublishError("当前仓库处于游离 HEAD 状态，请先切换到要发布的分支（通常是 main）。")
    try:
        built = build_site(root)
    except (BuildError, ContentError) as exc:
        raise PublishError(f"构建没有通过，尚未提交：{exc}") from exc

    _git(root, ["add", "-A", "--", "."], check=True)
    staged = _git(root, ["diff", "--cached", "--quiet"])
    committed = False
    commit_hash = ""
    commit_message = (message or "").strip()
    if len(commit_message) > 160 or any(ch in commit_message for ch in "\r\n\x00"):
        raise PublishError("提交说明请控制在一行、160 字以内。")
    if staged.returncode != 0:
        if len(commit_message) > 160 or any(ch in commit_message for ch in "\r\n\x00"):
            raise PublishError("提交说明请控制在一行、160 字以内。")
        if not commit_message:
            commit_message = "更新手记 · " + datetime.now().strftime("%Y-%m-%d %H:%M")
        result = _git(root, ["commit", "-m", commit_message], check=False)
        if result.returncode != 0:
            raise PublishError(_friendly_git_error((result.stderr or "") + "\n" + (result.stdout or "")))
        committed = True
        commit_hash = _git(root, ["rev-parse", "--short", "HEAD"]).stdout.strip()
    else:
        commit_hash = _git(root, ["rev-parse", "--short", "HEAD"]).stdout.strip() if _git(root, ["rev-parse", "--verify", "HEAD"]).returncode == 0 else ""

    # If there is no local commit at all and nothing staged, there is nothing to push.
    if not committed and not commit_hash:
        raise PublishError("还没有可以发布的改动。先写一点什么并保存吧。")
    push = _git(root, ["push", "--set-upstream", "origin", f"HEAD:refs/heads/{branch}"], timeout=timeout)
    if push.returncode != 0:
        detail = (push.stderr or "") + "\n" + (push.stdout or "")
        note = "本地提交已经保存，但推送到 GitHub 没有成功。" if committed else "推送到 GitHub 没有成功。"
        raise PublishError(note + _friendly_git_error(detail))
    remote_url = _remote_url(root)
    return {
        "committed": committed, "commit": commit_hash, "message": commit_message or "已推送已有提交",
        "pushed": True, "branch": branch, "remote_url": remote_url, "pages_url": pages_url_for(remote_url),
        "published_posts": built.posts, "pages": len(built.pages),
    }