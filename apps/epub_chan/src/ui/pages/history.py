"""Historial page: completed conversions stored locally."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

import flet as ft
from app_logic import HistoryEntry, format_history_date
from theme_tokens import FONT_BODY, TYPE, Palette

from ui.components.buttons import m3_button
from ui.components.cards import empty_state, section_card
from ui.components.navigation import page_header
from ui.components.queue_row import ConversionRow


class HistoryPage:
    """Layout and row rendering for Historial; state lives in main.py."""

    def __init__(
        self,
        page: ft.Page,
        palette: Palette,
        *,
        on_open_folder: Callable[[Path], None] | None = None,
    ) -> None:
        self.page = page
        self.palette = palette
        self.on_open_folder = on_open_folder

        self.count_text = ft.Text(
            "0",
            font_family=FONT_BODY,
            size=13,
            weight=ft.FontWeight.W_600,
            color=palette.on_surface_variant,
        )
        self.clear_history_btn = m3_button(
            "Vaciar historial",
            palette=palette,
            tone="text",
            icon=ft.Icons.DELETE_FOREVER,
            disabled=True,
        )
        self.history_col = ft.Column(
            spacing=8,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
            visible=False,
        )
        self.history_empty = empty_state(
            palette=palette,
            title="Aún no hay conversiones",
            text=(
                "Cuando conviertas un PDF aparecerá aquí. "
                "El historial se guarda solo en este Mac."
            ),
        )
        footer = ft.Row(
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Icon(
                    ft.Icons.INFO_OUTLINE,
                    size=14,
                    color=palette.on_surface_variant,
                ),
                ft.Text(
                    "El historial se guarda solo en este Mac.",
                    font_family=FONT_BODY,
                    size=TYPE.small,
                    color=palette.on_surface_variant,
                ),
            ],
        )
        body = ft.Column(
            spacing=8,
            expand=True,
            controls=[self.history_empty, self.history_col, footer],
        )
        self.card = section_card(
            palette=palette,
            title="Historial de conversiones",
            count=self.count_text,
            action=self.clear_history_btn,
            content=body,
            expand=True,
        )
        self.container = ft.Column(
            expand=True,
            spacing=0,
            controls=[
                page_header("Historial", palette=palette),
                ft.Container(
                    margin=ft.Padding.only(top=22),
                    expand=True,
                    content=self.card,
                ),
            ],
        )

    def _build_row(self, entry: HistoryEntry) -> ft.Container:
        return ConversionRow(
            self.page,
            entry.pdf_name,
            palette=self.palette,
            outcome="done",
            status_text="Procesado",
            detail=entry.summary,
            date_text=format_history_date(entry.completed_at),
            outputs=entry.outputs,
            on_open_folder=self.on_open_folder,
        ).container

    def render(self, entries: Sequence[HistoryEntry]) -> None:
        """Rebuild all history rows and update count/empty/clear states."""
        self.history_col.controls.clear()
        for entry in entries:
            self.history_col.controls.append(self._build_row(entry))
        has_entries = bool(entries)
        self.count_text.value = str(len(entries))
        self.history_empty.visible = not has_entries
        self.history_col.visible = has_entries
        self.clear_history_btn.disabled = not has_entries

    def prepend(self, entry: HistoryEntry) -> None:
        """Insert one new history row at the top without rebuilding the list."""
        self.history_col.controls.insert(0, self._build_row(entry))
        count = len(self.history_col.controls)
        self.count_text.value = str(count)
        self.history_empty.visible = False
        self.history_col.visible = True
        self.clear_history_btn.disabled = False
