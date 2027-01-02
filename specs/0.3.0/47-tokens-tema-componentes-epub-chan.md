---
code: "47"
title: "Tokens M3, tema claro/oscuro y componentes base de EPUB-chan"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2027-01-02
tags: [spec, sdd]
affected_files:
  - apps/epub_chan/src/theme_tokens.py
  - apps/epub_chan/src/ui/__init__.py
  - apps/epub_chan/src/ui/theme.py
  - apps/epub_chan/src/ui/components/__init__.py
  - apps/epub_chan/src/ui/components/buttons.py
  - apps/epub_chan/src/ui/components/fields.py
  - apps/epub_chan/src/ui/components/navigation.py
  - apps/epub_chan/src/ui/components/cards.py
  - apps/epub_chan/src/ui/components/options.py
  - apps/epub_chan/src/ui/components/queue_row.py
  - apps/epub_chan/src/app_logic.py
  - apps/epub_chan/src/main.py
  - apps/epub_chan/src/assets/fonts/
  - apps/epub_chan/README.md
  - tests/test_app_logic.py
  - tests/test_theme_tokens.py
  - docs/arquitectura.md
  - docs/uso.md
  - docs/features.md
  - specs/0.3.0/00-changelog.md
---

# 47 — Tokens M3, tema claro/oscuro y componentes base de EPUB-chan

## Purpose

Crear la base visual de EPUB-chan a partir del sistema de diseño del canvas Doop
`GCUIVhqfxd`: tokens Material 3 con modos claro y oscuro, tema de Flet (claro/oscuro/sistema)
con preferencia persistente, fuentes Manrope/Roboto/JetBrains Mono empaquetadas y una
biblioteca de componentes reutilizables (`Button`, `PageHeader`, `NavigationRail`,
`SectionCard`, `EmptyState`, `OutputFolderBar`, `OptionsPanel`, `HomeActions`, `QueueRow` y
campos M3) que las specs 48 (Inicio/Historial) y 49 (Ajustes y selector de tema) usarán sin
tocar lógica de conversión.

## Context

- `apps/epub_chan/src/main.py` (Flet 1.2.0) usa colores `ft.Colors.*` y hex/opacidades
  dispersos, `ThemeMode` por defecto (sistema, sin tema oscuro explícito), sin fuentes
  personalizadas y sin `Ajustes`. La cola y el historial comparten `ConversionRow`.
- El canvas Doop `GCUIVhqfxd` define la colección `EPUB-chan` (temas `Light` y `Dark`):
  - Colores: `primary`, `on-primary`, `primary-container`, `on-primary-container`,
    `secondary`, `on-secondary`, `secondary-container`, `on-secondary-container`,
    `tertiary`, `on-tertiary`, `tertiary-container`, `on-tertiary-container`, `error`,
    `on-error`, `error-container`, `on-error-container`, `success`, `on-success`,
    `success-container`, `on-success-container`, `background`, `on-background`, `surface`,
    `on-surface`, `on-surface-variant`, `surface-container-lowest`, `-low`, `-` (base),
    `-high`, `-highest`, `outline`, `outline-variant`, `inverse-surface`,
    `inverse-on-surface`, `inverse-primary`.
  - Radios `4/8/12/16/28/999 px`, espaciado `4…80 px`, fuentes `Manrope` (display),
    `Roboto` (UI/cuerpo), `JetBrains Mono` (rutas/salidas), pesos `400/500/600/700/800` y
    tamaños `11/12/14/16/20/26/34 px`.
  - Componentes de escritorio: `Button` (filled/tonal/outlined/text con disabled),
    `TextField`, `Checkbox`, `QueueRow`, `PageHeader`, `NavigationRail`, `OutputFolderBar`,
    `OptionsPanel`, `SectionCard`, `EmptyState`, `HomeActions`. `Ajustes` usa
    `SettingsGroup`/`SettingsRow`/`ThemeSelector` (spec 49).
