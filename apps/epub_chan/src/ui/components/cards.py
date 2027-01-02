"""Section cards, empty states and output folder bar."""

from __future__ import annotations

import flet as ft
from theme_tokens import (
    FONT_BODY,
    FONT_DISPLAY,
    FONT_MONO,
    RADII,
    TEXT_BODY_MAX_WIDTH,
    TYPE,
    Palette,
)


def section_card(
    *,
    palette: Palette,
    title: str,
    content: ft.Control,
    count: str | ft.Control = "",
    action: ft.Control | None = None,
    expand: bool = False,
) -> ft.Container:
    """Card with title + counter + optional action header and free content."""
    header_controls: list[ft.Control] = [
        ft.Text(
            title,
            style=ft.TextStyle(
                font_family=FONT_DISPLAY,
                size=18,
                weight=ft.FontWeight.W_700,
                letter_spacing=-0.18,
                color=palette.on_surface,
            ),
        ),
    ]
    if isinstance(count, ft.Control):
        header_controls.append(count)
    elif count:
        header_controls.append(
            ft.Text(
                count,
                font_family=FONT_BODY,
                size=13,
                weight=ft.FontWeight.W_600,
                color=palette.on_surface_variant,
            )
        )
    header_controls.append(ft.Container(expand=True))
    if action is not None:
        header_controls.append(action)

    return ft.Container(
        expand=expand,
        padding=20,
        border_radius=RADII.lg,
        bgcolor=palette.surface_container,
        border=ft.Border.all(1, palette.outline_variant),
        content=ft.Column(
            spacing=12,
            expand=True,
            controls=[
                ft.Row(
                    spacing=12,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=header_controls,
                ),
                content,
            ],
        ),
    )


def empty_state(
    *,
    palette: Palette,
    title: str,
    text: str,
    icon_src: str = "icon.png",
    expand: bool = True,
) -> ft.Container:
    """Centered empty state with the app icon, title and supporting copy."""
    icon = ft.Container(
        width=84,
        height=84,
        border_radius=24,
        shadow=ft.BoxShadow(
            blur_radius=18,
            offset=ft.Offset(0, 6),
            color=ft.Colors.with_opacity(0.28, palette.on_surface),
        ),
        content=ft.Image(
            src=icon_src,
            width=84,
            height=84,
            border_radius=24,
        ),
    )
    return ft.Container(
        expand=expand,
        alignment=ft.Alignment.CENTER,
        content=ft.Column(
            spacing=6,
            tight=True,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                icon,
                ft.Container(height=10),
                ft.Text(
                    title,
                    style=ft.TextStyle(
                        font_family=FONT_DISPLAY,
                        size=TYPE.title,
                        weight=ft.FontWeight.W_700,
                        letter_spacing=-0.2,
                        color=palette.on_surface,
                    ),
                    text_align=ft.TextAlign.CENTER,
                ),
                ft.Container(
                    width=TEXT_BODY_MAX_WIDTH,
                    content=ft.Text(
                        text,
                        font_family=FONT_BODY,
                        size=TYPE.body,
                        height=1.5,
                        color=palette.on_surface_variant,
                        text_align=ft.TextAlign.CENTER,
                    ),
                ),
            ],
        ),
    )


def output_folder_bar(
    path: str,
    *,
    palette: Palette,
    label: str = "Carpeta de salida",
) -> ft.Container:
    """Rounded bar with folder icon, label and mono path."""
    return ft.Container(
        height=44,
        padding=ft.Padding.symmetric(horizontal=16, vertical=0),
        border_radius=RADII.md,
        bgcolor=palette.surface_container_low,
        border=ft.Border.all(1, palette.outline_variant),
        content=ft.Row(
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                ft.Icon(
                    ft.Icons.FOLDER_OPEN,
                    size=18,
                    color=palette.on_surface_variant,
                ),
                ft.Text(
                    label,
                    font_family=FONT_BODY,
                    size=TYPE.small,
                    color=palette.on_surface_variant,
                    no_wrap=True,
                ),
                ft.Text(
                    path,
                    font_family=FONT_MONO,
                    size=TYPE.small,
                    color=palette.on_surface,
                    selectable=True,
                    expand=True,
                    max_lines=1,
                    overflow=ft.TextOverflow.ELLIPSIS,
                    tooltip=path,
                ),
            ],
        ),
    )
