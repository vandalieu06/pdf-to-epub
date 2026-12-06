"""Tests for chapter detection directly in the PDF."""

from __future__ import annotations

from pathlib import Path

import pymupdf

from pdf_to_epub.core.pdf.chapters import is_toc_page, read_pdf_chapters


def _pdf_with_outline(path: Path) -> Path:
    doc = pymupdf.open()
    for _ in range(3):
        page = doc.new_page()
        page.insert_text((72, 72), "Body paragraph", fontsize=12)
    doc.set_toc([[1, "Capítulo 1", 1], [1, "Capítulo 2", 3]])
    doc.save(str(path))
    doc.close()
    return path


def test_outline_wins(tmp_path: Path) -> None:
    chapters = read_pdf_chapters(_pdf_with_outline(tmp_path / "outline.pdf"))
    assert [(chapter.page, chapter.title) for chapter in chapters] == [
        (1, "Capítulo 1"),
        (3, "Capítulo 2"),
    ]
    assert all(chapter.source == "outline" for chapter in chapters)


def test_outline_skips_front_matter_but_keeps_titles_per_page(
    tmp_path: Path,
) -> None:
    doc = pymupdf.open()
    for _ in range(3):
        page = doc.new_page()
        page.insert_text((72, 72), "Body paragraph", fontsize=12)
    doc.set_toc(
        [
            [1, "Cover", 1],
            [1, "Table of Contents", 1],
            [1, "Capítulo 1", 2],
            [1, "Capítulo 1 bis", 2],
            [1, "Capítulo 2", 3],
        ]
    )
    path = tmp_path / "outline-skip.pdf"
    doc.save(str(path))
    doc.close()

    chapters = read_pdf_chapters(path)
    assert [(chapter.page, chapter.title) for chapter in chapters] == [
        (2, "Capítulo 1"),
        (2, "Capítulo 1 bis"),
        (3, "Capítulo 2"),
    ]


def test_is_toc_page_detects_dot_leaders_and_header(tmp_path: Path) -> None:
    doc = pymupdf.open()
    toc = doc.new_page()
    toc.insert_text((72, 72), "Tabla de contenido", fontsize=12)
    for index in range(3):
        toc.insert_text(
            (72, 100 + index * 20),
            f"Capítulo {index + 1} ................ {index + 10}",
            fontsize=12,
        )
    body = doc.new_page()
    body.insert_text((72, 72), "Solo texto de cuerpo", fontsize=12)
    path = tmp_path / "toc-page.pdf"
    doc.save(str(path))
    doc.close()

    reopened = pymupdf.open(str(path))
    assert is_toc_page(reopened[0]) is True
    assert is_toc_page(reopened[1]) is False
    reopened.close()


def test_hidden_heading_under_image(tmp_path: Path, png_file: Path) -> None:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 100), "Capítulo 1", fontsize=12)
    page.insert_image(
        pymupdf.Rect(60, 80, 300, 140),
        filename=str(png_file),
        keep_proportion=False,
    )
    page.insert_text((72, 200), "Body paragraph", fontsize=12)
    path = tmp_path / "hidden.pdf"
    doc.save(str(path))
    doc.close()

    chapters = read_pdf_chapters(path)
    assert len(chapters) == 1
    assert chapters[0].page == 1
    assert chapters[0].title == "Capítulo 1"
    assert chapters[0].source == "hidden"


def test_hidden_detection_can_be_disabled(tmp_path: Path, png_file: Path) -> None:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 100), "Capítulo 1", fontsize=20)
    page.insert_image(
        pymupdf.Rect(60, 80, 300, 140),
        filename=str(png_file),
        keep_proportion=False,
    )
    path = tmp_path / "hidden-off.pdf"
    doc.save(str(path))
    doc.close()

    assert read_pdf_chapters(path, allow_hidden=False) == []


def _typography_pdf(path: Path, *, pages: int = 3) -> Path:
    doc = pymupdf.open()
    for index in range(pages):
        page = doc.new_page()
        page.insert_text((72, 72), f"Sección {index + 1}", fontsize=20)
        for line in range(12):
            page.insert_text((72, 110 + line * 18), "Body paragraph text.", fontsize=12)
    doc.save(str(path))
    doc.close()
    return path


def test_detects_headings_by_typography(tmp_path: Path) -> None:
    chapters = read_pdf_chapters(_typography_pdf(tmp_path / "typography.pdf"))

    assert [chapter.title for chapter in chapters] == [
        "Sección 1",
        "Sección 2",
        "Sección 3",
    ]
    assert all(chapter.source == "typography" for chapter in chapters)


def test_typography_ignores_drop_caps(tmp_path: Path) -> None:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "D", fontsize=72)
    page.insert_text((96, 80), "urante la Primera Cruzada", fontsize=12)
    for line in range(12):
        page.insert_text((72, 110 + line * 18), "Body paragraph text.", fontsize=12)
    path = tmp_path / "dropcap.pdf"
    doc.save(str(path))
    doc.close()

    assert read_pdf_chapters(path) == []


def test_typography_joins_a_two_line_heading(tmp_path: Path) -> None:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text(
        (72, 72), "Armamento de la\nCruzada de Trincheras", fontsize=20
    )
    for line in range(12):
        page.insert_text((72, 150 + line * 18), "Body paragraph text.", fontsize=12)
    path = tmp_path / "multiline.pdf"
    doc.save(str(path))
    doc.close()

    chapters = read_pdf_chapters(path)

    assert [chapter.title for chapter in chapters] == [
        "Armamento de la Cruzada de Trincheras"
    ]


def test_typography_skips_toc_pages(tmp_path: Path) -> None:
    doc = pymupdf.open()
    toc = doc.new_page()
    toc.insert_text((72, 72), "Sección falsa", fontsize=20)
    for index in range(3):
        toc.insert_text(
            (72, 120 + index * 18),
            f"Entrada {index + 1} ................ {index + 10}",
            fontsize=12,
        )
    body = doc.new_page()
    for line in range(4):
        body.insert_text((72, 72 + line * 18), "Body paragraph text.", fontsize=12)
    path = tmp_path / "toc-typography.pdf"
    doc.save(str(path))
    doc.close()

    assert read_pdf_chapters(path) == []


def test_typography_keeps_a_long_title(tmp_path: Path) -> None:
    title = "Capítulo 1: " + ("título muy largo " * 8)
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_textbox(pymupdf.Rect(72, 72, 520, 240), title.strip(), fontsize=20)
    for line in range(12):
        page.insert_text((72, 260 + line * 18), "Body paragraph text.", fontsize=12)
    path = tmp_path / "long-title.pdf"
    doc.save(str(path))
    doc.close()

    chapters = read_pdf_chapters(path)

    assert len(chapters) == 1
    assert len(chapters[0].title) > 100
    assert chapters[0].source == "typography"


def test_no_outline_and_no_hidden_yields_empty(tmp_path: Path) -> None:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Only body text", fontsize=12)
    path = tmp_path / "plain.pdf"
    doc.save(str(path))
    doc.close()

    assert read_pdf_chapters(path) == []
