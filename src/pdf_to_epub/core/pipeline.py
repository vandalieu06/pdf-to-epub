"""Orchestrate the pdf -> docx -> epub pipeline."""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Sequence
from pathlib import Path

from docx import Document

from .chunk import plan_chunks, slice_pdf
from .config import ConversionOptions
from .cover import CoverImage, external_cover, resolve_cover
from .docx.clean import clean_document
from .docx.convert import DocxConversionError, to_docx
from .docx.headings import count_heading_paragraphs, inject_missing_headings
from .docx.images import apply_pdf_images, extract_images, optimize_images
from .docx.recover import recover_full_page_images
from .epub.builder import build_epub
from .epub.split import resolve_split_mode, split_chapters
from .errors import (
    ChapterValidationError,
    DocxStageError,
    EpubStageError,
    PdfStageError,
    ValidationError,
)
from .image_filter import filter_assets
from .models import ConversionReport, PdfChapterStart
from .pdf.chapters import read_pdf_chapters
from .pdf.headers_footers import clean_pdf
from .pdf.images import PdfImage, extract_pdf_images
from .pdf.inspect import read_metadata
from .validate import ValidationReport, validate_chapters

ProgressCallback = Callable[[str], None]


def _validation_message(report: ValidationReport) -> str:
    """Aggregate the first validation errors for the strict exception."""
    parts = [
        f"{issue.kind}: {issue.title or issue.detail}"
        for issue in report.errors[:5]
    ]
    extra = len(report.errors) - len(parts)
    suffix = f" (+{extra} more)" if extra > 0 else ""
    return (
        f"chapter validation failed ({len(report.errors)} errors): "
        + "; ".join(parts)
        + suffix
    )


def _validate(options: ConversionOptions) -> None:
    pdf = options.input_pdf
    if not pdf.exists() or not pdf.is_file():
        raise ValidationError(f"input PDF not found: {pdf}")
    if pdf.suffix.lower() != ".pdf":
        raise ValidationError(f"input is not a PDF: {pdf}")
    output = options.resolved_output()
    if output.exists() and not options.force:
        raise ValidationError(f"output already exists: {output} (use --force to overwrite)")


def _cleanup(paths: list[Path | None]) -> None:
    for path in paths:
        if path is not None and path.exists():
            try:
                path.unlink()
            except OSError:
                pass


def _write_cover(cover: CoverImage | None, workdir: Path) -> Path | None:
    """Write the resolved cover next to the intermediates and return its path."""
    if cover is None:
        return None
    extension = Path(cover.file_name).suffix.lstrip(".") or "jpg"
    cover_path = workdir / f"cover.{extension}"
    try:
        cover_path.write_bytes(cover.data)
    except OSError:
        return None
    return cover_path


