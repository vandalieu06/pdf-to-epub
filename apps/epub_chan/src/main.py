"""Flet desktop app for the PDF -> EPUB converter (macOS, local-first)."""

from __future__ import annotations

import asyncio
import shutil
import subprocess
import tempfile
from pathlib import Path

import flet as ft
from app_logic import UiSettings, build_options, job_outputs, job_summary, parse_int

from pdf_to_epub.core.pipeline import run_split

DEFAULT_OUTPUT_DIR = Path.home() / "Documents" / "PDF-to-EPUB"
IDLE = ft.Colors.ON_SURFACE_VARIANT
WORKING = ft.Colors.PRIMARY
DONE = ft.Colors.TERTIARY
FAILED = ft.Colors.ERROR


class JobRow:
    """One queued PDF and its UI controls."""

    def __init__(self, pdf: Path, page: ft.Page) -> None:
        self.pdf = pdf
        self.page = page
        self.status = ft.Text("En cola", size=13, weight=ft.FontWeight.BOLD, color=IDLE)
        self.detail = ft.Text(
            "Esperando turno…",
            size=12,
            color=ft.Colors.ON_SURFACE_VARIANT,
            selectable=True,
        )
        self.outputs_col = ft.Column(spacing=4)
        self.actions_col = ft.Column(
            spacing=4,
            horizontal_alignment=ft.CrossAxisAlignment.END,
        )
        self.container = ft.Container(
            padding=12,
            border_radius=10,
            bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
            content=ft.Row(
                spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Column(
                        spacing=4,
                        expand=True,
                        controls=[
                            ft.Row(
                                spacing=8,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=[
                                    ft.Icon(
                                        ft.Icons.DESCRIPTION,
                                        size=18,
                                        color=ft.Colors.ON_SURFACE_VARIANT,
                                    ),
                                    ft.Text(
                                        pdf.name,
                                        size=14,
                                        weight=ft.FontWeight.W_600,
                                        expand=True,
                                    ),
                                ],
                            ),
                            self.detail,
                            self.outputs_col,
                        ],
                    ),
                    ft.Column(
                        spacing=6,
                        tight=True,
                        horizontal_alignment=ft.CrossAxisAlignment.END,
                        controls=[self.status, self.actions_col],
                    ),
                ],
            ),
        )

    def set_status(self, text: str, color: str | ft.Colors) -> None:
        self.status.value = text
        self.status.color = color
        self.page.update()

    def set_detail(self, text: str) -> None:
        self.detail.value = text
        self.page.update()

    def add_output(self, path: Path) -> None:
        button = ft.TextButton(
            "Mostrar en Finder",
            icon=ft.Icons.FOLDER,
            on_click=lambda e, p=path: reveal_in_finder(p),
        )
        self.outputs_col.controls.append(
            ft.Row(
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Icon(ft.Icons.CHECK_CIRCLE, size=18, color=DONE),
                    ft.Text(path.name, size=13, selectable=True, expand=True),
                ],
            )
        )
        self.actions_col.controls.append(button)
        self.page.update()


def reveal_in_finder(path: Path) -> None:
    """Reveal a generated EPUB in Finder (macOS `open -R`)."""
    try:
        subprocess.Popen(["open", "-R", str(path)])
    except OSError:
        pass


