from __future__ import annotations

from pathlib import Path

import conversion_worker
from app_logic import UiSettings

from pdf_to_epub.core.models import ConversionReport


class _FakeConn:
    def __init__(self) -> None:
        self.messages: list[tuple[str, object]] = []
        self.closed = False

    def send(self, message: tuple[str, object]) -> None:
        self.messages.append(message)

    def close(self) -> None:
        self.closed = True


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


def test_job_payload_roundtrip(tmp_path: Path) -> None:
    pdf = tmp_path / "Mi Libro.pdf"
    out = tmp_path / "out"
    work = tmp_path / "work"
    settings = UiSettings(
        split_mode="book",
        split_chapters=0,
        image_quality=72,
        auto_cover=False,
        strict_chapters=True,
    )

    payload = conversion_worker.build_job_payload(pdf, out, work, settings)
    assert payload["pdf"] == str(pdf)
    assert payload["output_dir"] == str(out)
    assert payload["workdir"] == str(work)
    assert set(payload["settings"]) == {
        "split_mode",
        "split_chapters",
        "image_quality",
        "auto_cover",
        "strict_chapters",
    }
    assert all(
        isinstance(value, (str, int, bool)) for value in payload["settings"].values()
    )

    options = conversion_worker.options_from_payload(payload)
    assert options.input_pdf == pdf
    assert options.output_epub == out / "Mi Libro.epub"
    assert options.workdir == work
    assert options.force is True
    assert options.split_mode == "book"
    assert options.split_chapters == 0
    assert options.image_quality == 72
    assert options.auto_cover is False
    assert options.strict_chapters is True


def test_outcome_from_reports() -> None:
    reports = [
        _report(output_epub=Path("/tmp/parte1.epub"), chapters=10, images=2, elapsed=30),
        _report(output_epub=Path("/tmp/parte2.epub"), chapters=5, images=1, elapsed=20),
    ]

    outcome = conversion_worker.outcome_from_reports(reports)

    assert outcome["outputs"] == ["/tmp/parte1.epub", "/tmp/parte2.epub"]
    assert outcome["summary"] == "2 partes · 15 capítulos · 3 imágenes · 50 s"


def test_outcome_from_reports_empty() -> None:
    outcome = conversion_worker.outcome_from_reports([])

    assert outcome == {"outputs": [], "summary": "Sin resultados"}


def test_run_job_streams_progress_and_done(tmp_path: Path, monkeypatch) -> None:
    report = _report(output_epub=tmp_path / "out.epub", chapters=3, images=1, elapsed=5)
    seen_options = []

    def fake_run_split(options, *, progress=None):
        seen_options.append(options)
        if progress:
            progress("Convirtiendo")
            progress("Limpiando")
        return [report]

    monkeypatch.setattr(conversion_worker, "run_split", fake_run_split)
    payload = conversion_worker.build_job_payload(
        tmp_path / "a.pdf", tmp_path / "out", tmp_path / "work", UiSettings()
    )
    conn = _FakeConn()

    conversion_worker.run_job(payload, conn)

    assert seen_options[0].input_pdf == tmp_path / "a.pdf"
    assert conn.messages[0] == ("progress", "Convirtiendo")
    assert conn.messages[1] == ("progress", "Limpiando")
    kind, outcome = conn.messages[2]
    assert kind == "done"
    assert outcome["outputs"] == [str(tmp_path / "out.epub")]
    assert "3 capítulos" in outcome["summary"]
    assert conn.closed is True


def test_run_job_reports_error_and_closes_connection(tmp_path: Path, monkeypatch) -> None:
    def failing_run_split(options, *, progress=None):
        if progress:
            progress("Antes de fallar")
        raise RuntimeError("pdf roto")

    monkeypatch.setattr(conversion_worker, "run_split", failing_run_split)
    payload = conversion_worker.build_job_payload(
        tmp_path / "a.pdf", tmp_path / "out", tmp_path / "work", UiSettings()
    )
    conn = _FakeConn()

    conversion_worker.run_job(payload, conn)

    assert conn.messages == [("progress", "Antes de fallar"), ("error", "pdf roto")]
    assert conn.closed is True
