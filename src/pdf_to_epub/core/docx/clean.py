"""Post-processing of the intermediate DOCX.

`pdf2docx` maps page content into normal paragraphs, so headers/footers that
survived the PDF pass can still appear here. This module clears Word header/footer
parts, drops standalone page-number paragraphs, and repairs false-positive tables
as a safety net: one-row word grids become a paragraph, 1x2 frame tables (empty first
cell, content in the second) are flattened back into the body, and 1x1 text tables
whose text repeats on most pages are page headers.
"""

from __future__ import annotations

import copy
import math
import re
from collections.abc import Callable
from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.table import Table

from ..models import DocxCleanReport
from ..text import fold_text, is_page_number, normalize_text
from .geometry import geometry_reflow as _geometry_reflow
from .images import count_image_references, picture_rids
from .reflow import reflow_document
from .toc import format_toc_paragraphs

MIN_TABLE_COLUMNS = 3
MOBILIARY_IMAGE_REFERENCES = 5
MIN_REPEATED_HEADER_TABLES = 5
MAX_REPEATED_HEADER_CHARS = 80

_W_P = qn("w:p")
_W_R = qn("w:r")
_W_TBL = qn("w:tbl")
_W_TR = qn("w:tr")
_W_TC = qn("w:tc")
_W_TC_PR = qn("w:tcPr")
_W_T = qn("w:t")
_W_DRAWING = qn("w:drawing")
_W_PICT = qn("w:pict")
_W_OBJECT = qn("w:object")
_W_SYM = qn("w:sym")
_W_TBL_STYLE = qn("w:tblStyle")
_W_GRID_SPAN = qn("w:gridSpan")
_W_V_MERGE = qn("w:vMerge")
_CONTENT_TAGS = (_W_DRAWING, _W_PICT, _W_OBJECT, _W_SYM)
_DIGITS_RE = re.compile(r"\d")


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


def _table_rows(table: object) -> list[object]:
    return [child for child in table if child.tag == _W_TR]


def _row_cells(row: object) -> list[object]:
    return [child for child in row if child.tag == _W_TC]


def _cells(table: object) -> list[object]:
    return [cell for row in _table_rows(table) for cell in _row_cells(row)]


def _nested_tables(cell: object) -> list[object]:
    return [child for child in cell if child.tag == _W_TBL]


def _cell_has_text(cell: object) -> bool:
    return any((node.text or "").strip() for node in cell.iter(_W_T))


def _cell_has_visual(cell: object) -> bool:
    return any(
        cell.find(".//" + tag) is not None
        for tag in (_W_DRAWING, _W_PICT, _W_OBJECT)
    )


def _table_has_content(table: object) -> bool:
    for cell in _cells(table):
        if _cell_has_text(cell) or _cell_has_visual(cell):
            return True
        if any(_table_has_content(nested) for nested in _nested_tables(cell)):
            return True
    return False


def _cell_is_empty(cell: object) -> bool:
    if _cell_has_text(cell) or _cell_has_visual(cell):
        return False
    return not any(
        _table_has_content(nested) for nested in _nested_tables(cell)
    )





def _block_has_content(block: object) -> bool:
    """True for a table, or a paragraph with text, an image or a symbol."""
    if block.tag == _W_TBL:
        return True
    if any((node.text or "").strip() for node in block.iter(_W_T)):
        return True
    return any(block.find(".//" + tag) is not None for tag in _CONTENT_TAGS)


def _is_attached(table: object, body: object) -> bool:
    parent = table.getparent()
    while parent is not None:
        if parent is body:
            return True
        parent = parent.getparent()
    return False


def _remove_table(table: object) -> None:
    parent = table.getparent()
    if parent is not None:
        parent.remove(table)


def _flatten_cells(table: object, cells: list[object]) -> None:
    """Move the blocks of `cells` before `table` and drop the table.

    Cells are copied in the given order; deep copies keep paragraph styles, runs,
    pictures and nested tables. Picture relationships live in the document part, so
    the copied `r:embed` ids stay valid.
    """
    for cell in cells:
        for block in [child for child in cell if child.tag in (_W_P, _W_TBL)]:
            if not _block_has_content(block):
                continue
            table.addprevious(copy.deepcopy(block))
    _remove_table(table)


def _cell_image_rids(cell: object) -> list[str]:
    rids: list[str] = []
    for node in cell.iter():
        if node.tag in (_W_DRAWING, _W_PICT):
            rids.extend(picture_rids(node))
    return rids


def _is_mobiliary_image_table(
    table: object, references: dict[str, int]
) -> bool:
    """True for a table with no text/nested table whose images are all repeated."""
    rids: list[str] = []
    for cell in _cells(table):
        if _cell_has_text(cell) or _nested_tables(cell):
            return False
        rids.extend(_cell_image_rids(cell))
    return bool(rids) and all(
        references.get(rid, 0) >= MOBILIARY_IMAGE_REFERENCES for rid in rids
    )


