"""FastAPI application and CLI entry point for the local web UI."""

from __future__ import annotations

import argparse
import logging
import os
import threading
import webbrowser
from contextlib import asynccontextmanager
from pathlib import Path

try:
    import uvicorn
    from fastapi import FastAPI, HTTPException
    from fastapi.responses import FileResponse
    from fastapi.staticfiles import StaticFiles
except ModuleNotFoundError as exc:  # pragma: no cover - exercised without the extra
    raise SystemExit(
        "La web necesita el extra 'web'. Instálala con: uv sync --extra web"
    ) from exc

from .jobs import JobManager
from .logging_setup import configure_logging
from .routes import build_router, resolve_output_dir

WEB_DIR = Path(__file__).resolve().parent
STATIC_DIR = WEB_DIR / "static"

logger = logging.getLogger(__name__)


def _initial_output_dir(output_dir: Path | None) -> Path:
    raw = (
        str(output_dir)
        if output_dir is not None
        else os.environ.get("PDF_TO_EPUB_OUTPUT_DIR", "")
    )
    try:
        return resolve_output_dir(raw or None, Path.cwd() / "output")
    except HTTPException as exc:
        logger.error("invalid output dir: %s", exc.detail)
        raise SystemExit(str(exc.detail)) from exc


def create_app(
    *,
    output_dir: Path | None = None,
    max_upload_mb: int = 250,
    workers: int = 1,
) -> FastAPI:
    """Build the web application. The queue starts with the lifespan."""
    resolved = _initial_output_dir(output_dir)
    manager = JobManager(
        resolved,
        max_upload_mb=max_upload_mb,
        workers=workers,
    )

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        await manager.start()
        try:
            yield
        finally:
            await manager.stop()

    app = FastAPI(title="pdf-to-epub", lifespan=lifespan)
    app.state.manager = manager

    @app.middleware("http")
    async def log_http(request, call_next):  # type: ignore[no-untyped-def]
        try:
            response = await call_next(request)
        except Exception:
            logger.exception("http error %s %s", request.method, request.url.path)
            raise
        if response.status_code >= 400:
            logger.warning(
                "http %s %s -> %s",
                request.method,
                request.url.path,
                response.status_code,
            )
        return response

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    app.include_router(build_router())

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    return app


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="pdf-to-epub-web",
        description="Web local para convertir PDFs a EPUB por lotes.",
    )
    parser.add_argument(
        "--host",
        default=os.environ.get("PDF_TO_EPUB_WEB_HOST", "127.0.0.1"),
        help="Interfaz donde escuchar (defecto: 127.0.0.1).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("PDF_TO_EPUB_WEB_PORT", "8765")),
        help="Puerto (defecto: 8765).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Carpeta de salida (defecto: PDF_TO_EPUB_OUTPUT_DIR o ./output).",
    )
    parser.add_argument(
        "--max-upload-mb",
        type=int,
        default=250,
        help="Tamaño máximo por PDF en MB (defecto: 250).",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=1,
        help="Conversiones simultáneas (defecto: 1).",
    )
    parser.add_argument(
        "--log-dir",
        type=Path,
        default=Path(os.environ.get("PDF_TO_EPUB_LOG_DIR", "logs")),
        help="Carpeta de logs (defecto: PDF_TO_EPUB_LOG_DIR o ./logs).",
    )
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="Nivel de log (defecto: INFO).",
    )
    parser.add_argument(
        "--open",
        action="store_true",
        help="Abre el navegador al arrancar.",
    )
    args = parser.parse_args()

    level = getattr(logging, args.log_level, logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        log_path: Path | None = configure_logging(args.log_dir, level)
    except OSError as exc:
        log_path = None
        logger.warning("no se pudo abrir el log: %s", exc)

    app = create_app(
        output_dir=args.output_dir,
        max_upload_mb=args.max_upload_mb,
        workers=args.workers,
    )
    url_host = "127.0.0.1" if args.host in {"0.0.0.0", "::"} else args.host
    url = f"http://{url_host}:{args.port}"
    logger.info("pdf-to-epub web en %s", url)
    logger.info(
        "web start host=%s port=%s output_dir=%s workers=%s max_upload_mb=%s log=%s",
        args.host,
        args.port,
        app.state.manager.output_dir,
        app.state.manager.workers,
        app.state.manager.max_upload_mb,
        log_path or "sin archivo",
    )

    if args.open:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()

    uvicorn.run(
        app,
        host=args.host,
        port=args.port,
        log_level=args.log_level.lower(),
    )


if __name__ == "__main__":  # pragma: no cover
    main()
