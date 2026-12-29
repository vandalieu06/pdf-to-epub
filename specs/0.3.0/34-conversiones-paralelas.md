---
code: "34"
title: "Conversiones en paralelo con selector y modo automático por hardware en EPUB-chan"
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

# 34 — Conversiones en paralelo con selector y modo automático por hardware en EPUB-chan

## Purpose

Permitir convertir más de un PDF a la vez en lugar de uno por uno: selector en «Opciones»
con opciones `Automático` (por defecto), `1`, `2` y `3`, y un modo automático que elige un
límite seguro según CPU y RAM para no sobrecargar el equipo.

## Context

- `main.py` recorre `pending_jobs` secuencialmente y hace `await asyncio.to_thread(run_split,
  ...)` para cada fila; solo un trabajo está en `Procesando` a la vez.
- El pipeline (`core.pipeline.run_split`) es CPU-bound y ya se ejecuta fuera del hilo de la
  UI; cada trabajo tiene su propio `workdir` temporal y `output_epub` derivado del nombre.
- `TODO.md` recomienda máximo 3 conversiones `pdf2docx` concurrentes para no saturar CPU/RAM.
- Este equipo (Apple M5, 10 núcleos, 24 GiB) soporta 2 conversiones concurrentes con margen.

## Proposed change

### Lógica pura (`apps/epub_chan/src/app_logic.py`, sin Flet)

1. `detect_memory_bytes() -> int`: memoria física con `os.sysconf("SC_PAGE_SIZE") *
   os.sysconf("SC_PHYS_PAGES")`; si falla, `sysctl -n hw.memsize` en macOS; si falla, 0.
2. `auto_parallel_jobs(cpu_count: int | None = None, memory_bytes: int | None = None) ->
   int` con tope `MAX_PARALLEL_JOBS = 3`:
   - `1` si CPU < 4 o RAM < 8 GiB;
   - `3` si CPU >= 12 y RAM >= 32 GiB;
   - `2` en el resto (incluye 4–11 núcleos con >= 8 GiB; en este Mac = 2).
   Siempre devuelve un entero en `[1, 3]`.
3. `resolve_parallel_jobs(choice: str, *, cpu_count=None, memory_bytes=None) -> int`:
   `"auto"` o valor inválido → `auto_parallel_jobs`; `"1"`/`"2"`/`"3"` → ese entero.

### UI (`apps/epub_chan/src/main.py`)

4. Nuevo `ft.Dropdown` **«Conversiones en paralelo»** en `options_card`:
   - valores `auto` (por defecto), `1`, `2`, `3`;
   - etiqueta de `auto`: `Automático (N)` usando `auto_parallel_jobs()` al arrancar;
   - etiqueta de `1`: `1 (secuencial)`; `2` y `3` directos.
5. `convert()` calcula `workers = resolve_parallel_jobs(parallel_dd.value)` y ejecuta los
   trabajos pendientes con concurrencia limitada:
   - `semaphore = asyncio.Semaphore(workers)`;
   - un `async def convert_job(job)` por fila con `async with semaphore:` que marca
     `Procesando`, crea su `workdir`/`ConversionOptions`, llama a
     `await asyncio.to_thread(run_split, options, progress=progress)`, actualiza la fila,
     añade la entrada de historial, guarda y refresca;
   - `await asyncio.gather(*(convert_job(job) for job in pending_jobs))`;
   - como máximo `workers` filas muestran `Procesando`; las demás siguen `En cola` hasta
     obtener slot.
6. El resto se conserva: errores por fila sin cancelar el lote, limpieza de `workdir`,
   botones deshabilitados durante el lote, historial solo de éxitos, «Limpiar completados».
7. Sin selector para el `.app` fuera de opciones; el valor por defecto es `auto`.

## Technical decision

- **Concurrencia con `asyncio.to_thread` + `asyncio.Semaphore`**, no un pool de procesos OS:
  reutiliza el patrón actual, permite el callback `progress` por fila, evita pickling y
  problemas de `multiprocessing`/empaquetado Flet, y limita la RAM a un proceso Python.
  Las librerías pesadas (`pdf2docx`, `cv2`, PyMuPDF) ejecutan trabajo nativo fuera del GIL;
  si en pruebas reales el speedup con 2 hilos fuera insuficiente, se revisaría en otra spec.
