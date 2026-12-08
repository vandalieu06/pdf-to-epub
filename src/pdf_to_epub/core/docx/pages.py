"""Map DOCX body blocks to PDF pages (one `w:sectPr` closes a page).

`pdf2docx` writes one section per PDF page. Both heading injection and full-page
image recovery need to know which body blocks belong to a page, so the mapping
lives here instead of privately in `headings`.
"""

from __future__ import annotations

from typing import Any

from docx import Document
from docx.oxml.ns import qn

_W_P = qn("w:p")
_W_SECTPR = qn("w:sectPr")


def page_groups(document: Document) -> dict[int, list[Any]]:
    """Group the body children by page, in document order.

    A paragraph that carries a `w:sectPr` closes the current page. The final
    section properties live directly under `w:body` (not in a paragraph), so the
    last page ends without a section break of its own.
    """
    pages: dict[int, list[Any]] = {}
    page = 1
    for child in document.element.body.iterchildren():
        pages.setdefault(page, []).append(child)
        if child.tag == _W_P and child.find(".//" + _W_SECTPR) is not None:
            page += 1
    return pages
