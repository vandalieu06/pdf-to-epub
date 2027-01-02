"""Application shell: edge-to-edge navigation rail plus the active page."""

from __future__ import annotations

from collections.abc import Sequence

import flet as ft
from theme_tokens import Palette

from ui.components.navigation import (
    DEFAULT_DESTINATIONS,
    Destination,
    navigation_rail,
)


class AppShell:
    """Full-height M3 rail and content container with switching views."""

    def __init__(
        self,
        page: ft.Page,
        palette: Palette,
        *,
        views: Sequence[ft.Control],
        destinations: Sequence[Destination] = DEFAULT_DESTINATIONS,
        selected_index: int = 0,
    ) -> None:
        self.page = page
        self.palette = palette
        self.views = list(views)
        self.destinations = list(destinations)
        self.selected_index = selected_index

        page.padding = 0
        self.content = ft.Container(
            expand=True,
            bgcolor=palette.background,
            padding=ft.Padding.only(left=36, right=36, top=28, bottom=30),
            content=ft.Column(
                expand=True,
                spacing=0,
                controls=self.views,
            ),
        )
        self.root = ft.Row(
            expand=True,
            spacing=0,
            vertical_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=[self._build_rail(), self.content],
        )
        self._apply_visibility()

    def _build_rail(self) -> ft.Container:
        return navigation_rail(
            palette=self.palette,
            selected_index=self.selected_index,
            on_change=self.select,
            destinations=self.destinations,
        )

    def _apply_visibility(self) -> None:
        for index, view in enumerate(self.views):
            view.visible = index == self.selected_index

    def select(self, index: int) -> None:
        """Show the view at `index` and refresh the active rail indicator."""
        if not 0 <= index < len(self.views) or index == self.selected_index:
            return
        self.selected_index = index
        self.root.controls[0] = self._build_rail()
        self._apply_visibility()
        self.page.update()