- **Auto por hardware** con umbrales conservadores y tope 3, alineado con la recomendación
  del repo; el usuario puede forzar 1/2/3.
- **Historial y UI**: las corrutinas se reanudan en el event loop de Flet; la actualización
  de `history_entries`, `save_history`, `render_history` y `page.update()` ocurre sin
  `await` intermedio, así que no hay escrituras concurrentes. El callback `progress` sigue
  usando `loop.call_soon_threadsafe` por fila.
- Cada trabajo mantiene su `workdir` temporal propio; no se comparte estado mutable entre
  conversiones. Dos PDFs con el mismo `stem` en el mismo lote siguen teniendo el mismo
  riesgo de sobrescritura que en secuencial (fuera de alcance).

## Affected files

- `apps/epub_chan/src/app_logic.py` — detección/auto/resolve de workers.
- `apps/epub_chan/src/main.py` — selector y scheduler concurrente.
- `tests/test_app_logic.py` — unitarios de workers.
- `docs/uso.md`, `docs/features.md`, `docs/arquitectura.md`.
- `specs/0.3.0/00-changelog.md`, `TODO.md`.

## Tests

Unitarios (`tests/test_app_logic.py`):

1. `auto_parallel_jobs`: <4 CPU o <8 GiB → 1; 10 CPU/24 GiB → 2; 12 CPU/32 GiB → 3;
   valores límite 4 CPU/8 GiB → 2; siempre en `[1, 3]`.
2. `resolve_parallel_jobs`: `"auto"` y valores inválidos usan auto; `"1"`, `"2"`, `"3"`
   devuelven el entero; fuera de rango no rompe.
3. `detect_memory_bytes`: devuelve > 0 en este macOS (sin invocar conversiones).

Verificación manual con `cd apps/epub_chan && uv run flet run`:

- Añadir 4 PDFs y convertir con `Automático (2)`: dos filas pasan a `Procesando` a la vez;
  al terminar una, arranca la siguiente en cola; todas acaban `Hecho`/`Error` con resumen.
- Repetir forzando `1`: solo una fila en `Procesando` a la vez (comportamiento anterior).
- Comprobar que las salidas EPUB, el historial y «Mostrar en Finder» siguen correctos.
- `uv run pytest -q` y `uv run ruff check .` limpios.

## Acceptance criteria

| # | Criterio | Cómo se mide | Esperado |
|---|---|---|---|
| 1 | Selector en Opciones | revisión visual | `Automático (N)` por defecto, y 1/2/3 seleccionables |
| 2 | Auto por hardware | tests + este Mac | 10 CPU/24 GiB → 2; reglas 1/2/3 respetadas |
| 3 | Paralelismo real | prueba manual con 4 PDFs | Hasta N filas en `Procesando`; el resto espera |
| 4 | Forzar 1 | prueba manual | Comportamiento secuencial intacto |
| 5 | Integridad | salidas, historial y Finder | Sin errores ni pérdida de entradas |
| 6 | Sin regresión | `pytest -q`, `ruff check .` | Verde y sin cambios en `core/` |

## Resultado (2026-12-30)

- `app_logic.py`: `detect_memory_bytes` (sysconf con fallback a `sysctl hw.memsize`),
  `auto_parallel_jobs` (1/2/3 con umbrales CPU/RAM y tope 3), `resolve_parallel_jobs`
  (`auto`/inválido → heurística; `"1"`/`"2"`/`"3"` explícitos).
- En este Mac (Apple M5, 10 CPU, 24 GiB): `detect_memory_bytes` = 24 GiB, `auto_parallel_jobs`
  = **2**, mostrado como `Automático (2)` en el selector.
- `main.py`: dropdown «Conversiones en paralelo» en Opciones; `convert()` lanza
  `convert_job` por fila con `asyncio.Semaphore(workers)` y `asyncio.gather`, conservando
  progreso por fila, historial, errores y limpieza de `workdir`.
- Verificado: `tests/test_app_logic.py` 16 passed; suite completa **471 passed, 1 skipped**;
  `ruff` limpio; smoke de UI con Flet 1.2.0 muestra el selector con `Automático (2)`. Prueba
  manual con 4 PDFs (2 en `Procesando` a la vez) pendiente del usuario.
