from __future__ import annotations

from pathlib import Path

from docx import Document

from pdf_to_epub.core.docx.clean import clean_document
from tests.conftest import make_frame_table_docx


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


def test_frame_table_discards_the_banner_cell(tmp_path: Path, png_file: Path) -> None:
    path = make_frame_table_docx(
        tmp_path / "banner.docx",
        icon=png_file,
        body="Contenido útil.",
    )

    report = clean_document(path)

    assert report.repaired_tables == 1
    document = Document(str(path))
    assert document.tables == []
    assert len(document.inline_shapes) == 0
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
