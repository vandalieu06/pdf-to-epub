"""Generic Material 3 settings components: groups, rows and theme selector."""

from __future__ import annotations

from collections.abc import Callable

import flet as ft
from theme_tokens import FONT_BODY, RADII, TYPE, Palette

ThemeOption = tuple[str, str, ft.IconData]

THEME_OPTIONS: tuple[ThemeOption, ...] = (
    ("system", "Automático", ft.Icons.AUTO_MODE),
    ("light", "Claro", ft.Icons.LIGHT_MODE),
    ("dark", "Oscuro", ft.Icons.DARK_MODE),
)


def _normalize_theme(value: object) -> str:
    text = str(value or "").strip().lower()
    return text if text in ("system", "light", "dark") else "system"


def settings_group(
    *,
    palette: Palette,
    content: ft.Control,
    padding: int = 0,
) -> ft.Container:
    """M3 settings group: bordered surface-container card wrapping rows."""
    return ft.Container(
        bgcolor=palette.surface_container,
        border=ft.Border.all(1, palette.outline_variant),
        border_radius=RADII.lg,
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        padding=padding,
        content=content,
    )


def settings_section_label(palette: Palette, text: str) -> ft.Container:
    """Small section label above a settings group."""
    return ft.Container(
        margin=ft.Padding.only(left=4, right=4, top=10, bottom=6),
        content=ft.Text(
            text,
            font_family=FONT_BODY,
            size=TYPE.small,
            weight=ft.FontWeight.W_600,
            color=palette.on_surface_variant,
        ),
    )


class SettingsRow:
    """M3 settings row: title, supporting text and optional chevron."""

    def __init__(
        self,
        *,
        palette: Palette,
        title: str,
        supporting: str = "",
        on_click: Callable[[ft.Event], None] | None = None,
        show_chevron: bool = True,
        divider: bool = True,
        disabled: bool = False,
    ) -> None:
        self.palette = palette
        self.on_click = on_click
        self.disabled = disabled
        self.title_text = ft.Text(
            title,
            font_family=FONT_BODY,
            size=TYPE.body,
            weight=ft.FontWeight.W_600,
            color=palette.on_surface,
        )
        self.supporting_text = ft.Text(
            supporting,
            font_family=FONT_BODY,
            size=TYPE.small,
            color=palette.on_surface_variant,
            max_lines=1,
            overflow=ft.TextOverflow.ELLIPSIS,
            tooltip=supporting or None,
            visible=bool(supporting),
        )
        info = ft.Container(
            expand=True,
            content=ft.Column(
                spacing=2,
                tight=True,
                controls=[self.title_text, self.supporting_text],
            ),
        )
        controls: list[ft.Control] = [info]
        if show_chevron:
            controls.append(
                ft.Icon(
                    ft.Icons.CHEVRON_RIGHT,
                    size=18,
                    color=palette.on_surface_variant,
                )
            )
        self.container = ft.Container(
            min_height=60,
            padding=ft.Padding.symmetric(horizontal=16, vertical=12),
            border=(
                ft.Border.only(bottom=ft.BorderSide(1, palette.outline_variant))
                if divider
                else None
            ),
            on_click=on_click if not disabled else None,
            opacity=0.45 if disabled else 1.0,
            content=ft.Row(
                spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=controls,
            ),
        )

    def set_supporting(self, text: str) -> None:
        self.supporting_text.value = text
        self.supporting_text.tooltip = text or None
        self.supporting_text.visible = bool(text)


class ThemeSelector:
    """Segmented M3 control: Automático / Claro / Oscuro."""

    def __init__(
        self,
        *,
        palette: Palette,
        selected: str = "system",
        on_change: Callable[[str], None] | None = None,
    ) -> None:
        self.palette = palette
        self.selected = _normalize_theme(selected)
        self.on_change = on_change
        self.enabled = True
        self.segments: dict[str, ft.Container] = {}
        self.container = ft.Container(
            height=40,
            border=ft.Border.all(1, palette.outline),
            border_radius=RADII.pill,
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
            content=ft.Row(spacing=0, controls=[]),
        )
        self._render()

    def _render(self) -> None:
        palette = self.palette
        controls: list[ft.Control] = []
        self.segments = {}
        for index, (value, label, icon) in enumerate(THEME_OPTIONS):
            active = value == self.selected
            foreground = (
                palette.on_secondary_container
                if active
                else palette.on_surface_variant
            )
            segment = ft.Container(
                expand=True,
                height=40,
                alignment=ft.Alignment.CENTER,
                bgcolor=palette.secondary_container if active else ft.Colors.TRANSPARENT,
                border=(
                    ft.Border.only(right=ft.BorderSide(1, palette.outline))
                    if index < len(THEME_OPTIONS) - 1
                    else None
                ),
                on_click=(
                    (lambda e, v=value: self._click(v))
                    if self.enabled and self.on_change is not None
                    else None
                ),
                tooltip=label,
                content=ft.Row(
                    spacing=4,
                    tight=True,
                    alignment=ft.MainAxisAlignment.CENTER,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    controls=[
                        ft.Icon(
                            ft.Icons.CHECK if active else icon,
                            size=14 if active else 16,
                            color=foreground,
                        ),
                        ft.Text(
                            label,
                            font_family=FONT_BODY,
                            size=13,
                            weight=ft.FontWeight.W_600,
                            color=foreground,
                        ),
                    ],
                ),
            )
            self.segments[value] = segment
            controls.append(segment)
        self.container.content = ft.Row(spacing=0, controls=controls)
        self.container.opacity = 1.0 if self.enabled else 0.45

    def _click(self, value: str) -> None:
        if not self.enabled:
            return
        self.set_selected(value)
        if self.on_change is not None:
            self.on_change(value)

    def set_selected(self, value: str) -> None:
        """Update the active segment without firing `on_change`."""
        self.selected = _normalize_theme(value)
        self._render()

    def set_enabled(self, enabled: bool) -> None:
        """Enable or disable interaction while keeping the selection."""
        self.enabled = bool(enabled)
        self._render()


def theme_row(palette: Palette, selector: ThemeSelector) -> ft.Container:
    """Tema block: title, supporting copy and the segmented selector."""
    return ft.Container(
        padding=ft.Padding.symmetric(horizontal=16, vertical=14),
        content=ft.Column(
            spacing=2,
            tight=True,
            controls=[
                ft.Text(
                    "Tema",
                    font_family=FONT_BODY,
                    size=TYPE.body,
                    weight=ft.FontWeight.W_600,
                    color=palette.on_surface,
                ),
                ft.Text(
                    "Elige cómo se ve EPUB-chan",
                    font_family=FONT_BODY,
                    size=TYPE.small,
                    color=palette.on_surface_variant,
                ),
                ft.Container(
                    margin=ft.Padding.only(top=10),
                    content=selector.container,
                ),
            ],
        ),
    )
