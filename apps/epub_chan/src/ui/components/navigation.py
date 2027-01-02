"""Navigation rail and page header for EPUB-chan desktop screens."""

from __future__ import annotations

from collections.abc import Callable, Sequence

import flet as ft
from theme_tokens import (
    FONT_BODY,
    FONT_DISPLAY,
    RADII,
    TYPE,
    Palette,
)

Destination = tuple[str, ft.IconData, ft.IconData]

DEFAULT_DESTINATIONS: tuple[Destination, ...] = (
    ("Inicio", ft.Icons.HOME_OUTLINED, ft.Icons.HOME),
    ("Historial", ft.Icons.HISTORY, ft.Icons.HISTORY),
    ("Ajustes", ft.Icons.SETTINGS_OUTLINED, ft.Icons.SETTINGS),
)


def page_header(title: str, *, palette: Palette) -> ft.Container:
    """Page header with only the large Manrope title."""
    return ft.Container(
        content=ft.Text(
            title,
            style=ft.TextStyle(
                font_family=FONT_DISPLAY,
                size=TYPE.display,
                weight=ft.FontWeight.W_800,
                height=1.15,
                letter_spacing=-0.68,
                color=palette.on_surface,
            ),
        ),
    )


def navigation_rail(
    *,
    palette: Palette,
    selected_index: int = 0,
    on_change: Callable[[int], None] | None = None,
    destinations: Sequence[Destination] = DEFAULT_DESTINATIONS,
    brand_src: str = "icon.png",
) -> ft.Container:
    """M3 navigation rail with brand icon and primary-container indicator."""
    brand = ft.Container(
        width=44,
        height=44,
        border_radius=14,
        shadow=ft.BoxShadow(
            blur_radius=8,
            offset=ft.Offset(0, 2),
            color=ft.Colors.with_opacity(0.28, palette.on_surface),
        ),
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        content=ft.Image(src=brand_src, width=44, height=44, tooltip="EPUB-chan"),
    )

    item_controls: list[ft.Control] = []
    for index, (label, icon, selected_icon) in enumerate(destinations):
        active = index == selected_index

        def _select(event: ft.Event, value: int = index) -> None:
            if on_change is not None and value != selected_index:
                on_change(value)

        indicator = ft.Container(
            width=56,
            height=32,
            border_radius=RADII.pill,
            alignment=ft.Alignment.CENTER,
            bgcolor=palette.primary_container if active else ft.Colors.TRANSPARENT,
            content=ft.Icon(
                selected_icon if active else icon,
                size=22,
                color=(
                    palette.on_primary_container
                    if active
                    else palette.on_surface_variant
                ),
            ),
        )
        item_controls.append(
            ft.Container(
                width=88,
                on_click=_select if on_change is not None else None,
                tooltip=label,
                content=ft.Column(
                    spacing=4,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        indicator,
                        ft.Text(
                            label,
                            font_family=FONT_BODY,
                            size=TYPE.small,
                            weight=ft.FontWeight.W_600,
                            color=(
                                palette.on_surface
                                if active
                                else palette.on_surface_variant
                            ),
                        ),
                    ],
                ),
            )
        )

    return ft.Container(
        width=88,
        bgcolor=palette.surface_container_low,
        border=ft.Border.only(
            right=ft.BorderSide(1, palette.outline_variant)
        ),
        padding=ft.Padding.symmetric(vertical=20, horizontal=0),
        content=ft.Column(
            spacing=24,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                brand,
                ft.Column(
                    spacing=6,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=item_controls,
                ),
            ],
        ),
    )
