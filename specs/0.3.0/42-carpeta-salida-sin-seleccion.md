---
code: "42"
title: "Icono de carpeta único que abre el directorio de salida en EPUB-chan"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-31
tags: [spec, sdd]
affected_files:
  - apps/epub_chan/src/main.py
  - docs/uso.md
  - docs/features.md
  - docs/arquitectura.md
  - specs/0.3.0/00-changelog.md
  - TODO.md
---

# 42 — Icono de carpeta único que abre el directorio de salida en EPUB-chan

## Purpose

Unificar el comportamiento de los iconos de carpeta: siempre abrir la carpeta de salida
sin seleccionar ningún EPUB, con un único icono por fila, tanto si hay un solo EPUB como
si hay varias partes.

## Context

- La spec 40 dejó dos botones de carpeta por fila cuando la conversión estaba desplegada:
  el de la fila abría el directorio (`reveal_folder`) y el de cada salida seleccionaba el
  EPUB concreto (`open -R`, `reveal_in_finder`). En un libro de un solo EPUB aparecían dos
  iconos de carpeta con acciones distintas y poco intuitivas.
- El usuario prefiere que ningún icono abra Finder con el EPUB seleccionado y que se abra
  siempre la carpeta de salida, también en multiparte (así se ven todas las partes).

## Proposed change

1. En `ConversionRow._append_output_row`, quitar el `IconButton` de carpeta por salida:
   cada salida queda como icono de check + nombre (elipsis/tooltip) + texto seleccionable.
2. Mantener un único `folder_btn` en la fila (`ConversionRow.folder_btn`) que llama a
   `reveal_folder(self.outputs[0].parent)` (`open <carpeta>`), visible cuando hay salidas.
3. Eliminar `reveal_in_finder` (ya no se usa); actualizar tooltip a «Abrir carpeta de
   salida».
4. Actualizar docs y changelog; sin cambios en pipeline, worker, historial ni JSON.

## Technical decision

- **Un solo icono por fila y una sola acción**: abrir el directorio de salida sin
  selección. Es consistente para 1 o N partes y cumple el mock minimalista (spec 40).
- En multiparte, el desplegable lista todas las salidas pero no repite botones de carpeta
  redundantes; al abrir la carpeta se ven todos los `.partNN.epub` juntos.

## Affected files

- `apps/epub_chan/src/main.py` — filas de salida sin botón de carpeta; un único
  `reveal_folder` en la fila.
- `docs/uso.md`, `docs/features.md`, `docs/arquitectura.md`.
- `specs/0.3.0/00-changelog.md`, `TODO.md`.

## Tests

Verificación manual con la app:

1. Convertir un PDF de una salida, desplegar la fila: se ve un único icono de carpeta (en
   la fila) y la salida listada solo con check + nombre; al pulsarlo se abre la carpeta de
   salida sin seleccionar el EPUB.
2. Convertir un libro multiparte (`partNN`): el mismo icono único abre la carpeta con todas
   las partes visibles; el desplegable lista todas las salidas sin botones de carpeta
   duplicados.
3. Historial: el icono de carpeta de cada fila abre el directorio de salida.
4. `uv run pytest -q` y `uv run ruff check .` limpios.

## Acceptance criteria

| # | Criterio | Cómo se mide | Esperado |
|---|---|---|---|
| 1 | Un único icono de carpeta por fila | revisión visual en cola e historial | No hay botones de carpeta en las filas de salida del desplegable |
| 2 | Abre el directorio, no selecciona | clic en el icono (1 salida y multiparte) | Finder muestra la carpeta de salida; ninguna selección de EPUB |
| 3 | Multiparte lista todas las partes | desplegar fila multiparte | Todas las salidas listadas; carpeta con todas visibles |
| 4 | Sin regresión | `uv run pytest -q`, `uv run ruff check .` | Verde; sin cambios en pipeline/worker/history.json |

## Resultado (2026-12-31)

- `ConversionRow._append_output_row` ya no añade `IconButton` por salida: deja check +
  nombre (elipsis/tooltip) + texto seleccionable.
- Eliminada `reveal_in_finder`; el único `folder_btn` de la fila llama a
  `reveal_folder(self.outputs[0].parent)` (`open <carpeta>`) con tooltip «Abrir carpeta de
  salida». Funciona igual con 1 salida o N partes.
- `uv run pytest -q` (488 passed, 1 skipped) y `uv run ruff check .` limpios; `.app`/`.dmg`
  regenerados y app reabierta para validación visual.
