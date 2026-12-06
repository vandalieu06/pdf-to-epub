"""Tests for heading injection into the intermediate DOCX."""

from __future__ import annotations

from docx import Document
from docx.enum.section import WD_SECTION

from pdf_to_epub.core.docx.headings import (
    count_heading_paragraphs,
    inject_missing_headings,
)
from pdf_to_epub.core.models import PdfChapterStart


def _two_page_docx() -> Document:
    document = Document()
    document.add_paragraph("Page 1 body")
    document.add_section(WD_SECTION.NEW_PAGE)
    document.add_paragraph("Page 2 body")
    return document


def _page_two(paragraphs: list[tuple[str, str | None]]) -> Document:
    document = Document()
    document.add_paragraph("Page 1 body")
    document.add_section(WD_SECTION.NEW_PAGE)
    for text, style in paragraphs:
        paragraph = document.add_paragraph(text)
        if style is not None:
            paragraph.style = style
    return document


def test_injects_heading_on_matching_page() -> None:
    document = _two_page_docx()
    injected = inject_missing_headings(
        document, [PdfChapterStart(page=2, title="Capítulo 1")]
    )

    assert injected == 1
    assert [paragraph.text for paragraph in document.paragraphs] == [
        "Page 1 body",
        "",
        "Capítulo 1",
        "Page 2 body",
    ]
    assert count_heading_paragraphs(document) == 1


def test_does_not_inject_when_page_already_has_heading() -> None:
    document = _two_page_docx()
    document.paragraphs[2].insert_paragraph_before("Capítulo 1").style = "Heading 1"

    injected = inject_missing_headings(
        document, [PdfChapterStart(page=2, title="Capítulo 1")]
    )

    assert injected == 0
    assert count_heading_paragraphs(document) == 1


def test_ignores_pages_outside_the_document() -> None:
    document = _two_page_docx()
    injected = inject_missing_headings(
        document, [PdfChapterStart(page=99, title="Capítulo 99")]
    )
    assert injected == 0


def test_anchors_heading_to_title_mid_page() -> None:
    document = _page_two(
        [
            ("End of chapter 1.", None),
            ("Cultivación Dual – Capítulo 2: La puerta", None),
            ("Start of chapter 2.", None),
        ]
    )
    injected = inject_missing_headings(
        document,
        [PdfChapterStart(page=2, title="Cultivación Dual – Capítulo 2: La puerta")],
    )

    assert injected == 1
    assert [paragraph.text for paragraph in document.paragraphs] == [
        "Page 1 body",
        "",
        "End of chapter 1.",
        "Cultivación Dual – Capítulo 2: La puerta",
        "Start of chapter 2.",
    ]
    assert document.paragraphs[3].style.name == "Heading 1"


def test_splits_title_welded_to_body() -> None:
    document = _page_two([("Capítulo 2: La puerta El sol brillaba.", None)])
    injected = inject_missing_headings(
        document, [PdfChapterStart(page=2, title="Capítulo 2: La puerta")]
    )

    assert injected == 1
    assert [paragraph.text for paragraph in document.paragraphs] == [
        "Page 1 body",
        "",
        "Capítulo 2: La puerta",
        "El sol brillaba.",
    ]
    assert document.paragraphs[2].style.name == "Heading 1"


def test_splits_title_embedded_in_middle_of_paragraph() -> None:
    document = _page_two(
        [
            (
                "Texto previo del Cap. 1. Cultivación Dual – Capítulo 1: Su Yang "
                "Dos figuras estaban allí.",
                None,
            )
        ]
    )
    injected = inject_missing_headings(
        document,
        [PdfChapterStart(page=2, title="Cultivación Dual – Capítulo 1: Su Yang")],
    )

    assert injected == 1
    assert [paragraph.text for paragraph in document.paragraphs] == [
        "Page 1 body",
        "",
        "Texto previo del Cap. 1.",
        "Cultivación Dual – Capítulo 1: Su Yang",
        "Dos figuras estaban allí.",
    ]
    assert document.paragraphs[3].style.name == "Heading 1"


def test_keeps_inline_formatting_in_prefix_and_suffix() -> None:
    document = _two_page_docx()
    paragraph = document.add_paragraph()
    paragraph.add_run("Prefacio. ")
    title_run = paragraph.add_run("Capítulo 3: Título")
    title_run.bold = True
    suffix_run = paragraph.add_run("Cuerpo final.")
    suffix_run.italic = True

    injected = inject_missing_headings(
        document, [PdfChapterStart(page=2, title="Capítulo 3: Título")]
    )

    assert injected == 1
    paragraphs = document.paragraphs
    prefix = next(item for item in paragraphs if item.text == "Prefacio.")
    heading = next(item for item in paragraphs if item.text == "Capítulo 3: Título")
    suffix = next(item for item in paragraphs if item.text == "Cuerpo final.")
    assert heading.style.name == "Heading 1"
    assert suffix.runs[0].italic is True
    assert not prefix.runs[0].italic


def test_does_not_inject_when_title_is_missing_and_page_has_heading() -> None:
    document = _page_two([("Otra cosa", "Heading 1"), ("Body", None)])
    injected = inject_missing_headings(
        document, [PdfChapterStart(page=2, title="Capítulo 9: Ausente")]
    )
    assert injected == 0
