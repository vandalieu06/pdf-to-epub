---
code: "49"
title: "Pantalla Ajustes y selector de tema de EPUB-chan"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2027-01-02
tags: [spec, sdd]
affected_files:
  - apps/epub_chan/src/main.py
  - apps/epub_chan/src/ui/shell.py
  - apps/epub_chan/src/ui/components/settings.py
  - apps/epub_chan/src/ui/components/__init__.py
  - apps/epub_chan/src/ui/components/queue_row.py
  - apps/epub_chan/src/ui/pages/settings.py
  - apps/epub_chan/src/ui/pages/home.py
  - apps/epub_chan/src/ui/pages/history.py
  - apps/epub_chan/src/app_logic.py
  - tests/test_app_logic.py
  - tests/test_theme_tokens.py
  - apps/epub_chan/README.md
  - docs/arquitectura.md
  - docs/uso.md
  - docs/features.md
  - specs/0.3.0/00-changelog.md
---

# 49 — Pantalla Ajustes y selector de tema de EPUB-chan

## Purpose

Añadir la tercera vista del rail (**Ajustes**) con el patrón genérico Material 3 de ajustes
(grupos compactos y filas con título + supporting text), el selector segmentado de tema
**Automático / Claro / Oscuro** conectado a `AppSettings.theme`, y el cambio de tema en
caliente persistente sin reconstruir/romper la cola ni el historial. Cierra la iteración
de diseño desktop de EPUB-chan (specs 47–49).

## Context

- La spec 47 dejó `AppSettings.theme` (`system|light|dark`), `load_app_settings`/
  `save_app_settings` atómicos en `~/Library/Application Support/EPUB-chan/settings.json`,
  `apply_theme`/`theme_mode_for` y las fuentes/tokens. La spec 48 dejó `AppShell` con dos
  destinos (Inicio/Historial) y paletas explícitas pasadas a los componentes.
- El canvas Doop `GCUIVhqfxd` (página **Components**) define el patrón M3 genérico de
  ajustes y la página **Desktop** incluye `Ajustes — claro` y `Ajustes — tema oscuro`,
  pero esas pantallas antiguas usan tarjetas `AppearanceCard`/`AboutCard` con información
  excesiva. El patrón acordado es el de la página mobile de Ajustes:
  - Grupos (`SettingsGroup`): tarjeta `surface-container`, borde `outline-variant`, radio
    16, filas con separador `outline-variant`.
  - Filas (`SettingsRow`): título 14/600 `on-surface`, supporting text 12
    `on-surface-variant` con elipsis y chevron 18; padding 12×16, alto mínimo 60.
  - `ThemeSelector`: control segmentado en píldora (alto 40, borde `outline`, radio 999)
    con tres tramos iguales **Automático / Claro / Oscuro**; el activo usa
    `secondary-container`/`on-secondary-container` con check y muestra el icono de modo
    solo en los inactivos (`AUTO_MODE`/`BRIGHTNESS_AUTO`, `LIGHT_MODE`, `DARK_MODE`).
  - Secciones compactas con rótulo pequeño 12/600 `on-surface-variant`: **Apariencia**
    (Tema + selector), **Conversión** (Opciones de conversión), **Datos** (Carpeta de
    salida, Historial) y **Acerca de** (una sola fila compacta).
- Flet 1.2.0 no tiene un widget `SettingsRow`/`ThemeSelector`; se componen con
  `Container`/`Row`/`Icon`/`Text` en `ui/components/settings.py`. El selector puede
  construirse como control compuesto (`Container` con tres tramos clicables) para
  reproducir el estilo del canvas; no se usa `ft.PopupMenu` ni diálogos.
- Al cambiar de tema, `page.theme_mode`/`Theme`/`ColorScheme` se actualizan solos, pero
  los componentes de las specs 47–48 reciben una `Palette` explícita al construirse; por
  eso hay que reconstruir las vistas con la paleta nueva conservando el estado lógico.

## Proposed change

### 1. Componentes de ajustes (`ui/components/settings.py`)

- `settings_group(*, palette, content, padding=0)`: `Container` con bgcolor
  `surface-container`, borde 1 `outline-variant`, radio 16, `overflow=hidden` y columna
  de controles.
- `settings_row(*, palette, title, supporting="", on_click=None, show_chevron=True,
  divider=True, disabled=False)`: fila M3 con título/supporting, chevron opcional y
  borde inferior `outline-variant` (salvo la última); `disabled` aplica opacidad/colores
  atenuados. Si `on_click` existe, toda la fila es clicable y muestra cursor/hover.
- `settings_section_label(palette, text)`: rótulo 12/600
  `on-surface-variant` con márgenes 10/4/6 como en el patrón mobile.
- `ThemeSelector(palette, selected="system", on_change=None)`: control compuesto con
  los tres tramos (Automático/Claro/Oscuro), iconos y check en el activo, fondo
  `secondary-container` en el activo; `select(value)` actualiza la selección visual y
  `on_change(value)` notifica `system|light|dark`. Accesible por teclado/click en cada
  tramo con tooltip.
