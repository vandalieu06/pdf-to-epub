"""Detect chapter boundaries directly in the PDF.

Most PDFs expose chapter starts as a real outline (`doc.get_toc()`). Some light
novels render the chapter title as an image and keep an invisible text layer behind
it; `pdf2docx` drops that layer, so the DOCX has no heading. This module recovers
those boundaries from the PDF text blocks that overlap an image.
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
from ..text import is_page_number, normalize_text

_OUTLINE_SKIP_RE = re.compile(
    r"^(cover|title\s*page|table\s*of\s*contents|contents|copyright|dedication"
    r"|portada|índice|indice|créditos|creditos)\b",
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
_MIN_PAGE_BODY_CHARS = 200
_FRONT_MATTER_RE = re.compile(
    r"^(autor|author|ilustrador|illustrator|traductor|translator|editorial"
    r"|colección|coleccion|diseño|diseno|maquetación|maquetacion)\b",
    re.IGNORECASE,
)


def _read_outline(doc: pymupdf.Document) -> list[PdfChapterStart]:
    """Return level-1 outline entries, or an empty list when there is no useful TOC."""
    try:
        entries = doc.get_toc(simple=True)
    except Exception:  # noqa: BLE001 - broken outline should not break conversion
        return []
    chapters: list[PdfChapterStart] = []
    seen: set[tuple[int, str]] = set()
    for level, raw_title, page in entries:
        if level != 1:
            continue
        title = normalize_text(raw_title or "")
        if not title or _OUTLINE_SKIP_RE.match(title):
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
    return chapters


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
                PdfChapterStart(page=page_index, title=title, source="hidden")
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


def _candidate_line(
    line: dict, body: float, page_height: float
) -> tuple[str, float, float] | None:
    spans = [span for span in line["spans"] if span["text"].strip()]
    if not spans:
        return None
    total = sum(len(span["text"]) for span in spans)
    if total == 0:
        return None
    large = [
        span
        for span in spans
        if span["size"] >= body * _MIN_HEADING_RATIO
        or (
            span["size"] >= body + _MIN_HEADING_DELTA
            and bool(int(span.get("flags", 0)) & 16)
        )
    ]
    if not large:
        return None
    large_chars = sum(len(span["text"]) for span in large)
    if large_chars / total < _MIN_LARGE_RATIO:
        return None
    text = normalize_text(" ".join(span["text"].strip() for span in large))
    if not text or len(text) < _MIN_HEADING_CHARS or len(text) > _MAX_HEADING_CHARS:
        return None
    if _FRONT_MATTER_RE.match(text):
        return None
    if is_page_number(text) or text.casefold().startswith(("http://", "https://", "www.")):
        return None
    _x0, y0, _x1, _y1 = line["bbox"]
    if y0 > page_height * _TOP_BAND:
        return None
    return text, max(float(span["size"]) for span in large), float(y0)


def _read_typography(doc: pymupdf.Document) -> list[PdfChapterStart]:
    """Detect headings by font size and position when the PDF has no outline."""
    body = _body_size(doc)
    if body <= 0:
        return []
    candidates: list[tuple[int, str]] = []
    for page_index, page in enumerate(doc, start=1):
        if is_toc_page(page):
            continue
        blocks = page.get_text("dict")["blocks"]
        body_chars = sum(
            len(span["text"].strip())
            for block in blocks
            if block.get("type") == 0
            for line in block["lines"]
            for span in line["spans"]
            if span["size"] < body * 1.2
        )
        if body_chars < _MIN_PAGE_BODY_CHARS:
            continue
        page_height = float(page.rect.height)
        groups: list[list[tuple[int, float, float, str]]] = []
        for block_index, block in enumerate(blocks):
            if block.get("type") != 0:
                continue
            for line in block["lines"]:
                candidate = _candidate_line(line, body, page_height)
                if candidate is None:
                    continue
                text, size, y0 = candidate
                item = (block_index, y0, size, text)
                if groups:
                    previous = groups[-1][-1]
                    if (
                        abs(previous[2] - size) <= 5
                        and y0 - previous[1] <= 2.2 * max(previous[2], size)
                    ):
                        groups[-1].append(item)
                        continue
                groups.append([item])
        seen: set[str] = set()
        for group in groups:
            title = normalize_text(" ".join(item[3] for item in group))
            if not title or len(title) > _MAX_HEADING_CHARS:
                continue
            key = title.casefold()
            if key in seen:
                continue
            seen.add(key)
            candidates.append((page_index, title))
    counts = Counter(title.casefold() for _page, title in candidates)
    limit = max(_REPEAT_MIN, math.ceil(doc.page_count * _REPEAT_RATIO))
    return [
        PdfChapterStart(page=page, title=title, source="typography")
        for page, title in candidates
        if counts[title.casefold()] < limit
    ]


def read_pdf_chapters(
    pdf_path: str | Path, *, allow_hidden: bool = True
) -> list[PdfChapterStart]:
    """Return chapter starts detected in the PDF.

    The outline wins when it has at least two level-1 entries. Otherwise, and only
    when ``allow_hidden`` is true, image-covered text blocks are scanned and, if none
    are found, headings are inferred from typography.
    """
    try:
        with pymupdf.open(str(pdf_path)) as doc:
            outline = _read_outline(doc)
            if outline:
                return outline
            if not allow_hidden:
                return []
            typography = _read_typography(doc)
            if len(typography) >= 3:
                return typography
            hidden = _read_hidden(doc)
            if hidden:
                return hidden
            return typography
    except Exception:  # noqa: BLE001 - best effort; conversion can continue without it
        return []
