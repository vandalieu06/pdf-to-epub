"""Flet desktop app for the PDF -> EPUB converter (macOS, local-first)."""

from __future__ import annotations

import asyncio
import multiprocessing
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
from typing import cast

import flet as ft
from app_logic import (
    AppSettings,
    HistoryEntry,
    UiSettings,
    add_history_entry,
    default_history_path,
    default_settings_path,
    is_terminal_outcome,
    load_app_settings,
    load_history,
    parse_int,
    queue_progress,
    resolve_parallel_jobs,
    save_app_settings,
    save_history,
    with_single_epub,
)
from conversion_worker import build_job_payload, run_job
from theme_tokens import Palette
from ui.components import DEFAULT_DESTINATIONS, JobRow, m3_button
from ui.pages.history import HistoryPage
from ui.pages.home import HomePage
from ui.pages.settings import SettingsPage
from ui.shell import AppShell
from ui.theme import apply_theme, register_fonts

DEFAULT_OUTPUT_DIR = Path.home() / "Documents" / "PDF-to-EPUB"
_STATUS_BY_OUTCOME = {
    "queued": "En cola",
    "running": "Procesando",
    "done": "Procesado",
    "error": "Error",
    "cancelled": "Cancelado",
}


def reveal_folder(path: Path) -> None:
    """Open the output folder in Finder without selecting an EPUB."""
    try:
        subprocess.Popen(["open", str(path)])
    except OSError:
        pass


def _collect_worker_messages(
    conn,
    process: multiprocessing.Process,
    loop: asyncio.AbstractEventLoop,
    job: JobRow,
) -> tuple[dict | None, str | None, int]:
    """Read worker messages and join the process without blocking the event loop."""
    outcome: dict | None = None
    error: str | None = None
    try:
        while True:
            kind, data = conn.recv()
            if kind == "progress":
                loop.call_soon_threadsafe(job.set_detail, data)
            elif kind == "done":
                outcome = data
            elif kind == "error":
                error = str(data)
    except EOFError:
        pass
    except (OSError, ValueError) as exc:
        error = str(exc) or exc.__class__.__name__
    finally:
        try:
            conn.close()
        except OSError:
            pass
    process.join()
    exitcode = process.exitcode if process.exitcode is not None else -1
    try:
        process.close()
    except ValueError:
        pass
    return outcome, error, exitcode


