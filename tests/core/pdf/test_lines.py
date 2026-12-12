"""Tests for PDF line extraction (spec 0.3.0/12)."""

from __future__ import annotations

from pathlib import Path

import pymupdf

from pdf_to_epub.core.pdf.lines import extract_lines
from tests.conftest import make_png


def _synthetic_pdf(path: Path, image: Path) -> Path:
    document = pymupdf.open()
    page = document.new_page(width=400, height=600)
    page.insert_text((72, 30), "HEADER LINE", fontsize=10)
    page.insert_text((72, 100), "uno  dos tres", fontsize=12)
    page.insert_text((72, 140), "cuatro cinco", fontsize=12)
    page.insert_text((72, 180), "seis siete", fontsize=12)
    page.insert_text((72, 580), "FOOTER 9", fontsize=10)

    second = document.new_page(width=400, height=600)
    second.insert_image(pymupdf.Rect(50, 50, 350, 550), filename=str(image))
    document.save(str(path))
    document.close()
    return path


def test_extract_lines_groups_orders_and_drops_margins(tmp_path: Path) -> None:
    image = make_png(tmp_path / "image.png")
    pdf = _synthetic_pdf(tmp_path / "lines.pdf", image)

    pages = extract_lines(pdf)

    assert list(pages) == [1]
    lines = pages[1]
    assert [line.text for line in lines] == [
        "uno dos tres",
        "cuatro cinco",
        "seis siete",
    ]
    assert all(line.x1 > line.x0 for line in lines)
    assert [word.text for word in lines[0].words] == ["uno", "dos", "tres"]
    assert lines[0].words[0].x0 < lines[0].words[1].x0 < lines[0].words[2].x0
    assert all(word.x1 > word.x0 for line in lines for word in line.words)


def test_page_without_text_is_omitted(tmp_path: Path) -> None:
    image = make_png(tmp_path / "image.png")
    pdf = _synthetic_pdf(tmp_path / "lines.pdf", image)

    pages = extract_lines(pdf)

    assert 2 not in pages
