"""Tests for the corpus metrics (spec 0.3.0/15)."""

from __future__ import annotations

import copy
import json
from pathlib import Path

from pdf_to_epub.core.corpus import measure_corpus, normalize_stem
from pdf_to_epub.core.metrics import (
    BookMetrics,
    CorpusReport,
    EpubMetrics,
    diff_metrics,
    measure_epub,
    measure_pdf,
    merge_epub_metrics,
    nav_links,
)
from tests.conftest import make_pdf, make_png, make_synthetic_epub


def _synthetic_book(tmp_path: Path, *, cover_in_chapter: bool = False) -> Path:
    png = make_png(tmp_path / "img.png").read_bytes()
    images = {"inline.png": png, "orphan.png": png, "cover.png": png}
    body = (
        f"<p>{'a' * 799}</p><p>{'b' * 800}</p><p>{'c' * 801}</p>"
        "<table><tr><td>x</td></tr></table>"
        '<img src="images/inline.png" alt=""/>'
    )
    return make_synthetic_epub(
        tmp_path / "book.epub",
        chapters=[("Capítulo 1", body), ("Capítulo 1", "<p>short</p>")],
        nav_titles=["Capítulo 1", "Capítulo 1"],
        images=images,
        cover="cover.png",
        cover_in_chapter=cover_in_chapter,
    )


def test_measure_epub_exact_metrics(tmp_path: Path) -> None:
    epub = _synthetic_book(tmp_path)
    png_size = len((tmp_path / "img.png").read_bytes())

    metrics = measure_epub(epub)

    assert metrics.spine == 4  # cover + nav + 2 chapters
    assert metrics.nav == 2
    assert metrics.titles == ("Capítulo 1", "Capítulo 1")
    assert metrics.duplicate_nav == 1
    assert metrics.duplicate_h1 == 1
    assert metrics.tables == 1
    assert metrics.images == 3
    assert metrics.image_bytes == 3 * png_size
    assert metrics.orphan_images == 1  # orphan.png only
    assert metrics.paragraphs == 4  # 799 + 800 + 801 + short
    assert metrics.long_paragraphs == 1  # only 801 (> 800)
    assert metrics.chars == 799 + 800 + 801 + len("short")
    assert metrics.cover_referenced is False
    assert nav_links(epub) == ["chapter_0000.xhtml", "chapter_0001.xhtml"]


def test_cover_referenced_from_a_chapter(tmp_path: Path) -> None:
    epub = _synthetic_book(tmp_path, cover_in_chapter=True)

    assert measure_epub(epub).cover_referenced is True


def test_paragraph_threshold_is_strictly_greater_than_800(tmp_path: Path) -> None:
    png = make_png(tmp_path / "img.png").read_bytes()
    body = "<p>{}</p>".format("x" * 799) + "<p>{}</p>".format("y" * 800) + "<p>{}</p>".format(
        "z" * 801
    )
    epub = make_synthetic_epub(
        tmp_path / "limits.epub",
        chapters=[("Uno", body)],
        images={"img.png": png},
    )

    metrics = measure_epub(epub)

    assert metrics.paragraphs == 3
    assert metrics.long_paragraphs == 1
    assert metrics.chars == 799 + 800 + 801


def test_measure_pdf_counts_pages_and_text(tmp_path: Path) -> None:
    pdf = make_pdf(tmp_path / "book.pdf", pages=3)

    metrics = measure_pdf(pdf)

    assert metrics.pages == 3
    assert metrics.text_chars > 0
    assert metrics.embedded_images == 0
    assert metrics.full_page_images == 0
    assert metrics.margin_repeats == 0


def test_to_dict_is_deterministic(tmp_path: Path) -> None:
    epub = _synthetic_book(tmp_path)
    pdf = make_pdf(tmp_path / "book.pdf", pages=1)

    def build() -> dict:
        return CorpusReport(
            books={
                "book": BookMetrics(
                    pdf=pdf.name,
                    epub=epub.name,
                    pdf_metrics=measure_pdf(pdf),
                    epub_metrics=measure_epub(epub),
                )
            },
            missing=["missing.pdf"],
            extra=["extra.epub"],
        ).to_dict()

    first = json.dumps(build(), sort_keys=True)
    second = json.dumps(build(), sort_keys=True)

    assert first == second
    assert str(tmp_path) not in first


def test_diff_metrics(tmp_path: Path) -> None:
    epub = _synthetic_book(tmp_path)
    pdf = make_pdf(tmp_path / "book.pdf", pages=1)
    report = CorpusReport(
        books={
            "book": BookMetrics(
                pdf=pdf.name,
                epub=epub.name,
                pdf_metrics=measure_pdf(pdf),
                epub_metrics=measure_epub(epub),
            )
        },
        missing=[],
        extra=[],
    ).to_dict()

    assert diff_metrics(report, report) == []

    changed = copy.deepcopy(report)
    changed["books"]["book"]["epub_metrics"]["nav"] = 99
    changed["books"]["book"]["pdf_metrics"]["pages"] = 0
    changed["missing"].append("new.pdf")

    diffs = diff_metrics(report, changed)

    assert "book.nav: 2 -> 99" in diffs
    assert "book.pdf.pages: 1 -> 0" in diffs
    assert "missing.new.pdf: (missing) -> present" in diffs


