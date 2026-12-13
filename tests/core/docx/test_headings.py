"""Tests for heading injection into the intermediate DOCX."""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml.ns import qn

from pdf_to_epub.core.docx.clean import clean_document
from pdf_to_epub.core.docx.headings import (
    count_heading_paragraphs,
    inject_missing_headings,
)
from pdf_to_epub.core.docx.images import extract_images
from pdf_to_epub.core.epub.split import split_chapters
from pdf_to_epub.core.models import PdfChapterStart
from tests.conftest import make_frame_table_docx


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


def _three_page_docx() -> Document:
    document = Document()
    document.add_paragraph("Page 1 body")
    document.add_section(WD_SECTION.NEW_PAGE)
    document.add_paragraph("End of chapter 0.")
    document.add_paragraph("Cultivación Dual – Capítulo 1: Título")
    document.add_paragraph("Body 1")
    document.add_section(WD_SECTION.NEW_PAGE)
    document.add_paragraph("Page 3 body")
    return document


def test_finds_title_one_page_before_the_outline_page() -> None:
    document = _three_page_docx()

    injected = inject_missing_headings(
        document,
        [PdfChapterStart(page=3, title="Cultivación Dual – Capítulo 1: Título")],
    )

    assert injected == 1
    texts = [paragraph.text for paragraph in document.paragraphs]
    index = texts.index("Cultivación Dual – Capítulo 1: Título")
    assert document.paragraphs[index].style.name == "Heading 1"
    assert "Page 3 body" in texts


def test_does_not_inject_fallback_on_a_toc_page() -> None:
    document = _two_page_docx()
    document.styles.add_style("TOC Entry", WD_STYLE_TYPE.PARAGRAPH)
    paragraph = document.add_paragraph("Capítulo 9: Foo 100")
    paragraph.style = "TOC Entry"

    injected = inject_missing_headings(
        document, [PdfChapterStart(page=2, title="Capítulo 9: Foo")]
    )

    assert injected == 0
    assert paragraph.style.name == "TOC Entry"


def test_textual_heading_does_not_block_fallback_when_strict() -> None:
    document = _page_two([("Capítulo 1", None), ("Body", None)])

    injected = inject_missing_headings(
        document,
        [PdfChapterStart(page=2, title="Chapter One")],
        textual_headings=False,
    )

    assert injected == 1
    assert document.paragraphs[2].text == "Chapter One"
    assert document.paragraphs[2].style.name == "Heading 1"


def test_textual_heading_blocks_fallback_by_default() -> None:
    document = _page_two([("Capítulo 1", None), ("Body", None)])

    injected = inject_missing_headings(
        document, [PdfChapterStart(page=2, title="Chapter One")]
    )

    assert injected == 0


def test_injects_two_chapters_on_the_same_page() -> None:
    document = _page_two(
        [
            ("Capítulo 1: Uno", None),
            ("Body one", None),
            ("Capítulo 2: Dos", None),
            ("Body two", None),
        ]
    )

    injected = inject_missing_headings(
        document,
        [
            PdfChapterStart(page=2, title="Capítulo 1: Uno"),
            PdfChapterStart(page=2, title="Capítulo 2: Dos"),
        ],
    )

    assert injected == 2
    styles = {paragraph.text: paragraph.style.name for paragraph in document.paragraphs}
    assert styles["Capítulo 1: Uno"] == "Heading 1"
    assert styles["Capítulo 2: Dos"] == "Heading 1"


def test_matches_a_title_split_inside_a_word() -> None:
    document = _page_two(
        [
            (
                "Capítulo 2: El Vampiro (Batall a a Muerte) El sol brillaba.",
                None,
            )
        ]
    )
    injected = inject_missing_headings(
        document,
        [PdfChapterStart(page=2, title="Capítulo 2: El Vampiro (Batalla a Muerte)")],
    )

    assert injected == 1
    assert [paragraph.text for paragraph in document.paragraphs] == [
        "Page 1 body",
        "",
        "Capítulo 2: El Vampiro (Batalla a Muerte)",
        "El sol brillaba.",
    ]


def test_matches_a_colonless_docx_title() -> None:
    document = _page_two([("Capítulo 397 De regreso El cuerpo.", None)])
    injected = inject_missing_headings(
        document,
        [PdfChapterStart(page=2, title="Capítulo 397: De regreso")],
    )

    assert injected == 1
    assert [paragraph.text for paragraph in document.paragraphs] == [
        "Page 1 body",
        "",
        "Capítulo 397: De regreso",
        "El cuerpo.",
    ]


def test_does_not_split_a_title_mentioned_mid_sentence() -> None:
    body = "Durante trescientos años, el Principado de Nueva Antioquía se ha erigido."
    document = _page_two([(body, None)])
    injected = inject_missing_headings(
        document,
        [PdfChapterStart(page=2, title="El Principado de Nueva Antioquía")],
    )

    assert injected == 1
    assert body in [paragraph.text for paragraph in document.paragraphs]
    assert [paragraph.text for paragraph in document.paragraphs].count(body) == 1


