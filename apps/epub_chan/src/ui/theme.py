"""Flet theme, fonts and palette resolution for EPUB-chan."""

from __future__ import annotations

from pathlib import Path

import flet as ft
from theme_tokens import (
    DARK,
    FONT_ASSETS,
    FONT_BODY,
    FONT_DISPLAY,
    LIGHT,
    RADII,
    TYPE,
    Palette,
    palette_for,
)

_ASSETS_DIR = Path(__file__).resolve().parents[1] / "assets"


def _normalize_preference(preference: str | None) -> str:
    text = str(preference or "").strip().lower()
    return text if text in ("system", "light", "dark") else "system"


def theme_mode_for(preference: str | None) -> ft.ThemeMode:
    """Map a persisted theme preference to a Flet `ThemeMode`."""
    choice = _normalize_preference(preference)
    if choice == "light":
        return ft.ThemeMode.LIGHT
    if choice == "dark":
        return ft.ThemeMode.DARK
    return ft.ThemeMode.SYSTEM


def available_font_assets(assets_dir: Path | None = None) -> dict[str, str]:
    """Return the bundled font map, skipping files missing from the assets dir."""
    base = Path(assets_dir) if assets_dir is not None else _ASSETS_DIR
    return {
        family: relative
        for family, relative in FONT_ASSETS.items()
        if (base / relative).is_file()
    }


def register_fonts(page: ft.Page) -> dict[str, str]:
    """Register bundled Manrope/Roboto/JetBrains Mono fonts on the page."""
    fonts = available_font_assets()
    if fonts:
        page.fonts = fonts
    return fonts


def build_color_scheme(palette: Palette) -> ft.ColorScheme:
    """Translate a Doop palette into Flet's Material 3 `ColorScheme`."""
    return ft.ColorScheme(
        primary=palette.primary,
        on_primary=palette.on_primary,
        primary_container=palette.primary_container,
        on_primary_container=palette.on_primary_container,
        secondary=palette.secondary,
        on_secondary=palette.on_secondary,
        secondary_container=palette.secondary_container,
        on_secondary_container=palette.on_secondary_container,
        tertiary=palette.tertiary,
        on_tertiary=palette.on_tertiary,
        tertiary_container=palette.tertiary_container,
        on_tertiary_container=palette.on_tertiary_container,
        error=palette.error,
        on_error=palette.on_error,
        error_container=palette.error_container,
        on_error_container=palette.on_error_container,
        surface=palette.surface,
        on_surface=palette.on_surface,
        on_surface_variant=palette.on_surface_variant,
        outline=palette.outline,
        outline_variant=palette.outline_variant,
        inverse_surface=palette.inverse_surface,
        on_inverse_surface=palette.inverse_on_surface,
        inverse_primary=palette.inverse_primary,
        surface_container_lowest=palette.surface_container_lowest,
        surface_container_low=palette.surface_container_low,
        surface_container=palette.surface_container,
        surface_container_high=palette.surface_container_high,
        surface_container_highest=palette.surface_container_highest,
    )


def _text_style(
    palette: Palette,
    *,
    family: str,
    size: int,
    weight: ft.FontWeight,
    color: str,
    height: float | None = None,
    letter_spacing: float | None = None,
) -> ft.TextStyle:
    return ft.TextStyle(
        font_family=family,
        size=size,
        weight=weight,
        color=color,
        height=height,
        letter_spacing=letter_spacing,
    )