- Flet 1.2.0 permite `page.theme`, `page.dark_theme` (`ft.Theme`, `ft.ColorScheme`),
  `page.theme_mode` (`SYSTEM`/`LIGHT`/`DARK`), `page.fonts` (rutas relativas a assets),
  `ButtonStyle` por `ControlState`, `SegmentedButton`, `page.platform_brightness` y
  `on_platform_brightness_change`.
- Diferencias Doop ↔ Flet:
  - `ft.ColorScheme` no tiene roles `success*`, `surface-container-*` propios de Doop ni
    todos los roles M3; el acceso por controles se hará con la paleta explícita del módulo
    de tokens, y `ColorScheme` cubrirá los roles estándar para controles nativos.
  - La app no usa red en ejecución: las fuentes se empaquetan como assets locales OFL.
  - Un `Dropdown`/`TextField` de Flet no reproduce al píxel el campo relleno de Doop; se
    aproxima con `InputDecorationTheme` (relleno `surface-container-highest`, radio 12,
    borde inferior `outline`), etiqueta y tipografía M3.

## Proposed change

### 1. Tokens puros (`apps/epub_chan/src/theme_tokens.py`, sin importar Flet)

- `Palette` (dataclass congelada) con todos los roles de color del canvas para `LIGHT` y
  `DARK`; `RADIUS` (`xs=4`, `sm=8`, `md=12`, `lg=16`, `xl=28`, `pill=999`), `SPACING`,
  `FONT_DISPLAY="Manrope"`, `FONT_BODY="Roboto"`, `FONT_MONO="JetBrainsMono"` y tamaños
  `LABEL=11`, `SMALL=12`, `BODY=14`, `SUBTITLE=16`, `TITLE=20`, `HEADLINE=26`,
  `DISPLAY=34`.
- `palette_for(preference: str, system_brightness: str) -> Palette`: `light` → `LIGHT`,
  `dark` → `DARK`, `system`/desconocido → `LIGHT` o `DARK` según brillo del sistema.
- Ningún hex de la UI vive fuera de este módulo (los componentes reciben `Palette` o la
  leen de `ui_theme`).

### 2. Preferencia de tema persistente (`apps/epub_chan/src/app_logic.py`)

- `ThemePreference = Literal["system", "light", "dark"]`,
  `AppSettings(theme: ThemePreference = "system")` congelada.
- `default_settings_path()` → `~/Library/Application Support/EPUB-chan/settings.json`
  (misma carpeta que `history.json`).
- `load_app_settings(path)` y `save_app_settings(path, settings)` atómicos (temporal +
  `os.replace`, `fsync`), tolerantes a archivo ausente, JSON corrupto, valor inválido o
  error de E/S; un valor inválido se normaliza a `system`. El historial y su formato no
  cambian.

### 3. Tema y fuentes (`apps/epub_chan/src/ui/theme.py`)

- `register_fonts(page)`: registra las familias desde `src/assets/fonts/` con rutas
  relativas a assets (`fonts/...`). Fuentes OFL estáticas/variables de Manrope, Roboto y
  JetBrains Mono (con sus licencias `OFL.txt`) empaquetadas en el repo; sin descargas en
  ejecución. El mapeo familia↔peso queda centralizado en este módulo: si Flet no aplica
  los ejes de peso de una fuente variable, se añaden alias estáticos por peso (p. ej.
  `ManropeBold`) usados por helpers de texto, sin tocar componentes. Si un asset falta, la
  app sigue usando la fuente del sistema.
- `build_themes() -> tuple[ft.Theme, ft.Theme]` (claro, oscuro): `color_scheme` con los
  roles M3 de `Palette`, `use_material3=True`, `font_family=ROBOTO`, `text_theme` con
  cabeceras Manrope (`display` 34/800 tracking -0.02, títulos 26/800 y 20/700) y
  cuerpo/label Roboto, `input_decoration_theme` relleno M3 (radio 12,
  `surface-container-highest`, borde `outline`), `navigation_rail_theme`,
  `checkbox_theme` y estilos de botones por defecto.
