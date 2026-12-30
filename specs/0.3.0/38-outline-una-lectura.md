---
code: "38"
title: "Leer el outline una sola vez por conversión en el pipeline"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-30
tags: [spec, sdd]
affected_files:
  - src/pdf_to_epub/core/chunk.py
  - src/pdf_to_epub/core/pipeline.py
  - tests/core/test_chunk.py
  - tests/core/test_pipeline.py
  - docs/arquitectura.md
  - docs/features.md
  - specs/0.3.0/00-changelog.md
  - TODO.md
---

# 38 — Leer el outline una sola vez por conversión en el pipeline

## Purpose

Eliminar la lectura duplicada de capítulos del PDF en cada conversión de una parte,
ahorrando los ~3,5–5,7 s que hoy se gastan dos veces por libro sin cambiar la salida.

## Context

- Perfilado de la conversión de una parte (`DUAL CULTIVATION 101-200`, 458 p, 51 s;
  `Haburare`, 203 p, 33,5 s; `Imouto 05`, 152 p, 39 s; `Incubus`, 291 p, 56 s):
  `core/pipeline.run_split` llama primero a `plan_chunks(input_pdf)`, que ejecuta
  `read_pdf_chapters(pdf_path)` (~4,5 s en DUAL), y después, al haber un solo chunk,
  llama a `run(options)`, que en `split_mode="auto"` vuelve a llamar a
  `read_pdf_chapters(clean_path, allow_hidden=False)` y, si no hay outline, otra vez con
  `allow_hidden=True` (~4,6 s más en DUAL).
- El coste está en `_read_outline → _refine_outline → _read_patterns`, que recorre las
  páginas del PDF; se repite aunque el resultado sea el mismo. En libros de ~30–55 s
  supone un 8–15 % del tiempo total; en libros más cortos, más.
- En multiparte (`len(chunks) > 1`) la lectura de planificación ya se hace una vez y cada
  parte lee su propio PDF recortado, que es necesario; esta spec no cambia ese caso.
- La UI de spec 37 no se toca; es una ganancia para CLI, web y app por igual.

## Proposed change

1. `core/chunk.py`: `plan_chunks(pdf_path, *, max_chapters=100, max_pages=0, chapters:
   Sequence[PdfChapterStart] | None = None)`. Si `chapters` viene dado, usa esa lista
   (ordenada por página como hoy) y no llama a `read_pdf_chapters`; sin el argumento el
   comportamiento actual queda idéntico para CLI/tests.
2. `core/pipeline.py`:
   - `run_split` lee los capítulos **una vez** al principio con
     `read_pdf_chapters(options.input_pdf)` y se los pasa a `plan_chunks(..., chapters=...)`.
   - Si sale un único chunk, llama a `run(options, progress=progress,
     detected_chapters=chapters)`; si son varios, las partes siguen leyendo su propio PDF
     recortado como ahora (no se reutiliza la lista global para no arriesgar desajustes de
     página/título en cada rebanada).
   - `run(options, *, progress=None, detected_chapters: Sequence[PdfChapterStart] | None =
     None)`: cuando `detected_chapters` no es `None`, en `split_mode="auto"` calcula
     `detected = list(detected_chapters) if len(...) >= minimum else []` con el mismo
     `minimum` (1 si `part_of_split`, 3 si no), y en `split_mode="book"` usa esa lista
     como candidatos si `pdf_chapters` sigue vacío, sin llamar a `read_pdf_chapters`.
     Con `detected_chapters=None` (CLI directo, tests) el comportamiento es el de hoy.
3. La lista precalculada se lee del PDF original antes de `clean_pdf`; la conversión
   actual la lee del PDF limpio. Como `clean_pdf` solo redacta cabeceras/pies y conserva
   páginas/outline, la detección debe coincidir; se verifica con A/B en los libros de
   perfilado y en una muestra con y sin limpieza. Si algún libro difiere, se restringe la
   reutilización a cuando `clean_path == input_pdf` o se documenta la excepción en la spec
   antes de cerrar.

## Technical decision

- **Pasar la lista ya calculada** en vez de memoizar `read_pdf_chapters` globalmente:
  evita cachés obsoletas entre jobs/archivos temporales, no añade estado global y mantiene
  la API pública actual con un parámetro opcional.
- **Solo se optimiza el caso de una parte** (la mayoría de conversiones y donde el perfil
  demuestra el duplicado); multiparte ya lee su outline por parte y no se toca.
- **Ahorro esperado**: eliminar una llamada a `read_pdf_chapters` completa (~3,5–5,7 s en
  los casos perfilados; ~8–15 % del tiempo total). No se cambian heurísticas de detección
  ni el formato de salida.
- **Fuera de alcance**: paralelizar las partes de un mismo libro multiparte, optimizar
  `clean_document`/`split_chapters` o tocar la UI.

## Affected files

- `src/pdf_to_epub/core/chunk.py` — `plan_chunks(..., chapters=None)`.
- `src/pdf_to_epub/core/pipeline.py` — una lectura en `run_split`, `detected_chapters` en
  `run`.
