"""Flet desktop app for the PDF -> EPUB converter (macOS, local-first)."""

from __future__ import annotations

import asyncio
import multiprocessing
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

import flet as ft
from app_logic import (
    HistoryEntry,
    UiSettings,
    add_history_entry,
    auto_parallel_jobs,
    default_history_path,
    default_settings_path,
    format_history_date,
    is_terminal_outcome,
    load_app_settings,
    load_history,
    parse_int,
    queue_progress,
    resolve_parallel_jobs,
    save_history,
    with_single_epub,
)
from conversion_worker import build_job_payload, run_job
from ui.theme import apply_theme, register_fonts

DEFAULT_OUTPUT_DIR = Path.home() / "Documents" / "PDF-to-EPUB"
IDLE = ft.Colors.ON_SURFACE_VARIANT
WORKING = ft.Colors.PRIMARY
DONE = ft.Colors.TERTIARY
FAILED = ft.Colors.ERROR


class ConversionRow:
    """Compact one-line conversion card with an inline expandable detail panel."""

    def __init__(
        self,
        page: ft.Page,
        title: str,
        *,
        outcome: str = "queued",
        status_text: str = "En cola",
        color: str | ft.Colors = IDLE,
        detail: str = "",
        date_text: str | None = None,
        outputs: tuple[str, ...] | list[str] = (),
        expanded: bool = False,
        single_epub: bool | None = None,
    ) -> None:
        self.page = page
        self.outcome = outcome
        self.expanded = expanded
        self.outputs = [Path(path) for path in outputs]
        self.single_epub = bool(single_epub) if single_epub is not None else False

        self.status_text = ft.Text(
            status_text,
            size=12,
            weight=ft.FontWeight.W_600,
            color=color,
        )
        self.status_ring = ft.ProgressRing(
            width=12,
            height=12,
            stroke_width=2,
            color=color,
            visible=outcome == "running",
        )
        self.status_box = ft.Container(
            padding=ft.Padding.symmetric(horizontal=10, vertical=4),
            border_radius=999,
            bgcolor=ft.Colors.with_opacity(0.14, color),
            content=ft.Row(
                spacing=6,
                tight=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[self.status_ring, self.status_text],
            ),
        )

        icon_box = ft.Container(
            width=36,
            height=36,
            border_radius=10,
            bgcolor=ft.Colors.with_opacity(0.06, ft.Colors.ON_SURFACE),
            alignment=ft.Alignment.CENTER,
            on_click=self.toggle_expanded,
            content=ft.Icon(
                ft.Icons.DESCRIPTION,
                size=18,
                color=ft.Colors.ON_SURFACE_VARIANT,
            ),
        )
        title_text = ft.Text(
            title,
            size=14,
            weight=ft.FontWeight.W_600,
            expand=True,
            max_lines=1,
            overflow=ft.TextOverflow.ELLIPSIS,
            tooltip=title,
        )
        title_container = ft.Container(
            content=title_text,
            expand=True,
            on_click=self.toggle_expanded,
        )

        self.folder_btn = ft.IconButton(
            icon=ft.Icons.FOLDER,
            icon_size=18,
            tooltip="Abrir carpeta de salida",
            visible=bool(self.outputs),
            bgcolor=ft.Colors.with_opacity(0.08, ft.Colors.ON_SURFACE),
            on_click=self._open_folder,
        )
        self.chevron_btn = ft.IconButton(
            icon=ft.Icons.EXPAND_LESS if expanded else ft.Icons.EXPAND_MORE,
            icon_size=20,
            tooltip="Ocultar detalles" if expanded else "Ver detalles",
            on_click=self.toggle_expanded,
        )
        self.single_cb: ft.Checkbox | None = None
        if single_epub is not None:
            self.single_cb = ft.Checkbox(
                label="Sin partes",
                value=self.single_epub,
                visual_density=ft.VisualDensity.COMPACT,
                label_style=ft.TextStyle(size=12),
                tooltip=(
                    "Convertir este PDF en un único EPUB (sin trocear en partes) "
                    "aunque «Capítulos por parte» sea mayor que 0"
                ),
                on_change=self._on_single_change,
            )
        row_controls: list[ft.Control] = [icon_box, title_container]
        if self.single_cb is not None:
            row_controls.append(self.single_cb)
        row_controls.extend([self.status_box, self.folder_btn, self.chevron_btn])

        self.date_text = ft.Text(
            date_text or "",
            size=12,
            color=ft.Colors.ON_SURFACE_VARIANT,
            visible=bool(date_text),
        )
        self.detail = ft.Text(
            detail,
            size=12,
            color=ft.Colors.ON_SURFACE_VARIANT,
            selectable=True,
        )
        self.outputs_col = ft.Column(spacing=4)
        for path in self.outputs:
            self._append_output_row(path)
        self.detail_container = ft.Container(
            visible=expanded,
            padding=ft.Padding.only(left=46, right=4, top=4, bottom=2),
            content=ft.Column(
                spacing=6,
                tight=True,
                controls=[self.date_text, self.detail, self.outputs_col],
            ),
        )
        self.container = ft.Container(
            padding=ft.Padding.symmetric(horizontal=12, vertical=8),
            border_radius=12,
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
            border=ft.Border.all(
                1, ft.Colors.with_opacity(0.08, ft.Colors.ON_SURFACE)
            ),
            content=ft.Column(
                spacing=4,
                tight=True,
                controls=[
                    ft.Row(
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=row_controls,
                    ),
                    self.detail_container,
                ],
            ),
        )

    def _append_output_row(self, path: Path) -> None:
        self.outputs_col.controls.append(
            ft.Row(
                spacing=6,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Icon(ft.Icons.CHECK_CIRCLE, size=16, color=DONE),
                    ft.Text(
                        path.name,
                        size=12,
                        selectable=True,
                        expand=True,
                        max_lines=1,
                        overflow=ft.TextOverflow.ELLIPSIS,
                        tooltip=str(path),
                    ),
                ],
            )
        )

    def _on_single_change(self, e: ft.Event[ft.Checkbox]) -> None:
        self.single_epub = bool(e.control.value)

    def _open_folder(self, e: object) -> None:
        if self.outputs:
            reveal_folder(self.outputs[0].parent)

    def set_expanded(self, expanded: bool) -> None:
        self.expanded = expanded
        self.detail_container.visible = expanded
        self.chevron_btn.icon = (
            ft.Icons.EXPAND_LESS if expanded else ft.Icons.EXPAND_MORE
        )
        self.chevron_btn.tooltip = (
            "Ocultar detalles" if expanded else "Ver detalles"
        )

    def toggle_expanded(self, e: object = None) -> None:
        self.set_expanded(not self.expanded)
        self.page.update()

    def set_status(
        self,
        text: str,
        color: str | ft.Colors,
        outcome: str,
    ) -> None:
        self.outcome = outcome
        self.status_text.value = text
        self.status_text.color = color
        self.status_box.bgcolor = ft.Colors.with_opacity(0.14, color)
        self.status_ring.color = color
        self.status_ring.visible = outcome == "running"
        self.detail.color = (
            FAILED if outcome == "error" else ft.Colors.ON_SURFACE_VARIANT
        )
        if outcome == "error":
            self.set_expanded(True)
        if self.single_cb is not None and outcome != "queued":
            self.single_cb.disabled = True
        self.page.update()

    def set_detail(self, text: str) -> None:
        self.detail.value = text
        self.page.update()

    def add_output(self, path: Path) -> None:
        self.outputs.append(path)
        self._append_output_row(path)
        self.folder_btn.visible = True
        self.page.update()


