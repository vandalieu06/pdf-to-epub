"""Rebuild paragraph boundaries from PDF line geometry.

`pdf2docx` merges several logical paragraphs into one block and gives no reliable
signal in the DOCX (no indentation, no ``w:br``). The PDF does carry it: ragged-right
lines end before the first word of the next line would fit. This module maps the
words of a long body paragraph onto the PDF line flow of its page (spec 11
``page_groups``) and splits it at the valid line boundaries, cloning runs so
bold/italic and paragraph properties survive.

It runs on the DOCX before the textual reflow, and never touches headings, images,
tables or TOC paragraphs.
"""

from __future__ import annotations

import copy
import re
from bisect import bisect_right
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

from ..pdf.lines import PdfLine, extract_lines
from ..text import normalize_text, squash_text
from .pages import page_groups
from .reflow import LINESTARTS, TERMINALS

_W_P = qn("w:p")
_W_PPR = qn("w:pPr")
_W_SECTPR = qn("w:sectPr")
_W_R = qn("w:r")
_W_RPR = qn("w:rPr")
_W_T = qn("w:t")
_W_TAB = qn("w:tab")
_W_BR = qn("w:br")
_W_CR = qn("w:cr")
_W_DRAWING = qn("w:drawing")
_W_PICT = qn("w:pict")
_W_OBJECT = qn("w:object")
_IGNORED_TAGS = {
    _W_PPR,
    qn("w:bookmarkStart"),
    qn("w:bookmarkEnd"),
    qn("w:proofErr"),
    qn("w:commentRangeStart"),
    qn("w:commentRangeEnd"),
    qn("w:permStart"),
    qn("w:permEnd"),
}
_TOKEN_RE = re.compile(r"\S+")
MIN_MATCH_RATIO = 0.8
MATCH_WINDOW = 8
MIN_FUZZY_LENGTH = 4


@dataclass(slots=True)
class _Match:
    start: int
    end: int
    flow_to_paragraph: dict[int, int]


def _edit_distance_le_one(left: str, right: str) -> bool:
    if left == right:
        return True
    if abs(len(left) - len(right)) > 1:
        return False
    if len(left) == len(right):
        return sum(a != b for a, b in zip(left, right, strict=True)) <= 1
    shorter, longer = (left, right) if len(left) < len(right) else (right, left)
    index = 0
    skipped = False
    for char in longer:
        if index < len(shorter) and char == shorter[index]:
            index += 1
        elif skipped:
            return False
        else:
            skipped = True
    return True


def _words_match(flow_word: str, paragraph_word: str) -> bool:
    if flow_word == paragraph_word:
        return True
    if (
        len(flow_word) >= MIN_FUZZY_LENGTH
        and len(paragraph_word) >= MIN_FUZZY_LENGTH
    ):
        return _edit_distance_le_one(flow_word, paragraph_word)
    return False


@dataclass(slots=True)
class GeometryReport:
    """Paragraphs rebuilt from the PDF line geometry."""

    split_paragraphs: int = 0
    created_paragraphs: int = 0
    skipped_unmapped: int = 0
    pages_used: int = 0
    protected: list[Any] = field(default_factory=list)


@dataclass(slots=True)
class _PageFlow:
    keys: list[str]
    line_starts: list[int]


def _style_name(paragraph: Paragraph) -> str:
    try:
        style = paragraph.style
    except (KeyError, ValueError):
        return ""
    return style.name if style is not None and style.name else ""


def _is_heading(paragraph: Paragraph) -> bool:
    name = _style_name(paragraph)
    return name.startswith("Heading") or name == "Title"


def _is_toc(paragraph: Paragraph) -> bool:
    return _style_name(paragraph).startswith("TOC")


def _has_image(paragraph: Paragraph) -> bool:
    element = paragraph._p
    return (
        element.find(".//" + _W_DRAWING) is not None
        or element.find(".//" + _W_PICT) is not None
    )


def _skip(paragraph: Paragraph) -> bool:
    return _is_heading(paragraph) or _is_toc(paragraph) or _has_image(paragraph)


def _previous_line_is_hyphenated(line: PdfLine) -> bool:
    text = line.text.rstrip()
    return bool(text) and text.endswith("-") and text[-2:-1].isalnum()


def _build_flow(lines: list[PdfLine]) -> _PageFlow:
    keys: list[str] = []
    line_starts: list[int] = []
    for index, line in enumerate(lines):
        line_starts.append(len(keys))
        hyphenated = index > 0 and _previous_line_is_hyphenated(lines[index - 1])
        for word_index, word in enumerate(line.words):
            key = squash_text(word.text)
            if not key:
                continue
            if hyphenated and word_index == 0 and word.text[:1].islower():
                keys[-1] += key
            else:
                keys.append(key)
    return _PageFlow(keys=keys, line_starts=line_starts)


