---
code: "50"
title: "Ajustar Inicio (campos, checkboxes y botones) al diseño Doop"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2027-01-02
tags: [spec, sdd]
affected_files:
  - apps/epub_chan/src/ui/components/fields.py
  - apps/epub_chan/src/ui/components/options.py
  - apps/epub_chan/src/ui/components/buttons.py
  - apps/epub_chan/src/ui/components/__init__.py
  - apps/epub_chan/src/ui/pages/home.py
  - tests/test_theme_tokens.py
  - apps/epub_chan/README.md
  - docs/arquitectura.md
  - docs/uso.md
  - docs/features.md
  - specs/0.3.0/00-changelog.md
---

# 50 — Ajustar Inicio (campos, checkboxes y botones) al diseño Doop

## Purpose

Alinear visualmente la pantalla **Inicio** (concretamente `OptionsPanel` y la fila de
acciones) con los frames desktop del canvas Doop `GCUIVhqfxd` (imagen de referencia del
panel: tres campos rellenos iguales, segunda fila con dos checkboxes a la izquierda y
selector de paralelo a la derecha, tipografía y botones M3 planos), corrigiendo las
diferencias detectadas al revisar la app real frente al plan.

## Context

Comparación real (captura de la app) vs. diseño Doop (`OptionsPanel` desktop):

1. **Campos**: en Doop cada campo es un bloque relleno `surface-container-highest` de
   radio 12, **sin borde completo ni label flotante sobre el borde**: label 11
   `on-surface-variant` dentro arriba, valor 14/600 debajo y borde inferior de 2 px
   `outline`. En la app, `m3_text_field`/`m3_dropdown` usan el `ft.TextField`/`ft.Dropdown`
   nativos con label flotante: se ve un borde redondeado completo y el label cortando el
   borde superior; además los anchos son fijos (220/240/190) en vez de tres columnas
   flexibles iguales.
2. **Segunda fila del panel**: en Doop los dos checkboxes («Portada automática»,
   «Estricto de capítulos») van en horizontal a la izquierda y «Conversiones en
   paralelo» (300 px) a la derecha en la misma fila. En la app, los checkboxes salen
   apilados en vertical y el selector de paralelo cae debajo, porque `ft.Checkbox`
   dentro de un `Row` con `wrap` ocupa el ancho disponible y el layout actual combina
   `wrap` + anchos fijos.
3. **Botones de `HomeActions`**: en Doop son planos, altura 40, píldora, sin sombra,
   padding 24 (text 12), texto 14/600 e icono 18; los `FilledButton`/`FilledTonalButton`
   de Flet aplican elevación/sombra por defecto y el estilo actual no fija `elevation=0`.
4. **Cabecera del panel**: en Doop «Opciones de conversión» 14/600 a la izquierda y «Se
   aplican al siguiente lote» 12 `on-surface-variant` a la derecha, padding 20, radio 16
   y separación 16; se conserva la tarjeta actual pero se ajusta la composición.

Sin cambios de lógica: valores, callbacks, snapshot/restauración tras cambio de tema,
`options_summary` y el resto de pantallas (Historial/Ajustes) no se tocan.

## Proposed change

### 1. Campos compuestos (`ui/components/fields.py`)

- `M3TextField` (wrapper con `.container`, `.value`, `.on_change`, `.disabled`):
  - `Container` relleno `surface-container-highest`, radio 12, padding 8×14, alto mínimo
    56 y borde inferior 2 px `outline` (sin borde en los otros lados).
  - Dentro: `Column` con label 11 `on-surface-variant` y `ft.TextField` sin label,
    `border=ft.InputBorder.NONE`, `filled=False`, `bgcolor=transparent`,
    `content_padding=0`, texto 14/600 `on-surface`, `keyboard_type` y `on_change`
    reenviados al control nativo (teclado/selección siguen siendo de Flet).
- `M3Dropdown` (wrapper con `.container`, `.value`, `.on_select`):
  - Mismo bloque relleno/borde inferior; label estático arriba y `ft.Dropdown` sin
    label, `border=ft.InputBorder.NONE`, `filled=False`, `bgcolor=transparent`,
    `content_padding=0`, chevron `KEYBOARD_ARROW_DOWN` 18 `on-surface-variant` y menú
    nativo de Flet.
- `M3Checkbox` (wrapper con `.container`, `.value`, `.on_change`, `.disabled`):
  - Control compuesto clicable de ancho intrínseco: caja 18×18 radio 4 borde 2
    `outline`; marcada usa `primary`/`on-primary` con check de 12; label 14
    `on-surface`; `disabled` atenúa opacidad y anula el click. Sustituye al
    `ft.Checkbox` solo en `OptionsPanel` (las filas de cola conservan su checkbox
    actual).
- Se mantienen las funciones públicas `m3_text_field`, `m3_dropdown` y `m3_checkbox`
  devolviendo los wrappers (con `.container` para componer); se actualizan los usos en
  `HomePage` y el smoke test.

### 2. Layout del `OptionsPanel` (`ui/components/options.py`, `home.py`)

- Primera fila: `Row(spacing=16, vertical_alignment=END)` sin `wrap`; los tres campos
  usan `expand=True` (ancho igual, patrón flex:1 de Doop); se retiran los anchos fijos
  de `HomePage`.
