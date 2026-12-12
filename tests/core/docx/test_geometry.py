"""Tests for the geometric paragraph reflow (spec 0.3.0/12)."""

from __future__ import annotations

from pathlib import Path

import pymupdf
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt

from pdf_to_epub.core.docx.geometry import geometry_reflow
from pdf_to_epub.core.docx.reflow import reflow_document
from pdf_to_epub.core.text import squash_text
from tests.conftest import make_png

_FILLER = "y" * 70


def _add(page: pymupdf.Page, text: str, x: float, y: float) -> None:
    page.insert_text((x, y), text, fontsize=12)


def _pdf(
    path: Path,
    lines: list[tuple[str, float, float]],
    *,
    fillers: int = 2,
    filler: str = _FILLER,
) -> Path:
    document = pymupdf.open()
    page = document.new_page(width=600, height=800)
    for index in range(fillers):
        _add(page, filler, 72, 80 + index * 20)
    for text, x, y in lines:
        _add(page, text, x, y)
    document.save(str(path))
    document.close()
    return path


def _two_page_pdf(
    path: Path,
    page_one: list[tuple[str, float, float]],
    page_two: list[tuple[str, float, float]],
    *,
    page_two_filler: str = _FILLER,
) -> Path:
    document = pymupdf.open()
    first = document.new_page(width=600, height=800)
    _add(first, _FILLER, 72, 80)
    _add(first, _FILLER, 72, 100)
    for text, x, y in page_one:
        _add(first, text, x, y)
    second = document.new_page(width=600, height=800)
    for text, x, y in page_two:
        _add(second, text, x, y)
    _add(second, page_two_filler, 72, 220)
    _add(second, page_two_filler, 72, 240)
    document.save(str(path))
    document.close()
    return path


def _document(text: str) -> Document:
    document = Document()
    document.add_paragraph(text)
    return document


def _cross_page_document(text: str) -> Document:
    document = Document()
    document.add_paragraph(text)
    document.add_section(WD_SECTION.NEW_PAGE)
    return document


def test_gap_uses_the_page_right_edge(tmp_path: Path) -> None:
    pdf = _pdf(
        tmp_path / "cut.pdf",
        [("uno dos tres.", 72, 150), ("cuatro cinco", 72, 184)],
    )
    document = _document("uno dos tres. cuatro cinco")

    report = geometry_reflow(document, pdf, min_chars=0)

    assert report.split_paragraphs == 1
    assert report.created_paragraphs == 1
    assert report.skipped_unmapped == 0
    assert report.pages_used == 1
    assert [paragraph.text for paragraph in document.paragraphs] == [
        "uno dos tres.",
        "cuatro cinco",
    ]


def test_line_near_the_right_edge_does_not_cut(tmp_path: Path) -> None:
    long_line = "x" * 80 + "."
    pdf = _pdf(
        tmp_path / "no-cut.pdf",
        [(long_line, 72, 150), ("cuatro cinco", 72, 184)],
    )
    document = _document(f"{long_line} cuatro cinco")

    report = geometry_reflow(document, pdf, min_chars=0)

    assert report.split_paragraphs == 0
    assert report.created_paragraphs == 0
    assert len(document.paragraphs) == 1


def test_lowercase_without_terminal_is_vetoed(tmp_path: Path) -> None:
    pdf = _pdf(
        tmp_path / "veto.pdf",
        [("uno dos tres", 72, 150), ("cuatro cinco", 72, 184)],
    )
    document = _document("uno dos tres cuatro cinco")

    report = geometry_reflow(document, pdf, min_chars=0)

    assert report.split_paragraphs == 0
    assert len(document.paragraphs) == 1


def test_short_paragraph_is_untouched(tmp_path: Path) -> None:
    pdf = _pdf(
        tmp_path / "short.pdf",
        [("uno dos tres.", 72, 150), ("cuatro cinco", 72, 184)],
    )
    document = _document("uno dos tres. cuatro cinco")

    report = geometry_reflow(document, pdf)  # min_chars=250

    assert report.split_paragraphs == 0
    assert report.skipped_unmapped == 0
    assert len(document.paragraphs) == 1