- `apply_theme(page, preference)`: fija `page.theme`, `page.dark_theme`,
  `page.theme_mode` (`system`→`SYSTEM`, `light`→`LIGHT`, `dark`→`DARK`) y el fondo
  `background`; devuelve la `Palette` activa según `page.platform_brightness`.
- `theme_mode_for(preference) -> ft.ThemeMode` (helper pequeño testeable sin UI).

### 4. Componentes Flet (`apps/epub_chan/src/ui/components/`)

Estructura de la app a partir de esta spec: `main.py` (bootstrap y cableado),
`app_logic.py`/`theme_tokens.py`/`conversion_worker.py` puros sin Flet, `ui/theme.py`
(tema y fuentes), `ui/components/` (primitivos por familia con `__init__.py` que
re-exporta la API pública) y, en las specs 48/49, `ui/pages/` y `ui/shell.py`.

Fábricas/clases sin lógica de negocio; reciben `palette` y callbacks:

- **`ui/components/buttons.py` — botones M3** (`m3_button(label, tone, icon, disabled, on_click, ...)` con `tone` en
  `filled|tonal|outlined|text`): mapea a `FilledButton`, `FilledTonalButton`,
  `OutlinedButton` o `TextButton`; altura 40, radio `pill`, padding 24 (text 12), texto
  14/600, icono 18; overrides de `ButtonStyle` con `bgcolor`/`color`/`side` para normal,
  hover, pressed y disabled (`on-surface` al 12 % de fondo y 38 % de texto).
- **`ui/components/navigation.py` — `page_header(title)`**: solo título Manrope 34/800 tracking -0.02 (`on-surface`).
- **`navigation_rail(brand_src, destinations, selected_index, on_change)`**: icono de
  marca (`assets/icon.png`, 44×44, radio 14, sombra), destinos Inicio/Historial/Ajustes
  con iconos `ft.Icons` (`HOME_OUTLINED`/`HOME`, `HISTORY`,
  `SETTINGS_OUTLINED`/`SETTINGS`), rail `surface-container-low` con borde derecho
  `outline-variant`, indicador activo 56×32 píldora `primary-container` e icono
  `on-primary-container`, etiqueta 12/600 activa `on-surface`. Se parte de
  `ft.NavigationRail` con `leading`; si al verificar Flet no permite fijar el color del
  icono activo a `on-primary-container`, se implementa un rail compuesto con la misma API
  (`selected_index`, `destinations`, `on_change`) en este módulo.
- **`ui/components/fields.py` — campos M3**: helpers de `TextField`/`Dropdown` (etiqueta 11 `on-surface-variant`,
  valor 14/600 `on-surface`, radio 12, relleno `surface-container-highest`, borde
  `outline`, chevron en selects) y `checkbox(label, value, ...)` (caja 18×18 radio 4,
  borde `outline`, marcada `primary`/`on-primary`).
- **`ui/components/cards.py` — `section_card(title, count, content, action=None)`**: tarjeta `surface-container`,
  borde `outline-variant`, radio 16, padding 20; cabecera título Manrope 18/700 +
  contador 13/600 `on-surface-variant` + acción a la derecha; contenido debajo.
- **`empty_state(icon_src, title, text)`**: centrado expansible con icono de la app 84×84
  radio 24, título Manrope 20/700 y texto 14/1.5 `on-surface-variant` (máx. 420 px).
- **`ui/components/cards.py` — `output_folder_bar(path, text)`**: barra 44 px radio 12 `surface-container-low`,
  borde `outline-variant`, icono carpeta 18, etiqueta 12 `on-surface-variant` y ruta en
  JetBrains Mono 12 con elipsis/tooltip.
- **`ui/components/options.py` — `options_panel(fields, checks, parallel_field)`**: tarjeta `surface-container` radio
  16 borde `outline-variant` padding 20; cabecera «Opciones de conversión» 14/600 +
  «Se aplican al siguiente lote» 12; primera fila con los tres campos (modo, capítulos
  por parte, calidad), segunda con los dos checkboxes y el selector de paralelo. El
  plegado/estado sigue viviendo en `main.py`.
