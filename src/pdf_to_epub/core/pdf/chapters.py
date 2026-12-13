"""Detect chapter boundaries directly in the PDF.

Most PDFs expose chapter starts as a real outline (`doc.get_toc()`). Some light
novels render the chapter title as an image and keep an invisible text layer behind
it; `pdf2docx` drops that layer, so the DOCX has no heading. This module recovers
those boundaries from the PDF text blocks that overlap an image.

It also recognizes textual title patterns (`C1 - …`, `Capítulo N`, `Prólogo`,
`Personajes`…) when the PDF has no outline, and normalizes every detected title.
"""

from __future__ import annotations

import math
import re
import statistics
from collections import Counter
from pathlib import Path

import pymupdf

from ..epub.split import chapter_title
from ..models import PdfChapterStart
from ..text import (
    fold_text,
    is_bare_volume_title,
    is_page_number,
    normalize_text,
    normalize_title,
    squash_text,
)

_OUTLINE_SKIP_RE = re.compile(
    r"^(cover|title\s*page|table\s*of\s*contents|contents|sumario|copyright|dedication"
    r"|portada|portadilla|cubrir|índice|indice|créditos|creditos|ilustraciones"
    r"|dedicatoria)\b",
    re.IGNORECASE,
)
_TOC_HEADER_RE = re.compile(
    r"^(tabla\s+de\s+contenido|contenido|índice|indice|table\s+of\s+contents"
    r"|contents|sumario)\b",
    re.IGNORECASE,
)
_TOC_LINE_RE = re.compile(
    r"(?:\.{3,}|·{2,}|…{2,})\s*(?:\d{1,4}|[ivxlcdm]{1,7})\s*$",
    re.IGNORECASE,
)
_MIN_OVERLAP_RATIO = 0.5
_MIN_OUTLINE_ENTRIES = 2

_MIN_HEADING_DELTA = 1.5
_MIN_HEADING_RATIO = 1.4
_MIN_LARGE_RATIO = 0.6
_TOP_BAND = 0.35
_MIN_HEADING_CHARS = 2
_MAX_HEADING_CHARS = 200
_REPEAT_RATIO = 0.2
_REPEAT_MIN = 3
_MIN_PAGE_BODY_CHARS = 120
_PATTERN_SIZE_RATIO = 1.10
_MAX_LABEL_CHARS = 70
_LABEL_PHRASE_TOP_BAND = 0.20
_LABEL_PHRASE_MAX_PRIOR_BODY = 50
_BODY_SIZE_RATIO = 1.2
_BAND_TOP_RATIO = 0.05
_BAND_BOTTOM_RATIO = 0.95
_MAX_GROUP_LINES = 3
_GROUP_SIZE_DELTA = 1.0
_GROUP_SIZE_DELTA_TALL = 5.0
_GROUP_GAP_RATIO = 1.6
_FRONT_MATTER_RE = re.compile(
    r"^(autor|author|ilustrador|illustrator|traductor|translator|editorial"
    r"|colección|coleccion|diseño|diseno|maquetación|maquetacion)\b",
    re.IGNORECASE,
)
_LABEL_RE = re.compile(
    r"^(pr[oó]logo|prologue|ep[ií]logo|epilogue|interludio|interlude|sinopsis"
    r"|personajes|cortes[ií]a|palabras\s+del\s+autor|historias?\s+cortas?\s+extra"
    r"|agradecimientos|afterword|foreword|extra\b)\b",
    re.IGNORECASE,
)
_LABEL_SEPARATOR_RE = re.compile(r"^\s*[:|·–—.]")
_LABEL_ORDINAL_RE = re.compile(r"^\s*\d{1,3}(?=$|\s|[:|·–—.])")
_PATTERN_RE = re.compile(
    r"^[\s«“\"'‘¿¡(\[]*"
    r"(?:c\s*\d+\s*[-–—:.]\s+\S"
    r"|cap[ií]tulo\b|chapter\b|cap\.?\s*\d+\b"
    r"|\d{1,3}\.\s+\S"
    r"|pr[oó]logo\b|prologue\b|ep[ií]logo\b|epilogue\b|interludio\b|interlude\b"
    r"|sinopsis\b|personajes\b|cortes[ií]a\b|palabras\s+del\s+autor\b"
    r"|historias?\s+cortas?\s+extra\b|agradecimientos\b|afterword\b|foreword\b"
    r"|parte\s+\d+\b|part\s+\d+\b|extra\b"
    r"|(?:arco|tomo|volumen|volume)\s+(?:\d+|[ivxlcdm]+)\s*[-–—:]\s*\S)",
    re.IGNORECASE,
)
_GENERIC_TITLE_RE = re.compile(
    r"^(?:cap[ií]tulo|chapter|cap\.?)\s*(?:\d+|[ivxlcdm]+)$",
    re.IGNORECASE,
)
_GROUPED_MARK_RE = re.compile(
    r"\b(?:(?:cap[ií]tulo|chapter|cap)\s*(?:\d+|[ivxlcdm]+)"
    r"|ep[ií]logo|epilogue|pr[oó]logo|prologue|interludio|interlude)\b",
    re.IGNORECASE,
)
_EXPANSION_EXCLUDE_RE = re.compile(
    r"^(?:parte|part|arco|tomo|volumen|volume)\s+\d+$", re.IGNORECASE
)
_CHAPTER_TITLE_RE = re.compile(
    r"\b(?:cap[ií]tulo|chapter|cap\.?)\s*(?:\d+|[ivxlcdm]+)\b",
    re.IGNORECASE,
)


