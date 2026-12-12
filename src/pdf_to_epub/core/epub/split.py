"""Split an intermediate DOCX into EPUB chapters and render their XHTML."""

from __future__ import annotations

import html as html_lib
import re
from typing import Any, cast

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph

from ..docx.images import picture_rids
from ..models import Chapter, ImageAsset
from ..text import (
    is_bare_volume_title,
    leading_title_fragment_count,
    normalize_text,
    normalize_title,
    squash_text,
    trailing_title_fragment_count,
)

_CHAPTER_RE = re.compile(
    r"^(chapter|prologue|epilogue|interlude|part|volume|afterword|foreword"
    r"|cap[ií]tulo|pr[oó]logo|ep[ií]logo|parte|volumen|interludio|arco|tomo)\b"
    r"|^cap(?:\.?\s*\d+|\b)",
    re.IGNORECASE,
)
_NUMBERED_CHAPTER_RE = re.compile(
    r"^(?:cap\.?\s*\d+|cap[ií]tulo\s*\d+|chapter\s*\d+)",
    re.IGNORECASE,
)
_CHAPTER_NUMBER_RE = re.compile(
    r"(?:cap[ií]tulo|chapter|cap\.?)\s*0*(\d+)",
    re.IGNORECASE,
)
_MAX_CHAPTER_TITLE_LEN = 100
_SENTENCE_END = (".", ",", ";", ":", "!", "?")
_DOT_LEADER_RE = re.compile(r"\.{4,}")
_LEADING_QUOTES = "«»\"'“”‘’ \t"
_H1_RE = re.compile(r"^\s*<h1\b.*?</h1>", re.IGNORECASE | re.DOTALL)
_STUB_MAX_CHARS = 1000
_STUB_RATIO = 5
_GENERIC_TITLE_RE = re.compile(
    r"^(cap[ií]tulo|chapter|cap\.?)\s*(\d+|[ivxlcdm]+)$",
    re.IGNORECASE,
)
_SUBTITLE_MAX_CHARS = 80
_SUBTITLE_MAX_WORDS = 10
_SUBTITLE_CAPS_RATIO = 0.6
_SUBTITLE_STARTS = "\"'«“‘-–—(["
_ORDINAL_SUFFIX_RE = re.compile(r" \(\d+\)$")


def chapter_title(text: str) -> str | None:
    """Return the normalized text when it looks like a chapter heading."""
    raw = normalize_text(text)
    if not raw or _DOT_LEADER_RE.search(raw):
        return None
    candidate = raw.lstrip(_LEADING_QUOTES)
    if (
        not candidate
        or len(candidate) > _MAX_CHAPTER_TITLE_LEN
        or not _CHAPTER_RE.match(candidate)
    ):
        return None
    if is_bare_volume_title(candidate):
        return None
    if candidate.endswith(_SENTENCE_END) and not _NUMBERED_CHAPTER_RE.match(candidate):
        return None
    return normalize_title(raw)


def chapter_number(title: str) -> int | None:
    """Extract the chapter number from a title (`Capítulo 01` -> 1)."""
    match = _CHAPTER_NUMBER_RE.search(title)
    if match is None:
        return None
    try:
        return int(match.group(1))
    except ValueError:
        return None


def resolve_split_mode(mode: str, headings: int, pdf_entries: int = 0) -> str:
    """Resolve `auto` to `webnovel` or `book`.

    A usable PDF detection (outline or typography) wins over the DOCX heading count:
    web novels often carry a valid outline even when the intermediate DOCX has many
    heading-like paragraphs.
    """
    if mode in ("book", "webnovel"):
        return mode
    if pdf_entries >= 3:
        return "book"
    return "webnovel" if headings >= 20 else "book"


def _chapter_body(chapter: object) -> str:
    html = getattr(chapter, "html", None)
    if isinstance(html, str):
        return re.sub(r"<[^>]+>", " ", _H1_RE.sub("", html, count=1))
    paragraphs = getattr(chapter, "paragraphs", None)
    if isinstance(paragraphs, list):
        return "\n".join(str(paragraph) for paragraph in paragraphs)
    return ""


