"""Content model for KULIPA: human-friendly Markdown files with front matter."""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import dataclass, field, asdict, fields
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from .markdown import plain_text, reading_minutes

ROOT = Path(__file__).resolve().parent.parent
CONTENT_DIR = ROOT / "content"
POSTS_DIR = CONTENT_DIR / "posts"
SITE_FILE = CONTENT_DIR / "site.json"

COLUMN_LABELS = {"notes": "手记", "intj": "INTJ 档案"}
AXES = ("past", "present", "future")
AXIS_META = {
    "past": {
        "zh": "过去", "en": "PAST", "verb": "留档", "roman": "I",
        "desc": "记录已经发生的事：当时的判断、付出的代价，以及后来才长出来的理解。不为了怀旧，只为给经验一个准确的位置。",
    },
    "present": {
        "zh": "当下", "en": "PRESENT", "verb": "在场", "roman": "II",
        "desc": "记录正在发生的思考与练习。把宏大的想法拆成今天可以完成的一小步，也记录那些还没有答案的现场。",
    },
    "future": {
        "zh": "未来", "en": "FUTURE", "verb": "预演", "roman": "III",
        "desc": "写给尚未抵达的事：假设、选择与长期的愿望。允许计划变化，也允许自己看错，然后把判断继续写下去。",
    },
}
SLUG_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{1,78}[a-z0-9])$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

DEFAULT_SITE: Dict[str, Any] = {
    "name": "苦力怕.KULIPA",
    "latin": "KULIPA",
    "kicker": "个人手记 · INTJ",
    "heroLines": ["慢一点想，", "久一点记。"],
    "heroIntro": "这里是苦力怕.KULIPA 的私人手记。关于一个 INTJ 如何看过去、过当下、想未来，也关于那些值得慢慢想清楚的事。",
    "heroAside": "不追逐热闹，只把想清楚的事留在这里。",
    "heroNote": "关于注意力、选择与长期主义的私人记录。写给时间，也写给恰好路过的你。",
    "aboutTitle": "不急着下结论，也不停止判断。",
    "aboutIntro": "我关心一件事背后的结构，也关心结构之下具体的人。这个站，是我把思考放下来、接受时间校对的地方。",
    "aboutParagraphs": [
        "这里不提供一套关于 INTJ 的标准答案。人格类型可以是一种观察自己的语言，但不该成为拒绝成长的借口。",
        "我记录过去，因为经验需要被准确地命名；我记录当下，因为想法只有落在具体的行动里，才知道它是真知还是自我安慰；我记录未来，因为长期的方向需要被写下来，才不至于在每天的紧急里走丢。",
    ],
    "showSampleNotice": True,
    "repository": "",
    "branch": "main",
    "siteUrl": "",
}


class ContentError(ValueError):
    """A user-fixable problem in a content file."""


@dataclass
class Post:
    title: str = "未命名手记"
    slug: str = ""
    column: str = "notes"
    axis: str = ""
    date: str = ""
    updated: str = ""
    tags: List[str] = field(default_factory=list)
    summary: str = ""
    takeaway: str = ""
    status: str = "draft"
    featured: bool = False
    sample: bool = False
    body: str = ""

    def normalized(self) -> "Post":
        return Post(**normalize_post_payload(asdict(self)))

    @property
    def is_intj(self) -> bool:
        return self.column == "intj"

    @property
    def url(self) -> str:
        return f"notes/{self.slug}/"

    @property
    def href(self) -> str:
        # Direct, file-addressable link so one click opens the article page
        # without landing on a directory listing first.
        return f"notes/{self.slug}/index.html"

    @property
    def excerpt(self) -> str:
        if self.summary.strip():
            return self.summary.strip()
        text = plain_text(self.body)
        return text[:96].rstrip("，。；、 ") + ("……" if len(text) > 96 else "")

    @property
    def minutes(self) -> int:
        return reading_minutes(self.body)

    @property
    def plain(self) -> str:
        return plain_text(self.body)


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def load_site(root: Path = ROOT) -> Dict[str, Any]:
    path = Path(root) / "content" / "site.json"
    site = dict(DEFAULT_SITE)
    if path.exists():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                site.update(loaded)
        except (OSError, json.JSONDecodeError) as exc:
            raise ContentError(f"站点配置文件 content/site.json 无法读取：{exc}") from exc
    return normalize_site(site)


def normalize_site(site: Dict[str, Any]) -> Dict[str, Any]:
    base = dict(DEFAULT_SITE)
    out: Dict[str, Any] = {}
    for key in base:
        if key not in site:
            out[key] = base[key]
            continue
        value = site[key]
        if key in ("heroLines", "aboutParagraphs"):
            if not isinstance(value, list):
                raise ContentError(f"{key} 应该是文字列表。")
            out[key] = [str(item).strip() for item in value if str(item).strip()]
        elif key == "showSampleNotice":
            out[key] = bool(value)
        else:
            out[key] = str(value).strip()
    if len(out["heroLines"]) < 1:
        raise ContentError("首页主标题至少需要一行。")
    if len(out["heroLines"]) > 3:
        raise ContentError("首页主标题最多三行，留一点空白更好。")
    if not out["name"]:
        raise ContentError("站点名称不能为空。")
    branch = out.get("branch") or "main"
    if not re.match(r"^[A-Za-z0-9._/-]+$", branch) or branch.startswith("-") or ".." in branch:
        raise ContentError("发布分支名称不合法。")
    return out


