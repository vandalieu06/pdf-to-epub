"""Pure helpers for the Flet desktop app (no Flet imports, easy to test)."""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pdf_to_epub.core.config import ConversionOptions
from pdf_to_epub.core.models import ConversionReport

SplitMode = Literal["auto", "book", "webnovel"]
SPLIT_MODES: tuple[SplitMode, ...] = ("auto", "book", "webnovel")
HISTORY_LIMIT = 200


@dataclass(frozen=True, slots=True)
class UiSettings:
    """The options exposed in the app UI."""

    split_mode: SplitMode = "auto"
    split_chapters: int = 100
    image_quality: int = 85
    auto_cover: bool = True
    strict_chapters: bool = False


def parse_int(
    text: str | int | None,
    default: int,
    *,
    minimum: int,
    maximum: int | None = None,
) -> int:
    """Parse an int field, falling back to `default` when invalid or out of range."""
    try:
        value = int(str(text).strip())
    except (TypeError, ValueError):
        return default
    if value < minimum:
        return default
    if maximum is not None and value > maximum:
        return default
    return value


def build_options(
    pdf: Path,
    output_dir: Path,
    workdir: Path,
    settings: UiSettings,
) -> ConversionOptions:
    """Translate the UI state into a `ConversionOptions` for `run_split`."""
    pdf = Path(pdf)
    output_dir = Path(output_dir)
    return ConversionOptions(
        input_pdf=pdf,
        output_epub=output_dir / f"{pdf.stem}.epub",
        workdir=Path(workdir),
        force=True,
        split_mode=settings.split_mode,
        split_chapters=settings.split_chapters,
        image_quality=settings.image_quality,
        auto_cover=settings.auto_cover,
        strict_chapters=settings.strict_chapters,
    )


def job_outputs(reports: Sequence[ConversionReport]) -> list[Path]:
    """EPUB files written by the conversion, in order."""
    return [Path(report.output_epub) for report in reports if report.output_epub is not None]


def job_summary(reports: Sequence[ConversionReport]) -> str:
    """Short human summary of the conversion result."""
    if not reports:
        return "Sin resultados"
    chapters = sum(report.chapters for report in reports)
    images = sum(report.images_embedded for report in reports)
    errors = sum(report.validation_errors for report in reports)
    warnings = sum(report.validation_warnings for report in reports)
    elapsed = sum(report.elapsed_s for report in reports)
    parts: list[str] = []
    if len(reports) > 1:
        parts.append(f"{len(reports)} partes")
    parts.append(f"{chapters} {'capítulo' if chapters == 1 else 'capítulos'}")
    parts.append(f"{images} {'imagen' if images == 1 else 'imágenes'}")
    if errors:
        parts.append(f"{errors} {'error' if errors == 1 else 'errores'} de validación")
    if warnings:
        parts.append(f"{warnings} {'aviso' if warnings == 1 else 'avisos'} de validación")
    parts.append(format_elapsed(elapsed))
    return " · ".join(parts)


def format_elapsed(seconds: float) -> str:
    """Format seconds like the CLI: one decimal under 10 s, whole seconds above."""
    value = max(0.1, float(seconds))
    return f"{value:.1f} s" if value < 10 else f"{value:.0f} s"


@dataclass(frozen=True, slots=True)
class HistoryEntry:
    """One completed conversion stored in the local history."""

    pdf_name: str
    pdf_path: str
    outputs: tuple[str, ...]
    completed_at: str
    summary: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "pdf_name": self.pdf_name,
            "pdf_path": self.pdf_path,
            "outputs": list(self.outputs),
            "completed_at": self.completed_at,
            "summary": self.summary,
        }

    @classmethod
    def from_dict(cls, raw: object) -> HistoryEntry | None:
        if not isinstance(raw, dict):
            return None
        pdf_name = raw.get("pdf_name")
        pdf_path = raw.get("pdf_path")
        outputs = raw.get("outputs")
        completed_at = raw.get("completed_at")
        summary = raw.get("summary")
        if not all(
            isinstance(value, str)
            for value in (pdf_name, pdf_path, completed_at, summary)
        ):
            return None
        if not isinstance(outputs, list) or not all(
            isinstance(value, str) for value in outputs
        ):
            return None
        return cls(
            pdf_name=pdf_name,
            pdf_path=pdf_path,
            outputs=tuple(outputs),
            completed_at=completed_at,
            summary=summary,
        )


def default_history_path() -> Path:
    """Local JSON file with completed conversions (macOS Application Support)."""
    return (
        Path.home()
        / "Library"
        / "Application Support"
        / "EPUB-chan"
        / "history.json"
    )


def load_history(path: Path) -> list[HistoryEntry]:
    """Read the history file; missing, corrupt or invalid data yields an empty list."""
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(raw, list):
        return []
    entries: list[HistoryEntry] = []
    for item in raw:
        entry = HistoryEntry.from_dict(item)
        if entry is not None:
            entries.append(entry)
    return entries


def save_history(path: Path, entries: Sequence[HistoryEntry]) -> None:
    """Write the newest `HISTORY_LIMIT` entries atomically; I/O errors are ignored."""
    path = Path(path)
    payload = [entry.to_dict() for entry in list(entries)[:HISTORY_LIMIT]]
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    tmp_name: str | None = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(
            prefix=f".{path.name}.",
            suffix=".tmp",
            dir=path.parent,
        )
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
        tmp_name = None
    except OSError:
        if tmp_name is not None:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass


def add_history_entry(
    entries: Sequence[HistoryEntry],
    entry: HistoryEntry,
    limit: int = HISTORY_LIMIT,
) -> list[HistoryEntry]:
    """Return a new list with `entry` first (newest first), capped at `limit`."""
    if limit <= 0:
        return []
    return [entry, *entries][:limit]


def format_history_date(completed_at: str) -> str:
    """Format an ISO 8601 timestamp as `YYYY-MM-DD HH:MM` for the history view."""
    if len(completed_at) >= 16 and completed_at[10] == "T":
        return f"{completed_at[:10]} {completed_at[11:16]}"
    return completed_at