def _paragraph_tokens(text: str) -> list[tuple[int, str]]:
    tokens: list[tuple[int, str]] = []
    for match in _TOKEN_RE.finditer(text):
        key = squash_text(match.group())
        if key:
            tokens.append((match.start(), key))
    return tokens


def _align(
    flow: _PageFlow, paragraph: list[str], start: int
) -> tuple[list[int | None], int]:
    """Greedy monotonic alignment inside a fixed word window."""
    positions: list[int | None] = []
    matched = 0
    position = start
    for word in paragraph:
        limit = min(len(flow.keys), position + MATCH_WINDOW)
        found: int | None = None
        for candidate in range(position, limit):
            if _words_match(flow.keys[candidate], word):
                found = candidate
                break
        positions.append(found)
        if found is None:
            continue
        matched += 1
        position = found + 1
    return positions, matched


def _find_paragraph(
    flow: _PageFlow, paragraph: list[str], cursor: int
) -> _Match | None:
    """Find the tolerant match of a paragraph in the page window.

    A paragraph is accepted only when at least 80 % of its words match (equal or
    edit distance <=1 for words of 4+ chars) and its first and last words match.
    The alignment is greedy and monotonic, with a look-ahead of 8 flow words.
    """
    if not paragraph:
        return None
    for start in range(cursor, len(flow.keys)):
        if not _words_match(flow.keys[start], paragraph[0]):
            continue
        positions, matched = _align(flow, paragraph, start)
        if positions[-1] is None:
            continue
        if matched / len(paragraph) < MIN_MATCH_RATIO:
            continue
        flow_to_paragraph = {
            flow_index: index
            for index, flow_index in enumerate(positions)
            if flow_index is not None
        }
        return _Match(
            start=start,
            end=positions[-1] + 1,
            flow_to_paragraph=flow_to_paragraph,
        )
    return None


def _right_edge(lines: list[PdfLine]) -> float:
    """p95 of the right x of the page's body lines (fallback: max)."""
    values = sorted(line.x1 for line in lines)
    if not values:
        return 0.0
    edge = values[int(0.95 * (len(values) - 1))]
    return edge if edge > 0 else values[-1]


def _cut_offsets(
    flow: _PageFlow,
    lines: list[PdfLine],
    right_by_page: dict[int, float],
    match: _Match,
    tokens: list[tuple[int, str]],
) -> list[int]:
    start, end = match.start, match.end
    cuts: list[int] = []
    for index in range(len(lines) - 1):
        boundary = flow.line_starts[index + 1]
        if not start < boundary < end:
            continue
        if (
            boundary - 1 not in match.flow_to_paragraph
            or boundary not in match.flow_to_paragraph
        ):
            continue
        current = lines[index]
        following = lines[index + 1]
        current_text = current.text.rstrip()
        following_text = following.text.lstrip()
        if not current_text or not following_text or not following.words:
            continue
        if current_text.endswith("-") and following_text[:1].islower():
            continue
        first = following.words[0]
        first_width = max(0.0, first.x1 - first.x0)
        right_edge = right_by_page.get(current.page, 0.0)
        gap = right_edge - current.x1
        if gap < first_width:
            continue
        if (
            following_text[0].islower()
            and current_text[-1] not in TERMINALS
            and following_text[0] not in LINESTARTS
        ):
            continue
        cut_index = match.flow_to_paragraph[boundary]
        if 0 < cut_index < len(tokens):
            cuts.append(tokens[cut_index][0])
    return sorted(set(cuts))


def _run_text(run: Any) -> str:
    pieces: list[str] = []
    for child in run:
        if child.tag == _W_T:
            pieces.append(child.text or "")
        elif child.tag == _W_TAB:
            pieces.append("\t")
        elif child.tag in (_W_BR, _W_CR):
            pieces.append("\n")
    return "".join(pieces)


def _clone_run_text(run: Any, text: str) -> Any:
    clone = OxmlElement("w:r")
    rpr = run.find(_W_RPR)
    if rpr is not None:
        clone.append(copy.deepcopy(rpr))
    node = OxmlElement("w:t")
    node.set(qn("xml:space"), "preserve")
    node.text = text
    clone.append(node)
    return clone


def _trim_trailing(segment: list[Any]) -> None:
    for run in reversed(segment):
        if run.tag != _W_R:
            return
        for child in reversed(list(run)):
            if child.tag == _W_T and child.text:
                child.text = child.text.rstrip()
                if child.text:
                    return
            elif child.tag not in (_W_T, _W_RPR):
                return


def _trim_leading(segment: list[Any]) -> None:
    for run in segment:
        if run.tag != _W_R:
            return
        for child in run:
            if child.tag == _W_T and child.text:
                child.text = child.text.lstrip()
                if child.text:
                    return
            elif child.tag not in (_W_T, _W_RPR):
                return


def _segment_has_text(segment: list[Any]) -> bool:
    for item in segment:
        if item.tag == _W_R:
            if _run_text(item).strip():
                return True
        elif item.tag not in _IGNORED_TAGS:
            return True
    return False


