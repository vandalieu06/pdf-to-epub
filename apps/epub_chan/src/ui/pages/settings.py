"""Ajustes page: appearance, conversion, data and compact about sections."""

from __future__ import annotations

from collections.abc import Callable

import flet as ft
from app_logic import format_history_count, options_summary
from theme_tokens import Palette

from ui.components.navigation import page_header
from ui.components.settings import (
    SettingsRow,
    ThemeSelector,
    settings_group,
    settings_section_label,
    theme_row,
)

APP_VERSION = "0.1.0"


class SettingsPage:
    """Generic Material 3 settings screen composed from compact groups/rows."""

    def __init__(
        self,
        page: ft.Page,
        palette: Palette,
        *,
        theme: str = "system",
        on_theme_change: Callable[[str], None] | None = None,
        on_open_options: Callable[[ft.Event], None] | None = None,
        on_choose_folder: Callable[[ft.Event], None] | None = None,
        on_open_history: Callable[[ft.Event], None] | None = None,
    ) -> None:
        self.page = page
        self.palette = palette
        self.on_theme_change = on_theme_change

        self.theme_selector = ThemeSelector(
            palette=palette,
            selected=theme,
            on_change=self._handle_theme,
        )
        self.options_row = SettingsRow(
            palette=palette,
            title="Opciones de conversión",
            supporting=options_summary("auto", 100, 85),
            on_click=on_open_options,
        )
        self.folder_row = SettingsRow(
            palette=palette,
            title="Carpeta de salida",
            supporting="",
            on_click=on_choose_folder,
        )
        self.history_row = SettingsRow(
            palette=palette,
            title="Historial",
            supporting=format_history_count(0),
            on_click=on_open_history,
            divider=False,
        )
        self.about_row = SettingsRow(
            palette=palette,
            title="EPUB-chan",
            supporting=f"Versión {APP_VERSION} · macOS arm64",
            show_chevron=False,
            divider=False,
        )

        sections = ft.Column(
            spacing=0,
            tight=True,
            controls=[
                settings_section_label(palette, "Apariencia"),
                settings_group(
                    palette=palette,
                    content=theme_row(palette, self.theme_selector),
                ),
                settings_section_label(palette, "Conversión"),
                settings_group(
                    palette=palette,
                    content=self.options_row.container,
                ),
                settings_section_label(palette, "Datos"),
                settings_group(
                    palette=palette,
                    content=ft.Column(
                        spacing=0,
                        tight=True,
                        controls=[
                            self.folder_row.container,
                            self.history_row.container,
                        ],
                    ),
                ),
                settings_section_label(palette, "Acerca de"),
                settings_group(
                    palette=palette,
                    content=self.about_row.container,
                ),
            ],
        )
        self.container = ft.Column(
            expand=True,
            spacing=0,
            controls=[
                page_header("Ajustes", palette=palette),
                ft.Container(
                    margin=ft.Padding.only(top=22),
                    content=ft.Container(
                        max_width=720,
                        content=sections,
                    ),
                ),
            ],
        )

    def _handle_theme(self, preference: str) -> None:
        if self.on_theme_change is not None:
            self.on_theme_change(preference)

    def set_theme(self, preference: str, *, disabled: bool = False) -> None:
        """Sync the selector with the persisted preference."""
        self.theme_selector.set_selected(preference)
        self.theme_selector.set_enabled(not disabled)

    def set_theme_enabled(self, enabled: bool) -> None:
        """Enable/disable the theme selector (used while converting)."""
        self.theme_selector.set_enabled(enabled)

    def set_options_summary(self, text: str) -> None:
        self.options_row.set_supporting(text)

    def set_output_path(self, path: str) -> None:
        self.folder_row.set_supporting(path)

    def set_history_count(self, count: int) -> None:
        self.history_row.set_supporting(format_history_count(count))
