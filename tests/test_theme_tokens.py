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
    for control in (
        header,
        rail,
        card,
        empty,
        folder,
        button,
        checkbox.container,
        text_field.container,
        dropdown.container,
    ):
        assert isinstance(control, ft.Control)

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

    home.mode_dd.value = "book"
    home.split_field.value = "50"
    home.quality_field.value = "70"
    snapshot = home.options_snapshot()
    restored_home = HomePage(page, LIGHT, initial_output_dir="/tmp/out")
    restored_home.apply_options_snapshot(snapshot)
    assert restored_home.options_summary_text() == "Libro · 50 capítulos · Calidad 70"

    restored = JobRow(
        Path("libro.pdf"),
        page,
        palette=LIGHT,
        on_open_folder=lambda p: None,
        outcome="done",
        status_text="Procesado",
        detail="resumen",
        outputs=("/tmp/out/libro.epub",),
        expanded=True,
        single_epub=True,
    )
    assert restored.single_cb is not None
    assert restored.single_cb.value is True
    assert restored.single_cb.disabled is True
    assert restored._view.folder_button.visible is True
    assert restored._view.detail_container.visible is True
    assert restored._view.pill_text.value == "Procesado"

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

def test_settings_page_and_theme_selector_smoke_with_flet() -> None:
    ft = pytest.importorskip("flet")
    from types import SimpleNamespace

    from ui.components import DEFAULT_DESTINATIONS
    from ui.components.settings import (
        SettingsRow,
        ThemeSelector,
        settings_group,
        settings_section_label,
    )
    from ui.pages.history import HistoryPage
    from ui.pages.home import HomePage
    from ui.pages.settings import SettingsPage
    from ui.shell import AppShell

    class _Page:
        padding = 20
        platform_brightness = SimpleNamespace(value="light")

        def update(self) -> None:
            pass

    page = _Page()
    selected: list[str] = []
    selector = ThemeSelector(
        palette=LIGHT,
        selected="system",
        on_change=selected.append,
    )
    assert selector.selected == "system"
    assert selector.segments["system"].bgcolor == LIGHT.secondary_container
    selector._click("dark")
    assert selected == ["dark"]
    assert selector.selected == "dark"
    assert selector.segments["dark"].bgcolor == LIGHT.secondary_container
    selector.set_enabled(False)
    selector._click("light")
    assert selected == ["dark"]
    selector.set_enabled(True)
    selector.set_selected("light")
    assert selector.selected == "light"

    row = SettingsRow(palette=LIGHT, title="Historial", supporting="3 conversiones")
    row.set_supporting("2 conversiones guardadas")
    assert row.supporting_text.value == "2 conversiones guardadas"
    group = settings_group(palette=LIGHT, content=row.container)
    label = settings_section_label(LIGHT, "Datos")
    assert isinstance(group, ft.Control)
    assert isinstance(label, ft.Control)

    theme_events: list[str] = []
    settings = SettingsPage(
        page,
        LIGHT,
        theme="system",
        on_theme_change=theme_events.append,
        on_open_options=lambda e: None,
        on_choose_folder=lambda e: None,
        on_open_history=lambda e: None,
    )
    assert settings.theme_selector.selected == "system"
    settings.theme_selector._click("dark")
    assert theme_events == ["dark"]
    settings.set_theme("light")
    assert settings.theme_selector.selected == "light"
    settings.set_theme_enabled(False)
    assert settings.theme_selector.enabled is False
    settings.set_theme_enabled(True)
    settings.set_options_summary("Libro · 10 capítulos · Calidad 70")
    assert settings.options_row.supporting_text.value == "Libro · 10 capítulos · Calidad 70"
    settings.set_output_path("/tmp/out")
    assert settings.folder_row.supporting_text.value == "/tmp/out"
    settings.set_history_count(1)
    assert settings.history_row.supporting_text.value == "1 conversión guardada"
    assert settings.about_row.supporting_text.value == "Versión 0.1.0 · macOS arm64"

    home = HomePage(page, LIGHT, initial_output_dir="/tmp/out")
    history = HistoryPage(page, LIGHT, on_open_folder=lambda path: None)
    shell = AppShell(
        page,
        LIGHT,
        views=[home.container, history.container, settings.container],
        destinations=DEFAULT_DESTINATIONS,
        selected_index=2,
    )
    assert len(shell.destinations) == 3
    assert shell.selected_index == 2
    assert settings.container.visible is True
    shell.select(1)
    assert history.container.visible is True
    assert settings.container.visible is False

