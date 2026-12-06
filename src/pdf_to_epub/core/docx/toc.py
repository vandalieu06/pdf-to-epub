"""Format the original table of contents extracted from the PDF.

`pdf2docx` writes a TOC page as one paragraph, either with `w:br` between lines or as
runs per visual line with no explicit break. The reflow pass turns breaks into spaces
(TOC lines end with page numbers), so the whole index renders as a single unreadable
line. This pass runs before reflow and turns each entry into its own paragraph, keeping
dot leaders, page numbers and run formatting.
"""

from __future__ import annotations

import copy
import re
from typing import Any

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from ..text import normalize_text
from .reflow import (
    _collect_tokens,
    _element_text,
    _has_break,
    _has_image,
    _is_heading,
    _space_run,
    _trim_leading_space,
)

_W_PPR = qn("w:pPr")
_W_PSTYLE = qn("w:pStyle")
_W_R = qn("w:r")
_W_SECTPR = qn("w:sectPr")
_TOC_STYLE = "TOC Entry"

_DOT_LEADER_RE = re.compile(r"\.{3,}|·{2,}|…{2,}")
_TOC_CLOSE_RE = re.compile(
    r"(?:\.{3,}|·{2,}|…{2,})\s*(?:\d{1,4}|[ivxlcdm]{1,7})\s*$",
    re.IGNORECASE,
)
_TOC_ENTRY_RE = re.compile(
    r"(?:\.{3,}|·{2,}|…{2,})\s*(?:\d{1,4}|[ivxlcdm]{1,7})(?=\s|$)",
    re.IGNORECASE,
)
_TOC_HEADER_RE = re.compile(
    r"^(?:contenido|índice|indice|table of contents|contents|sumario"
    r"|tabla de contenido)\b",
    re.IGNORECASE,
)
_TOC_TITLE_RE = re.compile(
    r"^(?:cap[ií]tulo|chapter|cap\.?|pr[oó]logo|ep[ií]logo|extra|historia"
    r"|palabras|agradecimientos|personajes|interludio|parte)\b",
    re.IGNORECASE,
)
_BARE_PAGE_RE = re.compile(
    r"\s(?:\d{1,4}|[ivxlcdm]{1,7})\s*$",
    re.IGNORECASE,
)
_MERGED_ENTRY_RE = re.compile(
    r"(?<=\d)\s+(?=(?:cap[ií]tulo|chapter|cap\.?|pr[oó]logo|ep[ií]logo|extra"
    r"|historia|palabras|agradecimientos|personajes|interludio|parte)\b)",
    re.IGNORECASE,
)
_MIN_ENTRIES = 3


def _line_text(line: list[Any]) -> str:
    return " ".join("".join(_element_text(item) for item in line).split())


def _text_run(text: str) -> Any:
    run = OxmlElement("w:r")
    node = OxmlElement("w:t")
    node.set(qn("xml:space"), "preserve")
    node.text = text
    run.append(node)
    return run


def _line_groups(paragraph: Any) -> list[list[Any]]:
    """Return visual lines: split at `w:br` or fall back to one group per run."""
    element = paragraph._p
    has_break = _has_break(element)
    tokens = _collect_tokens(element)
    if not has_break:
        return [[token] for kind, token in tokens if kind == "run"]
    groups: list[list[Any]] = [[]]
    for kind, token in tokens:
        if kind == "br":
            groups.append([])
        else:
            groups[-1].append(token)
    return groups


def _looks_like_toc(text: str) -> bool:
    closes = len(_TOC_ENTRY_RE.findall(text))
    dots = len(_DOT_LEADER_RE.findall(text))
    return closes >= _MIN_ENTRIES and dots >= _MIN_ENTRIES


def _is_toc_header_line(text: str) -> bool:
    return bool(_TOC_HEADER_RE.fullmatch(normalize_text(text).rstrip(":")))


def _split_dotless_toc(groups: list[list[Any]]) -> tuple[list[Any], list[list[Any]]] | None:
    """Split an index without dot leaders when pdf2docx keeps one run per line."""
    header_index: int | None = None
    for index, group in enumerate(groups[:4]):
        if _is_toc_header_line(_line_text(group)):
            header_index = index
            break
    if header_index is None:
        return None
    entries = [group for group in groups[header_index + 1 :] if _line_text(group)]
    if len(entries) < _MIN_ENTRIES:
        return None
    header = [item for group in groups[: header_index + 1] for item in group]
    for group in [header, *entries]:
        _trim_line_start(group)
    return header, entries


def _append_space(group: list[Any]) -> None:
    if not group:
        return
    text = "".join(_element_text(item) for item in group)
    if not text.endswith((" ", "\t")):
        group.append(_space_run())


def _trim_line_start(line: list[Any]) -> None:
    if line and getattr(line[0], "tag", None) == _W_R:
        _trim_leading_space(line[0])