class _Line:
    """A text line reduced to the fields chapter detection needs."""

    __slots__ = ("text", "size", "bold", "y0", "spans")

    def __init__(
        self,
        text: str,
        size: float,
        bold: bool,
        y0: float,
        spans: list[tuple[float, bool, str]],
    ) -> None:
        self.text = text
        self.size = size
        self.bold = bold
        self.y0 = y0
        self.spans = spans


def _read_outline(doc: pymupdf.Document) -> list[PdfChapterStart]:
    """Return level-1 outline entries, or an empty list when there is no useful TOC."""
    try:
        entries = doc.get_toc(simple=True)
    except Exception:  # noqa: BLE001 - broken outline should not break conversion
        return []
    metadata_title = squash_text(doc.metadata.get("title") or "")
    chapters: list[PdfChapterStart] = []
    seen: set[tuple[int, str]] = set()
    parent_title = ""
    parent_is_chapter = False
    for level, raw_title, page in entries:
        title = normalize_title(raw_title or "")
        if level == 1:
            parent_title = title
            parent_is_chapter = bool(_CHAPTER_TITLE_RE.search(title))
            if not title or _OUTLINE_SKIP_RE.match(title):
                continue
        elif level == 2:
            if not (
                parent_is_chapter
                and parent_title
                and _CHAPTER_TITLE_RE.search(title)
            ):
                continue
        else:
            continue
        if not title or _OUTLINE_SKIP_RE.match(title):
            continue
        if metadata_title and squash_text(title) == metadata_title:
            continue
        if is_bare_volume_title(title):
            continue
        if not isinstance(page, int) or page < 1 or page > doc.page_count:
            continue
        key = (page, title.casefold())
        if key in seen:
            continue
        seen.add(key)
        chapters.append(PdfChapterStart(page=page, title=title, source="outline"))
    if len(chapters) < _MIN_OUTLINE_ENTRIES:
        return []
    return _refine_outline(doc, chapters)


def _image_boxes(page: pymupdf.Page) -> list[tuple[float, float, float, float]]:
    boxes: list[tuple[float, float, float, float]] = []
    for block in page.get_text("dict")["blocks"]:
        if block.get("type") != 1:
            continue
        x0, y0, x1, y1 = block["bbox"]
        boxes.append((x0, y0, x1, y1))
    return boxes


def _overlaps_image(
    box: tuple[float, float, float, float],
    image_boxes: list[tuple[float, float, float, float]],
) -> bool:
    x0, y0, x1, y1 = box
    area = max(0.0, x1 - x0) * max(0.0, y1 - y0)
    if area <= 0:
        return False
    for ix0, iy0, ix1, iy1 in image_boxes:
        width = max(0.0, min(x1, ix1) - max(x0, ix0))
        height = max(0.0, min(y1, iy1) - max(y0, iy0))
        if width * height / area >= _MIN_OVERLAP_RATIO:
            return True
    return False


