---
code: "43"
title: "Opción por fila para convertir un PDF en un único EPUB sin partes"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-31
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

# 43 — Opción por fila para convertir un PDF en un único EPUB sin partes

## Purpose

Permitir que, dentro de un mismo lote, cada PDF decida individualmente si se convierte
como un único EPUB (`<stem>.epub`) aunque la opción global de capítulos por parte esté
activa, sin tener que cambiar la configuración global ni convertir ese libro en otro lote.

## Context

- `UiSettings.split_chapters` (por defecto 100) y el campo «Capítulos por parte
  (0 = sin trocear)» aplican a todo el lote: `convert()` construye un único `UiSettings`
  y `build_job_payload` lo replica para cada job.
- `ConversionOptions.split_chapters=0` ya desactiva el troceo en `plan_chunks`
  (`max_chapters <= 0` → un solo `ChunkRange` y salida `<stem>.epub`); `run_split` además
  limpia partes antiguas `base.partNN.epub` con `force`.
- En la UI compacta (spec 40) cada fila de la cola es un `ConversionRow` de una línea con
  icono, nombre, píldora de estado, botón de carpeta y chevron. El historial reutiliza
  `ConversionRow` sin controles editables.
- El usuario quiere un control visible en cada fila del lote (no una opción genérica) para
  marcar «sin partes» solo en algunos PDFs.

## Proposed change

### Lógica pura (`apps/epub_chan/src/app_logic.py`)

1. Añadir `with_single_epub(settings: UiSettings, single_epub: bool) -> UiSettings`:
   - `False` → devuelve `settings` tal cual (respeta `split_chapters` global);
   - `True` → `dataclasses.replace(settings, split_chapters=0)` conservando el resto de
     campos (modo, calidad, portada, estricto).
2. Sin cambios en `ConversionOptions`, `conversion_worker` ni `core/`; el worker sigue
   recibiendo el `split_chapters` efectivo en su payload.

### UI (`apps/epub_chan/src/main.py`)

3. `ConversionRow` admite un modo opcional con checkbox (`single_cb`):
   - En la fila de la cola (`JobRow`) se añade un `ft.Checkbox(label="Sin partes",
     value=False, visual_density=COMPACT, tooltip="Convertir este PDF en un único EPUB
     (sin trocear en partes) aunque «Capítulos por parte» sea mayor que 0")` entre el
     nombre y la píldora de estado.
   - En el historial (`build_history_card`) y en filas sin control no se muestra.
   - El estado `single_epub` vive en `JobRow`; `on_change` actualiza el flag.
4. Ciclo de vida del checkbox:
   - habilitado solo mientras el lote no ha empezado (`state["running"]` es `False`);
   - al pulsar «Convertir» se deshabilita en todas las filas pendientes (como el resto de
     controles);
   - las filas nuevas al elegir PDFs nacen desmarcadas y habilitadas;
   - filas terminadas/canceladas lo conservan deshabilitado hasta «Limpiar completados»;
   - en el historial no aparece (el resumen ya indica `N partes` cuando corresponde).
5. En `convert()`, al construir el payload de cada `convert_job`, usar
   `job_settings = with_single_epub(settings, job.single_epub)` en
   `build_job_payload(job.pdf, output_dir, workdir, job_settings)`. El semáforo, procesos,
   progreso, cancelación e historial no cambian.
6. Si la opción global «Capítulos por parte» es `0`, todos los libros salen ya en un solo
   EPUB; el check no altera el resultado (comportamiento documentado). No se añade lógica
   dinámica que lo deshabilite para mantener simple la fila.

## Technical decision

- **Override por trabajo, no estado global**: cada `JobRow` lleva su booleano y el payload
  del worker recibe un `UiSettings` efectivo con `split_chapters=0`; así el cambio es local
  al libro y no afecta al resto del lote ni requiere tocar `core.pipeline`.
- **Checkbox compacto en la fila** (no en el desplegable): es visible y accionable de un
  clic, coherente con «cada línea de libro»; el label corto `Sin partes` evita ensuciar la
  fila compacta. El historial no lo muestra porque ya es inmutable.
