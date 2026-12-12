from __future__ import annotations

import re
from pathlib import Path

from docx import Document

from pdf_to_epub.core.docx.clean import clean_document
from pdf_to_epub.core.docx.images import extract_images
from pdf_to_epub.core.epub.split import (
    disambiguate_titles,
    normalize_chapters,
    resolve_split_mode,
    split_chapters,
)
from pdf_to_epub.core.export import extract_docx_chapters
from pdf_to_epub.core.models import Chapter
from tests.conftest import make_frame_table_docx


def test_textual_headings_can_be_disabled() -> None:
    doc = Document()
    doc.add_paragraph("Front matter.")
    doc.add_paragraph("Capítulo 1")
    doc.add_paragraph("Textual body.")
    doc.add_heading("Styled chapter", level=1)
    doc.add_paragraph("Styled body.")

    chapters = split_chapters(
        doc, [], fallback_title="Book", mode="book", textual_headings=False
    )

    assert [chapter.title for chapter in chapters] == ["Book", "Styled chapter"]
    assert "Capítulo 1" in chapters[0].html
    assert "Textual body." in chapters[0].html


def test_book_mode_merges_repeated_chapter_title() -> None:
    doc = Document()
    doc.add_heading("Capítulo 1", level=1)
    doc.add_paragraph("First part.")
    doc.add_heading("Capítulo 1", level=1)
    doc.add_paragraph("Second part.")

    chapters = split_chapters(doc, [], fallback_title="Book", mode="book")

    assert len(chapters) == 1
    assert "First part." in chapters[0].html
    assert "Second part." in chapters[0].html


def test_book_mode_drops_empty_duplicate_title() -> None:
    doc = Document()
    doc.add_heading("Capítulo 1", level=1)
    doc.add_heading("Capítulo 1", level=1)
    doc.add_paragraph("Body of the chapter.")

    chapters = split_chapters(doc, [], fallback_title="Book", mode="book")

    assert len(chapters) == 1
    assert chapters[0].title == "Capítulo 1"
    assert "Body of the chapter." in chapters[0].html


def test_resolve_split_mode_prefers_a_usable_outline() -> None:
    assert resolve_split_mode("auto", 25, 3) == "book"
    assert resolve_split_mode("auto", 25, 0) == "webnovel"
    assert resolve_split_mode("auto", 5, 0) == "book"
    assert resolve_split_mode("webnovel", 5, 10) == "webnovel"
    assert resolve_split_mode("book", 25, 0) == "book"


def test_splits_on_heading_styles() -> None:
    doc = Document()
    doc.add_heading("Chapter 1", level=1)
    doc.add_paragraph("First body.")
    doc.add_heading("Chapter 2", level=1)
    doc.add_paragraph("Second body.")

    chapters = split_chapters(doc, [], fallback_title="Book")
    assert [c.title for c in chapters] == ["Chapter 1", "Chapter 2"]
    assert "First body." in chapters[0].html
    assert "Second body." in chapters[1].html
    assert chapters[0].file_name == "chapter_0000.xhtml"


def test_splits_on_keyword_paragraph() -> None:
    doc = Document()
    doc.add_paragraph("Some front matter.")
    doc.add_paragraph("Prologue")
    doc.add_paragraph("Prologue body.")

    chapters = split_chapters(doc, [], fallback_title="Book")
    assert [c.title for c in chapters] == ["Book", "Prologue"]
    assert "Some front matter." in chapters[0].html
    assert "Prologue body." in chapters[1].html


def test_splits_on_guillemet_chapter_markers() -> None:
    doc = Document()
    doc.add_paragraph("«Prólogo»")
    doc.add_paragraph("Prologue body.")
    doc.add_paragraph("«Capítulo 1» El niño maldito")
    doc.add_paragraph("Chapter body.")

    chapters = split_chapters(doc, [], fallback_title="Book")
    assert [c.title for c in chapters] == ["«Prólogo»", "«Capítulo 1» El niño maldito"]
    assert "Prologue body." in chapters[0].html
    assert "Chapter body." in chapters[1].html


def test_toc_dot_leaders_are_not_chapters() -> None:
    doc = Document()
    doc.add_paragraph("Some body.")
    doc.add_paragraph("«Prólogo» .......................... 6")

    chapters = split_chapters(doc, [], fallback_title="Book")
    assert len(chapters) == 1


