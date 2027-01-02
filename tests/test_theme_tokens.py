from __future__ import annotations

import dataclasses
import re
from pathlib import Path

import pytest
from theme_tokens import (
    DARK,
    FONT_ASSETS,
    LIGHT,
    RADII,
    SPACING,
    TYPE,
    Palette,
    palette_for,
)

APP_SRC = Path(__file__).resolve().parents[1] / "apps" / "epub_chan" / "src"


def test_palettes_define_every_role() -> None:
    roles = [field.name for field in dataclasses.fields(Palette)]
    assert len(roles) == 35
    for palette in (LIGHT, DARK):
        for role in roles:
            value = getattr(palette, role)
            assert re.fullmatch(r"#[0-9A-F]{6}", value), (role, value)


def test_palette_matches_doop_tokens() -> None:
    assert LIGHT.primary == "#B3260F"
    assert LIGHT.background == "#FFF8F5"
    assert LIGHT.surface_container_highest == "#E9DDD8"
    assert LIGHT.success_container == "#CCEBD2"
    assert LIGHT.error_container == "#FFDAD6"
    assert DARK.primary == "#FFB4A5"
    assert DARK.background == "#171211"
    assert DARK.success_container == "#16502B"
    assert DARK.error_container == "#93000A"
    assert DARK.on_surface_variant == "#D8C1BB"


def test_palette_for_resolves_preference_and_system_brightness() -> None:
    assert palette_for("light", "dark") is LIGHT
    assert palette_for("dark", "light") is DARK
    assert palette_for("system", "light") is LIGHT
    assert palette_for("system", "dark") is DARK
    assert palette_for(None, "dark") is DARK
    assert palette_for("weird", "light") is LIGHT

    class _Brightness:
        value = "dark"

    assert palette_for("system", _Brightness()) is DARK


def test_dimensions_and_fonts() -> None:
    assert (RADII.xs, RADII.sm, RADII.md, RADII.lg, RADII.xl, RADII.pill) == (
        4,
        8,
        12,
        16,
        28,
        999,
    )
    assert SPACING[1] == 4 and SPACING[10] == 80
    assert (TYPE.label, TYPE.small, TYPE.body, TYPE.title, TYPE.display) == (
        11,
        12,
        14,
        20,
        34,
    )
    for family, relative in FONT_ASSETS.items():
        assert (APP_SRC / "assets" / relative).is_file(), family
        license_file = APP_SRC / "assets" / "fonts" / f"{family}-OFL.txt"
        assert license_file.is_file(), family


def test_no_hex_colors_outside_tokens_module() -> None:
    sources = [
        path
        for path in APP_SRC.rglob("*.py")
        if "\\.venv" not in path.parts and path.name != "theme_tokens.py"
    ]
    offenders: list[tuple[str, str]] = []
    for path in sources:
        text = path.read_text(encoding="utf-8")
        for match in re.findall(r"""["']#[0-9A-Fa-f]{3,8}["']""", text):
            offenders.append((str(path.relative_to(APP_SRC)), match))
    assert offenders == []


def test_theme_mode_for_with_flet() -> None:
    ft = pytest.importorskip("flet")
    from ui.theme import theme_mode_for

    assert theme_mode_for("light") == ft.ThemeMode.LIGHT
    assert theme_mode_for("dark") == ft.ThemeMode.DARK
    assert theme_mode_for("system") == ft.ThemeMode.SYSTEM
    assert theme_mode_for("bogus") == ft.ThemeMode.SYSTEM
    assert theme_mode_for(None) == ft.ThemeMode.SYSTEM