- Segunda fila: `Row(alignment=SPACE_BETWEEN, vertical_alignment=CENTER, wrap=True,
  spacing=12, run_spacing=12)` con:
  - izquierda: `Row(spacing=28, tight=True, vertical_alignment=CENTER)` con los dos
    `M3Checkbox`;
  - derecha: selector «Conversiones en paralelo» con ancho 300.
  - Con ancho normal (ventana 980/1280) checkboxes y selector quedan en la misma fila;
    a ancho mínimo (760) el selector baja a la siguiente línea sin apilar los
    checkboxes entre sí.
- Cabecera: título 14/600 y nota 12 `on-surface-variant` con `SPACE_BETWEEN`, gaps 16,
  padding 20, radio 16 y borde `outline-variant` (ya existente, se verifica).

### 3. Botones planos (`ui/components/buttons.py`)

- `button_style`: `elevation=0` en todos los estados (normal/hover/pressed/disabled),
  sin sombra; se conserva altura 40, radio 999, padding 24 (text 12), texto 14/600 e
  icono 18. Verificar que el botón deshabilitado no tenga sombra ni borde.

### 4. Sin regresiones

- `HomePage.options_snapshot/apply_options_snapshot/options_summary_text`,
  `set_on_options_change`, el rebuild por cambio de tema y el resto de pantallas siguen
  funcionando; el wrapper reenvía `value`/eventos a los mismos callbacks.
- `main.py` no necesita cambios de lógica: sigue leyendo `.value` de los wrappers.

## Technical decision

- **Campos compuestos en vez de `label` nativo**: el label flotante de Flet pinta sobre
  el borde y el borde completo no existe en Doop; un `Container` relleno con label
  estático + input nativo sin decoración reproduce el campo M3 relleno sin perder
  teclado, dropdown, foco ni eventos de Flet.
- **Checkbox compuesto de ancho intrínseco**: `ft.Checkbox` dentro de `Row(wrap=True)`
  provoca el apilado visto; un control propio permite el layout de Doop y conserva
  `value`/`disabled`/`on_change`. Solo se usa en `OptionsPanel` para acotar el cambio.
- **Fallback si Flet limita el input sin decoración**: si `ft.Dropdown` con
  `InputBorder.NONE` mantiene padding/altura extra, se ajusta con
  `content_padding=0`/`dense=True`; si aun así no se ve fiel, se documenta la
  aproximación con borde inferior visible y se valida en captura.
- **Fuera de alcance**: rediseño de cola/historial/Ajustes, cambio de tokens, lógica de
  conversión, extracción a otro repo.

## Affected files

- `apps/epub_chan/src/ui/components/fields.py`, `options.py`, `buttons.py`,
  `ui/components/__init__.py`.
- `apps/epub_chan/src/ui/pages/home.py` (usar wrappers/expand/width 300).
- `tests/test_theme_tokens.py` (smoke de wrappers y layout).
- `apps/epub_chan/README.md`, `docs/arquitectura.md`, `docs/uso.md`,
  `docs/features.md`, `specs/0.3.0/00-changelog.md`.

## Tests

Smoke con Flet (`pytest.importorskip("flet")`):

1. `M3TextField`/`M3Dropdown`: construyen `.container`; `.value` getter/setter y
   `on_change`/`on_select` reenvían al control nativo; el control interno tiene
   `border=InputBorder.NONE`, `filled=False` y no tiene label.
2. `M3Checkbox`: click alterna `value` y llama `on_change`; `disabled=True` ignora el
   click; el contenedor tiene ancho intrínseco (sin `expand`).
3. `OptionsPanel`: primera fila con campos `expand`; segunda fila con grupo de
   checkboxes `tight=True` y selector de paralelo de 300; constructores de `HomePage` y
   snapshot/restore siguen pasando.
4. Botones: `button_style(...).elevation` es 0/contiene 0 en los estados.

Manual con la app (`cd apps/epub_chan && uv run flet run`):

1. Inicio claro y oscuro: campos rellenos sin borde completo ni label flotante, label
   dentro arriba y valor debajo, borde inferior 2 px; tres campos iguales.
2. Segunda fila: checkboxes horizontales a la izquierda y «Conversiones en paralelo» a
   la derecha (300 px); a 760 px el selector baja de línea sin apilar los checkboxes.
3. Botones planos sin sombra, misma jerarquía filled/tonal/outlined/text y disabled.
4. Cambiar opciones actualiza el resumen de Ajustes; cambiar de tema conserva valores y
   layout; cola/historial/conversión intactos.
5. `uv run pytest -q`, `uv run ruff check .` y `flet build macos` posteriores.

## Acceptance criteria

- `OptionsPanel` reproduce el layout de Doop: fila de 3 campos rellenos flex iguales con
  label estático dentro y borde inferior 2 px, y segunda fila con checkboxes horizontales
  a la izquierda + selector de paralelo a la derecha (300 px), con wrap correcto a ancho
  mínimo.
- Los botones de Inicio son planos (sin elevación/sombra), altura 40 y radio píldora.
- Se conservan valores, defaults, callbacks, snapshot/restauración, resumen de Ajustes y
  toda la lógica de conversión/cola/historial.
- `uv run pytest -q` y `uv run ruff check .` limpios; docs, README y changelog
  actualizados; commit único de la spec.