def build_text_theme(palette: Palette) -> ft.TextTheme:
    """Material 3 text theme: Manrope for headings, Roboto for UI/body."""
    return ft.TextTheme(
        display_large=_text_style(
            palette,
            family=FONT_DISPLAY,
            size=TYPE.display,
            weight=ft.FontWeight.W_800,
            color=palette.on_surface,
            height=1.15,
            letter_spacing=-0.68,
        ),
        display_medium=_text_style(
            palette,
            family=FONT_DISPLAY,
            size=TYPE.headline,
            weight=ft.FontWeight.W_800,
            color=palette.on_surface,
            height=1.15,
            letter_spacing=-0.52,
        ),
        display_small=_text_style(
            palette,
            family=FONT_DISPLAY,
            size=TYPE.title,
            weight=ft.FontWeight.W_700,
            color=palette.on_surface,
            height=1.2,
            letter_spacing=-0.2,
        ),
        headline_large=_text_style(
            palette,
            family=FONT_DISPLAY,
            size=TYPE.headline,
            weight=ft.FontWeight.W_800,
            color=palette.on_surface,
            height=1.15,
            letter_spacing=-0.52,
        ),
        headline_medium=_text_style(
            palette,
            family=FONT_DISPLAY,
            size=TYPE.title,
            weight=ft.FontWeight.W_700,
            color=palette.on_surface,
            height=1.2,
            letter_spacing=-0.2,
        ),
        headline_small=_text_style(
            palette,
            family=FONT_DISPLAY,
            size=18,
            weight=ft.FontWeight.W_700,
            color=palette.on_surface,
            height=1.2,
            letter_spacing=-0.18,
        ),
        title_large=_text_style(
            palette,
            family=FONT_DISPLAY,
            size=TYPE.title,
            weight=ft.FontWeight.W_700,
            color=palette.on_surface,
        ),
        title_medium=_text_style(
            palette,
            family=FONT_BODY,
            size=TYPE.subtitle,
            weight=ft.FontWeight.W_600,
            color=palette.on_surface,
        ),
        title_small=_text_style(
            palette,
            family=FONT_BODY,
            size=TYPE.body,
            weight=ft.FontWeight.W_600,
            color=palette.on_surface,
        ),
        body_large=_text_style(
            palette,
            family=FONT_BODY,
            size=TYPE.body,
            weight=ft.FontWeight.W_400,
            color=palette.on_surface,
            height=1.5,
        ),
        body_medium=_text_style(
            palette,
            family=FONT_BODY,
            size=TYPE.body,
            weight=ft.FontWeight.W_400,
            color=palette.on_surface,
            height=1.5,
        ),
        body_small=_text_style(
            palette,
            family=FONT_BODY,
            size=TYPE.small,
            weight=ft.FontWeight.W_400,
            color=palette.on_surface_variant,
            height=1.4,
        ),
        label_large=_text_style(
            palette,
            family=FONT_BODY,
            size=TYPE.body,
            weight=ft.FontWeight.W_600,
            color=palette.primary,
        ),
        label_medium=_text_style(
            palette,
            family=FONT_BODY,
            size=TYPE.small,
            weight=ft.FontWeight.W_600,
            color=palette.on_surface,
        ),
        label_small=_text_style(
            palette,
            family=FONT_BODY,
            size=TYPE.label,
            weight=ft.FontWeight.W_500,
            color=palette.on_surface_variant,
        ),
    )


def _input_decoration_theme(palette: Palette) -> ft.InputDecorationTheme:
    return ft.InputDecorationTheme(
        filled=True,
        fill_color=palette.surface_container_highest,
        border=ft.UnderlineInputBorder(
            side=ft.BorderSide(2, palette.outline),
            border_radius=ft.BorderRadius.only(
                top_left=RADII.md, top_right=RADII.md
            ),
        ),
        label_style=ft.TextStyle(
            size=TYPE.label, color=palette.on_surface_variant
        ),
        floating_label_style=ft.TextStyle(
            size=TYPE.label, color=palette.on_surface_variant
        ),
        hint_style=ft.TextStyle(size=TYPE.body, color=palette.on_surface_variant),
        content_padding=ft.Padding.symmetric(horizontal=14, vertical=8),
    )


def _navigation_rail_theme(palette: Palette) -> ft.NavigationRailTheme:
    return ft.NavigationRailTheme(
        bgcolor=palette.surface_container_low,
        indicator_color=palette.primary_container,
        elevation=0,
        indicator_shape=ft.StadiumBorder(),
        selected_label_text_style=ft.TextStyle(
            size=TYPE.small,
            weight=ft.FontWeight.W_600,
            color=palette.on_surface,
        ),
        unselected_label_text_style=ft.TextStyle(
            size=TYPE.small,
            weight=ft.FontWeight.W_600,
            color=palette.on_surface_variant,
        ),
    )


def build_theme(palette: Palette) -> ft.Theme:
    """Build one `ft.Theme` from a Doop palette."""
    return ft.Theme(
        color_scheme=build_color_scheme(palette),
        use_material3=True,
        font_family=FONT_BODY,
        scaffold_bgcolor=palette.background,
        canvas_color=palette.background,
        card_bgcolor=palette.surface_container,
        text_theme=build_text_theme(palette),
        input_decoration_theme=_input_decoration_theme(palette),
        navigation_rail_theme=_navigation_rail_theme(palette),
        checkbox_theme=ft.CheckboxTheme(
            fill_color={
                ft.ControlState.SELECTED: palette.primary,
                ft.ControlState.DEFAULT: ft.Colors.TRANSPARENT,
            },
            check_color=palette.on_primary,
            border_side=ft.BorderSide(2, palette.outline),
            shape=ft.RoundedRectangleBorder(radius=RADII.xs),
        ),
    )


def build_themes() -> tuple[ft.Theme, ft.Theme]:
    """Return `(light_theme, dark_theme)`."""
    return build_theme(LIGHT), build_theme(DARK)


def active_palette(page: ft.Page, preference: str | None) -> Palette:
    """Resolve the palette for the persisted preference and OS brightness."""
    brightness = getattr(page, "platform_brightness", None)
    return palette_for(preference, getattr(brightness, "value", brightness))


def apply_theme(page: ft.Page, preference: str | None = "system") -> Palette:
    """Apply light/dark themes and the chosen mode; return the active palette."""
    light_theme, dark_theme = build_themes()
    page.theme = light_theme
    page.dark_theme = dark_theme
    page.theme_mode = theme_mode_for(preference)
    palette = active_palette(page, preference)
    page.bgcolor = palette.background
    return palette