def test_heading_toc_and_image_are_not_split(tmp_path: Path) -> None:
    pdf = _pdf(
        tmp_path / "skips.pdf",
        [("uno dos tres.", 72, 150), ("cuatro cinco", 72, 184)],
    )
    document = Document()
    heading = document.add_paragraph("uno dos tres. cuatro cinco")
    heading.style = "Heading 1"
    document.add_paragraph("uno dos tres. cuatro cinco")
    document.styles.add_style("TOC Entry", WD_STYLE_TYPE.PARAGRAPH)
    toc = document.add_paragraph("uno dos tres. cuatro cinco")
    toc.style = "TOC Entry"
    image = document.add_paragraph("uno dos tres. cuatro cinco")
    image.add_run().add_picture(str(make_png(tmp_path / "image.png")))

    report = geometry_reflow(document, pdf, min_chars=0)

    assert report.split_paragraphs == 1
    assert len(document.paragraphs) == 5  # heading, body x2, TOC, image
    assert heading.text == "uno dos tres. cuatro cinco"
    assert toc.text == "uno dos tres. cuatro cinco"
    assert image.text == "uno dos tres. cuatro cinco"


def test_unmapped_paragraph_is_skipped(tmp_path: Path) -> None:
    pdf = _pdf(tmp_path / "unmapped.pdf", [("uno dos tres.", 72, 150)])
    document = _document("palabras que no existen en el pdf")

    report = geometry_reflow(document, pdf, min_chars=0)

    assert report.skipped_unmapped == 1
    assert report.split_paragraphs == 0
    assert document.paragraphs[0].text == "palabras que no existen en el pdf"


def test_runs_and_paragraph_properties_survive(tmp_path: Path) -> None:
    pdf = _pdf(
        tmp_path / "runs.pdf",
        [("uno dos tres.", 72, 150), ("cuatro cinco", 72, 184)],
    )
    document = Document()
    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    paragraph.paragraph_format.first_line_indent = Pt(12)
    bold = paragraph.add_run("uno dos ")
    bold.bold = True
    italic = paragraph.add_run("tres. cuatro cinco")
    italic.italic = True

    geometry_reflow(document, pdf, min_chars=0)

    first, second = document.paragraphs
    assert first.paragraph_format.first_line_indent == Pt(12)
    assert second.paragraph_format.first_line_indent == Pt(12)
    assert second.alignment == WD_ALIGN_PARAGRAPH.JUSTIFY
    assert second.runs[0].italic is True
    assert second.runs[0].text == "cuatro cinco"


def test_hyphenated_word_is_joined_and_not_split(tmp_path: Path) -> None:
    pdf = _pdf(
        tmp_path / "hyphen.pdf",
        [("una pala-", 72, 150), ("bra larga", 72, 184)],
    )
    document = _document("una palabra larga")

    report = geometry_reflow(document, pdf, min_chars=0)

    assert report.skipped_unmapped == 0
    assert report.split_paragraphs == 0
    assert document.paragraphs[0].text == "una palabra larga"


def test_paragraph_spanning_pages_maps_in_the_window(tmp_path: Path) -> None:
    pdf = _two_page_pdf(
        tmp_path / "two-pages.pdf",
        [("uno dos tres.", 72, 150)],
        [("cuatro cinco", 72, 150)],
    )
    document = _cross_page_document("uno dos tres. cuatro cinco")

    report = geometry_reflow(document, pdf, min_chars=0)

    assert report.skipped_unmapped == 0
    assert report.split_paragraphs == 1
    assert document.paragraphs[0].text == "uno dos tres."
    assert document.paragraphs[1].text == "cuatro cinco"


