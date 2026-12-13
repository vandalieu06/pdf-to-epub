from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.oxml.ns import qn

from pdf_to_epub.core.docx.clean import (
    MAX_REPEATED_HEADER_CHARS,
    clean_document,
    repair_false_tables,
)
from pdf_to_epub.core.docx.geometry import GeometryReport
from pdf_to_epub.core.models import ReflowReport
from tests.conftest import make_frame_table_docx, make_textured_png


def test_clear_headers_and_footers(docx_with_header_footer: Path) -> None:
    report = clean_document(docx_with_header_footer)
    assert report.cleared_headers_footers >= 1

    document = Document(str(docx_with_header_footer))
    for section in document.sections:
        header_text = "".join(p.text for p in section.header.paragraphs)
        footer_text = "".join(p.text for p in section.footer.paragraphs)
        assert header_text == ""
        assert footer_text == ""
    assert "Body paragraph one." in "\n".join(p.text for p in document.paragraphs)


def test_remove_page_number_paragraphs(tmp_path: Path) -> None:
    doc = Document()
    doc.add_paragraph("Real content.")
    doc.add_paragraph("12")
    doc.add_paragraph("- 13 -")
    path = tmp_path / "numbers.docx"
    doc.save(str(path))

    report = clean_document(path)
    assert report.removed_paragraphs == 2
    document = Document(str(path))
    texts = [p.text for p in document.paragraphs]
    assert "Real content." in texts
    assert "12" not in texts
    assert "- 13 -" not in texts


def _word_grid_docx(tmp_path: Path, words: list[str]) -> Path:
    doc = Document()
    doc.add_paragraph("Antes de la tabla.")
    table = doc.add_table(rows=1, cols=len(words))
    for cell, word in zip(table.rows[0].cells, words, strict=True):
        cell.text = word
    path = tmp_path / "word-grid.docx"
    doc.save(str(path))
    return path


def test_repairs_one_row_word_grid_table(tmp_path: Path) -> None:
    words = ["avergonzado", "por", "eso.", "Los", "cambios", "provocados", "por"]
    path = _word_grid_docx(tmp_path, words)

    report = clean_document(path)
    assert report.repaired_tables == 1

    document = Document(str(path))
    assert document.tables == []
    texts = [p.text for p in document.paragraphs]
    assert "avergonzado por eso. Los cambios provocados por" in texts


def test_keeps_real_table(tmp_path: Path) -> None:
    doc = Document()
    table = doc.add_table(rows=3, cols=2)
    for row_index, row in enumerate(table.rows):
        row.cells[0].text = f"key {row_index}"
        row.cells[1].text = f"value {row_index}"
    path = tmp_path / "real.docx"
    doc.save(str(path))

    report = clean_document(path)
    assert report.repaired_tables == 0
    assert len(Document(str(path)).tables) == 1


def test_keeps_narrow_one_row_table(tmp_path: Path) -> None:
    path = _word_grid_docx(tmp_path, ["A", "B"])

    report = clean_document(path)
    assert report.repaired_tables == 0
    assert len(Document(str(path)).tables) == 1


def test_keep_tables_option_preserves_word_grid(tmp_path: Path) -> None:
    path = _word_grid_docx(tmp_path, ["one", "two", "three", "four"])

    report = clean_document(path, repair_tables=False)
    assert report.repaired_tables == 0
    assert len(Document(str(path)).tables) == 1


def test_flattens_frame_table_and_keeps_the_heading_style(tmp_path: Path) -> None:
    path = make_frame_table_docx(
        tmp_path / "frame.docx",
        heading="Capítulo 2: La puerta",
        body="Cuerpo dentro del marco.",
    )

    report = clean_document(path)

    assert report.repaired_tables == 1
    document = Document(str(path))
    assert document.tables == []
    paragraphs = [(paragraph.text, paragraph.style.name) for paragraph in document.paragraphs]
    assert ("Antes del marco.", "Normal") in paragraphs
    assert ("Capítulo 2: La puerta", "Heading 1") in paragraphs
    texts = [text for text, _style in paragraphs]
    assert texts.index("Capítulo 2: La puerta") < texts.index("Cuerpo dentro del marco.")


