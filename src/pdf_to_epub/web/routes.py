"""HTTP routes for the local web UI."""

from __future__ import annotations

import logging
import os
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse

from .jobs import EmptyUpload, JobManager, UploadSettings, UploadTooLarge

logger = logging.getLogger(__name__)
SPLIT_MODES = {"auto", "book", "webnovel"}


def _reject(status_code: int, detail: str) -> HTTPException:
    logger.warning("request rejected: %s", detail)
    return HTTPException(status_code=status_code, detail=detail)


def resolve_output_dir(raw: str | None, default: Path) -> Path:
    """Resolve, create and validate the output directory from the form."""
    if raw is not None and raw.strip():
        path = Path(raw).expanduser()
    else:
        path = default
    if not path.is_absolute():
        path = Path.cwd() / path
    path = path.resolve()

    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        logger.warning("output dir rejected path=%s: %s", path, exc)
        raise HTTPException(
            status_code=400,
            detail=f"no se puede crear la carpeta de salida: {exc}",
        ) from exc

    if not path.is_dir() or not os.access(path, os.W_OK):
        logger.warning("output dir not writable path=%s", path)
        raise HTTPException(
            status_code=400,
            detail="la carpeta de salida no existe o no es escribible",
        )
    return path


def _manager(request: Request) -> JobManager:
    manager = request.app.state.manager
    assert isinstance(manager, JobManager)
    return manager


def build_router() -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/config")
    async def get_config(request: Request) -> dict[str, object]:
        manager = _manager(request)
        return {
            "output_dir": str(manager.output_dir),
            "max_upload_mb": manager.max_upload_mb,
            "workers": manager.workers,
        }

    @router.get("/jobs")
    async def get_jobs(request: Request) -> dict[str, object]:
        return {"jobs": _manager(request).snapshot()}

    @router.post("/upload")
    async def upload(
        request: Request,
        files: list[UploadFile] = File(...),
        output_dir: str | None = Form(None),
        split_mode: str = Form("auto"),
        image_quality: int = Form(85),
        keep_intermediate: bool = Form(False),
        overwrite: bool = Form(False),
    ) -> dict[str, object]:
        manager = _manager(request)

        if not files:
            raise _reject(400, "no se recibió ningún PDF")
        if split_mode not in SPLIT_MODES:
            raise _reject(
                400,
                "el modo de capítulos debe ser auto, book o webnovel",
            )
        if not 1 <= image_quality <= 100:
            raise _reject(
                400,
                "la calidad de imagen debe estar entre 1 y 100",
            )

        target_dir = resolve_output_dir(output_dir, manager.output_dir)
        settings = UploadSettings(
            output_dir=target_dir,
            split_mode=split_mode,  # type: ignore[arg-type]
            image_quality=image_quality,
            keep_intermediate=keep_intermediate,
            overwrite=overwrite,
        )

        created: list[dict[str, str]] = []
        for upload_file in files:
            filename = Path(upload_file.filename or "").name
            if not filename or not filename.lower().endswith(".pdf"):
                raise _reject(
                    400,
                    f"el archivo {filename or 'sin nombre'} no es un PDF",
                )
            try:
                job = await manager.add_upload(upload_file, settings)
            except UploadTooLarge as exc:
                raise _reject(413, str(exc)) from exc
            except EmptyUpload as exc:
                raise _reject(400, str(exc)) from exc
            except OSError as exc:
                raise _reject(
                    400,
                    f"no se pudo guardar el PDF: {exc}",
                ) from exc
            created.append({"id": job.id, "filename": job.filename})

        return {"jobs": created}

    @router.post("/jobs/cancel-pending")
    async def cancel_pending(request: Request) -> dict[str, int]:
        return {"cancelled": _manager(request).cancel_pending()}

    @router.get("/jobs/{job_id}/parts/{part_index}/download")
    async def download_part(
        request: Request, job_id: str, part_index: int
    ) -> FileResponse:
        manager = _manager(request)
        job = manager.jobs.get(job_id)
        if job is None:
            raise _reject(404, f"no existe el trabajo {job_id}")
        if job.status != "done":
            raise _reject(404, f"el trabajo {job_id} no ha terminado")
        output = next(
            (item for item in job.outputs if item.part_index == part_index),
            None,
        )
        if output is None:
            raise _reject(404, f"el trabajo {job_id} no tiene la parte {part_index}")
        path = Path(output.path)
        if not path.is_file():
            raise _reject(404, f"no se encontró el archivo de la parte {part_index}")
        return FileResponse(
            path,
            media_type="application/epub+zip",
            filename=output.name,
        )

    @router.post("/jobs/clear")
    async def clear_jobs(request: Request) -> dict[str, int]:
        return {"removed": _manager(request).clear_finished()}

    return router