def _chapter_has_body(chapter: object) -> bool:
    if _chapter_body(chapter).strip():
        return True
    html = getattr(chapter, "html", None)
    return isinstance(html, str) and ("<img" in html or "<table" in html)


def _chapter_size(chapter: object) -> int:
    return len(_chapter_body(chapter).strip())


def _paragraph_plain(html: str) -> str | None:
    """Return the plain text of a rendered `<p>`, or None for other blocks."""
    if not html.startswith("<p"):
        return None
    text = re.sub(r"<[^>]+>", "", html)
    return normalize_text(html_lib.unescape(text))


def _looks_like_subtitle(text: str) -> bool:
    """Return True for a short title-cased line that can close a generic title."""
    normalized = normalize_text(text)
    if not 3 <= len(normalized) <= _SUBTITLE_MAX_CHARS:
        return False
    if normalized[0] in _SUBTITLE_STARTS:
        return False
    if normalized.endswith((",", ";", ":")):
        return False
    if normalized.casefold().startswith(("http://", "https://", "www.")):
        return False
    words = re.findall(r"[^\W\d_][\w'’\-]*", normalized, re.UNICODE)
    if not words or len(words) > _SUBTITLE_MAX_WORDS or len(words) < 2:
        return False
    capitalized = sum(1 for word in words if word[:1].isupper())
    return capitalized / len(words) >= _SUBTITLE_CAPS_RATIO


def _generic_subtitle(title: str, text: str) -> str | None:
    """Return the subtitle of a generic title, removing a repeated label prefix."""
    match = _GENERIC_TITLE_RE.match(title)
    if match is None:
        return None
    candidate = normalize_text(text)
    prefix = re.compile(
        rf"^\s*{re.escape(match.group(1))}\s*{re.escape(match.group(2))}\b[\s:.\-–—]*",
        re.IGNORECASE,
    )
    candidate = prefix.sub("", candidate, count=1).strip()
    candidate = candidate.rstrip(".").strip()
    if not candidate:
        return ""
    return candidate if _looks_like_subtitle(candidate) else None


def clean_chapter_text(title: str, paragraphs: list[str]) -> tuple[str, list[str]]:
    """Drop title fragments at the start and compose a generic title's subtitle."""
    leading = leading_title_fragment_count(title, paragraphs)
    if leading:
        paragraphs = paragraphs[leading:]
    if paragraphs:
        subtitle = _generic_subtitle(title, paragraphs[0])
        if subtitle is not None:
            if subtitle:
                title = f"{title}: {subtitle}"
            paragraphs = paragraphs[1:]
    return title, paragraphs


def strip_trailing_title(title: str, paragraphs: list[str]) -> list[str]:
    """Remove trailing paragraphs that rebuild the next chapter's title."""
    trailing = trailing_title_fragment_count(title, paragraphs)
    return paragraphs[:-trailing] if trailing else paragraphs


def _clean_html_chapter(title: str, body: list[str]) -> tuple[str, list[str]]:
    """Apply the title cleanup to a rendered chapter body."""
    body = list(body)
    leading: list[str] = []
    for item in body[1 : 1 + 5]:
        plain = _paragraph_plain(item)
        if plain is None:
            break
        leading.append(plain)
    consumed = leading_title_fragment_count(title, leading)
    if consumed:
        del body[1 : 1 + consumed]
    if _GENERIC_TITLE_RE.match(title) and len(body) > 1:
        subtitle = _paragraph_plain(body[1])
        if subtitle is not None:
            composed = _generic_subtitle(title, subtitle)
            if composed is not None:
                if composed:
                    title = f"{title}: {composed}"
                del body[1]
    if body and body[0].startswith("<h1"):
        body[0] = f"<h1>{html_lib.escape(title)}</h1>"
    return title, body


def _renumber(chapters: list[Any]) -> None:
    for index, chapter in enumerate(chapters):
        chapter.order = index  # type: ignore[attr-defined]
        if hasattr(chapter, "file_name"):
            chapter.file_name = f"chapter_{index:04d}.xhtml"  # type: ignore[attr-defined]


