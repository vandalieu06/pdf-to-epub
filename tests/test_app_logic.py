from __future__ import annotations

from pathlib import Path

from app_logic import (
    UiSettings,
    build_options,
    format_elapsed,
    job_outputs,
    job_summary,
    parse_int,
)

from pdf_to_epub.core.models import ConversionReport


def _report(
    *,
    output_epub: Path | None,
    chapters: int = 0,
    images: int = 0,
    errors: int = 0,
    warnings: int = 0,
    elapsed: float = 1.0,
) -> ConversionReport:
    return ConversionReport(
        input_pdf=Path("libro.pdf"),
        output_epub=output_epub,
        chapters=chapters,
        images_embedded=images,
        validation_errors=errors,
        validation_warnings=warnings,
        elapsed_s=elapsed,
    )


def test_build_options_maps_ui_settings(tmp_path: Path) -> None:
    pdf = tmp_path / "Mi Libro.pdf"
    out = tmp_path / "out"
    work = tmp_path / "work"
    settings = UiSettings(
        split_mode="book",
        split_chapters=0,
        image_quality=70,
        auto_cover=False,
        strict_chapters=True,
    )

    options = build_options(pdf, out, work, settings)

    assert options.input_pdf == pdf
    assert options.output_epub == out / "Mi Libro.epub"
    assert options.workdir == work
    assert options.force is True
    assert options.split_mode == "book"
    assert options.split_chapters == 0
    assert options.image_quality == 70
    assert options.auto_cover is False
    assert options.strict_chapters is True


def test_build_options_defaults(tmp_path: Path) -> None:
    options = build_options(tmp_path / "a.pdf", tmp_path / "out", tmp_path / "w", UiSettings())

    assert options.split_mode == "auto"
    assert options.split_chapters == 100
    assert options.image_quality == 85
    assert options.auto_cover is True
    assert options.strict_chapters is False


def test_job_outputs_keeps_order_and_skips_empty(tmp_path: Path) -> None:
    first = tmp_path / "libro.part01.epub"
    second = tmp_path / "libro.part02.epub"
    reports = [
        _report(output_epub=first),
        _report(output_epub=None),
        _report(output_epub=second),
    ]

    assert job_outputs(reports) == [first, second]
    assert job_outputs([]) == []


def test_job_summary_single_and_multipart() -> None:
    single = job_summary([_report(output_epub=Path("a.epub"), chapters=12, images=3, elapsed=5.2)])
    assert single == "12 capítulos · 3 imágenes · 5.2 s"

    multi = job_summary(
        [
            _report(output_epub=Path("a.part01.epub"), chapters=100, images=2, elapsed=12.0),
            _report(
                output_epub=Path("a.part02.epub"),
                chapters=1,
                images=0,
                errors=1,
                warnings=2,
                elapsed=3.0,
            ),
        ]
    )
    assert multi == (
        "2 partes · 101 capítulos · 2 imágenes · "
        "1 error de validación · 2 avisos de validación · 15 s"
    )
    assert job_summary([]) == "Sin resultados"


def test_format_elapsed() -> None:
    assert format_elapsed(0) == "0.1 s"
    assert format_elapsed(4.24) == "4.2 s"
    assert format_elapsed(9.99) == "10.0 s"
    assert format_elapsed(10.0) == "10 s"
    assert format_elapsed(123.4) == "123 s"


def test_parse_int_falls_back_on_invalid_or_out_of_range() -> None:
    assert parse_int("100", 50, minimum=0) == 100
    assert parse_int(" 7 ", 50, minimum=0, maximum=100) == 7
    assert parse_int("", 50, minimum=0) == 50
    assert parse_int("abc", 50, minimum=0) == 50
    assert parse_int("-1", 50, minimum=0) == 50
    assert parse_int("101", 50, minimum=0, maximum=100) == 50
    assert parse_int("0", 50, minimum=0) == 0
    assert parse_int(None, 50, minimum=0) == 50