def test_splits_on_cap_markers() -> None:
    doc = Document()
    doc.add_paragraph("CAP 1: LA VISITA DOMICILIARIA")
    doc.add_paragraph("Cuerpo uno.")
    doc.add_paragraph("CAP. 2 Otra cosa")
    doc.add_paragraph("Cuerpo dos.")

    chapters = split_chapters(doc, [], fallback_title="Book")

    assert [c.title for c in chapters] == ["CAP 1: LA VISITA DOMICILIARIA", "CAP. 2 Otra cosa"]


def test_does_not_match_capital_word() -> None:
    doc = Document()
    doc.add_paragraph("capital de provincia es bonita")
    doc.add_paragraph("y sigue el texto.")

    chapters = split_chapters(doc, [], fallback_title="Book")

    assert len(chapters) == 1
    assert chapters[0].title == "Book"


def test_splits_on_cap_without_space() -> None:
    doc = Document()
    doc.add_paragraph("CAP1: LA VISITA DOMICILIARIA")
    doc.add_paragraph("Cuerpo uno.")
    doc.add_paragraph("CAP2: EL MES DE REFUERZO")
    doc.add_paragraph("CAP3: AKIRA ES...")
    doc.add_paragraph("Cuerpo tres.")

    chapters = split_chapters(doc, [], fallback_title="Book")

    assert [c.title for c in chapters] == [
        "CAP1: LA VISITA DOMICILIARIA",
        "CAP2: EL MES DE REFUERZO",
        "CAP3: AKIRA ES...",
    ]


def test_no_headings_yields_single_chapter() -> None:
    doc = Document()
    doc.add_paragraph("Only body.")
    chapters = split_chapters(doc, [], fallback_title="My Book")
    assert len(chapters) == 1
    assert chapters[0].title == "My Book"
    assert "Only body." in chapters[0].html


def test_embeds_image_reference(docx_with_image: Path) -> None:
    document = Document(str(docx_with_image))
    extraction = extract_images(document)
    chapters = split_chapters(document, extraction.assets, fallback_title="Book")
    html = "\n".join(chapter.html for chapter in chapters)
    assert 'img src="images/img_0000.png"' in html


def test_skip_rel_ids_omits_image_but_keeps_text(docx_with_image: Path) -> None:
    document = Document(str(docx_with_image))
    extraction = extract_images(document)
    rid = extraction.assets[0].rel_id
    chapters = split_chapters(
        document, extraction.assets, fallback_title="Book", skip_rel_ids={rid}
    )
    html = "\n".join(chapter.html for chapter in chapters)
    assert "img_0000" not in html
    assert "Before image." in html


def test_word_grid_table_is_repaired_before_rendering(tmp_path: Path) -> None:
    doc = Document()
    doc.add_paragraph("Before.")
    table = doc.add_table(rows=1, cols=4)
    for cell, word in zip(table.rows[0].cells, ["uno", "dos", "tres", "cuatro"], strict=True):
        cell.text = word
    path = tmp_path / "grid.docx"
    doc.save(str(path))

    clean_document(path)
    document = Document(str(path))
    chapters = split_chapters(document, [], fallback_title="Book")
    html = "\n".join(chapter.html for chapter in chapters)
    assert "<table" not in html
    assert "uno dos tres cuatro" in html


def test_frame_table_heading_becomes_a_chapter(tmp_path: Path) -> None:
    path = make_frame_table_docx(
        tmp_path / "frame.docx",
        heading="Capítulo 2: La puerta",
        body="Cuerpo del capítulo.",
    )

    clean_document(path)
    document = Document(str(path))
    chapters = split_chapters(document, [], fallback_title="Book", mode="book")

    assert [chapter.title for chapter in chapters] == ["Book", "Capítulo 2: La puerta"]
    assert "<table" not in chapters[1].html
    assert "Cuerpo del capítulo." in chapters[1].html


