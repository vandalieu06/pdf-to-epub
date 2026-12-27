---
code: "31"
title: "Alinear verticalmente estados y acciones en la cola de EPUB-chan"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-27
tags: [spec, sdd]
affected_files:
  - apps/epub_chan/src/main.py
  - specs/0.3.0/00-changelog.md
  - TODO.md
---

# 31 — Alinear verticalmente estados y acciones en la cola de EPUB-chan

## Purpose

Que el estado de cada fila de la cola (`En cola`, `Procesando`, `Hecho`, `Error`) quede
centrado verticalmente respecto al contenido de la tarjeta y que, al completarse, la acción
(`Mostrar en Finder`) comparta esa misma alineación en la columna derecha.

## Context

- En `apps/epub_chan/src/main.py`, `JobRow` construye un `Column` con:
  1. una `Row` con icono + nombre + `self.status`,
  2. `self.detail`,
  3. `self.outputs_col` (con el botón «Mostrar en Finder» por salida).
- El estado vive solo en la primera línea (la del nombre), así que en filas de una línea
  (`En cola`) y en filas más altas (`Procesando` con detalle, `Hecho` con resumen y salidas)
  el estado no está centrado con el bloque izquierdo; en `Hecho` el estado queda arriba a la
  derecha y «Mostrar en Finder» abajo a la derecha, sin una columna derecha común.
- El usuario lo señaló en capturas para `En cola` y para `Hecho` («no está alineado
  verticalmente», «igual pasa cuando está completado»).

## Proposed change

1. Reestructurar `JobRow.container` en dos columnas dentro de una `Row` exterior con
   `vertical_alignment=ft.CrossAxisAlignment.CENTER`:
   - **Izquierda (`expand=True`)**: icono + nombre (en una fila), detalle/progreso y, cuando
     haya salidas, la lista de EPUB generados con su icono de check y nombre (sin botón).
   - **Derecha (riel de estado/acciones, `horizontal_alignment=ft.MainAxisAlignment.END`,
     ancho acotado)**: el `self.status` arriba y, tras completar, un botón «Mostrar en Finder»
     por cada salida en el mismo orden que la lista izquierda.
2. Mantener intactos los textos, colores y transiciones de estado
   (`En cola`/`Procesando`/`Hecho`/`Error`), el resumen, el revelado en Finder y la lógica de
   la cola (`convert`, `pick_files`, `choose_dir`).
3. No tocar `app_logic.py` ni el pipeline.

## Technical decision

- Un único riel derecho centrado en la `Row` exterior hace que todos los estados queden a la
  misma altura relativa (centro vertical de la tarjeta) independientemente del número de
  líneas del bloque izquierdo (detalle y salidas), y que «Mostrar en Finder» comparta eje
  vertical y borde derecho con el estado.
- Se mantienen las salidas múltiples (`partNN.epub`) emparejadas por orden entre la lista
  izquierda y los botones del riel derecho; no se cambia el modelo de datos de la cola.
- En filas largas (varias partes) el riel crece con la tarjeta y sigue centrado; sin límite
  fijo de altura.

## Affected files

- `apps/epub_chan/src/main.py` — layout de `JobRow` (`container`, `add_output`, botones).
- `specs/0.3.0/00-changelog.md` y `TODO.md` — registro del cambio.

## Tests

- `uv run pytest -q` (sin cambios funcionales en `app_logic`) y `uv run ruff check .` limpios.
- Verificación visual manual con `cd apps/epub_chan && uv run flet run`:
  - cola con varios PDFs para ver `En cola`, `Procesando`, `Hecho` y un error;
  - en todos los estados el estado queda centrado verticalmente en la tarjeta y alineado al
    borde derecho;
  - en `Hecho` el botón «Mostrar en Finder» queda en el riel derecho alineado con el estado
    (y con una fila por cada parte si el libro se trocea);
  - «Mostrar en Finder» sigue abriendo Finder en la ruta correcta.

## Acceptance criteria

| # | Criterio | Cómo se mide | Esperado |
|---|---|---|---|
| 1 | Estados centrados | revisión visual con `flet run` en `En cola`/`Procesando`/`Hecho`/`Error` | Etiqueta de estado centrada verticalmente en la tarjeta |
| 2 | Hecho alineado | conversión de un PDF y de uno multiparte | «Hecho» y «Mostrar en Finder» en el riel derecho, centrados y al mismo borde derecho |
| 3 | Sin regresión funcional | `pytest -q`, `ruff check .` y prueba manual de conversión + Finder | Verde y comportamiento previo intacto |
| 4 | Alcance | `git diff` | Solo layout en `main.py` + changelog/TODO |

## Resultado (2026-12-27)

- `JobRow` en `apps/epub_chan/src/main.py` pasa a dos columnas: izquierda con icono, nombre,
  detalle y nombres de salidas; riel derecho con el estado y un botón «Mostrar en Finder» por
  salida, todo dentro de una `Row` con `CrossAxisAlignment.CENTER`.
- Verificado: `uv run pytest -q` (461 passed, 1 skipped), `uv run ruff check .` limpio y
  construcción de `JobRow` + `add_output` con Flet 1.2.0 sin errores. Revisión visual en
  `flet run` pendiente de confirmación del usuario.