def test_normalize_stem_variants() -> None:
    assert normalize_stem("Libro - Uno (1).epub") == "libro uno"
    assert normalize_stem("Libro_-_Uno_1.pdf") == "libro uno"
    assert normalize_stem("Libro Uno.pdf") == "libro uno"
    assert normalize_stem(
        "Divine_E...of_Death 1 - 400 [SkyNovels].part01.epub"
    ) == normalize_stem("Divine_E...of_Death 1 - 400 [SkyNovels].pdf")


def _metrics(**overrides: object) -> EpubMetrics:
    values: dict[str, object] = {
        "spine": 1,
        "nav": 1,
        "titles": ("Uno",),
        "duplicate_nav": 0,
        "duplicate_h1": 0,
        "tables": 0,
        "images": 0,
        "image_bytes": 0,
        "orphan_images": 0,
        "empty_frames": 0,
        "header_strips": 0,
        "strips": 0,
        "paragraphs": 0,
        "long_paragraphs": 0,
        "chars": 0,
        "cover_referenced": False,
    }
    values.update(overrides)
    return EpubMetrics(**values)  # type: ignore[arg-type]


def test_merge_epub_metrics_adds_counts_and_keeps_titles_in_order() -> None:
    first = _metrics(
        spine=3,
        nav=2,
        titles=("Uno", "Dos"),
        tables=1,
        images=2,
        image_bytes=100,
        paragraphs=10,
        long_paragraphs=1,
        chars=500,
    )
    second = _metrics(
        spine=2,
        nav=1,
        titles=("Tres",),
        tables=2,
        images=3,
        image_bytes=200,
        paragraphs=5,
        long_paragraphs=2,
        chars=300,
        cover_referenced=True,
    )

    merged = merge_epub_metrics([first, second])

    assert merged.spine == 5
    assert merged.nav == 3
    assert merged.titles == ("Uno", "Dos", "Tres")
    assert merged.tables == 3
    assert merged.images == 5
    assert merged.image_bytes == 300
    assert merged.paragraphs == 15
    assert merged.long_paragraphs == 3
    assert merged.chars == 800
    assert merged.cover_referenced is True


def _parts(tmp_path: Path) -> tuple[Path, Path]:
    pdf_dir = tmp_path / "pdfs"
    epub_dir = tmp_path / "epubs"
    pdf_dir.mkdir()
    epub_dir.mkdir()
    make_pdf(pdf_dir / "Libro.pdf", pages=2)
    make_synthetic_epub(
        epub_dir / "Libro.part01.epub",
        chapters=[("Capítulo 1", "<p>uno</p>"), ("Capítulo 2", "<p>dos</p>")],
    )
    make_synthetic_epub(
        epub_dir / "Libro.part02.epub",
        chapters=[("Capítulo 3", "<p>tres</p>")],
    )
    return pdf_dir, epub_dir


def test_measure_corpus_merges_part_files(tmp_path: Path) -> None:
    pdf_dir, epub_dir = _parts(tmp_path)

    report = measure_corpus(pdf_dir, epub_dir)

    assert list(report.books) == ["libro"]
    book = report.books["libro"]
    assert book.epub_metrics.nav == 3
    assert book.epub_metrics.titles == (
        "Capítulo 1",
        "Capítulo 2",
        "Capítulo 3",
    )
    assert report.missing == []
    assert report.extra == []


def test_parts_with_dots_and_brackets_pair_with_their_pdf(tmp_path: Path) -> None:
    pdf_dir = tmp_path / "pdfs"
    epub_dir = tmp_path / "epubs"
    pdf_dir.mkdir()
    epub_dir.mkdir()
    name = "Divine_E...of_Death 1 - 400 [SkyNovels]"
    make_pdf(pdf_dir / f"{name}.pdf", pages=2)
    make_synthetic_epub(
        epub_dir / f"{name}.part01.epub",
        chapters=[("Capítulo 1", "<p>uno</p>")],
    )
    make_synthetic_epub(
        epub_dir / f"{name}.part02.epub",
        chapters=[("Capítulo 2", "<p>dos</p>")],
    )

    report = measure_corpus(pdf_dir, epub_dir)

    assert list(report.books) == [normalize_stem(f"{name}.pdf")]
    book = report.books[normalize_stem(f"{name}.pdf")]
    assert book.epub == f"{name}.part01.epub"
    assert book.epub_metrics.nav == 2
    assert report.missing == []
    assert report.extra == []


def test_parts_win_over_a_stale_plain_epub(tmp_path: Path) -> None:
    pdf_dir, epub_dir = _parts(tmp_path)
    make_synthetic_epub(
        epub_dir / "Libro.epub",
        chapters=[("Único", "<p>uno</p>")],
    )

    report = measure_corpus(pdf_dir, epub_dir)

    book = report.books["libro"]
    assert book.epub == "Libro.part01.epub"
    assert book.epub_metrics.nav == 3
    assert report.extra == []