def test_normal_chapter_text_duplicated_in_a_frame_is_not_a_second_chapter(
    tmp_path: Path,
) -> None:
    document = Document()
    document.add_paragraph("Front matter.")
    document.add_heading("Capítulo 3: La puerta", level=1)
    document.add_paragraph("Cuerpo del capítulo.")
    table = document.add_table(rows=1, cols=2)
    second = table.rows[0].cells[1]
    second.paragraphs[0].text = "Capítulo 3: La puerta"
    second.add_paragraph("Texto repetido en el marco.")
    path = tmp_path / "duplicate.docx"
    document.save(str(path))

    clean_document(path)
    document = Document(str(path))
    chapters = split_chapters(document, [], fallback_title="Book", mode="book")

    assert [chapter.title for chapter in chapters] == ["Book", "Capítulo 3: La puerta"]
    assert "<table" not in chapters[1].html
    assert "Texto repetido en el marco." in chapters[1].html
    assert chapters[1].html.count("Capítulo 3: La puerta") == 1
    text_chapters = extract_docx_chapters(path, fallback_title="Book", mode="book")
    assert [chapter.title for chapter in text_chapters] == [
        chapter.title for chapter in chapters
    ]


def test_data_table_with_chapter_like_text_creates_no_chapter(tmp_path: Path) -> None:
    document = Document()
    document.add_paragraph("Antes del dato.")
    table = document.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "clave"
    table.rows[0].cells[1].text = "Capítulo 9: Datos"
    path = tmp_path / "data.docx"
    document.save(str(path))

    clean_document(path)
    document = Document(str(path))
    assert len(document.tables) == 1
    chapters = split_chapters(document, [], fallback_title="Book", mode="book")

    assert "Capítulo 9: Datos" not in [chapter.title for chapter in chapters]


def test_document_without_tables_invents_none(tmp_path: Path) -> None:
    document = Document()
    document.add_heading("Capítulo 1", level=1)
    document.add_paragraph("Cuerpo.")
    path = tmp_path / "plain.docx"
    document.save(str(path))

    report = clean_document(path)

    assert report.repaired_tables == 0
    assert Document(str(path)).tables == []


def test_webnovel_drops_empty_chapters() -> None:
    doc = Document()
    doc.add_paragraph("Capítulo 1: Uno")
    doc.add_paragraph("Capítulo 01: Uno")
    doc.add_paragraph("Body one.")
    doc.add_paragraph("Capítulo 2: Dos")
    doc.add_paragraph("Capítulo 02: Dos")
    doc.add_paragraph("Body two.")

    chapters = split_chapters(doc, [], fallback_title="Book", mode="webnovel")

    assert [c.title for c in chapters] == ["Capítulo 01: Uno", "Capítulo 02: Dos"]
    assert [c.file_name for c in chapters] == ["chapter_0000.xhtml", "chapter_0001.xhtml"]


def test_webnovel_merges_stub_with_same_number() -> None:
    doc = Document()
    doc.add_paragraph("Capítulo 5:")
    doc.add_paragraph("Verdaderamente Hermoso")
    doc.add_paragraph("Capítulo 05: Verdaderamente Hermoso")
    doc.add_paragraph("Cuerpo largo. " * 200)

    chapters = split_chapters(doc, [], fallback_title="Book", mode="webnovel")

    assert len(chapters) == 1
    assert chapters[0].title == "Capítulo 05: Verdaderamente Hermoso"
    assert "Cuerpo largo." in chapters[0].html


def test_book_keeps_duplicate_headings() -> None:
    doc = Document()
    doc.add_paragraph("Capítulo 1: Uno")
    doc.add_paragraph("Capítulo 01: Uno")
    doc.add_paragraph("Body one.")

    chapters = split_chapters(doc, [], fallback_title="Book", mode="book")

    assert [c.title for c in chapters] == ["Capítulo 1: Uno", "Capítulo 01: Uno"]


def test_auto_uses_webnovel_with_many_headings() -> None:
    doc = Document()
    for number in range(20):
        doc.add_paragraph(f"Capítulo {number + 1}")
        doc.add_paragraph(f"Body {number + 1}.")

    chapters = split_chapters(doc, [], fallback_title="Book", mode="auto")

    assert len(chapters) == 20


def test_auto_uses_book_with_few_headings() -> None:
    doc = Document()
    doc.add_paragraph("Capítulo 1")
    doc.add_paragraph("Body one.")
    doc.add_paragraph("Capítulo 2")
    doc.add_paragraph("Body two.")

    chapters = split_chapters(doc, [], fallback_title="Book", mode="auto")

    assert [c.title for c in chapters] == ["Capítulo 1", "Capítulo 2"]