def _repair_frame(table: object) -> bool:
    """Flatten a 1x2 when one cell is empty or one cell is visual.

    - Empty + content: move the content cell, discard the empty one.
    - Image/drawing + text/blocks: move both cells in their original order.
    - Text + text or image + image: keep as data.
    """
    rows = _table_rows(table)
    if len(rows) != 1:
        return False
    cells = _row_cells(rows[0])
    if len(cells) != 2:
        return False
    empty = [cell for cell in cells if _cell_is_empty(cell)]
    if len(empty) == 1:
        other = cells[1] if cells[0] is empty[0] else cells[0]
        if _cell_is_empty(other):
            return False
        _flatten_cells(table, [other])
        return True
    visual = [cell for cell in cells if _cell_has_visual(cell)]
    if len(visual) == 1:
        other = cells[1] if cells[0] is visual[0] else cells[0]
        if _cell_is_empty(other):
            _flatten_cells(table, [visual[0]])
        else:
            _flatten_cells(table, cells)
        return True
    return False


def _repair_wrapper(table: object) -> bool:
    """Flatten a 1x1 that carries an image, drawing or nested table."""
    rows = _table_rows(table)
    if len(rows) != 1:
        return False
    cells = _row_cells(rows[0])
    if len(cells) != 1:
        return False
    cell = cells[0]
    if not _cell_has_visual(cell) and not _nested_tables(cell):
        return False
    _flatten_cells(table, [cell])
    return True


def _text_fingerprint(text: str) -> str:
    """Return a comparison key with digits masked and no case, accents or extra space."""
    return normalize_text(_DIGITS_RE.sub("#", fold_text(text)))


def _table_has_style(table: object) -> bool:
    return any(
        (node.get(qn("w:val")) or "").strip() for node in table.iter(_W_TBL_STYLE)
    )


def _table_has_merged_cells(table: object) -> bool:
    for cell in table.iter(_W_TC):
        properties = cell.find(_W_TC_PR)
        if properties is None:
            continue
        if properties.find(_W_V_MERGE) is not None:
            return True
        grid_span = properties.find(_W_GRID_SPAN)
        if grid_span is None:
            continue
        value = grid_span.get(qn("w:val"))
        if value is None or not value.isdigit() or int(value) > 1:
            return True
    return False


def _header_fingerprint(table: object) -> str | None:
    """Return the fingerprint of a plain 1x1 text table, or None for any other shape.

    Repeated page headers reach the DOCX as one short 1x1 table of text per page
    (spec 19). Data tables, unique notes/titles, styled boxes, merged cells, images
    and nested tables never qualify.
    """
    rows = _table_rows(table)
    if len(rows) != 1:
        return None
    cells = _row_cells(rows[0])
    if len(cells) != 1:
        return None
    cell = cells[0]
    if _cell_has_visual(cell) or _nested_tables(cell):
        return None
    if _table_has_merged_cells(table) or _table_has_style(table):
        return None
    text = normalize_text(" ".join(node.text or "" for node in cell.iter(_W_T)))
    if not text or len(text) > MAX_REPEATED_HEADER_CHARS:
        return None
    return _text_fingerprint(text)


_SPLIT_TEXT_TRAILING_RE = re.compile(r"[─—–-]\s*$")
_PUNCTUATION_ONLY_RE = re.compile(r"^\W*$")


def _cell_text(cell: object) -> str:
    return normalize_text(" ".join(node.text or "" for node in cell.iter(_W_T)))


def _splits_a_word(first: str, following: str) -> bool:
    """True when the cell boundary looks like it falls inside a word."""
    if not first or not following or len(first.split()) <= 2:
        return False
    return first[-1].isalpha() and following[0].isalpha() and following[0].islower()


def _split_sentence_1x3(table: object) -> bool:
    """True for a 1x3 table that is really one sentence split across its cells.

    The rule is deliberately conservative (spec 22): the table must have at least two
    non-empty cells and a continuation mark (a trailing dash, a last cell that is only
    punctuation, or a word split across the cell boundary). Short independent values,
    nested tables, merged cells and styles keep the table as data; a visual does not
    block the repair, it is kept in its own paragraph (the image filter decides later
    whether it is furniture).
    """
    rows = _table_rows(table)
    if len(rows) != 1:
        return False
    cells = _row_cells(rows[0])
    if len(cells) != 3:
        return False
    if _table_has_merged_cells(table) or _table_has_style(table):
        return False
    if any(_nested_tables(cell) for cell in cells):
        return False
    texts = [text for text in (_cell_text(cell) for cell in cells) if text]
    if len(texts) < 2:
        return False
    trailing_dash = bool(_SPLIT_TEXT_TRAILING_RE.search(texts[0]))
    continuation = (
        trailing_dash
        or bool(_PUNCTUATION_ONLY_RE.match(texts[-1]))
        or _splits_a_word(texts[0], texts[1])
    )
    if not continuation:
        return False
    if not trailing_dash and all(len(text.split()) <= 2 for text in texts):
        # Two or three short independent values (a name, a label) are data.
        return False
    return True