- **Reutilizar `split_chapters=0`**: mismo camino ya probado para «sin trocear» (un solo
  EPUB, sin `.partNN`, con limpieza de partes obsoletas por `--force`).
- **Fuera de alcance**: elegir un número concreto de capítulos por fila (p. ej. 50 para un
  libro y 100 para otro), cambiar el formato del historial o tocar el pipeline/CLI/web.

## Affected files

- `apps/epub_chan/src/app_logic.py` — `with_single_epub`.
- `apps/epub_chan/src/main.py` — checkbox por `JobRow`, estado/disabled y uso de
  `with_single_epub` al construir el payload.
- `tests/test_app_logic.py` — unitarios de `with_single_epub`.
- `docs/uso.md`, `docs/features.md`, `docs/arquitectura.md`.
- `specs/0.3.0/00-changelog.md`, `TODO.md`.

## Tests

Unitarios (`tests/test_app_logic.py`):

1. `with_single_epub(settings, False) == settings` (mismo `split_chapters=100`).
2. `with_single_epub(settings, True).split_chapters == 0` y conserva `split_mode`,
   `image_quality`, `auto_cover` y `strict_chapters`.
3. Con `split_chapters=0` global: `False` y `True` dan `0`.

Verificación manual con la app:

1. «Capítulos por parte» en 100; elegir 3 PDFs (al menos dos de >100 capítulos).
   Marcar «Sin partes» solo en uno. Convertir: el marcado genera `<stem>.epub` (sin
   `.partNN.epub`) y los otros generan sus `.partNN.epub`; el resumen del marcado no dice
   `2 partes` y el historial lo refleja igual.
2. Durante la conversión el checkbox queda deshabilitado; al terminar, «Limpiar
   completados» y elegir un PDF nuevo lo muestra desmarcado y habilitado.
3. Marcar uno y pulsar «Convertir» con la opción global a `0`: sale un único EPUB y el
   check no rompe nada.
4. Fila compacta a 760 px: el checkbox no rompe la línea ni oculta el nombre/estado/botón
   de carpeta/chevron.
5. `uv run pytest -q` y `uv run ruff check .` limpios.

## Acceptance criteria

| # | Criterio | Cómo se mide | Esperado |
|---|---|---|---|
| 1 | Check por fila | revisión visual con 3 PDFs | Cada fila de cola tiene «Sin partes»; el historial no |
| 2 | Override individual | lote mixto con uno marcado | Marcado → un solo `<stem>.epub`; no marcados → troceo global intacto |
| 3 | Limpieza de partes | libro que antes tuvo `.partNN` y ahora marcado | Sin `.partNN.epub` obsoletos tras convertir |
| 4 | Estado del control | iniciar lote y terminar | Deshabilitado durante/en lote; filas nuevas nacen desmarcadas |
| 5 | Global 0 | marcar con split global 0 | Un único EPUB; sin errores |
| 6 | Sin regresión | `uv run pytest -q`, `uv run ruff check .` | Verde; worker/pipeline/web sin cambios |

## Resultado (2026-12-31)

- `app_logic.py`: `with_single_epub(settings, single_epub)` con `dataclasses.replace`;
  devuelve igual si `False` y `split_chapters=0` si `True` conservando el resto de campos.
- `main.py`: `ConversionRow` acepta `single_epub: bool | None`; si no es `None` añade
  `ft.Checkbox(label="Sin partes", visual_density=COMPACT, tooltip=...)` en la fila;
  `JobRow` lo crea desmarcado; `ConversionRow` de historial no lo pasa. `on_change`
  actualiza `job.single_epub`; `convert()` deshabilita los checks de `pending_jobs`,
  `set_status` los deshabilita al salir de `queued`, y el payload usa
  `with_single_epub(settings, job.single_epub)` por trabajo.
- Tests: 3 unitarios nuevos en `tests/test_app_logic.py` (`False` intacto, `True` fuerza
  0 conservando campos, global 0 con ambos); suite **491 passed, 1 skipped** y `ruff`
  limpio. `.app`/`.dmg` regenerados; validación visual pendiente del usuario.
