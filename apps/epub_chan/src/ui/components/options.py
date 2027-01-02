"""Conversion options panel and home action row."""

from __future__ import annotations

from collections.abc import Sequence

import flet as ft
from theme_tokens import FONT_BODY, RADII, TYPE, Palette


def options_panel(
    *,
    palette: Palette,
    fields: Sequence[ft.Control],
    checks: Sequence[ft.Control],
    parallel_field: ft.Control | None = None,
    title: str = "Opciones de conversión",
    note: str = "Se aplican al siguiente lote",
) -> ft.Container:
    """M3 card with conversion fields, checkboxes and parallel selector."""
    header = ft.Row(
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        vertical_alignment=ft.CrossAxisAlignment.BASELINE,
        controls=[
            ft.Text(
                title,
                font_family=FONT_BODY,
                size=TYPE.body,
                weight=ft.FontWeight.W_600,
                color=palette.on_surface,
            ),
            ft.Text(
                note,
                font_family=FONT_BODY,
                size=TYPE.small,
                color=palette.on_surface_variant,
            ),
        ],
    )

    field_controls = list(fields)
    for control in field_controls:
        control.col = {
            ft.ResponsiveRowBreakpoint.SM: 12,
            ft.ResponsiveRowBreakpoint.MD: 4,
        }
    fields_row = ft.ResponsiveRow(
        columns=12,
        spacing=16,
        run_spacing=16,
        vertical_alignment=ft.CrossAxisAlignment.END,
        controls=field_controls,
    )

    checks_group = ft.Row(
        spacing=28,
        tight=True,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        controls=list(checks),
    )
    checks_group.col = {
        ft.ResponsiveRowBreakpoint.SM: 12,
        ft.ResponsiveRowBreakpoint.MD: 8,
    }
    second_row_controls: list[ft.Control] = [checks_group]
    if parallel_field is not None:
        parallel_field.col = {
            ft.ResponsiveRowBreakpoint.SM: 12,
            ft.ResponsiveRowBreakpoint.MD: 4,
        }
        parallel_field.max_width = 300
        second_row_controls.append(parallel_field)
    checks_row = ft.ResponsiveRow(
        columns=12,
        spacing=12,
        run_spacing=12,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        controls=second_row_controls,
    )

    return ft.Container(
        padding=20,
        border_radius=RADII.lg,
        bgcolor=palette.surface_container,
        border=ft.Border.all(1, palette.outline_variant),
        content=ft.Column(
            spacing=16,
            tight=True,
            controls=[header, fields_row, checks_row],
        ),
    )


def home_actions(
    *,
    palette: Palette,
    pick: ft.Control,
    folder: ft.Control,
    convert: ft.Control,
    cancel: ft.Control,
    options: ft.Control,
    busy: bool = False,
) -> ft.Row:
    """Home action row: primary actions left, Options toggle right."""
    if busy:
        pick.disabled = True
        folder.disabled = True
        convert.disabled = True
        options.disabled = True
        cancel.disabled = False

    return ft.Row(
        spacing=10,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        controls=[
            ft.Row(
                spacing=10,
                wrap=True,
                expand=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[pick, folder, convert, cancel],
            ),
            options,
        ],
    )