def is_toc_page(page: pymupdf.Page) -> bool:
    """Return True for index/TOC pages (dot leaders or a TOC header)."""
    lines = [" ".join(line.split()) for line in page.get_text().splitlines() if line.strip()]
    closers = sum(1 for line in lines if _TOC_LINE_RE.search(line))
    if closers >= 3:
        return True
    return any(_TOC_HEADER_RE.match(line) for line in lines[:6])


def _read_hidden(doc: pymupdf.Document) -> list[PdfChapterStart]:
    """Find chapter titles hidden behind an image (image-covered text layer)."""
    chapters: list[PdfChapterStart] = []
    for page_index, page in enumerate(doc, start=1):
        if is_toc_page(page):
            continue
        image_boxes = _image_boxes(page)
        if not image_boxes:
            continue
        for block in page.get_text("blocks"):
            x0, y0, x1, y1, raw_text, _block_no, block_type = block
            if block_type != 0:
                continue
            title = chapter_title(raw_text)
            if title is None:
                continue
            if not _overlaps_image((x0, y0, x1, y1), image_boxes):
                continue
            chapters.append(
                PdfChapterStart(
                    page=page_index, title=normalize_title(title), source="hidden"
                )
            )
            break
    return chapters


def _body_size(doc: pymupdf.Document) -> float:
    """Return the median line size: body lines outnumber headings."""
    sizes: list[float] = []
    for page in doc:
        for block in page.get_text("dict")["blocks"]:
            if block.get("type") != 0:
                continue
            for line in block["lines"]:
                spans = [span for span in line["spans"] if span["text"].strip()]
                total = sum(len(span["text"]) for span in spans)
                if total:
                    weighted = sum(span["size"] * len(span["text"]) for span in spans)
                    sizes.append(weighted / total)
    if not sizes:
        return 0.0
    return float(statistics.median(sizes))


def _line_info(line: dict) -> _Line | None:
    spans = [span for span in line["spans"] if span["text"].strip()]
    if not spans:
        return None
    text = " ".join(span["text"].strip() for span in spans)
    return _Line(
        text=text,
        size=max(float(span["size"]) for span in spans),
        bold=any(int(span.get("flags", 0)) & 16 for span in spans),
        y0=float(line["bbox"][1]),
        spans=[
            (
                float(span["size"]),
                bool(int(span.get("flags", 0)) & 16),
                span["text"],
            )
            for span in spans
        ],
    )


def _is_heading_line(line: _Line, body: float) -> bool:
    return line.bold or line.size >= body * _PATTERN_SIZE_RATIO


def _join_title_lines(left: str, right: str) -> str:
    """Join two wrapped title lines, repairing a word split across the break."""
    left = normalize_text(left)
    right = normalize_text(right)
    if not left:
        return right
    if not right:
        return left
    if left.endswith("-"):
        return left[:-1] + right
    last_token = left.rsplit(" ", 1)[-1].strip("([«“‘\"'¡¿")
    first_token = right.split(" ", 1)[0]
    if (
        first_token in {"a", "e", "o"}
        and len(last_token) >= 4
        and last_token[-1].isalpha()
        and last_token[-1].casefold() not in "aeiouáéíóúü"
    ):
        return left + right
    return f"{left} {right}"


def _can_group(previous: _Line, current: _Line, body: float) -> bool:
    delta = abs(previous.size - current.size)
    close_size = delta <= _GROUP_SIZE_DELTA or (
        previous.size >= body * _PATTERN_SIZE_RATIO
        and current.size >= body * _PATTERN_SIZE_RATIO
        and delta <= _GROUP_SIZE_DELTA_TALL
    )
    close_gap = current.y0 - previous.y0 <= _GROUP_GAP_RATIO * max(
        previous.size, current.size
    )
    return close_size and close_gap


def _page_lines(page: pymupdf.Page) -> list[_Line]:
    lines: list[_Line] = []
    for block in page.get_text("dict")["blocks"]:
        if block.get("type") != 0:
            continue
        for line in block["lines"]:
            info = _line_info(line)
            if info is not None:
                lines.append(info)
    return lines


def _page_body_chars(lines: list[_Line], body: float, page_height: float) -> int:
    """Count body-sized text outside the header/footer bands."""
    return sum(
        len(line.text)
        for line in lines
        if line.size < body * _BODY_SIZE_RATIO
        and _BAND_TOP_RATIO * page_height < line.y0 < _BAND_BOTTOM_RATIO * page_height
    )