def test_theme_and_components_smoke_with_flet() -> None:
    pytest.importorskip("flet")
    import flet as ft
    from ui import components
    from ui.theme import build_themes

    light_theme, dark_theme = build_themes()
    assert light_theme.color_scheme.primary == LIGHT.primary
    assert dark_theme.color_scheme.primary == DARK.primary

    header = components.page_header("Inicio", palette=LIGHT)
    rail = components.navigation_rail(palette=LIGHT, selected_index=0)
    card = components.section_card(
        palette=LIGHT, title="Cola", count="0/0", content=ft.Column()
    )
    empty = components.empty_state(
        palette=LIGHT, title="Aún no hay PDFs", text="Elige un PDF"
    )
    folder = components.output_folder_bar("/tmp/out", palette=LIGHT)
    button = components.m3_button("Convertir", palette=LIGHT)
    checkbox = components.m3_checkbox("Portada automática", palette=LIGHT)
    text_field = components.m3_text_field("Modo", "auto", palette=LIGHT)
    dropdown = components.m3_dropdown(
        "Modo", "auto", [("auto", "Automático")], palette=LIGHT
    )
    for control in (header, rail, card, empty, folder, button, checkbox, text_field):
        assert isinstance(control, ft.Control)
    assert isinstance(dropdown, ft.Control)

    row = components.queue_row(
        palette=LIGHT,
        name="libro.pdf",
        tone="pending",
        status="En cola",
        show_single=True,
    )
    assert row.pill_text.value == "En cola"
    row.set_tone("running", "Procesando")
    assert row.spinner.visible is True
    assert row.dot.visible is False
    row.set_tone("done", "Hecho")
    assert row.spinner.visible is False
    assert row.pill.bgcolor == LIGHT.success_container
    row.set_expanded(True)
    assert row.detail_container.visible is True

def test_pages_and_shell_smoke_with_flet() -> None:
    ft = pytest.importorskip("flet")
    from types import SimpleNamespace

    from app_logic import HistoryEntry
    from ui.components import DEFAULT_DESTINATIONS, JobRow
    from ui.pages.history import HistoryPage
    from ui.pages.home import HomePage
    from ui.shell import AppShell

    class _Page:
        padding = 20
        platform_brightness = SimpleNamespace(value="light")

        def update(self) -> None:
            pass

    page = _Page()
    home = HomePage(page, LIGHT, initial_output_dir="/tmp/out")
    history = HistoryPage(page, LIGHT, on_open_folder=lambda path: None)

    assert home.options_expanded is True
    assert home.options_slot.visible is True
    assert home.empty_state.visible is True
    assert home.jobs_col.visible is False
    home.set_options_expanded(False)
    assert home.options_expanded is False
    assert home.options_slot.visible is False
    assert home.options_btn.icon == ft.Icons.EXPAND_MORE
    home.progress_text.value = "1/1"
    home.set_output_path("/tmp/other")
    assert home.folder_slot.content is not None

    shell = AppShell(
        page,
        LIGHT,
        views=[home.container, history.container],
        destinations=DEFAULT_DESTINATIONS[:2],
    )
    assert page.padding == 0
    assert shell.root.spacing == 0
    assert shell.root.controls[0].width == 88
    assert shell.root.controls[1].padding.left == 36
    assert home.container.visible is True
    assert history.container.visible is False
    shell.select(1)
    assert shell.selected_index == 1
    assert home.container.visible is False
    assert history.container.visible is True

    job = JobRow(Path("libro.pdf"), page, palette=LIGHT, on_open_folder=lambda p: None)
    home.add_job(job)
    assert home.empty_state.visible is False
    assert home.jobs_col.visible is True
    assert job.single_cb is not None and job.single_cb.disabled is False
    job.set_status("Procesando", "running")
    assert job._view.spinner.visible is True
    job.set_status("Procesado", "done")
    assert job._view.spinner.visible is False
    job.add_output(Path("/tmp/out/libro.epub"))
    assert job._view.folder_button.visible is True
    job.set_status("Error", "error")
    assert job.expanded is True
    assert job._view.detail_container.visible is True
    job.set_status("Cancelado", "cancelled")
    assert job.single_cb.disabled is True
    home.remove_job(job)
    assert home.empty_state.visible is True
    assert home.jobs_col.visible is False

    history.render([])
    assert history.count_text.value == "0"
    assert history.history_empty.visible is True
    assert history.clear_history_btn.disabled is True
    entries = [
        HistoryEntry("a.pdf", "/tmp/a.pdf", ("/tmp/a.epub",), "2026-12-29T14:32:00", "1 capítulo"),
        HistoryEntry(
            "b.pdf",
            "/tmp/b.pdf",
            ("/tmp/b.part01.epub", "/tmp/b.part02.epub"),
            "2026-12-28T21:08:00",
            "2 partes",
        ),
    ]
    history.render(entries)
    assert history.count_text.value == "2"
    assert history.history_empty.visible is False
    assert history.history_col.visible is True
    assert history.clear_history_btn.disabled is False
    history.prepend(entries[0])
    assert history.count_text.value == "3"