- **`home_actions(...)`**: fila de acciones (Elegir PDFs tonal, Cambiar carpeta outlined,
  Convertir filled, Cancelar outlined, Opciones text a la derecha) con estados
  habilitado/deshabilitado y variante busy; callbacks y estado en `main.py`.
- **`ui/components/queue_row.py` — `queue_row(...)`**: esqueleto visual de fila (`QueueRow` de Doop) que sustituirá la
  pintura de `ConversionRow` en la spec 48: tarjeta `surface-container-lowest` borde
  `outline-variant` radio 12, tile de archivo 36×36 `primary-container`, nombre 14/600
  con elipsis, checkbox «Sin partes» opcional (16×16), píldora de estado por tono
  (`pending`: `surface-container-highest`/`on-surface-variant`; `running`:
  `secondary-container`/`on-secondary-container` con `ProgressRing`;
  `done`: `success-container`/`on-success-container`; `error`:
  `error-container`/`on-error-container`; `cancelled` usa el tono `pending`), botón de
  carpeta circular 34×34 `secondary-container` y chevron; detalle desplegable con
  sangría 48 px. Sin barras de progreso.

### 5. Integración mínima en `main.py`

- Al arrancar: `register_fonts(page)`, `apply_theme(page, settings.theme)` con la
  preferencia de `settings.json` y `page.bgcolor = palette.background`.
- No se reescriben pantallas en esta spec: la UI actual de Inicio/Historial sigue
  funcionando bajo el tema y las fuentes nuevos. El selector de tema y la pantalla de
  Ajustes se añaden en la spec 49; la migración de pantallas a los componentes en la 48.

## Technical decision

- **Tokens en un módulo puro**: `theme_tokens.py` no importa Flet, se testea con el entorno
  raíz (`uv run pytest -q`) y es la única fuente de hex. `ui/theme.py` traduce la paleta a
  `ft.ColorScheme`/`ft.Theme`.
- **Distribución de archivos**: `main.py` queda como entrypoint/bootstrap; `ui/` es un
  paquete Python normal empaquetado por Flet (sin configuración extra). Los módulos puros
  (`app_logic.py`, `theme_tokens.py`, `conversion_worker.py`) viven fuera de `ui/` y no
  importan Flet, así el proyecto raíz (que no declara Flet como dependencia) los testea con
  `tests/` vía `pythonpath`. Las pruebas que importan Flet se marcan con
  `pytest.importorskip("flet")` o se ejecutan con el venv de la app; los componentes se
  agrupan por familia, no en un archivo por control.
- **Paleta explícita además de `ColorScheme`**: Flet no expone `success*` ni todos los
  contenedores de superficie; los componentes que los usan leen `Palette`. Los controles
  nativos (botones, campos, checks) usan el `ColorScheme` y estilos de tema.
- **Tema sistema + paleta activa**: `ThemeMode.SYSTEM` delega en Flutter; para los
  colores propios se resuelve la paleta con `page.platform_brightness`. Al cambiar de tema
  o de brillo del sistema, la spec 49 re-renderiza las vistas para refrescar los colores
  explícitos (mismo patrón que cualquier cambio de estado de la app).
- **Fuentes empaquetadas, sin red**: TTFs OFL en `src/assets/fonts/` incluidos por Flet en
  el `.app`; rutas relativas a assets. Fallback a fuente del sistema si faltan.
- **Componentes como funciones/clases Flet reutilizables** en un solo módulo; no se
  introduce un framework de estado ni se toca `conversion_worker`/`core`.
- **Alternativa a Doop cuando Flet no llega**: rail compuesto si `ft.NavigationRail` no
  permite el tint del icono activo; campo relleno aproximado con `InputDecorationTheme`;
  sin sombras CSS personalizadas (se usa elevación M3 de Flet o borde).