def _prior_body_chars(
    lines: list[_Line], line: _Line, body: float, page_height: float
) -> int:
    """Count body-sized text above `line` on the same page.

    A section label that opens a page has no body above it; the first line of a
    paragraph buried in a note has plenty (spec 20).
    """
    return sum(
        len(other.text)
        for other in lines
        if other.y0 < line.y0
        and other.size < body * _BODY_SIZE_RATIO
        and _BAND_TOP_RATIO * page_height < other.y0 < _BAND_BOTTOM_RATIO * page_height
    )


def _candidate_line(
    line: _Line, body: float, page_height: float
) -> tuple[str, float, float] | None:
    if line.y0 > page_height * _TOP_BAND:
        return None
    text = normalize_text(line.text)
    if not text or len(text) < _MIN_HEADING_CHARS or len(text) > _MAX_HEADING_CHARS:
        return None
    if _FRONT_MATTER_RE.match(fold_text(text)):
        return None
    if is_page_number(text) or text.casefold().startswith(("http://", "https://", "www.")):
        return None
    total = sum(len(span_text) for _size, _bold, span_text in line.spans)
    large_chars = sum(
        len(span_text)
        for size, bold, span_text in line.spans
        if size >= body * _MIN_HEADING_RATIO
        or (size >= body + _MIN_HEADING_DELTA and bold)
    )
    if total == 0 or large_chars / total < _MIN_LARGE_RATIO:
        return None
    large = line.size >= body * _MIN_HEADING_RATIO or (
        line.size >= body + _MIN_HEADING_DELTA and line.bold
    )
    if not large:
        return None
    return text, line.size, line.y0


def _read_typography(doc: pymupdf.Document) -> list[PdfChapterStart]:
    """Detect headings by font size and position when the PDF has no outline."""
    body = _body_size(doc)
    if body <= 0:
        return []
    candidates: list[tuple[int, str]] = []
    for page_index, page in enumerate(doc, start=1):
        if is_toc_page(page):
            continue
        lines = _page_lines(page)
        page_height = float(page.rect.height)
        if _page_body_chars(lines, body, page_height) < _MIN_PAGE_BODY_CHARS:
            continue
        groups: list[list[_Line]] = []
        for line in lines:
            candidate = _candidate_line(line, body, page_height)
            if candidate is not None:
                if groups and _can_group(groups[-1][-1], line, body):
                    groups[-1].append(line)
                else:
                    groups.append([line])
                continue
            # A subtitle can be smaller than the headline but still title-sized.
            if (
                groups
                and _is_heading_line(line, body)
                and line.y0 <= page_height * _TOP_BAND
                and _can_group(groups[-1][-1], line, body)
            ):
                groups[-1].append(line)
        seen: set[str] = set()
        for group in groups:
            title = group[0].text
            for line in group[1:]:
                title = _join_title_lines(title, line.text)
            title = normalize_title(title)
            if not title or len(title) > _MAX_HEADING_CHARS:
                continue
            key = title.casefold()
            if key in seen:
                continue
            seen.add(key)
            candidates.append((page_index, title))
    return _drop_repeated_titles(
        [
            PdfChapterStart(page=page, title=title, source="typography")
            for page, title in candidates
        ],
        doc.page_count,
    )


def _label_kind(text: str) -> str | None:
    """Classify a label line as `bare` (label or label + subtitle) or `phrase`.

    `Personajes`, `Extra 1` and `Extra: Kimberley…` are section labels; a label
    followed by a word without a separator (`Personajes principales…`) is the first
    line of a body paragraph that happens to start with one (spec 20).
    """
    folded = fold_text(text)
    match = _LABEL_RE.match(folded)
    if match is None:
        return None
    rest = folded[match.end() :]
    if not rest.strip():
        return "bare"
    if _LABEL_SEPARATOR_RE.match(rest) or _LABEL_ORDINAL_RE.match(rest):
        return "bare"
    return "phrase"