def test_front_matter_is_excluded_from_the_toc() -> None:
    doc = Document()
    doc.add_paragraph("Portada y créditos.")
    doc.add_heading("Capítulo 1", level=1)
    doc.add_paragraph("Cuerpo.")

    chapters = split_chapters(doc, [], fallback_title="Libro", mode="book")

    assert [chapter.title for chapter in chapters] == ["Libro", "Capítulo 1"]
    assert chapters[0].in_toc is False
    assert chapters[1].in_toc is True


def test_single_chapter_stays_in_the_toc() -> None:
    doc = Document()
    doc.add_paragraph("Único contenido.")

    chapters = split_chapters(doc, [], fallback_title="Libro", mode="book")

    assert len(chapters) == 1
    assert chapters[0].in_toc is True


def test_generic_title_gets_its_subtitle_from_the_next_line() -> None:
    doc = Document()
    doc.add_heading("Capítulo 55", level=1)
    doc.add_paragraph("Capítulo 55")
    doc.add_paragraph("Sociedad Cielo y Tierra.")
    doc.add_paragraph("Dos personas caminaban codo con codo.")

    chapters = split_chapters(
        doc, [], fallback_title="Libro", mode="book", textual_headings=False
    )

    assert len(chapters) == 1
    assert chapters[0].title == "Capítulo 55: Sociedad Cielo y Tierra"
    assert "Dos personas caminaban" in chapters[0].html
    assert chapters[0].html.count("Sociedad Cielo y Tierra") == 1


def test_generic_subtitle_drops_a_repeated_label_prefix() -> None:
    doc = Document()
    doc.add_heading("Capítulo 55", level=1)
    doc.add_paragraph("Capítulo 55 Sociedad Cielo y Tierra.")
    doc.add_paragraph("Dos personas caminaban codo con codo.")

    chapters = split_chapters(
        doc, [], fallback_title="Libro", mode="book", textual_headings=False
    )

    assert len(chapters) == 1
    assert chapters[0].title == "Capítulo 55: Sociedad Cielo y Tierra"
    assert chapters[0].html.count("Capítulo 55") == 1


def test_trailing_fragments_of_the_next_title_are_removed() -> None:
    doc = Document()
    doc.add_heading("Uno", level=1)
    doc.add_paragraph("Texto final.")
    doc.add_paragraph("El Principado de")
    doc.add_paragraph("Nueva Antioquía")
    doc.add_heading("El Principado de Nueva Antioquía", level=1)
    doc.add_paragraph("Cuerpo del capítulo.")

    chapters = split_chapters(doc, [], fallback_title="Libro", mode="book")

    assert "El Principado de" not in chapters[0].html
    assert "Texto final." in chapters[0].html
    assert chapters[1].title == "El Principado de Nueva Antioquía"


def test_bare_volume_is_not_a_chapter() -> None:
    doc = Document()
    doc.add_paragraph("Volumen 01")
    doc.add_heading("Capítulo 1", level=1)
    doc.add_paragraph("Cuerpo.")

    chapters = split_chapters(doc, [], fallback_title="Libro", mode="book")

    assert [chapter.title for chapter in chapters] == ["Libro", "Capítulo 1"]
    assert chapters[0].in_toc is False


def test_heading_labels_are_normalized() -> None:
    doc = Document()
    doc.add_heading("Capitulo IX: Algo", level=1)
    doc.add_paragraph("Cuerpo.")

    chapters = split_chapters(doc, [], fallback_title="Libro", mode="book")

    assert chapters[0].title == "Capítulo IX: Algo"


def _chapters(titles: list[str], *, in_toc: bool = True) -> list[Chapter]:
    return [
        Chapter(
            title=title,
            html=f"<h1>{title}</h1><p>Cuerpo {index}.</p>",
            file_name=f"chapter_{index:04d}.xhtml",
            in_toc=in_toc,
        )
        for index, title in enumerate(titles)
    ]


def test_book_mode_disambiguates_repeated_titles() -> None:
    chapters = normalize_chapters(
        _chapters(["Parte 1", "Parte 1", "Parte 1"]), mode="book"
    )

    assert [chapter.title for chapter in chapters] == [
        "Parte 1",
        "Parte 1 (2)",
        "Parte 1 (3)",
    ]
    assert [chapter.renamed_duplicate for chapter in chapters] == [False, True, True]


