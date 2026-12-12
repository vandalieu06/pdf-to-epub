"""Post-processing of the intermediate DOCX.

`pdf2docx` maps page content into normal paragraphs, so headers/footers that
survived the PDF pass can still appear here. This module clears Word header/footer
parts, drops standalone page-number paragraphs, and repairs false-positive tables
as a safety net: one-row word grids become a paragraph and 1x2 frame tables
(empty first cell, content in the second) are flattened back into the body.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from ..models import DocxCleanReport
from ..text import is_page_number, normalize_text
from .geometry import geometry_reflow as _geometry_reflow
from .reflow import reflow_document
from .toc import format_toc_paragraphs

MIN_TABLE_COLUMNS = 3

_W_P = qn("w:p")
_W_TBL = qn("w:tbl")
_W_T = qn("w:t")
_W_DRAWING = qn("w:drawing")
_W_PICT = qn("w:pict")
_W_OBJECT = qn("w:object")
_W_SYM = qn("w:sym")
_CONTENT_TAGS = (_W_DRAWING, _W_PICT, _W_OBJECT, _W_SYM)


def _clear_container(container: object) -> int:
    """Remove every child element from a header/footer container."""
    element = getattr(container, "_element", None)
    if element is None:
        return 0
    children = list(element)
    for child in children:
        element.remove(child)
    return len(children)


def _iter_header_footer_parts(section: object) -> list[object]:
    names = (
        "header",
        "footer",
        "first_page_header",
        "first_page_footer",
        "even_page_header",
        "even_page_footer",
    )
    parts: list[object] = []
    for name in names:
        try:
            part = getattr(section, name)
        except Exception:  # noqa: BLE001 - not all documents expose every part
            continue
        parts.append(part)
    return parts


def _word_grid_text(table: object) -> str | None:
    """Return the joined text if `table` is a one-row, word-per-cell false positive."""
    rows = table.rows  # type: ignore[attr-defined]
    if len(rows) != 1:
        return None
    cells = [cell.text.strip() for cell in rows[0].cells]
    non_empty = [cell for cell in cells if cell]
    if len(non_empty) < MIN_TABLE_COLUMNS:
        return None
    return " ".join(non_empty)


def _replace_table_with_paragraph(table: object, text: str) -> None:
    element = table._tbl  # type: ignore[attr-defined]
    paragraph = OxmlElement("w:p")
    run = OxmlElement("w:r")
    node = OxmlElement("w:t")
    node.set(qn("xml:space"), "preserve")
    node.text = text
    run.append(node)
    paragraph.append(run)
    element.addprevious(paragraph)
    parent = element.getparent()
    if parent is not None:
        parent.remove(element)


def _cell_blocks(cell: object) -> list[object]:
    """Return the block-level children (paragraphs and tables) of a table cell."""
    element = cell._element  # type: ignore[attr-defined]
    return [child for child in element if child.tag in (_W_P, _W_TBL)]


def _block_has_content(block: object) -> bool:
    """True for a table, or a paragraph with text, an image or a symbol."""
    if block.tag == _W_TBL:
        return True
    if any((node.text or "").strip() for node in block.iter(_W_T)):
        return True
    return any(block.find(".//" + tag) is not None for tag in _CONTENT_TAGS)


def _is_frame_table(table: object) -> bool:
    """True for a 1x2 pdf2docx frame: empty first cell, content in the second."""
    rows = table.rows  # type: ignore[attr-defined]
    if len(rows) != 1:
        return False
    cells = rows[0].cells
    if len(cells) != 2:
        return False
    if cells[0].text.strip():
        return False
    return any(_block_has_content(block) for block in _cell_blocks(cells[1]))


def _flatten_frame_table(table: object) -> None:
    """Move the blocks of the second cell before the table and drop the frame.

    Deep copies keep paragraph styles (`Heading 1`, `Title`, list numbering), runs,
    pictures and nested tables. Picture relationships live in the document part, so
    the copied `r:embed` ids stay valid. The first cell (banner/icon) is discarded.
    """
    element = table._tbl  # type: ignore[attr-defined]
    second_cell = table.rows[0].cells[1]  # type: ignore[attr-defined]
    for block in _cell_blocks(second_cell):
        if not _block_has_content(block):
            continue
        element.addprevious(copy.deepcopy(block))
    parent = element.getparent()
    if parent is not None:
        parent.remove(element)


def repair_false_tables(document: Document) -> int:
    """Flatten 1x2 frame tables and rebuild one-row word grids; return the count.

    Frames are attempted first: a word-grid is text-only, while a frame can carry a
    heading, lists, images or a nested table. Frames can nest, so they are flattened
    until none is left; then word grids that were inside a frame are repaired as body
    tables.
    """
    repaired = 0
    while True:
        flattened = 0
        for table in list(document.tables):
            if _is_frame_table(table):
                _flatten_frame_table(table)
                flattened += 1
        repaired += flattened
        if not flattened:
            break
    for table in list(document.tables):
        text = _word_grid_text(table)
        if text is None:
            continue
        _replace_table_with_paragraph(table, text)
        repaired += 1
    return repaired


def clean_document(
    docx_path: Path,
    *,
    remove_page_numbers: bool = True,
    repair_tables: bool = True,
    format_toc: bool = True,
    reflow: bool = True,
    pdf_path: Path | None = None,
    geometry_reflow: bool = True,
    progress: Callable[[str], None] | None = None,
) -> DocxCleanReport:
    """Clean headers/footers, stray page numbers, false tables and paragraphs in-place."""
    if progress:
        progress("Cleaning DOCX")
    document = Document(str(docx_path))
    report = DocxCleanReport()

    for section in document.sections:
        for part in _iter_header_footer_parts(section):
            if getattr(part, "is_linked_to_previous", False):
                continue
            if _clear_container(part):
                report.cleared_headers_footers += 1

    if remove_page_numbers:
        for paragraph in list(document.paragraphs):
            text = normalize_text(paragraph.text)
            if text and is_page_number(text):
                element = paragraph._element
                parent = element.getparent()
                if parent is not None:
                    parent.remove(element)
                    report.removed_paragraphs += 1

    if repair_tables:
        report.repaired_tables = repair_false_tables(document)

    if format_toc:
        report.formatted_toc_entries = format_toc_paragraphs(document)

    if geometry_reflow and pdf_path is not None:
        geometry_report = _geometry_reflow(document, pdf_path)
        report.geometry_splits = geometry_report.created_paragraphs
        report.geometry_skipped = geometry_report.skipped_unmapped
        report.fallback_used = geometry_report.fallback_used
        report.fallback_recovered = geometry_report.fallback_recovered
        report.fallback_skipped = geometry_report.fallback_skipped
        protected = set(geometry_report.protected)
    else:
        protected = set()

    if reflow:
        reflow_report = reflow_document(document, protected=protected)
        report.split_paragraphs = reflow_report.split_paragraphs
        report.merged_paragraphs = reflow_report.merged_paragraphs

    document.save(str(docx_path))
    return report