def test_frame_table_moves_the_banner_image(tmp_path: Path, png_file: Path) -> None:
    path = make_frame_table_docx(
        tmp_path / "banner.docx",
        icon=png_file,
        body="Contenido útil.",
    )

    report = clean_document(path)

    assert report.repaired_tables == 1
    document = Document(str(path))
    assert document.tables == []
    # Spec 18: an image cell + a content cell moves both (the image is kept).
    assert len(document.inline_shapes) == 1
    assert "Contenido útil." in [paragraph.text for paragraph in document.paragraphs]


def test_frame_table_moves_images_and_nested_tables(tmp_path: Path, png_file: Path) -> None:
    path = make_frame_table_docx(
        tmp_path / "nested.docx",
        body="Texto del marco.",
        body_image=png_file,
        nested_rows=2,
    )

    report = clean_document(path)

    assert report.repaired_tables == 1
    document = Document(str(path))
    assert len(document.tables) == 1
    assert document.tables[0].rows[0].cells[0].text == "clave 0"
    assert len(document.inline_shapes) == 1
    texts = [paragraph.text for paragraph in document.paragraphs]
    assert "Texto del marco." in texts


def test_keeps_two_column_table_with_text_in_both_cells(tmp_path: Path) -> None:
    path = make_frame_table_docx(
        tmp_path / "data.docx",
        first_cell="clave",
        body="valor",
    )

    report = clean_document(path)

    assert report.repaired_tables == 0
    assert len(Document(str(path)).tables) == 1


def test_flattens_a_frame_nested_in_the_frame_cell(tmp_path: Path) -> None:
    document = Document()
    outer = document.add_table(rows=1, cols=2)
    second = outer.rows[0].cells[1]
    second.paragraphs[0].text = "Texto exterior."
    inner = second.add_table(rows=1, cols=2)
    inner.rows[0].cells[1].paragraphs[0].text = "Texto interior."
    path = tmp_path / "double.docx"
    document.save(str(path))

    report = clean_document(path)

    assert report.repaired_tables == 2
    document = Document(str(path))
    assert document.tables == []
    texts = [paragraph.text for paragraph in document.paragraphs]
    assert texts[-2:] == ["Texto exterior.", "Texto interior."]


def test_keep_tables_option_preserves_the_frame(tmp_path: Path) -> None:
    path = make_frame_table_docx(
        tmp_path / "frame.docx",
        heading="Capítulo 2: La puerta",
        body="Cuerpo.",
    )

    report = clean_document(path, repair_tables=False)

    assert report.repaired_tables == 0
    document = Document(str(path))
    assert len(document.tables) == 1
    assert "Capítulo 2: La puerta" not in [p.text for p in document.paragraphs]


def test_clean_runs_geometry_after_toc_and_before_reflow(
    tmp_path: Path, monkeypatch
) -> None:  # type: ignore[no-untyped-def]
    document = Document()
    document.add_paragraph("Body.")
    path = tmp_path / "order.docx"
    document.save(str(path))
    calls: list[str] = []

    def fake_tables(document):  # type: ignore[no-untyped-def]
        calls.append("tables")
        return 0

    def fake_toc(document):  # type: ignore[no-untyped-def]
        calls.append("toc")
        return 0

    def fake_geometry(document, pdf_path):  # type: ignore[no-untyped-def]
        calls.append("geometry")
        return GeometryReport(
            created_paragraphs=3,
            skipped_unmapped=1,
            fallback_used=2,
            fallback_recovered=1,
            fallback_skipped=1,
        )

    def fake_reflow(document, protected=None):  # type: ignore[no-untyped-def]
        calls.append("reflow")
        return ReflowReport()

    monkeypatch.setattr(
        "pdf_to_epub.core.docx.clean.repair_false_tables", fake_tables
    )
    monkeypatch.setattr(
        "pdf_to_epub.core.docx.clean.format_toc_paragraphs", fake_toc
    )
    monkeypatch.setattr(
        "pdf_to_epub.core.docx.clean._geometry_reflow", fake_geometry
    )
    monkeypatch.setattr(
        "pdf_to_epub.core.docx.clean.reflow_document", fake_reflow
    )

    report = clean_document(path, pdf_path=tmp_path / "source.pdf")

    assert calls == ["tables", "toc", "geometry", "reflow"]
    assert report.geometry_splits == 3
    assert report.geometry_skipped == 1
    assert report.fallback_used == 2
    assert report.fallback_recovered == 1
    assert report.fallback_skipped == 1


