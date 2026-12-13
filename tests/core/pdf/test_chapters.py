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


def _body(page: object, start: int = 140) -> None:  # type: ignore[no-untyped-def]
    for line in range(12):
        page.insert_text((72, start + line * 18), "Body paragraph text.", fontsize=12)


def test_patterns_detect_body_size_titles(tmp_path: Path) -> None:
    doc = pymupdf.open()
    cover = doc.new_page()
    cover.insert_text((72, 72), "Portada", fontsize=12)
    for number in range(1, 4):
        page = doc.new_page()
        page.insert_text(
            (72, 72),
            f"C{number} - El Hombre Que Cayó Del Cielo ({number})",
            fontsize=12,
            fontname="hebo",
        )
        _body(page)
    path = tmp_path / "patterns.pdf"
    doc.save(str(path))
    doc.close()

    chapters = read_pdf_chapters(path)

    assert [chapter.title for chapter in chapters] == [
        "C1 - El Hombre Que Cayó Del Cielo (1)",
        "C2 - El Hombre Que Cayó Del Cielo (2)",
        "C3 - El Hombre Que Cayó Del Cielo (3)",
    ]
    assert all(chapter.source == "pattern" for chapter in chapters)


def test_patterns_detect_labels_with_little_body_text(tmp_path: Path) -> None:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((255, 108), "Personajes", fontsize=16)
    page.insert_text((72, 160), "Ye Zhetai: profesor.", fontsize=12)
    path = tmp_path / "labels.pdf"
    doc.save(str(path))
    doc.close()

    chapters = read_pdf_chapters(path)

    assert [chapter.title for chapter in chapters] == ["Personajes"]


def test_outline_skips_metadata_title_volume_and_illustrations(
    tmp_path: Path,
) -> None:
    doc = pymupdf.open()
    for _ in range(4):
        page = doc.new_page()
        page.insert_text((72, 72), "Body paragraph text.", fontsize=12)
    doc.set_metadata({"title": "El libro"})
    doc.set_toc(
        [
            [1, "El libro", 1],
            [1, "Volumen 01", 1],
            [1, "Ilustraciones", 1],
            [1, "Capítulo 1", 2],
            [1, "Capítulo 2", 3],
        ]
    )
    path = tmp_path / "outline-skip.pdf"
    doc.save(str(path))
    doc.close()

    chapters = read_pdf_chapters(path)

    assert [chapter.title for chapter in chapters] == ["Capítulo 1", "Capítulo 2"]


def test_outline_prefers_the_page_pattern_title(tmp_path: Path) -> None:
    doc = pymupdf.open()
    first = doc.new_page()
    first.insert_text(
        (72, 72), "Capítulo 1 - Principiante/Amateur", fontsize=18, fontname="hebo"
    )
    _body(first, 120)
    second = doc.new_page()
    second.insert_text(
        (72, 72), "Capítulo 2 - Retador/Retador", fontsize=18, fontname="hebo"
    )
    _body(second, 120)
    doc.set_toc([[1, "Cap 1", 1], [1, "Cap 2", 2]])
    path = tmp_path / "outline-pattern.pdf"
    doc.save(str(path))
    doc.close()

    chapters = read_pdf_chapters(path)

    assert [chapter.title for chapter in chapters] == [
        "Capítulo 1: Principiante/Amateur",
        "Capítulo 2: Retador/Retador",
    ]


def test_outline_expands_a_grouped_entry(tmp_path: Path) -> None:
    doc = pymupdf.open()
    intro = doc.new_page()
    intro.insert_text((72, 72), "Intro", fontsize=12)
    _body(intro)
    for title in ("Capítulo 3 - Tres", "Capítulo 4 - Cuatro", "Epílogo"):
        page = doc.new_page()
        page.insert_text((72, 72), title, fontsize=18, fontname="hebo")
        _body(page, 120)
    final = doc.new_page()
    final.insert_text((72, 72), "Final", fontsize=12)
    _body(final)
    doc.set_toc(
        [
            [1, "Inicio", 1],
            [1, "Cap 3, 4 y Epilogo", 2],
            [1, "Final", 5],
        ]
    )
    path = tmp_path / "grouped.pdf"
    doc.save(str(path))
    doc.close()

    chapters = read_pdf_chapters(path)

    assert [chapter.title for chapter in chapters] == [
        "Inicio",
        "Capítulo 3: Tres",
        "Capítulo 4: Cuatro",
        "Epílogo",
        "Final",
    ]


