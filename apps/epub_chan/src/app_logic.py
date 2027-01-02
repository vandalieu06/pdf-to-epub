"""Pure helpers for the Flet desktop app (no Flet imports, easy to test)."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from theme_tokens import ThemePreference

from pdf_to_epub.core.config import ConversionOptions
from pdf_to_epub.core.models import ConversionReport

SplitMode = Literal["auto", "book", "webnovel"]
SPLIT_MODES: tuple[SplitMode, ...] = ("auto", "book", "webnovel")
HISTORY_LIMIT = 200
MAX_PARALLEL_JOBS = 3
GIB = 1024**3
TERMINAL_OUTCOMES = frozenset({"done", "error", "cancelled"})
THEME_PREFERENCES: tuple[ThemePreference, ...] = ("system", "light", "dark")

def is_terminal_outcome(outcome: str) -> bool:
    """Whether a job outcome is finished (success, error or cancelled)."""
    return outcome in TERMINAL_OUTCOMES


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


def with_single_epub(settings: UiSettings, single_epub: bool) -> UiSettings:
    """Apply a per-row override to force a single EPUB (no parts)."""
    if not single_epub:
        return settings
    return replace(settings, split_chapters=0)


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


@dataclass(frozen=True, slots=True)
class AppSettings:
    """Local preferences persisted outside the conversion history."""

    theme: ThemePreference = "system"

    def to_dict(self) -> dict[str, Any]:
        return {"theme": self.theme}


def default_settings_path() -> Path:
    """Local JSON file with app preferences (same folder as history.json)."""
    return (
        Path.home()
        / "Library"
        / "Application Support"
        / "EPUB-chan"
        / "settings.json"
    )


def _normalize_theme(value: object) -> ThemePreference:
    text = str(value or "").strip().lower()
    if text == "light":
        return "light"
    if text == "dark":
        return "dark"
    return "system"


def load_app_settings(path: Path) -> AppSettings:
    """Read app settings; missing, corrupt or invalid data falls back to defaults."""
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return AppSettings()
    if not isinstance(raw, dict):
        return AppSettings()
    return AppSettings(theme=_normalize_theme(raw.get("theme")))


def _write_json_atomic(path: Path, payload: object) -> None:
    path = Path(path)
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


def save_app_settings(path: Path, settings: AppSettings) -> None:
    """Persist app settings atomically; I/O errors are ignored."""
    _write_json_atomic(path, settings.to_dict())


def add_history_entry(
    entries: Sequence[HistoryEntry],
    entry: HistoryEntry,
    limit: int = HISTORY_LIMIT,
) -> list[HistoryEntry]:
    """Return a new list with `entry` first (newest first), capped at `limit`."""
    if limit <= 0:
        return []
    return [entry, *entries][:limit]


_MONTHS_ES = (
    "ene",
    "feb",
    "mar",
    "abr",
    "may",
    "jun",
    "jul",
    "ago",
    "sep",
    "oct",
    "nov",
    "dic",
)


def format_history_date(completed_at: str, *, today: date | None = None) -> str:
    """Format an ISO timestamp as `Hoy/Ayer/D MMM · HH:MM` for the history view."""
    try:
        parsed = datetime.fromisoformat(completed_at)
    except (TypeError, ValueError):
        return completed_at
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone()
    current = today if today is not None else datetime.now().astimezone().date()
    day = parsed.date()
    clock = f"{parsed.hour:02d}:{parsed.minute:02d}"
    if day == current:
        return f"Hoy · {clock}"
    if day == current - timedelta(days=1):
        return f"Ayer · {clock}"
    return f"{day.day} {_MONTHS_ES[day.month - 1]} · {clock}"


def detect_memory_bytes() -> int:
    """Total physical memory in bytes, or 0 when it cannot be detected."""
    try:
        pages = int(os.sysconf("SC_PHYS_PAGES"))
        page_size = int(os.sysconf("SC_PAGE_SIZE"))
        if pages > 0 and page_size > 0:
            return pages * page_size
    except (AttributeError, OSError, ValueError):
        pass
    try:
        raw = subprocess.check_output(
            ["sysctl", "-n", "hw.memsize"],
            text=True,
        ).strip()
        if raw.isdigit():
            return int(raw)
    except (OSError, subprocess.SubprocessError):
        pass
    return 0


def auto_parallel_jobs(
    cpu_count: int | None = None,
    memory_bytes: int | None = None,
) -> int:
    """Conservative default for concurrent conversions based on CPU and RAM."""
    cpu = cpu_count if cpu_count is not None else (os.cpu_count() or 1)
    memory = memory_bytes if memory_bytes is not None else detect_memory_bytes()
    if cpu < 4 or memory < 8 * GIB:
        return 1
    if cpu >= 12 and memory >= 32 * GIB:
        return 3
    return 2


def resolve_parallel_jobs(
    choice: str | None,
    *,
    cpu_count: int | None = None,
    memory_bytes: int | None = None,
) -> int:
    """Resolve the parallel selector: `auto`/invalid -> hardware heuristic, else 1..3."""
    value = str(choice or "").strip()
    if value in ("1", "2", "3"):
        return int(value)
    return auto_parallel_jobs(cpu_count=cpu_count, memory_bytes=memory_bytes)


def queue_progress(outcomes: Iterable[str]) -> str:
    """Compact completed/total counter for the visible queue."""
    values = list(outcomes)
    completed = sum(1 for outcome in values if is_terminal_outcome(outcome))
    return f"{completed}/{len(values)}"

_MODE_LABELS = {
    "auto": "Automático",
    "book": "Libro",
    "webnovel": "Web novel",
}


def options_summary(
    split_mode: str | None,
    split_chapters: int,
    image_quality: int,
) -> str:
    """Compact summary of the conversion options for the settings row."""
    mode = _MODE_LABELS.get(str(split_mode or "auto"), "Automático")
    chapters = int(split_chapters)
    chapter_word = "capítulo" if chapters == 1 else "capítulos"
    quality = int(image_quality)
    return f"{mode} · {chapters} {chapter_word} · Calidad {quality}"


def format_history_count(count: int) -> str:
    """Human count for the history row in settings."""
    value = max(0, int(count))
    if value == 1:
        return "1 conversión guardada"
    return f"{value} conversiones guardadas"