def test_page_break_uses_the_current_page_right_edge(tmp_path: Path) -> None:
    # Page 2's right edge is low (132), page 1's is high (492): the cut across the
    # page break must use page 1's edge or it would not happen.
    pdf = _two_page_pdf(
        tmp_path / "edges.pdf",
        [("uno dos tres.", 72, 150)],
        [("cuatro cinco", 72, 150)],
        page_two_filler="z" * 10,
    )
    document = _cross_page_document("uno dos tres. cuatro cinco")

    report = geometry_reflow(document, pdf, min_chars=0)

    assert report.split_paragraphs == 1
    assert document.paragraphs[0].text == "uno dos tres."


def test_fuzzy_word_matches_a_typo(tmp_path: Path) -> None:
    pdf = _pdf(
        tmp_path / "fuzzy.pdf",
        [("podrian ver.", 72, 150), ("algo mas", 72, 184)],
    )
    document = _document("ppodrian ver. algo mas")

    report = geometry_reflow(document, pdf, min_chars=0)

    assert report.skipped_unmapped == 0
    assert report.split_paragraphs == 1
    assert document.paragraphs[0].text == "ppodrian ver."
    assert document.paragraphs[1].text == "algo mas"


def test_paragraph_with_30_percent_noise_is_skipped(tmp_path: Path) -> None:
    pdf = _pdf(
        tmp_path / "noise.pdf",
        [("uno dos tres cuatro cinco seis siete ocho nueve diez", 72, 150)],
    )
    document = _document(
        "uno dos zzzz cuatro yyyy seis qqqq ocho nueve diez"
    )

    report = geometry_reflow(document, pdf, min_chars=0)

    assert report.skipped_unmapped == 1
    assert report.split_paragraphs == 0


def test_no_cut_at_a_boundary_without_a_matched_word(tmp_path: Path) -> None:
    pdf = _pdf(
        tmp_path / "boundary.pdf",
        [
            ("uno dos tres.", 72, 150),
            ("cuatro cinco seis siete ocho nueve diez once", 72, 184),
        ],
    )
    document = _document(
        "uno dos tres. zzzz cinco seis siete ocho nueve diez once"
    )

    report = geometry_reflow(document, pdf, min_chars=0)

    assert report.skipped_unmapped == 0
    assert report.split_paragraphs == 0
    assert len(document.paragraphs) == 1


def test_created_counts_paragraphs_added_to_the_tree(tmp_path: Path) -> None:
    pdf = _pdf(
        tmp_path / "multi-cut.pdf",
        [
            ("uno dos.", 72, 150),
            ("tres cuatro.", 72, 184),
            ("cinco seis.", 72, 218),
        ],
    )
    document = _document("uno dos. tres cuatro. cinco seis.")
    before = len(document.paragraphs)

    report = geometry_reflow(document, pdf, min_chars=0)

    assert report.created_paragraphs == 2
    assert len(document.paragraphs) == before + report.created_paragraphs
    assert [paragraph.text for paragraph in document.paragraphs] == [
        "uno dos.",
        "tres cuatro.",
        "cinco seis.",
    ]


def _protection_document() -> Document:
    document = Document()
    document.add_paragraph("uno dos tres. cuatro cinco")
    document.add_paragraph("seis siete.")
    document.add_paragraph("ocho nueve")
    document.add_paragraph("diez once")
    return document


def test_geometric_cut_is_not_merged_by_textual_reflow(tmp_path: Path) -> None:
    pdf = _pdf(
        tmp_path / "protected.pdf",
        [("uno dos tres.", 72, 150), ("cuatro cinco", 72, 184)],
    )
    document = _protection_document()

    report = geometry_reflow(document, pdf, min_chars=0)
    assert report.protected
    reflow_document(document, protected=set(report.protected))

    texts = [paragraph.text for paragraph in document.paragraphs]
    assert "uno dos tres." in texts
    assert "cuatro cinco" in texts
    assert not any(text.startswith("cuatro cinco seis") for text in texts)
    # An unprotected pair still merges: `ocho nueve` + `diez once`.
    assert "ocho nueve diez once" in texts


