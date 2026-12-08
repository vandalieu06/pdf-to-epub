"""Tests for the shared DOCX page map (spec 0.3.0/11)."""

from __future__ import annotations

from docx import Document
from docx.enum.section import WD_SECTION
from docx.oxml.ns import qn

from pdf_to_epub.core.docx.pages import page_groups

_W_P = qn("w:p")
_W_SECTPR = qn("w:sectPr")


def _has_page_break(child: object) -> bool:
    return (
        child.tag == _W_P  # type: ignore[attr-defined]
        and child.find(".//" + _W_SECTPR) is not None  # type: ignore[attr-defined]
    )


def _texts(children: list[object]) -> list[str]:
    values: list[str] = []
    for child in children:
        if child.tag != _W_P:  # type: ignore[attr-defined]
            continue
        values.append(
            "".join(
                node.text or ""
                for node in child.iter()  # type: ignore[attr-defined]
                if node.tag == qn("w:t")
            )
        )
    return values


def test_one_group_per_section() -> None:
    document = Document()
    document.add_paragraph("Page 1 body")
    document.add_section(WD_SECTION.NEW_PAGE)
    document.add_paragraph("Page 2 body")
    document.add_section(WD_SECTION.NEW_PAGE)
    document.add_paragraph("Page 3 body")

    groups = page_groups(document)

    assert sorted(groups) == [1, 2, 3]
    assert _texts(groups[1]) == ["Page 1 body", ""]
    assert _texts(groups[2]) == ["Page 2 body", ""]
    assert _texts(groups[3]) == ["Page 3 body"]


def test_last_page_has_no_section_break_of_its_own() -> None:
    document = Document()
    document.add_paragraph("Page 1 body")
    document.add_section(WD_SECTION.NEW_PAGE)
    document.add_paragraph("Page 2 body")

    groups = page_groups(document)

    assert any(_has_page_break(child) for child in groups[1])
    assert not any(_has_page_break(child) for child in groups[2])