class JobRow(ConversionRow):
    """One queued PDF and its UI controls."""

    def __init__(self, pdf: Path, page: ft.Page) -> None:
        super().__init__(
            page,
            pdf.name,
            outcome="queued",
            status_text="En cola",
            color=IDLE,
            detail="Esperando turno…",
            single_epub=False,
        )
        self.pdf = pdf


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
    }

    title = ft.Text("EPUB-chan", size=26, weight=ft.FontWeight.BOLD)
    output_text = ft.Text(
        str(DEFAULT_OUTPUT_DIR),
        size=12,
        color=ft.Colors.ON_SURFACE_VARIANT,
        selectable=True,
        expand=True,
        max_lines=1,
        overflow=ft.TextOverflow.ELLIPSIS,
        tooltip=str(DEFAULT_OUTPUT_DIR),
    )

    mode_dd = ft.Dropdown(
        label="Modo de capítulos",
        value="auto",
        width=240,
        options=[
            ft.DropdownOption(key="auto", text="Automático (recomendado)"),
            ft.DropdownOption(key="book", text="Libro"),
            ft.DropdownOption(key="webnovel", text="Web novel"),
        ],
    )
    split_field = ft.TextField(
        label="Capítulos por parte (0 = sin trocear)",
        value="100",
        width=280,
        keyboard_type=ft.KeyboardType.NUMBER,
    )
    quality_field = ft.TextField(
        label="Calidad de imagen (1–100)",
        value="85",
        width=220,
        keyboard_type=ft.KeyboardType.NUMBER,
    )
    cover_cb = ft.Checkbox(label="Portada automática", value=True)
    strict_cb = ft.Checkbox(label="Estricto de capítulos", value=False)
    parallel_dd = ft.Dropdown(
        label="Conversiones en paralelo",
        value="auto",
        width=240,
        options=[
            ft.DropdownOption(key="auto", text=f"Automático ({auto_parallel_jobs()})"),
            ft.DropdownOption(key="1", text="1 (secuencial)"),
            ft.DropdownOption(key="2", text="2"),
            ft.DropdownOption(key="3", text="3"),
        ],
    )

    pick_btn = ft.Button("Elegir PDFs", icon=ft.Icons.UPLOAD_FILE)
    dir_btn = ft.Button("Cambiar carpeta", icon=ft.Icons.FOLDER_OPEN)
    convert_btn = ft.FilledButton("Convertir", icon=ft.Icons.PICTURE_AS_PDF, disabled=True)
    cancel_btn = ft.Button("Cancelar", icon=ft.Icons.CANCEL, disabled=True)
    clear_btn = ft.TextButton(
        "Limpiar completados",
        icon=ft.Icons.DELETE_SWEEP,
        disabled=True,
    )

    jobs_col = ft.Column(spacing=8, scroll=ft.ScrollMode.AUTO, expand=True)
    progress_text = ft.Text(
        "0/0",
        size=14,
        weight=ft.FontWeight.BOLD,
        color=ft.Colors.ON_SURFACE_VARIANT,
    )
    empty_note = ft.Text(
        "Elige uno o varios PDF para empezar.",
        size=13,
        color=ft.Colors.ON_SURFACE_VARIANT,
    )
    history_col = ft.Column(spacing=8, scroll=ft.ScrollMode.AUTO, expand=True)
    history_empty = ft.Text(
        "Aún no hay conversiones.",
        size=13,
        color=ft.Colors.ON_SURFACE_VARIANT,
    )
    clear_history_btn = ft.TextButton(
        "Vaciar historial",
        icon=ft.Icons.DELETE_FOREVER,
        disabled=True,
    )
    options_body = ft.Column(
        spacing=10,
        controls=[
            ft.Row(
                spacing=12,
                wrap=True,
                controls=[mode_dd, split_field, quality_field],
            ),
            ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Row(
                        spacing=18,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        controls=[cover_cb, strict_cb],
                    ),
                    parallel_dd,
                ],
            ),
        ],
    )
    options_btn = ft.FilledTonalButton(
        "Opciones",
        icon=ft.Icons.EXPAND_LESS,
        style=ft.ButtonStyle(
            padding=ft.Padding.symmetric(horizontal=12, vertical=2),
            visual_density=ft.VisualDensity.COMPACT,
            icon_size=16,
            text_style=ft.TextStyle(size=13),
        ),
    )
    options_panel = ft.Container(
        padding=14,
        border_radius=12,
        bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
        border=ft.Border.all(
            1, ft.Colors.with_opacity(0.08, ft.Colors.ON_SURFACE)
        ),
        content=options_body,
    )

    def set_options_expanded(expanded: bool) -> None:
        options_body.visible = expanded
        options_panel.visible = expanded
        options_btn.icon = ft.Icons.EXPAND_LESS if expanded else ft.Icons.EXPAND_MORE

    def toggle_options(e: ft.Event[ft.Button]) -> None:
        if state["running"]:
            return
        set_options_expanded(not options_body.visible)
        page.update()

    def job_list() -> list[JobRow]:
        jobs = state["jobs"]
        assert isinstance(jobs, list)
        return jobs

    def refresh_clear_button() -> None:
        clear_btn.disabled = not any(
            is_terminal_outcome(job.outcome) for job in job_list()
        )

    def refresh_queue_progress() -> None:
        progress_text.value = queue_progress(job.outcome for job in job_list())

    def build_history_card(entry: HistoryEntry) -> ft.Container:
        return ConversionRow(
            page,
            entry.pdf_name,
            outcome="done",
            status_text="Hecho",
            color=DONE,
            detail=entry.summary,
            date_text=f"Convertido: {format_history_date(entry.completed_at)}",
            outputs=entry.outputs,
        ).container

    def render_history() -> None:
        history_col.controls.clear()
        for entry in history_entries:
            history_col.controls.append(build_history_card(entry))
        history_empty.visible = not history_entries
        clear_history_btn.disabled = not history_entries

    def prepend_history_card(entry: HistoryEntry) -> None:
        history_col.controls.insert(0, build_history_card(entry))
        history_empty.visible = False
        clear_history_btn.disabled = False

    def clear_completed(e: ft.Event[ft.TextButton]) -> None:
        queue = state["queue"]
        assert isinstance(queue, list)
        jobs = job_list()
        finished = [job for job in jobs if is_terminal_outcome(job.outcome)]
        if not finished:
            return
        for job in finished:
            jobs.remove(job)
            if job.container in jobs_col.controls:
                jobs_col.controls.remove(job.container)
            if job in queue:
                queue.remove(job)
        empty_note.visible = not jobs
        refresh_clear_button()
        refresh_queue_progress()
        page.update()

    def request_cancel(e: ft.Event[ft.Button]) -> None:
        if not state["running"] or state["cancel_requested"]:
            return
        state["cancel_requested"] = True
        cancel_btn.disabled = True
        cancel_btn.content = "Cancelando…"
        queue = state["queue"]
        assert isinstance(queue, list)
        for job in job_list():
            if job.outcome != "queued":
                continue
            if job in queue:
                queue.remove(job)
            job.set_detail("Cancelado antes de empezar")
            job.set_status("Cancelado", IDLE, "cancelled")
        refresh_clear_button()
        refresh_queue_progress()
        page.update()

    async def confirm_clear_history(e: ft.Event[ft.FilledButton]) -> None:
        nonlocal history_entries
        async with history_lock:
            history_entries = []
            render_history()
            page.update()
            await asyncio.to_thread(save_history, history_path, history_entries)
        page.pop_dialog()
        page.update()

    def ask_clear_history(e: ft.Event[ft.TextButton]) -> None:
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
                ft.TextButton(
                    "Cancelar",
                    on_click=lambda ev: page.pop_dialog(),
                ),
                ft.FilledButton("Vaciar", on_click=confirm_clear_history),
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
        for picked in files or []:
            if not picked.path:
                continue
            job = JobRow(Path(picked.path), page)
            queue.append(job)
            jobs.append(job)
            jobs_col.controls.append(job.container)
            added += 1
        if added:
            empty_note.visible = False
            convert_btn.disabled = False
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
            output_text.value = picked
            output_text.tooltip = picked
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

        state["running"] = True
        state["cancel_requested"] = False
        state["options_was_expanded"] = bool(options_body.visible)
        set_options_expanded(False)
        options_btn.disabled = True
        convert_btn.disabled = True
        pick_btn.disabled = True
        dir_btn.disabled = True
        cancel_btn.content = "Cancelar"
        cancel_btn.disabled = False
        for job in pending_jobs:
            if job.single_cb is not None:
                job.single_cb.disabled = True
        page.update()

        settings = UiSettings(
            split_mode=mode_dd.value if mode_dd.value in ("auto", "book", "webnovel") else "auto",
            split_chapters=parse_int(split_field.value, 100, minimum=0),
            image_quality=parse_int(quality_field.value, 85, minimum=1, maximum=100),
            auto_cover=bool(cover_cb.value),
            strict_chapters=bool(strict_cb.value),
        )
        output_dir = state["output_dir"]
        assert isinstance(output_dir, Path)
        output_dir.mkdir(parents=True, exist_ok=True)
        loop = asyncio.get_running_loop()
        workers = resolve_parallel_jobs(parallel_dd.value)
        semaphore = asyncio.Semaphore(workers)

        async def convert_job(job: JobRow) -> None:
            nonlocal history_entries
            async with semaphore:
                if state["cancel_requested"] or job.outcome == "cancelled":
                    if job.outcome != "cancelled":
                        job.set_detail("Cancelado antes de empezar")
                        job.set_status("Cancelado", IDLE, "cancelled")
                        refresh_clear_button()
                        refresh_queue_progress()
                        page.update()
                    return
                job.set_status("Procesando", WORKING, "running")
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
                            f"El proceso de conversión terminó sin resultado (código {exitcode})"
                        )
                    outputs = [Path(path) for path in outcome.get("outputs", [])]
                    for path in outputs:
                        job.add_output(path)
                    summary = str(outcome.get("summary") or "Sin resultados")
                    job.set_detail(summary)
                    job.set_status("Hecho", DONE, "done")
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
                        prepend_history_card(entry)
                        refresh_clear_button()
                        refresh_queue_progress()
                        page.update()
                        await asyncio.to_thread(
                            save_history, history_path, history_entries
                        )
                except Exception as exc:  # noqa: BLE001 - any pipeline failure is shown in the row
                    job.set_status("Error", FAILED, "error")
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
        options_btn.disabled = False
        set_options_expanded(bool(state["options_was_expanded"]))
        cancel_btn.disabled = True
        cancel_btn.content = "Cancelar"
        convert_btn.disabled = True
        pick_btn.disabled = False
        dir_btn.disabled = False
        refresh_clear_button()
        refresh_queue_progress()
        page.update()

    pick_btn.on_click = pick_files
    dir_btn.on_click = choose_dir
    convert_btn.on_click = convert
    cancel_btn.on_click = request_cancel
    clear_btn.on_click = clear_completed
    clear_history_btn.on_click = ask_clear_history
    options_btn.on_click = toggle_options

    actions_row = ft.Row(
        spacing=10,
        wrap=True,
        expand=True,
        controls=[pick_btn, dir_btn, convert_btn, cancel_btn],
    )
    buttons_row = ft.Row(
        spacing=10,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        controls=[actions_row, options_btn],
    )
    folder_row = ft.Container(
        padding=ft.Padding.symmetric(horizontal=12, vertical=10),
        border_radius=12,
        bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
        border=ft.Border.all(1, ft.Colors.with_opacity(0.08, ft.Colors.ON_SURFACE)),
        content=ft.Row(
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Icon(
                    ft.Icons.FOLDER_OPEN,
                    size=16,
                    color=ft.Colors.ON_SURFACE_VARIANT,
                ),
                ft.Text(
                    "Carpeta de salida:",
                    size=12,
                    color=ft.Colors.ON_SURFACE_VARIANT,
                ),
                output_text,
            ],
        ),
    )
    jobs_card = ft.Container(
        padding=14,
        border_radius=12,
        bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
        expand=True,
        content=ft.Column(
            spacing=8,
            expand=True,
            controls=[
                ft.Row(
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Text(
                            "Cola de conversión",
                            size=14,
                            weight=ft.FontWeight.BOLD,
                            expand=True,
                        ),
                        progress_text,
                        clear_btn,
                    ],
                ),
                empty_note,
                jobs_col,
            ],
        ),
    )
    history_card = ft.Container(
        padding=14,
        border_radius=12,
        bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
        expand=True,
        content=ft.Column(
            spacing=8,
            expand=True,
            controls=[
                ft.Row(
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Text(
                            "Historial de conversiones",
                            size=18,
                            weight=ft.FontWeight.BOLD,
                            expand=True,
                        ),
                        clear_history_btn,
                    ],
                ),
                history_empty,
                history_col,
            ],
        ),
    )

    home_view = ft.Column(
        expand=True,
        spacing=12,
        controls=[title, buttons_row, options_panel, folder_row, jobs_card],
    )
    history_view = ft.Column(
        expand=True,
        spacing=12,
        visible=False,
        controls=[history_card],
    )

    def switch_tab(e: ft.Event[ft.NavigationRail]) -> None:
        index = e.control.selected_index
        home_view.visible = index == 0
        history_view.visible = index == 1
        page.update()

    nav_rail = ft.NavigationRail(
        selected_index=0,
        label_type=ft.NavigationRailLabelType.ALL,
        min_width=64,
        group_alignment=0.0,
        on_change=switch_tab,
        destinations=[
            ft.NavigationRailDestination(
                icon=ft.Icons.HOME_OUTLINED,
                selected_icon=ft.Icons.HOME,
                label="Inicio",
            ),
            ft.NavigationRailDestination(
                icon=ft.Icons.HISTORY,
                selected_icon=ft.Icons.HISTORY,
                label="Historial",
            ),
        ],
    )

    render_history()
    refresh_queue_progress()
    page.padding = 20
    page.add(
        ft.SafeArea(
            expand=True,
            content=ft.Row(
                expand=True,
                spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.STRETCH,
                controls=[
                    nav_rail,
                    ft.VerticalDivider(width=1),
                    home_view,
                    history_view,
                ],
            ),
        )
    )
    page.update()
    await page.window.wait_until_ready_to_show()
    await page.window.center()


if __name__ == "__main__":
    ft.run(main)