def test_rewrites_a_lowercase_heading_with_the_pdf_title() -> None:
    document = _page_two([("epílogo", None)])
    injected = inject_missing_headings(
        document, [PdfChapterStart(page=2, title="Epílogo")]
    )

    assert injected == 1
    assert [paragraph.text for paragraph in document.paragraphs][2] == "Epílogo"


def test_flattened_frame_heading_anchors_without_duplication(tmp_path: Path) -> None:
    path = make_frame_table_docx(
        tmp_path / "frame.docx",
        heading="Capítulo 3: Título",
        body="Cuerpo del capítulo.",
    )
    clean_document(path)
    document = Document(str(path))

    assert count_heading_paragraphs(document) == 1
    injected = inject_missing_headings(
        document, [PdfChapterStart(page=1, title="Capítulo 3: Título")]
    )

    assert injected == 0
    assert count_heading_paragraphs(document) == 1
    texts = [paragraph.text for paragraph in document.paragraphs]
    assert texts.count("Capítulo 3: Título") == 1


# --- Spec 21: a section label takes its opening illustration ------------------


def _image_indexes(document: Document) -> list[int]:
    return [
        index
        for index, paragraph in enumerate(document.paragraphs)
        if paragraph._p.find(".//" + qn("w:drawing")) is not None
    ]


def _heading_index(document: Document, title: str) -> int:
    return next(
        index
        for index, paragraph in enumerate(document.paragraphs)
        if paragraph.text == title
    )


def _image_page_docx(image: Path, text: str) -> Document:
    document = Document()
    document.add_paragraph("Page 1 body")
    document.add_section(WD_SECTION.NEW_PAGE)
    document.add_picture(str(image))
    document.add_paragraph(text)
    return document


def test_section_label_heading_moves_above_its_opening_image(
    png_file: Path,
) -> None:
    document = _image_page_docx(png_file, "Personajes")

    injected = inject_missing_headings(
        document, [PdfChapterStart(page=2, title="Personajes")]
    )

    assert injected == 1
    heading_index = _heading_index(document, "Personajes")
    assert _image_indexes(document) == [heading_index + 1]
    assert document.paragraphs[heading_index].style.name == "Heading 1"

    assets = extract_images(document).assets
    chapters = split_chapters(document, assets, fallback_title="Libro", mode="book")
    personajes = next(chapter for chapter in chapters if chapter.title == "Personajes")
    assert "<img" in personajes.html


def test_chapter_heading_keeps_the_image_before_it(png_file: Path) -> None:
    document = _image_page_docx(png_file, "Capítulo 2: La puerta")

    injected = inject_missing_headings(
        document, [PdfChapterStart(page=2, title="Capítulo 2: La puerta")]
    )

    assert injected == 1
    heading_index = _heading_index(document, "Capítulo 2: La puerta")
    assert _image_indexes(document) == [heading_index - 1]
    assert document.paragraphs[heading_index].style.name == "Heading 1"


def test_label_with_prefix_and_suffix_keeps_its_text(png_file: Path) -> None:
    document = Document()
    document.add_paragraph("Page 1 body")
    document.add_section(WD_SECTION.NEW_PAGE)
    document.add_picture(str(png_file))
    paragraph = document.add_paragraph()
    paragraph.add_run("Prefacio. ")
    paragraph.add_run("Personajes")
    paragraph.add_run(" Cuerpo final.")

    injected = inject_missing_headings(
        document, [PdfChapterStart(page=2, title="Personajes")]
    )

    assert injected == 1
    texts = [item.text for item in document.paragraphs]
    prefix = texts.index("Prefacio.")
    heading = texts.index("Personajes")
    image = _image_indexes(document)[0]
    suffix = texts.index("Cuerpo final.")
    assert prefix < heading < image < suffix
    assert document.paragraphs[heading].style.name == "Heading 1"


def test_label_heading_does_not_move_across_a_page_break(png_file: Path) -> None:
    document = Document()
    document.add_paragraph("Page 1 body")
    document.add_picture(str(png_file))
    document.add_section(WD_SECTION.NEW_PAGE)
    document.add_paragraph("Personajes")

    injected = inject_missing_headings(
        document, [PdfChapterStart(page=2, title="Personajes")]
    )

    assert injected == 1
    heading_index = _heading_index(document, "Personajes")
    assert max(_image_indexes(document)) < heading_index
    assert document.paragraphs[heading_index].style.name == "Heading 1"


def test_label_heading_without_images_is_unchanged() -> None:
    document = _page_two([("Personajes", None)])

    injected = inject_missing_headings(
        document, [PdfChapterStart(page=2, title="Personajes")]
    )

    assert injected == 1
    assert [item.text for item in document.paragraphs] == [
        "Page 1 body",
        "",
        "Personajes",
    ]
    assert document.paragraphs[2].style.name == "Heading 1"

