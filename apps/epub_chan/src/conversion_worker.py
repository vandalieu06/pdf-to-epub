"""Isolated process worker for EPUB-chan conversions (no Flet imports)."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from app_logic import UiSettings, build_options, job_outputs, job_summary

from pdf_to_epub.core.config import ConversionOptions
from pdf_to_epub.core.models import ConversionReport
from pdf_to_epub.core.pipeline import run_split


def build_job_payload(
    pdf: Path,
    output_dir: Path,
    workdir: Path,
    settings: UiSettings,
) -> dict[str, Any]:
    """Serializable description of one conversion for a worker process."""
    return {
        "pdf": str(pdf),
        "output_dir": str(output_dir),
        "workdir": str(workdir),
        "settings": {
            "split_mode": settings.split_mode,
            "split_chapters": settings.split_chapters,
            "image_quality": settings.image_quality,
            "auto_cover": settings.auto_cover,
            "strict_chapters": settings.strict_chapters,
        },
    }


def options_from_payload(payload: dict[str, Any]) -> ConversionOptions:
    """Rebuild the pipeline options from a job payload."""
    raw = payload["settings"]
    settings = UiSettings(
        split_mode=raw["split_mode"],
        split_chapters=int(raw["split_chapters"]),
        image_quality=int(raw["image_quality"]),
        auto_cover=bool(raw["auto_cover"]),
        strict_chapters=bool(raw["strict_chapters"]),
    )
    return build_options(
        Path(payload["pdf"]),
        Path(payload["output_dir"]),
        Path(payload["workdir"]),
        settings,
    )


def outcome_from_reports(reports: Sequence[ConversionReport]) -> dict[str, Any]:
    """Serializable result of a finished conversion."""
    return {
        "outputs": [str(path) for path in job_outputs(reports)],
        "summary": job_summary(reports),
    }


def run_job(payload: dict[str, Any], conn: Any) -> None:
    """Run one conversion and stream progress/result messages over `conn`."""
    try:
        options = options_from_payload(payload)

        def progress(message: str) -> None:
            try:
                conn.send(("progress", message))
            except (BrokenPipeError, OSError):
                pass

        reports = run_split(options, progress=progress)
        conn.send(("done", outcome_from_reports(reports)))
    except Exception as exc:  # noqa: BLE001 - reported to the UI row
        try:
            conn.send(("error", str(exc) or exc.__class__.__name__))
        except (BrokenPipeError, OSError):
            pass
    finally:
        try:
            conn.close()
        except OSError:
            pass
