"""A tiny, dependency-free Markdown renderer for KULIPA notes.

Supported: headings, paragraphs, bold, italic, strikethrough, inline code,
fenced code blocks, block quotes, ordered / unordered lists, links, images,
horizontal rules. Raw HTML is always escaped. Markdown is treated as trusted
author input for links, but unsafe URL schemes are rejected anyway.
"""

from __future__ import annotations

import html
import re
from typing import List


_SAFE_URL = re.compile(r"^(?:https?://|mailto:|#|/|\.{0,2}/|[A-Za-z0-9_\-]+(?:[./]|$))", re.I)
_UNSAFE_SCHEME = re.compile(r"^[a-z][a-z0-9+.-]*:", re.I)
_CODE_SPAN = re.compile(r"`([^`\n]+)`")
_IMAGE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+&quot;([^&]*?)&quot;)?\)")
_LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)(?:\s+&quot;([^&]*?)&quot;)?\)")
_STRONG = re.compile(r"\*\*(.+?)\*\*|__(.+?)__")
_STRIKE = re.compile(r"~~(.+?)~~")
_EM = re.compile(r"(?<![*\w])\*([^*\n]+?)\*(?!\*)")


def _safe_url(url: str) -> bool:
    decoded = html.unescape(url).strip()
    if not decoded or any(ch in decoded for ch in "\r\n\t"):
        return False
    if _UNSAFE_SCHEME.match(decoded):
        return bool(re.match(r"^(?:https?|mailto):", decoded, re.I))
    return bool(_SAFE_URL.match(decoded))


def render_inline(text: str) -> str:
    """Render inline Markdown. All literal HTML is escaped."""
    tokens: List[str] = []

    def stash_code(match: re.Match) -> str:
        tokens.append("<code>" + html.escape(match.group(1), quote=False) + "</code>")
        return f"\x02{len(tokens) - 1}\x03"

    text = _CODE_SPAN.sub(stash_code, text)
    text = html.escape(text, quote=True)

    def image(match: re.Match) -> str:
        alt, src, title = match.group(1), html.unescape(match.group(2)), match.group(3)
        if not _safe_url(src):
            return match.group(0)
        title_attr = f' title="{title}"' if title else ""
        # src is re-escaped because group 2 was unescaped for scheme validation.
        return f'<img src="{html.escape(src, quote=True)}" alt="{alt}"{title_attr} loading="lazy" decoding="async">'

    def link(match: re.Match) -> str:
        label, href, title = match.group(1), html.unescape(match.group(2)), match.group(3)
        if not _safe_url(href):
            return match.group(0)
        href_attr = html.escape(href, quote=True)
        external = bool(re.match(r"^https?://", href, re.I))
        extra = ' target="_blank" rel="noopener noreferrer"' if external else ""
        if external:
            label = label + '<span class="ext-arrow" aria-hidden="true">↗</span>'
        title_attr = f' title="{title}"' if title else ""
        return f'<a href="{href_attr}"{title_attr}{extra}>{label}</a>'

    text = _IMAGE.sub(image, text)
    text = _LINK.sub(link, text)
    text = _STRONG.sub(lambda m: "<strong>" + (m.group(1) or m.group(2)) + "</strong>", text)
    text = _STRIKE.sub(r"<del>\1</del>", text)
    text = _EM.sub(r"<em>\1</em>", text)
    text = text.replace("  \n", "<br>\n")

    def restore(match: re.Match) -> str:
        return tokens[int(match.group(1))]

    return re.sub("\x02(\\d+)\x03", restore, text)


_UL = re.compile(r"^(\s*)[-+*]\s+(.*)$")
_OL = re.compile(r"^(\s*)(\d+)[.)]\s+(.*)$")
_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_HR = re.compile(r"^\s*(?:(?:\*\s*){3,}|(?:-\s*){3,}|(?:_\s*){3,})$")
_FENCE = re.compile(r"^\s*(```+|~~~+)\s*([A-Za-z0-9_+-]*)\s*$")