def save_site(site: Dict[str, Any], root: Path = ROOT) -> Dict[str, Any]:
    clean = normalize_site({**load_site(root), **site})
    _atomic_write(Path(root) / "content" / "site.json", json.dumps(clean, ensure_ascii=False, indent=2) + "\n")
    return clean


def parse_front_matter(text: str, fallback_slug: str = "") -> Post:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not text.startswith("---\n"):
        raise ContentError("文章开头缺少 front matter（--- 之间的元数据）。")
    end = text.find("\n---", 4)
    if end == -1:
        raise ContentError("front matter 没有结束标记 ---。")
    header = text[4:end]
    body = text[end + 4 :].lstrip("\n")
    data: Dict[str, Any] = {}
    for raw_line in header.split("\n"):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            raise ContentError(f"无法识别的元数据行：{line[:40]}")
        key, raw = line.split(":", 1)
        key, raw = key.strip(), raw.strip()
        if raw.startswith("[") or raw.startswith('"') or raw in ("true", "false", "null"):
            try:
                data[key] = json.loads(raw)
            except json.JSONDecodeError:
                if raw.startswith("[") and raw.endswith("]"):
                    data[key] = [p.strip().strip("\"'") for p in raw[1:-1].split(",") if p.strip()]
                else:
                    data[key] = raw.strip("\"'")
        else:
            data[key] = raw
    payload = {f.name: data[f.name] for f in fields(Post) if f.name in data}
    payload["body"] = body
    payload["slug"] = payload.get("slug") or fallback_slug
    return Post(**payload).normalized()


def dump_post(post: Post) -> str:
    post = post.normalized()
    def q(value: str) -> str:
        return json.dumps(value, ensure_ascii=False)

    lines = [
        "---",
        f"title: {q(post.title)}",
        f"slug: {q(post.slug)}",
        f"column: {q(post.column)}",
        f"axis: {q(post.axis)}",
        f"date: {q(post.date)}",
        f"updated: {q(post.updated)}",
        "tags: " + json.dumps(post.tags, ensure_ascii=False).replace('","', '", "'),
        f"summary: {q(post.summary)}",
        f"takeaway: {q(post.takeaway)}",
        f"status: {q(post.status)}",
        f"featured: {'true' if post.featured else 'false'}",
        f"sample: {'true' if post.sample else 'false'}",
        "---",
        "",
        post.body.strip(),
        "",
    ]
    return "\n".join(lines)


def _clean_tags(value: Any) -> List[str]:
    if isinstance(value, str):
        items = re.split(r"[,，、\n]+", value)
    elif isinstance(value, list):
        items = [str(v) for v in value]
    else:
        items = []
    seen: List[str] = []
    for item in items:
        tag = re.sub(r"\s+", " ", item.strip().lstrip("#")).strip()[:24]
        if tag and tag not in seen:
            seen.append(tag)
    return seen[:12]


