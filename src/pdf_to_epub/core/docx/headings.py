"""Inject chapter headings into the intermediate DOCX.

`pdf2docx` writes one section per PDF page (`w:sectPr`). When a light novel renders
its chapter titles as images, the text layer is dropped and the DOCX has no heading.
This module maps a PDF page to its DOCX section and anchors a `Heading 1` to the
paragraph that contains the chapter title. `pdf2docx` often welds that title to the
surrounding body text or to the previous page's tail, so the paragraph is split when
the title is embedded. The old page-start insertion remains as a fallback for titles
that are not present as text (image-rendered headings).
"""

from __future__ import annotations

import copy
import re
import unicodedata
from typing import Any

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

from ..epub.split import chapter_title, heading_level
from ..models import PdfChapterStart
from ..text import label_kind, normalize_title, squash_text
from .pages import page_groups

_W_P = qn("w:p")
_W_R = qn("w:r")
_W_T = qn("w:t")
_W_PPR = qn("w:pPr")
_W_PSTYLE = qn("w:pStyle")
_W_SECTPR = qn("w:sectPr")
_W_DRAWING = qn("w:drawing")
_W_PICT = qn("w:pict")
_W_OBJECT = qn("w:object")
_XML_SPACE = qn("xml:space")
_ENDS_A_SENTENCE_RE = re.compile(r"[.!?:;»”\"')\]]\s*$")


def count_heading_paragraphs(document: Document) -> int:
    """Return the number of level-1 headings in the document."""
    return sum(1 for paragraph in document.paragraphs if heading_level(paragraph) == 1)


def _has_heading(
    document: Document, children: list[Any], *, textual: bool = True
) -> bool:
    for child in children:
        if child.tag != _W_P:
            continue
        if heading_level(Paragraph(child, document), textual=textual) == 1:
            return True
    return False


def _heading_style_id(document: Document) -> str | None:
    try:
        return document.styles["Heading 1"].style_id
    except KeyError:
        return None


def _heading_paragraph(title: str, style_id: str | None) -> Any:
    paragraph = OxmlElement("w:p")
    if style_id is not None:
        properties = OxmlElement("w:pPr")
        style = OxmlElement("w:pStyle")
        style.set(qn("w:val"), style_id)
        properties.append(style)
        paragraph.append(properties)
    run = OxmlElement("w:r")
    text = OxmlElement("w:t")
    text.set(_XML_SPACE, "preserve")
    text.text = title
    run.append(text)
    paragraph.append(run)
    return paragraph


def _run_text(run: Any) -> str:
    return "".join(text.text or "" for text in run.findall(_W_T))


def _paragraph_text(paragraph: Any) -> str:
    return "".join(_run_text(run) for run in paragraph.findall(_W_R))


def _squash_with_map(text: str) -> tuple[str, list[int]]:
    """Return the accent-insensitive key and, for each char, its original index."""
    chars: list[str] = []
    indexes: list[int] = []
    for index, char in enumerate(text):
        char = char.replace("\u0131", "i").replace("\u0130", "I")
        for piece in unicodedata.normalize("NFKD", char):
            if unicodedata.combining(piece):
                continue
            if piece.isalnum():
                chars.append(piece.casefold())
                indexes.append(index)
    return "".join(chars), indexes


def _match_title(raw: str, title: str) -> tuple[int, int] | None:
    """Locate `title` in `raw`, ignoring spaces and punctuation."""
    needle = squash_text(title)
    if len(needle) < 4:
        return None
    haystack, indexes = _squash_with_map(raw)
    position = haystack.find(needle)
    while position >= 0:
        start = indexes[position]
        end = indexes[position + len(needle) - 1] + 1
        while end < len(raw) and raw[end] in ")]}»”\"'":
            end += 1
        starts_clean = (
            start == 0 or not raw[start - 1].isalnum() or raw[start].isupper()
        )
        ends_clean = end == len(raw) or not raw[end].isalnum() or raw[end].isupper()
        if starts_clean and ends_clean:
            return start, end
        position = haystack.find(needle, position + 1)
    return None


