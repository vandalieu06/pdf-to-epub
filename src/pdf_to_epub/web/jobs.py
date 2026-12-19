"""Job queue and execution for the local web UI."""

from __future__ import annotations

import asyncio
import logging
import shutil
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from fastapi import UploadFile

from ..core.config import ConversionOptions
from ..core.errors import PipelineError
from ..core.models import ConversionReport
from ..core.pipeline import run_split

logger = logging.getLogger(__name__)

JobStatus = Literal["pending", "processing", "done", "error", "cancelled"]
SplitMode = Literal["auto", "book", "webnovel"]


class UploadTooLarge(Exception):
    """The uploaded file exceeds the configured limit."""


class EmptyUpload(Exception):
    """The uploaded file is empty."""


@dataclass(slots=True)
class UploadSettings:
    """Options chosen in the web form for a batch."""

    output_dir: Path
    split_mode: SplitMode = "auto"
    image_quality: int = 85
    keep_intermediate: bool = False
    overwrite: bool = False
    strict_chapters: bool = False
    allow_ignored_pages: bool = False
    split_chapters: int = 100
    auto_cover: bool = True


@dataclass(slots=True)
class OutputFile:
    """One downloadable EPUB of a finished job: the single file or one part."""

    name: str
    path: str
    part_index: int
    part_total: int
    size_bytes: int | None = None


@dataclass(slots=True)
class Job:
    """A single PDF conversion tracked by the web UI."""

    id: str
    filename: str
    source: Path
    settings: UploadSettings
    status: JobStatus = "pending"
    output_name: str | None = None
    output_path: Path | None = None
    output_created: bool = False
    outputs: list[OutputFile] = field(default_factory=list)
    detail: str = ""
    error: str | None = None
    created_at: float = field(default_factory=time.time)
    started_at: float | None = None
    elapsed_s: float | None = None

    def public(self, pending_position: int | None = None) -> dict[str, object]:
        """Return the JSON-safe view consumed by the web page."""
        elapsed = self.elapsed_s
        if self.status == "processing" and self.started_at is not None:
            elapsed = time.monotonic() - self.started_at

        detail = self.detail
        if self.status == "pending":
            detail = (
                f"En cola ({pending_position}.º)"
                if pending_position is not None
                else "En cola"
            )
        elif self.status == "processing":
            detail = "Procesando"

        return {
            "id": self.id,
            "filename": self.filename,
            "status": self.status,
            "detail": detail,
            "output_name": self.output_name,
            "output_path": str(self.output_path) if self.output_path else None,
            "outputs": [
                {
                    "name": output.name,
                    "part_index": output.part_index,
                    "part_total": output.part_total,
                    "size_bytes": output.size_bytes,
                    "download_url": (
                        f"/api/jobs/{self.id}/parts/{output.part_index}/download"
                    ),
                }
                for output in self.outputs
            ],
            "error": self.error,
            "elapsed_s": round(elapsed, 1) if elapsed is not None else None,
        }


