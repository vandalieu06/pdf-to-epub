"""Inicio page: conversion actions, options, output folder and queue card."""

from __future__ import annotations

import flet as ft
from app_logic import auto_parallel_jobs, options_summary, parse_int
from theme_tokens import FONT_BODY, Palette

from ui.components.buttons import m3_button
from ui.components.cards import empty_state, output_folder_bar, section_card
from ui.components.fields import m3_checkbox, m3_dropdown, m3_text_field
from ui.components.navigation import page_header
from ui.components.options import home_actions, options_panel


class HomePage:
    """Controls and layout for Inicio; callbacks/state stay in main.py."""

    def __init__(
        self,
        page: ft.Page,
        palette: Palette,
        *,
        initial_output_dir: str,
    ) -> None:
        self.page = page
        self.palette = palette
        self.options_expanded = True

        self.mode_dd = m3_dropdown(
            "Modo de capítulos",
            "auto",
            [
                ("auto", "Automático (recomendado)"),
                ("book", "Libro"),
                ("webnovel", "Web novel"),
            ],
            palette=palette,
            expand=True,
        )
        self.split_field = m3_text_field(
            "Capítulos por parte (0 = sin trocear)",
            "100",
            palette=palette,
            expand=True,
            keyboard_type=ft.KeyboardType.NUMBER,
        )
        self.quality_field = m3_text_field(
            "Calidad de imagen (1–100)",
            "85",
            palette=palette,
            expand=True,
            keyboard_type=ft.KeyboardType.NUMBER,
        )
        self.cover_cb = m3_checkbox(
            "Portada automática", palette=palette, value=True
        )
        self.strict_cb = m3_checkbox(
            "Estricto de capítulos", palette=palette, value=False
        )
        self.parallel_dd = m3_dropdown(
            "Conversiones en paralelo",
            "auto",
            [
                ("auto", f"Automático ({auto_parallel_jobs()})"),
                ("1", "1 (secuencial)"),
                ("2", "2"),
                ("3", "3"),
            ],
            palette=palette,
            width=300,
        )

        self.pick_btn = m3_button(
            "Elegir PDFs",
            palette=palette,
            tone="tonal",
            icon=ft.Icons.UPLOAD_FILE,
        )
        self.dir_btn = m3_button(
            "Cambiar carpeta",
            palette=palette,
            tone="outlined",
            icon=ft.Icons.FOLDER_OPEN,
        )
        self.convert_btn = m3_button(
            "Convertir",
            palette=palette,
            tone="filled",
            icon=ft.Icons.PICTURE_AS_PDF,
            disabled=True,
        )
        self.cancel_btn = m3_button(
            "Cancelar",
            palette=palette,
            tone="outlined",
            icon=ft.Icons.CANCEL,
            disabled=True,
        )
        self.options_btn = m3_button(
            "Opciones",
            palette=palette,
            tone="text",
            icon=ft.Icons.EXPAND_LESS,
        )
        self.clear_btn = m3_button(
            "Limpiar completados",
            palette=palette,
            tone="text",
            icon=ft.Icons.DELETE_SWEEP,
            disabled=True,
        )

        self.actions_row = home_actions(
            palette=palette,
            pick=self.pick_btn,
            folder=self.dir_btn,
            convert=self.convert_btn,
            cancel=self.cancel_btn,
            options=self.options_btn,
        )
        self.options_panel = options_panel(
            palette=palette,
            fields=[
                self.mode_dd.container,
                self.split_field.container,
                self.quality_field.container,
            ],
            checks=[self.cover_cb.container, self.strict_cb.container],
            parallel_field=self.parallel_dd.container,
        )
        self.options_slot = ft.Container(
            margin=ft.Padding.only(top=16),
            content=self.options_panel,
        )
        self.folder_slot = ft.Container(
            margin=ft.Padding.only(top=16),
            content=output_folder_bar(initial_output_dir, palette=palette),
        )

        self.progress_text = ft.Text(
            "0/0",
            font_family=FONT_BODY,
            size=13,
            weight=ft.FontWeight.W_600,
            color=palette.on_surface_variant,
        )
        self.empty_state = empty_state(
            palette=palette,
            title="Aún no hay PDFs en la cola",
            text=(
                "Elige uno o varios PDF y ajusta las opciones antes de convertir. "
                "Tus archivos no salen de este Mac."
            ),
        )
        self.jobs_col = ft.Column(
            spacing=8,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
            visible=False,
        )
        self.queue_body = ft.Column(
            spacing=8,
            expand=True,
            controls=[self.empty_state, self.jobs_col],
        )
        self.queue_card = section_card(
            palette=palette,
            title="Cola de conversión",
            count=self.progress_text,
            action=self.clear_btn,
            content=self.queue_body,
            expand=True,
        )
        self.queue_slot = ft.Container(
            margin=ft.Padding.only(top=16),
            expand=True,
            content=self.queue_card,
        )

        self.container = ft.Column(
            expand=True,
            spacing=0,
            controls=[
                page_header("Inicio", palette=palette),
                ft.Container(
                    margin=ft.Padding.only(top=22),
                    content=self.actions_row,
                ),
                self.options_slot,
                self.folder_slot,
                self.queue_slot,
            ],
        )


    def set_on_options_change(self, callback: object) -> None:
        """Wire option field changes so the settings summary stays in sync."""
        self.mode_dd.on_select = lambda e: callback()  # type: ignore[operator]
        self.split_field.on_change = lambda e: callback()  # type: ignore[operator]
        self.quality_field.on_change = lambda e: callback()  # type: ignore[operator]

    def options_snapshot(self) -> dict[str, object]:
        """Serializable snapshot of the option controls for UI rebuilds."""
        return {
            "mode": self.mode_dd.value,
            "split": self.split_field.value,
            "quality": self.quality_field.value,
            "cover": bool(self.cover_cb.value),
            "strict": bool(self.strict_cb.value),
            "parallel": self.parallel_dd.value,
        }

    def apply_options_snapshot(self, snapshot: dict[str, object]) -> None:
        """Restore option controls from a previous snapshot."""
        if not snapshot:
            return
        mode = snapshot.get("mode")
        if mode in ("auto", "book", "webnovel"):
            self.mode_dd.value = str(mode)
        split = snapshot.get("split")
        if split is not None:
            self.split_field.value = str(split)
        quality = snapshot.get("quality")
        if quality is not None:
            self.quality_field.value = str(quality)
        self.cover_cb.value = bool(snapshot.get("cover", True))
        self.strict_cb.value = bool(snapshot.get("strict", False))
        parallel = snapshot.get("parallel")
        if parallel in ("auto", "1", "2", "3"):
            self.parallel_dd.value = str(parallel)

    def options_summary_text(self) -> str:
        """Summary of the current option controls for the settings screen."""
        mode = self.mode_dd.value if self.mode_dd.value in ("auto", "book", "webnovel") else "auto"
        split = parse_int(self.split_field.value, 100, minimum=0)
        quality = parse_int(self.quality_field.value, 85, minimum=1, maximum=100)
        return options_summary(mode, split, quality)

    def set_options_expanded(self, expanded: bool) -> None:
        """Show/hide the conversion options card and update the toggle icon."""
        self.options_expanded = expanded
        self.options_slot.visible = expanded
        self.options_btn.icon = (
            ft.Icons.EXPAND_LESS if expanded else ft.Icons.EXPAND_MORE
        )

    def set_output_path(self, path: str) -> None:
        """Refresh the output folder bar with a new path."""
        self.folder_slot.content = output_folder_bar(path, palette=self.palette)

    def add_job(self, job: object) -> None:
        """Append a job row container and hide the empty state."""
        self.jobs_col.controls.append(job.container)  # type: ignore[attr-defined]
        self.jobs_col.visible = True
        self.empty_state.visible = False

    def remove_job(self, job: object) -> None:
        """Remove a job row container; show empty state when none remain."""
        container = job.container  # type: ignore[attr-defined]
        if container in self.jobs_col.controls:
            self.jobs_col.controls.remove(container)
        has_jobs = bool(self.jobs_col.controls)
        self.jobs_col.visible = has_jobs
        self.empty_state.visible = not has_jobs

    def refresh_empty(self) -> None:
        """Sync empty state visibility with the current rows."""
        has_jobs = bool(self.jobs_col.controls)
        self.jobs_col.visible = has_jobs
        self.empty_state.visible = not has_jobs
