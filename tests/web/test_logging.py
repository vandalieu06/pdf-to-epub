from __future__ import annotations

import asyncio
import logging
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pdf_to_epub.core.errors import PdfStageError
from pdf_to_epub.web import jobs as jobs_module
from pdf_to_epub.web.app import create_app
from pdf_to_epub.web.jobs import JobManager, UploadSettings
from pdf_to_epub.web.logging_setup import HANDLER_NAME, configure_logging

LOGGER = "pdf_to_epub"


@pytest.fixture
def clean_logging():
    logger = logging.getLogger(LOGGER)
    old_handlers = list(logger.handlers)
    old_level = logger.level
    old_propagate = logger.propagate
    yield logger
    for handler in list(logger.handlers):
        if handler not in old_handlers:
            logger.removeHandler(handler)
            handler.close()
    logger.setLevel(old_level)
    logger.propagate = old_propagate


def _flush(logger: logging.Logger) -> None:
    for handler in logger.handlers:
        handler.flush()


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_configure_logging_is_idempotent(tmp_path, clean_logging) -> None:
    first = configure_logging(tmp_path / "logs-a")
    clean_logging.info("primera línea")
    _flush(clean_logging)

    second = configure_logging(tmp_path / "logs-b")
    clean_logging.info("segunda línea")
    _flush(clean_logging)

    assert "primera línea" in _read(first)
    assert "segunda línea" not in _read(first)
    assert "segunda línea" in _read(second)
    handlers = [
        handler
        for handler in clean_logging.handlers
        if getattr(handler, "name", "") == HANDLER_NAME
    ]
    assert len(handlers) == 1


def test_job_error_is_logged(tmp_path, monkeypatch, clean_logging) -> None:
    log_path = configure_logging(tmp_path / "logs")

    def failing_run(options, *, progress=None):
        raise PdfStageError("pdf roto")

    monkeypatch.setattr(jobs_module, "run_split", failing_run)
    source = tmp_path / "libro.pdf"
    source.write_bytes(b"%PDF-1.4")
    manager = JobManager(tmp_path / "out", workers=1)

    async def scenario() -> None:
        await manager.start()
        try:
            job = await manager.submit_path(
                "libro.pdf",
                source,
                UploadSettings(output_dir=tmp_path / "out"),
            )
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                if manager.jobs[job.id].status == "error":
                    break
                await asyncio.sleep(0.01)
            assert manager.jobs[job.id].status == "error"
        finally:
            await manager.stop()

    asyncio.run(scenario())
    _flush(clean_logging)
    text = _read(log_path)
    assert "queued job=" in text
    assert "start job=" in text
    assert "failed job=" in text
    assert "pdf roto" in text
    assert "job manager stopped" in text


def test_http_rejection_is_logged(tmp_path, clean_logging) -> None:
    log_path = configure_logging(tmp_path / "logs")
    app = create_app(output_dir=tmp_path / "out", max_upload_mb=1, workers=1)

    with TestClient(app) as client:
        response = client.post(
            "/api/upload",
            files=[("files", ("notas.txt", b"hola", "text/plain"))],
        )

    assert response.status_code == 400
    _flush(clean_logging)
    text = _read(log_path)
    assert "request rejected:" in text
    assert "http POST /api/upload -> 400" in text