- `theme_row(palette, selected, on_change, disabled=False, supporting=...)`: bloque
  dentro de un `SettingsGroup` con título «Tema», supporting «Elige cómo se ve
  EPUB-chan» y el `ThemeSelector` debajo (padding 14×16).

### 2. Pantalla Ajustes (`ui/pages/settings.py`)

- `SettingsPage(page, palette, *, callbacks...)`: `PageHeader("Ajustes")` y una columna
  de secciones compactas con ancho máximo 720 px alineada a la izquierda (el resto del
  frame queda en `background`), sin `AboutCard` ni tarjetas informativas:
  - **Apariencia**: grupo con `theme_row` y el `ThemeSelector` conectado a
    `on_theme_change`.
  - **Conversión**: grupo con `SettingsRow` «Opciones de conversión» y supporting
    resumen (`Automático · 100 capítulos · Calidad 85`, helper puro
    `options_summary(...)`); al pulsar navega a Inicio y despliega `OptionsPanel` (si no
    hay conversión en curso).
  - **Datos**: grupo con `SettingsRow` «Carpeta de salida» (supporting = ruta actual,
    elipsis/tooltip; al pulsar abre el selector de carpeta existente) y `SettingsRow`
    «Historial» (supporting = `N conversión(es) guardada(s)`; al pulsar navega a
    Historial).
  - **Acerca de**: grupo con una única fila compacta «EPUB-chan», supporting
    `Versión 0.1.0 · macOS arm64`, sin chevron; nada de descripción del pipeline,
    licencia, badge ni tarjetas extra.
- Métodos de actualización sin reconstruir toda la pantalla:
  `set_theme(preference, disabled=False)` (sincroniza `ThemeSelector`),
  `set_options_summary(text)`, `set_output_path(path)`, `set_history_count(count)`,
  `set_theme_enabled(enabled)`.
- El selector de tema se **deshabilita durante una conversión activa** (`running`) y se
  reactiva al terminar; así no se reconstruyen filas en proceso.

### 3. Rail y navegación (`ui/shell.py`, `main.py`)

- El rail pasa a mostrar los tres destinos de `DEFAULT_DESTINATIONS` (Inicio, Historial,
  Ajustes); `AppShell` añade la vista `settings.container` y mantiene el indicador activo
  `primary-container` en el destino correcto.
- `SettingsPage` recibe callbacks de `main.py`:
  - `on_theme_change(preference)`
  - `on_open_options()` → `shell.select(0)` + `home.set_options_expanded(True)` si no
    está en curso
  - `on_choose_folder()` → reutiliza `choose_dir` (file picker) y actualiza barra de
    carpeta + supporting de Ajustes
  - `on_open_history()` → `shell.select(1)`
- Al cambiar `output_dir`, historial o valores de opciones se refrescan los supporting
  texts de Ajustes (aunque la vista esté oculta).

### 4. Cambio de tema en caliente y persistencia

- `AppSettings.theme` ya se lee al arrancar (`main.py`); al elegir en el selector:
  1. `save_app_settings(default_settings_path(), AppSettings(theme=preference))` (atómico,
     errores de E/S ignorados como hoy);
  2. `apply_theme(page, preference)` → nueva `Palette` activa según
     `page.platform_brightness`;
  3. se reconstruye la UI con la paleta nueva conservando el estado lógico: pestaña
     activa, visibilidad de opciones, valores de los campos/checks/paralelo, carpeta de
     salida, filas de la cola (pdf, «Sin partes», outcome, estado, detalle, salidas,
     expandida) e historial.
- `main.py` guarda una referencia mutable a la UI actual (`ui_ref`/reconstrucción de
  `HomePage`, `HistoryPage`, `SettingsPage` y `AppShell`) y los handlers leen siempre la
  instancia vigente; `JobRow` admite estado inicial (outcome/status/detail/outputs/
  expanded/single_epub) para restaurar filas sin llamar a `page.update` en construcción.
- `page.on_platform_brightness_change`: si la preferencia es `system` y no hay conversión
  activa, se recalcula la paleta y se reconstruye la UI; si hay conversión activa se marca
  el cambio como pendiente y se aplica al terminar el lote.
- Modo `system` sigue usando `ThemeMode.SYSTEM`; los modos `light`/`dark` usan
  `ThemeMode.LIGHT`/`DARK`.

### 5. Pequeños helpers puros (`app_logic.py`)

- `options_summary(split_mode, split_chapters, image_quality) -> str`: etiqueta legible
  del modo (`Automático`/`Libro`/`Web novel`) + `N capítulos` + `Calidad Q` (sin defaults
  inventados; usa los valores actuales).
- `format_history_count(count: int) -> str`: `0 conversiones guardadas`, `1 conversión
  guardada`, `N conversiones guardadas`.

## Technical decision

- **Reconstrucción de vistas al cambiar de tema**: los componentes de las specs 47–48
  reciben una `Palette` explícita; en vez de mutar decenas de colores dispersos por
  control, se reconstruyen `HomePage`/`HistoryPage`/`SettingsPage`/`AppShell` con la
  paleta nueva a partir del estado lógico, manteniendo los handlers apuntando a la UI
  vigente. Es determinista y evita colores obsoletos en modo oscuro/claro.
