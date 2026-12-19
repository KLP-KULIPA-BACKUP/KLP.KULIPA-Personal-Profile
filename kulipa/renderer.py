"""Static HTML renderer for the KULIPA personal library."""

from __future__ import annotations

import html
import json
import re
from datetime import date
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from .content_store import AXES, AXIS_META, COLUMN_LABELS, Post, load_site, normalize_post_payload, published_posts, sort_posts
from .markdown import plain_text, reading_minutes, render_markdown

E = lambda value: html.escape(str(value), quote=True)
TODAY = date.today
CREEPER_GRID = [
    "EEEEEEEEEE",
    "EGGGGGGGGE",
    "EGGGGGGGGE",
    "EGGBBBBBGE",
    "EGBBBBBBBE",
    "EGBBGGBBBE",
    "EGBBBBBBBE",
    "EGGBBBBBGE",
    "EGGGGGGGGE",
    "EEEEEEEEEE",
]
CREEPER_COLORS = {"E": "#376f24", "G": "#7ac74f", "B": "#181812"}

ICONS = {
    "search": '<circle cx="11" cy="11" r="6.8"/><path d="m16 16 4.6 4.6"/>',
    "contrast": '<circle cx="12" cy="12" r="8"/><path d="M12 4a8 8 0 0 1 0 16Z" fill="currentColor" stroke="none"/>',
    "arrow-right": '<path d="M4 12h15M13 6l6 6-6 6"/>',
    "arrow-up-right": '<path d="M7 17 17 7M8 7h9v9"/>',
    "arrow-left": '<path d="M20 12H5M11 6l-6 6 6 6"/>',
    "arrow-down": '<path d="M12 4v15M6 13l6 6 6-6"/>',
    "arrow-up": '<path d="M12 20V5M6 11l6-6 6 6"/>',
    "close": '<path d="m6 6 12 12M18 6 6 18"/>',
    "leaf": '<path d="M5 19c8 1 14-4 14-14C10 5 4 9 5 19Z"/><path d="M5 19c3-5 7-8 11-10"/>',
    "book-open": '<path d="M2.5 5.5c3.5-1 6.5-.5 9.5 1.5 3-2 6-2.5 9.5-1.5V19c-3.5-1-6.5-.5-9.5 1.5-3-2-6-2.5-9.5-1.5V5.5Z"/><path d="M12 7v13.5"/>',
    "clock": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
    "calendar": '<rect x="3.5" y="5" width="17" height="15" rx="2"/><path d="M3.5 9.5h17M8 3.5V7M16 3.5V7"/>',
    "check": '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    "upload": '<path d="M12 16V4m0 0L7 9m5-5 5 5"/><path d="M4 16.5v2A1.5 1.5 0 0 0 5.5 20h13a1.5 1.5 0 0 0 1.5-1.5v-2"/>',
    "download": '<path d="M12 4v11m0 0 4.5-4.5M12 15l-4.5-4.5"/><path d="M4 17.5v1.8A1.7 1.7 0 0 0 5.7 21h12.6a1.7 1.7 0 0 0 1.7-1.7v-1.8"/>',
    "external": '<path d="M14 4h6v6M20 4l-9 9M18 13v5a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h5"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "trash": '<path d="M4 7h16M9 7V4h6v3M6.5 7l1 13h9l1-13M10 11v5M14 11v5"/>',
    "chevron-left": '<path d="m14 6-6 6 6 6"/>',
    "chevron-right": '<path d="m10 6 6 6-6 6"/>',
    "chevron-down": '<path d="m6 9 6 6 6-6"/>',
}


def icon(name: str, cls: str = "", size: int = 20) -> str:
    return (
        f'<svg class="icon {cls}" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
        f'stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{ICONS[name]}</svg>'
    )


def creeper_svg(cls: str = "", label: str = "") -> str:
    rects: List[str] = []
    for y, row in enumerate(CREEPER_GRID):
        for x, char in enumerate(row):
            if char in CREEPER_COLORS:
                rects.append(f'<rect x="{x}" y="{y}" width="1.02" height="1.02" fill="{CREEPER_COLORS[char]}"/>')
    aria = f' role="img" aria-label="{E(label)}"' if label else ' aria-hidden="true"'
    return f'<svg class="creeper {cls}" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10" shape-rendering="crispEdges"{aria}>' + "".join(rects) + "</svg>"


def creeper_static_svg(favicon: bool = False) -> str:
    rects: List[str] = []
    for y, row in enumerate(CREEPER_GRID):
        for x, char in enumerate(row):
            if char in CREEPER_COLORS:
                rects.append(f'<rect x="{x}" y="{y}" width="1.02" height="1.02" fill="{CREEPER_COLORS[char]}"/>')
    if favicon:
        inner = '<rect x="-1.4" y="-1.4" width="12.8" height="12.8" rx="3.2" fill="#f3f6fb"/>' + "".join(rects)
        view = "-1.4 -1.4 12.8 12.8"
    else:
        inner = "".join(rects)
        view = "0 0 10 10"
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view}" shape-rendering="crispEdges">{inner}</svg>\n'
    )


def fmt_date(value: str) -> str:
    return value.replace("-", ".")


