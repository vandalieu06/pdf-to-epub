"""Material 3 design tokens for EPUB-chan (pure Python, no Flet imports).

Single source of truth for the palette and dimensions defined in the Doop canvas
`GCUIVhqfxd` (theme collection `EPUB-chan`, modes Light and Dark). UI modules read a
`Palette` from here; no other file in `apps/epub_chan/src` should contain hex colors.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

ThemePreference = Literal["system", "light", "dark"]
SystemBrightness = Literal["light", "dark"]


@dataclass(frozen=True, slots=True)
class Palette:
    """Material 3 color roles for one theme mode."""

    primary: str
    on_primary: str
    primary_container: str
    on_primary_container: str
    secondary: str
    on_secondary: str
    secondary_container: str
    on_secondary_container: str
    tertiary: str
    on_tertiary: str
    tertiary_container: str
    on_tertiary_container: str
    error: str
    on_error: str
    error_container: str
    on_error_container: str
    success: str
    on_success: str
    success_container: str
    on_success_container: str
    background: str
    on_background: str
    surface: str
    on_surface: str
    on_surface_variant: str
    surface_container_lowest: str
    surface_container_low: str
    surface_container: str
    surface_container_high: str
    surface_container_highest: str
    outline: str
    outline_variant: str
    inverse_surface: str
    inverse_on_surface: str
    inverse_primary: str


@dataclass(frozen=True, slots=True)
class Radii:
    xs: int = 4
    sm: int = 8
    md: int = 12
    lg: int = 16
    xl: int = 28
    pill: int = 999


@dataclass(frozen=True, slots=True)
class TypeScale:
    label: int = 11
    small: int = 12
    body: int = 14
    subtitle: int = 16
    title: int = 20
    headline: int = 26
    display: int = 34


LIGHT = Palette(
    primary="#B3260F",
    on_primary="#FFFFFF",
    primary_container="#FFDAD3",
    on_primary_container="#3F0B02",
    secondary="#7A5900",
    on_secondary="#FFFFFF",
    secondary_container="#FFDEA6",
    on_secondary_container="#271900",
    tertiary="#4F6354",
    on_tertiary="#FFFFFF",
    tertiary_container="#D2E8D3",
    on_tertiary_container="#0B1F12",
    error="#BA1A1A",
    on_error="#FFFFFF",
    error_container="#FFDAD6",
    on_error_container="#410002",
    success="#2F6B3F",
    on_success="#FFFFFF",
    success_container="#CCEBD2",
    on_success_container="#0B2B14",
    background="#FFF8F5",
    on_background="#1D1716",
    surface="#FFF8F5",
    on_surface="#1D1716",
    on_surface_variant="#56423E",
    surface_container_lowest="#FFFFFF",
    surface_container_low="#FBF1EC",
    surface_container="#F5EAE5",
    surface_container_high="#EFE4DF",
    surface_container_highest="#E9DDD8",
    outline="#8A726D",
    outline_variant="#DDC1BB",
    inverse_surface="#372F2D",
    inverse_on_surface="#FCEEEA",
    inverse_primary="#FFB4A5",
)

DARK = Palette(
    primary="#FFB4A5",
    on_primary="#5A1405",
    primary_container="#8A1D0B",
    on_primary_container="#FFDAD3",
    secondary="#F0C24B",
    on_secondary="#402D00",
    secondary_container="#5C4200",
    on_secondary_container="#FFDEA6",
    tertiary="#B7CCB8",
    on_tertiary="#233729",
    tertiary_container="#394D3D",
    on_tertiary_container="#D3E8D4",
    error="#FFB4AB",
    on_error="#690005",
    error_container="#93000A",
    on_error_container="#FFDAD6",
    success="#93D6A3",
    on_success="#00391A",
    success_container="#16502B",
    on_success_container="#C9EBCF",
    background="#171211",
    on_background="#F3DFDB",
    surface="#171211",
    on_surface="#F3DFDB",
    on_surface_variant="#D8C1BB",
    surface_container_lowest="#110D0C",
    surface_container_low="#201A18",
    surface_container="#251F1D",
    surface_container_high="#302826",
    surface_container_highest="#3B3230",
    outline="#A18B86",
    outline_variant="#53433F",
    inverse_surface="#F3DFDB",
    inverse_on_surface="#3B2F2D",
    inverse_primary="#B3260F",
)

PALETTES: dict[str, Palette] = {"light": LIGHT, "dark": DARK}

RADII = Radii()

SPACING: dict[int, int] = {
    1: 4,
    2: 8,
    3: 12,
    4: 16,
    5: 20,
    6: 24,
    7: 32,
    8: 40,
    9: 56,
    10: 80,
}

TYPE = TypeScale()

FONT_DISPLAY = "Manrope"
FONT_BODY = "Roboto"
FONT_MONO = "JetBrainsMono"

FONT_WEIGHT_REGULAR = 400
FONT_WEIGHT_MEDIUM = 500
FONT_WEIGHT_SEMIBOLD = 600
FONT_WEIGHT_BOLD = 700
FONT_WEIGHT_EXTRABOLD = 800

CONTENT_MAX_WIDTH = 1112
TEXT_BODY_MAX_WIDTH = 420

# Local asset files bundled by Flet (relative to `src/assets`).
FONT_ASSETS: dict[str, str] = {
    FONT_DISPLAY: "fonts/Manrope-Variable.ttf",
    FONT_BODY: "fonts/Roboto-Variable.ttf",
    FONT_MONO: "fonts/JetBrainsMono-Variable.ttf",
}


def _normalize_choice(value: object, allowed: tuple[str, ...], default: str) -> str:
    text = str(getattr(value, "value", value) or "").strip().lower()
    return text if text in allowed else default


def _normalize_brightness(value: object) -> SystemBrightness:
    text = str(getattr(value, "value", value) or "").strip().lower()
    return "dark" if text == "dark" else "light"


def palette_for(preference: str | None, system_brightness: object = "light") -> Palette:
    """Resolve the active palette from the theme preference and OS brightness."""
    choice = _normalize_choice(preference, ("system", "light", "dark"), "system")
    if choice == "light":
        return LIGHT
    if choice == "dark":
        return DARK
    return DARK if _normalize_brightness(system_brightness) == "dark" else LIGHT