def main(page: ft.Page) -> None:
    page.title = "EPUB-chan"
    page.window.width = 980
    page.window.height = 780
    page.window.min_width = 760
    page.window.min_height = 600

    file_picker = ft.FilePicker()
    state: dict[str, object] = {
        "output_dir": DEFAULT_OUTPUT_DIR,
        "queue": [],
        "running": False,
    }

    title = ft.Text("EPUB-chan", size=26, weight=ft.FontWeight.BOLD)
    subtitle = ft.Text(
        "Convierte libros PDF a EPUB en local, sin servidor.",
        size=13,
        color=ft.Colors.ON_SURFACE_VARIANT,
    )
    output_text = ft.Text(
        str(DEFAULT_OUTPUT_DIR),
        size=12,
        color=ft.Colors.ON_SURFACE_VARIANT,
        selectable=True,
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

    pick_btn = ft.Button("Elegir PDFs", icon=ft.Icons.UPLOAD_FILE)
    dir_btn = ft.Button("Cambiar carpeta", icon=ft.Icons.FOLDER_OPEN)
    convert_btn = ft.FilledButton("Convertir", icon=ft.Icons.PICTURE_AS_PDF, disabled=True)

    jobs_col = ft.Column(spacing=8, scroll=ft.ScrollMode.AUTO, expand=True)
    empty_note = ft.Text(
        "Elige uno o varios PDF para empezar.",
        size=13,
        color=ft.Colors.ON_SURFACE_VARIANT,
    )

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
        for picked in files or []:
            if not picked.path:
                continue
            job = JobRow(Path(picked.path), page)
            queue = state["queue"]
            assert isinstance(queue, list)
            queue.append(job)
            jobs_col.controls.append(job.container)
            added += 1
        if added:
            empty_note.visible = False
            convert_btn.disabled = False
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
            page.update()

    async def convert(e: ft.Event[ft.Button]) -> None:
        if state["running"]:
            return
        queue = state["queue"]
        assert isinstance(queue, list)
        jobs = [job for job in queue if isinstance(job, JobRow)]
        if not jobs:
            return

        state["running"] = True
        convert_btn.disabled = True
        pick_btn.disabled = True
        dir_btn.disabled = True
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

        for job in jobs:
            job.set_status("Procesando", WORKING)
            job.set_detail("Preparando conversión…")
            workdir = Path(tempfile.mkdtemp(prefix="pdf-to-epub-"))
            options = build_options(job.pdf, output_dir, workdir, settings)

            def progress(message: str, row: JobRow = job) -> None:
                loop.call_soon_threadsafe(row.set_detail, message)

            try:
                reports = await asyncio.to_thread(run_split, options, progress=progress)
                outputs = job_outputs(reports)
                for path in outputs:
                    job.add_output(path)
                job.set_detail(job_summary(reports))
                job.set_status("Hecho", DONE)
            except Exception as exc:  # noqa: BLE001 - any pipeline failure is shown in the row
                job.set_status("Error", FAILED)
                job.set_detail(str(exc) or exc.__class__.__name__)
            finally:
                shutil.rmtree(workdir, ignore_errors=True)

        queue.clear()
        state["running"] = False
        convert_btn.disabled = True
        pick_btn.disabled = False
        dir_btn.disabled = False
        page.update()

    pick_btn.on_click = pick_files
    dir_btn.on_click = choose_dir
    convert_btn.on_click = convert

    header = ft.Column(spacing=2, controls=[title, subtitle])
    buttons_row = ft.Row(spacing=10, wrap=True, controls=[pick_btn, dir_btn, convert_btn])
    options_card = ft.Container(
        padding=14,
        border_radius=12,
        bgcolor=ft.Colors.SURFACE_CONTAINER_HIGHEST,
        content=ft.Column(
            spacing=10,
            controls=[
                ft.Text("Opciones", size=14, weight=ft.FontWeight.BOLD),
                ft.Row(spacing=12, wrap=True, controls=[mode_dd, split_field, quality_field]),
                ft.Row(spacing=18, wrap=True, controls=[cover_cb, strict_cb]),
            ],
        ),
    )
    folder_row = ft.Row(
        spacing=8,
        controls=[
            ft.Icon(ft.Icons.FOLDER_OPEN, size=16, color=ft.Colors.ON_SURFACE_VARIANT),
            ft.Text("Carpeta de salida:", size=12, color=ft.Colors.ON_SURFACE_VARIANT),
            output_text,
        ],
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
                ft.Text("Cola de conversión", size=14, weight=ft.FontWeight.BOLD),
                empty_note,
                jobs_col,
            ],
        ),
    )

    page.padding = 20
    page.add(
        ft.SafeArea(
            expand=True,
            content=ft.Column(
                expand=True,
                spacing=12,
                controls=[
                    header,
                    buttons_row,
                    options_card,
                    folder_row,
                    jobs_card,
                ],
            ),
        )
    )


if __name__ == "__main__":
    ft.run(main)