def test_clean_without_pdf_path_skips_geometry(
    tmp_path: Path, monkeypatch
) -> None:  # type: ignore[no-untyped-def]
    document = Document()
    document.add_paragraph("Body.")
    path = tmp_path / "no-pdf.docx"
    document.save(str(path))
    called: list[str] = []

    def fake_geometry(document, pdf_path):  # type: ignore[no-untyped-def]
        called.append("geometry")
        return GeometryReport()

    monkeypatch.setattr(
        "pdf_to_epub.core.docx.clean._geometry_reflow", fake_geometry
    )

    report = clean_document(path, reflow=False)

    assert called == []
    assert report.geometry_splits == 0
    assert report.fallback_used == 0


def test_clean_can_disable_geometry(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    document = Document()
    document.add_paragraph("Body.")
    path = tmp_path / "disabled.docx"
    document.save(str(path))
    called: list[str] = []

    def fake_geometry(document, pdf_path):  # type: ignore[no-untyped-def]
        called.append("geometry")
        return GeometryReport()

    monkeypatch.setattr(
        "pdf_to_epub.core.docx.clean._geometry_reflow", fake_geometry
    )

    report = clean_document(
        path, pdf_path=tmp_path / "source.pdf", geometry_reflow=False, reflow=False
    )

    assert called == []
    assert report.geometry_splits == 0
    assert report.fallback_used == 0
    assert report.fallback_recovered == 0
    assert report.fallback_skipped == 0


# --- Spec 18: empty tables, 1x1 wrappers and 1x2 frames in any order ---------


def _picture(cell, png_file: Path) -> None:
    cell.paragraphs[0].add_run().add_picture(str(png_file))


def test_empty_1x1_and_2x2_tables_are_removed() -> None:
    document = Document()
    document.add_table(rows=1, cols=1)
    document.add_table(rows=2, cols=2)

    repaired = repair_false_tables(document)

    assert repaired == 2
    assert document.tables == []


def test_empty_table_with_merged_cells_is_removed() -> None:
    document = Document()
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).merge(table.cell(1, 1))

    repaired = repair_false_tables(document)

    assert repaired == 1
    assert document.tables == []


def test_1x1_with_text_and_image_is_flattened(png_file: Path) -> None:
    document = Document()
    table = document.add_table(rows=1, cols=1)
    cell = table.cell(0, 0)
    cell.paragraphs[0].text = "Texto del marco."
    cell.add_paragraph().add_run().add_picture(str(png_file))

    repaired = repair_false_tables(document)

    assert repaired == 1
    assert document.tables == []
    assert "Texto del marco." in [p.text for p in document.paragraphs]
    assert len(document.inline_shapes) == 1


def test_1x1_with_only_an_image_is_flattened(png_file: Path) -> None:
    document = Document()
    table = document.add_table(rows=1, cols=1)
    _picture(table.cell(0, 0), png_file)

    repaired = repair_false_tables(document)

    assert repaired == 1
    assert document.tables == []
    assert len(document.inline_shapes) == 1


def test_1x1_with_text_only_is_kept() -> None:
    document = Document()
    table = document.add_table(rows=1, cols=1)
    table.cell(0, 0).text = "ASSASSIN"

    repaired = repair_false_tables(document)

    assert repaired == 0
    assert len(document.tables) == 1
    assert document.tables[0].cell(0, 0).text == "ASSASSIN"