def _run_has_text(run: object) -> bool:
    return any((node.text or "").strip() for node in run.findall(_W_T))


def _run_has_visual(run: object) -> bool:
    return any(
        run.find(".//" + tag) is not None
        for tag in (_W_DRAWING, _W_PICT, _W_OBJECT)
    )


def _replace_table_with_runs(table: object, cells: list[object]) -> None:
    """Replace the table with one text paragraph and one paragraph per visual."""
    text_runs: list[object] = []
    visual_runs: list[object] = []
    for cell in cells:
        for run in cell.iter(_W_R):
            if _run_has_visual(run):
                visual_runs.append(run)
            elif _run_has_text(run):
                text_runs.append(run)
    if text_runs:
        paragraph = OxmlElement("w:p")
        for run in text_runs:
            paragraph.append(copy.deepcopy(run))
        table.addprevious(paragraph)
    for run in visual_runs:
        paragraph = OxmlElement("w:p")
        paragraph.append(copy.deepcopy(run))
        table.addprevious(paragraph)
    _remove_table(table)


def _repair_split_sentence_tables(body: object) -> int:
    repaired = 0
    for table in list(body.iter(_W_TBL)):
        if not _is_attached(table, body):
            continue
        if not _split_sentence_1x3(table):
            continue
        _replace_table_with_runs(table, _row_cells(_table_rows(table)[0]))
        repaired += 1
    return repaired


def _remove_repeated_headers(body: object) -> int:
    """Delete short 1x1 text tables whose fingerprint repeats across the document.

    The threshold is the larger of `MIN_REPEATED_HEADER_TABLES` and half of the 1x1
    text tables, which approximates "half of the pages with a table": pdf2docx emits
    one header table per page. The snapshot is taken once so removing one header does
    not lower the threshold for the next one.
    """
    groups: dict[str, list[object]] = {}
    for table in body.iter(_W_TBL):
        fingerprint = _header_fingerprint(table)
        if fingerprint is not None:
            groups.setdefault(fingerprint, []).append(table)
    if not groups:
        return 0
    candidates = sum(len(tables) for tables in groups.values())
    threshold = max(MIN_REPEATED_HEADER_TABLES, math.ceil(candidates / 2))
    removed = 0
    for tables in groups.values():
        if len(tables) < threshold:
            continue
        for table in tables:
            _remove_table(table)
            removed += 1
    return removed


def repair_false_tables(document: Document) -> int:
    """Remove/false-table wrappers and rebuild word grids; return the count.

    Empty tables of any shape are deleted; 1x1 wrappers with visual/nested content
    and 1x2 frames with one visual and one content cell are flattened; one-row word
    grids become paragraphs. The loop repeats until nothing changes so nested frames
    and tables exposed by a flatten are handled (specs 10 and 18). Repeated header
    tables are removed last, on the document the other rules left (spec 19).
    """
    body = document.element.body
    references = count_image_references(document)
    repaired = 0
    while True:
        changed = 0
        for table in list(body.iter(_W_TBL)):
            if not _is_attached(table, body) or _table_has_content(table):
                continue
            repaired += len(list(table.iter(_W_TBL)))
            _remove_table(table)
            changed += 1
        for table in list(body.iter(_W_TBL)):
            if not _is_attached(table, body):
                continue
            if _is_mobiliary_image_table(table, references):
                _remove_table(table)
                repaired += 1
                changed += 1
        for table in list(body.iter(_W_TBL)):
            if not _is_attached(table, body):
                continue
            if _repair_wrapper(table) or _repair_frame(table):
                repaired += 1
                changed += 1
        for table in list(body.iter(_W_TBL)):
            if not _is_attached(table, body):
                continue
            cells = _cells(table)
            if any(
                _cell_has_visual(cell) or _nested_tables(cell)
                for cell in cells
            ):
                continue
            table_object = Table(table, document)
            text = _word_grid_text(table_object)
            if text is None:
                continue
            _replace_table_with_paragraph(table_object, text)
            repaired += 1
            changed += 1
        if not changed:
            break
    repaired += _repair_split_sentence_tables(body)
    repaired += _remove_repeated_headers(body)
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