def test_renamed_titles_update_the_h1_and_leave_no_duplicate_h1() -> None:
    chapters = normalize_chapters(
        _chapters(["Parte 1", "Parte 1", "Parte 1"]), mode="book"
    )

    headings = [
        re.search(r"<h1>(.*?)</h1>", chapter.html).group(1)  # type: ignore[union-attr]
        for chapter in chapters
    ]
    assert headings == ["Parte 1", "Parte 1 (2)", "Parte 1 (3)"]
    assert len(headings) == len(set(headings))
    assert chapters[1].html.startswith("<h1>Parte 1 (2)</h1>")


def test_title_groups_ignore_case_and_accents() -> None:
    chapters = normalize_chapters(
        _chapters(["Parte 1", "PARTE 1", "Párte 1"]), mode="book"
    )

    assert [chapter.title for chapter in chapters] == [
        "Parte 1",
        "PARTE 1 (2)",
        "Párte 1 (3)",
    ]


def test_reporte_provisional_is_numbered_when_repeated() -> None:
    chapters = normalize_chapters(
        _chapters(
            [
                "Reporte Provisional",
                "Reporte Provisional",
                "Reporte Provisional",
            ]
        ),
        mode="book",
    )

    assert [chapter.title for chapter in chapters] == [
        "Reporte Provisional",
        "Reporte Provisional (2)",
        "Reporte Provisional (3)",
    ]


def test_unique_titles_are_left_intact() -> None:
    chapters = normalize_chapters(
        _chapters(["Parte 1", "Parte 2", "Epílogo"]), mode="book"
    )

    assert [chapter.title for chapter in chapters] == [
        "Parte 1",
        "Parte 2",
        "Epílogo",
    ]
    assert not any(chapter.renamed_duplicate for chapter in chapters)


def test_webnovel_mode_does_not_disambiguate_titles() -> None:
    chapters = normalize_chapters(
        _chapters(["Parte 1", "Parte 1", "Parte 1"]), mode="webnovel"
    )

    assert [chapter.title for chapter in chapters] == [
        "Parte 1",
        "Parte 1",
        "Parte 1",
    ]


def test_disambiguation_is_idempotent() -> None:
    chapters = _chapters(["Parte 1", "Parte 1 (2)"])

    renamed = disambiguate_titles(chapters)

    assert renamed == 0
    assert [chapter.title for chapter in chapters] == ["Parte 1", "Parte 1 (2)"]


def test_disambiguation_skips_an_existing_ordinal() -> None:
    chapters = _chapters(["Parte 1", "Parte 1 (2)", "Parte 1"])

    renamed = disambiguate_titles(chapters)

    assert renamed == 1
    assert [chapter.title for chapter in chapters] == [
        "Parte 1",
        "Parte 1 (2)",
        "Parte 1 (3)",
    ]


def test_front_matter_titles_are_not_renamed() -> None:
    chapters = _chapters(["Parte 1"], in_toc=False) + _chapters(
        ["Parte 1", "Parte 1"]
    )

    renamed = disambiguate_titles(chapters)

    assert renamed == 1
    assert [chapter.title for chapter in chapters] == [
        "Parte 1",
        "Parte 1",
        "Parte 1 (2)",
    ]
    assert chapters[0].renamed_duplicate is False


def test_export_and_split_share_disambiguated_titles(tmp_path: Path) -> None:
    doc = Document()
    for title in [
        "Parte 1",
        "Reporte Provisional",
        "Parte 1",
        "Reporte Provisional",
        "Parte 1",
        "Reporte Provisional",
    ]:
        doc.add_heading(title, level=1)
        doc.add_paragraph(f"Cuerpo de {title}.")
    path = tmp_path / "duplicates.docx"
    doc.save(str(path))

    chapters = split_chapters(doc, [], fallback_title="Libro", mode="book")
    exported = extract_docx_chapters(path, fallback_title="Libro", mode="book")

    titles = [chapter.title for chapter in chapters]
    assert titles == [chapter.title for chapter in exported]
    assert titles == [
        "Parte 1",
        "Reporte Provisional",
        "Parte 1 (2)",
        "Reporte Provisional (2)",
        "Parte 1 (3)",
        "Reporte Provisional (3)",
    ]
