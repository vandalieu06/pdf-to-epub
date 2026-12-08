"""Corpus regression test (spec 0.3.0/15).

The slow test is opt-in: it measures the local PDF/EPUB corpus only when
`PDF_TO_EPUB_CORPUS=1`. The quick tests build a synthetic pair and exercise the
same invariants/diff without touching `data/`, `output/` or `reports/`.
"""

from __future__ import annotations

import json
import os
import posixpath
import zipfile
from pathlib import Path

import pytest
from typer.testing import CliRunner

from pdf_to_epub.cli import app
from pdf_to_epub.core.corpus import measure_corpus
from pdf_to_epub.core.metrics import CorpusReport, diff_metrics, nav_links
from tests.conftest import make_pdf, make_png, make_synthetic_epub

DEFAULT_PDF_DIR = Path("data/pdfs/test-books")
DEFAULT_EPUB_DIR = Path("output")
DEFAULT_BASELINE = Path("reports/spec-15/corpus-baseline.json")

# Only duplicates are exempted, for one documented book. The baseline still fixes
# the exact counts, so a worse regression fails. Do not widen without a spec.
KNOWN_ISSUES: dict[str, str] = {
    "¡sentouin, hakenshimasu! vol 01": "títulos renderizados como imagen (spec 14)",
}

runner = CliRunner()


def _corpus_dirs() -> tuple[Path, Path]:
    pdf_dir = Path(os.environ.get("PDF_TO_EPUB_CORPUS_DIR", DEFAULT_PDF_DIR))
    epub_dir = Path(os.environ.get("PDF_TO_EPUB_EPUB_DIR", DEFAULT_EPUB_DIR))
    if not pdf_dir.is_dir() or not epub_dir.is_dir():
        pytest.skip(f"corpus directories not found: {pdf_dir}, {epub_dir}")
    return pdf_dir, epub_dir


def _nav_targets_exist(epub_path: Path) -> bool:
    with zipfile.ZipFile(epub_path) as archive:
        names = {posixpath.basename(name) for name in archive.namelist()}
    for target in nav_links(epub_path):
        if not target.startswith("chapter_") or not target.endswith(".xhtml"):
            return False
        if target not in names:
            return False
    return True


def _invariant_failures(
    report: CorpusReport,
    epub_dir: Path,
    known_issues: dict[str, str] | None = None,
) -> list[str]:
    known = KNOWN_ISSUES if known_issues is None else known_issues
    failures: list[str] = []
    for name, book in sorted(report.books.items()):
        metrics = book.epub_metrics
        exempt = name in known
        if metrics.nav <= 0:
            failures.append(f"{name}: nav is 0")
        if metrics.spine < metrics.nav:
            failures.append(f"{name}: spine {metrics.spine} < nav {metrics.nav}")
        if metrics.duplicate_nav and not exempt:
            failures.append(f"{name}: duplicate_nav {metrics.duplicate_nav}")
        if metrics.duplicate_h1 and not exempt:
            failures.append(f"{name}: duplicate_h1 {metrics.duplicate_h1}")
        if not _nav_targets_exist(epub_dir / book.epub):
            failures.append(f"{name}: nav entry without chapter file")
        if metrics.cover_referenced:
            failures.append(f"{name}: cover referenced from chapter/nav")
        if metrics.empty_frames:
            failures.append(f"{name}: empty_frames {metrics.empty_frames}")
        if metrics.header_strips:
            failures.append(f"{name}: header_strips {metrics.header_strips}")
    return failures


@pytest.mark.slow
@pytest.mark.skipif(
    os.environ.get("PDF_TO_EPUB_CORPUS") != "1",
    reason="set PDF_TO_EPUB_CORPUS=1 to measure the local corpus",
)
def test_corpus_invariants_and_baseline() -> None:
    pdf_dir, epub_dir = _corpus_dirs()
    report = measure_corpus(pdf_dir, epub_dir)
    if not report.books:
        pytest.skip("no PDF/EPUB pairs found")

    failures = _invariant_failures(report, epub_dir)
    if failures:
        pytest.fail("\n".join(failures[:20]))

    baseline = Path(os.environ.get("PDF_TO_EPUB_BASELINE", DEFAULT_BASELINE))
    if baseline.exists():
        before = json.loads(baseline.read_text(encoding="utf-8"))
        diffs = diff_metrics(before, report.to_dict())
        if diffs:
            pytest.fail("\n".join(diffs[:20]))


def _synthetic_pair(tmp_path: Path) -> tuple[Path, Path]:
    pdf_dir = tmp_path / "pdfs"
    epub_dir = tmp_path / "epubs"
    pdf_dir.mkdir()
    epub_dir.mkdir()
    make_pdf(pdf_dir / "Libro Uno.pdf", pages=2)
    png = make_png(tmp_path / "img.png").read_bytes()
    make_synthetic_epub(
        epub_dir / "Libro Uno (1).epub",
        chapters=[("Capítulo 1", "<p>uno</p>"), ("Capítulo 2", "<p>dos</p>")],
        images={"img.png": png},
    )
    return pdf_dir, epub_dir


