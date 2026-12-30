from __future__ import annotations

import shutil
import zipfile
from pathlib import Path
from types import SimpleNamespace

import ebooklib
import pymupdf
import pytest
from docx import Document
from docx.enum.section import WD_SECTION
from ebooklib import epub

from pdf_to_epub.core.chunk import ChunkRange
from pdf_to_epub.core.config import ConversionOptions
from pdf_to_epub.core.errors import (
    ChapterValidationError,
    DocxStageError,
    ValidationError,
)
from pdf_to_epub.core.models import (
    Chapter,
    ConversionReport,
    DocxCleanReport,
    PdfChapterStart,
)
from pdf_to_epub.core.pdf.images import PdfImage
from pdf_to_epub.core.pipeline import run, run_split
from tests.conftest import (
    make_frame_table_docx,
    make_framed_png,
    make_textured_png,
    make_title_page_pdf,
)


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
    # The only image is a small solid colour, which is not a cover (spec 09).
    assert report.cover_path is None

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


def test_detected_chapters_skip_outline_read(
    tmp_path: Path, repeated_pdf: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    chapters = [
        PdfChapterStart(page=1, title="Capítulo 1"),
        PdfChapterStart(page=2, title="Capítulo 2"),
        PdfChapterStart(page=3, title="Capítulo 3"),
    ]

    def fail_read(*args, **kwargs):
        raise AssertionError("read_pdf_chapters should not be called")

    monkeypatch.setattr(
        "pdf_to_epub.core.pipeline.count_heading_paragraphs", lambda document: 25
    )
    monkeypatch.setattr("pdf_to_epub.core.pipeline.read_pdf_chapters", fail_read)
    options = ConversionOptions(
        input_pdf=repeated_pdf,
        output_epub=tmp_path / "book.epub",
        workdir=tmp_path / "work",
    )

    report = run(options, detected_chapters=chapters)

    assert report.split_mode == "book"
    assert report.pdf_chapters == 3


@pytest.mark.parametrize("part_of_split", [False, True])
def test_detected_chapters_respect_auto_threshold(
    tmp_path: Path,
    repeated_pdf: Path,
    monkeypatch: pytest.MonkeyPatch,
    part_of_split: bool,
) -> None:
    chapters = [
        PdfChapterStart(page=1, title="Capítulo 1"),
        PdfChapterStart(page=2, title="Capítulo 2"),
    ]

    def fail_read(*args, **kwargs):
        raise AssertionError("read_pdf_chapters should not be called")

    monkeypatch.setattr(
        "pdf_to_epub.core.pipeline.count_heading_paragraphs", lambda document: 5
    )
    monkeypatch.setattr("pdf_to_epub.core.pipeline.read_pdf_chapters", fail_read)
    monkeypatch.setattr(
        "pdf_to_epub.core.pipeline.inject_missing_headings",
        lambda document, chapters, **kwargs: 0,
    )
    options = ConversionOptions(
        input_pdf=repeated_pdf,
        output_epub=tmp_path / "book.epub",
        workdir=tmp_path / "work",
        part_of_split=part_of_split,
    )

    report = run(options, detected_chapters=chapters)

    assert report.pdf_chapters == (2 if part_of_split else 0)


def test_book_mode_uses_detected_chapters_without_reading_pdf(
    tmp_path: Path, repeated_pdf: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    chapters = [
        PdfChapterStart(page=1, title="Capítulo 1"),
        PdfChapterStart(page=2, title="Capítulo 2"),
        PdfChapterStart(page=3, title="Capítulo 3"),
    ]

    def fail_read(*args, **kwargs):
        raise AssertionError("read_pdf_chapters should not be called")

    monkeypatch.setattr("pdf_to_epub.core.pipeline.read_pdf_chapters", fail_read)
    options = ConversionOptions(
        input_pdf=repeated_pdf,
        output_epub=tmp_path / "book.epub",
        workdir=tmp_path / "work",
        split_mode="book",
    )

    report = run(options, detected_chapters=chapters)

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


def test_auto_with_two_detected_chapters_inside_a_part_injects_headings(
    tmp_path: Path, repeated_pdf: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    report, injected = _auto_detection_case(
        tmp_path, repeated_pdf, monkeypatch, part_of_split=True, count=2
    )

    assert report.pdf_chapters == 2
    assert injected == [2]


def test_auto_with_two_detected_chapters_outside_a_part_discards_them(
    tmp_path: Path, repeated_pdf: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    report, injected = _auto_detection_case(
        tmp_path, repeated_pdf, monkeypatch, part_of_split=False, count=2
    )

    assert report.pdf_chapters == 0
    assert injected == []


def test_auto_without_detected_chapters_in_a_part_changes_nothing(
    tmp_path: Path, repeated_pdf: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    report, injected = _auto_detection_case(
        tmp_path, repeated_pdf, monkeypatch, part_of_split=True, count=0
    )

    assert report.pdf_chapters == 0
    assert injected == []


def _auto_detection_case(
    tmp_path: Path,
    repeated_pdf: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    part_of_split: bool,
    count: int,
) -> tuple[ConversionReport, list[int]]:
    detected = [
        PdfChapterStart(page=index + 1, title=f"Capítulo {index + 1}")
        for index in range(count)
    ]
    injected: list[int] = []

    def fake_inject(document, chapters, **kwargs):  # type: ignore[no-untyped-def]
        injected.append(len(chapters))
        return 0

    def fake_read(path, *, allow_hidden: bool = True):  # type: ignore[no-untyped-def]
        return detected if allow_hidden else []

    monkeypatch.setattr(
        "pdf_to_epub.core.pipeline.count_heading_paragraphs", lambda document: 5
    )
    monkeypatch.setattr("pdf_to_epub.core.pipeline.read_pdf_chapters", fake_read)
    monkeypatch.setattr(
        "pdf_to_epub.core.pipeline.inject_missing_headings", fake_inject
    )
    options = ConversionOptions(
        input_pdf=repeated_pdf,
        output_epub=tmp_path / "book.epub",
        workdir=tmp_path / "work",
        part_of_split=part_of_split,
    )

    return run(options), injected


def test_cover_path_none_without_images(tmp_path: Path, repeated_pdf: Path) -> None:
    output = tmp_path / "book.epub"
    options = ConversionOptions(
        input_pdf=repeated_pdf,
        output_epub=output,
        workdir=tmp_path / "work",
    )
    report = run(options)
    assert report.cover_path is None


def _xhtml_contents(path: Path) -> dict[str, str]:
    with zipfile.ZipFile(path) as archive:
        return {
            name: archive.read(name).decode("utf-8")
            for name in archive.namelist()
            if name.endswith(".xhtml")
        }


def _cover_page(path: Path) -> str:
    pages = _xhtml_contents(path)
    return next(html for name, html in pages.items() if name.endswith("cover.xhtml"))


def _cover_src(path: Path) -> str:
    """Return the image referenced by cover.xhtml (relative to the EPUB root)."""
    html = _cover_page(path)
    start = html.index('src="') + len('src="')
    return html[start : html.index('"', start)]


def _epub_member(path: Path, suffix: str) -> bytes:
    with zipfile.ZipFile(path) as archive:
        name = next(n for n in archive.namelist() if n.endswith(suffix))
        return archive.read(name)


def _assert_cover_path_matches_epub(report_cover_path: Path, epub_path: Path) -> None:
    """`report.cover_path` must be the very image the EPUB uses as cover."""
    assert report_cover_path.exists()
    assert report_cover_path.read_bytes() == _epub_member(epub_path, _cover_src(epub_path))


def _two_image_pdf(path: Path, first: Path, second: Path) -> Path:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 60), "The Book", fontsize=9)
    page.insert_image(pymupdf.Rect(72, 100, 250, 300), filename=str(first))
    page.insert_image(pymupdf.Rect(72, 400, 250, 600), filename=str(second))
    doc.save(str(path))
    doc.close()
    return path


def test_cover_from_the_first_page_asset(tmp_path: Path, pdf_with_cover: Path) -> None:
    output = tmp_path / "book.epub"
    options = ConversionOptions(
        input_pdf=pdf_with_cover,
        output_epub=output,
        workdir=tmp_path / "work",
    )

    report = run(options)

    assert report.cover_path is not None
    _assert_cover_path_matches_epub(report.cover_path, output)
    cover = _cover_page(output)
    assert "images/img_0000" in cover
    # The chosen asset leaves the body, so it is never shown twice.
    body = "".join(
        html
        for name, html in _xhtml_contents(output).items()
        if not name.endswith("cover.xhtml")
    )
    assert "img_0000" not in body


def test_pdf_only_cover_keeps_every_docx_image(
    tmp_path: Path, png_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    texture = make_textured_png(tmp_path / "pdf-cover.png")
    source = _two_image_pdf(tmp_path / "two.pdf", png_file, texture)
    pdf_only = PdfImage(
        xref=99,
        media_type="image/png",
        data=texture.read_bytes(),
        width=420,
        height=640,
        digest="pdf-only",
        placements=1,
        first_page=1,
        first_bbox=(0.0, 0.0, 612.0, 792.0),
        first_page_size=(612.0, 792.0),
        first_page_text_chars=0,
        first_page_title_size=0.0,
        gray_std=60.0,
    )
    monkeypatch.setattr(
        "pdf_to_epub.core.pipeline.extract_pdf_images", lambda path: [pdf_only]
    )
    output = tmp_path / "book.epub"
    options = ConversionOptions(
        input_pdf=source,
        output_epub=output,
        workdir=tmp_path / "work",
    )

    report = run(options)

    assert report.cover_path is not None
    _assert_cover_path_matches_epub(report.cover_path, output)
    assert report.images_from_pdf == 0
    pages = _xhtml_contents(output)
    cover = next(html for name, html in pages.items() if name.endswith("cover.xhtml"))
    assert "images/cover_pdf.png" in cover
    body = "".join(html for name, html in pages.items() if not name.endswith("cover.xhtml"))
    assert "img_0000" in body
    assert "img_0001" in body


def test_render_cover_path_for_typographic_title_page(tmp_path: Path) -> None:
    pdf = make_title_page_pdf(tmp_path / "title.pdf", font_size=72)
    output = tmp_path / "book.epub"
    options = ConversionOptions(
        input_pdf=pdf,
        output_epub=output,
        workdir=tmp_path / "work",
    )

    report = run(options)

    assert report.cover_path is not None
    assert report.cover_path.read_bytes().startswith(b"\x89PNG")
    _assert_cover_path_matches_epub(report.cover_path, output)
    assert "images/cover_render.png" in _cover_page(output)


def test_external_cover_keeps_the_first_image_in_the_body(
    tmp_path: Path, pdf_with_image: Path, png_file: Path
) -> None:
    output = tmp_path / "book.epub"
    options = ConversionOptions(
        input_pdf=pdf_with_image,
        output_epub=output,
        workdir=tmp_path / "work",
        cover=png_file,
    )

    report = run(options)

    assert report.cover_path is not None
    assert report.cover_path.read_bytes() == png_file.read_bytes()
    _assert_cover_path_matches_epub(report.cover_path, output)
    pages = _xhtml_contents(output)
    cover = next(html for name, html in pages.items() if name.endswith("cover.xhtml"))
    assert "images/cover.png" in cover
    body = "".join(html for name, html in pages.items() if not name.endswith("cover.xhtml"))
    assert "img_0000" in body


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


def test_frame_table_is_flattened_end_to_end(
    tmp_path: Path, repeated_pdf: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = make_frame_table_docx(
        tmp_path / "frame.docx",
        heading="Capítulo 2: La puerta",
        body="Cuerpo dentro del marco.",
    )

    def fake_to_docx(pdf_path: Path, docx_path: Path, progress: object = None):
        shutil.copy(source, docx_path)
        return SimpleNamespace(ignored_pages=[])

    monkeypatch.setattr("pdf_to_epub.core.pipeline.to_docx", fake_to_docx)
    output = tmp_path / "book.epub"
    options = ConversionOptions(
        input_pdf=repeated_pdf,
        output_epub=output,
        workdir=tmp_path / "work",
        split_mode="book",
    )

    report = run(options)

    assert report.repaired_tables == 1
    assert report.chapters == 2
    pages = _xhtml_contents(output)
    chapter = next(html for html in pages.values() if "Cuerpo dentro del marco." in html)
    assert "<table" not in chapter
    assert "Capítulo 2: La puerta" in chapter


def _fake_to_docx(source: Path):  # type: ignore[no-untyped-def]
    def fake(pdf_path: Path, docx_path: Path, progress: object = None):
        shutil.copy(source, docx_path)
        return SimpleNamespace(ignored_pages=[])

    return fake


def _docx_with_one_image(tmp_path: Path, image: Path) -> Path:
    document = Document()
    document.add_paragraph("Body paragraph.")
    document.add_picture(str(image))
    path = tmp_path / "source.docx"
    document.save(str(path))
    return path


def _three_page_docx(tmp_path: Path) -> Path:
    document = Document()
    document.add_paragraph("Page 1 body")
    document.add_section(WD_SECTION.NEW_PAGE)
    document.add_paragraph("Page 2 body")
    document.add_section(WD_SECTION.NEW_PAGE)
    document.add_paragraph("Page 3 body")
    path = tmp_path / "three-pages.docx"
    document.save(str(path))
    return path


def _full_page_pdf_image(tmp_path: Path) -> PdfImage:
    data = make_textured_png(tmp_path / "recovered.png").read_bytes()
    return PdfImage(
        xref=77,
        media_type="image/png",
        data=data,
        width=420,
        height=640,
        digest="recovered",
        placements=1,
        first_page=2,
        first_bbox=(0.0, 0.0, 612.0, 792.0),
        first_page_size=(612.0, 792.0),
        gray_std=0.0,
    )


def test_filters_empty_frames_end_to_end(
    tmp_path: Path, repeated_pdf: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    frame = make_framed_png(tmp_path / "frame.png", size=(1200, 1600))
    source = _docx_with_one_image(tmp_path, frame)
    monkeypatch.setattr("pdf_to_epub.core.pipeline.to_docx", _fake_to_docx(source))
    output = tmp_path / "book.epub"
    options = ConversionOptions(
        input_pdf=repeated_pdf,
        output_epub=output,
        workdir=tmp_path / "work",
    )

    report = run(options)

    assert report.images_filtered == 1
    assert report.images_embedded == 0
    body = "".join(
        html
        for name, html in _xhtml_contents(output).items()
        if not name.endswith("cover.xhtml")
    )
    assert "<img" not in body


def test_keep_docx_images_disables_empty_frame_and_recovery(
    tmp_path: Path, repeated_pdf: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    frame = make_framed_png(tmp_path / "frame.png", size=(1200, 1600))
    source = _docx_with_one_image(tmp_path, frame)
    monkeypatch.setattr("pdf_to_epub.core.pipeline.to_docx", _fake_to_docx(source))
    monkeypatch.setattr(
        "pdf_to_epub.core.pipeline.extract_pdf_images",
        lambda path: [_full_page_pdf_image(tmp_path)],
    )
    output = tmp_path / "book.epub"
    options = ConversionOptions(
        input_pdf=repeated_pdf,
        output_epub=output,
        workdir=tmp_path / "work",
        use_pdf_images=False,
    )

    report = run(options)

    assert report.images_filtered == 0
    assert report.images_recovered == 0
    assert report.images_embedded == 1


def test_recovers_full_page_illustrations_end_to_end(
    tmp_path: Path, repeated_pdf: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _three_page_docx(tmp_path)
    monkeypatch.setattr("pdf_to_epub.core.pipeline.to_docx", _fake_to_docx(source))
    image = _full_page_pdf_image(tmp_path)
    monkeypatch.setattr(
        "pdf_to_epub.core.pipeline.extract_pdf_images", lambda path: [image]
    )
    output = tmp_path / "book.epub"
    options = ConversionOptions(
        input_pdf=repeated_pdf,
        output_epub=output,
        workdir=tmp_path / "work",
    )

    report = run(options)

    assert report.images_recovered == 1
    assert report.images_recovery_skipped == 0
    body = "".join(
        html
        for name, html in _xhtml_contents(output).items()
        if not name.endswith("cover.xhtml")
    )
    assert "img_r0000" in body


def test_cover_image_is_never_filtered(
    tmp_path: Path, pdf_with_cover: Path
) -> None:
    output = tmp_path / "book.epub"
    options = ConversionOptions(
        input_pdf=pdf_with_cover,
        output_epub=output,
        workdir=tmp_path / "work",
    )

    report = run(options)

    assert report.cover_path is not None
    assert report.images_filtered == 0


def test_geometry_reflow_uses_the_clean_pdf_and_reports_counters(
    tmp_path: Path, repeated_pdf: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    document = Document()
    document.add_paragraph("Body paragraph.")
    source = tmp_path / "geometry.docx"
    document.save(str(source))
    captured: dict[str, object] = {}

    def fake_clean(docx_path, **kwargs):  # type: ignore[no-untyped-def]
        captured.update(kwargs)
        return DocxCleanReport(
            geometry_splits=2,
            geometry_skipped=1,
            fallback_used=3,
            fallback_recovered=2,
            fallback_skipped=1,
        )

    monkeypatch.setattr("pdf_to_epub.core.pipeline.to_docx", _fake_to_docx(source))
    monkeypatch.setattr("pdf_to_epub.core.pipeline.clean_document", fake_clean)
    output = tmp_path / "book.epub"
    options = ConversionOptions(
        input_pdf=repeated_pdf,
        output_epub=output,
        workdir=tmp_path / "work",
    )

    report = run(options)

    assert captured["geometry_reflow"] is True
    assert str(captured["pdf_path"]).endswith(".clean.pdf")
    assert report.geometry_splits == 2
    assert report.geometry_skipped == 1
    assert report.fallback_used == 3
    assert report.fallback_recovered == 2
    assert report.fallback_skipped == 1


def _outline_three() -> list[PdfChapterStart]:
    return [
        PdfChapterStart(page=1, title="Capítulo 1"),
        PdfChapterStart(page=2, title="Capítulo 2"),
        PdfChapterStart(page=3, title="Capítulo 3"),
    ]


def _chapters_with_missing_and_stub() -> list[Chapter]:
    return [
        Chapter(
            title="Capítulo 1",
            html="<h1>Capítulo 1</h1><p>" + "x" * 60 + "</p>",
            file_name="chapter_0000.xhtml",
        ),
        Chapter(
            title="Capítulo 3",
            html="<h1>Capítulo 3</h1><p>" + "x" * 300 + "</p>",
            file_name="chapter_0001.xhtml",
            renamed_duplicate=True,
        ),
    ]


def test_validation_report_counts_missing_and_stub(
    tmp_path: Path, repeated_pdf: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "pdf_to_epub.core.pipeline.split_chapters",
        lambda *args, **kwargs: _chapters_with_missing_and_stub(),
    )
    monkeypatch.setattr(
        "pdf_to_epub.core.pipeline.read_pdf_chapters",
        lambda *args, **kwargs: _outline_three(),
    )
    output = tmp_path / "book.epub"
    options = ConversionOptions(
        input_pdf=repeated_pdf,
        output_epub=output,
        workdir=tmp_path / "work",
    )

    report = run(options)

    assert output.exists()
    assert report.renamed_duplicates == 1
    assert report.validation_errors >= 1
    assert report.validation_warnings >= 1
    assert "Capítulo 2" in report.missing_chapters
    assert "Capítulo 1" in report.stub_chapters
    assert report.chapter_number_gaps == []


def test_keep_tables_keeps_empty_and_wrapper_tables(
    tmp_path: Path, repeated_pdf: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    document = Document()
    document.add_paragraph("Body.")
    document.add_table(rows=1, cols=1)
    document.add_table(rows=1, cols=1)
    document.add_table(rows=1, cols=2)
    source = tmp_path / "tables.docx"
    document.save(str(source))
    monkeypatch.setattr("pdf_to_epub.core.pipeline.to_docx", _fake_to_docx(source))
    output = tmp_path / "book.epub"
    options = ConversionOptions(
        input_pdf=repeated_pdf,
        output_epub=output,
        workdir=tmp_path / "work",
        keep_tables=True,
    )

    report = run(options)

    assert report.repaired_tables == 0
    body = "".join(
        html
        for name, html in _xhtml_contents(output).items()
        if not name.endswith("cover.xhtml")
    )
    assert body.count("<table") == 3


def _repeated_header_docx(path: Path, count: int = 252) -> Path:
    document = Document()
    document.add_paragraph("Body.")
    for _ in range(count):
        document.add_table(rows=1, cols=1).cell(0, 0).text = "ASSASSIN"
    document.save(str(path))
    return path


def test_repeated_1x1_headers_are_removed(
    tmp_path: Path, repeated_pdf: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _repeated_header_docx(tmp_path / "headers.docx")
    monkeypatch.setattr("pdf_to_epub.core.pipeline.to_docx", _fake_to_docx(source))
    output = tmp_path / "book.epub"
    options = ConversionOptions(
        input_pdf=repeated_pdf,
        output_epub=output,
        workdir=tmp_path / "work",
    )

    report = run(options)

    assert report.repaired_tables == 252
    body = "".join(
        html
        for name, html in _xhtml_contents(output).items()
        if not name.endswith("cover.xhtml")
    )
    assert "<table" not in body
    assert "ASSASSIN" not in body


def test_keep_tables_keeps_repeated_1x1_headers(
    tmp_path: Path, repeated_pdf: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _repeated_header_docx(tmp_path / "headers.docx")
    monkeypatch.setattr("pdf_to_epub.core.pipeline.to_docx", _fake_to_docx(source))
    output = tmp_path / "book.epub"
    options = ConversionOptions(
        input_pdf=repeated_pdf,
        output_epub=output,
        workdir=tmp_path / "work",
        keep_tables=True,
    )

    report = run(options)

    assert report.repaired_tables == 0
    body = "".join(
        html
        for name, html in _xhtml_contents(output).items()
        if not name.endswith("cover.xhtml")
    )
    assert body.count("<table") == 252


def test_strict_chapters_raises_validation_error(
    tmp_path: Path, repeated_pdf: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "pdf_to_epub.core.pipeline.split_chapters",
        lambda *args, **kwargs: _chapters_with_missing_and_stub(),
    )
    monkeypatch.setattr(
        "pdf_to_epub.core.pipeline.read_pdf_chapters",
        lambda *args, **kwargs: _outline_three(),
    )
    options = ConversionOptions(
        input_pdf=repeated_pdf,
        output_epub=tmp_path / "book.epub",
        workdir=tmp_path / "work",
        strict_chapters=True,
    )

    with pytest.raises(ChapterValidationError):
        run(options)


def _chunks(count: int) -> list[ChunkRange]:
    return [
        ChunkRange(
            index=index,
            first_page=index,
            last_page=index,
            first_chapter=index,
            last_chapter=index,
            chapter_count=1,
        )
        for index in range(1, count + 1)
    ]


def _fake_slice(pdf: Path, chunk: ChunkRange, workdir: Path) -> Path:
    target = workdir / f"part{chunk.index:02d}.pdf"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"%PDF-1.4")
    return target


def test_run_split_calls_run_per_part(
    tmp_path: Path, repeated_pdf: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    chunks = _chunks(3)
    captured: list[ConversionOptions] = []

    def fake_run(options, *, progress=None):  # type: ignore[no-untyped-def]
        captured.append(options)
        return ConversionReport(
            input_pdf=options.input_pdf,
            output_epub=options.output_epub,
            chapters=2,
            elapsed_s=1.0,
        )

    monkeypatch.setattr(
        "pdf_to_epub.core.pipeline.plan_chunks", lambda *args, **kwargs: chunks
    )
    monkeypatch.setattr(
        "pdf_to_epub.core.pipeline.slice_pdf", _fake_slice
    )
    monkeypatch.setattr("pdf_to_epub.core.pipeline.run", fake_run)
    options = ConversionOptions(
        input_pdf=repeated_pdf,
        output_epub=tmp_path / "book.epub",
        workdir=tmp_path / "work",
        title="Libro",
        split_chapters=2,
    )

    reports = run_split(options)

    assert len(captured) == 3
    assert [option.output_epub.name for option in captured] == [
        "book.part01.epub",
        "book.part02.epub",
        "book.part03.epub",
    ]
    assert [option.title for option in captured] == [
        "Libro — Parte 1",
        "Libro — Parte 2",
        "Libro — Parte 3",
    ]
    assert [option.auto_cover for option in captured] == [True, False, False]
    assert all(option.split_chapters == 0 for option in captured)
    assert all(option.part_of_split for option in captured)
    assert [report.part_index for report in reports] == [1, 2, 3]
    assert all(report.part_total == 3 for report in reports)
    assert reports[0].part_range == "chapters 1–1, pages 1–1"


@pytest.mark.parametrize("mode", ["book", "webnovel"])
def test_run_split_keeps_explicit_split_mode_in_parts(
    tmp_path: Path, repeated_pdf: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    captured: list[ConversionOptions] = []

    def fake_run(options, *, progress=None):  # type: ignore[no-untyped-def]
        captured.append(options)
        return ConversionReport(
            input_pdf=options.input_pdf,
            output_epub=options.output_epub,
            chapters=1,
            elapsed_s=0.1,
        )

    monkeypatch.setattr(
        "pdf_to_epub.core.pipeline.plan_chunks", lambda *args, **kwargs: _chunks(2)
    )
    monkeypatch.setattr("pdf_to_epub.core.pipeline.slice_pdf", _fake_slice)
    monkeypatch.setattr("pdf_to_epub.core.pipeline.run", fake_run)
    options = ConversionOptions(
        input_pdf=repeated_pdf,
        output_epub=tmp_path / "book.epub",
        workdir=tmp_path / "work",
        split_chapters=2,
        split_mode=mode,  # type: ignore[arg-type]
    )

    run_split(options)

    assert [option.split_mode for option in captured] == [mode, mode]
    assert all(option.part_of_split for option in captured)


def test_run_split_fails_without_force_when_the_base_exists(
    tmp_path: Path, repeated_pdf: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = tmp_path / "book.epub"
    base.write_bytes(b"old")
    called: list[ConversionOptions] = []

    monkeypatch.setattr(
        "pdf_to_epub.core.pipeline.plan_chunks",
        lambda *args, **kwargs: _chunks(2),
    )
    monkeypatch.setattr(
        "pdf_to_epub.core.pipeline.slice_pdf", _fake_slice
    )
    monkeypatch.setattr(
        "pdf_to_epub.core.pipeline.run",
        lambda options, **kwargs: called.append(options),
    )
    options = ConversionOptions(
        input_pdf=repeated_pdf,
        output_epub=base,
        workdir=tmp_path / "work",
        split_chapters=2,
    )

    with pytest.raises(ValidationError, match="output already exists"):
        run_split(options)

    assert called == []
    assert base.read_bytes() == b"old"


def test_run_split_force_removes_the_base_and_stale_parts(
    tmp_path: Path, repeated_pdf: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = tmp_path / "book.epub"
    base.write_bytes(b"old")
    base_tmp = base.with_name(base.name + ".tmp")
    base_tmp.write_bytes(b"tmp")
    stale = base.with_name("book.part05.epub")
    stale.write_bytes(b"old")
    stale_tmp = stale.with_name(stale.name + ".tmp")
    stale_tmp.write_bytes(b"tmp")
    captured: list[ConversionOptions] = []

    monkeypatch.setattr(
        "pdf_to_epub.core.pipeline.plan_chunks",
        lambda *args, **kwargs: _chunks(2),
    )
    monkeypatch.setattr(
        "pdf_to_epub.core.pipeline.slice_pdf", _fake_slice
    )

    def fake_run(options, *, progress=None):  # type: ignore[no-untyped-def]
        captured.append(options)
        return ConversionReport(input_pdf=options.input_pdf)

    monkeypatch.setattr("pdf_to_epub.core.pipeline.run", fake_run)
    options = ConversionOptions(
        input_pdf=repeated_pdf,
        output_epub=base,
        workdir=tmp_path / "work",
        split_chapters=2,
        force=True,
    )

    reports = run_split(options)

    assert len(reports) == 2
    assert len(captured) == 2
    assert not base.exists()
    assert not base_tmp.exists()
    assert not stale.exists()
    assert not stale_tmp.exists()


def test_run_split_force_removes_stale_parts_with_brackets_in_the_stem(
    tmp_path: Path, repeated_pdf: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = tmp_path / "Myst [SkyNovels].epub"
    base.write_bytes(b"old")
    stale = tmp_path / "Myst [SkyNovels].part05.epub"
    stale.write_bytes(b"old")
    stale_tmp = stale.with_name(stale.name + ".tmp")
    stale_tmp.write_bytes(b"tmp")

    monkeypatch.setattr(
        "pdf_to_epub.core.pipeline.plan_chunks",
        lambda *args, **kwargs: _chunks(2),
    )
    monkeypatch.setattr(
        "pdf_to_epub.core.pipeline.slice_pdf", _fake_slice
    )
    monkeypatch.setattr(
        "pdf_to_epub.core.pipeline.run",
        lambda options, **kwargs: ConversionReport(input_pdf=options.input_pdf),
    )
    options = ConversionOptions(
        input_pdf=repeated_pdf,
        output_epub=base,
        workdir=tmp_path / "work",
        split_chapters=2,
        force=True,
    )

    run_split(options)

    assert not base.exists()
    assert not stale.exists()
    assert not stale_tmp.exists()


def test_run_split_with_one_chunk_calls_run_unchanged(
    tmp_path: Path, repeated_pdf: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    captured: list[ConversionOptions] = []
    captured_chapters: list[object] = []
    plan_chapters: list[list[PdfChapterStart]] = []
    chapters = [
        PdfChapterStart(page=1, title="Capítulo 1"),
        PdfChapterStart(page=2, title="Capítulo 2"),
        PdfChapterStart(page=3, title="Capítulo 3"),
    ]

    def fake_run(options, *, progress=None, detected_chapters=None):  # type: ignore[no-untyped-def]
        captured.append(options)
        captured_chapters.append(detected_chapters)
        return ConversionReport(input_pdf=options.input_pdf)

    def fake_plan(pdf, *, max_chapters=100, max_pages=0, chapters=None):  # type: ignore[no-untyped-def]
        plan_chapters.append(list(chapters or []))
        return [_chunks(1)[0]]

    monkeypatch.setattr(
        "pdf_to_epub.core.pipeline.read_pdf_chapters", lambda *args, **kwargs: chapters
    )
    monkeypatch.setattr("pdf_to_epub.core.pipeline.plan_chunks", fake_plan)
    monkeypatch.setattr("pdf_to_epub.core.pipeline.run", fake_run)
    options = ConversionOptions(
        input_pdf=repeated_pdf,
        output_epub=tmp_path / "book.epub",
        split_chapters=0,
    )

    reports = run_split(options)

    assert len(reports) == 1
    assert captured == [options]
    assert plan_chapters == [chapters]
    assert captured_chapters == [chapters]


def _single_chunk_case(
    tmp_path: Path,
    repeated_pdf: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    force: bool,
) -> tuple[Path, list[Path]]:
    base = tmp_path / "book.epub"
    stale = [tmp_path / "book.part01.epub", tmp_path / "book.part02.epub"]
    for path in stale:
        path.write_bytes(b"old")

    def fake_run(options, *, progress=None, detected_chapters=None):  # type: ignore[no-untyped-def]
        assert options.output_epub is not None
        options.output_epub.write_bytes(b"epub")
        return ConversionReport(
            input_pdf=options.input_pdf,
            output_epub=options.output_epub,
            chapters=1,
            elapsed_s=0.1,
        )

    monkeypatch.setattr(
        "pdf_to_epub.core.pipeline.plan_chunks",
        lambda *args, **kwargs: _chunks(1),
    )
    monkeypatch.setattr("pdf_to_epub.core.pipeline.run", fake_run)
    options = ConversionOptions(
        input_pdf=repeated_pdf,
        output_epub=base,
        workdir=tmp_path / "work",
        force=force,
    )

    reports = run_split(options)

    assert len(reports) == 1
    assert base.read_bytes() == b"epub"
    return base, stale


def test_run_split_force_removes_stale_parts_when_back_to_a_single_output(
    tmp_path: Path, repeated_pdf: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _base, stale = _single_chunk_case(
        tmp_path, repeated_pdf, monkeypatch, force=True
    )

    assert not any(path.exists() for path in stale)


def test_run_split_without_force_keeps_stale_parts_on_a_single_output(
    tmp_path: Path, repeated_pdf: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _base, stale = _single_chunk_case(
        tmp_path, repeated_pdf, monkeypatch, force=False
    )

    assert all(path.exists() for path in stale)


def test_run_split_failure_keeps_previous_parts(
    tmp_path: Path, repeated_pdf: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = 0
    messages: list[str] = []

    def fake_run(options, *, progress=None):  # type: ignore[no-untyped-def]
        nonlocal calls
        calls += 1
        if calls == 2:
            raise DocxStageError("part 2 broke")
        return ConversionReport(
            input_pdf=options.input_pdf, output_epub=options.output_epub
        )

    monkeypatch.setattr(
        "pdf_to_epub.core.pipeline.plan_chunks",
        lambda *args, **kwargs: _chunks(3),
    )
    monkeypatch.setattr(
        "pdf_to_epub.core.pipeline.slice_pdf", _fake_slice
    )
    monkeypatch.setattr("pdf_to_epub.core.pipeline.run", fake_run)
    options = ConversionOptions(
        input_pdf=repeated_pdf,
        output_epub=tmp_path / "book.epub",
        workdir=tmp_path / "work",
        split_chapters=2,
    )

    with pytest.raises(DocxStageError):
        run_split(options, progress=messages.append)

    assert calls == 2
    assert any("part 1/3 written" in message for message in messages)
    assert not any("part 2/3 written" in message for message in messages)