def _find_title(
    children: list[Any], title: str, document: Document
) -> tuple[Any, Paragraph, int, int] | None:
    """Return the paragraph that contains `title` and the character offsets."""
    candidates: list[tuple[int, Any, Paragraph, int, int]] = []
    for child in children:
        if child.tag != _W_P:
            continue
        paragraph = Paragraph(child, document)
        if _is_toc_paragraph(paragraph):
            continue
        raw = _paragraph_text(child)
        match = _match_title(raw, title)
        if match is None:
            continue
        start, end = match
        before = raw[:start]
        after = raw[end:]
        if not before.strip() and not after.strip():
            rank = 0
        elif not before.strip():
            rank = 1
        elif _ENDS_A_SENTENCE_RE.search(before):
            rank = 2
        else:
            # A chapter title mentioned mid-sentence is body text, not a heading.
            rank = 4
        candidates.append((rank, child, paragraph, start, end))
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0])
    if candidates[0][0] >= 4:
        return None
    _rank, child, paragraph, start, end = candidates[0]
    return child, paragraph, start, end


def _is_toc_paragraph(paragraph: Paragraph) -> bool:
    try:
        style = paragraph.style
        style_name = style.name if style is not None and style.name else ""
    except (KeyError, ValueError):
        return False
    return style_name.startswith("TOC")


def _find_title_near(
    pages: dict[int, list[Any]], page: int, title: str, document: Document
) -> tuple[list[Any], Any, Paragraph, int, int] | None:
    """Search the outline page and its neighbours (±1) for the chapter title."""
    for candidate in (page, page - 1, page + 1):
        children = pages.get(candidate)
        if not children:
            continue
        found = _find_title(children, title, document)
        if found is not None:
            return (children, *found)
    return None


def _page_has_toc(children: list[Any], document: Document) -> bool:
    for child in children:
        if child.tag != _W_P:
            continue
        if _is_toc_paragraph(Paragraph(child, document)):
            return True
    return False


def _run_has_content(run: Any) -> bool:
    if any((text.text or "").strip() for text in run.findall(_W_T)):
        return True
    return any(run.find(tag) is not None for tag in (_W_DRAWING, _W_PICT, _W_OBJECT))


def _slice_run(run: Any, start: int, end: int) -> Any | None:
    """Return a copy of `run` keeping only the text between `start` and `end`."""
    if end <= start:
        return None
    clone = copy.deepcopy(run)
    texts = clone.findall(_W_T)
    offset = 0
    pieces: list[str] = []
    for text_element in texts:
        value = text_element.text or ""
        low = max(start - offset, 0)
        high = min(end - offset, len(value))
        if high > low:
            pieces.append(value[low:high])
        offset += len(value)
    if not pieces:
        return None
    for text_element in texts:
        clone.remove(text_element)
    new_text = OxmlElement("w:t")
    new_text.set(_XML_SPACE, "preserve")
    new_text.text = "".join(pieces)
    clone.append(new_text)
    return clone


def _trim_left(runs: list[Any]) -> None:
    for run in runs:
        for text_element in run.findall(_W_T):
            value = text_element.text or ""
            stripped = value.lstrip()
            text_element.text = stripped
            if stripped:
                return


def _trim_right(runs: list[Any]) -> None:
    for run in reversed(runs):
        for text_element in reversed(run.findall(_W_T)):
            value = text_element.text or ""
            stripped = value.rstrip()
            text_element.text = stripped
            if stripped:
                return


def _paragraph_with(children: list[Any], ppr_source: Any | None) -> Any:
    paragraph = OxmlElement("w:p")
    if ppr_source is not None:
        properties = copy.deepcopy(ppr_source)
        for section in properties.findall(_W_SECTPR):
            properties.remove(section)
        paragraph.append(properties)
    for child in children:
        paragraph.append(child)
    return paragraph


def _promote(element: Any, style_id: str) -> None:
    ppr = element.find(_W_PPR)
    if ppr is None:
        ppr = OxmlElement("w:pPr")
        element.insert(0, ppr)
    pstyle = ppr.find(_W_PSTYLE)
    if pstyle is None:
        pstyle = OxmlElement("w:pStyle")
        ppr.insert(0, pstyle)
    pstyle.set(qn("w:val"), style_id)


def _set_paragraph_text(element: Any, text: str) -> None:
    """Replace the visible runs of a paragraph with one run, keeping `pPr`."""
    for child in list(element):
        if child.tag != _W_PPR:
            element.remove(child)
    run = OxmlElement("w:r")
    node = OxmlElement("w:t")
    node.set(_XML_SPACE, "preserve")
    node.text = text
    run.append(node)
    element.append(run)


def _is_styled_heading(paragraph: Paragraph) -> bool:
    try:
        style = paragraph.style
        style_name = style.name if style is not None and style.name else ""
    except (KeyError, ValueError):
        return False
    return style_name.startswith("Heading") or style_name == "Title"