def _pattern_gate(
    line: _Line,
    text: str,
    body: float,
    page_chars: int,
    page_height: float,
    prior_body: int,
) -> bool:
    folded = fold_text(text)
    heading = line.bold or line.size >= body * _PATTERN_SIZE_RATIO
    label = _label_kind(line.text)
    if label is not None and len(text) <= _MAX_LABEL_CHARS:
        if label == "bare":
            return (
                heading
                or page_chars < _MIN_PAGE_BODY_CHARS
                or prior_body == 0
            )
        return (
            heading
            and line.y0 <= page_height * _LABEL_PHRASE_TOP_BAND
            and prior_body < _LABEL_PHRASE_MAX_PRIOR_BODY
        )
    stripped = text.strip()
    if stripped.startswith("[") and stripped.endswith("]"):
        return False
    if is_bare_volume_title(text):
        return False
    if re.match(r"^\d{1,3}\.\s+\S", folded):
        if len(text) < 8 or len(text.split()) < 2:
            return False
    if _FRONT_MATTER_RE.match(folded):
        return False
    if _TOC_HEADER_RE.match(folded) or is_page_number(text):
        return False
    return heading or page_chars < _MIN_PAGE_BODY_CHARS


def _read_patterns(doc: pymupdf.Document) -> list[PdfChapterStart]:
    """Detect explicit title patterns regardless of the body font size."""
    body = _body_size(doc)
    if body <= 0:
        return []
    chapters: list[PdfChapterStart] = []
    for page_index, page in enumerate(doc, start=1):
        if is_toc_page(page):
            continue
        page_height = float(page.rect.height)
        lines = _page_lines(page)
        page_chars = _page_body_chars(lines, body, page_height)
        top = [line for line in lines if line.y0 <= page_height * _TOP_BAND]
        groups: list[list[_Line]] = []
        for line in top:
            if _PATTERN_RE.match(fold_text(line.text)):
                if groups and _can_group(groups[-1][-1], line, body):
                    groups[-1].append(line)
                else:
                    groups.append([line])
                continue
            if (
                groups
                and len(groups[-1]) < _MAX_GROUP_LINES
                and _is_heading_line(line, body)
                and _can_group(groups[-1][-1], line, body)
            ):
                groups[-1].append(line)
        for group in groups:
            title = group[0].text
            for line in group[1:]:
                title = _join_title_lines(title, line.text)
            title = normalize_title(title)
            if not title or len(title) < 2 or len(title) > _MAX_HEADING_CHARS:
                continue
            if _OUTLINE_SKIP_RE.match(title):
                continue
            prior_body = _prior_body_chars(lines, group[0], body, page_height)
            if not _pattern_gate(
                group[0], title, body, page_chars, page_height, prior_body
            ):
                continue
            chapters.append(
                PdfChapterStart(page=page_index, title=title, source="pattern")
            )
    return _drop_repeated_titles(chapters, doc.page_count)


def _drop_repeated_titles(
    chapters: list[PdfChapterStart], page_count: int
) -> list[PdfChapterStart]:
    counts = Counter(item.title.casefold() for item in chapters)
    limit = max(_REPEAT_MIN, math.ceil(page_count * _REPEAT_RATIO))
    return [item for item in chapters if counts[item.title.casefold()] < limit]


def _dedupe_nearby_labels(
    chapters: list[PdfChapterStart],
) -> list[PdfChapterStart]:
    """Drop a repeated label on an adjacent page (running header of a section)."""
    kept: list[PdfChapterStart] = []
    last_page: dict[str, int] = {}
    for item in chapters:
        if _LABEL_RE.match(fold_text(item.title)):
            key = squash_text(item.title)
            previous = last_page.get(key)
            if previous is not None and item.page - previous <= 5:
                continue
            last_page[key] = item.page
        kept.append(item)
    return kept


def _drop_cover_title(
    chapters: list[PdfChapterStart],
) -> list[PdfChapterStart]:
    """Drop a title-page detection that shares its page with a front-matter label."""
    if not chapters:
        return chapters
    first = chapters[0]
    folded = fold_text(first.title)
    if first.source != "typography" or _LABEL_RE.match(folded):
        return chapters
    if _PATTERN_RE.match(folded):
        return chapters
    if any(
        item.page == first.page
        and item.source == "pattern"
        and _LABEL_RE.match(fold_text(item.title))
        for item in chapters[1:]
    ):
        return chapters[1:]
    return chapters