def test_typography_does_not_merge_body_into_a_bold_title(tmp_path: Path) -> None:
    doc = pymupdf.open()
    for number in range(1, 4):
        page = doc.new_page()
        page.insert_text(
            (72, 72), f"Sección {number}", fontsize=16, fontname="hebo"
        )
        _body(page, 120)
    path = tmp_path / "no-merge.pdf"
    doc.save(str(path))
    doc.close()

    chapters = read_pdf_chapters(path)

    assert [chapter.title for chapter in chapters] == [
        "Sección 1",
        "Sección 2",
        "Sección 3",
    ]


def test_typography_joins_a_word_split_across_lines(tmp_path: Path) -> None:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text(
        (72, 72),
        "Capítulo 2: La Princesa, el Cazador de Goblins y el Vampiro (Batall",
        fontsize=17,
    )
    page.insert_text((72, 93), "a a Muerte)", fontsize=17)
    _body(page, 130)
    path = tmp_path / "wrapped-word.pdf"
    doc.save(str(path))
    doc.close()

    chapters = read_pdf_chapters(path)

    assert [chapter.title for chapter in chapters] == [
        "Capítulo 2: La Princesa, el Cazador de Goblins y el Vampiro (Batalla a Muerte)"
    ]


def test_patterns_are_disabled_with_allow_hidden_false(tmp_path: Path) -> None:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "C1 - Título", fontsize=12, fontname="hebo")
    _body(page)
    path = tmp_path / "no-hidden.pdf"
    doc.save(str(path))
    doc.close()

    assert read_pdf_chapters(path, allow_hidden=False) == []


def _outline_pdf(path: Path, toc: list[list[object]]) -> Path:
    doc = pymupdf.open()
    for _ in toc:
        page = doc.new_page()
        page.insert_text((72, 72), "Body paragraph text.", fontsize=12)
    doc.set_toc(toc)
    doc.save(str(path))
    doc.close()
    return path


def test_promotes_chapter_l2_under_a_chapter(tmp_path: Path) -> None:
    path = _outline_pdf(
        tmp_path / "l2-promote.pdf",
        [
            [1, "Capítulo 1", 1],
            [2, "Capítulo 2", 2],
            [2, "Capítulo 3", 3],
        ],
    )

    chapters = read_pdf_chapters(path)

    assert [chapter.title for chapter in chapters] == [
        "Capítulo 1",
        "Capítulo 2",
        "Capítulo 3",
    ]


def test_does_not_promote_part_l2_under_a_chapter(tmp_path: Path) -> None:
    path = _outline_pdf(
        tmp_path / "l2-part.pdf",
        [
            [1, "Capítulo 1", 1],
            [2, "Parte 1", 2],
            [1, "Capítulo 2", 3],
        ],
    )

    chapters = read_pdf_chapters(path)

    assert [chapter.title for chapter in chapters] == ["Capítulo 1", "Capítulo 2"]


def test_does_not_promote_a_chapter_l2_under_a_part(tmp_path: Path) -> None:
    path = _outline_pdf(
        tmp_path / "l2-under-part.pdf",
        [
            [1, "Parte 1", 1],
            [2, "Capítulo 2", 2],
            [1, "Parte 2", 3],
        ],
    )

    chapters = read_pdf_chapters(path)

    assert [chapter.title for chapter in chapters] == ["Parte 1", "Parte 2"]


def test_does_not_promote_numbered_l2_subentries(tmp_path: Path) -> None:
    path = _outline_pdf(
        tmp_path / "l2-numbered.pdf",
        [
            [1, "Primera parte", 1],
            [2, "1. Subparte", 2],
            [1, "Segunda parte", 3],
        ],
    )

    chapters = read_pdf_chapters(path)

    assert [chapter.title for chapter in chapters] == ["Primera parte", "Segunda parte"]


# --- Spec 20: section labels vs sentences that start with a label -----------


