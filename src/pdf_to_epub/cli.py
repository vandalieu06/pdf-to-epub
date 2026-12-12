"""Typer command-line interface for pdf-to-epub."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from . import __version__
from .core.config import ConversionOptions
from .core.corpus import measure_corpus
from .core.errors import (
    ChapterValidationError,
    DocxStageError,
    EpubStageError,
    PdfStageError,
    PipelineError,
    ValidationError,
)
from .core.metrics import diff_metrics
from .core.models import ConversionReport
from .core.pipeline import run_split

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Convert light-novel PDFs to EPUB via an editable DOCX intermediate format.",
)
console = Console()
err_console = Console(stderr=True)

_EXIT_CODES: dict[type[PipelineError], int] = {
    ValidationError: 1,
    PdfStageError: 3,
    DocxStageError: 4,
    EpubStageError: 5,
    ChapterValidationError: 7,
}


def _parse_margin(value: str | None, option: str) -> float | None:
    if value is None:
        return None
    text = value.strip().lower()
    if text == "auto":
        return None
    try:
        margin = float(text)
    except ValueError as exc:
        raise typer.BadParameter(f"{option} must be a number or 'auto'") from exc
    if not 0.0 <= margin < 1.0:
        raise typer.BadParameter(f"{option} must be in [0, 1)")
    return margin


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"pdf-to-epub {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: bool = typer.Option(
        False,
        "--version",
        callback=_version_callback,
        is_eager=True,
        help="Show the version and exit.",
    ),
) -> None:
    """pdf-to-epub command-line interface."""


def _print_report(
    report: ConversionReport, *, keep_intermediate: bool, final: bool
) -> None:
    if report.part_total > 1:
        console.print(
            f"[green]✓[/green] part {report.part_index}/{report.part_total} "
            f"{report.output_epub}"
        )
        console.print(
            f"[dim]part {report.part_index}/{report.part_total} "
            f"({report.part_range})[/dim]"
        )
    else:
        console.print(f"[green]✓[/green] {report.output_epub}")
    parts = [
        f"{report.chapters} chapters",
        f"mode {report.split_mode}",
        f"{report.images_embedded} images",
        f"{report.header_footer_removals} header/footer lines removed",
    ]
    if report.renamed_duplicates:
        parts.append(
            f"{report.renamed_duplicates} duplicate titles disambiguated"
        )
    if report.repaired_tables:
        parts.append(f"{report.repaired_tables} false-positive tables repaired")
    if report.formatted_toc_entries:
        parts.append(f"{report.formatted_toc_entries} TOC entries formatted")
    if report.header_footer_images:
        parts.append(f"{report.header_footer_images} margin images removed")
    if report.images_filtered:
        parts.append(f"{report.images_filtered} furniture images dropped")
    if report.images_recovered:
        parts.append(f"{report.images_recovered} illustrations recovered")
    if report.split_paragraphs or report.merged_paragraphs:
        parts.append(
            f"{report.split_paragraphs} paragraphs split, "
            f"{report.merged_paragraphs} merged"
        )
    if report.geometry_splits:
        parts.append(
            f"{report.geometry_splits} paragraphs rebuilt from PDF geometry"
        )
    if report.fallback_recovered:
        parts.append(
            f"{report.fallback_recovered} paragraphs recovered from reordered blocks"
        )
    if report.validation_warnings:
        parts.append(f"{report.validation_warnings} validation warnings")
    if report.validation_errors:
        parts.append(f"{report.validation_errors} validation errors")
    parts.append(f"{report.elapsed_s:.1f}s")
    console.print(" · ".join(parts))

    if report.validation_errors:
        affected = list(
            dict.fromkeys(
                [
                    *report.missing_chapters,
                    *report.stub_chapters,
                    *report.chapter_number_gaps,
                ]
            )
        )
        if affected:
            console.print(
                "[yellow]chapter validation:[/yellow] "
                + ", ".join(affected[:5])
            )

    if report.ignored_pages:
        pages = ", ".join(str(page) for page in report.ignored_pages)
        console.print(f"[yellow]warning:[/yellow] pdf2docx ignored pages {pages}")

    if keep_intermediate:
        for path in (report.clean_pdf_path, report.docx_path):
            if path is not None and path.exists():
                console.print(f"[dim]kept: {path}[/dim]")
    elif final:
        console.print(
            "[dim]intermediates removed (use --keep-intermediate to keep them)[/dim]"
        )


@app.command()
def convert(
    input_pdf: Path = typer.Argument(..., help="Input PDF file."),
    output: Path | None = typer.Option(
        None, "-o", "--output", help="Output EPUB path (default: input with .epub)."
    ),
    workdir: Path | None = typer.Option(
        None, "--workdir", help="Directory for intermediate files (default: input's dir)."
    ),
    force: bool = typer.Option(False, "--force", help="Overwrite an existing output."),
    keep_intermediate: bool = typer.Option(
        False,
        "--keep-intermediate/--clean-intermediate",
        help="Keep the .clean.pdf and .docx intermediates (default: remove on success).",
    ),
    no_clean: bool = typer.Option(
        False, "--no-clean", help="Disable header/footer removal."
    ),
    keep_tables: bool = typer.Option(
        False, "--keep-tables", help="Do not repair false-positive one-row tables."
    ),
    no_reflow: bool = typer.Option(
        False, "--no-reflow", help="Do not split/merge paragraphs."
    ),
    no_geometry_reflow: bool = typer.Option(
        False,
        "--no-geometry-reflow",
        help="Do not rebuild paragraphs from the PDF line geometry.",
    ),
    no_format_toc: bool = typer.Option(
        False, "--no-format-toc", help="Do not split the original TOC into lines."
    ),
    strict_chapters: bool = typer.Option(
        False,
        "--strict-chapters",
        help="Fail with exit code 7 on chapter validation errors.",
    ),
    allow_ignored_pages: bool = typer.Option(
        False,
        "--allow-ignored-pages",
        help="Treat pdf2docx ignored pages as a warning instead of an error.",
    ),
    split_chapters: int = typer.Option(
        100,
        "--split-chapters",
        min=0,
        help="Maximum chapters per EPUB (0 = one output).",
    ),
    no_split: bool = typer.Option(
        False, "--no-split", help="Write a single EPUB (same as --split-chapters 0)."
    ),
    split_mode: str = typer.Option(
        "auto",
        "--split-mode",
        help="Chapter strategy: auto, book (light novel) or webnovel.",
    ),
    header_margin: str | None = typer.Option(
        None, "--header-margin", help="Top margin band as a fraction, or 'auto'."
    ),
    footer_margin: str | None = typer.Option(
        None, "--footer-margin", help="Bottom margin band as a fraction, or 'auto'."
    ),
    min_header_ratio: float = typer.Option(
        0.5, "--min-header-ratio", help="Fraction of pages a repeated line must appear on."
    ),
    title: str | None = typer.Option(None, "--title", help="Override the EPUB title."),
    author: str | None = typer.Option(None, "--author", help="Override the EPUB author."),
    language: str = typer.Option("es", "--language", help="EPUB language code."),
    identifier: str | None = typer.Option(
        None, "--identifier", help="Override the EPUB identifier."
    ),
    cover: Path | None = typer.Option(None, "--cover", help="Image file to use as cover."),
    keep_all_images: bool = typer.Option(
        False, "--keep-all-images", help="Do not filter small/decorative images."
    ),
    min_image_px: int = typer.Option(
        24, "--min-image-px", help="Minimum image side to keep (pixels)."
    ),
    image_quality: int = typer.Option(
        85, "--image-quality", help="JPEG quality for opaque images (1-100)."
    ),
    keep_original_images: bool = typer.Option(
        False, "--keep-original-images", help="Do not re-encode images (keep originals)."
    ),
    keep_docx_images: bool = typer.Option(
        False, "--keep-docx-images", help="Do not use the original PDF images."
    ),
    quiet: bool = typer.Option(False, "--quiet", "-q", help="Only print errors."),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Debug logging."),
) -> None:
    """Convert INPUT_PDF to EPUB."""
    logging.basicConfig(level=logging.DEBUG if verbose else logging.WARNING)
    if split_mode not in ("auto", "book", "webnovel"):
        raise typer.BadParameter("--split-mode must be auto, book or webnovel")

    options = ConversionOptions(
        input_pdf=input_pdf,
        output_epub=output,
        workdir=workdir,
        force=force,
        keep_intermediate=keep_intermediate,
        clean_headers_footers=not no_clean,
        keep_tables=keep_tables,
        reflow_paragraphs=not no_reflow,
        geometry_reflow=not no_geometry_reflow,
        format_toc=not no_format_toc,
        strict_chapters=strict_chapters,
        allow_ignored_pages=allow_ignored_pages,
        split_chapters=0 if no_split else split_chapters,
        split_mode=split_mode,
        header_margin=_parse_margin(header_margin, "--header-margin"),
        footer_margin=_parse_margin(footer_margin, "--footer-margin"),
        min_header_ratio=min_header_ratio,
        title=title,
        author=author,
        language=language,
        identifier=identifier,
        cover=cover,
        keep_all_images=keep_all_images,
        min_image_px=min_image_px,
        image_quality=image_quality,
        keep_original_images=keep_original_images,
        use_pdf_images=not keep_docx_images,
        verbose=verbose,
        quiet=quiet,
    )

    def progress(message: str) -> None:
        if not quiet:
            console.print(f"[dim]… {message}[/dim]")

    try:
        reports = run_split(options, progress=progress)
    except PipelineError as exc:
        err_console.print(f"[red]error:[/red] {exc}")
        raise typer.Exit(_EXIT_CODES.get(type(exc), 1)) from exc
    except OSError as exc:
        err_console.print(f"[red]error:[/red] {exc}")
        raise typer.Exit(6) from exc

    if quiet:
        return

    for index, report in enumerate(reports):
        _print_report(
            report,
            keep_intermediate=options.keep_intermediate,
            final=index == len(reports) - 1,
        )

    if len(reports) > 1:
        total_chapters = sum(report.chapters for report in reports)
        missing = sum(len(report.missing_chapters) for report in reports)
        missing_text = "0 missing in each" if missing == 0 else f"{missing} missing"
        console.print(
            f"[green]{len(reports)} parts[/green] · {total_chapters} chapters · "
            f"{missing_text}"
        )


@app.command()
def corpus(
    pdf_dir: Path = typer.Argument(..., help="Directory with the source PDFs."),
    epub_dir: Path = typer.Option(
        ..., "--epub-dir", help="Directory with the generated EPUBs."
    ),
    json_out: Path = typer.Option(
        ..., "--json", help="Path of the deterministic JSON report to write."
    ),
    baseline: Path | None = typer.Option(
        None, "--baseline", help="Compare the report against this JSON baseline."
    ),
    quiet: bool = typer.Option(False, "--quiet", "-q", help="Only print errors and diffs."),
) -> None:
    """Measure a corpus of PDFs and EPUBs and write deterministic JSON."""
    for directory in (pdf_dir, epub_dir):
        if not directory.is_dir():
            err_console.print(f"[red]error:[/red] not a directory: {directory}")
            raise typer.Exit(1)

    report = measure_corpus(pdf_dir, epub_dir)
    payload = report.to_dict()
    json_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    if not quiet:
        table = Table(title=f"Corpus — {len(report.books)} pairs")
        table.add_column("Book")
        table.add_column("Spine/Nav", justify="right")
        table.add_column("Dup nav/h1", justify="right")
        table.add_column("Images", justify="right")
        table.add_column("Tables", justify="right")
        table.add_column("Paragraphs", justify="right")
        for name, book in sorted(report.books.items()):
            metrics = book.epub_metrics
            table.add_row(
                name,
                f"{metrics.spine}/{metrics.nav}",
                f"{metrics.duplicate_nav}/{metrics.duplicate_h1}",
                str(metrics.images),
                str(metrics.tables),
                f"{metrics.paragraphs} ({metrics.long_paragraphs} long)",
            )
        console.print(table)
        if report.missing:
            console.print(
                f"[yellow]missing EPUBs ({len(report.missing)}):[/yellow] "
                + ", ".join(report.missing)
            )
        if report.extra:
            console.print(
                f"[yellow]EPUBs without PDF ({len(report.extra)}):[/yellow] "
                + ", ".join(report.extra)
            )
        console.print(f"[green]wrote[/green] {json_out}")

    if baseline is not None:
        if not baseline.exists():
            err_console.print(f"[red]error:[/red] baseline not found: {baseline}")
            raise typer.Exit(1)
        base = json.loads(baseline.read_text(encoding="utf-8"))
        diffs = diff_metrics(base, payload)
        if diffs:
            for line in diffs[:20]:
                console.print(f"[red]{line}[/red]")
            if len(diffs) > 20:
                console.print(f"[red]… {len(diffs) - 20} more differences[/red]")
            raise typer.Exit(1)


if __name__ == "__main__":  # pragma: no cover
    app()