def _json_script(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def _base_url(site: Dict[str, Any]) -> str:
    url = site.get("siteUrl", "").strip().rstrip("/")
    return url


def head_html(
    *,
    title: str,
    description: str,
    site: Dict[str, Any],
    root: str = "",
    page: str = "site",
    og_type: str = "website",
    canonical_path: str = "",
    article_meta: Optional[Dict[str, str]] = None,
) -> str:
    canonical = ""
    base_url = _base_url(site)
    if base_url:
        canonical = base_url + "/" + canonical_path.lstrip("/")
    meta = [
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">',
        f"<title>{E(title)}</title>",
        f'<meta name="description" content="{E(description)}">',
        f'<meta name="author" content="{E(site["name"])}">',
        '<meta name="theme-color" content="#F4F0E6">',
        '<meta name="color-scheme" content="light dark">',
        f'<meta property="og:site_name" content="{E(site["name"])}">',
        f'<meta property="og:title" content="{E(title)}">',
        f'<meta property="og:description" content="{E(description)}">',
        f'<meta property="og:type" content="{og_type}">',
        f'<meta property="og:locale" content="zh_CN">',
        '<meta name="twitter:card" content="summary_large_image">',
    ]
    if canonical:
        meta.append(f'<link rel="canonical" href="{E(canonical)}">')
        meta.append(f'<meta property="og:url" content="{E(canonical)}">')
        og_image_file = Path(__file__).resolve().parent.parent / "assets" / "img" / "og-card.png"
        if og_image_file.exists():
            meta.append(f'<meta property="og:image" content="{E(base_url + "/assets/img/og-card.png")}">')
    meta.extend([
        f'<link rel="icon" href="{root}assets/img/favicon.svg" type="image/svg+xml">',
        f'<link rel="apple-touch-icon" href="{root}assets/img/avatar-160.webp">',
        f'<link rel="stylesheet" href="{root}assets/css/site.css">',
        f'<link rel="stylesheet" href="{root}assets/css/pages.css">',
        f'<link rel="stylesheet" href="{root}assets/css/ui.css">',
        f'<link rel="stylesheet" href="{root}assets/css/responsive.css">',
        f'<link rel="alternate" type="application/rss+xml" title="{E(site["name"])} · 手记" href="{root}feed.xml">' if (Path(__file__).resolve().parent.parent / "feed.xml").exists() and page != "article" else '',
        '<meta name="generator" content="KULIPA static press">',
    ])
    early = (
        "<script>(function(){var d=document.documentElement;try{"
        "var t=localStorage.getItem('kulipa:theme');if(t==='care'||t==='night')d.dataset.theme=t;"
        "var r=localStorage.getItem('kulipa:reader');if(r==='on')d.dataset.reader='on';"
        "var s=parseInt(localStorage.getItem('kulipa:font')||'0',10);if(s>=-1&&s<=4)d.dataset.font=String(s);"
        "if(location.search.indexOf('read=1')>-1)d.dataset.reader='on';"
        "}catch(e){}})();</script>"
    )
    meta.append(early)
    meta.append(f'<script src="{root}assets/data/search-index.js" defer></script>')
    meta.append(f'<script src="{root}assets/js/site.js" defer></script>')
    meta.append(f'<script src="{root}assets/js/export.js" defer></script>')
    return (
        f'<!doctype html>\n<html lang="zh-CN" data-theme="paper" data-page="{E(page)}" data-root="{root}">\n<head>\n'
        + "\n".join(m for m in meta if m)
        + "\n</head>\n"
    )


def brand_html(root: str, site: Dict[str, Any], cls: str = "") -> str:
    # The visible wordmark always reads 苦力怕.KULIPA.
    name = site["name"]
    dot = name.find(".")
    if dot != -1:
        first, rest = name[:dot], name[dot:]
        markup = f'<span class="brand-cn">{E(first)}</span><span class="brand-dot">{E(rest[0])}</span><span class="brand-en">{E(rest[1:])}</span>'
    else:
        markup = f'<span class="brand-cn">{E(name)}</span>'
    return (
        f'<a class="brand {cls}" href="{root}index.html" aria-label="{E(name)} · 首页">'
        + creeper_svg("brand-creeper")
        + f'<span class="brand-word">{markup}</span></a>'
    )


def _nav_items(root: str) -> List[Tuple[str, str, str]]:
    return [
        ("home", f"{root}index.html", "首页"),
        ("notes", f"{root}notes.html", "手记"),
        ("intj", f"{root}intj.html", "INTJ 档案"),
        ("about", f"{root}about.html", "关于"),
    ]


def header_html(active: str, root: str, site: Dict[str, Any]) -> str:
    nav_links = []
    mobile_links = []
    for idx, (key, href, label) in enumerate(_nav_items(root)):
        current = ' aria-current="page"' if active == key else ""
        nav_links.append(f'<li><a class="nav-link{" is-active" if active == key else ""}" href="{href}"{current}>{E(label)}</a></li>')
        en = {"home": "Home", "notes": "Notes", "intj": "The Archive", "about": "About"}[key]
        mobile_links.append(
            f'<a class="mobile-nav-link" href="{href}"{current}><span class="mobile-nav-index">0{idx + 1}</span>'
            f'<span class="mobile-nav-label">{E(label)}</span><span class="mobile-nav-en">{en}</span>{icon("arrow-up-right", "mobile-nav-arrow", 22)}</a>'
        )
    active_short = {"home": "首页", "notes": "手记", "intj": "INTJ 档案", "about": "关于"}.get(active, "")
    return f'''
<a class="skip-link" href="#main">跳到正文</a>
<header class="site-header">
  <div class="header-inner">
    {brand_html(root, site)}
    <nav class="primary-nav" aria-label="主导航"><ul>{''.join(nav_links)}</ul></nav>
    <div class="header-actions">
      <button class="icon-button" type="button" data-open-search aria-label="搜索站内文字" title="搜索（Ctrl K）">{icon("search")}</button>
      <button class="icon-button appearance-trigger" type="button" data-toggle-appearance aria-haspopup="dialog" aria-expanded="false" aria-controls="appearance-panel" aria-label="阅读外观与护眼设置" title="阅读外观">{icon("contrast")}<span class="appearance-label">外观</span></button>
      <button class="menu-button" type="button" data-menu-toggle aria-label="打开目录" aria-expanded="false" aria-controls="mobile-menu"><span></span><span></span></button>
    </div>
  </div>
</header>
<div class="mobile-menu" id="mobile-menu" hidden>
  <div class="mobile-menu-inner">
    <p class="mobile-menu-label">目录 <span>INDEX</span></p>
    <nav aria-label="移动端导航">{''.join(mobile_links)}</nav>
    <div class="mobile-menu-foot">
      <p class="mobile-menu-quote">慢一点想，久一点记。</p>
      <p class="mobile-menu-meta">{E(site["name"])} · 私人手记</p>
    </div>
  </div>
</div>'''


def appearance_panel_html(has_fonts: bool = False) -> str:
    font_controls = ""
    if has_fonts:
        font_controls = f'''
      <div class="appearance-section">
        <div class="appearance-label-row"><span class="appearance-label">阅读字号</span><span class="font-value" data-font-label>标准</span></div>
        <div class="font-stepper">
          <button type="button" class="font-step" data-font-step="-1" aria-label="缩小字号"><span class="font-small">A</span></button>
          <div class="font-ticks" aria-hidden="true"><span></span><span></span><span></span><span></span><span></span><span></span><span></span></div>
          <button type="button" class="font-step font-step-lg" data-font-step="1" aria-label="放大字号"><span class="font-large">A</span></button>
        </div>
      </div>'''
    return f'''
<div class="appearance-panel" id="appearance-panel" role="dialog" aria-modal="false" aria-labelledby="appearance-title" hidden>
  <div class="appearance-head">
    <div><span class="appearance-kicker">READING COMFORT</span><h2 id="appearance-title">阅读外观</h2></div>
    <button type="button" class="appearance-close" data-close-appearance aria-label="关闭阅读外观设置">{icon("close", "", 18)}</button>
  </div>
  <div class="appearance-section">
    <span class="appearance-label">光线与底色</span>
    <div class="theme-options" role="radiogroup" aria-label="选择主题">
      <button type="button" class="theme-option" role="radio" aria-checked="true" data-set-theme="paper"><span class="theme-swatch swatch-paper"><i></i><i></i><i></i></span><span class="theme-name">纸白</span><small>日间</small></button>
      <button type="button" class="theme-option" role="radio" aria-checked="false" data-set-theme="care"><span class="theme-swatch swatch-care"><i></i><i></i><i></i></span><span class="theme-name">护眼</span><small>柔绿</small></button>
      <button type="button" class="theme-option" role="radio" aria-checked="false" data-set-theme="night"><span class="theme-swatch swatch-night"><i></i><i></i><i></i></span><span class="theme-name">夜墨</span><small>暗光</small></button>
    </div>
  </div>{font_controls}
  <p class="appearance-note">偏好只保存在这台设备，不会上传或跟踪。</p>
</div>'''


def search_dialog_html() -> str:
    return f'''
<div class="search-dialog" id="search-dialog" role="dialog" aria-modal="true" aria-labelledby="search-title" hidden>
  <div class="search-backdrop" data-close-search></div>
  <div class="search-panel">
    <div class="search-head">
      <div class="search-input-wrap">
        {icon("search", "search-input-icon", 22)}
        <label class="sr-only" for="search-input" id="search-title">搜索站内文字</label>
        <input id="search-input" class="search-input" type="search" placeholder="搜索标题、摘要或正文…" autocomplete="off" spellcheck="false">
        <button type="button" class="search-close" data-close-search aria-label="关闭搜索">{icon("close", "", 18)}<span class="search-esc">ESC</span></button>
      </div>
      <div class="search-scope" role="tablist" aria-label="筛选范围">
        <button type="button" class="search-chip is-active" role="tab" aria-selected="true" data-search-scope="all">全部</button>
        <button type="button" class="search-chip" role="tab" aria-selected="false" data-search-scope="notes">手记</button>
        <button type="button" class="search-chip" role="tab" aria-selected="false" data-search-scope="intj">INTJ 档案</button>
      </div>
    </div>
    <div class="search-results" id="search-results" role="listbox" aria-label="搜索结果"></div>
    <div class="search-foot"><span id="search-count">输入关键词开始寻找</span><span class="search-hint"><kbd>↑</kbd><kbd>↓</kbd> 选择 <kbd>Enter</kbd> 打开 <kbd>Esc</kbd> 关闭</span></div>
  </div>
</div>'''


def footer_html(root: str, site: Dict[str, Any]) -> str:
    year = TODAY().year
    tagline = "".join(site.get("heroLines", []))
    return f'''
<footer class="site-footer">
  <div class="shell">
    <div class="footer-top">
      <div class="footer-brand">
        {brand_html(root, site)}
        <p class="footer-line">{E(site.get("heroAside", tagline))}</p>
      </div>
      <div class="footer-nav">
        <div class="footer-col">
          <h2 class="footer-heading">阅读</h2>
          <a href="{root}notes.html">手记</a>
          <a href="{root}intj.html">INTJ 档案</a>
          <a href="{root}intj.html#past">过去</a>
          <a href="{root}intj.html#future">未来</a>
        </div>
        <div class="footer-col">
          <h2 class="footer-heading">站内</h2>
          <a href="{root}about.html">关于这里</a>
          <button type="button" class="footer-text-button" data-open-search>搜索文字</button>
          <a href="{root}feed.xml">订阅更新 <span class="rss-tag" aria-hidden="true">RSS</span></a>
          <button type="button" class="footer-text-button" data-toggle-appearance>阅读外观</button>
        </div>
      </div>
    </div>
    <div class="footer-bottom">
      <span>© {year} {E(site["name"])}</span>
      <span class="footer-motto">{E(tagline)}</span>
      <span class="footer-meta">静态排版 · 自托管字体 · 无跟踪脚本</span>
    </div>
  </div>
</footer>
<button type="button" class="back-top" data-back-top aria-label="回到顶部" title="回到顶部">{icon("arrow-up", "", 18)}</button>'''


def common_foot_html(site: Dict[str, Any], has_fonts: bool = False) -> str:
    return appearance_panel_html(has_fonts) + search_dialog_html()


def skip_link_noop() -> str:
    return ""


def render_header(*args: Any, **kwargs: Any) -> str:  # pragma: no cover - helper alias
    return header_html(*args, **kwargs)


# ---------------------------------------------------------------------------
# Reusable article fragments


def sample_badge() -> str:
    return '<span class="sample-badge" title="初始示例文字，可在写作台替换">样稿</span>'


def tag_list(post: Post, cls: str = "") -> str:
    if not post.tags:
        return ""
    return '<ul class="tag-list ' + cls + '" aria-label="标签">' + "".join(f"<li>#{E(tag)}</li>" for tag in post.tags) + "</ul>"


def category_label(post: Post) -> str:
    if post.is_intj:
        axis = AXIS_META[post.axis]
        return f'INTJ 档案 <span class="meta-sep">/</span> {axis["zh"]}'
    return "手记"


def entry_row_html(post: Post, root: str, index: int, index_prefix: str = "") -> str:
    href = root + post.href
    sample = sample_badge() if post.sample else ""
    if post.is_intj:
        axis = AXIS_META[post.axis]
        kicker = f'<span class="entry-axis entry-axis-{post.axis}">{axis["roman"]} · {axis["zh"]}</span>'
        extra = ""
        if post.takeaway:
            extra = f'<p class="entry-takeaway"><span>可带走的一点</span>{E(post.takeaway)}</p>'
    else:
        kicker = '<span class="entry-kind">手记 <span>NOTES</span></span>'
        extra = ""
    updated = f'<span class="entry-updated">更新于 {fmt_date(post.updated)}</span>' if post.updated and post.updated != post.date else ""
    return f'''
<article class="entry-row" data-post="{E(post.slug)}">
  <div class="entry-aside">
    <span class="entry-number">{index_prefix}{index:02d}</span>
    <time datetime="{E(post.date)}">{fmt_date(post.date)}</time>
    <span class="entry-read">{post.minutes} 分钟阅读</span>
    {sample}
  </div>
  <div class="entry-body">
    <div class="entry-kicker">{kicker}{updated}</div>
    <h3 class="entry-title"><a href="{href}">{E(post.title)}</a></h3>
    <p class="entry-summary">{E(post.excerpt)}</p>
    {extra}
    <div class="entry-foot">{tag_list(post)}<a class="entry-read-link" href="{href}">阅读全文 <span aria-hidden="true">→</span></a></div>
  </div>
  <a class="entry-arrow" href="{href}" tabindex="-1" aria-hidden="true">{icon("arrow-up-right", "", 26)}</a>
</article>'''


def side_entry_html(post: Post, root: str) -> str:
    href = root + post.href
    sample = sample_badge() if post.sample else ""
    return f'''
<a class="side-entry" href="{href}" data-post="{E(post.slug)}">
  <div class="side-meta"><time datetime="{E(post.date)}">{fmt_date(post.date)}</time><span>{post.is_intj and AXIS_META[post.axis]["zh"] or "手记"}</span><span>{post.minutes} 分钟</span>{sample}</div>
  <h3>{E(post.title)}</h3>
  <p>{E(post.excerpt)}</p>
  <span class="side-more">继续阅读 <span aria-hidden="true">→</span></span>
</a>'''


# ---------------------------------------------------------------------------
# Pages


def render_home(site: Dict[str, Any], posts: Sequence[Post]) -> str:
    root = ""
    year = TODAY().year
    notes = sort_posts([p for p in posts if p.column == "notes"])
    if notes:
        featured = next((p for p in notes if p.featured), notes[0])
        secondary = [p for p in notes if p.slug != featured.slug][:3]
    else:
        featured = None
        secondary = []
    intj_posts = sort_posts([p for p in posts if p.column == "intj"])
    intj_groups = {axis: [p for p in intj_posts if p.axis == axis] for axis in AXES}
    total = len(posts)

    hero_lines = site["heroLines"]
    headline_parts = []
    for idx, line in enumerate(hero_lines):
        cls = ' class="hero-line is-accent-line"' if idx == len(hero_lines) - 1 and len(hero_lines) > 1 else ' class="hero-line"'
        headline_parts.append(f"<span{cls}>{E(line)}</span>")
    headline = "".join(headline_parts)
    kicker_parts = str(site.get("kicker", "")).split("·")
    kicker = E(site.get("kicker", ""))
    if len(kicker_parts) == 2:
        kicker = f'{E(kicker_parts[0].strip())}<span class="eyebrow-dot">·</span><span class="eyebrow-en">{E(kicker_parts[1].strip())}</span>'

    if featured:
        feature_sample = sample_badge() if featured.sample else ""
        feature_pin = '<span class="feature-pin">置顶</span>' if featured.featured else '<span class="feature-pin">近期</span>'
        feature_html = f'''
      <article class="feature-card" data-post="{E(featured.slug)}">
        <div class="feature-watermark" aria-hidden="true">{creeper_svg("")}</div>
        <div class="feature-top">
          <div class="feature-flags">{feature_pin}{feature_sample}</div>
          <div class="feature-meta"><time datetime="{E(featured.date)}">{fmt_date(featured.date)}</time><span>阅读约 {featured.minutes} 分钟</span></div>
        </div>
        <h3 class="feature-title"><a href="{featured.href}">{E(featured.title)}</a></h3>
        <p class="feature-summary">{E(featured.excerpt)}</p>
        <div class="feature-foot">
          {tag_list(featured)}
          <a class="feature-read" href="{featured.href}"><span>阅读全文</span>{icon("arrow-right", "", 20)}</a>
        </div>
      </article>'''
    else:
        feature_html = '<div class="feature-empty"><p>第一篇文章还在路上。</p><span>从写作台新建一篇手记，它就会出现在这里。</span></div>'

    if secondary:
        side_html = "".join(side_entry_html(p, root) for p in secondary)
        side_panel = f'<div class="side-list"><div class="side-list-head"><span>更多手记</span><span>MORE NOTES</span></div>{side_html}</div>'
    else:
        side_panel = ""

    notes_spread_cls = "notes-spread" if side_panel else "notes-spread is-solo"

    axis_cards = []
    for axis_key in AXES:
        a = AXIS_META[axis_key]
        items = intj_groups[axis_key]
        latest = items[0] if items else None
        latest_html = (
            f'<div class="axis-latest"><span class="axis-latest-label">最新记录</span><span class="axis-latest-title">{E(latest.title)}</span>{icon("arrow-right", "", 16)}</div>'
            if latest else '<div class="axis-latest is-empty"><span class="axis-latest-label">这一格还空着，等下一篇。</span></div>'
        )
        axis_cards.append(f'''
        <a class="axis-card axis-{axis_key}" href="intj.html#{axis_key}" data-axis="{axis_key}">
          <div class="axis-card-top"><span class="axis-roman">{a["roman"]}</span><span class="axis-count">{len(items):02d} 篇记录</span></div>
          <div class="axis-card-title"><h3>{a["zh"]}</h3><p>{a["en"]} <span>·</span> {a["verb"]}</p></div>
          <p class="axis-card-desc">{E(axis_shorts[axis_key])}</p>
          {latest_html}
        </a>''')

    html_doc = head_html(
        title=f'{site["name"]} — {"".join(hero_lines)}',
        description=site["heroIntro"],
        site=site,
        root="",
        page="home",
        canonical_path="",
    ) + header_html("home", "", site) + f'''
<main id="main">
  <section class="hero" aria-labelledby="hero-title">
    <div class="shell hero-grid">
      <div class="hero-copy">
        <p class="eyebrow hero-eyebrow"><span class="eyebrow-rule"></span>{kicker}</p>
        <h1 class="hero-title" id="hero-title">{headline}</h1>
        <div class="hero-intro-row">
          <p class="hero-script">Think slowly.<br>Remember deeply.</p>
          <div class="hero-intro-block">
            <p class="hero-intro">{E(site["heroIntro"])}</p>
            <div class="hero-actions">
              <a class="button button-solid" href="#recent"><span>读一读手记</span>{icon("arrow-down", "", 18)}</a>
              <a class="text-link" href="intj.html"><span>翻看 INTJ 档案</span>{icon("arrow-right", "", 18)}</a>
            </div>
          </div>
        </div>
      </div>
      <aside class="hero-portrait" aria-label="站点作者">
        <div class="portrait-orbit">
          <span class="orbit-dot orbit-dot-a" aria-hidden="true"></span>
          <span class="orbit-dot orbit-dot-b" aria-hidden="true"></span>
          <div class="portrait-frame">
            <picture>
              <source type="image/webp" srcset="assets/img/avatar-320.webp 1x, assets/img/avatar-640.webp 2x">
              <img src="assets/img/avatar-320.webp" width="320" height="320" alt="苦力怕.KULIPA 的像素头像：深蓝底上的青色荧光建筑师面孔" fetchpriority="high">
            </picture>
          </div>
          <span class="portrait-seal" aria-hidden="true">{creeper_svg("")}</span>
        </div>
        <div class="portrait-caption">
          <span class="portrait-name">{E(site["name"])}</span>
          <span class="portrait-role">INTJ <i>/</i> 写作者</span>
        </div>
        <p class="portrait-note">“{E(site.get("heroAside", ""))}”</p>
      </aside>
    </div>
    <div class="shell hero-foot">
      <div class="hero-provenance"><span>EST. {year}</span><span>独立写作</span><span>长期更新</span><span class="hero-total">{total:02d} 篇公开记录</span></div>
      <span class="hero-folio">VOL. 01 <i>—</i> 私人文库</span>
    </div>
  </section>

  <section class="home-notes" id="recent" aria-labelledby="recent-title">
    <div class="shell">
      <header class="section-head">
        <div class="section-head-title">
          <p class="eyebrow"><span>手记</span><span class="eyebrow-en">NOTES</span></p>
          <h2 id="recent-title">最近写下的</h2>
        </div>
        <a class="section-link" href="notes.html"><span>全部手记</span><span class="section-count">{len(notes):02d}</span>{icon("arrow-up-right", "", 18)}</a>
      </header>
      <div class="{notes_spread_cls}">{feature_html}{side_panel}</div>
    </div>
  </section>

  <section class="intj-home" aria-labelledby="intj-home-title">
    <div class="shell">
      <div class="intj-home-head">
        <div class="intj-home-title">
          <p class="eyebrow eyebrow-light"><span class="eyebrow-rule"></span>INTJ 档案 <span class="eyebrow-slash">/</span> <span class="eyebrow-en">THE ARCHIVE</span></p>
          <h2 id="intj-home-title">过去是证据，<br>当下是练习，<br><em>未来是假设。</em></h2>
        </div>
        <div class="intj-home-aside">
          <span class="intj-aside-mark" aria-hidden="true">INTJ</span>
          <p>不是人格说明书。只是一个 INTJ 如何理解时间、做出选择、修正自己的公开记录。</p>
          <a class="button button-outline-light" href="intj.html"><span>走进三段时间</span>{icon("arrow-right", "", 18)}</a>
        </div>
      </div>
      <div class="axes-grid">{''.join(axis_cards)}</div>
      <div class="intj-home-foot"><span>三段时间，同一种认真：把经历写下来，让它会说话。</span><span class="intj-foot-en">PAST · PRESENT · FUTURE</span></div>
    </div>
  </section>

  <section class="home-about" aria-labelledby="home-about-title">
    <div class="shell home-about-grid">
      <div class="home-about-mark">
        <span class="eyebrow"><span>关于这里</span><span class="eyebrow-en">ABOUT</span></span>
        <div class="about-stamp" aria-hidden="true">{creeper_svg("")}<span>KULIPA<br>FIG. 01</span></div>
      </div>
      <div class="home-about-copy">
        <h2 id="home-about-title">{E(site["aboutTitle"])}</h2>
        <p>{E(site["heroNote"] or site["aboutIntro"])}</p>
        <a class="text-link" href="about.html"><span>关于这个站，以及为什么记录</span>{icon("arrow-right", "", 18)}</a>
      </div>
    </div>
  </section>
</main>
''' + footer_html("", site) + common_foot_html(site, False) + "\n</body>\n</html>\n"
    return html_doc


axis_shorts = {
    "past": "给经验一个准确的位置。不为了怀旧，只为下一次选择时多一盏灯。",
    "present": "把宏大的想法拆成今天看得见的一小步，也诚实记录还没有答案的现场。",
    "future": "写下假设、愿望与风险。允许计划变化，也允许自己看错。",
}


def render_notes(site: Dict[str, Any], posts: Sequence[Post]) -> str:
    root = ""
    notes = sort_posts([p for p in posts if p.column == "notes"])
    rows = "".join(entry_row_html(p, root, idx + 1) for idx, p in enumerate(notes))
    if not rows:
        rows = '''<div class="empty-state"><span class="empty-creeper" aria-hidden="true">✿</span><h2>这一页正等着第一篇手记。</h2><p>在本地打开写作台，写下一点什么，它就会出现在这里。</p></div>'''
    tag_counts: Dict[str, int] = {}
    for p in notes:
        for t in p.tags:
            tag_counts[t] = tag_counts.get(t, 0) + 1
    tags_html = "".join(f'<li><span>#{E(tag)}</span></li>' for tag, _ in sorted(tag_counts.items(), key=lambda item: (-item[1], item[0])))
    tags_block = f'<div class="page-tags"><span class="page-tags-label">常写的主题</span><ul>{tags_html}</ul></div>' if tags_html else ""
    doc = head_html(
        title=f"手记 — {site['name']}",
        description="苦力怕.KULIPA 的手记：关于写作、注意力、选择与长期主义的私人记录。",
        site=site, root="", page="notes", canonical_path="notes.html",
    ) + header_html("notes", "", site) + f'''
<main id="main">
  <section class="page-hero notes-hero">
    <div class="shell">
      <p class="eyebrow"><span class="eyebrow-rule"></span><span>手记</span><span class="eyebrow-slash">/</span><span class="eyebrow-en">NOTES &amp; ESSAYS</span></p>
      <div class="page-hero-grid">
        <h1>把想法写下来，<br>才算<em>真正想过。</em></h1>
        <div class="page-hero-aside">
          <span class="page-hero-index">01 <i>/</i> 手记</span>
          <p>关于注意力、选择、独处与长期主义。不是答案集，只是一个普通人把问题想得再清楚一点的过程。</p>
          {tags_block}
        </div>
      </div>
      <div class="page-hero-foot"><span>共 {len(notes):02d} 篇公开手记</span><span>按时间由近及远</span><span class="page-hero-flower" aria-hidden="true">{creeper_svg("")}</span></div>
    </div>
  </section>
  <section class="archive-list" aria-label="手记列表">
    <div class="shell">{rows}</div>
  </section>
  <section class="list-closing">
    <div class="shell list-closing-inner">
      <span class="closing-mark" aria-hidden="true">{creeper_svg("")}</span>
      <div><h2>三段时间，继续往下读。</h2><p>在手记之外，INTJ 档案按过去、当下与未来归档，每一则都留下一点可以带走的东西。</p></div>
      <a class="button button-solid" href="intj.html"><span>进入 INTJ 档案</span>{icon("arrow-right", "", 18)}</a>
    </div>
  </section>
</main>
''' + footer_html("", site) + common_foot_html(site, False) + "\n</body>\n</html>\n"
    return doc


def render_intj(site: Dict[str, Any], posts: Sequence[Post]) -> str:
    root = ""
    intj_posts = sort_posts([p for p in posts if p.column == "intj"])
    groups = {axis: [p for p in intj_posts if p.axis == axis] for axis in AXES}
    jump_links = "".join(
        f'<a href="#{axis}" class="jump-link jump-{axis}"><span class="jump-roman">{AXIS_META[axis]["roman"]}</span><span class="jump-zh">{AXIS_META[axis]["zh"]}</span><span class="jump-en">{AXIS_META[axis]["en"]} · {AXIS_META[axis]["verb"]}</span><span class="jump-count">{len(groups[axis]):02d}</span></a>'
        for axis in AXES
    )
    sections: List[str] = []
    for axis in AXES:
        a = AXIS_META[axis]
        items = groups[axis]
        if items:
            rows = "".join(entry_row_html(p, root, idx + 1) for idx, p in enumerate(items))
        else:
            rows = f'<div class="empty-state axis-empty"><span class="empty-creeper" aria-hidden="true">{creeper_svg("")}</span><h3>{a["zh"]}的这一格还空着。</h3><p>不是每一段时间都需要立刻被填满。等它真的发生时，再如实写下来。</p></div>'
        sections.append(f'''
    <section class="axis-section axis-section-{axis}" id="{axis}" aria-labelledby="axis-{axis}-title">
      <header class="axis-head">
        <div class="axis-heading">
          <span class="axis-ornament" aria-hidden="true">{a["roman"]}</span>
          <div>
            <p class="axis-en-line">{a["en"]} <span>·</span> {a["verb"]}</p>
            <h2 id="axis-{axis}-title">{a["zh"]}<span class="axis-painted">{axis_painted[axis]}</span></h2>
          </div>
        </div>
        <p class="axis-lead">{a["desc"]}</p>
      </header>
      <div class="axis-list">{rows}</div>
    </section>''')
    doc = head_html(
        title=f"INTJ 档案 — {site['name']}",
        description="一个 INTJ 的三段时间：过去留档、当下在场、未来预演。不是人格说明书，而是一个人如何理解时间、做出选择、修正自己的公开记录。",
        site=site, root="", page="intj", canonical_path="intj.html",
    ) + header_html("intj", "", site) + f'''
<main id="main">
  <section class="archive-hero">
    <div class="shell">
      <nav class="archive-crumb" aria-label="面包屑"><a href="index.html">首页</a><span aria-hidden="true">/</span><span>INTJ 档案</span></nav>
      <div class="archive-hero-grid">
        <div class="archive-hero-copy">
          <p class="eyebrow eyebrow-light"><span class="eyebrow-rule"></span>INTJ <span class="eyebrow-en">ARCHIVE</span></p>
          <h1><span class="archive-title-cn">INTJ</span><span class="archive-title-zh">档案</span></h1>
          <p class="archive-declaration">不是人格说明书，<br>是一个人如何与时间交手。</p>
        </div>
        <div class="archive-figure" aria-hidden="true">
          <span class="archive-bigword">INTJ</span>
          <div class="archive-portrait-ring">
            <picture><img src="assets/img/avatar-320.webp" width="220" height="220" alt="" loading="lazy"></picture>
          </div>
          <div class="archive-figure-caption"><span>FIG. 02</span><span>ARCHITECT / 建筑师</span></div>
        </div>
      </div>
      <div class="archive-hero-bottom">
        <p class="archive-intro">这里不做人格表演，只留下一个 INTJ 与世界相处的三段时间。<br>把已经发生的写准确，把正在练习的写具体，把尚未抵达的写诚实。</p>
        <nav class="archive-jumps" aria-label="跳转到某一段时间">{jump_links}</nav>
      </div>
    </div>
  </section>

  <div class="archive-body">
    <div class="shell">
      <div class="archive-opening">
        <p class="eyebrow"><span>三段时间</span><span class="eyebrow-en">A WAY OF SEEING TIME</span></p>
        <p class="archive-intro-large">过去是证据，当下是练习，未来是假设。<br>它们不是三个互不相干的地方，而是一个人反复校对的旅程。</p>
      </div>
      {''.join(sections)}
      <aside class="archive-epilogue">
        <div class="epilogue-flower" aria-hidden="true">{creeper_svg("")}</div>
        <div><p class="epilogue-quote">“把已经发生的写准确，<br>让正在发生的被看见。”</p><span class="epilogue-label">INTJ ARCHIVE · 编辑手记</span></div>
        <a class="text-link" href="notes.html"><span>回到日常手记</span>{icon("arrow-right", "", 18)}</a>
      </aside>
    </div>
  </div>
</main>
''' + footer_html("", site) + common_foot_html(site, False) + "\n</body>\n</html>\n"
    return doc


axis_painted = {"past": "来路", "present": "此刻", "future": "远方"}


def render_about(site: Dict[str, Any], posts: Sequence[Post]) -> str:
    root = ""
    notes_count = len([p for p in posts if p.column == "notes"])
    intj_count = len([p for p in posts if p.column == "intj"])
    paragraphs = "".join(f"<p>{E(p)}</p>" for p in site.get("aboutParagraphs", []))
    doc = head_html(
        title=f"关于 — {site['name']}",
        description=site["aboutIntro"],
        site=site, root="", page="about", canonical_path="about.html",
    ) + header_html("about", "", site) + f'''
<main id="main">
  <section class="page-hero about-hero">
    <div class="shell">
      <p class="eyebrow"><span class="eyebrow-rule"></span><span>关于这里</span><span class="eyebrow-slash">/</span><span class="eyebrow-en">ABOUT KULIPA</span></p>
      <div class="about-hero-grid">
        <div class="about-hero-copy">
          <h1>{E(site["aboutTitle"])}</h1>
          <p class="about-lead">{E(site["aboutIntro"])}</p>
          <div class="about-byline">
            <span class="about-byline-mark" aria-hidden="true">{creeper_svg("")}</span>
            <div><span class="about-byline-name">{E(site["name"])}</span><span class="about-byline-role">写作者 <i>/</i> INTJ <i>/</i> 长期主义者</span></div>
          </div>
        </div>
        <figure class="about-portrait">
          <div class="about-portrait-frame">
            <picture>
              <source type="image/webp" srcset="assets/img/avatar-320.webp 1x, assets/img/avatar-640.webp 2x">
              <img src="assets/img/avatar-320.webp" width="320" height="320" alt="苦力怕.KULIPA 的像素建筑师头像" loading="lazy">
            </picture>
            <span class="about-seal" aria-hidden="true">{creeper_svg("")}</span>
          </div>
          <figcaption><span>苦力怕.KULIPA</span><small>PLANTING THOUGHTS, KEEPING TIME.</small></figcaption>
        </figure>
      </div>
    </div>
  </section>

  <section class="about-essay" aria-labelledby="about-essay-title">
    <div class="shell about-essay-grid">
      <aside class="about-side">
        <span class="about-side-num">01</span>
        <h2 id="about-essay-title">写在<br>前面</h2>
        <span class="about-side-en">AN OPEN NOTE</span>
      </aside>
      <div class="about-prose prose">
        {paragraphs}
        <div class="about-pullquote">如果这些文字恰好对你有一点用，我希望那不是因为我说得多么正确，而是因为它让你更愿意相信自己的观察，也更愿意修正自己的判断。</div>
      </div>
    </div>
  </section>

  <section class="about-pillars">
    <div class="shell">
      <div class="about-pillars-head"><p class="eyebrow"><span>这座站的样子</span><span class="eyebrow-en">HOW IT WORKS</span></p><h2>一页纸，三段时间，<br>和一朵像素郁金香。</h2></div>
      <div class="pillars-grid">
        <article class="pillar">
          <span class="pillar-no">A</span><div class="pillar-flower" aria-hidden="true">{creeper_svg("")}</div>
          <h3>名字与标记</h3>
          <p>苦力怕.KULIPA。站标是一朵用像素方块拼成的郁金香，呼应名字里的“苦力怕”与“KULIPA”。头像是蓝色的像素建筑师，也提醒我：理性是一种建造，不是一堵墙。</p>
        </article>
        <article class="pillar">
          <span class="pillar-no">B</span><div class="pillar-time" aria-hidden="true"><span>Ⅰ</span><span>Ⅱ</span><span>Ⅲ</span></div>
          <h3>三段时间</h3>
          <p>手记收录日常的思考；INTJ 档案分成过去、当下与未来。每篇档案末尾都留了一句“可以带走的”，因为记录的意义不只是保存自己，也包括给后来的人一点参照。</p>
        </article>
        <article class="pillar">
          <span class="pillar-no">C</span><div class="pillar-code" aria-hidden="true"><span>&lt;static /&gt;</span><b>MD → HTML</b></div>
          <h3>安静的技术</h3>
          <p>文字在本地写成 Markdown，由一个小型 Python 程序生成纯静态网页，再推送到 GitHub Pages。没有数据库、广告或跟踪脚本，字体随站托管，阅读偏好只留在你的浏览器里。</p>
        </article>
      </div>
      <div class="about-counts"><div><strong>{notes_count:02d}</strong><span>篇手记</span></div><div><strong>{intj_count:02d}</strong><span>篇 INTJ 档案</span></div><div><strong>03</strong><span>种阅读光线</span></div><div><strong>00</strong><span>个跟踪脚本</span></div></div>
    </div>
  </section>

  <section class="about-closing">
    <div class="shell about-closing-inner">
      <span class="closing-mark" aria-hidden="true">{creeper_svg("")}</span>
      <p>谢谢你路过这里。<br>愿你也能找到一种自己的方式，把时间留下来。</p>
      <div class="about-closing-actions"><a class="button button-solid" href="notes.html"><span>从手记开始读</span>{icon("arrow-right", "", 18)}</a><a class="text-link" href="intj.html"><span>打开 INTJ 档案</span>{icon("arrow-right", "", 18)}</a></div>
    </div>
  </section>
</main>
''' + footer_html("", site) + common_foot_html(site, False) + "\n</body>\n</html>\n"
    return doc


def _rewrite_embedded_urls(body_html: str, root: str) -> str:
    """Make author-supplied site-relative links and uploads work on nested URLs."""
    if not root:
        return body_html
    body_html = re.sub(r'((?:href|src)=")(/[^/][^"]*)"', lambda m: m.group(1) + root + m.group(2)[1:] + '"', body_html)
    body_html = re.sub(r'((?:href|src)=")(assets/[^"]*)"', lambda m: m.group(1) + root + m.group(2) + '"', body_html)
    return body_html


def render_article(post: Post, site: Dict[str, Any], siblings: Sequence[Post], *, preview: bool = False) -> str:
    root = "../../"
    body_html = _rewrite_embedded_urls(render_markdown(post.body), root)
    is_intj = post.is_intj
    section_href = f"{root}intj.html#{post.axis}" if is_intj else f"{root}notes.html"
    section_name = "INTJ 档案" if is_intj else "手记"
    if is_intj:
        a = AXIS_META[post.axis]
        eyebrow = f'INTJ 档案 <span class="eyebrow-slash">/</span> {a["zh"]} <span class="eyebrow-en">{a["en"]} · {a["verb"]}</span>'
        category_kicker = f'<span class="entry-axis entry-axis-{post.axis}">{a["roman"]} · {a["zh"]} <span class="axis-mini-en">{a["en"]}</span></span>'
    else:
        eyebrow = f'手记 <span class="eyebrow-slash">/</span> <span class="eyebrow-en">NOTES</span>'
        category_kicker = '<span class="entry-kind">手记 <span>NOTES</span></span>'
    meta_title = f"{post.title} — {section_name} — {site['name']}"
    description = post.excerpt
    canonical_path = post.href
    sample_meta = sample_badge() if post.sample else ""
    updated_meta = f'<span class="article-updated">更新于 {fmt_date(post.updated)}</span>' if post.updated and post.updated != post.date else ""
    tags = tag_list(post, "article-tags")
    sample_note = ""
    if post.sample and site.get("showSampleNotice", True):
        sample_note = f'''
        <aside class="sample-note" aria-label="样稿说明">
          <span class="sample-note-mark" aria-hidden="true">{creeper_svg("")}</span>
          <div><strong>样稿说明 <span>EDITOR'S NOTE</span></strong><p>这是一篇初始示例文字，用来展示版式与记录方式。你可以在本地写作台把它改写成自己的故事，或删除它。</p></div>
        </aside>'''
    if post.takeaway:
        takeaway = f'''
        <aside class="takeaway" aria-label="可带走的一点">
          <div class="takeaway-head"><span class="takeaway-icon" aria-hidden="true">{icon("leaf", "", 22)}</span><span class="takeaway-kicker">可带走的一点</span><span class="takeaway-en">TAKEAWAY</span></div>
          <p>{E(post.takeaway)}</p>
        </aside>'''
    else:
        takeaway = ""

    # Adjacent reading within the same column; never link to a draft.
    peers = [p for p in sort_posts([p for p in siblings if p.status == "published" and p.column == post.column and p.slug != post.slug])]
    if post.status == "published":
        ordered = sort_posts(peers + [post])
    else:
        ordered = sort_posts(peers + [post])
    pos = next((i for i, p in enumerate(ordered) if p.slug == post.slug), 0)
    newer = ordered[pos - 1] if pos > 0 else None
    older = ordered[pos + 1] if pos + 1 < len(ordered) else None

    def neighbor(p: Optional[Post], direction: str) -> str:
        if not p:
            return ""
        is_prev = direction == "prev"
        label = "上一篇" if is_prev else "下一篇"
        hint = "更近的记录" if is_prev else "更早的记录"
        arrow = icon("arrow-left" if is_prev else "arrow-right", "", 20)
        return f'''
          <a class="neighbor neighbor-{direction}" href="{root}{p.href}">
            <span class="neighbor-arrow" aria-hidden="true">{arrow}</span>
            <span class="neighbor-copy"><span class="neighbor-label">{label} <i>·</i> {hint}</span><span class="neighbor-title">{E(p.title)}</span></span>
          </a>'''

    neighbors = neighbor(newer, "prev") + neighbor(older, "next")
    neighbors_html = f'<nav class="neighbors" aria-label="相邻文章">{neighbors}</nav>' if neighbors else ""
    reader_card_meta = f'{fmt_date(post.date)} <i>·</i> 约 {post.minutes} 分钟'
    char_count = len(plain_text(post.body))

    head = head_html(
        title=meta_title,
        description=description,
        site=site,
        root=root,
        page="article",
        og_type="article",
        canonical_path="" if preview else canonical_path,
    ).replace('<head>', '<head>\n<meta name="robots" content="noindex">' if preview else '<head>')

    doc = head + header_html("intj" if is_intj else "notes", root, site) + f'''
<div class="reader-bar" role="toolbar" aria-label="专注阅读工具栏">
  <div class="reader-bar-inner">
    <button class="reader-exit" type="button" data-toggle-reader aria-label="退出阅读模式">{icon("arrow-left", "", 20)}<span>退出阅读</span><kbd>Esc</kbd></button>
    <div class="reader-bar-title"><span class="reader-bar-flower" aria-hidden="true">{creeper_svg("")}</span><span class="reader-bar-text">{E(post.title)}</span></div>
    <div class="reader-bar-actions">
      <span class="reader-percent" data-progress-label>0%</span>
      <button class="reader-care-button" type="button" data-toggle-care aria-pressed="false" title="切换护眼模式">{icon("leaf", "", 18)}<span>护眼</span></button>
      <button class="reader-aa-button" type="button" data-toggle-appearance aria-haspopup="dialog" aria-expanded="false" aria-controls="appearance-panel" aria-label="阅读外观与字号设置" title="阅读外观与字号">Aa</button>
      <button class="reader-export-button" type="button" data-export-images title="把本文导出为分页图片（ZIP）">{icon("download", "", 16)}<span>导出</span></button>
    </div>
  </div>
  <div class="reader-progress-track" aria-hidden="true"><span class="reader-progress-fill" data-progress-fill></span></div>
</div>
<main id="main" class="article-main">
  <article class="article-shell" data-article-slug="{E(post.slug)}">
    <nav class="crumbs" aria-label="面包屑"><a href="{root}index.html">首页</a><span aria-hidden="true">/</span><a href="{section_href}">{section_name}{" · " + AXIS_META[post.axis]["zh"] if is_intj else ""}</a><span aria-hidden="true">/</span><span class="crumb-current">正文</span></nav>
    <header class="article-head">
      <div class="article-kicker"><a class="article-category" href="{section_href}">{category_kicker}</a>{sample_meta}</div>
      {eyebrow_html(eyebrow)}
      <h1 class="article-title">{E(post.title)}</h1>
      <p class="article-deck">{E(post.excerpt)}</p>
      <div class="article-byline">
        <div class="article-author">
          <img class="article-avatar" src="{root}assets/img/avatar-160.webp" width="44" height="44" alt="">
          <div class="article-author-text"><span class="article-author-name">{E(site["name"])}</span><span class="article-meta-line"><time datetime="{E(post.date)}">{fmt_date(post.date)}</time><i>·</i><span>约 {post.minutes} 分钟</span><i>·</i><span>约 {char_count} 字</span>{updated_meta}</span></div>
        </div>
        <div class="article-actions">
          <button class="button reader-enter" type="button" data-toggle-reader aria-label="进入专注阅读模式" title="专注阅读（R）">{icon("book-open", "", 19)}<span>专注阅读</span><kbd>R</kbd></button>
          <button class="button care-toggle" type="button" data-toggle-care aria-pressed="false" title="切换护眼模式">{icon("leaf", "", 19)}<span>护眼</span></button>
          <button class="button export-images" type="button" data-export-images title="把本文导出为分页图片（ZIP）">{icon("download", "", 19)}<span>导出图片</span></button>
        </div>
      </div>
      {tags}
    </header>
    <div class="article-content">
      {sample_note}
      <div class="prose article-prose">{body_html}</div>
      {takeaway}
      <div class="article-end" aria-label="正文结束"><span class="article-end-line"></span><span class="article-end-flower">{creeper_svg("")}</span><span class="article-end-word">完</span><span class="article-end-line"></span></div>
      <div class="article-signature"><span>{E(site["name"])}</span><small>写于 {fmt_date(post.date)} · 收录于 {section_name}</small></div>
      <div class="reader-finish">
        <span class="reader-finish-flower" aria-hidden="true">{creeper_svg("")}</span>
        <p class="reader-finish-title">读到这里，先停一停。</p>
        <p class="reader-finish-text">如果有一句话让你多想了一会儿，那这次阅读就已经值得。</p>
        <button class="button button-solid reader-finish-button" type="button" data-toggle-reader>{icon("book-open", "", 18)}<span>合上这篇 · 退出阅读</span></button>
      </div>
    </div>
  </article>
  <footer class="article-footer">
    <div class="shell">
      <div class="article-return"><a class="text-link" href="{section_href}">{icon("arrow-left", "", 18)}<span>返回{section_name}</span></a></div>
      {neighbors_html}
    </div>
  </footer>
</main>
''' + footer_html(root, site) + common_foot_html(site, True) + "\n</body>\n</html>\n"
    return doc


def eyebrow_html(inner: str) -> str:
    return f'<p class="eyebrow reader-article-eyebrow"><span class="eyebrow-rule"></span>{inner}</p>'


def render_404(site: Dict[str, Any]) -> str:
    # 404 may be served from a nested missing URL; use root-absolute links when
    # the canonical site URL is known, otherwise root-relative fallbacks.
    base_path = "/"
    site_url = _base_url(site)
    if site_url:
        m = re.match(r"^https?://[^/]+(/.*)?$", site_url)
        base_path = (m.group(1) if m and m.group(1) else "/").rstrip("/") + "/"
    root = base_path
    doc = head_html(
        title=f"页面走丢了 — {site['name']}",
        description="这一页没有找到。回到首页，继续慢慢读。",
        site=site, root=root, page="notfound",
    ) + header_html("", root, site) + f'''
<main id="main" class="notfound-main">
  <div class="shell notfound-inner">
    <div class="notfound-flower" aria-hidden="true">{creeper_svg("")}</div>
    <p class="eyebrow"><span>404 <span class="eyebrow-slash">/</span></span><span class="eyebrow-en">A QUIET DETOUR</span></p>
    <h1>这一页，走丢了。</h1>
    <p>也许它从未被写下，也许只是换了一个地址。<br>不妨回到开头，从另一段文字重新读起。</p>
    <div class="notfound-actions"><a class="button button-solid" href="{root}index.html"><span>回到首页</span>{icon("arrow-right", "", 18)}</a><a class="text-link" href="{root}notes.html"><span>翻翻手记</span>{icon("arrow-right", "", 18)}</a></div>
  </div>
</main>
''' + footer_html(root, site) + common_foot_html(site, False) + "\n</body>\n</html>\n"
    return doc
