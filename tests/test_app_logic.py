from __future__ import annotations

import json
from pathlib import Path

import pytest
from app_logic import (
    HISTORY_LIMIT,
    AppSettings,
    HistoryEntry,
    UiSettings,
    add_history_entry,
    auto_parallel_jobs,
    build_options,
    default_history_path,
    default_settings_path,
    detect_memory_bytes,
    format_elapsed,
    format_history_count,
    format_history_date,
    is_terminal_outcome,
    job_outputs,
    job_summary,
    load_app_settings,
    load_history,
    options_summary,
    parse_int,
    queue_progress,
    resolve_parallel_jobs,
    save_app_settings,
    save_history,
    with_single_epub,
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


def test_with_single_epub_false_keeps_global_split() -> None:
    settings = UiSettings(
        split_mode="book",
        split_chapters=100,
        image_quality=70,
        auto_cover=False,
        strict_chapters=True,
    )

    assert with_single_epub(settings, False) == settings


def test_with_single_epub_true_forces_split_zero_and_preserves_rest() -> None:
    settings = UiSettings(
        split_mode="book",
        split_chapters=100,
        image_quality=72,
        auto_cover=False,
        strict_chapters=True,
    )

    result = with_single_epub(settings, True)

    assert result.split_chapters == 0
    assert result.split_mode == "book"
    assert result.image_quality == 72
    assert result.auto_cover is False
    assert result.strict_chapters is True
    assert settings.split_chapters == 100


def test_with_single_epub_with_global_zero() -> None:
    settings = UiSettings(split_chapters=0)

    assert with_single_epub(settings, False).split_chapters == 0
    assert with_single_epub(settings, True).split_chapters == 0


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


def _entry(
    pdf_name: str = "Libro.pdf",
    *,
    outputs: tuple[str, ...] = ("/tmp/Libro.epub",),
    completed_at: str = "2026-12-27T10:30:00-03:00",
    summary: str = "12 capítulos · 3 imágenes · 5.2 s",
) -> HistoryEntry:
    return HistoryEntry(
        pdf_name=pdf_name,
        pdf_path=f"/tmp/{pdf_name}",
        outputs=outputs,
        completed_at=completed_at,
        summary=summary,
    )


def test_history_entry_roundtrip_and_validation() -> None:
    entry = _entry(
        outputs=("/tmp/Libro.part01.epub", "/tmp/Libro.part02.epub"),
        summary="2 partes · 101 capítulos · 2 imágenes · 15 s",
    )

    assert HistoryEntry.from_dict(entry.to_dict()) == entry
    assert HistoryEntry.from_dict(entry.to_dict() | {"extra": 1}) == entry

    assert HistoryEntry.from_dict(None) is None
    assert HistoryEntry.from_dict([]) is None
    assert HistoryEntry.from_dict({}) is None
    assert HistoryEntry.from_dict({"pdf_name": "x"}) is None
    assert HistoryEntry.from_dict(entry.to_dict() | {"pdf_name": 1}) is None
    assert HistoryEntry.from_dict(entry.to_dict() | {"outputs": "no-lista"}) is None
    assert HistoryEntry.from_dict(entry.to_dict() | {"outputs": [1, 2]}) is None
    assert HistoryEntry.from_dict(entry.to_dict() | {"summary": None}) is None


def test_load_history_missing_corrupt_or_invalid(tmp_path: Path) -> None:
    path = tmp_path / "history.json"

    assert load_history(path) == []

    path.write_text("{not json", encoding="utf-8")
    assert load_history(path) == []

    path.write_text('{"entries": []}', encoding="utf-8")
    assert load_history(path) == []

    first = _entry("Uno.pdf")
    second = _entry("Dos.pdf", completed_at="2026-12-27T11:00:00-03:00")
    raw = [
        first.to_dict(),
        {"pdf_name": "roto"},
        "no-es-un-dict",
        second.to_dict(),
    ]
    path.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    assert load_history(path) == [first, second]


def test_save_history_creates_dirs_roundtrips_and_is_atomic(tmp_path: Path) -> None:
    path = tmp_path / "EPUB-chan" / "history.json"
    first = _entry("Imouto ga Onna Kishi Gakuen LN volumen 02.pdf")
    second = _entry("Libro con acentos: ¿sí?.pdf", outputs=("/tmp/¿sí?.part01.epub",))

    save_history(path, [first, second])

    assert load_history(path) == [first, second]
    assert [item.name for item in path.parent.iterdir()] == ["history.json"]
    text = path.read_text(encoding="utf-8")
    assert "capítulos" in text
    assert "¿sí?" in text
    assert text.endswith("\n")


def test_save_history_caps_entries_and_ignores_io_errors(tmp_path: Path) -> None:
    path = tmp_path / "history.json"
    entries = [_entry(f"Libro {index}.pdf") for index in range(HISTORY_LIMIT + 5)]

    save_history(path, entries)
    loaded = load_history(path)
    assert len(loaded) == HISTORY_LIMIT
    assert loaded[0] == entries[0]
    assert loaded[-1] == entries[HISTORY_LIMIT - 1]

    directory = tmp_path / "as-directory"
    directory.mkdir()
    save_history(directory, [entries[0]])
    assert sorted(item.name for item in tmp_path.iterdir()) == [
        "as-directory",
        "history.json",
    ]


def test_add_history_entry_inserts_first_without_mutating() -> None:
    original = [_entry("A.pdf"), _entry("B.pdf")]
    newest = _entry("C.pdf")

    result = add_history_entry(original, newest)

    assert result == [newest, *original]
    assert original == [_entry("A.pdf"), _entry("B.pdf")]
    assert add_history_entry(original, newest, limit=2) == [newest, original[0]]
    assert add_history_entry(original, newest, limit=0) == []


def test_default_history_path_is_in_macos_application_support() -> None:
    path = default_history_path()

    assert path.is_absolute()
    assert path.parts[-4:] == ("Library", "Application Support", "EPUB-chan", "history.json")


def test_format_history_date() -> None:
    from datetime import date

    today = date(2026, 12, 29)
    assert format_history_date("2026-12-29T14:32:00", today=today) == "Hoy · 14:32"
    assert format_history_date("2026-12-28T21:08:00", today=today) == "Ayer · 21:08"
    assert format_history_date("2026-12-27T10:30:00", today=today) == "27 dic · 10:30"
    assert format_history_date("sin-fecha", today=today) == "sin-fecha"
    assert format_history_date("2026-12-27", today=today) == "27 dic · 00:00"


def test_auto_parallel_jobs_uses_cpu_and_memory_thresholds() -> None:
    assert auto_parallel_jobs(2, 16 * 1024**3) == 1
    assert auto_parallel_jobs(8, 4 * 1024**3) == 1
    assert auto_parallel_jobs(4, 8 * 1024**3) == 2
    assert auto_parallel_jobs(10, 24 * 1024**3) == 2
    assert auto_parallel_jobs(11, 64 * 1024**3) == 2
    assert auto_parallel_jobs(12, 32 * 1024**3) == 3
    assert auto_parallel_jobs(16, 64 * 1024**3) == 3
    assert auto_parallel_jobs(1, 0) == 1


def test_resolve_parallel_jobs_accepts_explicit_values_and_auto() -> None:
    assert resolve_parallel_jobs("auto", cpu_count=10, memory_bytes=24 * 1024**3) == 2
    assert resolve_parallel_jobs("1", cpu_count=16, memory_bytes=64 * 1024**3) == 1
    assert resolve_parallel_jobs("2", cpu_count=2, memory_bytes=4 * 1024**3) == 2
    assert resolve_parallel_jobs("3", cpu_count=4, memory_bytes=8 * 1024**3) == 3
    assert resolve_parallel_jobs("4", cpu_count=10, memory_bytes=24 * 1024**3) == 2
    assert resolve_parallel_jobs(None, cpu_count=10, memory_bytes=24 * 1024**3) == 2


def test_detect_memory_bytes_positive() -> None:
    assert detect_memory_bytes() > 0


def test_queue_progress_counts_terminal_outcomes() -> None:
    assert queue_progress([]) == "0/0"
    assert queue_progress(["queued", "running"]) == "0/2"
    assert queue_progress(["done", "running", "queued"]) == "1/3"
    assert queue_progress(["done", "error", "done"]) == "3/3"


def test_is_terminal_outcome() -> None:
    assert is_terminal_outcome("done") is True
    assert is_terminal_outcome("error") is True
    assert is_terminal_outcome("cancelled") is True
    assert is_terminal_outcome("queued") is False
    assert is_terminal_outcome("running") is False


def test_queue_progress_counts_cancelled_as_terminal() -> None:
    assert queue_progress(["done", "cancelled", "queued"]) == "2/3"
    assert queue_progress(["cancelled", "cancelled"]) == "2/2"


def test_default_settings_path_uses_application_support() -> None:
    path = default_settings_path()
    assert path.parts[-4:] == (
        "Library",
        "Application Support",
        "EPUB-chan",
        "settings.json",
    )


def test_load_app_settings_defaults_on_missing_or_invalid(tmp_path: Path) -> None:
    missing = tmp_path / "settings.json"
    assert load_app_settings(missing) == AppSettings(theme="system")

    corrupt = tmp_path / "corrupt.json"
    corrupt.write_text("{not json", encoding="utf-8")
    assert load_app_settings(corrupt) == AppSettings(theme="system")

    wrong_type = tmp_path / "list.json"
    wrong_type.write_text("[]", encoding="utf-8")
    assert load_app_settings(wrong_type) == AppSettings(theme="system")

    invalid = tmp_path / "invalid.json"
    invalid.write_text('{"theme": "sepia"}', encoding="utf-8")
    assert load_app_settings(invalid) == AppSettings(theme="system")


@pytest.mark.parametrize("theme", ["system", "light", "dark"])
def test_save_and_load_app_settings_roundtrip(tmp_path: Path, theme: str) -> None:
    path = tmp_path / "EPUB-chan" / "settings.json"
    save_app_settings(path, AppSettings(theme=theme))
    assert load_app_settings(path) == AppSettings(theme=theme)
    assert [entry.name for entry in path.parent.iterdir()] == ["settings.json"]


def test_save_app_settings_ignores_io_errors(tmp_path: Path) -> None:
    blocker = tmp_path / "not-a-dir"
    blocker.write_text("x", encoding="utf-8")
    save_app_settings(blocker / "settings.json", AppSettings(theme="dark"))

def test_options_summary() -> None:
    assert options_summary("auto", 100, 85) == "Automático · 100 capítulos · Calidad 85"
    assert options_summary("book", 0, 70) == "Libro · 0 capítulos · Calidad 70"
    assert options_summary("webnovel", 1, 100) == "Web novel · 1 capítulo · Calidad 100"
    assert options_summary("unknown", 10, 80) == "Automático · 10 capítulos · Calidad 80"
    assert options_summary(None, 2, 50) == "Automático · 2 capítulos · Calidad 50"


def test_format_history_count() -> None:
    assert format_history_count(0) == "0 conversiones guardadas"
    assert format_history_count(1) == "1 conversión guardada"
    assert format_history_count(7) == "7 conversiones guardadas"
    assert format_history_count(-3) == "0 conversiones guardadas"
