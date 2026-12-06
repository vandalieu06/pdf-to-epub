from __future__ import annotations

from pathlib import Path

import ebooklib
import pymupdf
import pytest
from ebooklib import epub

from pdf_to_epub.core.config import ConversionOptions
from pdf_to_epub.core.errors import ValidationError
from pdf_to_epub.core.models import PdfChapterStart
from pdf_to_epub.core.pipeline import run


def _mid_page_chapters_pdf(path: Path) -> Path:
    """Build a PDF whose chapter titles fall in the middle of each page."""
    doc = pymupdf.open()
    sections = [
        ("Capítulo 1: Primero", "Cuerpo uno."),
        ("Final del capítulo uno.", "Capítulo 2: Segundo", "Cuerpo dos."),
        ("Final del capítulo dos.", "Capítulo 3: Tercero", "Cuerpo tres."),
    ]
    for lines in sections:
        page = doc.new_page()
        for line_index, line in enumerate(lines):
            y = 72 if line_index == 0 else 400 + (line_index - 1) * 38
            page.insert_text((72, y), line, fontsize=12)
    doc.set_toc(
        [
            [1, "Capítulo 2: Segundo", 2],
            [1, "Capítulo 3: Tercero", 3],
        ]
    )
    doc.save(str(path))
    doc.close()
    return path


def test_validate_missing_input(tmp_path: Path) -> None:
    options = ConversionOptions(input_pdf=tmp_path / "missing.pdf")
    with pytest.raises(ValidationError):
        run(options)


def test_validate_refuses_overwrite(tmp_path: Path, repeated_pdf: Path) -> None:
    output = tmp_path / "exists.epub"
    output.write_bytes(b"x")
    options = ConversionOptions(input_pdf=repeated_pdf, output_epub=output)
    with pytest.raises(ValidationError):
        run(options)


def test_end_to_end(tmp_path: Path, pdf_with_image: Path) -> None:
    output = tmp_path / "book.epub"
    options = ConversionOptions(input_pdf=pdf_with_image, output_epub=output)
    report = run(options)

    assert report.output_epub == output
    assert output.exists()
    assert report.chapters >= 1
    assert report.images_embedded >= 1
    assert report.cover_path is not None and report.cover_path.exists()

    book = epub.read_epub(str(output))
    assert book.get_metadata("DC", "title")


def test_default_removes_intermediates(tmp_path: Path, repeated_pdf: Path) -> None:
    output = tmp_path / "book.epub"
    options = ConversionOptions(
        input_pdf=repeated_pdf,
        output_epub=output,
        workdir=tmp_path / "work",
    )
    report = run(options)

    assert output.exists()
    assert report.docx_path is not None
    assert not report.docx_path.exists()
    assert report.clean_pdf_path is None or not report.clean_pdf_path.exists()


def test_keep_intermediate(tmp_path: Path, repeated_pdf: Path) -> None:
    output = tmp_path / "book.epub"
    options = ConversionOptions(
        input_pdf=repeated_pdf,
        output_epub=output,
        workdir=tmp_path / "work",
        keep_intermediate=True,
    )
    report = run(options)

    assert report.docx_path is not None and report.docx_path.exists()
    assert report.clean_pdf_path is not None and report.clean_pdf_path.exists()


def test_outline_forces_book_mode(
    tmp_path: Path, repeated_pdf: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    outline = [
        PdfChapterStart(page=1, title="Capítulo 1"),
        PdfChapterStart(page=2, title="Capítulo 2"),
        PdfChapterStart(page=3, title="Capítulo 3"),
    ]
    monkeypatch.setattr(
        "pdf_to_epub.core.pipeline.count_heading_paragraphs", lambda document: 25
    )
    monkeypatch.setattr(
        "pdf_to_epub.core.pipeline.read_pdf_chapters", lambda *args, **kwargs: outline
    )
    output = tmp_path / "book.epub"
    options = ConversionOptions(
        input_pdf=repeated_pdf,
        output_epub=output,
        workdir=tmp_path / "work",
    )

    report = run(options)

    assert report.split_mode == "book"
    assert report.pdf_chapters == 3


def test_typography_detection_forces_book_mode(
    tmp_path: Path, repeated_pdf: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    typography = [
        PdfChapterStart(page=1, title="Sección 1", source="typography"),
        PdfChapterStart(page=2, title="Sección 2", source="typography"),
        PdfChapterStart(page=3, title="Sección 3", source="typography"),
    ]

    def fake_read(path: object, *, allow_hidden: bool = True) -> list[PdfChapterStart]:
        return [] if not allow_hidden else typography

    monkeypatch.setattr(
        "pdf_to_epub.core.pipeline.count_heading_paragraphs", lambda document: 25
    )
    monkeypatch.setattr("pdf_to_epub.core.pipeline.read_pdf_chapters", fake_read)
    output = tmp_path / "book.epub"
    options = ConversionOptions(
        input_pdf=repeated_pdf,
        output_epub=output,
        workdir=tmp_path / "work",
    )

    report = run(options)

    assert report.split_mode == "book"
    assert report.pdf_chapters == 3


def test_explicit_webnovel_ignores_the_outline(
    tmp_path: Path, repeated_pdf: Path
) -> None:
    output = tmp_path / "book.epub"
    options = ConversionOptions(
        input_pdf=repeated_pdf,
        output_epub=output,
        workdir=tmp_path / "work",
        split_mode="webnovel",
    )

    report = run(options)

    assert report.split_mode == "webnovel"
    assert report.pdf_chapters == 0


def test_cover_path_none_without_images(tmp_path: Path, repeated_pdf: Path) -> None:
    output = tmp_path / "book.epub"
    options = ConversionOptions(
        input_pdf=repeated_pdf,
        output_epub=output,
        workdir=tmp_path / "work",
    )
    report = run(options)
    assert report.cover_path is None


def test_chapters_with_mid_page_titles_keep_their_own_content(tmp_path: Path) -> None:
    pdf = _mid_page_chapters_pdf(tmp_path / "scroll.pdf")
    output = tmp_path / "book.epub"
    options = ConversionOptions(
        input_pdf=pdf,
        output_epub=output,
        workdir=tmp_path / "work",
        keep_intermediate=True,
    )
    report = run(options)

    assert report.chapters == 3
    book = epub.read_epub(str(output))
    documents = [
        item.get_content().decode("utf-8")
        for item in book.get_items_of_type(ebooklib.ITEM_DOCUMENT)
    ]
    chapter_one = next(doc for doc in documents if "Cuerpo uno." in doc)
    chapter_two = next(doc for doc in documents if "Cuerpo dos." in doc)
    chapter_three = next(doc for doc in documents if "Cuerpo tres." in doc)

    assert "Final del capítulo uno." in chapter_one
    assert "Final del capítulo uno." not in chapter_two
    assert "Final del capítulo dos." in chapter_two
    assert "Final del capítulo dos." not in chapter_three
    # The title is in the injected <h1> and no longer repeated in the body.
    assert chapter_two.count("Capítulo 2: Segundo") == 1