def _is_empty_title_duplicate(
    chapter: Any, neighbours: list[Any]
) -> bool:
    if _chapter_has_body(chapter):
        return False
    title = normalize_text(str(getattr(chapter, "title", ""))).casefold()
    for other in neighbours:
        if other is None or not _chapter_has_body(other):
            continue
        if normalize_text(str(getattr(other, "title", ""))).casefold() == title:
            return True
    return False


def _drop_empty_title_duplicates(chapters: list[Any]) -> list[Any]:
    kept: list[Any] = []
    for index, chapter in enumerate(chapters):
        neighbours = [
            chapters[index - 1] if index > 0 else None,
            chapters[index + 1] if index + 1 < len(chapters) else None,
        ]
        if _is_empty_title_duplicate(chapter, neighbours):
            continue
        kept.append(chapter)
    return kept or chapters


def disambiguate_titles(chapters: list[Any]) -> int:
    """Append an ordinal to repeated in-TOC titles and return the rename count.

    The first occurrence keeps the title; the following ones get ` (2)`, ` (3)`, …
    Titles already ending in ` (n)` are never suffixed again, and `in_toc=False`
    chapters (front matter) are left untouched. Only used in `book` mode.
    """
    used = {
        squash_text(str(getattr(chapter, "title", "") or ""))
        for chapter in chapters
        if bool(getattr(chapter, "in_toc", True))
    }
    seen: dict[str, int] = {}
    renamed = 0
    for chapter in chapters:
        if not bool(getattr(chapter, "in_toc", True)):
            continue
        title = str(getattr(chapter, "title", "") or "")
        key = squash_text(title)
        if not key or _ORDINAL_SUFFIX_RE.search(title):
            continue
        if key not in seen:
            seen[key] = 1
            continue
        ordinal = seen[key] + 1
        while squash_text(f"{title} ({ordinal})") in used:
            ordinal += 1
        chapter.title = f"{title} ({ordinal})"
        chapter.renamed_duplicate = True
        html = getattr(chapter, "html", None)
        if isinstance(html, str):
            chapter.html = _H1_RE.sub(
                f"<h1>{html_lib.escape(chapter.title)}</h1>", html, count=1
            )
        used.add(squash_text(chapter.title))
        seen[key] = ordinal
        renamed += 1
    return renamed


def normalize_chapters(chapters: list[Any], *, mode: str = "auto") -> list[Any]:
    """Apply the book/webnovel chapter strategy and renumber the result."""
    resolved = mode
    if resolved == "auto":
        resolved = "webnovel" if len(chapters) >= 20 else "book"
    if resolved != "webnovel":
        chapters = _drop_empty_title_duplicates(chapters)
        disambiguate_titles(chapters)
        _renumber(chapters)
        return chapters

    kept = [chapter for chapter in chapters if _chapter_has_body(chapter)]
    if not kept:
        kept = list(chapters)

    merged: list[Any] = []
    for chapter in kept:
        number = chapter_number(getattr(chapter, "title", ""))
        if merged and number is not None:
            previous = merged[-1]
            previous_number = chapter_number(getattr(previous, "title", ""))
            if previous_number == number:
                previous_size = _chapter_size(previous)
                current_size = _chapter_size(chapter)
                small, large = sorted((previous_size, current_size))
                if small < _STUB_MAX_CHARS and small * _STUB_RATIO < large:
                    if current_size > previous_size:
                        merged[-1] = chapter
                    continue
        merged.append(chapter)
    if not merged:
        merged = kept
    _renumber(merged)
    return merged


def heading_level(paragraph: Paragraph, *, textual: bool = True) -> int:
    """Return the heading level (0 = body paragraph).

    When `textual` is false only Word styles count as headings; this is used when
    the PDF already supplied the chapter list and textual `Capítulo…` paragraphs
    would otherwise duplicate them.
    """
    style_name = ""
    if paragraph.style is not None and paragraph.style.name:
        style_name = paragraph.style.name
    if style_name.startswith("TOC"):
        return 0
    if style_name.startswith("Heading"):
        tail = style_name.split()[-1]
        try:
            return max(1, min(6, int(tail)))
        except ValueError:
            return 1
    if style_name == "Title":
        return 1
    if not textual:
        return 0
    return 1 if chapter_title(paragraph.text) is not None else 0