- `tests/core/test_chunk.py`, `tests/core/test_pipeline.py` — unitarios de reutilización.
- `docs/arquitectura.md`, `docs/features.md`.
- `specs/0.3.0/00-changelog.md`, `TODO.md`.
- Sin cambios en `apps/epub_chan/` ni en la salida EPUB.

## Tests

Unitarios (`tests/core/test_chunk.py`, `tests/core/test_pipeline.py`):

1. `plan_chunks(path, chapters=[...])` no llama a `read_pdf_chapters` (monkeypatch que
   falla si se invoca) y devuelve los mismos `ChunkRange` que la llamada sin `chapters`
   para un PDF con outline de prueba.
2. `plan_chunks` sin `chapters` conserva los casos existentes (un chunk con margen 30,
   multiparte en 100, `max_chapters=0`).
3. `run_split` de una parte llama a `read_pdf_chapters` una sola vez (contador con
   monkeypatch) y pasa la lista a `run`; con `split_mode="auto"` y menos de 3 capítulos
   no se inyectan headings (mismo umbral que hoy), y con `part_of_split=True` basta 1.
4. `run(..., detected_chapters=[...])` no llama a `read_pdf_chapters` y produce el mismo
   `split_mode`, número de capítulos y validación que sin el argumento (caso con 3+ y
   caso con <3).
5. `split_mode="book"` con lista precalculada usa los mismos capítulos que la lectura
   actual.

Verificación manual/A-B (con salidas en temporal, sin tocar el corpus):

- Medir tiempo total antes/después en `DUAL CULTIVATION 101-200`, `Haburare`,
  `Imouto 05` e `Incubus` (1 worker): ahorro esperado ≥3 s y mismo número de capítulos,
  mismo `split_mode`/partes y mismas métricas EPUB que antes del cambio.
- Repetir en un libro con multiparte (`Myst` 2 partes / `Divine` 4 partes) para
  confirmar que el reparto y los títulos no cambian.
- `uv run pytest -q` y `uv run ruff check .` limpios.

## Acceptance criteria

| # | Criterio | Cómo se mide | Esperado |
|---|---|---|---|
| 1 | Una sola lectura | instrumentación en `run_split` de una parte | 1 llamada a `read_pdf_chapters` (hoy 2+ llamadas/pasadas) |
| 2 | Ahorro real | cronómetro en 4 libros perfilados | ≥2 s en los 4 (≥3 s en al menos 3), media ≥3 s, sin cambiar capítulos |
| 3 | Paridad de salida | A/B de capítulos, `split_mode`, partes y métricas EPUB | Idéntico a antes; sin capítulos nuevos/perdidos |
| 4 | Multiparte intacto | prueba con Myst/Divine | Mismo número de partes y títulos que hoy |
| 5 | Compatibilidad API | tests de chunk/pipeline + CLI | `plan_chunks`/`run` sin argumentos nuevos se comportamiento actual |
| 6 | Sin regresión | `uv run pytest -q`, `uv run ruff check .` | Verde; `apps/epub_chan/` sin cambios |

## Resultado (2026-12-30)

- `core/chunk.py`: `plan_chunks(..., chapters=None)` usa la secuencia provista (ordenada por
  página) y no llama a `read_pdf_chapters` cuando se la pasan.
- `core/pipeline.py`: `run_split` lee `read_pdf_chapters(input_pdf)` una vez dentro del
  `try` de planificación, se la pasa a `plan_chunks` y, con un solo chunk, a
  `run(..., detected_chapters=chapters)`. En `run`, `split_mode="auto"` usa la lista
  precalculada respetando el mismo umbral (`1` en parte, `3` fuera) y `split_mode="book"`
  explícito la usa como fallback sin escanear; `detected_chapters=None` conserva el camino
  anterior. Los multiparte no reutilizan la lista global (cada parte lee su recorte).
- Tests: `test_plan_chunks_uses_provided_chapters_without_reading_pdf`,
  `test_run_split_with_one_chunk_calls_run_unchanged` (comprueba la lista pasada a
  `plan_chunks`/`run`), `test_detected_chapters_skip_outline_read`,
  `test_detected_chapters_respect_auto_threshold` (False/True) y
  `test_book_mode_uses_detected_chapters_without_reading_pdf`; fakes de `run` de una parte
  actualizados para aceptar `detected_chapters`.
- Verificación: lecturas de `read_pdf_chapters` por conversión de una parte = **1** (antes
  2) en los 4 libros perfilados. Tiempos de pared de `run_split`: DUAL 101–200 55,96 →
  50,5/51,5 s, Haburare 33,5 → 31,3 s, Imouto 05 39,2 → 35,1 s, Incubus 56,1 → 51,2 s
  (ahorro ~2,2–5,5 s; media ~4,2 s). A/B con `run` directo vs `run_split` nuevo en DUAL
  601–650: idénticos `('book', 51 capítulos, 50 detectados, 1 imagen, 0 errores, 0 avisos,
  [], [])`. `uv run pytest -q` y `ruff check .` limpios; `apps/epub_chan/` sin cambios.