def normalize_post_payload(data: Dict[str, Any]) -> Dict[str, Any]:
    def txt(key: str, default: str = "") -> str:
        value = data.get(key, default)
        return str(value).strip() if value is not None else ""

    title = txt("title") or "未命名手记"
    title = re.sub(r"\s+", " ", title)[:100]
    slug = txt("slug").lower()
    if not SLUG_RE.match(slug):
        raise ContentError("文章链接标识（slug）只能使用 3–80 位小写英文字母、数字和连字符，且不能以连字符开头或结尾。")
    column = txt("column", "notes") or "notes"
    if column not in COLUMN_LABELS:
        raise ContentError("栏目只能是 notes（手记）或 intj（INTJ 档案）。")
    axis = txt("axis")
    if column == "intj":
        if axis not in AXES:
            raise ContentError("INTJ 档案必须选择“过去”“当下”或“未来”。")
    else:
        axis = ""
    date_value = txt("date") or date.today().isoformat()
    updated_value = txt("updated")
    for label, value in (("发布日期", date_value), ("更新日期", updated_value)):
        if value:
            if not DATE_RE.match(value):
                raise ContentError(f"{label}格式应为 YYYY-MM-DD。")
            try:
                date.fromisoformat(value)
            except ValueError as exc:
                raise ContentError(f"{label}不是有效日期。") from exc
    if updated_value and updated_value < date_value:
        updated_value = ""
    status = txt("status", "draft") or "draft"
    if status not in ("draft", "published"):
        raise ContentError("状态只能是 draft（草稿）或 published（已发布）。")
    tags_raw = data.get("tags", [])
    if isinstance(tags_raw, str) and not tags_raw.strip().startswith("["):
        tags_raw = _clean_tags(tags_raw)
    tags = _clean_tags(tags_raw)
    body = str(data.get("body", "") or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if len(body) > 120_000:
        raise ContentError("单篇正文过长（上限约 12 万字符）。")
    summary = re.sub(r"\s+", " ", txt("summary"))[:220]
    takeaway = re.sub(r"\s+", " ", txt("takeaway"))[:260]
    if column == "notes":
        # An INTJ-only field on a general note would be misleading.
        takeaway = takeaway
    return {
        "title": title, "slug": slug, "column": column, "axis": axis,
        "date": date_value, "updated": updated_value, "tags": tags,
        "summary": summary, "takeaway": takeaway, "status": status,
        "featured": bool(data.get("featured", False)), "sample": bool(data.get("sample", False)),
        "body": body,
    }


def validate_for_publish(post: Post) -> None:
    if not post.title.strip() or post.title.strip() == "未命名手记":
        raise ContentError("请先给这篇文章起一个标题，再发布。")
    if not plain_text(post.body).strip():
        raise ContentError(f"《{post.title}》正文还是空的，先写一点内容再发布。")


def load_posts(root: Path = ROOT) -> List[Post]:
    posts_dir = Path(root) / "content" / "posts"
    posts: List[Post] = []
    seen: Dict[str, str] = {}
    if not posts_dir.exists():
        return posts
    for path in sorted(posts_dir.glob("*.md")):
        try:
            post = parse_front_matter(path.read_text(encoding="utf-8"), path.stem)
            if post.slug != path.stem:
                # The filename is the stable public identity and URL.
                raise ContentError(f"{path.name} 内的 slug “{post.slug}” 与文件名不一致。")
            if post.slug in seen:
                raise ContentError(f"slug 重复：{post.slug}")
            seen[post.slug] = path.name
            posts.append(post)
        except ContentError as exc:
            raise ContentError(f"{path.name}：{exc}") from exc
    return sort_posts(posts)


def sort_posts(posts: Iterable[Post]) -> List[Post]:
    return sorted(posts, key=lambda p: (p.date, p.title), reverse=True)


def published_posts(root: Path = ROOT) -> List[Post]:
    return [p for p in load_posts(root) if p.status == "published"]


def save_post(post: Post, root: Path = ROOT) -> Post:
    clean = post.normalized()
    posts_dir = Path(root) / "content" / "posts"
    posts_dir.mkdir(parents=True, exist_ok=True)
    path = posts_dir / f"{clean.slug}.md"
    if path.exists():
        old = parse_front_matter(path.read_text(encoding="utf-8"), path.stem)
        # Keep a real update date whenever substantive fields change.
        comparable_new = asdict(clean)
        comparable_old = asdict(old)
        for d in (comparable_new, comparable_old):
            d.pop("updated", None)
        if comparable_new != comparable_old and old.status == "published" and clean.status == "published":
            today = date.today().isoformat()
            if today > clean.date:
                clean.updated = today
    _atomic_write(path, dump_post(clean))
    return clean


def make_new_slug(column: str, existing: Iterable[str], root: Path = ROOT) -> str:
    prefix = "intj" if column == "intj" else "note"
    taken = set(existing)
    base = f"{prefix}-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    slug = base
    counter = 2
    while slug in taken or (Path(root) / "content" / "posts" / f"{slug}.md").exists():
        slug = f"{base}-{counter}"
        counter += 1
    return slug


def create_post(payload: Dict[str, Any], root: Path = ROOT) -> Post:
    existing = [p.slug for p in load_posts(root)]
    column = payload.get("column", "notes")
    if column not in COLUMN_LABELS:
        column = "notes"
    data = dict(payload)
    data.setdefault("title", "未命名手记")
    data.setdefault("column", column)
    data.setdefault("status", "draft")
    data.setdefault("date", date.today().isoformat())
    data["slug"] = make_new_slug(column, existing, root)
    if column == "intj":
        data.setdefault("axis", "present")
        data.setdefault("sample", False)
    data.setdefault("sample", False)
    post = Post(**normalize_post_payload(data))
    return save_post(post, root)


def update_post(slug: str, payload: Dict[str, Any], root: Path = ROOT) -> Post:
    path = Path(root) / "content" / "posts" / f"{slug}.md"
    if not path.exists():
        raise ContentError(f"找不到文章：{slug}")
    old = parse_front_matter(path.read_text(encoding="utf-8"), slug)
    merged = asdict(old)
    for key in merged:
        if key in ("slug", "updated"):
            continue
        if key in payload:
            merged[key] = payload[key]
    merged["slug"] = slug
    # Editing a starter sample by hand makes it the author's own record.
    clean = Post(**normalize_post_payload(merged))
    if clean.status == "published" and old.status != "published":
        validate_for_publish(clean)
        clean.updated = date.today().isoformat() if date.today().isoformat() > clean.date else ""
    return save_post(clean, root)


def delete_post(slug: str, root: Path = ROOT) -> None:
    path = Path(root) / "content" / "posts" / f"{slug}.md"
    if not path.exists():
        raise ContentError(f"找不到文章：{slug}")
    path.unlink()
    # Remove generated page only if it belongs to this post.
    generated = Path(root) / "notes" / slug
    if generated.is_dir():
        import shutil
        shutil.rmtree(generated)