def test_1x1_with_a_nested_empty_table_is_flattened_and_removed() -> None:
    document = Document()
    table = document.add_table(rows=1, cols=1)
    nested = table.cell(0, 0).add_table(rows=1, cols=1)
    assert nested is not None

    repaired = repair_false_tables(document)

    assert repaired == 2
    assert document.tables == []


def test_1x1_with_a_nested_data_table_keeps_the_nested_table() -> None:
    document = Document()
    table = document.add_table(rows=1, cols=1)
    nested = table.cell(0, 0).add_table(rows=1, cols=2)
    nested.cell(0, 0).text = "clave"
    nested.cell(0, 1).text = "valor"

    repaired = repair_false_tables(document)

    assert repaired == 1
    assert len(document.tables) == 1
    assert document.tables[0].cell(0, 1).text == "valor"


def test_1x2_with_empty_and_text_is_flattened() -> None:
    document = Document()
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 1).text = "Cuerpo."

    repaired = repair_false_tables(document)

    assert repaired == 1
    assert document.tables == []
    assert "Cuerpo." in [p.text for p in document.paragraphs]


def test_1x2_with_text_and_image_is_flattened(png_file: Path) -> None:
    document = Document()
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Texto."
    _picture(table.cell(0, 1), png_file)

    repaired = repair_false_tables(document)

    assert repaired == 1
    assert document.tables == []
    assert [p.text for p in document.paragraphs] == ["Texto.", ""]
    assert len(document.inline_shapes) == 1


def test_1x2_with_image_and_text_is_flattened(png_file: Path) -> None:
    document = Document()
    table = document.add_table(rows=1, cols=2)
    _picture(table.cell(0, 0), png_file)
    table.cell(0, 1).text = "Texto."

    repaired = repair_false_tables(document)

    assert repaired == 1
    assert document.tables == []
    assert [p.text for p in document.paragraphs] == ["", "Texto."]
    assert len(document.inline_shapes) == 1


def test_1x2_with_text_in_both_cells_is_kept() -> None:
    document = Document()
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "clave"
    table.cell(0, 1).text = "valor"

    repaired = repair_false_tables(document)

    assert repaired == 0
    assert len(document.tables) == 1


def test_1x2_with_images_in_both_cells_is_kept(png_file: Path) -> None:
    document = Document()
    table = document.add_table(rows=1, cols=2)
    _picture(table.cell(0, 0), png_file)
    _picture(table.cell(0, 1), png_file)

    repaired = repair_false_tables(document)

    assert repaired == 0
    assert len(document.tables) == 1


def test_1x2_with_two_repeated_images_is_removed(png_file: Path) -> None:
    document = Document()
    for _ in range(3):
        document.add_paragraph().add_run().add_picture(str(png_file))
    table = document.add_table(rows=1, cols=2)
    _picture(table.cell(0, 0), png_file)
    _picture(table.cell(0, 1), png_file)

    repaired = repair_false_tables(document)

    assert repaired == 1
    assert document.tables == []
    assert len(document.inline_shapes) == 3


def test_1x2_with_two_unique_images_is_kept(tmp_path: Path) -> None:
    first = make_textured_png(tmp_path / "first.png", size=(420, 640))
    second = make_textured_png(tmp_path / "second.png", size=(300, 500))
    document = Document()
    table = document.add_table(rows=1, cols=2)
    _picture(table.cell(0, 0), first)
    _picture(table.cell(0, 1), second)

    repaired = repair_false_tables(document)

    assert repaired == 0
    assert len(document.tables) == 1


