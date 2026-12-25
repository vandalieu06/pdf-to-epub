"""Pure helpers for the Flet desktop app (no Flet imports, easy to test)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pdf_to_epub.core.config import ConversionOptions
from pdf_to_epub.core.models import ConversionReport

SplitMode = Literal["auto", "book", "webnovel"]
SPLIT_MODES: tuple[SplitMode, ...] = ("auto", "book", "webnovel")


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
