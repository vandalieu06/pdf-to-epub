---
code: "51"
title: "OptionsPanel responsive: selector a la derecha y campos sin truncar"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2027-01-02
tags: [spec, sdd]
affected_files:
  - apps/epub_chan/src/ui/components/options.py
  - apps/epub_chan/src/ui/components/fields.py
  - apps/epub_chan/src/ui/pages/home.py
  - tests/test_theme_tokens.py
  - apps/epub_chan/README.md
  - docs/arquitectura.md
  - docs/uso.md
  - docs/features.md
  - specs/0.3.0/00-changelog.md
---

# 51 — OptionsPanel responsive: selector a la derecha y campos sin truncar

## Purpose

Corregir la composición responsive del `OptionsPanel` detectada al revisar la app en
distintos anchos: en ventana ancha el selector «Conversiones en paralelo» no queda pegado
a la derecha (Flet `Row(wrap=True)` no respeta `SPACE_BETWEEN` al envolver) y en el ancho
mínimo los campos de la primera fila se truncan («Automático (r», «Capítulos por parte
(0 = sin…»).

## Context

- Captura 1 (ancha, claro/oscuro): los tres campos van en una fila, pero el selector de
  paralelo queda a continuación de los checkboxes (con un hueco a su derecha) en vez de
  alineado al borde derecho del panel como en Doop (`OptionsPanel` frame
  `kZth78HP4e`: checkboxes a la izquierda, selector de 300 px a la derecha).
- Captura 2 (ancho mínimo 760): el selector baja a la siguiente línea (wrap previsto),
  pero además los valores/labels de los campos se cortan porque las tres columnas
  `expand=True` quedan en ~176 px lógicos cada una.
- Causa: `ft.Row(wrap=True)` de Flet no distribuye `MainAxisAlignment.SPACE_BETWEEN`
  como se espera y el layout de campos solo tiene una disposición (3 columnas).
- La spec 50 dejó campos compuestos (`M3TextField`/`M3Dropdown`), `M3Checkbox` intrínseco
  y botones planos; esta spec solo cambia cómo se organizan dentro del panel.

## Proposed change

### 1. Segunda fila con `ft.ResponsiveRow` (`ui/components/options.py`)

- Sustituir el `Row(wrap=True)` de checkboxes + paralelo por un
  `ft.ResponsiveRow(columns=12, spacing=12, run_spacing=12)`:
  - Grupo de checkboxes: `col={"sm": 12, "md": 8}`.
  - Selector de paralelo: `col={"sm": 12, "md": 4}`, envuelto en un `Row` con
    alineación derecha en `md` y ancho flexible hasta 300 px (`M3Dropdown` con
    `expand=True`/`max_width=300` en su contenedor), de forma que en ventana ancha
    quede pegado al borde derecho del panel y en `md` estrecho no desborde.
- En página ancha (`md`/`lg`, p. ej. 980/1280): checkboxes y selector en la misma fila,
  selector flush a la derecha. En ancho mínimo (`sm`, 760): el selector baja de línea
  bajo los checkboxes (sin apilar los checkboxes entre sí).

### 2. Primera fila de campos responsive (`options.py`, `fields.py`, `home.py`)

- La fila de campos pasa también a `ft.ResponsiveRow(columns=12, spacing=16,
  run_spacing=16)` con cada campo `col={"sm": 12, "md": 4}`:
  - `md+` (≥768, p. ej. 980/1280): tres columnas iguales (flex 1 de Doop).
  - `sm` (760): campos apilados a ancho completo, sin truncar labels ni valores.
- Para que `M3TextField`/`M3Dropdown` funcionen dentro de una celda del grid, sus
  contenedores aceptan `col` y `max_width` (y `expand=True` cuando aplica), manteniendo
  el estilo relleno/borde inferior de la spec 50.

### 3. Sin cambios de lógica

- Valores, defaults, callbacks, snapshot/restauración, resumen de Ajustes, botones y
  resto de pantallas se conservan; `main.py` no cambia.

## Technical decision

- **`ft.ResponsiveRow` en vez de `Row(wrap=True)`**: Flet expone un grid de 12 columnas
  con breakpoints por ancho de página (sm <768, md ≥768), que resuelve la alineación
  derecha en `md` y el apilado limpio en `sm` sin depender de `SPACE_BETWEEN` con wrap.
- **Campos apilados en `sm`**: evita el truncado mostrado a 760 px; respeta el patrón de
  formulario móvil (campos a ancho completo) sin afectar la vista desktop normal (980+).
- **Wrappers con `col`/`max_width`**: se limita el cambio a `fields.py` y `options.py`;
  los controles nativos y eventos siguen siendo los mismos de la spec 50.
- **Fuera de alcance**: cambios de tokens, botones, cola/historial/Ajustes, lógica de
  conversión o extracción a otro repo.

## Affected files

- `apps/epub_chan/src/ui/components/options.py`, `fields.py`,
  `apps/epub_chan/src/ui/pages/home.py`.
- `tests/test_theme_tokens.py`.
- `apps/epub_chan/README.md`, `docs/arquitectura.md`, `docs/uso.md`,
  `docs/features.md`, `specs/0.3.0/00-changelog.md`.

## Tests

Smoke con Flet (`pytest.importorskip("flet")`):

1. `OptionsPanel`: primera fila es `ft.ResponsiveRow` con tres hijos `col` md=4; segunda
   fila es `ft.ResponsiveRow` con checkboxes col md=8 y selector col md=4; los wrappers
   exponen `col`/`max_width`.
2. `HomePage` sigue construyendo, con snapshot/restauración y `options_summary_text`;
   botones planos y tests existentes verdes.

Manual con la app (`cd apps/epub_chan && uv run flet run`):

1. A 980/1280: tres campos en columnas iguales y, en la segunda fila, checkboxes a la
   izquierda y selector «Conversiones en paralelo» pegado al borde derecho del panel.
2. A 760: campos apilados a ancho completo sin truncar; checkboxes en horizontal y
   selector debajo sin desbordar.
3. Cambio de tema y de opciones conserva layout y resumen de Ajustes.
4. `uv run pytest -q`, `uv run ruff check .` y `flet build macos`.

## Acceptance criteria

- En ventana ancha el selector de paralelo queda alineado a la derecha en la misma fila
  que los checkboxes; en ancho mínimo baja de línea sin apilar checkboxes.
- A 760 px los campos se apilan y no se truncan labels ni valores; a 980+ se ven tres
  columnas iguales con el estilo relleno de la spec 50.
- Se conservan valores, callbacks, snapshot/restauración, resumen de Ajustes y toda la
  lógica existente.
- `uv run pytest -q` y `uv run ruff check .` limpios; docs, README y changelog
  actualizados; commit único de la spec.