def test_1x2_with_mixed_repeated_and_unique_images_is_kept(
    tmp_path: Path, png_file: Path
) -> None:
    unique = make_textured_png(tmp_path / "unique.png", size=(300, 500))
    document = Document()
    for _ in range(4):
        document.add_paragraph().add_run().add_picture(str(png_file))
    table = document.add_table(rows=1, cols=2)
    _picture(table.cell(0, 0), png_file)
    _picture(table.cell(0, 1), unique)

    repaired = repair_false_tables(document)

    assert repaired == 0
    assert len(document.tables) == 1


def test_2x2_with_a_repeated_logo_is_removed(png_file: Path) -> None:
    document = Document()
    document.add_paragraph().add_run().add_picture(str(png_file))
    table = document.add_table(rows=2, cols=2)
    for row in table.rows:
        for cell in row.cells:
            _picture(cell, png_file)

    repaired = repair_false_tables(document)

    assert repaired == 1
    assert document.tables == []
    assert len(document.inline_shapes) == 1


def test_2x2_with_unique_art_is_kept(tmp_path: Path) -> None:
    first = make_textured_png(tmp_path / "a2.png", size=(420, 640))
    second = make_textured_png(tmp_path / "b2.png", size=(300, 500))
    document = Document()
    table = document.add_table(rows=2, cols=2)
    _picture(table.cell(0, 0), first)
    _picture(table.cell(0, 1), second)

    repaired = repair_false_tables(document)

    assert repaired == 0
    assert len(document.tables) == 1


def test_27x3_table_with_data_is_kept() -> None:
    document = Document()
    table = document.add_table(rows=27, cols=3)
    table.cell(0, 0).text = "dato"

    repaired = repair_false_tables(document)

    assert repaired == 0
    assert len(document.tables) == 1


def test_2x2_with_mixed_repeated_and_unique_images_is_kept(
    tmp_path: Path, png_file: Path
) -> None:
    unique = make_textured_png(tmp_path / "unique2.png", size=(300, 500))
    document = Document()
    for _ in range(4):
        document.add_paragraph().add_run().add_picture(str(png_file))
    table = document.add_table(rows=2, cols=2)
    _picture(table.cell(0, 0), png_file)
    _picture(table.cell(0, 1), unique)
    _picture(table.cell(1, 0), png_file)
    _picture(table.cell(1, 1), unique)

    repaired = repair_false_tables(document)

    assert repaired == 0
    assert len(document.tables) == 1


def test_1x3_with_two_data_cells_is_kept() -> None:
    document = Document()
    table = document.add_table(rows=1, cols=3)
    table.cell(0, 0).text = "uno"
    table.cell(0, 2).text = "tres"

    repaired = repair_false_tables(document)

    assert repaired == 0
    assert len(document.tables) == 1


def test_keep_tables_preserves_empty_and_wrapped_tables(
    tmp_path: Path, png_file: Path
) -> None:
    document = Document()
    document.add_table(rows=1, cols=1)
    wrapper = document.add_table(rows=1, cols=1)
    wrapper.cell(0, 0).text = "Texto."
    _picture(wrapper.cell(0, 0), png_file)
    path = tmp_path / "wrappers.docx"
    document.save(str(path))

    report = clean_document(path, repair_tables=False, reflow=False)

    assert report.repaired_tables == 0
    assert len(Document(str(path)).tables) == 2


# --- Spec 19: repeated 1x1 page headers -------------------------------------


def _add_1x1_text(document: object, text: str, count: int) -> None:
    for _ in range(count):
        table = document.add_table(rows=1, cols=1)  # type: ignore[attr-defined]
        table.cell(0, 0).text = text


def test_repeated_1x1_text_headers_are_removed() -> None:
    document = Document()
    document.add_paragraph("Cuerpo.")
    _add_1x1_text(document, "ASSASSIN", 6)

    repaired = repair_false_tables(document)

    assert repaired == 6
    assert document.tables == []
    assert [paragraph.text for paragraph in document.paragraphs] == ["Cuerpo."]


def test_unique_1x1_text_table_is_kept() -> None:
    document = Document()
    _add_1x1_text(document, "ASSASSIN", 1)

    repaired = repair_false_tables(document)

    assert repaired == 0
    assert len(document.tables) == 1


