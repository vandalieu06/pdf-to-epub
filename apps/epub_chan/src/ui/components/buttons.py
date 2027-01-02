"""Material 3 buttons for EPUB-chan (filled, tonal, outlined and text)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal

import flet as ft
from theme_tokens import (
    FONT_BODY,
    RADII,
    TYPE,
    Palette,
)

ButtonTone = Literal["filled", "tonal", "outlined", "text"]

_BUTTON_CLASSES: dict[str, type[ft.Button]] = {
    "filled": ft.FilledButton,
    "tonal": ft.FilledTonalButton,
    "outlined": ft.OutlinedButton,
    "text": ft.TextButton,
}


def button_style(palette: Palette, tone: ButtonTone) -> ft.ButtonStyle:
    """M3 hierarchy colors for each state of a button tone."""
    transparent = ft.Colors.TRANSPARENT
    disabled_bg = ft.Colors.with_opacity(0.12, palette.on_surface)
    disabled_fg = ft.Colors.with_opacity(0.38, palette.on_surface)

    if tone == "filled":
        color = palette.on_primary
        bgcolor = palette.primary
        hover_bg = palette.primary
        hover_fg = palette.on_primary
        side = None
    elif tone == "tonal":
        color = palette.on_secondary_container
        bgcolor = palette.secondary_container
        hover_bg = palette.primary_container
        hover_fg = palette.on_primary_container
        side = None
    elif tone == "outlined":
        color = palette.primary
        bgcolor = transparent
        hover_bg = palette.primary_container
        hover_fg = palette.on_primary_container
        side = {
            ft.ControlState.DEFAULT: ft.BorderSide(1, palette.outline),
            ft.ControlState.HOVERED: ft.BorderSide(1, palette.primary),
            ft.ControlState.PRESSED: ft.BorderSide(1, palette.primary),
            ft.ControlState.DISABLED: ft.BorderSide(1, transparent),
        }
    else:
        color = palette.primary
        bgcolor = transparent
        hover_bg = palette.primary_container
        hover_fg = palette.on_primary_container
        side = None

    return ft.ButtonStyle(
        color={
            ft.ControlState.DEFAULT: color,
            ft.ControlState.HOVERED: hover_fg,
            ft.ControlState.PRESSED: hover_fg,
            ft.ControlState.DISABLED: disabled_fg,
        },
        bgcolor={
            ft.ControlState.DEFAULT: bgcolor,
            ft.ControlState.HOVERED: hover_bg,
            ft.ControlState.PRESSED: hover_bg,
            ft.ControlState.DISABLED: disabled_bg,
        },
        side=side,
        shape=ft.RoundedRectangleBorder(radius=RADII.pill),
        padding=ft.Padding.symmetric(
            horizontal=12 if tone == "text" else 24, vertical=0
        ),
        elevation={
            ft.ControlState.DEFAULT: 0,
            ft.ControlState.HOVERED: 0,
            ft.ControlState.PRESSED: 0,
            ft.ControlState.DISABLED: 0,
        },
        shadow_color={
            ft.ControlState.DEFAULT: transparent,
            ft.ControlState.HOVERED: transparent,
            ft.ControlState.PRESSED: transparent,
            ft.ControlState.DISABLED: transparent,
        },
        icon_size=18,
        text_style=ft.TextStyle(
            font_family=FONT_BODY,
            size=TYPE.body,
            weight=ft.FontWeight.W_600,
        ),
        visual_density=ft.VisualDensity.STANDARD,
    )


def m3_button(
    label: str,
    *,
    palette: Palette,
    tone: ButtonTone = "filled",
    icon: ft.IconData | None = None,
    disabled: bool = False,
    on_click: Callable[[ft.Event], None] | None = None,
    tooltip: str | None = None,
    expand: bool | int | None = None,
) -> ft.Button:
    """Build a Material 3 button in the requested emphasis level."""
    button_cls = _BUTTON_CLASSES[tone]
    return button_cls(
        label,
        icon=icon,
        disabled=disabled,
        on_click=on_click,
        tooltip=tooltip,
        expand=expand,
        height=40,
        style=button_style(palette, tone),
    )


def filled_button(label: str, **kwargs: object) -> ft.Button:
    """Filled CTA button."""
    return m3_button(label, tone="filled", **kwargs)  # type: ignore[arg-type]


def tonal_button(label: str, **kwargs: object) -> ft.Button:
    """Tonal secondary button."""
    return m3_button(label, tone="tonal", **kwargs)  # type: ignore[arg-type]


def outlined_button(label: str, **kwargs: object) -> ft.Button:
    """Outlined secondary button."""
    return m3_button(label, tone="outlined", **kwargs)  # type: ignore[arg-type]


def text_button(label: str, **kwargs: object) -> ft.Button:
    """Text button for low-emphasis actions."""
    return m3_button(label, tone="text", **kwargs)  # type: ignore[arg-type]
