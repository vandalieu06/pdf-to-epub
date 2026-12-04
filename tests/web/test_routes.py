from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from pdf_to_epub.web.app import create_app
from pdf_to_epub.web.jobs import Job, JobManager, UploadSettings


def _client(tmp_path: Path, *, max_upload_mb: int = 10) -> TestClient:
    app = create_app(
        output_dir=tmp_path / "out",
        max_upload_mb=max_upload_mb,
        workers=1,
    )
    return TestClient(app)


def _pdf(name: str = "libro.pdf") -> tuple[str, bytes, str]:
    return (name, b"%PDF-1.4 content", "application/pdf")


def test_index_and_config(tmp_path) -> None:
    with _client(tmp_path, max_upload_mb=7) as client:
        index = client.get("/")
        assert index.status_code == 200
        assert "text/html" in index.headers["content-type"]

        config = client.get("/api/config")
        assert config.status_code == 200
        payload = config.json()
        assert payload["max_upload_mb"] == 7
        assert payload["workers"] == 1
        assert payload["output_dir"].endswith("out")


def test_upload_creates_one_job_per_file(tmp_path, monkeypatch) -> None:
    async def fake_add(self, upload, settings):
        job = Job(
            id=f"job-{len(self.jobs) + 1}",
            filename=upload.filename,
            source=tmp_path / "source.pdf",
            settings=settings,
        )
        self.jobs[job.id] = job
        return job

    monkeypatch.setattr(JobManager, "add_upload", fake_add)

    with _client(tmp_path) as client:
        response = client.post(
            "/api/upload",
            files=[("files", _pdf("uno.pdf")), ("files", _pdf("dos.pdf"))],
            data={
                "output_dir": str(tmp_path / "out"),
                "split_mode": "book",
                "image_quality": "70",
                "keep_intermediate": "true",
                "overwrite": "true",
            },
        )

    assert response.status_code == 200
    jobs = response.json()["jobs"]
    assert [job["filename"] for job in jobs] == ["uno.pdf", "dos.pdf"]

    manager = client.app.state.manager
    assert len(manager.jobs) == 2
    settings = next(iter(manager.jobs.values())).settings
    assert settings.split_mode == "book"
    assert settings.image_quality == 70
    assert settings.keep_intermediate is True
    assert settings.overwrite is True


def test_rejects_non_pdf(tmp_path) -> None:
    with _client(tmp_path) as client:
        response = client.post(
            "/api/upload",
            files=[("files", ("notas.txt", b"hola", "text/plain"))],
        )
    assert response.status_code == 400
    assert "no es un PDF" in response.json()["detail"]


def test_rejects_empty_upload(tmp_path) -> None:
    with _client(tmp_path) as client:
        response = client.post(
            "/api/upload",
            files=[("files", ("vacio.pdf", b"", "application/pdf"))],
        )
    assert response.status_code == 400


def test_rejects_oversized_pdf(tmp_path) -> None:
    with _client(tmp_path, max_upload_mb=1) as client:
        response = client.post(
            "/api/upload",
            files=[
                ("files", ("grande.pdf", b"x" * (1024 * 1024 + 1), "application/pdf"))
            ],
        )
    assert response.status_code == 413
    assert "supera" in response.json()["detail"]


def test_rejects_invalid_output_dir(tmp_path) -> None:
    bad = tmp_path / "archivo.txt"
    bad.write_text("no es una carpeta")

    with _client(tmp_path) as client:
        response = client.post(
            "/api/upload",
            files=[("files", _pdf())],
            data={"output_dir": str(bad)},
        )
    assert response.status_code == 400


def test_rejects_invalid_options(tmp_path) -> None:
    with _client(tmp_path) as client:
        split = client.post(
            "/api/upload",
            files=[("files", _pdf())],
            data={"split_mode": "otro"},
        )
        quality = client.post(
            "/api/upload",
            files=[("files", _pdf())],
            data={"image_quality": "0"},
        )

    assert split.status_code == 400
    assert quality.status_code == 400


def test_cancel_pending_and_clear(tmp_path) -> None:
    with _client(tmp_path) as client:
        manager = client.app.state.manager
        settings = UploadSettings(output_dir=tmp_path / "out")
        staging = tmp_path / "staging"
        staging.mkdir()
        source = staging / "a.pdf"
        source.write_bytes(b"%PDF")

        manager.jobs = {
            "pending": Job(
                id="pending",
                filename="a.pdf",
                source=source,
                settings=settings,
                status="pending",
            ),
            "running": Job(
                id="running",
                filename="b.pdf",
                source=source,
                settings=settings,
                status="processing",
            ),
        }

        cancelled = client.post("/api/jobs/cancel-pending")
        assert cancelled.status_code == 200
        assert cancelled.json()["cancelled"] == 1
        assert manager.jobs["pending"].status == "cancelled"
        assert manager.jobs["running"].status == "processing"

        cleared = client.post("/api/jobs/clear")
        assert cleared.status_code == 200
        assert cleared.json()["removed"] == 1
        assert list(manager.jobs) == ["running"]


def test_jobs_snapshot(tmp_path) -> None:
    with _client(tmp_path) as client:
        manager = client.app.state.manager
        settings = UploadSettings(output_dir=tmp_path / "out")
        staging = tmp_path / "staging"
        staging.mkdir()
        source = staging / "a.pdf"
        source.write_bytes(b"%PDF")
        manager.jobs = {
            "abc": Job(
                id="abc",
                filename="a.pdf",
                source=source,
                settings=settings,
            )
        }

        response = client.get("/api/jobs")

    assert response.status_code == 200
    job = response.json()["jobs"][0]
    assert job["id"] == "abc"
    assert job["status"] == "pending"
    assert job["detail"] == "En cola (1.º)"
    assert "source" not in job
