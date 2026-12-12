from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from pdf_to_epub import __version__
from pdf_to_epub.cli import app
from pdf_to_epub.core.errors import (
    ChapterValidationError,
    DocxStageError,
    EpubStageError,
    PdfStageError,
)
from pdf_to_epub.core.models import ConversionReport

runner = CliRunner()


def _fake_report(input_pdf: Path, output: Path) -> ConversionReport:
    return ConversionReport(
        input_pdf=input_pdf,
        output_epub=output,
        chapters=2,
        images_embedded=1,
        header_footer_removals=4,
        elapsed_s=0.5,
    )


def test_version() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert __version__ in result.stdout


def test_missing_argument_is_usage_error() -> None:
    result = runner.invoke(app, ["convert"])
    assert result.exit_code == 2


def test_missing_input_is_validation_error(tmp_path: Path) -> None:
    result = runner.invoke(app, ["convert", str(tmp_path / "nope.pdf")])
    assert result.exit_code == 1


def test_success_exit_zero(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    pdf = tmp_path / "in.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    output = tmp_path / "out.epub"

    def fake_run(options, *, progress=None):  # type: ignore[no-untyped-def]
        return [_fake_report(options.input_pdf, output)]

    monkeypatch.setattr("pdf_to_epub.cli.run_split", fake_run)
    result = runner.invoke(app, ["convert", str(pdf), "-o", str(output)])
    assert result.exit_code == 0
    assert str(output) in result.stdout.replace("\n", "")


def test_quiet_success_has_no_stdout(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    pdf = tmp_path / "in.pdf"
    pdf.write_bytes(b"%PDF-1.4")

    def fake_run(options, *, progress=None):  # type: ignore[no-untyped-def]
        return [_fake_report(options.input_pdf, tmp_path / "out.epub")]

    monkeypatch.setattr("pdf_to_epub.cli.run_split", fake_run)
    result = runner.invoke(app, ["convert", str(pdf), "--quiet"])
    assert result.exit_code == 0
    assert result.stdout == ""


def _raising(error: Exception):  # type: ignore[no-untyped-def]
    def fake_run(options, *, progress=None):  # type: ignore[no-untyped-def]
        raise error

    return fake_run


def test_image_options_reach_conversion(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    pdf = tmp_path / "in.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    captured: dict[str, object] = {}

    def fake_run(options, *, progress=None):  # type: ignore[no-untyped-def]
        captured["image_quality"] = options.image_quality
        captured["keep_original_images"] = options.keep_original_images
        captured["use_pdf_images"] = options.use_pdf_images
        return [_fake_report(options.input_pdf, tmp_path / "out.epub")]

    monkeypatch.setattr("pdf_to_epub.cli.run_split", fake_run)
    result = runner.invoke(
        app,
        [
            "convert",
            str(pdf),
            "--image-quality",
            "70",
            "--keep-original-images",
            "--keep-docx-images",
        ],
    )
    assert result.exit_code == 0
    assert captured == {
        "image_quality": 70,
        "keep_original_images": True,
        "use_pdf_images": False,
    }


def test_reflow_option_reaches_conversion(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    pdf = tmp_path / "in.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    captured: dict[str, object] = {}

    def fake_run(options, *, progress=None):  # type: ignore[no-untyped-def]
        captured["reflow_paragraphs"] = options.reflow_paragraphs
        captured["geometry_reflow"] = options.geometry_reflow
        return [_fake_report(options.input_pdf, tmp_path / "out.epub")]

    monkeypatch.setattr("pdf_to_epub.cli.run_split", fake_run)
    result = runner.invoke(app, ["convert", str(pdf), "--no-reflow"])
    assert result.exit_code == 0
    assert captured == {"reflow_paragraphs": False, "geometry_reflow": True}


def test_split_chapters_defaults_and_flags(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    pdf = tmp_path / "in.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    captured: list[int] = []
    captured_cover: list[bool] = []

    def fake_run(options, *, progress=None):  # type: ignore[no-untyped-def]
        captured.append(options.split_chapters)
        captured_cover.append(options.auto_cover)
        return [_fake_report(options.input_pdf, tmp_path / "out.epub")]

    monkeypatch.setattr("pdf_to_epub.cli.run_split", fake_run)

    assert runner.invoke(app, ["convert", str(pdf)]).exit_code == 0
    assert (
        runner.invoke(app, ["convert", str(pdf), "--split-chapters", "5"]).exit_code
        == 0
    )
    assert (
        runner.invoke(app, ["convert", str(pdf), "--no-split"]).exit_code == 0
    )

    assert captured == [100, 5, 0]
    assert captured_cover == [True, True, True]


def test_summary_shows_parts_and_aggregate(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    pdf = tmp_path / "in.pdf"
    pdf.write_bytes(b"%PDF-1.4")

    def fake_run(options, *, progress=None):  # type: ignore[no-untyped-def]
        first = _fake_report(options.input_pdf, tmp_path / "book.part01.epub")
        first.part_index = 1
        first.part_total = 2
        first.part_range = "chapters 1–100, pages 1–400"
        second = _fake_report(options.input_pdf, tmp_path / "book.part02.epub")
        second.part_index = 2
        second.part_total = 2
        second.part_range = "chapters 101–101, pages 401–420"
        return [first, second]

    monkeypatch.setattr("pdf_to_epub.cli.run_split", fake_run)
    result = runner.invoke(app, ["convert", str(pdf)])
    assert result.exit_code == 0
    summary = " ".join(result.stdout.split())
    assert "part 1/2" in summary
    assert "chapters 1–100, pages 1–400" in summary
    assert "part 2/2" in summary
    assert "2 parts · 4 chapters · 0 missing in each" in summary


def test_no_geometry_reflow_option_disables_geometry(
    tmp_path: Path, monkeypatch
) -> None:  # type: ignore[no-untyped-def]
    pdf = tmp_path / "in.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    captured: dict[str, object] = {}

    def fake_run(options, *, progress=None):  # type: ignore[no-untyped-def]
        captured["geometry_reflow"] = options.geometry_reflow
        captured["reflow_paragraphs"] = options.reflow_paragraphs
        return [_fake_report(options.input_pdf, tmp_path / "out.epub")]

    monkeypatch.setattr("pdf_to_epub.cli.run_split", fake_run)
    result = runner.invoke(
        app,
        ["convert", str(pdf), "--no-geometry-reflow", "--no-reflow"],
    )
    assert result.exit_code == 0
    assert captured == {"geometry_reflow": False, "reflow_paragraphs": False}


def test_keep_intermediate_option(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    pdf = tmp_path / "in.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    captured: dict[str, object] = {}

    def fake_run(options, *, progress=None):  # type: ignore[no-untyped-def]
        captured["keep"] = options.keep_intermediate
        return [_fake_report(options.input_pdf, tmp_path / "out.epub")]

    monkeypatch.setattr("pdf_to_epub.cli.run_split", fake_run)

    assert runner.invoke(app, ["convert", str(pdf)]).exit_code == 0
    assert captured["keep"] is False

    assert (
        runner.invoke(app, ["convert", str(pdf), "--keep-intermediate"]).exit_code == 0
    )
    assert captured["keep"] is True

    assert (
        runner.invoke(app, ["convert", str(pdf), "--clean-intermediate"]).exit_code == 0
    )
    assert captured["keep"] is False


def test_summary_reports_filtered_and_recovered_images(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    pdf = tmp_path / "in.pdf"
    pdf.write_bytes(b"%PDF-1.4")

    def fake_run(options, *, progress=None):  # type: ignore[no-untyped-def]
        report = _fake_report(options.input_pdf, tmp_path / "out.epub")
        report.images_filtered = 3
        report.images_recovered = 2
        return [report]

    monkeypatch.setattr("pdf_to_epub.cli.run_split", fake_run)
    result = runner.invoke(app, ["convert", str(pdf)])
    assert result.exit_code == 0
    summary = " ".join(result.stdout.split())
    assert "3 furniture images dropped" in summary
    assert "2 illustrations recovered" in summary


def test_summary_reports_geometry_reflow(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    pdf = tmp_path / "in.pdf"
    pdf.write_bytes(b"%PDF-1.4")

    def fake_run(options, *, progress=None):  # type: ignore[no-untyped-def]
        report = _fake_report(options.input_pdf, tmp_path / "out.epub")
        report.geometry_splits = 42
        return [report]

    monkeypatch.setattr("pdf_to_epub.cli.run_split", fake_run)
    result = runner.invoke(app, ["convert", str(pdf)])
    assert result.exit_code == 0
    assert "42 paragraphs rebuilt from PDF geometry" in " ".join(result.stdout.split())


def test_summary_reports_fallback_recovered(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    pdf = tmp_path / "in.pdf"
    pdf.write_bytes(b"%PDF-1.4")

    def fake_run(options, *, progress=None):  # type: ignore[no-untyped-def]
        report = _fake_report(options.input_pdf, tmp_path / "out.epub")
        report.fallback_recovered = 7
        return [report]

    monkeypatch.setattr("pdf_to_epub.cli.run_split", fake_run)
    result = runner.invoke(app, ["convert", str(pdf)])
    assert result.exit_code == 0
    summary = " ".join(result.stdout.split())
    assert "7 paragraphs recovered from reordered blocks" in summary


def test_chapter_validation_flags_reach_conversion(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    pdf = tmp_path / "in.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    captured: dict[str, object] = {}

    def fake_run(options, *, progress=None):  # type: ignore[no-untyped-def]
        captured["strict_chapters"] = options.strict_chapters
        captured["allow_ignored_pages"] = options.allow_ignored_pages
        return [_fake_report(options.input_pdf, tmp_path / "out.epub")]

    monkeypatch.setattr("pdf_to_epub.cli.run_split", fake_run)
    result = runner.invoke(
        app,
        [
            "convert",
            str(pdf),
            "--strict-chapters",
            "--allow-ignored-pages",
        ],
    )
    assert result.exit_code == 0
    assert captured == {
        "strict_chapters": True,
        "allow_ignored_pages": True,
    }


def test_exit_code_7_for_chapter_validation(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    pdf = tmp_path / "in.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    monkeypatch.setattr(
        "pdf_to_epub.cli.run_split",
        _raising(ChapterValidationError("chapter validation failed")),
    )

    result = runner.invoke(app, ["convert", str(pdf), "--strict-chapters"])

    assert result.exit_code == 7


def test_summary_reports_chapter_validation(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    pdf = tmp_path / "in.pdf"
    pdf.write_bytes(b"%PDF-1.4")

    def fake_run(options, *, progress=None):  # type: ignore[no-untyped-def]
        report = _fake_report(options.input_pdf, tmp_path / "out.epub")
        report.validation_errors = 2
        report.validation_warnings = 3
        report.missing_chapters = ["Capítulo 2", "Capítulo 3"]
        report.stub_chapters = ["Capítulo 5"]
        return [report]

    monkeypatch.setattr("pdf_to_epub.cli.run_split", fake_run)
    result = runner.invoke(app, ["convert", str(pdf)])
    assert result.exit_code == 0
    summary = " ".join(result.stdout.split())
    assert "3 validation warnings" in summary
    assert "2 validation errors" in summary
    assert "Capítulo 2, Capítulo 3, Capítulo 5" in summary


def test_summary_reports_renamed_duplicates(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    pdf = tmp_path / "in.pdf"
    pdf.write_bytes(b"%PDF-1.4")

    def fake_run(options, *, progress=None):  # type: ignore[no-untyped-def]
        report = _fake_report(options.input_pdf, tmp_path / "out.epub")
        report.renamed_duplicates = 4
        return [report]

    monkeypatch.setattr("pdf_to_epub.cli.run_split", fake_run)
    result = runner.invoke(app, ["convert", str(pdf)])
    assert result.exit_code == 0
    assert "4 duplicate titles disambiguated" in " ".join(result.stdout.split())


def test_warns_about_ignored_pages(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    pdf = tmp_path / "in.pdf"
    pdf.write_bytes(b"%PDF-1.4")

    def fake_run(options, *, progress=None):  # type: ignore[no-untyped-def]
        report = _fake_report(options.input_pdf, tmp_path / "out.epub")
        report.ignored_pages = [4]
        return [report]

    monkeypatch.setattr("pdf_to_epub.cli.run_split", fake_run)
    result = runner.invoke(app, ["convert", str(pdf)])
    assert result.exit_code == 0
    assert "ignored pages 4" in result.stdout


def test_exit_codes_for_stage_errors(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    pdf = tmp_path / "in.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    for error, expected in (
        (PdfStageError("pdf"), 3),
        (DocxStageError("docx"), 4),
        (EpubStageError("epub"), 5),
    ):
        monkeypatch.setattr("pdf_to_epub.cli.run_split", _raising(error))
        result = runner.invoke(app, ["convert", str(pdf)])
        assert result.exit_code == expected
