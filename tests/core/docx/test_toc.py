"""Tests for formatting the original TOC extracted from the PDF."""

from __future__ import annotations

from pathlib import Path

from docx import Document

from pdf_to_epub.core.docx.clean import clean_document
from pdf_to_epub.core.docx.toc import format_toc_paragraphs
from pdf_to_epub.core.epub.split import heading_level


def _toc_document(lines: list[str]) -> Document:
    document = Document()
    paragraph = document.add_paragraph()
    for index, line in enumerate(lines):
        if index:
            paragraph.add_run().add_break()
        paragraph.add_run(line)
    return document


def test_splits_toc_into_one_paragraph_per_entry() -> None:
    document = _toc_document(
        [
            "Contenido",
            "Prólogo: El héroe y la reina demonio ................ 4",
            "Capítulo 1: Mi vida comienza en otro mundo .......... 6",
            "Capítulo 2: Primero fueron dos ...................... 74",
        ]
    )

    formatted = format_toc_paragraphs(document)

    assert formatted == 3
    assert [paragraph.text for paragraph in document.paragraphs] == [
        "Contenido",
        "Prólogo: El héroe y la reina demonio ................ 4",
        "Capítulo 1: Mi vida comienza en otro mundo .......... 6",
        "Capítulo 2: Primero fueron dos ...................... 74",
    ]


def test_splits_toc_without_line_breaks() -> None:
    document = Document()
    paragraph = document.add_paragraph()
    for text in [
        "Personajes ................ 4 ",
        "Prologo ................ 5",
        "Capítulo I: Un título que ",
        "ocupa dos líneas ................ 17 ",
        "Epilogo ................ 20",
    ]:
        paragraph.add_run(text)

    formatted = format_toc_paragraphs(document)

    assert formatted == 4
    assert [paragraph.text for paragraph in document.paragraphs] == [
        "Personajes ................ 4 ",
        "Prologo ................ 5",
        "Capítulo I: Un título que ocupa dos líneas ................ 17 ",
        "Epilogo ................ 20",
    ]


def test_splits_a_single_run_with_several_entries() -> None:
    document = Document()
    document.add_paragraph(
        "Contenido Prólogo ................ 4 Capítulo 1 ................ 6 "
        "Capítulo 2 ................ 74"
    )

    formatted = format_toc_paragraphs(document)

    assert formatted == 3
    assert [paragraph.text for paragraph in document.paragraphs] == [
        "Contenido",
        "Prólogo ................ 4",
        "Capítulo 1 ................ 6",
        "Capítulo 2 ................ 74",
    ]


def test_splits_title_without_dot_leaders() -> None:
    document = Document()
    paragraph = document.add_paragraph()
    for text in [
        "Capítulo XXXII: Una charla 200 ",
        "Capítulo XXXIII: Otra .......................... 210 ",
        "Capítulo XXXIV: Tercera ........................ 214 ",
        "Capítulo XXXV: Cuarta .......................... 222 ",
    ]:
        paragraph.add_run(text)

    formatted = format_toc_paragraphs(document)

    assert formatted == 4
    assert [paragraph.text.strip() for paragraph in document.paragraphs] == [
        "Capítulo XXXII: Una charla 200",
        "Capítulo XXXIII: Otra .......................... 210",
        "Capítulo XXXIV: Tercera ........................ 214",
        "Capítulo XXXV: Cuarta .......................... 222",
    ]
    assert all(paragraph.style.name == "TOC Entry" for paragraph in document.paragraphs)
    assert all(heading_level(paragraph) == 0 for paragraph in document.paragraphs)


def test_splits_merged_entries_in_a_single_run() -> None:
    document = Document()
    document.add_paragraph(
        "Capítulo XXXII: Una charla 200 Capítulo XXXIII: Otra .......................... 210 "
        "Capítulo XXXIV: Tercera ........................ 214 "
        "Capítulo XXXV: Cuarta .......................... 222"
    )

    formatted = format_toc_paragraphs(document)

    assert formatted == 4
    assert [paragraph.text.strip() for paragraph in document.paragraphs] == [
        "Capítulo XXXII: Una charla 200",
        "Capítulo XXXIII: Otra .......................... 210",
        "Capítulo XXXIV: Tercera ........................ 214",
        "Capítulo XXXV: Cuarta .......................... 222",
    ]


def test_joins_a_title_split_across_two_lines() -> None:
    document = _toc_document(
        [
            "Capítulo 1: Un título que",
            "ocupa dos líneas ................ 6",
            "Capítulo 2: Corto ................ 10",
            "Capítulo 3: Otro ................ 20",
        ]
    )

    formatted = format_toc_paragraphs(document)

    assert formatted == 3
    assert [paragraph.text for paragraph in document.paragraphs] == [
        "Capítulo 1: Un título que ocupa dos líneas ................ 6",
        "Capítulo 2: Corto ................ 10",
        "Capítulo 3: Otro ................ 20",
    ]


def test_leaves_prose_with_ellipsis_untouched() -> None:
    document = Document()
    document.add_paragraph("Espera... no lo sé. ....")

    formatted = format_toc_paragraphs(document)

    assert formatted == 0
    assert document.paragraphs[0].text == "Espera... no lo sé. ...."


def test_clean_document_formats_toc_before_reflow(tmp_path: Path) -> None:
    path = tmp_path / "toc.docx"
    _toc_document(
        [
            "Prólogo ................ 4",
            "Capítulo 1 ................ 6",
            "Capítulo 2 ................ 74",
        ]
    ).save(str(path))

    report = clean_document(path)

    assert report.formatted_toc_entries == 3
    texts = [paragraph.text for paragraph in Document(str(path)).paragraphs]
    assert texts == [
        "Prólogo ................ 4",
        "Capítulo 1 ................ 6",
        "Capítulo 2 ................ 74",
    ]


def test_clean_document_can_disable_toc_formatting(tmp_path: Path) -> None:
    path = tmp_path / "toc.docx"
    _toc_document(
        [
            "Prólogo ................ 4",
            "Capítulo 1 ................ 6",
            "Capítulo 2 ................ 74",
        ]
    ).save(str(path))

    report = clean_document(path, format_toc=False)

    assert report.formatted_toc_entries == 0
    texts = [
        paragraph.text
        for paragraph in Document(str(path)).paragraphs
        if paragraph.text.strip()
    ]
    assert len(texts) == 1


def test_formatting_is_idempotent() -> None:
    document = _toc_document(
        [
            "Prólogo ................ 4",
            "Capítulo 1 ................ 6",
            "Capítulo 2 ................ 74",
        ]
    )
    assert format_toc_paragraphs(document) == 3
    before = [paragraph.text for paragraph in document.paragraphs]

    assert format_toc_paragraphs(document) == 0
    assert [paragraph.text for paragraph in document.paragraphs] == before


def test_splits_a_dotless_index_into_entries() -> None:
    document = Document()
    paragraph = document.add_paragraph()
    paragraph.add_run("Table of Contents")
    paragraph.add_run("Capítulo 1: El inicio")
    paragraph.add_run("Capítulo 2: El final")
    paragraph.add_run("Epílogo")

    formatted = format_toc_paragraphs(document)

    assert formatted == 3
    texts = [item.text for item in document.paragraphs]
    assert texts[0] == "Table of Contents"
    assert "Capítulo 1: El inicio" in texts
    assert all(item.style.name == "TOC Entry" for item in document.paragraphs)