def _render_paragraph(paragraph: Paragraph, rel_to_file: dict[str, str]) -> str:
    pieces: list[str] = []
    for run in paragraph.runs:
        for rid in picture_rids(run._element):
            file_name = rel_to_file.get(rid)
            if file_name:
                pieces.append(f'<img src="{file_name}" alt=""/>')
        text = run.text
        if not text:
            continue
        escaped = html_lib.escape(text)
        if run.italic:
            escaped = f"<em>{escaped}</em>"
        if run.bold:
            escaped = f"<strong>{escaped}</strong>"
        pieces.append(escaped)
    content = "".join(pieces).strip()
    if not content:
        return ""
    return f"<p>{content}</p>"


def _render_table(table: Table, rel_to_file: dict[str, str]) -> str:
    rows: list[str] = []
    for row in table.rows:
        cells: list[str] = []
        for cell in row.cells:
            content = " ".join(
                _render_paragraph(p, rel_to_file) for p in cell.paragraphs
            ).strip()
            cells.append(f"<td>{content}</td>")
        rows.append("<tr>" + "".join(cells) + "</tr>")
    if not rows:
        return ""
    return "<table>" + "".join(rows) + "</table>"


def split_chapters(
    document: Document,
    assets: list[ImageAsset],
    *,
    fallback_title: str = "Book",
    skip_rel_ids: set[str] | None = None,
    mode: str = "auto",
    textual_headings: bool = True,
) -> list[Chapter]:
    """Split a DOCX into chapters, rendering each body to XHTML.

    `skip_rel_ids` lists image relationships that must not be rendered inline (for
    example, the cover, which is promoted to the EPUB cover page). `mode` selects the
    chapter strategy (`auto`, `book` or `webnovel`).
    """
    skip = skip_rel_ids or set()
    rel_to_file = {
        a.rel_id: a.file_name for a in assets if a.rel_id and a.rel_id not in skip
    }
    chapters: list[Chapter] = []
    chapter_bodies: list[list[str]] = []
    order = 0
    current_title: str | None = None
    body: list[str] = []

    def flush() -> None:
        nonlocal order, current_title, body
        if current_title is None and not body:
            return
        implicit = current_title is None
        title = current_title or fallback_title
        if current_title is not None:
            title, body = _clean_html_chapter(title, body)
        html = "\n".join(body).strip()
        chapters.append(
            Chapter(
                title=title,
                html=html or f"<h1>{html_lib.escape(title)}</h1>",
                file_name=f"chapter_{order:04d}.xhtml",
                order=order,
                in_toc=not implicit,
            )
        )
        chapter_bodies.append(list(body))
        order += 1

    for item in document.iter_inner_content():
        if isinstance(item, Paragraph):
            level = heading_level(item, textual=textual_headings)
            if level == 1:
                heading = normalize_title(item.text) or fallback_title
                if (
                    current_title is not None
                    and heading.casefold() == current_title.casefold()
                ):
                    continue
                flush()
                current_title = heading
                body = [f"<h1>{html_lib.escape(current_title)}</h1>"]
                continue
            if level >= 2:
                heading = normalize_title(item.text)
                if heading:
                    body.append(f"<h{level}>{html_lib.escape(heading)}</h{level}>")
                continue
            rendered = _render_paragraph(item, rel_to_file)
            if rendered:
                body.append(rendered)
        elif isinstance(item, Table):
            rendered_table = _render_table(item, rel_to_file)
            if rendered_table:
                body.append(rendered_table)

    flush()

    for index in range(len(chapters) - 1):
        body = chapter_bodies[index]
        trail: list[str] = []
        for item in reversed(body[1:]):
            plain = _paragraph_plain(item)
            if plain is None:
                break
            trail.append(plain)
            if len(trail) >= 3:
                break
        trail.reverse()
        trailing = trailing_title_fragment_count(chapters[index + 1].title, trail)
        if trailing:
            del body[len(body) - trailing :]
            html = "\n".join(body).strip()
            if html:
                chapters[index].html = html

    normalized = cast(list[Chapter], normalize_chapters(chapters, mode=mode))
    if len(normalized) == 1:
        normalized[0].in_toc = True
    return normalized
