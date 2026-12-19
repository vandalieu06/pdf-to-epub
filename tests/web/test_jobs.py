from __future__ import annotations

import asyncio
import threading
import time
from pathlib import Path

import pytest

from pdf_to_epub.core.errors import PdfStageError
from pdf_to_epub.core.models import ConversionReport
from pdf_to_epub.web import jobs as jobs_module
from pdf_to_epub.web.jobs import JobManager, UploadSettings


def _settings(tmp_path: Path, **overrides) -> UploadSettings:
    values = {"output_dir": tmp_path / "out", "image_quality": 80}
    values.update(overrides)
    return UploadSettings(**values)


def _report(options, *, chapters: int = 2, images: int = 1) -> ConversionReport:
    return ConversionReport(
        input_pdf=options.input_pdf,
        output_epub=options.output_epub,
        chapters=chapters,
        images_embedded=images,
        elapsed_s=0.2,
    )


def _fake_run(options, *, progress=None) -> list[ConversionReport]:
    assert options.output_epub is not None
    options.output_epub.write_bytes(b"epub")
    return [_report(options)]


async def _wait_for(predicate, timeout: float = 3.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("timed out waiting for condition")


def test_job_lifecycle(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(jobs_module, "run_split", _fake_run)
    source = tmp_path / "libro.pdf"
    source.write_bytes(b"%PDF-1.4")

    manager = JobManager(tmp_path / "out", workers=1)

    async def scenario() -> None:
        await manager.start()
        try:
            job = await manager.submit_path(
                "libro.pdf", source, _settings(tmp_path)
            )
            await _wait_for(lambda: manager.jobs[job.id].status == "done")
            current = manager.jobs[job.id]
            assert current.output_name == "libro.epub"
            assert current.output_path == tmp_path / "out" / "libro.epub"
            assert current.output_path.read_bytes() == b"epub"
            assert current.detail.startswith("2 capítulos")
            assert not current.source.parent.exists()
            assert [
                (output.name, output.part_index, output.part_total, output.size_bytes)
                for output in current.outputs
            ] == [("libro.epub", 1, 1, 4)]
            public = current.public()
            assert public["outputs"] == [
                {
                    "name": "libro.epub",
                    "part_index": 1,
                    "part_total": 1,
                    "size_bytes": 4,
                    "download_url": f"/api/jobs/{job.id}/parts/1/download",
                }
            ]
        finally:
            await manager.stop()

    asyncio.run(scenario())


def test_job_uses_run_split_and_exposes_parts(tmp_path, monkeypatch) -> None:
    def fake_split(options, *, progress=None) -> list[ConversionReport]:
        base = options.output_epub
        assert base is not None
        reports: list[ConversionReport] = []
        for index in (1, 2):
            part = base.with_name(f"libro.part{index:02d}.epub")
            part.write_bytes(f"part{index}".encode())
            report = ConversionReport(
                input_pdf=options.input_pdf,
                output_epub=part,
                chapters=2,
                elapsed_s=0.2,
            )
            report.part_index = index
            report.part_total = 2
            report.part_range = f"chapters {index}–{index}, pages {index}–{index}"
            reports.append(report)
        return reports

    monkeypatch.setattr(jobs_module, "run_split", fake_split)
    source = tmp_path / "libro.pdf"
    source.write_bytes(b"%PDF-1.4")
    manager = JobManager(tmp_path / "out", workers=1)

    async def scenario() -> None:
        await manager.start()
        try:
            job = await manager.submit_path(
                "libro.pdf", source, _settings(tmp_path)
            )
            await _wait_for(lambda: manager.jobs[job.id].status == "done")
            current = manager.jobs[job.id]
            assert not hasattr(jobs_module, "run")
            assert current.output_path == tmp_path / "out" / "libro.part01.epub"
            assert current.output_name == "libro.part01.epub"
            assert current.detail.startswith("2 parts")
            assert "libro.part01.epub" not in current.detail
            assert str(tmp_path) not in current.detail
            assert not (tmp_path / "out" / "libro.epub").exists()
            assert (tmp_path / "out" / "libro.part01.epub").exists()
            assert (tmp_path / "out" / "libro.part02.epub").exists()
            assert [
                (output.name, output.part_index, output.part_total, output.size_bytes)
                for output in current.outputs
            ] == [
                ("libro.part01.epub", 1, 2, len(b"part1")),
                ("libro.part02.epub", 2, 2, len(b"part2")),
            ]
            snapshot = manager.snapshot()[0]
            assert "2 parts" in str(snapshot["detail"])
            assert str(snapshot["output_path"]).endswith("libro.part01.epub")
            outputs = snapshot["outputs"]
            assert [output["part_index"] for output in outputs] == [1, 2]
            assert [output["name"] for output in outputs] == [
                "libro.part01.epub",
                "libro.part02.epub",
            ]
            assert [output["size_bytes"] for output in outputs] == [5, 5]
            assert outputs[0]["download_url"] == (
                f"/api/jobs/{current.id}/parts/1/download"
            )
            assert outputs[1]["download_url"] == (
                f"/api/jobs/{current.id}/parts/2/download"
            )
            assert all(output["part_total"] == 2 for output in outputs)
        finally:
            await manager.stop()

    asyncio.run(scenario())


def test_error_removes_reserved_output(tmp_path, monkeypatch) -> None:
    def failing_run(options, *, progress=None):
        raise PdfStageError("pdf roto")

    monkeypatch.setattr(jobs_module, "run_split", failing_run)
    source = tmp_path / "roto.pdf"
    source.write_bytes(b"%PDF-1.4")

    manager = JobManager(tmp_path / "out", workers=1)

    async def scenario() -> None:
        await manager.start()
        try:
            job = await manager.submit_path(
                "roto.pdf", source, _settings(tmp_path)
            )
            await _wait_for(lambda: manager.jobs[job.id].status == "error")
            current = manager.jobs[job.id]
            assert "pdf roto" in (current.error or "")
            assert current.output_path is not None
            assert not current.output_path.exists()
            assert current.outputs == []
            assert current.public()["outputs"] == []
            assert not current.source.parent.exists()
        finally:
            await manager.stop()

    asyncio.run(scenario())


def test_keep_intermediates_moves_files(tmp_path, monkeypatch) -> None:
    def run_with_intermediates(options, *, progress=None):
        options.output_epub.write_bytes(b"epub")
        docx = options.workdir / "libro.docx"
        clean = options.workdir / "libro.clean.pdf"
        docx.write_bytes(b"docx")
        clean.write_bytes(b"pdf")
        return [
            ConversionReport(
                input_pdf=options.input_pdf,
                output_epub=options.output_epub,
                docx_path=docx,
                clean_pdf_path=clean,
                chapters=1,
                elapsed_s=0.1,
            )
        ]

    monkeypatch.setattr(jobs_module, "run_split", run_with_intermediates)
    source = tmp_path / "libro.pdf"
    source.write_bytes(b"%PDF-1.4")

    manager = JobManager(tmp_path / "out", workers=1)

    async def scenario() -> None:
        await manager.start()
        try:
            job = await manager.submit_path(
                "libro.pdf",
                source,
                _settings(tmp_path, keep_intermediate=True),
            )
            await _wait_for(lambda: manager.jobs[job.id].status == "done")
            kept = tmp_path / "out" / ".intermediates" / job.id
            assert (kept / "libro.docx").exists()
            assert (kept / "libro.clean.pdf").exists()
            assert not job.source.parent.exists()
        finally:
            await manager.stop()

    asyncio.run(scenario())


def test_output_name_collision_adds_suffix(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(jobs_module, "run_split", _fake_run)
    output = tmp_path / "out"
    output.mkdir()
    (output / "libro.epub").write_bytes(b"existing")
    source = tmp_path / "libro.pdf"
    source.write_bytes(b"%PDF-1.4")

    manager = JobManager(output, workers=1)

    async def scenario() -> None:
        await manager.start()
        try:
            job = await manager.submit_path(
                "libro.pdf", source, _settings(tmp_path)
            )
            assert job.output_name == "libro (1).epub"
            await _wait_for(lambda: manager.jobs[job.id].status == "done")
            assert (output / "libro.epub").read_bytes() == b"existing"
            assert (output / "libro (1).epub").read_bytes() == b"epub"
        finally:
            await manager.stop()

    asyncio.run(scenario())


def test_cancel_pending_skips_queued_job(tmp_path, monkeypatch) -> None:
    started = threading.Event()
    release = threading.Event()

    def blocking_run(options, *, progress=None):
        started.set()
        release.wait(5)
        options.output_epub.write_bytes(b"epub")
        return [_report(options)]

    monkeypatch.setattr(jobs_module, "run_split", blocking_run)
    source = tmp_path / "libro.pdf"
    source.write_bytes(b"%PDF-1.4")

    manager = JobManager(tmp_path / "out", workers=1)

    async def scenario() -> None:
        await manager.start()
        try:
            first = await manager.submit_path(
                "uno.pdf", source, _settings(tmp_path)
            )
            await _wait_for(started.is_set)
            second = await manager.submit_path(
                "dos.pdf", source, _settings(tmp_path)
            )
            cancelled = manager.cancel_pending()
            release.set()
            await _wait_for(lambda: manager.jobs[first.id].status == "done")

            assert cancelled == 1
            assert manager.jobs[second.id].status == "cancelled"
            assert manager.jobs[second.id].output_path is not None
            assert not manager.jobs[second.id].output_path.exists()
        finally:
            release.set()
            await manager.stop()

    asyncio.run(scenario())


def test_clear_finished_keeps_processing(tmp_path) -> None:
    manager = JobManager(tmp_path / "out", workers=1)
    settings = _settings(tmp_path)
    staging = tmp_path / "stage"
    staging.mkdir()
    source = staging / "a.pdf"
    source.write_bytes(b"%PDF")

    from pdf_to_epub.web.jobs import Job

    done = Job(id="done", filename="a.pdf", source=source, settings=settings, status="done")
    running = Job(
        id="running", filename="b.pdf", source=source, settings=settings, status="processing"
    )
    manager.jobs = {done.id: done, running.id: running}

    removed = manager.clear_finished()

    assert removed == 1
    assert list(manager.jobs) == ["running"]


def test_snapshot_reports_pending_positions(tmp_path) -> None:
    manager = JobManager(tmp_path / "out", workers=1)
    settings = _settings(tmp_path)
    staging = tmp_path / "stage"
    staging.mkdir()
    source = staging / "a.pdf"
    source.write_bytes(b"%PDF")

    from pdf_to_epub.web.jobs import Job

    manager.jobs = {
        "a": Job(id="a", filename="a.pdf", source=source, settings=settings),
        "b": Job(id="b", filename="b.pdf", source=source, settings=settings),
    }
    snapshot = manager.snapshot()
    assert snapshot[0]["detail"] == "En cola (1.º)"
    assert snapshot[1]["detail"] == "En cola (2.º)"
    assert "source" not in snapshot[0]


@pytest.mark.parametrize("workers", [1, 2])
def test_workers_do_not_reuse_output_names(tmp_path, monkeypatch, workers) -> None:
    monkeypatch.setattr(jobs_module, "run_split", _fake_run)
    source = tmp_path / "libro.pdf"
    source.write_bytes(b"%PDF-1.4")
    manager = JobManager(tmp_path / "out", workers=workers)

    async def scenario() -> None:
        await manager.start()
        try:
            jobs = [
                await manager.submit_path("libro.pdf", source, _settings(tmp_path))
                for _ in range(3)
            ]
            await _wait_for(
                lambda: all(manager.jobs[job.id].status == "done" for job in jobs)
            )
            names = {job.output_name for job in jobs}
            assert len(names) == 3
        finally:
            await manager.stop()

    asyncio.run(scenario())