def test_textual_reflow_merges_the_pair_without_protection(tmp_path: Path) -> None:
    pdf = _pdf(
        tmp_path / "unprotected.pdf",
        [("uno dos tres.", 72, 150), ("cuatro cinco", 72, 184)],
    )
    document = _protection_document()

    geometry_reflow(document, pdf, min_chars=0)
    reflow_document(document)

    texts = [paragraph.text for paragraph in document.paragraphs]
    assert any(text.startswith("cuatro cinco seis") for text in texts)
    assert "ocho nueve diez once" in texts


# --- Spec 16: boundary-anchoring fallback for reordered blocks ---------------

_FALLBACK_FILLER = "w" * 40
_FULL_A = (
    "alfa bravo charlie delta echo foxtrot golf hotel india juliet kilo lima "
    "mike noviembre."
)
_FULL_B = (
    "uniforme victor whisky xray yankee zulu alfa2 bravo2 charlie2 delta2 "
    "echo2 foxtrot2."
)
_FULL_C = (
    "cierre noveno oscar papa quebec romeo sierra tango uniforme2 victor2 "
    "whisky2 xray2."
)
_TRAILING = "cierre final."


def _fallback_pdf(
    path: Path, lines: list[tuple[str, float, float]]
) -> Path:
    """Write the lines plus a trailing body line to close the last boundary."""
    all_lines = list(lines)
    y = all_lines[-1][2] + 34 if all_lines else 150
    all_lines.append((_TRAILING, 72, y))
    return _pdf(path, all_lines, fillers=2, filler=_FALLBACK_FILLER)


def _squashed_join(paragraphs: list[str]) -> str:
    return squash_text("".join(paragraphs))


def test_reordered_blocks_recover_one_cut(tmp_path: Path) -> None:
    # PDF reads A ("alfa...", "sierra tango.") then B ("uniforme...", "golf2
    # hotel2."); pdf2docx emitted B + A. The sequential map starts at B, cannot
    # move back to A and fails; the fallback cuts after B's last line.
    pdf = _fallback_pdf(
        tmp_path / "swapped.pdf",
        [
            (_FULL_A, 72, 150),
            ("sierra tango.", 72, 184),
            (_FULL_B, 72, 218),
            ("golf2 hotel2.", 72, 252),
        ],
    )
    original = f"{_FULL_B} golf2 hotel2. {_FULL_A} sierra tango."
    document = _document(original)

    report = geometry_reflow(document, pdf, min_chars=0)

    assert report.fallback_used == 1
    assert report.fallback_recovered == 1
    assert report.fallback_skipped == 0
    assert report.split_paragraphs == 1
    assert report.created_paragraphs == 1
    texts = [paragraph.text for paragraph in document.paragraphs]
    assert texts == [f"{_FULL_B} golf2 hotel2.", f"{_FULL_A} sierra tango."]
    assert _squashed_join(texts) == _squashed_join([original])


def test_ambiguous_boundary_is_dropped_and_another_cut_is_kept(
    tmp_path: Path,
) -> None:
    repeated = "sierra tango."
    other = "linea ajena."
    # Text order Z + X (physical X, unrelated Y, Z). The tail "sierra tango."
    # appears twice with no next-line head in the paragraph, so that boundary is
    # ambiguous; the unique "adios." tail still yields one valid cut.
    pdf = _fallback_pdf(
        tmp_path / "ambiguous.pdf",
        [
            (_FULL_A, 72, 150),
            (repeated, 72, 184),
            (other, 72, 218),
            (_FULL_C, 72, 252),
            ("adios.", 72, 286),
        ],
    )
    original = f"{_FULL_C} adios. {_FULL_A} {repeated}"
    document = _document(original)

    report = geometry_reflow(document, pdf, min_chars=0)

    assert report.fallback_used == 1
    assert report.fallback_recovered == 1
    assert report.split_paragraphs == 1
    assert report.created_paragraphs == 1
    texts = [paragraph.text for paragraph in document.paragraphs]
    assert texts == [f"{_FULL_C} adios.", f"{_FULL_A} {repeated}"]
    assert _squashed_join(texts) == _squashed_join([original])


