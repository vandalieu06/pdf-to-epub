---
code: "36"
title: "Cancelar conversiones pendientes en EPUB-chan"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-30
tags: [spec, sdd]
affected_files:
  - apps/epub_chan/src/app_logic.py
  - apps/epub_chan/src/main.py
  - tests/test_app_logic.py
  - docs/uso.md
  - docs/features.md
  - docs/arquitectura.md
  - specs/0.3.0/00-changelog.md
  - TODO.md
---

# 36 — Cancelar conversiones pendientes en EPUB-chan

## Purpose

Añadir un botón **Cancelar** durante la conversión para detener el lote sin esperar a que se
conviertan todos los PDFs y sin tener que cerrar la aplicación.

## Context

- Con la spec 34 la cola usa hasta N conversiones concurrentes; los trabajos en exceso
  esperan turno (`outcome="queued"`).
- No existe forma de detener el lote: pulsar «Convertir» ejecuta todas las filas y solo se
  puede esperar o cerrar la app.
- `core.pipeline.run_split` / `pdf2docx` no tienen hook de cancelación cooperativa; matar un
  hilo de `asyncio.to_thread` no es seguro. La petición del usuario se centra en no esperar
  a las conversiones **pendientes**.

## Proposed change

### Lógica pura (`apps/epub_chan/src/app_logic.py`)

1. `TERMINAL_OUTCOMES = frozenset({"done", "error", "cancelled"})` y
   `is_terminal_outcome(outcome: str) -> bool`.
2. `queue_progress` (spec 35) cuenta también `cancelled` como terminado, para que el lote
   cancelado no quede con un progreso incompleto.

### UI (`apps/epub_chan/src/main.py`)

3. Botón **«Cancelar»** (`Icons.CANCEL`) en `buttons_row` junto a «Convertir»; deshabilitado
   fuera de un lote y habilitado mientras `state["running"]` es `True`.
4. Al pulsarlo:
   - `state["cancel_requested"] = True`;
   - el botón pasa a deshabilitado (y se actualiza el texto a «Cancelando…» si el control
     lo permite; si no, basta el estado deshabilitado);
   - todas las filas en estado `queued` pasan a `outcome="cancelled"`, texto
     **«Cancelado»**, color `ON_SURFACE_VARIANT` y detalle «Cancelado antes de empezar»;
   - las filas ya en `Procesando` terminan su conversión actual (no se pueden abortar de
     forma segura dentro de `pdf2docx`); al liberar slot, las tareas que iban a arrancar
     ven `outcome="cancelled"`/`cancel_requested` y no llaman a `run_split`.
5. Al completar el lote (incluido cancelado):
   - `state["cancel_requested"] = False`, `state["running"] = False`;
   - «Cancelar» vuelve a deshabilitado y con texto «Cancelar»;
   - se rehabilitan «Elegir PDFs», «Cambiar carpeta» y toggle de opciones;
   - las filas activas que acaben con éxito mantienen su salida e historial; las canceladas
     no entran en el historial ni generan EPUB.
6. «Limpiar completados» retira `done`, `error` y `cancelled`; `queue_progress` y el botón
   se recalculan con `TERMINAL_OUTCOMES`.
7. Sin cambios en `core/` ni en el pipeline.

## Technical decision

- **Cancelación segura de pendientes** en lugar de matar hilos: el trabajo activo (máximo
  `workers` con la spec 34) termina; el resto se marca `Cancelado` al instante. Cumple «no
  esperar a que terminen todas» sin arriesgar corrupción de archivos ni romper el `.app`.
- **Estado explícito `cancelled`** en `JobRow` y `TERMINAL_OUTCOMES` compartido con el
  contador/limpieza evita tratamientos divergentes.
- Si más adelante se quiere abortar también el trabajo en curso al instante, habría que
  migrar a workers en procesos con `terminate` o añadir hooks de cancelación en `core`
  (fuera de alcance de esta spec).

## Affected files

- `apps/epub_chan/src/app_logic.py` — `TERMINAL_OUTCOMES`, `is_terminal_outcome`,
  `queue_progress` con `cancelled`.
- `apps/epub_chan/src/main.py` — botón Cancelar, flag `cancel_requested`, transición de
  pendientes a `cancelled` y limpieza.
- `tests/test_app_logic.py` — tests de terminales y progreso con cancelados.
- `docs/uso.md`, `docs/features.md`, `docs/arquitectura.md`.
- `specs/0.3.0/00-changelog.md`, `TODO.md`.

## Tests

Unitarios (`tests/test_app_logic.py`):

1. `is_terminal_outcome`: `done`, `error`, `cancelled` → `True`; `queued`, `running` →
   `False`.
2. `queue_progress(["done", "cancelled", "queued"]) == "2/3"`.
3. `queue_progress(["cancelled", "cancelled"]) == "2/2"`.

Verificación manual con `cd apps/epub_chan && uv run flet run`:

- Añadir 4 PDFs y convertir con 2 en paralelo; pulsar «Cancelar»: las pendientes pasan a
  «Cancelado» al instante, las 2 activas terminan y el lote acaba sin arrancar las demás.
- Pulsar «Cancelar» con 1 activo y 3 pendientes (forzando 1): solo termina el activo.
- «Cancelar» está deshabilitado fuera de un lote y se rehabilita el resto de controles al
  acabar; «Limpiar completados» quita también las filas canceladas.
- `uv run pytest -q` y `uv run ruff check .` limpios.

## Acceptance criteria

| # | Criterio | Cómo se mide | Esperado |
|---|---|---|---|
| 1 | Botón Cancelar | revisión visual | Visible junto a Convertir; activo solo durante el lote |
| 2 | Pendientes canceladas | prueba manual con 4 PDFs | Las pendientes pasan a `Cancelado` al instante y no se convierten |
| 3 | Activas seguras | prueba manual | Las activas (≤ workers) terminan; sin archivos corruptos |
| 4 | Restauración | fin del lote cancelado | Controles normales rehabilitados; Cancelar deshabilitado |
| 5 | Contador y limpieza | prueba manual + tests | Cancelados cuentan como terminales y se limpian con completados |
| 6 | Sin regresión | `pytest -q`, `ruff check .` | Verde; `core/` sin cambios |

## Resultado (2026-12-30)

- `app_logic.py`: `TERMINAL_OUTCOMES` (`done`/`error`/`cancelled`), `is_terminal_outcome` y
  `queue_progress` contando cancelados como terminales.
- `main.py`: botón **Cancelar** junto a Convertir (deshabilitado fuera del lote);
  `state["cancel_requested"]`; al pulsar se deshabilita, cambia a «Cancelando…» y las filas
  `queued` pasan a `Cancelado` («Cancelado antes de empezar»); las activas terminan su
  conversión y `convert_job` no arranca tareas canceladas. Al cerrar el lote se restauran
  botones/opciones y «Cancelar» vuelve a «Cancelar» deshabilitado. «Limpiar completados»
  retira también `cancelled`.
- Verificado: `tests/test_app_logic.py` con `is_terminal_outcome` y `queue_progress` con
  cancelados; suite completa **474 passed, 1 skipped**; `ruff` limpio; smoke de UI Flet 1.2.0
  muestra «Cancelar» deshabilitado al inicio. Prueba manual de cancelación con 4 PDFs
  pendiente del usuario.