def test_filled_field_wrappers_and_options_layout_with_flet() -> None:
    ft = pytest.importorskip("flet")
    from types import SimpleNamespace

    from ui import components
    from ui.pages.home import HomePage

    changes: list[str | None] = []
    text_field = components.m3_text_field(
        "Capítulos por parte", "100", palette=LIGHT, expand=True
    )
    assert isinstance(text_field.control.border, ft.NoInputBorder)
    assert text_field.control.filled is False
    assert text_field.control.label is None
    assert text_field.container.border.bottom.width == 2
    assert text_field.container.expand is True
    text_field.on_change = lambda e: changes.append(text_field.value)
    text_field.value = "50"
    assert text_field.value == "50"
    assert text_field.control.on_change is not None
    text_field.control.on_change(None)  # type: ignore[arg-type]
    assert changes == ["50"]

    dropdown = components.m3_dropdown(
        "Modo de capítulos",
        "auto",
        [("auto", "Automático"), ("book", "Libro")],
        palette=LIGHT,
        expand=True,
    )
    assert isinstance(dropdown.control.border, ft.NoInputBorder)
    assert dropdown.control.label is None
    dropdown.value = "book"
    assert dropdown.value == "book"

    events: list[bool] = []
    checkbox = components.m3_checkbox(
        "Portada automática",
        palette=LIGHT,
        on_change=lambda e: events.append(checkbox.value),
    )
    checkbox.toggle()
    assert checkbox.value is True
    assert events == [True]
    assert checkbox.box.bgcolor == LIGHT.primary
    checkbox.disabled = True
    checkbox.toggle()
    assert checkbox.value is True
    assert checkbox.container.on_click is None

    button = components.m3_button("Convertir", palette=LIGHT)
    assert button.style.elevation is not None
    assert all(value == 0 for value in button.style.elevation.values())
    assert all(
        value == ft.Colors.TRANSPARENT
        for value in button.style.shadow_color.values()
    )

    class _Page:
        padding = 20
        platform_brightness = SimpleNamespace(value="light")

        def update(self) -> None:
            pass

    home = HomePage(_Page(), LIGHT, initial_output_dir="/tmp/out")
    panel_body = home.options_panel.content
    assert isinstance(panel_body, ft.Column)
    fields_row = panel_body.controls[1]
    assert isinstance(fields_row, ft.ResponsiveRow)
    assert len(fields_row.controls) == 3
    for field in fields_row.controls:
        assert field.col[ft.ResponsiveRowBreakpoint.SM] == 12
        assert field.col[ft.ResponsiveRowBreakpoint.MD] == 4
    second_row = panel_body.controls[2]
    assert isinstance(second_row, ft.ResponsiveRow)
    checks_group = second_row.controls[0]
    assert isinstance(checks_group, ft.Row)
    assert checks_group.tight is True
    assert checks_group.col[ft.ResponsiveRowBreakpoint.SM] == 12
    assert checks_group.col[ft.ResponsiveRowBreakpoint.MD] == 8
    parallel = second_row.controls[1]
    assert isinstance(parallel, ft.Container)
    assert parallel.col[ft.ResponsiveRowBreakpoint.SM] == 12
    assert parallel.col[ft.ResponsiveRowBreakpoint.MD] == 4
    assert parallel.max_width == 300
    assert parallel.width is None