def _label_page_pdf(
    path: Path, entries: list[tuple[float, str, float, bool]]
) -> Path:
    """One page: `(y fraction, text, size, bold)` entries plus body filler below."""
    doc = pymupdf.open()
    page = doc.new_page()
    height = float(page.rect.height)
    for fraction, text, size, bold in entries:
        page.insert_text(
            (72, fraction * height),
            text,
            fontsize=size,
            fontname="hebo" if bold else "helv",
        )
    for index in range(14):
        page.insert_text(
            (72, height * 0.60 + index * 18),
            "Body paragraph text that keeps the page full.",
            fontsize=12,
        )
    doc.save(str(path))
    doc.close()
    return path


def _labelled_pages_pdf(path: Path, labels: list[str]) -> Path:
    doc = pymupdf.open()
    for label in labels:
        page = doc.new_page()
        height = float(page.rect.height)
        page.insert_text((72, 0.12 * height), label, fontsize=16, fontname="hebo")
        for index in range(12):
            page.insert_text(
                (72, 0.55 * height + index * 18),
                "Body paragraph text.",
                fontsize=12,
            )
    doc.save(str(path))
    doc.close()
    return path


def test_sentence_starting_with_a_label_is_not_a_chapter(tmp_path: Path) -> None:
    path = _label_page_pdf(
        tmp_path / "note.pdf",
        [
            (0.13, "Palabras Del Autor", 16, True),
            (0.20, "Estas notas hablan del proceso creativo y de los lectores.", 12, False),
            (0.26, "El texto sigue hablando de los personajes y de las ideas.", 12, False),
            (0.33, "personajes principales geniales e insensibles.", 12, False),
        ],
    )

    chapters = read_pdf_chapters(path)

    assert [chapter.title for chapter in chapters] == ["Palabras Del Autor"]


def test_bare_label_at_the_top_is_a_chapter(tmp_path: Path) -> None:
    path = _label_page_pdf(tmp_path / "bare.pdf", [(0.12, "Personajes", 12, False)])

    assert [chapter.title for chapter in read_pdf_chapters(path)] == ["Personajes"]


def test_bare_label_without_prior_body_is_a_chapter(tmp_path: Path) -> None:
    # Below the 20 % phrase band and body-sized: only `prior_body == 0` saves it.
    path = _label_page_pdf(tmp_path / "bare-low.pdf", [(0.30, "Personajes", 12, False)])

    assert [chapter.title for chapter in read_pdf_chapters(path)] == ["Personajes"]


def test_label_phrase_with_heading_signals_at_the_top_is_a_chapter(
    tmp_path: Path,
) -> None:
    path = _label_page_pdf(
        tmp_path / "phrase-title.pdf", [(0.12, "Personajes principales", 16, True)]
    )

    assert [chapter.title for chapter in read_pdf_chapters(path)] == [
        "Personajes principales"
    ]


def test_label_phrase_without_heading_signals_is_not_a_chapter(
    tmp_path: Path,
) -> None:
    path = _label_page_pdf(
        tmp_path / "phrase-body.pdf",
        [(0.19, "Personajes como si fueran de verdad", 12, False)],
    )

    assert read_pdf_chapters(path) == []


def test_sinopsis_is_a_chapter_below_the_phrase_band(tmp_path: Path) -> None:
    path = _label_page_pdf(tmp_path / "sinopsis.pdf", [(0.25, "Sinopsis", 16, True)])

    assert [chapter.title for chapter in read_pdf_chapters(path)] == ["Sinopsis"]


def test_extra_with_a_subtitle_is_a_chapter(tmp_path: Path) -> None:
    path = _label_page_pdf(
        tmp_path / "extra.pdf", [(0.335, "Extra: Kimberley y el collar", 12, True)]
    )

    assert [chapter.title for chapter in read_pdf_chapters(path)] == [
        "Extra: Kimberley y el collar"
    ]


def test_front_and_back_matter_labels_are_chapters(tmp_path: Path) -> None:
    path = _labelled_pages_pdf(
        tmp_path / "labels.pdf", ["Prólogo", "Epílogo", "Extra 1", "Extra 2"]
    )

    assert [chapter.title for chapter in read_pdf_chapters(path)] == [
        "Prólogo",
        "Epílogo",
        "Extra 1",
        "Extra 2",
    ]