def test_repeated_tail_is_disambiguated_by_the_next_line(tmp_path: Path) -> None:
    repeated = "sierra tango."
    # Text order Y + X: the repeated tail sits at L4 and at the end; the head of
    # L5 only appears after L4, so the boundary is disambiguated.
    pdf = _fallback_pdf(
        tmp_path / "disambiguated.pdf",
        [
            (_FULL_A, 72, 150),
            (repeated, 72, 184),
            (_FULL_B, 72, 218),
            (repeated, 72, 252),
            (_FULL_C, 72, 286),
        ],
    )
    original = f"{_FULL_B} {repeated} {_FULL_C} {_FULL_A} {repeated}"
    document = _document(original)

    report = geometry_reflow(document, pdf, min_chars=0)

    assert report.fallback_recovered == 1
    texts = [paragraph.text for paragraph in document.paragraphs]
    assert texts == [
        f"{_FULL_B} {repeated}",
        f"{_FULL_C} {_FULL_A} {repeated}",
    ]
    assert " ".join(texts).count(repeated) == 2
    assert _squashed_join(texts) == _squashed_join([original])


def test_boundary_with_missing_tail_words_does_not_cut(tmp_path: Path) -> None:
    pdf_line = "golf2 hotel2 india2 juliet2 kilo2 lima2 zzzz2."
    paragraph_line = "golf2 hotel2 india2 juliet2 kilo2 lima2 noviembre2."
    pdf = _fallback_pdf(
        tmp_path / "last-word.pdf",
        [
            (_FULL_A, 72, 150),
            ("sierra tango.", 72, 184),
            (_FULL_B, 72, 218),
            (pdf_line, 72, 252),
        ],
    )
    original = f"{_FULL_B} {paragraph_line} {_FULL_A} sierra tango."
    document = _document(original)

    report = geometry_reflow(document, pdf, min_chars=0)

    assert report.fallback_used == 1
    assert report.fallback_recovered == 0
    assert report.fallback_skipped == 1
    assert report.split_paragraphs == 0
    assert document.paragraphs[0].text == original


def test_sequential_match_does_not_run_the_fallback(tmp_path: Path) -> None:
    pdf = _pdf(
        tmp_path / "mapped.pdf",
        [("uno dos tres.", 72, 150), ("cuatro cinco", 72, 184)],
    )
    document = _document("uno dos tres. cuatro cinco")

    report = geometry_reflow(document, pdf, min_chars=0)

    assert report.split_paragraphs == 1
    assert report.fallback_used == 0
    assert report.fallback_recovered == 0
    assert report.fallback_skipped == 0
    assert [paragraph.text for paragraph in document.paragraphs] == [
        "uno dos tres.",
        "cuatro cinco",
    ]


def test_cut_with_fewer_than_two_words_is_discarded(tmp_path: Path) -> None:
    pdf = _fallback_pdf(
        tmp_path / "few-words.pdf",
        [
            (_FULL_A, 72, 150),
            (_FULL_B, 72, 184),
            ("sierra tango.", 72, 218),
            ("adios.", 72, 252),
        ],
    )
    original = f"adios. {_FULL_A} {_FULL_B} sierra tango."
    document = _document(original)

    report = geometry_reflow(document, pdf, min_chars=0)

    # The only rule-B boundary would leave a single word before the cut.
    assert report.fallback_used == 1
    assert report.fallback_recovered == 0
    assert report.fallback_skipped == 1
    assert report.split_paragraphs == 0
    assert document.paragraphs[0].text == original