def test_synthetic_pair_invariants(tmp_path: Path) -> None:
    pdf_dir, epub_dir = _synthetic_pair(tmp_path)

    report = measure_corpus(pdf_dir, epub_dir)

    assert list(report.books) == ["libro uno"]
    book = report.books["libro uno"]
    assert book.epub_metrics.nav == 2
    assert book.epub_metrics.spine >= book.epub_metrics.nav
    assert _invariant_failures(report, epub_dir) == []
    assert _nav_targets_exist(epub_dir / book.epub)


def _duplicate_pair(
    tmp_path: Path, *, cover_in_chapter: bool = False
) -> tuple[Path, Path]:
    pdf_dir = tmp_path / "dups-pdfs"
    epub_dir = tmp_path / "dups-epubs"
    pdf_dir.mkdir()
    epub_dir.mkdir()
    make_pdf(pdf_dir / "Libro Exento.pdf", pages=1)
    png = make_png(tmp_path / "dup.png").read_bytes()
    make_synthetic_epub(
        epub_dir / "Libro Exento.epub",
        chapters=[("Capítulo 1", "<p>uno</p>"), ("Capítulo 1", "<p>dos</p>")],
        nav_titles=["Capítulo 1", "Capítulo 1"],
        images={"cover.png": png},
        cover="cover.png",
        cover_in_chapter=cover_in_chapter,
    )
    return pdf_dir, epub_dir


def test_known_issues_map_is_closed() -> None:
    assert KNOWN_ISSUES == {
        "¡sentouin, hakenshimasu! vol 01": "títulos renderizados como imagen (spec 14)"
    }


def test_duplicates_outside_the_exemption_still_fail(tmp_path: Path) -> None:
    pdf_dir, epub_dir = _duplicate_pair(tmp_path)

    failures = _invariant_failures(measure_corpus(pdf_dir, epub_dir), epub_dir)

    assert any("duplicate_nav" in failure for failure in failures)
    assert any("duplicate_h1" in failure for failure in failures)


def test_exemption_only_skips_duplicates(tmp_path: Path) -> None:
    pdf_dir, epub_dir = _duplicate_pair(tmp_path, cover_in_chapter=True)

    failures = _invariant_failures(
        measure_corpus(pdf_dir, epub_dir), epub_dir, {"libro exento": "test"}
    )

    assert not any("duplicate_nav" in failure for failure in failures)
    assert not any("duplicate_h1" in failure for failure in failures)
    assert any("cover referenced" in failure for failure in failures)


def test_injected_change_produces_a_diff(tmp_path: Path) -> None:
    pdf_dir, epub_dir = _synthetic_pair(tmp_path)
    current = measure_corpus(pdf_dir, epub_dir).to_dict()
    baseline = json.loads(json.dumps(current))
    baseline["books"]["libro uno"]["epub_metrics"]["nav"] = 999

    diffs = diff_metrics(baseline, current)

    assert "libro uno.nav: 999 -> 2" in diffs


def test_cli_corpus_json_is_deterministic(tmp_path: Path) -> None:
    pdf_dir, epub_dir = _synthetic_pair(tmp_path)
    first = tmp_path / "first.json"
    second = tmp_path / "second.json"

    for output in (first, second):
        result = runner.invoke(
            app,
            [
                "corpus",
                str(pdf_dir),
                "--epub-dir",
                str(epub_dir),
                "--json",
                str(output),
                "--quiet",
            ],
        )
        assert result.exit_code == 0, result.output

    assert first.read_bytes() == second.read_bytes()
    payload = json.loads(first.read_text(encoding="utf-8"))
    assert "libro uno" in payload["books"]
    assert str(tmp_path) not in first.read_text(encoding="utf-8")


def test_cli_corpus_baseline_diff_exits_one(tmp_path: Path) -> None:
    pdf_dir, epub_dir = _synthetic_pair(tmp_path)
    output = tmp_path / "report.json"
    runner.invoke(
        app,
        [
            "corpus",
            str(pdf_dir),
            "--epub-dir",
            str(epub_dir),
            "--json",
            str(output),
            "--quiet",
        ],
    )
    baseline = json.loads(output.read_text(encoding="utf-8"))
    baseline["books"]["libro uno"]["epub_metrics"]["nav"] = 999
    baseline_path = tmp_path / "baseline.json"
    baseline_path.write_text(json.dumps(baseline), encoding="utf-8")

    result = runner.invoke(
        app,
        [
            "corpus",
            str(pdf_dir),
            "--epub-dir",
            str(epub_dir),
            "--json",
            str(output),
            "--baseline",
            str(baseline_path),
            "--quiet",
        ],
    )

    assert result.exit_code == 1
    assert "libro uno.nav: 999 -> 2" in result.stdout
