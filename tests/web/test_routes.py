from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from pdf_to_epub.web.app import create_app
from pdf_to_epub.web.jobs import Job, JobManager, OutputFile, UploadSettings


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
    assert job["outputs"] == []


def _output(
    directory: Path,
    name: str,
    *,
    part_index: int = 1,
    part_total: int = 1,
) -> OutputFile:
    path = directory / name
    path.write_bytes(b"epub:" + name.encode())
    return OutputFile(
        name=name,
        path=str(path),
        part_index=part_index,
        part_total=part_total,
        size_bytes=path.stat().st_size,
    )


def _job_with_outputs(
    tmp_path: Path,
    outputs: list[OutputFile],
    *,
    status: str = "done",
) -> Job:
    staging = tmp_path / "staging"
    staging.mkdir(exist_ok=True)
    source = staging / "a.pdf"
    source.write_bytes(b"%PDF")
    settings = UploadSettings(output_dir=tmp_path / "out")
    return Job(
        id="abc",
        filename="a.pdf",
        source=source,
        settings=settings,
        status=status,  # type: ignore[arg-type]
        outputs=outputs,
    )


def test_downloads_each_part(tmp_path) -> None:
    out = tmp_path / "out"
    out.mkdir()
    first = _output(out, "libro.part01.epub", part_index=1, part_total=2)
    second = _output(out, "libro.part02.epub", part_index=2, part_total=2)

    with _client(tmp_path) as client:
        manager = client.app.state.manager
        manager.jobs = {"abc": _job_with_outputs(tmp_path, [first, second])}
        responses = [
            client.get(f"/api/jobs/abc/parts/{part}/download") for part in (1, 2)
        ]

    assert [response.status_code for response in responses] == [200, 200]
    for response, output in zip(responses, [first, second], strict=True):
        assert response.headers["content-type"].startswith("application/epub+zip")
        assert output.name in response.headers["content-disposition"]
        assert "attachment" in response.headers["content-disposition"]
        assert response.content == Path(output.path).read_bytes()


def test_downloads_a_single_output_as_part_one(tmp_path) -> None:
    out = tmp_path / "out"
    out.mkdir()
    output = _output(out, "libro.epub")

    with _client(tmp_path) as client:
        manager = client.app.state.manager
        manager.jobs = {"abc": _job_with_outputs(tmp_path, [output])}
        response = client.get("/api/jobs/abc/parts/1/download")

    assert response.status_code == 200
    assert response.content == Path(output.path).read_bytes()
    assert "libro.epub" in response.headers["content-disposition"]


def test_download_rejects_unknown_unfinished_or_missing_parts(tmp_path) -> None:
    out = tmp_path / "out"
    out.mkdir()
    first = _output(out, "libro.part01.epub", part_index=1, part_total=2)
    (out / "secreto.epub").write_bytes(b"secret")

    with _client(tmp_path) as client:
        manager = client.app.state.manager
        job = _job_with_outputs(tmp_path, [first], status="processing")
        manager.jobs = {"abc": job}

        unknown = client.get("/api/jobs/nope/parts/1/download")
        unfinished = client.get("/api/jobs/abc/parts/1/download")
        job.status = "done"
        missing = client.get("/api/jobs/abc/parts/2/download")
        stray = client.get("/api/jobs/abc/parts/1/download/../secreto.epub")

    assert unknown.status_code == 404
    assert unfinished.status_code == 404
    assert missing.status_code == 404
    assert stray.status_code == 404
    assert "secreto" not in stray.text


def test_jobs_snapshot_exposes_outputs_and_download_urls(tmp_path) -> None:
    out = tmp_path / "out"
    out.mkdir()
    first = _output(out, "libro.part01.epub", part_index=1, part_total=2)
    second = _output(out, "libro.part02.epub", part_index=2, part_total=2)

    with _client(tmp_path) as client:
        manager = client.app.state.manager
        job = _job_with_outputs(tmp_path, [first, second])
        job.output_name = first.name
        job.output_path = Path(first.path)
        job.detail = "2 parts, 4 capítulos, 2 imágenes"
        manager.jobs = {"abc": job}
        response = client.get("/api/jobs")

    job_payload = response.json()["jobs"][0]
    assert job_payload["output_name"] == "libro.part01.epub"
    assert str(tmp_path) not in job_payload["detail"]
    assert job_payload["outputs"] == [
        {
            "name": first.name,
            "part_index": 1,
            "part_total": 2,
            "size_bytes": first.size_bytes,
            "download_url": "/api/jobs/abc/parts/1/download",
        },
        {
            "name": second.name,
            "part_index": 2,
            "part_total": 2,
            "size_bytes": second.size_bytes,
            "download_url": "/api/jobs/abc/parts/2/download",
        },
    ]
