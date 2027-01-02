"""Compact queue/history row with status pill and expandable detail."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import flet as ft
from theme_tokens import (
    FONT_BODY,
    FONT_MONO,
    RADII,
    TYPE,
    Palette,
)

QueueTone = Literal["pending", "running", "done", "error", "cancelled"]


def tone_colors(palette: Palette, tone: str) -> tuple[str, str]:
    """Return `(background, foreground)` for a queue row status pill."""
    if tone == "running":
        return palette.secondary_container, palette.on_secondary_container
    if tone == "done":
        return palette.success_container, palette.on_success_container
    if tone == "error":
        return palette.error_container, palette.on_error_container
    return palette.surface_container_highest, palette.on_surface_variant


@dataclass
class QueueRowView:
    """Controls of a rendered queue row so callers can update its state."""

    palette: Palette
    container: ft.Container
    pill: ft.Container
    pill_text: ft.Text
    spinner: ft.ProgressRing
    dot: ft.Container
    detail_container: ft.Container
    chevron: ft.IconButton
    folder_button: ft.IconButton
    single_cb: ft.Checkbox | None
    expanded: bool = False
    tone: str = "pending"

    def set_tone(self, tone: str, text: str) -> None:
        """Update the status pill tone, label and running spinner."""
        self.tone = tone
        background, foreground = tone_colors(self.palette, tone)
        self.pill.bgcolor = background
        self.pill_text.value = text
        self.pill_text.color = foreground
        self.spinner.color = foreground
        self.spinner.visible = tone == "running"
        self.dot.visible = tone != "running"
        self.dot.bgcolor = foreground

    def set_expanded(self, expanded: bool) -> None:
        """Show or hide the inline detail panel."""
        self.expanded = expanded
        self.detail_container.visible = expanded
        self.chevron.icon = (
            ft.Icons.EXPAND_LESS if expanded else ft.Icons.EXPAND_MORE
        )
        self.chevron.tooltip = "Ocultar detalles" if expanded else "Ver detalles"


def queue_row(
    *,
    palette: Palette,
    name: str,
    tone: QueueTone = "pending",
    status: str = "En cola",
    date: str = "",
    detail: ft.Control | None = None,
    single_checked: bool = False,
    show_single: bool = True,
    single_disabled: bool = False,
    has_output: bool = False,
    expanded: bool = False,
    on_toggle: Callable[[ft.Event], None] | None = None,
    on_folder: Callable[[ft.Event], None] | None = None,
    on_single_change: Callable[[ft.Event], None] | None = None,
) -> QueueRowView:
    """Build a compact queue/history row without progress bars."""
    background, foreground = tone_colors(palette, tone)

    pill_text = ft.Text(
        status,
        font_family=FONT_BODY,
        size=TYPE.small,
        weight=ft.FontWeight.W_600,
        color=foreground,
    )
    spinner = ft.ProgressRing(
        width=10,
        height=10,
        stroke_width=2,
        color=foreground,
        visible=tone == "running",
    )
    dot = ft.Container(
        width=8,
        height=8,
        border_radius=RADII.pill,
        bgcolor=foreground,
        visible=tone != "running",
    )
    pill = ft.Container(
        min_width=132,
        padding=ft.Padding.symmetric(horizontal=10, vertical=4),
        border_radius=RADII.pill,
        bgcolor=background,
        alignment=ft.Alignment.CENTER,
        content=ft.Row(
            spacing=6,
            tight=True,
            alignment=ft.MainAxisAlignment.CENTER,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[spinner, dot, pill_text],
        ),
    )

    folder_button = ft.IconButton(
        icon=ft.Icons.FOLDER,
        icon_size=18,
        icon_color=palette.on_secondary_container,
        bgcolor=palette.secondary_container,
        width=34,
        height=34,
        visible=has_output,
        tooltip="Abrir carpeta de salida",
        style=ft.ButtonStyle(
            padding=ft.Padding.all(0),
            shape=ft.RoundedRectangleBorder(radius=RADII.pill),
        ),
        on_click=on_folder,
    )
    chevron = ft.IconButton(
        icon=ft.Icons.EXPAND_LESS if expanded else ft.Icons.EXPAND_MORE,
        icon_size=20,
        icon_color=palette.on_surface_variant,
        tooltip="Ocultar detalles" if expanded else "Ver detalles",
        style=ft.ButtonStyle(
            padding=ft.Padding.all(0),
            shape=ft.RoundedRectangleBorder(radius=RADII.pill),
        ),
        on_click=on_toggle,
    )

    single_cb: ft.Checkbox | None = None
    if show_single:
        single_cb = ft.Checkbox(
            label="Sin partes",
            value=single_checked,
            disabled=single_disabled,
            visual_density=ft.VisualDensity.COMPACT,
            label_style=ft.TextStyle(
                font_family=FONT_BODY,
                size=TYPE.small,
                color=palette.on_surface_variant,
            ),
            active_color=palette.primary,
            check_color=palette.on_primary,
            border_side=ft.BorderSide(2, palette.outline),
            tooltip=(
                "Convertir este PDF en un único EPUB (sin trocear en partes) "
                "aunque «Capítulos por parte» sea mayor que 0"
            ),
            on_change=on_single_change,
        )

    file_tile = ft.Container(
        width=36,
        height=36,
        border_radius=10,
        bgcolor=palette.primary_container,
        alignment=ft.Alignment.CENTER,
        on_click=on_toggle,
        content=ft.Icon(
            ft.Icons.DESCRIPTION,
            size=18,
            color=palette.on_primary_container,
        ),
    )

    name_text = ft.Text(
        name,
        font_family=FONT_BODY,
        size=TYPE.body,
        weight=ft.FontWeight.W_600,
        color=palette.on_surface,
        max_lines=1,
        overflow=ft.TextOverflow.ELLIPSIS,
        tooltip=name,
    )
    info_controls: list[ft.Control] = [name_text]
    if date:
        info_controls.append(
            ft.Text(
                date,
                font_family=FONT_BODY,
                size=TYPE.small,
                color=palette.on_surface_variant,
            )
        )
    info = ft.Container(
        expand=True,
        on_click=on_toggle,
        content=ft.Column(spacing=1, tight=True, controls=info_controls),
    )

    main_controls: list[ft.Control] = [file_tile, info]
    if single_cb is not None:
        main_controls.append(single_cb)
    main_controls.extend([pill, folder_button, chevron])

    detail_container = ft.Container(
        visible=expanded,
        padding=ft.Padding.only(left=48, right=4, top=4, bottom=2),
        content=detail,
    )

    container = ft.Container(
        padding=ft.Padding.only(left=14, right=12, top=10, bottom=10),
        border_radius=RADII.md,
        bgcolor=palette.surface_container_lowest,
        border=ft.Border.all(1, palette.outline_variant),
        content=ft.Column(
            spacing=8,
            tight=True,
            controls=[
                ft.Row(
                    spacing=12,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=main_controls,
                ),
                detail_container,
            ],
        ),
    )

    return QueueRowView(
        palette=palette,
        container=container,
        pill=pill,
        pill_text=pill_text,
        spinner=spinner,
        dot=dot,
        detail_container=detail_container,
        chevron=chevron,
        folder_button=folder_button,
        single_cb=single_cb,
        expanded=expanded,
        tone=tone,
    )


def output_row(path_name: str, *, palette: Palette) -> ft.Row:
    """One output EPUB row: success check + mono filename."""
    return ft.Row(
        spacing=6,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        controls=[
            ft.Icon(ft.Icons.CHECK_CIRCLE, size=16, color=palette.success),
            ft.Text(
                path_name,
                font_family=FONT_MONO,
                size=TYPE.small,
                color=palette.on_surface,
                selectable=True,
                expand=True,
                max_lines=1,
                overflow=ft.TextOverflow.ELLIPSIS,
                tooltip=path_name,
            ),
        ],
    )

_OUTCOME_TONES: dict[str, str] = {
    "queued": "pending",
    "running": "running",
    "done": "done",
    "error": "error",
    "cancelled": "pending",
}


class ConversionRow:
    """Interactive queue/history row built on `QueueRowView`."""

    def __init__(
        self,
        page: ft.Page,
        title: str,
        *,
        palette: Palette,
        outcome: str = "queued",
        status_text: str = "En cola",
        detail: str = "",
        date_text: str | None = None,
        outputs: Sequence[str] | Sequence[Path] = (),
        expanded: bool = False,
        single_epub: bool | None = None,
        on_open_folder: Callable[[Path], None] | None = None,
    ) -> None:
        self.page = page
        self.palette = palette
        self.outcome = outcome
        self.expanded = expanded
        self.outputs = [Path(path) for path in outputs]
        self.single_epub = bool(single_epub) if single_epub is not None else False
        self.on_open_folder = on_open_folder

        self.detail = ft.Text(
            detail,
            font_family=FONT_BODY,
            size=TYPE.small,
            color=palette.on_surface_variant,
            selectable=True,
        )
        self.outputs_heading = ft.Text(
            "",
            style=ft.TextStyle(
                font_family=FONT_BODY,
                size=TYPE.label,
                weight=ft.FontWeight.W_600,
                letter_spacing=0.66,
                color=palette.on_surface_variant,
            ),
            visible=False,
        )
        self.outputs_col = ft.Column(spacing=4, tight=True)
        for path in self.outputs:
            self._append_output_row(path)
        self._refresh_outputs_heading()

        detail_box = ft.Column(
            spacing=6,
            tight=True,
            controls=[self.detail, self.outputs_heading, self.outputs_col],
        )
        self._view = queue_row(
            palette=palette,
            name=title,
            tone=_OUTCOME_TONES.get(outcome, "pending"),
            status=status_text,
            date=date_text or "",
            detail=detail_box,
            single_checked=self.single_epub,
            show_single=single_epub is not None,
            has_output=bool(self.outputs),
            expanded=expanded,
            on_toggle=self.toggle_expanded,
            on_folder=self._open_folder,
            on_single_change=self._on_single_change,
        )
        self.container = self._view.container
        self.detail_container = self._view.detail_container
        self.single_cb = self._view.single_cb
        if outcome == "error":
            self.detail.color = palette.error
        if self.single_cb is not None and outcome != "queued":
            self.single_cb.disabled = True

    def _append_output_row(self, path: Path) -> None:
        self.outputs_col.controls.append(
            output_row(path.name, palette=self.palette)
        )

    def _refresh_outputs_heading(self) -> None:
        count = len(self.outputs)
        self.outputs_heading.visible = count >= 2
        self.outputs_heading.value = f"Salidas · {count}".upper() if count >= 2 else ""

    def _on_single_change(self, e: ft.Event[ft.Checkbox]) -> None:
        self.single_epub = bool(e.control.value)

    def _open_folder(self, e: object = None) -> None:
        if self.outputs and self.on_open_folder is not None:
            self.on_open_folder(self.outputs[0].parent)

    def set_expanded(self, expanded: bool) -> None:
        self.expanded = expanded
        self._view.set_expanded(expanded)

    def toggle_expanded(self, e: object = None) -> None:
        self.set_expanded(not self.expanded)
        self.page.update()

    def set_status(self, text: str, outcome: str) -> None:
        self.outcome = outcome
        tone = _OUTCOME_TONES.get(outcome, "pending")
        self._view.set_tone(tone, text)
        self.detail.color = (
            self.palette.error
            if outcome == "error"
            else self.palette.on_surface_variant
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
        self._refresh_outputs_heading()
        self._view.folder_button.visible = True
        self.page.update()


class JobRow(ConversionRow):
    """One queued PDF and its UI controls."""

    def __init__(
        self,
        pdf: Path,
        page: ft.Page,
        *,
        palette: Palette,
        on_open_folder: Callable[[Path], None] | None = None,
        outcome: str = "queued",
        status_text: str = "En cola",
        detail: str = "Esperando turno…",
        outputs: Sequence[str] | Sequence[Path] = (),
        expanded: bool = False,
        single_epub: bool = False,
    ) -> None:
        super().__init__(
            page,
            pdf.name,
            palette=palette,
            outcome=outcome,
            status_text=status_text,
            detail=detail,
            outputs=outputs,
            expanded=expanded,
            single_epub=single_epub,
            on_open_folder=on_open_folder,
        )
        self.pdf = pdf
