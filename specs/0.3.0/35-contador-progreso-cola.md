---
code: "35"
title: "Contador XX/XX de progreso en la cabecera de la cola de EPUB-chan"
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
  - specs/0.3.0/00-changelog.md
  - TODO.md
---

# 35 — Contador XX/XX de progreso en la cabecera de la cola de EPUB-chan

## Purpose

Mostrar en la cabecera «Cola de conversión» un contador numérico `XX/XX` con los libros
terminados respecto al total en cola, para ver el progreso también en números.

## Context

- `jobs_card` muestra solo el título «Cola de conversión», el botón «Limpiar completados» y
  la lista; no hay resumen numérico del lote.
- Cada `JobRow` tiene `outcome` (`queued`/`running`/`done`/`error`) y `state["jobs"]`
  contiene las filas visibles de la cola.
- La spec 34 añade conversiones en paralelo, así que el contador debe actualizarse al
  terminar cada fila, no solo al final del lote.

## Proposed change

### Lógica pura (`apps/epub_chan/src/app_logic.py`, sin Flet)

1. `queue_progress(outcomes: Iterable[str]) -> str`: devuelve `f"{completados}/{total}"`
   donde `total` es el número de outcomes y `completados` cuenta los estados terminales
   (`done` y `error`). Sin outcomes → `"0/0"`.

### UI (`apps/epub_chan/src/main.py`)

2. Nuevo `ft.Text` `progress_text` (p. ej. `size=14`, `weight=BOLD`, color
   `ON_SURFACE_VARIANT`) en la `Row` de cabecera de `jobs_card`, entre el título (expandido)
   y «Limpiar completados».
3. `refresh_queue_progress()` calcula `queue_progress(job.outcome for job in job_list())`,
   actualiza `progress_text.value` y se llama:
   - al añadir PDFs (`pick_files`),
   - al iniciar cada trabajo / cambiar estado (`set_status`),
   - al terminar con éxito o error,
   - al pulsar «Limpiar completados».
4. El contador refleja las filas visibles de la cola: `0/4` al añadir 4 PDFs,
   `2/4` con 2 terminados (aunque sigan corriendo otros), `4/4` al acabar el lote; si se
   limpian las completadas, vuelve a `0/0` (o al total de las que queden).
5. Con la spec 34, muestra el progreso numérico aunque haya 2 conversiones simultáneas.

## Technical decision

- Contar `done` y `error` como completados permite que el progreso llegue a `N/N` cuando el
  lote acaba incluso con fallos; el estado `Error` de la fila sigue siendo visible.
- El contador se deriva de `state["jobs"]` (filas visibles), sin estado adicional que pueda
  desincronizarse al limpiar completados o añadir PDFs durante una sesión.

## Affected files

- `apps/epub_chan/src/app_logic.py` — `queue_progress`.
- `apps/epub_chan/src/main.py` — `progress_text`, `refresh_queue_progress` y llamadas.
- `tests/test_app_logic.py` — unitarios de `queue_progress`.
- `docs/uso.md`, `docs/features.md`.
- `specs/0.3.0/00-changelog.md`, `TODO.md`.

## Tests

Unitarios (`tests/test_app_logic.py`):

1. `queue_progress([]) == "0/0"`.
2. `queue_progress(["queued", "running"]) == "0/2"`.
3. `queue_progress(["done", "running", "queued"]) == "1/3"`.
4. `queue_progress(["done", "error", "done"]) == "3/3"`.

Verificación manual con `cd apps/epub_chan && uv run flet run`:

- Añadir 4 PDFs → cabecera `0/4`.
- Convertir (con 1 o 2 en paralelo) → el contador avanza al terminar cada fila hasta `4/4`.
- Un PDF inválido que acabe en `Error` también suma como terminado.
- «Limpiar completados» quita filas y recalcula el contador.
- `uv run pytest -q` y `uv run ruff check .` limpios.

## Acceptance criteria

| # | Criterio | Cómo se mide | Esperado |
|---|---|---|---|
| 1 | Contador visible | revisión visual en cabecera | `XX/XX` junto a «Cola de conversión» |
| 2 | Avance por fila | prueba manual con 4 PDFs | Avanza al terminar cada fila, no al final del lote |
| 3 | Errores incluidos | PDF inválido | Cuenta como terminado y el lote llega a `N/N` |
| 4 | Limpieza | «Limpiar completados» | Contador recalculado con las filas restantes |
| 5 | Sin regresión | `pytest -q`, `ruff check .` | Verde |

## Resultado (2026-12-30)

- `app_logic.py`: `queue_progress(outcomes)` devuelve `completados/total` contando `done` y
  `error`; lista vacía → `"0/0"`.
- `main.py`: `progress_text` en la cabecera de `jobs_card` entre el título y «Limpiar
  completados»; `refresh_queue_progress()` se llama al añadir PDFs, al completar o fallar
  cada fila, al limpiar completados y al arrancar.
- Verificado: suite completa **472 passed, 1 skipped**; `ruff` limpio; smoke de UI con Flet
  1.2.0 muestra el nodo `0/0` en la cabecera. Prueba manual de avance por fila pendiente del
  usuario.