def render_markdown(markdown: str) -> str:
    lines = markdown.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out: List[str] = []
    paragraph: List[str] = []

    def flush_paragraph() -> None:
        if paragraph:
            out.append("<p>" + render_inline("\n".join(paragraph)) + "</p>")
            paragraph.clear()

    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]

        fence = _FENCE.match(line)
        if fence:
            flush_paragraph()
            marker = fence.group(1)[0]
            length = len(fence.group(1))
            lang = re.sub(r"[^A-Za-z0-9_-]", "", fence.group(2))
            code: List[str] = []
            i += 1
            while i < n and not re.match(r"^\s*" + re.escape(marker) + "{" + str(length) + r",}\s*$", lines[i]):
                code.append(lines[i])
                i += 1
            i += 1  # closing fence (or end of document)
            cls = f' class="language-{lang}"' if lang else ""
            out.append(f"<pre><code{cls}>" + html.escape("\n".join(code), quote=False) + "</code></pre>")
            continue

        if not line.strip():
            flush_paragraph()
            i += 1
            continue

        heading = _HEADING.match(line)
        if heading:
            flush_paragraph()
            level = max(2, min(4, len(heading.group(1))))
            out.append(f"<h{level}>" + render_inline(heading.group(2)) + f"</h{level}>")
            i += 1
            continue

        if _HR.match(line):
            flush_paragraph()
            out.append("<hr>")
            i += 1
            continue

        if re.match(r"^\s*>", line):
            flush_paragraph()
            quoted: List[str] = []
            while i < n and re.match(r"^\s*>", lines[i]):
                stripped = re.sub(r"^\s*>\s?", "", lines[i], count=1)
                quoted.append(stripped)
                i += 1
            out.append("<blockquote>" + render_markdown("\n".join(quoted)) + "</blockquote>")
            continue

        ul = _UL.match(line)
        ol = _OL.match(line)
        if ul or ol:
            flush_paragraph()
            ordered = ol is not None
            items: List[str] = []
            start = int(ol.group(2)) if ol else 1
            pattern = _OL if ordered else _UL
            while i < n:
                current = lines[i]
                m = pattern.match(current)
                if not m:
                    # A lazy continuation line directly after a list item.
                    if current.strip() and not _HEADING.match(current) and not _HR.match(current) and not _FENCE.match(current) and not re.match(r"^\s*>", current) and current.startswith((" ", "\t")):
                        if items:
                            items[-1] += " " + current.strip()
                        i += 1
                        continue
                    break
                content = m.group(3) if ordered else m.group(2)
                items.append(content)
                i += 1
                while i < n and lines[i].strip() and lines[i].startswith((" ", "\t")) and not pattern.match(lines[i]):
                    items[-1] += " " + lines[i].strip()
                    i += 1
            tag = "ol" if ordered else "ul"
            start_attr = f' start="{start}"' if ordered and start != 1 else ""
            out.append(f"<{tag}{start_attr}>" + "".join("<li>" + render_inline(item) + "</li>" for item in items) + f"</{tag}>")
            continue

        paragraph.append(line.strip())
        i += 1

    flush_paragraph()
    return "\n".join(out)


def plain_text(markdown: str) -> str:
    """Approximate readable text for excerpts, search and reading time."""
    text = markdown.replace("\r\n", "\n")
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"^\s{0,3}(?:#{1,6}|>+|[-+*]|\d+[.)])\s*", "", text, flags=re.M)
    text = re.sub(r"[*_~`]+", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def reading_minutes(markdown: str) -> int:
    text = plain_text(markdown)
    cjk = len(re.findall(r"[\u3400-\u9fff]", text))
    latin_words = len(re.findall(r"[A-Za-z0-9]+(?:['-][A-Za-z0-9]+)*", text))
    minutes = cjk / 360 + latin_words / 220
    return max(1, int(minutes + 0.5))

if __name__ == "__main__":  # pragma: no cover
    import sys
    print(render_markdown(sys.stdin.read()))