class JobManager:
    """FIFO queue with one or more workers around ``pipeline.run``."""

    def __init__(
        self,
        output_dir: Path,
        *,
        max_upload_mb: int = 250,
        workers: int = 1,
    ) -> None:
        self.output_dir = output_dir.resolve()
        self.max_upload_mb = max(1, int(max_upload_mb))
        self.max_upload_bytes = self.max_upload_mb * 1024 * 1024
        self.workers = max(1, int(workers))
        self.jobs: dict[str, Job] = {}
        self._queue: asyncio.Queue[str | None] = asyncio.Queue()
        self._tasks: list[asyncio.Task[None]] = []
        self._staging_root = self.output_dir / ".staging"
        self._intermediate_root = self.output_dir / ".intermediates"
        self._stopping = False

    async def start(self) -> None:
        """Create the output directories and launch the workers."""
        if self._tasks:
            return
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self._staging_root.mkdir(parents=True, exist_ok=True)
        self._tasks = [
            asyncio.create_task(self._worker(index), name=f"pdf-to-epub-worker-{index}")
            for index in range(self.workers)
        ]
        logger.info(
            "job manager started workers=%s output=%s max_upload_mb=%s",
            self.workers,
            self.output_dir,
            self.max_upload_mb,
        )

    async def stop(self) -> None:
        """Ask the workers to finish and wait for them."""
        if not self._tasks:
            return
        self._stopping = True
        for _ in self._tasks:
            self._queue.put_nowait(None)
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()
        self._stopping = False
        logger.info("job manager stopped")

    async def add_upload(self, upload: UploadFile, settings: UploadSettings) -> Job:
        """Stage one uploaded PDF and enqueue its conversion."""
        filename = Path(upload.filename or "documento.pdf").name
        if not filename:
            filename = "documento.pdf"

        job_id = uuid.uuid4().hex
        staging = self._staging_root / job_id
        staging.mkdir(parents=True, exist_ok=False)
        source = staging / filename

        try:
            await asyncio.to_thread(
                self._copy_upload,
                upload.file,
                source,
                self.max_upload_bytes,
            )
        except Exception as exc:
            logger.warning("staging failed file=%s: %s", filename, exc)
            shutil.rmtree(staging, ignore_errors=True)
            raise

        return self._enqueue(job_id, source, filename, settings)

    async def submit_path(
        self,
        filename: str,
        source: Path,
        settings: UploadSettings,
    ) -> Job:
        """Stage an existing file. Used by tests and internal callers."""
        safe_name = Path(filename).name or source.name
        job_id = uuid.uuid4().hex
        staging = self._staging_root / job_id
        staging.mkdir(parents=True, exist_ok=False)
        staged = staging / safe_name
        await asyncio.to_thread(shutil.copyfile, source, staged)
        return self._enqueue(job_id, staged, safe_name, settings)

    def snapshot(self) -> list[dict[str, object]]:
        """Return the current jobs in creation order."""
        pending = [
            job_id
            for job_id, job in self.jobs.items()
            if job.status == "pending"
        ]
        positions = {job_id: index + 1 for index, job_id in enumerate(pending)}
        return [
            job.public(positions.get(job_id))
            for job_id, job in self.jobs.items()
        ]

    def cancel_pending(self) -> int:
        """Cancel every job that is still waiting in the queue."""
        count = 0
        for job in self.jobs.values():
            if job.status != "pending":
                continue
            job.status = "cancelled"
            job.detail = "Cancelado"
            count += 1
            self._discard_job(job)
        if count:
            logger.info("cancelled %s pending job(s)", count)
        return count

    def clear_finished(self) -> int:
        """Cancel queued jobs and remove everything except running ones."""
        self.cancel_pending()
        removed = 0
        for job_id, job in list(self.jobs.items()):
            if job.status == "processing":
                continue
            del self.jobs[job_id]
            removed += 1
        if removed:
            logger.info("cleared %s job(s)", removed)
        return removed

    def _enqueue(
        self,
        job_id: str,
        source: Path,
        filename: str,
        settings: UploadSettings,
    ) -> Job:
        stem = Path(filename).stem.strip() or "salida"
        output, created = self._reserve_output(stem, settings.output_dir, settings.overwrite)
        job = Job(
            id=job_id,
            filename=filename,
            source=source,
            settings=settings,
            output_name=output.name,
            output_path=output,
            output_created=created,
        )
        self.jobs[job_id] = job
        self._queue.put_nowait(job_id)
        logger.info(
            "queued job=%s file=%s output=%s split_mode=%s keep_intermediate=%s",
            job.id,
            job.filename,
            job.output_name,
            settings.split_mode,
            settings.keep_intermediate,
        )
        return job

    def _reserve_output(
        self,
        stem: str,
        output_dir: Path,
        overwrite: bool,
    ) -> tuple[Path, bool]:
        """Pick a free EPUB name and reserve it to avoid collisions."""
        output_dir.mkdir(parents=True, exist_ok=True)

        if overwrite:
            target = output_dir / f"{stem}.epub"
            existed = target.exists()
            target.touch(exist_ok=True)
            return target, not existed

        for index in range(1000):
            name = f"{stem}.epub" if index == 0 else f"{stem} ({index}).epub"
            target = output_dir / name
            try:
                target.touch(exist_ok=False)
            except FileExistsError:
                continue
            return target, True
        raise RuntimeError(f"no se encontró un nombre libre para {stem!r}")

    async def _worker(self, index: int) -> None:
        logger.debug("worker %s started", index)
        while True:
            job_id = await self._queue.get()
            try:
                if job_id is None:
                    return
                job = self.jobs.get(job_id)
                if job is None or job.status != "pending":
                    continue
                await self._execute(job)
            finally:
                self._queue.task_done()

    async def _execute(self, job: Job) -> None:
        job.status = "processing"
        job.started_at = time.monotonic()
        job.detail = "Procesando"
        options = ConversionOptions(
            input_pdf=job.source,
            output_epub=job.output_path,
            workdir=job.source.parent,
            force=True,
            keep_intermediate=job.settings.keep_intermediate,
            split_mode=job.settings.split_mode,
            image_quality=job.settings.image_quality,
            strict_chapters=job.settings.strict_chapters,
            allow_ignored_pages=job.settings.allow_ignored_pages,
            split_chapters=job.settings.split_chapters,
            auto_cover=job.settings.auto_cover,
        )
        logger.info("start job=%s file=%s", job.id, job.filename)

        try:
            reports = await asyncio.to_thread(run_split, options)
            job.status = "done"
            job.elapsed_s = sum(report.elapsed_s for report in reports)
            first = reports[0]
            if len(reports) > 1 and job.output_path is not None:
                reserved = job.output_path
                if reserved.exists() and reserved.stat().st_size == 0:
                    reserved.unlink(missing_ok=True)
            job.output_path = first.output_epub
            if first.output_epub is not None:
                job.output_name = first.output_epub.name
            job.outputs = [
                self._output_file(report)
                for report in reports
                if report.output_epub is not None
            ]
            job.detail = self._format_reports(reports)
            self._keep_intermediates(job, reports)
            logger.info(
                "done job=%s file=%s output=%s detail=%s",
                job.id,
                job.filename,
                job.output_name,
                job.detail,
            )
        except PipelineError as exc:
            job.status = "error"
            job.error = str(exc)
            job.detail = str(exc)
            logger.error("failed job=%s file=%s: %s", job.id, job.filename, exc)
        except Exception as exc:  # noqa: BLE001
            logger.exception("crashed job=%s file=%s", job.id, job.filename)
            job.status = "error"
            job.error = f"Error inesperado: {exc}"
            job.detail = job.error
        finally:
            if job.elapsed_s is None and job.started_at is not None:
                job.elapsed_s = time.monotonic() - job.started_at
            if job.status != "done":
                self._discard_output(job)
            shutil.rmtree(job.source.parent, ignore_errors=True)

    @staticmethod
    def _output_file(report: ConversionReport) -> OutputFile:
        """Describe one finished EPUB; a single-part run counts as 1 of 1."""
        path = report.output_epub
        assert path is not None
        try:
            size_bytes: int | None = path.stat().st_size
        except OSError:
            size_bytes = None
        return OutputFile(
            name=path.name,
            path=str(path),
            part_index=report.part_index or 1,
            part_total=report.part_total or 1,
            size_bytes=size_bytes,
        )

    def _format_reports(self, reports: list[ConversionReport]) -> str:
        if len(reports) == 1:
            return self._format_report(reports[0])
        parts = [
            f"{len(reports)} parts",
            self._count(
                sum(report.chapters for report in reports),
                "capítulo",
                "capítulos",
            ),
            self._count(
                sum(report.images_embedded for report in reports),
                "imagen",
                "imágenes",
            ),
        ]
        return ", ".join(parts)

    def _format_report(self, report: ConversionReport) -> str:
        elapsed = max(0.1, report.elapsed_s)
        elapsed_text = f"{elapsed:.1f} s" if elapsed < 10 else f"{elapsed:.0f} s"
        parts = [
            self._count(report.chapters, "capítulo", "capítulos"),
            self._count(report.images_embedded, "imagen", "imágenes"),
            elapsed_text,
        ]
        if report.ignored_pages:
            parts.append(
                self._count(len(report.ignored_pages), "página ignorada", "páginas ignoradas")
            )
        return ", ".join(parts)

    @staticmethod
    def _count(value: int, singular: str, plural: str) -> str:
        return f"{value} {singular if value == 1 else plural}"

    def _keep_intermediates(
        self, job: Job, reports: list[ConversionReport]
    ) -> None:
        if not job.settings.keep_intermediate:
            return
        target = self._intermediate_root / job.id
        target.mkdir(parents=True, exist_ok=True)
        for report in reports:
            prefix = (
                f"part{report.part_index:02d}-" if report.part_total > 1 else ""
            )
            for path in (report.clean_pdf_path, report.docx_path):
                if path is not None and path.exists():
                    shutil.move(str(path), target / f"{prefix}{path.name}")

    def _discard_job(self, job: Job) -> None:
        self._discard_output(job)
        shutil.rmtree(job.source.parent, ignore_errors=True)

    def _discard_output(self, job: Job) -> None:
        if not job.output_created:
            return
        path = job.output_path
        if path is None or not path.exists():
            return
        try:
            if path.stat().st_size == 0:
                path.unlink()
        except OSError:
            logger.warning("could not remove reserved output %s", path)

    @staticmethod
    def _copy_upload(src, dest: Path, max_bytes: int) -> None:  # noqa: ANN001
        size = 0
        with dest.open("wb") as out:
            while True:
                chunk = src.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > max_bytes:
                    raise UploadTooLarge(
                        f"el PDF supera el máximo de {max_bytes // (1024 * 1024)} MB"
                    )
                out.write(chunk)
        if size == 0:
            raise EmptyUpload("el archivo está vacío")