def _merge_detected(
    typography: list[PdfChapterStart], patterns: list[PdfChapterStart]
) -> list[PdfChapterStart]:
    """Merge both detectors, keeping the longer title for the same page."""
    merged: list[PdfChapterStart] = []
    for item in [*typography, *patterns]:
        key = squash_text(item.title)
        replaced = False
        for index, existing in enumerate(merged):
            if existing.page != item.page:
                continue
            existing_key = squash_text(existing.title)
            if not key or not existing_key:
                continue
            if key == existing_key:
                if item.source == "typography":
                    merged[index] = item
                replaced = True
                break
            if key.startswith(existing_key) or existing_key.startswith(key):
                if len(key) > len(existing_key) or (
                    len(key) == len(existing_key) and item.source == "typography"
                ):
                    merged[index] = item
                replaced = True
                break
        if not replaced:
            merged.append(item)
    merged.sort(key=lambda item: item.page)
    merged = _drop_cover_title(merged)
    return _dedupe_nearby_labels(merged)


def _pattern_for_page(
    patterns: list[PdfChapterStart], page: int, title: str
) -> PdfChapterStart | None:
    key = squash_text(title)
    pages = [page, page - 1, page + 1] if title.startswith("[") else [page]
    for candidate_page in pages:
        for pattern in patterns:
            if pattern.page != candidate_page:
                continue
            if squash_text(pattern.title) == key:
                return pattern
    generic = _GENERIC_TITLE_RE.match(title) or title.startswith("[")
    for candidate_page in pages:
        for pattern in patterns:
            if pattern.page != candidate_page:
                continue
            pattern_key = squash_text(pattern.title)
            if generic or pattern_key.startswith(key):
                return pattern
    return None


def _is_grouped_title(title: str) -> bool:
    return len(_GROUPED_MARK_RE.findall(title)) >= 2


def _refine_outline(
    doc: pymupdf.Document, chapters: list[PdfChapterStart]
) -> list[PdfChapterStart]:
    """Replace generic outline titles and expand entries that group chapters."""
    patterns = _read_patterns(doc)
    if not patterns:
        return chapters
    by_page: dict[int, list[PdfChapterStart]] = {}
    for pattern in patterns:
        by_page.setdefault(pattern.page, []).append(pattern)

    refined: list[PdfChapterStart] = []
    for index, chapter in enumerate(chapters):
        if _is_grouped_title(chapter.title):
            end_page = (
                chapters[index + 1].page - 1
                if index + 1 < len(chapters)
                else doc.page_count
            )
            hits = [
                pattern
                for pattern in patterns
                if chapter.page <= pattern.page <= end_page
                and not _EXPANSION_EXCLUDE_RE.match(pattern.title)
                and not re.match(r"^\d{1,3}\.\s+\S", pattern.title)
            ]
            hits = _merge_detected([], hits)
            if len(hits) >= 2:
                refined.extend(
                    PdfChapterStart(page=hit.page, title=hit.title, source="outline")
                    for hit in hits
                )
                continue
        replacement = _pattern_for_page(patterns, chapter.page, chapter.title)
        if replacement is not None:
            refined.append(
                PdfChapterStart(
                    page=chapter.page,
                    title=replacement.title,
                    source="outline",
                )
            )
            continue
        refined.append(chapter)

    deduped: list[PdfChapterStart] = []
    seen: set[tuple[int, str]] = set()
    for chapter in refined:
        key = (chapter.page, squash_text(chapter.title))
        if key in seen:
            continue
        seen.add(key)
        deduped.append(chapter)
    return deduped


def read_pdf_chapters(
    pdf_path: str | Path, *, allow_hidden: bool = True
) -> list[PdfChapterStart]:
    """Return chapter starts detected in the PDF.

    The outline wins when it has at least two level-1 entries. Otherwise, and only
    when ``allow_hidden`` is true, explicit title patterns and typography are merged
    and, if they yield fewer than three chapters, image-covered text blocks are used
    as a last resort.
    """
    try:
        with pymupdf.open(str(pdf_path)) as doc:
            outline = _read_outline(doc)
            if outline:
                return outline
            if not allow_hidden:
                return []
            merged = _merge_detected(_read_typography(doc), _read_patterns(doc))
            if len(merged) >= 3:
                return merged
            hidden = _read_hidden(doc)
            if hidden:
                return hidden
            return merged
    except Exception:  # noqa: BLE001 - best effort; conversion can continue without it
        return []