def test_four_repeated_1x1_tables_are_not_headers() -> None:
    document = Document()
    _add_1x1_text(document, "ASSASSIN", 4)

    repaired = repair_false_tables(document)

    assert repaired == 0
    assert len(document.tables) == 4


def test_header_fingerprint_masks_page_numbers() -> None:
    document = Document()
    for number in ("Capítulo 12", "Capítulo 13", "Capítulo 14", "Capítulo 15", "Capítulo 16"):
        table = document.add_table(rows=1, cols=1)
        table.cell(0, 0).text = number

    repaired = repair_false_tables(document)

    assert repaired == 5
    assert document.tables == []


def test_each_header_fingerprint_is_counted_separately() -> None:
    document = Document()
    _add_1x1_text(document, "ASSASSIN", 6)
    _add_1x1_text(document, "VOLUMEN 1", 1)

    repaired = repair_false_tables(document)

    assert repaired == 6
    assert len(document.tables) == 1
    assert document.tables[0].cell(0, 0).text == "VOLUMEN 1"


def test_repeated_1x1_with_an_image_is_not_a_header(png_file: Path) -> None:
    document = Document()
    for _ in range(6):
        table = document.add_table(rows=1, cols=1)
        table.cell(0, 0).text = "ASSASSIN"
        _picture(table.cell(0, 0), png_file)

    repaired = repair_false_tables(document)

    # Spec 18 already develops these wrappers; the header rule must delete nothing.
    assert repaired == 6
    assert document.tables == []
    assert len(document.inline_shapes) == 6
    assert [paragraph.text for paragraph in document.paragraphs].count("ASSASSIN") == 6


def test_repeated_1x1_with_a_nested_data_table_keeps_the_data() -> None:
    document = Document()
    for _ in range(6):
        table = document.add_table(rows=1, cols=1)
        nested = table.cell(0, 0).add_table(rows=1, cols=2)
        nested.cell(0, 0).text = "ASSASSIN"
        nested.cell(0, 1).text = "valor"

    repaired = repair_false_tables(document)

    assert repaired == 6
    assert len(document.tables) == 6
    assert all(table.cell(0, 1).text == "valor" for table in document.tables)


def test_repeated_1x1_with_merged_cells_is_kept() -> None:
    document = Document()
    for _ in range(6):
        table = document.add_table(rows=1, cols=2)
        table.cell(0, 0).merge(table.cell(0, 1)).text = "ASSASSIN"

    repaired = repair_false_tables(document)

    assert repaired == 0
    assert len(document.tables) == 6


def test_repeated_1x1_with_a_style_is_kept() -> None:
    document = Document()
    for _ in range(6):
        table = document.add_table(rows=1, cols=1)
        table.style = "Table Grid"
        table.cell(0, 0).text = "ASSASSIN"

    repaired = repair_false_tables(document)

    assert repaired == 0
    assert len(document.tables) == 6


def test_repeated_1x3_data_tables_are_kept() -> None:
    document = Document()
    for _ in range(6):
        table = document.add_table(rows=1, cols=3)
        table.cell(0, 0).text = "Maurey"
        table.cell(0, 2).text = "Rey Randolf"

    repaired = repair_false_tables(document)

    assert repaired == 0
    assert len(document.tables) == 6


def test_long_repeated_1x1_text_is_kept() -> None:
    document = Document()
    _add_1x1_text(document, "x" * (MAX_REPEATED_HEADER_CHARS + 10), 6)

    repaired = repair_false_tables(document)

    assert repaired == 0
    assert len(document.tables) == 6


def test_keep_tables_preserves_repeated_1x1_headers(tmp_path: Path) -> None:
    document = Document()
    document.add_paragraph("Cuerpo.")
    _add_1x1_text(document, "ASSASSIN", 6)
    path = tmp_path / "headers.docx"
    document.save(str(path))

    report = clean_document(path, repair_tables=False, reflow=False)

    assert report.repaired_tables == 0
    assert len(Document(str(path)).tables) == 6


