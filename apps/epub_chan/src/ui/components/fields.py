"""Material 3 form fields: filled text fields, dropdowns and checkboxes."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

import flet as ft
from theme_tokens import FONT_BODY, RADII, TYPE, Palette


def field_label_style(palette: Palette) -> ft.TextStyle:
    """Static label style inside filled fields."""
    return ft.TextStyle(size=TYPE.label, color=palette.on_surface_variant)


def field_value_style(palette: Palette) -> ft.TextStyle:
    """Value text style shared by fields."""
    return ft.TextStyle(
        font_family=FONT_BODY,
        size=TYPE.body,
        weight=ft.FontWeight.W_600,
        color=palette.on_surface,
    )


def _field_container(
    *,
    palette: Palette,
    label: str,
    control: ft.Control,
    width: int | None = None,
    expand: bool | int | None = None,
    col: int | dict | None = None,
    max_width: int | None = None,
) -> tuple[ft.Container, ft.Text]:
    label_text = ft.Text(
        label,
        style=field_label_style(palette),
        max_lines=1,
        overflow=ft.TextOverflow.ELLIPSIS,
    )
    container = ft.Container(
        width=width,
        max_width=max_width,
        expand=expand,
        min_height=56,
        padding=ft.Padding.symmetric(horizontal=14, vertical=8),
        border_radius=RADII.md,
        bgcolor=palette.surface_container_highest,
        border=ft.Border.only(bottom=ft.BorderSide(2, palette.outline)),
        content=ft.Column(
            spacing=2,
            tight=True,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            controls=[label_text, control],
        ),
    )
    if col is not None:
        container.col = col
    return container, label_text


class M3TextField:
    """Filled M3 text field with static label inside and 2px bottom border."""

    def __init__(
        self,
        label: str,
        value: str,
        *,
        palette: Palette,
        width: int | None = None,
        keyboard_type: ft.KeyboardType | None = None,
        on_change: Callable[[ft.Event], None] | None = None,
        expand: bool | int | None = None,
        col: int | dict | None = None,
        max_width: int | None = None,
    ) -> None:
        self.palette = palette
        self.control = ft.TextField(
            value=value,
            keyboard_type=keyboard_type,
            on_change=on_change,
            border=ft.NoInputBorder(),
            filled=False,
            bgcolor=ft.Colors.TRANSPARENT,
            content_padding=ft.Padding.all(0),
            dense=True,
            text_style=field_value_style(palette),
            cursor_color=palette.primary,
        )
        self.container, self.label_text = _field_container(
            palette=palette,
            label=label,
            control=self.control,
            width=width,
            expand=expand,
            col=col,
            max_width=max_width,
        )

    @property
    def value(self) -> str | None:
        return self.control.value

    @value.setter
    def value(self, value: str | None) -> None:
        self.control.value = value

    @property
    def on_change(self) -> Callable[[ft.Event], None] | None:
        return self.control.on_change

    @on_change.setter
    def on_change(self, handler: Callable[[ft.Event], None] | None) -> None:
        self.control.on_change = handler

    @property
    def disabled(self) -> bool:
        return bool(self.control.disabled)

    @disabled.setter
    def disabled(self, value: bool) -> None:
        self.control.disabled = value
        self.container.opacity = 0.45 if value else 1.0


class M3Dropdown:
    """Filled M3 dropdown with static label inside, custom chevron and 2px bottom border."""

    def __init__(
        self,
        label: str,
        value: str,
        options: Sequence[tuple[str, str]],
        *,
        palette: Palette,
        width: int | None = None,
        on_select: Callable[[ft.Event], None] | None = None,
        expand: bool | int | None = None,
        col: int | dict | None = None,
        max_width: int | None = None,
    ) -> None:
        self.palette = palette
        self.control = ft.Dropdown(
            value=value,
            options=[ft.DropdownOption(key=key, text=text) for key, text in options],
            on_select=on_select,
            border=ft.NoInputBorder(),
            filled=False,
            bgcolor=ft.Colors.TRANSPARENT,
            content_padding=ft.Padding.all(0),
            dense=True,
            text_style=field_value_style(palette),
            trailing_icon=ft.Icon(
                ft.Icons.KEYBOARD_ARROW_DOWN,
                size=18,
                color=palette.on_surface_variant,
            ),
        )
        self.container, self.label_text = _field_container(
            palette=palette,
            label=label,
            control=self.control,
            width=width,
            expand=expand,
            col=col,
            max_width=max_width,
        )

    @property
    def value(self) -> str | None:
        return self.control.value

    @value.setter
    def value(self, value: str | None) -> None:
        self.control.value = value

    @property
    def on_select(self) -> Callable[[ft.Event], None] | None:
        return self.control.on_select

    @on_select.setter
    def on_select(self, handler: Callable[[ft.Event], None] | None) -> None:
        self.control.on_select = handler

    @property
    def disabled(self) -> bool:
        return bool(self.control.disabled)

    @disabled.setter
    def disabled(self, value: bool) -> None:
        self.control.disabled = value
        self.container.opacity = 0.45 if value else 1.0


class M3Checkbox:
    """Composed M3 checkbox with intrinsic width (18x18 box + label)."""

    def __init__(
        self,
        label: str,
        *,
        palette: Palette,
        value: bool = False,
        on_change: Callable[[ft.Event], None] | None = None,
        disabled: bool = False,
        tooltip: str | None = None,
        label_size: int = TYPE.body,
        dense: bool = True,
    ) -> None:
        self.palette = palette
        self.label = label
        self.label_size = label_size
        self._value = bool(value)
        self._on_change = on_change
        self._disabled = bool(disabled)
        self.box = ft.Container(
            width=18,
            height=18,
            border_radius=RADII.xs,
            alignment=ft.Alignment.CENTER,
            content=ft.Icon(
                ft.Icons.CHECK,
                size=12,
                color=palette.on_primary,
            ),
        )
        self.label_text = ft.Text(
            label,
            font_family=FONT_BODY,
            size=label_size,
            color=palette.on_surface,
        )
        self.container = ft.Container(
            tooltip=tooltip,
            opacity=0.45 if self._disabled else 1.0,
            content=ft.Row(
                spacing=8,
                tight=True,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[self.box, self.label_text],
            ),
        )
        self._apply_state()

    @property
    def value(self) -> bool:
        return self._value

    @value.setter
    def value(self, value: bool) -> None:
        self._value = bool(value)
        self._apply_state()

    @property
    def on_change(self) -> Callable[[ft.Event], None] | None:
        return self._on_change

    @on_change.setter
    def on_change(self, handler: Callable[[ft.Event], None] | None) -> None:
        self._on_change = handler

    @property
    def disabled(self) -> bool:
        return self._disabled

    @disabled.setter
    def disabled(self, value: bool) -> None:
        self._disabled = bool(value)
        self.container.opacity = 0.45 if self._disabled else 1.0
        self.container.on_click = None if self._disabled else self.toggle

    def _apply_state(self) -> None:
        palette = self.palette
        self.box.bgcolor = palette.primary if self._value else ft.Colors.TRANSPARENT
        self.box.border = ft.Border.all(
            2, palette.primary if self._value else palette.outline
        )
        icon = self.box.content
        assert isinstance(icon, ft.Icon)
        icon.visible = self._value
        self.container.on_click = None if self._disabled else self.toggle

    def toggle(self, event: ft.Event | None = None) -> None:
        """Toggle the checkbox unless disabled and notify `on_change`."""
        if self._disabled:
            return
        self._value = not self._value
        self._apply_state()
        if self._on_change is not None:
            self._on_change(event)  # type: ignore[arg-type]


def m3_text_field(
    label: str,
    value: str,
    *,
    palette: Palette,
    width: int | None = None,
    keyboard_type: ft.KeyboardType | None = None,
    on_change: Callable[[ft.Event], None] | None = None,
    expand: bool | int | None = None,
    col: int | dict | None = None,
    max_width: int | None = None,
) -> M3TextField:
    """Build a filled M3 text field wrapper."""
    return M3TextField(
        label,
        value,
        palette=palette,
        width=width,
        keyboard_type=keyboard_type,
        on_change=on_change,
        expand=expand,
        col=col,
        max_width=max_width,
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
    col: int | dict | None = None,
    max_width: int | None = None,
) -> M3Dropdown:
    """Build a filled M3 dropdown wrapper."""
    return M3Dropdown(
        label,
        value,
        options,
        palette=palette,
        width=width,
        on_select=on_select,
        expand=expand,
        col=col,
        max_width=max_width,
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
) -> M3Checkbox:
    """Build a composed M3 checkbox."""
    return M3Checkbox(
        label,
        palette=palette,
        value=value,
        on_change=on_change,
        disabled=disabled,
        tooltip=tooltip,
        label_size=label_size,
        dense=dense,
    )


def checkbox_row(
    controls: Sequence[Any],
    *,
    spacing: int = 28,
) -> ft.Row:
    """Lay out checkboxes in an intrinsic-width horizontal row."""
    return ft.Row(
        spacing=spacing,
        tight=True,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        controls=list(controls),
    )