def _is_image_only_paragraph(child: Any) -> bool:
    """True for a paragraph that carries an image/drawing and no visible text."""
    if child.tag != _W_P:
        return False
    if any((node.text or "").strip() for node in child.iter(_W_T)):
        return False
    return any(
        child.find(".//" + tag) is not None
        for tag in (_W_DRAWING, _W_PICT, _W_OBJECT)
    )


def _label_image_anchor(
    element: Any, group: list[Any], title: str
) -> Any | None:
    """Return the first image-only paragraph above a section-label title.

    A section label (`Personajes`) opens with its full-page art, so the heading goes
    above that art and the illustration lands in the chapter (spec 21). Chapter
    titles keep the image → title order, and a section break on the title paragraph
    is never crossed.
    """
    if label_kind(title) is None:
        return None
    properties = element.find(_W_PPR)
    if properties is not None and properties.find(_W_SECTPR) is not None:
        return None
    above: list[Any] = []
    for child in group:
        if child is element:
            break
        above.append(child)
    else:
        return None
    images: list[Any] = []
    for child in reversed(above):
        if not _is_image_only_paragraph(child):
            break
        images.append(child)
    return images[-1] if images else None


def _split_at_title(
    element: Any,
    start: int,
    end: int,
    title: str,
    style_id: str,
    group: list[Any],
) -> None:
    """Split the paragraph into prefix, heading and suffix around the title."""
    raw = _paragraph_text(element)
    anchor = _label_image_anchor(element, group, title)
    spans: list[tuple[Any, int, int]] = []
    position = 0
    for run in element.findall(_W_R):
        length = len(_run_text(run))
        spans.append((run, position, position + length))
        position += length

    prefix: list[Any] = []
    suffix: list[Any] = []
    for run, run_start, run_end in spans:
        if run_end <= start:
            prefix.append(copy.deepcopy(run))
        elif run_start >= end:
            suffix.append(copy.deepcopy(run))
        else:
            left = max(0, start - run_start)
            right = min(run_end - run_start, end - run_start)
            if left > 0:
                piece = _slice_run(run, 0, left)
                if piece is not None:
                    prefix.append(piece)
            if right < run_end - run_start:
                piece = _slice_run(run, right, run_end - run_start)
                if piece is not None:
                    suffix.append(piece)

    _trim_right(prefix)
    _trim_left(suffix)
    prefix = [run for run in prefix if _run_has_content(run)]
    suffix = [run for run in suffix if _run_has_content(run)]

    if not raw[:start].strip() and not raw[end:].strip():
        if anchor is not None:
            anchor.addprevious(element)
        _set_paragraph_text(element, title)
        _promote(element, style_id)
        return

    ppr = element.find(_W_PPR)
    target = anchor if anchor is not None else element
    if prefix:
        target.addprevious(_paragraph_with(prefix, ppr))
    target.addprevious(_heading_paragraph(title, style_id))

    for child in list(element):
        if child.tag != _W_PPR:
            element.remove(child)
    for run in suffix:
        element.append(run)

    has_section_break = ppr is not None and ppr.find(_W_SECTPR) is not None
    if not suffix and not has_section_break:
        parent = element.getparent()
        if parent is not None:
            parent.remove(element)


def inject_missing_headings(
    document: Document,
    chapters: list[PdfChapterStart],
    *,
    textual_headings: bool = True,
) -> int:
    """Insert headings for pages that have none; return the number injected.

    When the chapter title is present as text on its page, the heading is anchored to
    that paragraph (splitting it if the title is welded to the body). Otherwise the
    heading still goes before the first content of the page, as a fallback for titles
    rendered as images.
    """
    pages = page_groups(document)
    style_id = _heading_style_id(document)
    injected = 0
    for chapter in chapters:
        title = normalize_title(chapter.title)
        found = _find_title_near(pages, chapter.page, title, document)
        if found is not None:
            group, element, paragraph, start, end = found
            if _is_styled_heading(paragraph):
                continue
            if style_id is not None:
                _split_at_title(element, start, end, title, style_id, group)
                injected += 1
                continue
        children = pages.get(chapter.page)
        if not children:
            continue
        if _has_heading(
            document, children, textual=textual_headings
        ) or _page_has_toc(children, document):
            continue
        if style_id is None and chapter_title(title) is None:
            title = f"Chapter: {title}"
        children[0].addprevious(_heading_paragraph(title, style_id))
        injected += 1
    return injected