# --- Spec 22: 1x3 tables that are a sentence split across cells --------------


def _add_1x3(document: object, texts: list[str]) -> object:
    table = document.add_table(rows=1, cols=3)  # type: ignore[attr-defined]
    for cell, text in zip(table.rows[0].cells, texts, strict=True):
        cell.text = text
    return table


def test_1x3_split_sentence_becomes_a_paragraph() -> None:
    document = Document()
    document.add_paragraph("Antes.")
    _add_1x3(document, ['"He llegado────────────────────', "", '"'])

    repaired = repair_false_tables(document)

    assert repaired == 1
    assert document.tables == []
    assert [paragraph.text for paragraph in document.paragraphs] == [
        "Antes.",
        '"He llegado────────────────────"',
    ]


def test_1x3_split_sentence_keeps_run_formatting() -> None:
    document = Document()
    table = document.add_table(rows=1, cols=3)
    run = table.rows[0].cells[0].paragraphs[0].add_run('"He llegado────')
    run.bold = True
    table.rows[0].cells[2].text = '"'

    repaired = repair_false_tables(document)

    assert repaired == 1
    paragraph = next(p for p in document.paragraphs if "He llegado" in p.text)
    assert paragraph.runs[0].bold is True


def test_1x3_with_a_single_name_is_kept() -> None:
    document = Document()
    _add_1x3(document, ["", "Maurey", ""])

    repaired = repair_false_tables(document)

    assert repaired == 0
    assert len(document.tables) == 1


def test_1x3_with_an_image_and_no_continuation_is_kept(png_file: Path) -> None:
    document = Document()
    table = _add_1x3(document, ["uno", "", "dos"])
    _picture(table.rows[0].cells[1], png_file)  # type: ignore[attr-defined]

    repaired = repair_false_tables(document)

    assert repaired == 0
    assert len(document.tables) == 1
    assert len(document.inline_shapes) == 1


def test_1x3_with_a_decorative_drawing_keeps_the_visual(png_file: Path) -> None:
    document = Document()
    table = _add_1x3(document, ['"He llegado────', "", '"'])
    _picture(table.rows[0].cells[1], png_file)  # type: ignore[attr-defined]

    repaired = repair_false_tables(document)

    assert repaired == 1
    assert document.tables == []
    assert len(document.inline_shapes) == 1
    texts = [paragraph.text for paragraph in document.paragraphs]
    assert '"He llegado────"' in texts
    image_index = next(
        index
        for index, paragraph in enumerate(document.paragraphs)
        if paragraph._p.find(".//" + qn("w:drawing")) is not None
    )
    assert document.paragraphs[image_index].text == ""
    assert texts.index('"He llegado────"') < image_index


def test_1x3_with_a_style_is_kept() -> None:
    document = Document()
    table = document.add_table(rows=1, cols=3)
    table.style = "Table Grid"
    for cell, text in zip(table.rows[0].cells, ['"He llegado────', "", '"'], strict=True):
        cell.text = text

    repaired = repair_false_tables(document)

    assert repaired == 0
    assert len(document.tables) == 1


def test_1x3_with_short_independent_values_is_kept() -> None:
    # Three filled cells would already be a spec-10 word grid; the guard is tested
    # with two non-empty values so only this rule can act.
    document = Document()
    _add_1x3(document, ["uno", "", "dos"])

    repaired = repair_false_tables(document)

    assert repaired == 0
    assert len(document.tables) == 1


def test_keep_tables_preserves_a_split_sentence_1x3(tmp_path: Path) -> None:
    document = Document()
    document.add_paragraph("Cuerpo.")
    _add_1x3(document, ['"He llegado────', "", '"'])
    path = tmp_path / "split.docx"
    document.save(str(path))

    report = clean_document(path, repair_tables=False, reflow=False)

    assert report.repaired_tables == 0
    assert len(Document(str(path)).tables) == 1