def _ppr_copy(element: Any, *, keep_section: bool) -> Any | None:
    ppr = element.find(_W_PPR)
    if ppr is None:
        return None
    clone = copy.deepcopy(ppr)
    if not keep_section:
        for section in clone.findall(_W_SECTPR):
            clone.remove(section)
    return clone


def _ensure_toc_style(document: Document) -> str:
    try:
        style = document.styles[_TOC_STYLE]
    except KeyError:
        style = document.styles.add_style(_TOC_STYLE, WD_STYLE_TYPE.PARAGRAPH)
        style.base_style = document.styles["Normal"]
    return style.style_id or _TOC_STYLE


def _with_style(ppr: Any | None, style_id: str) -> Any:
    if ppr is None:
        ppr = OxmlElement("w:pPr")
    pstyle = ppr.find(_W_PSTYLE)
    if pstyle is None:
        pstyle = OxmlElement("w:pStyle")
        ppr.insert(0, pstyle)
    pstyle.set(qn("w:val"), style_id)
    return ppr


def _build_paragraph(ppr: Any | None, group: list[Any]) -> Any:
    paragraph = OxmlElement("w:p")
    if ppr is not None:
        paragraph.append(ppr)
    for child in group:
        paragraph.append(child)
    return paragraph


def _group_entries(
    groups: list[list[Any]],
) -> tuple[list[Any], list[list[Any]]]:
    header: list[Any] = []
    entries: list[list[Any]] = []
    current: list[Any] = []
    for line in groups:
        if not line:
            continue
        text = _line_text(line)
        if not text:
            continue
        closes = _TOC_CLOSE_RE.search(text) is not None or (
            _TOC_TITLE_RE.match(text) is not None
            and _BARE_PAGE_RE.search(text) is not None
        )
        if not entries and not current and not closes and _TOC_HEADER_RE.match(text):
            _trim_line_start(line)
            if header:
                _append_space(header)
            header.extend(line)
            continue
        if closes:
            _trim_line_start(line)
            if current:
                _append_space(current)
            current.extend(line)
            entries.append(current)
            current = []
        else:
            if current:
                _append_space(current)
            else:
                _trim_line_start(line)
            current.extend(line)
    if current:
        entries.append(current)
    return header, entries


def _split_text_entries(text: str) -> list[str]:
    """Split a single-run TOC by entry endings (fallback, loses run formatting)."""
    header = ""
    match = _TOC_HEADER_RE.match(text)
    if match is not None:
        header = match.group(0).strip()
        text = text[match.end() :].lstrip()
    entries: list[str] = []
    start = 0
    for match in _TOC_ENTRY_RE.finditer(text):
        entry = text[start : match.end()].strip()
        if entry:
            entries.append(entry)
        start = match.end()
    tail = text[start:].strip()
    if tail and entries:
        entries[-1] = f"{entries[-1]} {tail}".strip()
    expanded: list[str] = []
    for entry in entries:
        expanded.extend(
            part.strip() for part in _MERGED_ENTRY_RE.split(entry) if part.strip()
        )
    return ([header] if header else []) + expanded


def format_toc_paragraphs(document: Document) -> int:
    """Split TOC paragraphs into one paragraph per entry; return the entry count."""
    formatted = 0
    for paragraph in list(document.paragraphs):
        if _is_heading(paragraph) or _has_image(paragraph):
            continue
        element = paragraph._p
        if not _looks_like_toc(paragraph.text):
            run_texts = [normalize_text(run.text) for run in paragraph.runs]
            run_texts = [text for text in run_texts if text]
            header_index = next(
                (
                    index
                    for index, text in enumerate(run_texts[:4])
                    if _is_toc_header_line(text)
                ),
                None,
            )
            if header_index is None or len(run_texts) - header_index - 1 < _MIN_ENTRIES:
                continue
            groups = [group for group in _line_groups(paragraph) if _line_text(group)]
            dotless = _split_dotless_toc(groups)
            if dotless is None:
                continue
            header, entries = dotless
        else:
            groups = _line_groups(paragraph)
            header, entries = _group_entries(groups)
        if len(entries) < 2:
            parts = _split_text_entries(" ".join(_line_text(group) for group in groups))
            if parts and _TOC_HEADER_RE.match(parts[0]):
                header = [_text_run(parts[0])]
                parts = parts[1:]
            entries = [[_text_run(part)] for part in parts]
        if not entries:
            continue

        groups_out = ([header] if header else []) + entries
        style_id = _ensure_toc_style(document)
        new_paragraphs = [
            _build_paragraph(
                _with_style(
                    _ppr_copy(element, keep_section=index == len(groups_out) - 1),
                    style_id,
                ),
                group,
            )
            for index, group in enumerate(groups_out)
        ]
        for new_paragraph in new_paragraphs:
            element.addprevious(new_paragraph)
        parent = element.getparent()
        if parent is not None:
            parent.remove(element)
        formatted += len(entries)
    return formatted