## Affected files

- `apps/epub_chan/src/theme_tokens.py` (nuevo), `ui/__init__.py`, `ui/theme.py`,
  `ui/components/{__init__,buttons,fields,navigation,cards,options,queue_row}.py` (nuevos).
- `apps/epub_chan/src/app_logic.py` — `AppSettings`, `ThemePreference`,
  `default_settings_path`, `load_app_settings`, `save_app_settings`.
- `apps/epub_chan/src/main.py` — carga de settings, registro de fuentes y tema al arranque.
- `apps/epub_chan/src/assets/fonts/` — TTFs OFL y licencias.
- `apps/epub_chan/README.md` — fuentes y tokens.
- `tests/test_theme_tokens.py` (nuevo), `tests/test_app_logic.py`.
- `docs/arquitectura.md`, `docs/uso.md`, `docs/features.md`,
  `specs/0.3.0/00-changelog.md`.

## Tests

Unitarios (sin Flet):

1. `theme_tokens`: `LIGHT`/`DARK` tienen todos los roles; valores clave coinciden con el
   canvas (p. ej. claro `primary=#B3260F`, `background=#FFF8F5`,
   `surface-container-highest=#E9DDD8`; oscuro `primary=#FFB4A5`, `background=#171211`,
   `success-container=#16502B`); `palette_for("light"|"dark"|"system", ...)` y valores
   desconocidos.
2. `app_logic`: `load_app_settings` con archivo ausente/corrupto/JSON inválido →
   `theme="system"`; `save_app_settings` + `load_app_settings` conserva `light`/`dark`;
   escritura atómica (sin `.tmp` residual) y ruta bajo
   `Library/Application Support/EPUB-chan/settings.json`.
3. `theme_mode_for`: `system`/`light`/`dark` → `ThemeMode` correspondiente con
   `pytest.importorskip("flet")` (el proyecto raíz no declara Flet; en un entorno limpio se
   omite y se ejecuta en el venv de la app).
4. Guard de regresión: ningún hex fuera de `theme_tokens.py` en
   `apps/epub_chan/src/*.py` (análisis de texto del repo).

Manual con la app (`cd apps/epub_chan && uv run flet run`):

1. Arranca en claro y en oscuro (forzando `theme_mode` o el tema del sistema): fondo,
   rail, botones, campos y filas se leen bien; no hay colores sueltos ilegibles.
2. Las fuentes Manrope/Roboto/JetBrains Mono se ven en títulos, UI y rutas; si el asset
   falta, la app sigue arrancando.
3. La UI existente (elegir PDF, opciones, cola, historial) funciona sin cambios.
4. `flet build macos --python-version 3.13 --arch arm64` (o al menos `flet run`) incluye
   `assets/fonts`; comprobar que el `.app` arranca y muestra las fuentes.

## Acceptance criteria

- Existe un único módulo de tokens (`theme_tokens.py`) con la paleta claro/oscuro, radios,
  espaciados, fuentes y tamaños del canvas; ningún hex queda fuera de él en la UI.
- `apply_theme` configura `ft.Theme`/`ft.ThemeMode` con modos claro, oscuro y sistema; la
  preferencia se persiste en `settings.json` de forma atómica y tolerante a fallos.
- Las fuentes Manrope/Roboto/JetBrains Mono se cargan desde `src/assets/fonts/` en
  desarrollo y en el `.app` empaquetado, con fallback seguro.
- Los componentes base de la lista existen en `ui/components/` (re-exportados por
  `ui/components/__init__.py`), usan los tokens y no contienen lógica de
  pipeline/cola/historial; `main.py` queda como bootstrap/cableado.
- La app actual sigue arrancando y convirtiendo igual que antes (cola, paralelismo,
  cancelar, historial, «Sin partes» intactos); sin cambios en `core/`, `web/` ni
  `conversion_worker.py`.
- `uv run pytest -q` y `uv run ruff check .` limpios; docs, README y changelog
  actualizados; commit único de la spec.
