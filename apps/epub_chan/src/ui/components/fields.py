"""Material 3 form fields: text fields, dropdowns and checkboxes."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

import flet as ft
from theme_tokens import FONT_BODY, RADII, TYPE, Palette


def field_label_style(palette: Palette) -> ft.TextStyle:
    """Floating label style shared by fields."""
    return ft.TextStyle(size=TYPE.label, color=palette.on_surface_variant)


def field_value_style(palette: Palette) -> ft.TextStyle:
    """Value text style shared by fields."""
    return ft.TextStyle(
        font_family=FONT_BODY,
        size=TYPE.body,
        weight=ft.FontWeight.W_600,
        color=palette.on_surface,
    )


def m3_text_field(
    label: str,
    value: str,
    *,
    palette: Palette,
    width: int | None = None,
    keyboard_type: ft.KeyboardType | None = None,
    on_change: Callable[[ft.Event], None] | None = None,
    expand: bool | int | None = None,
) -> ft.TextField:
    """Filled M3 text field (surface-container-highest fill, outline underline)."""
    return ft.TextField(
        label=label,
        value=value,
        width=width,
        expand=expand,
        keyboard_type=keyboard_type,
        on_change=on_change,
        border_radius=RADII.md,
        filled=True,
        fill_color=palette.surface_container_highest,
        border_color=palette.outline,
        focused_border_color=palette.primary,
        label_style=field_label_style(palette),
        text_style=field_value_style(palette),
        content_padding=ft.Padding.symmetric(horizontal=14, vertical=8),
    )


def m3_dropdown(
    label: str,
    value: str,
    options: Sequence[tuple[str, str]],
    *,
    palette: Palette,
    width: int | None = None,
    on_select: Callable[[ft.Event], None] | None = None,
    expand: bool | int | None = None,
) -> ft.Dropdown:
    """Filled M3 dropdown from `(key, text)` options."""
    return ft.Dropdown(
        label=label,
        value=value,
        width=width,
        expand=expand,
        on_select=on_select,
        options=[ft.DropdownOption(key=key, text=text) for key, text in options],
        border_radius=RADII.md,
        filled=True,
        fill_color=palette.surface_container_highest,
        border_color=palette.outline,
        focused_border_color=palette.primary,
        label_style=field_label_style(palette),
        text_style=field_value_style(palette),
        content_padding=ft.Padding.symmetric(horizontal=14, vertical=8),
    )


def m3_checkbox(
    label: str,
    *,
    palette: Palette,
    value: bool = False,
    on_change: Callable[[ft.Event], None] | None = None,
    disabled: bool = False,
    tooltip: str | None = None,
    label_size: int = TYPE.body,
    dense: bool = True,
) -> ft.Checkbox:
    """M3 checkbox with an optional compact label."""
    return ft.Checkbox(
        label=label,
        value=value,
        disabled=disabled,
        tooltip=tooltip,
        on_change=on_change,
        visual_density=ft.VisualDensity.COMPACT if dense else None,
        label_style=ft.TextStyle(
            font_family=FONT_BODY,
            size=label_size,
            color=palette.on_surface_variant,
        ),
        active_color=palette.primary,
        check_color=palette.on_primary,
        border_side=ft.BorderSide(2, palette.outline),
    )


def checkbox_row(
    controls: Sequence[Any],
    *,
    spacing: int = 28,
) -> ft.Row:
    """Lay out checkboxes in a horizontal row."""
    return ft.Row(
        spacing=spacing,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        controls=list(controls),
    )