async def main(page: ft.Page) -> None:
    page.title = "EPUB-chan"
    page.window.width = 980
    page.window.height = 780
    page.window.min_width = 760
    page.window.min_height = 600

    app_settings = load_app_settings(default_settings_path())
    register_fonts(page)
    palette = apply_theme(page, app_settings.theme)
    page.bgcolor = palette.background

    file_picker = ft.FilePicker()
    history_path = default_history_path()
    history_entries: list[HistoryEntry] = load_history(history_path)
    history_lock = asyncio.Lock()
    state: dict[str, object] = {
        "output_dir": DEFAULT_OUTPUT_DIR,
        "queue": [],
        "jobs": [],
        "running": False,
        "cancel_requested": False,
        "options_was_expanded": True,
        "pending_theme_refresh": False,
    }
    ui: dict[str, object] = {}
    root_slot = ft.Container(expand=True)

    def _home() -> HomePage:
        return cast(HomePage, ui["home"])

    def _history() -> HistoryPage:
        return cast(HistoryPage, ui["history"])

    def _settings() -> SettingsPage:
        return cast(SettingsPage, ui["settings"])

    def _shell() -> AppShell:
        return cast(AppShell, ui["shell"])

    def _palette() -> Palette:
        return cast(Palette, ui["palette"])

    def set_options_expanded(expanded: bool) -> None:
        _home().set_options_expanded(expanded)

    def toggle_options(e: ft.Event[ft.Button]) -> None:
        if state["running"]:
            return
        set_options_expanded(not _home().options_expanded)
        page.update()

    def job_list() -> list[JobRow]:
        jobs = state["jobs"]
        assert isinstance(jobs, list)
        return jobs

    def refresh_clear_button() -> None:
        _home().clear_btn.disabled = not any(
            is_terminal_outcome(job.outcome) for job in job_list()
        )

    def refresh_queue_progress() -> None:
        _home().progress_text.value = queue_progress(
            job.outcome for job in job_list()
        )

    def refresh_settings_summary() -> None:
        if "settings" in ui and "home" in ui:
            _settings().set_options_summary(_home().options_summary_text())

    def on_home_options_change() -> None:
        refresh_settings_summary()
        page.update()

    def snapshot_jobs() -> list[dict[str, object]]:
        queue = state["queue"]
        assert isinstance(queue, list)
        snapshots: list[dict[str, object]] = []
        for job in job_list():
            snapshots.append(
                {
                    "pdf": job.pdf,
                    "outcome": job.outcome,
                    "status_text": _STATUS_BY_OUTCOME.get(job.outcome, "En cola"),
                    "detail": job.detail.value or "",
                    "outputs": tuple(str(path) for path in job.outputs),
                    "expanded": job.expanded,
                    "single_epub": job.single_epub,
                    "in_queue": job in queue,
                }
            )
        return snapshots

    def build_surfaces(
        new_palette: Palette,
        *,
        selected_index: int = 0,
        options_snapshot: dict[str, object] | None = None,
        options_expanded: bool = True,
        jobs_snapshot: list[dict[str, object]] | None = None,
    ) -> None:
        home = HomePage(
            page,
            new_palette,
            initial_output_dir=str(state["output_dir"]),
        )
        history_page = HistoryPage(
            page,
            new_palette,
            on_open_folder=reveal_folder,
        )
        settings_page = SettingsPage(
            page,
            new_palette,
            theme=app_settings.theme,
            on_theme_change=handle_theme_change,
            on_open_options=open_options_from_settings,
            on_choose_folder=choose_dir,
            on_open_history=open_history_from_settings,
        )
        home.pick_btn.on_click = pick_files
        home.dir_btn.on_click = choose_dir
        home.convert_btn.on_click = convert
        home.cancel_btn.on_click = request_cancel
        home.clear_btn.on_click = clear_completed
        home.options_btn.on_click = toggle_options
        history_page.clear_history_btn.on_click = ask_clear_history
        home.set_on_options_change(on_home_options_change)

        if options_snapshot is not None:
            home.apply_options_snapshot(options_snapshot)
        home.set_options_expanded(options_expanded)

        if jobs_snapshot is not None:
            new_jobs: list[JobRow] = []
            new_queue: list[JobRow] = []
            for snap in jobs_snapshot:
                job = JobRow(
                    Path(str(snap["pdf"])),
                    page,
                    palette=new_palette,
                    on_open_folder=reveal_folder,
                    outcome=str(snap["outcome"]),
                    status_text=str(snap["status_text"]),
                    detail=str(snap["detail"]),
                    outputs=tuple(str(path) for path in snap["outputs"]),  # type: ignore[union-attr]
                    expanded=bool(snap["expanded"]),
                    single_epub=bool(snap["single_epub"]),
                )
                new_jobs.append(job)
                if snap["in_queue"]:
                    new_queue.append(job)
                home.add_job(job)
            state["jobs"] = new_jobs
            state["queue"] = new_queue

        history_page.render(history_entries)
        settings_page.set_theme(app_settings.theme, disabled=bool(state["running"]))
        settings_page.set_options_summary(home.options_summary_text())
        settings_page.set_output_path(str(state["output_dir"]))
        settings_page.set_history_count(len(history_entries))

        shell = AppShell(
            page,
            new_palette,
            views=[home.container, history_page.container, settings_page.container],
            destinations=DEFAULT_DESTINATIONS,
            selected_index=selected_index,
        )
        root_slot.content = shell.root
        ui.update(
            home=home,
            history=history_page,
            settings=settings_page,
            shell=shell,
            palette=new_palette,
        )
        _home().pick_btn.disabled = False
        _home().dir_btn.disabled = False
        _home().options_btn.disabled = False
        _home().cancel_btn.disabled = True
        _home().convert_btn.disabled = not bool(state["queue"])
        refresh_clear_button()
        refresh_queue_progress()

    def rebuild_ui(new_palette: Palette, selected_index: int | None = None) -> None:
        old_home = _home()
        old_shell = _shell()
        jobs_snapshot = snapshot_jobs()
        options_snapshot = old_home.options_snapshot()
        options_expanded = old_home.options_expanded
        index = old_shell.selected_index if selected_index is None else selected_index
        build_surfaces(
            new_palette,
            selected_index=index,
            options_snapshot=options_snapshot,
            options_expanded=options_expanded,
            jobs_snapshot=jobs_snapshot,
        )

    def handle_theme_change(preference: str) -> None:
        nonlocal app_settings
        if state["running"]:
            return
        if preference not in ("system", "light", "dark"):
            preference = "system"
        app_settings = AppSettings(theme=preference)
        save_app_settings(default_settings_path(), app_settings)
        new_palette = apply_theme(page, preference)
        rebuild_ui(new_palette)
        page.update()

    def on_brightness_change(e: object = None) -> None:
        if app_settings.theme != "system":
            return
        if state["running"]:
            state["pending_theme_refresh"] = True
            return
        new_palette = apply_theme(page, "system")
        rebuild_ui(new_palette)
        page.update()

    def open_options_from_settings(e: object = None) -> None:
        if state["running"]:
            return
        shell = _shell()
        if shell.selected_index != 0:
            shell.select(0)
        _home().set_options_expanded(True)
        page.update()

    def open_history_from_settings(e: object = None) -> None:
        shell = _shell()
        if shell.selected_index != 1:
            shell.select(1)

    def clear_completed(e: ft.Event[ft.Button]) -> None:
        queue = state["queue"]
        assert isinstance(queue, list)
        jobs = job_list()
        finished = [job for job in jobs if is_terminal_outcome(job.outcome)]
        if not finished:
            return
        home = _home()
        for job in finished:
            jobs.remove(job)
            home.remove_job(job)
            if job in queue:
                queue.remove(job)
        home.refresh_empty()
        refresh_clear_button()
        refresh_queue_progress()
        page.update()

    def request_cancel(e: ft.Event[ft.Button]) -> None:
        if not state["running"] or state["cancel_requested"]:
            return
        state["cancel_requested"] = True
        home = _home()
        home.cancel_btn.disabled = True
        home.cancel_btn.content = "Cancelando…"
        queue = state["queue"]
        assert isinstance(queue, list)
        for job in job_list():
            if job.outcome != "queued":
                continue
            if job in queue:
                queue.remove(job)
            job.set_detail("Cancelado antes de empezar")
            job.set_status("Cancelado", "cancelled")
        refresh_clear_button()
        refresh_queue_progress()
        page.update()

    async def confirm_clear_history(e: ft.Event[ft.Button]) -> None:
        nonlocal history_entries
        async with history_lock:
            history_entries = []
            _history().render(history_entries)
            _settings().set_history_count(0)
            page.update()
            await asyncio.to_thread(save_history, history_path, history_entries)
        page.pop_dialog()
        page.update()

    def ask_clear_history(e: ft.Event[ft.Button]) -> None:
        if not history_entries:
            return
        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text("Vaciar historial"),
            content=ft.Text(
                "Se borrarán todas las conversiones del historial. "
                "Los archivos EPUB no se eliminan del disco."
            ),
            actions=[
                m3_button(
                    "Cancelar",
                    palette=_palette(),
                    tone="text",
                    on_click=lambda ev: page.pop_dialog(),
                ),
                m3_button(
                    "Vaciar",
                    palette=_palette(),
                    tone="filled",
                    on_click=confirm_clear_history,
                ),
            ],
            actions_alignment=ft.MainAxisAlignment.END,
        )
        page.show_dialog(dialog)

    async def pick_files(e: ft.Event[ft.Button]) -> None:
        if state["running"]:
            return
        files = await file_picker.pick_files(
            dialog_title="Elegir PDFs",
            file_type=ft.FilePickerFileType.CUSTOM,
            allowed_extensions=["pdf"],
            allow_multiple=True,
        )
        added = 0
        queue = state["queue"]
        assert isinstance(queue, list)
        jobs = job_list()
        home = _home()
        palette_now = _palette()
        for picked in files or []:
            if not picked.path:
                continue
            job = JobRow(
                Path(picked.path),
                page,
                palette=palette_now,
                on_open_folder=reveal_folder,
            )
            queue.append(job)
            jobs.append(job)
            home.add_job(job)
            added += 1
        if added:
            home.empty_state.visible = False
            home.convert_btn.disabled = False
            refresh_clear_button()
            refresh_queue_progress()
        page.update()

    async def choose_dir(e: ft.Event[ft.Button]) -> None:
        if state["running"]:
            return
        current = state["output_dir"]
        assert isinstance(current, Path)
        picked = await file_picker.get_directory_path(
            dialog_title="Carpeta de salida",
            initial_directory=str(current),
        )
        if picked:
            state["output_dir"] = Path(picked)
            _home().set_output_path(picked)
            _settings().set_output_path(picked)
            page.update()

    async def convert(e: ft.Event[ft.Button]) -> None:
        nonlocal history_entries
        if state["running"]:
            return
        queue = state["queue"]
        assert isinstance(queue, list)
        pending_jobs = [job for job in queue if isinstance(job, JobRow)]
        if not pending_jobs:
            return

        home = _home()
        settings_page = _settings()
        state["running"] = True
        state["cancel_requested"] = False
        state["options_was_expanded"] = bool(home.options_expanded)
        set_options_expanded(False)
        home.options_btn.disabled = True
        home.convert_btn.disabled = True
        home.pick_btn.disabled = True
        home.dir_btn.disabled = True
        home.cancel_btn.content = "Cancelar"
        home.cancel_btn.disabled = False
        settings_page.set_theme_enabled(False)
        for job in pending_jobs:
            if job.single_cb is not None:
                job.single_cb.disabled = True
        page.update()

        settings = UiSettings(
            split_mode=(
                home.mode_dd.value
                if home.mode_dd.value in ("auto", "book", "webnovel")
                else "auto"
            ),
            split_chapters=parse_int(home.split_field.value, 100, minimum=0),
            image_quality=parse_int(
                home.quality_field.value, 85, minimum=1, maximum=100
            ),
            auto_cover=bool(home.cover_cb.value),
            strict_chapters=bool(home.strict_cb.value),
        )
        output_dir = state["output_dir"]
        assert isinstance(output_dir, Path)
        output_dir.mkdir(parents=True, exist_ok=True)
        loop = asyncio.get_running_loop()
        workers = resolve_parallel_jobs(home.parallel_dd.value)
        semaphore = asyncio.Semaphore(workers)

        async def convert_job(job: JobRow) -> None:
            nonlocal history_entries
            async with semaphore:
                if state["cancel_requested"] or job.outcome == "cancelled":
                    if job.outcome != "cancelled":
                        job.set_detail("Cancelado antes de empezar")
                        job.set_status("Cancelado", "cancelled")
                        refresh_clear_button()
                        refresh_queue_progress()
                        page.update()
                    return
                job.set_status("Procesando", "running")
                job.set_detail("Preparando conversión…")
                workdir = Path(tempfile.mkdtemp(prefix="pdf-to-epub-"))
                job_settings = with_single_epub(settings, job.single_epub)
                payload = build_job_payload(
                    job.pdf, output_dir, workdir, job_settings
                )
                ctx = multiprocessing.get_context("spawn")
                parent_conn, child_conn = ctx.Pipe(duplex=False)
                process = ctx.Process(
                    target=run_job,
                    args=(payload, child_conn),
                    daemon=True,
                )

                try:
                    process.start()
                    child_conn.close()
                    outcome, error, exitcode = await asyncio.to_thread(
                        _collect_worker_messages,
                        parent_conn,
                        process,
                        loop,
                        job,
                    )
                    if error is not None:
                        raise RuntimeError(error)
                    if outcome is None:
                        raise RuntimeError(
                            "El proceso de conversión terminó sin resultado "
                            f"(código {exitcode})"
                        )
                    outputs = [Path(path) for path in outcome.get("outputs", [])]
                    for path in outputs:
                        job.add_output(path)
                    summary = str(outcome.get("summary") or "Sin resultados")
                    job.set_detail(summary)
                    job.set_status("Procesado", "done")
                    entry = HistoryEntry(
                        pdf_name=job.pdf.name,
                        pdf_path=str(job.pdf),
                        outputs=tuple(str(path) for path in outputs),
                        completed_at=datetime.now()
                        .astimezone()
                        .isoformat(timespec="seconds"),
                        summary=summary,
                    )
                    async with history_lock:
                        history_entries = add_history_entry(history_entries, entry)
                        _history().prepend(entry)
                        _settings().set_history_count(len(history_entries))
                        refresh_clear_button()
                        refresh_queue_progress()
                        page.update()
                        await asyncio.to_thread(
                            save_history, history_path, history_entries
                        )
                except Exception as exc:  # noqa: BLE001 - any pipeline failure is shown in the row
                    job.set_status("Error", "error")
                    job.set_detail(str(exc) or exc.__class__.__name__)
                    refresh_clear_button()
                    refresh_queue_progress()
                    page.update()
                finally:
                    try:
                        parent_conn.close()
                    except OSError:
                        pass
                    try:
                        child_conn.close()
                    except OSError:
                        pass
                    shutil.rmtree(workdir, ignore_errors=True)

        await asyncio.gather(*(convert_job(job) for job in pending_jobs))

        queue.clear()
        state["running"] = False
        state["cancel_requested"] = False
        home = _home()
        home.options_btn.disabled = False
        set_options_expanded(bool(state["options_was_expanded"]))
        home.cancel_btn.disabled = True
        home.cancel_btn.content = "Cancelar"
        home.convert_btn.disabled = True
        home.pick_btn.disabled = False
        home.dir_btn.disabled = False
        _settings().set_theme_enabled(True)
        refresh_clear_button()
        refresh_queue_progress()
        page.update()
        if state.pop("pending_theme_refresh", False):
            rebuild_ui(apply_theme(page, "system"))
            page.update()

    build_surfaces(palette, selected_index=0)
    page.on_platform_brightness_change = on_brightness_change
    page.padding = 0
    page.add(ft.SafeArea(expand=True, content=root_slot))
    page.update()
    await page.window.wait_until_ready_to_show()
    await page.window.center()


if __name__ == "__main__":
    ft.run(main)