- **Bloqueo durante conversión**: el selector se deshabilita mientras hay un lote activo
  para no sustituir filas que están recibiendo progreso desde el hilo lector; los cambios
  de brillo del sistema se difieren al finalizar el lote.
- **Patrón genérico M3 en Ajustes**: se descartan `AppearanceCard`/`AboutCard` del frame
  desktop antiguo en favor de grupos y filas (`SettingsGroup`/`SettingsRow`) y el
  `ThemeSelector` segmentado, con secciones compactas; no se añade información de
  pipeline/licencia.
- **Persistencia ya existente**: se reutiliza `settings.json` de la spec 47; no se toca
  `history.json`, `conversion_worker.py`, `core/` ni `web/`.
- **Fuera de alcance**: extracción de la app a otro repo con `uv add git+...` (se hará
  después de cerrar 49), atajos de teclado globales, selector de tema en Inicio y
  rediseño mobile.

## Affected files

- `apps/epub_chan/src/ui/components/settings.py` (nuevo), `ui/components/__init__.py`.
- `apps/epub_chan/src/ui/pages/settings.py` (nuevo).
- `apps/epub_chan/src/ui/shell.py`, `ui/pages/home.py`, `ui/pages/history.py`,
  `ui/components/queue_row.py` (restauración de estado / tercera vista).
- `apps/epub_chan/src/main.py` — rail con Ajustes, callbacks, cambio de tema y
  reconstrucción con estado, brillo del sistema.
- `apps/epub_chan/src/app_logic.py` — `options_summary`, `format_history_count`.
- `tests/test_app_logic.py`, `tests/test_theme_tokens.py`.
- `apps/epub_chan/README.md`, `docs/arquitectura.md`, `docs/uso.md`,
  `docs/features.md`, `specs/0.3.0/00-changelog.md`.

## Tests

Unitarios (`app_logic`):

1. `options_summary`: `("auto", 100, 85)` → `Automático · 100 capítulos · Calidad 85`;
   `("book", 0, 70)` → `Libro · 0 capítulos · Calidad 70`; `("webnovel", 1, 100)` →
   `Web novel · 1 capítulo · Calidad 100`; modo desconocido cae a `Automático`.
2. `format_history_count`: `0` → `0 conversiones guardadas`; `1` → `1 conversión
   guardada`; `7` → `7 conversiones guardadas` (plural correcto).
3. `AppSettings` + `load/save` siguen válidos para `system|light|dark`.

Smoke con Flet (`pytest.importorskip("flet")`):

4. `ThemeSelector`: selección inicial `system`; `select("dark")` notifica `"dark"` y
   cambia el tramo activo (colores `secondary-container`/check); `SettingsRow`/
   `SettingsGroup` construyen con supporting y chevron; `SettingsPage` renderiza las 4
   secciones y actualiza supporting texts con `set_output_path`/`set_history_count`/
   `set_options_summary`.
5. `AppShell` con 3 destinos selecciona Ajustes (índice 2) y alterna vistas.
6. Regresión: `HomePage`, `HistoryPage`, `AppShell` y `JobRow` siguen construyéndose;
   reconstruir con estado conserva filas/valores; tests existentes verdes.

Manual con la app (`cd apps/epub_chan && uv run flet run`):

1. El rail muestra Inicio / Historial / Ajustes y el indicador activo cambia de tono.
2. Ajustes muestra Apariencia (selector), Conversión, Datos y Acerca de compacto; sin
   AboutCard ni texto sobreinformado.
3. Cambiar a Claro/Oscuro/Automático aplica el tema al instante en todas las pantallas;
   queda guardado en `settings.json` y sobrevive reinicio. En Automático sigue al brillo
   del sistema.
4. Con una cola con filas terminadas, cambiar de tema conserva filas, estados, opciones y
   carpeta; durante una conversión el selector aparece deshabilitado y el cambio de brillo
   se aplica al terminar.
5. «Opciones de conversión» lleva a Inicio con el panel abierto; «Carpeta de salida» abre
   el selector y actualiza ambas barras/supporting; «Historial» lleva a Historial.
6. Cola, paralelismo, cancelar, limpiar completados, «Sin partes» e historial JSON siguen
   funcionando igual.

## Acceptance criteria

- Existe la vista **Ajustes** en el rail con grupos/filas M3 y el selector segmentado
  Automático / Claro / Oscuro; nada de tarjetas «Acerca de» con sobreinformación.
- El tema se aplica en caliente en todas las pantallas, persiste en `settings.json` y en
  modo Automático sigue al sistema; el estado (cola, opciones, carpeta, historial) se
  conserva al cambiar de tema.
- El selector se deshabilita durante una conversión activa y los cambios de brillo del
  sistema se difieren al finalizar.
- Se conservan sin cambios pipeline, worker, `core/`, `web/`, cola, paralelismo,
  cancelar, limpiar completados, «Sin partes» e historial JSON.
- `uv run pytest -q` y `uv run ruff check .` limpios; docs, README y changelog
  actualizados; commit único de la spec.