def run(
    options: ConversionOptions,
    *,
    progress: ProgressCallback | None = None,
    detected_chapters: Sequence[PdfChapterStart] | None = None,
) -> ConversionReport:
    """Run the full pipeline and return a conversion report.

    `detected_chapters` lets `run_split` reuse the outline it already read for a
    single-part conversion instead of scanning the PDF again.
    """
    start = time.monotonic()
    _validate(options)

    input_pdf = options.input_pdf
    workdir = options.resolved_workdir()
    try:
        workdir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ValidationError(f"cannot create workdir {workdir}: {exc}") from exc

    report = ConversionReport(input_pdf=input_pdf)

    # Stage 1: read metadata.
    try:
        metadata = read_metadata(input_pdf)
    except Exception as exc:  # noqa: BLE001
        raise PdfStageError(f"cannot read PDF metadata from {input_pdf}: {exc}") from exc

    report.title = options.title or metadata.title
    report.author = options.author or (metadata.authors[0] if metadata.authors else None)
    report.language = options.language or metadata.language

    # Stage 2: clean headers/footers in the PDF.
    clean_path = input_pdf
    if options.clean_headers_footers:
        try:
            clean_path, hf_report = clean_pdf(
                input_pdf,
                clean_path=workdir / (input_pdf.stem + ".clean.pdf"),
                header_margin=options.header_margin,
                footer_margin=options.footer_margin,
                min_ratio=options.min_header_ratio,
                progress=progress,
            )
        except Exception as exc:  # noqa: BLE001
            raise PdfStageError(f"failed to clean headers/footers: {exc}") from exc
        report.header_footer_removals = hf_report.removal_count
        if clean_path != input_pdf:
            report.clean_pdf_path = clean_path

    # Stage 3: PDF -> DOCX.
    docx_path = workdir / (input_pdf.stem + ".docx")
    try:
        conversion = to_docx(clean_path, docx_path, progress=progress)
    except DocxConversionError as exc:
        raise DocxStageError(str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise DocxStageError(f"failed to convert to DOCX: {exc}") from exc
    report.docx_path = docx_path
    report.ignored_pages = conversion.ignored_pages

    # Stage 4: clean DOCX, extract images, split chapters.
    try:
        clean_report = clean_document(
            docx_path,
            repair_tables=not options.keep_tables,
            format_toc=options.format_toc,
            reflow=options.reflow_paragraphs,
            pdf_path=clean_path,
            geometry_reflow=options.geometry_reflow,
            progress=progress,
        )
        document = Document(str(docx_path))
        heading_count = count_heading_paragraphs(document)
        detected = []
        if options.split_mode == "auto":
            if detected_chapters is not None:
                candidates = list(detected_chapters)
            else:
                outline = read_pdf_chapters(clean_path, allow_hidden=False)
                candidates = outline or read_pdf_chapters(clean_path, allow_hidden=True)
            minimum = 1 if options.part_of_split else 3
            detected = candidates if len(candidates) >= minimum else []
        split_mode = resolve_split_mode(
            options.split_mode, heading_count, len(detected)
        )
        report.split_mode = split_mode
        pdf_chapters = []
        if split_mode == "book":
            if detected:
                pdf_chapters = detected
            elif options.split_mode == "book":
                pdf_chapters = (
                    list(detected_chapters)
                    if detected_chapters is not None
                    else read_pdf_chapters(clean_path, allow_hidden=True)
                )
            if pdf_chapters:
                inject_missing_headings(
                    document, pdf_chapters, textual_headings=False
                )
                document.save(str(docx_path))
                document = Document(str(docx_path))
        report.pdf_chapters = len(pdf_chapters)
        extraction = extract_images(
            document,
            min_px=options.min_image_px,
            keep_all=options.keep_all_images,
        )
        banner_rel_ids: set[str] = set()
        pdf_images: list[PdfImage] = []
        if options.use_pdf_images:
            try:
                pdf_images = extract_pdf_images(clean_path)
            except Exception:  # noqa: BLE001 - best effort
                pdf_images = []
            if pdf_images:
                (
                    extraction.assets,
                    banner_rel_ids,
                    substituted,
                    dropped_references,
                ) = apply_pdf_images(
                    extraction.assets,
                    document,
                    pdf_images,
                    page_count=metadata.page_count,
                    min_image_px=options.min_image_px,
                )
                report.header_footer_images = dropped_references
                report.images_from_pdf = substituted
        # Drop page furniture (empty frames, strips) before the cover is chosen, so
        # any asset the cover could use is already a real illustration.
        kept_assets, filtered_assets = filter_assets(
            extraction.assets,
            page_count=metadata.page_count,
            keep_all=options.keep_all_images,
            pdf_pass=options.use_pdf_images,
        )
        extraction.assets = kept_assets
        report.images_filtered = len(filtered_assets)
        banner_rel_ids |= {
            asset.rel_id for asset in filtered_assets if asset.rel_id
        }
        # Recover full-page illustrations pdf2docx never emitted (Tales 03).
        if options.use_pdf_images and pdf_images:
            recovery = recover_full_page_images(
                document,
                extraction.assets,
                pdf_images,
                ignored_pages=conversion.ignored_pages,
            )
            extraction.assets.extend(recovery.assets)
            report.images_recovered = recovery.recovered
            report.images_recovery_skipped = recovery.skipped
            if recovery.assets:
                document.save(str(docx_path))
        if not options.keep_original_images:
            if progress:
                progress("Optimizing images")
            extraction.assets = optimize_images(
                extraction.assets, quality=options.image_quality
            )
        # The cover is decided before splitting so only the chosen asset leaves the body.
        cover = external_cover(options.cover)
        if cover is None and options.auto_cover:
            cover = resolve_cover(
                assets=extraction.assets,
                pdf_images=pdf_images,
                pdf_path=clean_path,
                allow_pdf_only=options.use_pdf_images,
            )
        cover_rel_ids = (
            {cover.source_rel_id}
            if cover is not None and cover.source_rel_id
            else set()
        )
        fallback_title = options.title or metadata.title or input_pdf.stem
        chapters = split_chapters(
            document,
            extraction.assets,
            fallback_title=fallback_title,
            skip_rel_ids=cover_rel_ids | banner_rel_ids,
            mode=split_mode,
            textual_headings=not pdf_chapters,
        )
    except Exception as exc:  # noqa: BLE001
        raise DocxStageError(f"failed to process DOCX: {exc}") from exc

    report.cleared_headers_footers = clean_report.cleared_headers_footers
    report.removed_paragraphs = clean_report.removed_paragraphs
    report.repaired_tables = clean_report.repaired_tables
    report.formatted_toc_entries = clean_report.formatted_toc_entries
    report.split_paragraphs = clean_report.split_paragraphs
    report.merged_paragraphs = clean_report.merged_paragraphs
    report.geometry_splits = clean_report.geometry_splits
    report.geometry_skipped = clean_report.geometry_skipped
    report.fallback_used = clean_report.fallback_used
    report.fallback_recovered = clean_report.fallback_recovered
    report.fallback_skipped = clean_report.fallback_skipped
    report.images_extracted = extraction.found
    report.images_dropped = extraction.dropped
    report.images_embedded = len(extraction.assets)
    report.chapters = len(chapters)
    report.renamed_duplicates = sum(
        1 for chapter in chapters if getattr(chapter, "renamed_duplicate", False)
    )

    validation = validate_chapters(
        chapters,
        pdf_chapters,
        page_count=metadata.page_count,
        ignored_pages=report.ignored_pages,
        mode=split_mode,
        allow_ignored_pages=options.allow_ignored_pages,
    )
    report.validation_errors = len(validation.errors)
    report.validation_warnings = len(validation.warnings)
    report.missing_chapters = [
        issue.title
        for issue in validation.issues
        if issue.kind == "missing_chapter" and issue.title
    ]
    report.stub_chapters = list(validation.stub_titles)
    report.chapter_number_gaps = [
        issue.detail for issue in validation.issues if issue.kind == "number_gap"
    ]
    if options.strict_chapters and validation.errors:
        raise ChapterValidationError(_validation_message(validation))

    # Stage 5: DOCX -> EPUB.
    try:
        output = build_epub(
            chapters,
            extraction.assets,
            metadata,
            options,
            cover=cover,
            progress=progress,
        )
    except Exception as exc:  # noqa: BLE001
        raise EpubStageError(f"failed to build EPUB: {exc}") from exc
    report.output_epub = output
    report.elapsed_s = time.monotonic() - start

    report.cover_path = _write_cover(cover, workdir)

    if not options.keep_intermediate:
        _cleanup(
            [
                report.clean_pdf_path,
                docx_path,
            ]
        )

    return report


def run_split(
    options: ConversionOptions,
    *,
    progress: ProgressCallback | None = None,
) -> list[ConversionReport]:
    """Convert the input PDF in independent parts when it exceeds the split limit.

    A single part (or `split_chapters=0`) runs the normal pipeline unchanged. For
    several parts, each chunk is a normal `run` over a temporary PDF slice and writes
    `<base>.partNN.epub`; only part 1 resolves the automatic cover.
    """
    input_pdf = options.input_pdf
    if not input_pdf.exists() or not input_pdf.is_file():
        raise ValidationError(f"input PDF not found: {input_pdf}")
    if input_pdf.suffix.lower() != ".pdf":
        raise ValidationError(f"input is not a PDF: {input_pdf}")
    try:
        chapters = read_pdf_chapters(input_pdf)
        chunks = plan_chunks(
            input_pdf,
            max_chapters=options.split_chapters,
            chapters=chapters,
        )
    except Exception as exc:  # noqa: BLE001
        raise PdfStageError(f"cannot plan PDF chunks: {exc}") from exc
    base_output = options.resolved_output()
    if options.force and base_output.parent.exists():
        stale_pattern = re.compile(
            rf"^{re.escape(base_output.stem)}\.part\d{{2}}\.epub$"
        )
        for stale in base_output.parent.iterdir():
            if not stale.is_file() or not stale_pattern.match(stale.name):
                continue
            stale.unlink(missing_ok=True)
            stale.with_name(stale.name + ".tmp").unlink(missing_ok=True)
    if len(chunks) <= 1:
        return [run(options, progress=progress, detected_chapters=chapters)]

    try:
        metadata = read_metadata(options.input_pdf)
    except Exception as exc:  # noqa: BLE001
        raise PdfStageError(
            f"cannot read PDF metadata from {options.input_pdf}: {exc}"
        ) from exc
    base_title = options.title or metadata.title or options.input_pdf.stem
    if base_output.exists():
        if not options.force:
            raise ValidationError(
                f"output already exists: {base_output} (use --force to overwrite)"
            )
        base_output.unlink()
    base_output.with_name(base_output.name + ".tmp").unlink(missing_ok=True)
    base_workdir = options.resolved_workdir()
    reports: list[ConversionReport] = []
    total = len(chunks)
    for chunk in chunks:
        part_output = base_output.with_name(
            f"{base_output.stem}.part{chunk.index:02d}.epub"
        )
        part_workdir = base_workdir / f"part{chunk.index:02d}"
        part_workdir.mkdir(parents=True, exist_ok=True)
        sliced = slice_pdf(options.input_pdf, chunk, part_workdir)
        part_options = options.model_copy(
            update={
                "input_pdf": sliced,
                "output_epub": part_output,
                "workdir": part_workdir,
                "split_chapters": 0,
                "auto_cover": chunk.index == 1,
                "part_of_split": True,
                "title": f"{base_title} — Parte {chunk.index}",
            }
        )
        if progress:
            progress(
                f"Converting part {chunk.index}/{total}: {part_output.name}"
            )
        try:
            report = run(part_options, progress=progress)
        except Exception:
            sliced.unlink(missing_ok=True)
            raise
        sliced.unlink(missing_ok=True)
        report.part_index = chunk.index
        report.part_total = total
        report.part_range = (
            f"chapters {chunk.first_chapter}–{chunk.last_chapter}, "
            f"pages {chunk.first_page}–{chunk.last_page}"
        )
        reports.append(report)
        if progress:
            progress(f"part {chunk.index}/{total} written: {part_output}")
    return reports