def _split_paragraph(paragraph: Paragraph, offsets: list[int]) -> list[Any]:
    offsets = sorted({offset for offset in offsets if 0 < offset < len(paragraph.text)})
    if not offsets:
        return []
    element = paragraph._p
    ppr = element.find(_W_PPR)
    sectpr = ppr.find(_W_SECTPR) if ppr is not None else None
    template = copy.deepcopy(ppr) if ppr is not None else None
    if template is not None:
        node = template.find(_W_SECTPR)
        if node is not None:
            template.remove(node)

    segments: list[list[Any]] = [[] for _ in range(len(offsets) + 1)]
    position = 0
    for child in list(element):
        if child.tag == _W_PPR:
            continue
        if child.tag != _W_R:
            segments[bisect_right(offsets, position)].append(copy.deepcopy(child))
            continue
        text = _run_text(child)
        length = len(text)
        if length == 0:
            segments[bisect_right(offsets, position)].append(copy.deepcopy(child))
            continue
        bounds = {0, length}
        for offset in offsets:
            if position < offset < position + length:
                bounds.add(offset - position)
        ordered = sorted(bounds)
        for left, right in zip(ordered, ordered[1:], strict=False):
            piece = text[left:right]
            if not piece:
                continue
            segment = bisect_right(offsets, position + left)
            segments[segment].append(_clone_run_text(child, piece))
        position += length

    for index, segment in enumerate(segments):
        if index > 0:
            _trim_leading(segment)
        if index < len(segments) - 1:
            _trim_trailing(segment)

    kept = [segments[0]] + [
        segment for segment in segments[1:] if _segment_has_text(segment)
    ]
    if len(kept) == 1:
        return []

    for child in list(element):
        if child.tag != _W_PPR:
            element.remove(child)
    if ppr is not None and sectpr is not None:
        ppr.remove(sectpr)
    for child in kept[0]:
        element.append(child)

    previous = element
    new_paragraphs: list[Any] = []
    for index, segment in enumerate(kept[1:], start=1):
        new_p = OxmlElement("w:p")
        if template is not None:
            new_p.append(copy.deepcopy(template))
        for child in segment:
            new_p.append(child)
        if sectpr is not None and index == len(kept) - 1:
            new_ppr = new_p.find(_W_PPR)
            if new_ppr is None:
                new_ppr = OxmlElement("w:pPr")
                new_p.insert(0, new_ppr)
            new_ppr.append(sectpr)
        previous.addnext(new_p)
        previous = new_p
        new_paragraphs.append(new_p)
    return new_paragraphs


def geometry_reflow(
    document: Document,
    pdf_path: str | Path,
    *,
    min_chars: int = 250,
    space_width: float | None = None,
) -> GeometryReport:
    """Split long body paragraphs at PDF line boundaries (rule B + veto).

    `space_width` is accepted for callers that know the PDF space width; rule B only
    needs the width of the first word of the next line. Paragraphs that cannot be
    mapped to the page flow are counted as skipped and left untouched.
    """
    _ = space_width
    report = GeometryReport()
    pages = page_groups(document)
    pdf_lines = extract_lines(pdf_path)
    right_by_page = {
        page: _right_edge(lines) for page, lines in pdf_lines.items()
    }
    for page in sorted(pages):
        if page not in pdf_lines:
            continue
        window_pages = [
            candidate
            for candidate in (page - 1, page, page + 1)
            if candidate in pdf_lines
        ]
        window_lines = [
            line for candidate in window_pages for line in pdf_lines[candidate]
        ]
        if not window_lines:
            continue
        flow = _build_flow(window_lines)
        page_start = 0
        for line_index, line in enumerate(window_lines):
            if line.page == page:
                page_start = flow.line_starts[line_index]
                break
        cursor = 0
        split_on_page = 0
        for child in list(pages[page]):
            if child.tag != _W_P:
                continue
            paragraph = Paragraph(child, document)
            if _skip(paragraph):
                continue
            if len(normalize_text(paragraph.text)) <= min_chars:
                continue
            tokens = _paragraph_tokens(paragraph.text)
            if not tokens:
                continue
            paragraph_keys = [key for _offset, key in tokens]
            search_start = max(cursor, page_start)
            match = _find_paragraph(flow, paragraph_keys, search_start)
            if match is None and search_start != cursor:
                match = _find_paragraph(flow, paragraph_keys, cursor)
            if match is None:
                report.skipped_unmapped += 1
                continue
            cursor = match.end
            cuts = _cut_offsets(
                flow, window_lines, right_by_page, match, tokens
            )
            if not cuts:
                continue
            new_elements = _split_paragraph(paragraph, cuts)
            if not new_elements:
                continue
            report.protected.extend(new_elements)
            report.split_paragraphs += 1
            report.created_paragraphs += len(new_elements)
            split_on_page += 1
        if split_on_page:
            report.pages_used += 1
    return report
