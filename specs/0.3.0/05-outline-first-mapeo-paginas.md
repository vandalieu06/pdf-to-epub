---
code: "05"
title: "Outline primero y mapeo de páginas robusto"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-06
tags: [spec, sdd, capitulos, outline, docx]
affected_files:
  - src/pdf_to_epub/core/pipeline.py
  - src/pdf_to_epub/core/pdf/chapters.py
  - src/pdf_to_epub/core/docx/headings.py
  - src/pdf_to_epub/core/docx/reflow.py
  - tests/core/pdf/test_chapters.py
  - tests/core/docx/test_headings.py
  - tests/core/docx/test_reflow.py
  - tests/core/test_pipeline.py
  - docs/arquitectura.md
  - docs/features.md
  - specs/0.3.0/00-changelog.md
---

# 05. Outline primero y mapeo de páginas robusto

## Purpose

Usar el **outline del PDF como fuente de verdad** cuando existe, anclar cada capítulo en la
página correcta (aunque el outline venga desfasado ±1), excluir las páginas de índice del
troceado y evitar que el reflujo rompa el mapa página→sección del DOCX.

## Context

El pipeline decide `book`/`webnovel` por el número de headings del DOCX, no por la calidad
del outline, y el anclaje asume que la página del outline es exacta y que el reflujo no
altera las secciones. Los casos reales:

- **Myst, Might, Mayhem**: outline de **101 entradas L1** correcto, pero `auto` elige
  `webnovel` por los headings de 18 pt del DOCX → solo **41 capítulos**. Con outline-first
  serían los 101.
- **My Daughter Left the Nest**: outline de 23 entradas (19 L1 + 4 L2), pero apunta
  **+1 página** (dice 16 y el título está en la 15) → `book` inyecta en la página siguiente:
  **30 capítulos para ~16 reales**, con duplicados y orden roto (6,7,6,7…).
- **My quiet blacksmith**: outline de 9 entradas L1 correcto. El reflujo fusiona párrafos a
  través de un `w:sectPr` y `_pages()` subcuenta páginas; las inyecciones caen en la página
  equivocada: C2/C3/C4 duplicados y las 3 últimas entradas fundidas en el último capítulo.
- **El problema de los Tres Cuerpos**: outline de 42 entradas (7 L1 + 35 L2). `book` solo usa
  L1 → 7 capítulos; hoy salen 5. La jerarquía L2 queda para una spec posterior.
- **Volumen 1 World Project**: sin outline, `_read_hidden` confunde las páginas de índice y
  devuelve **198 capítulos falsos**.
- **Divine_E...of_Death** (0 outline) y **Descent** (`C1 - Título`) no se arreglan aquí:
  necesitan detección tipográfica/patrones y validación (specs 06/07/12).

## Proposed change

1. `src/pdf_to_epub/core/pipeline.py`:
   - antes de `resolve_split_mode`, leer solo el outline
     (`read_pdf_chapters(input_pdf, allow_hidden=False)`);
   - si `split_mode == "auto"` y el outline tiene **≥ 3 entradas L1**, forzar `book`;
   - si el usuario pasa `--split-mode book|webnovel` explícito, respetarlo siempre.
2. `src/pdf_to_epub/core/pdf/chapters.py`:
   - `_read_outline`: **no deduplicar por página**; dos capítulos pueden empezar en la misma
     página y el anclaje por título ya sabe distinguirlos;
   - `_read_hidden`: ignorar páginas de índice/TOC; añadir `is_toc_page(page) -> bool` con
     ≥3 líneas `puntos guía + página` o un encabezado tipo `Tabla de contenido`/`Índice`;
   - el outline sigue mandando sobre `_read_hidden`.
3. `src/pdf_to_epub/core/docx/reflow.py`:
   - no fusionar párrafos a través de un `w:sectPr`: si `previous` o `current` termina una
     sección, es una barrera. Así `_pages()` sigue viendo una sección por página y el mapa
     no se desplaza.
4. `src/pdf_to_epub/core/docx/headings.py`:
   - buscar el título en la página del outline y, si no aparece, en **±1 página** (cubre el
     desfase +1 de My Daughter);
   - si aparece en varias, preferir la página más cercana y la primera coincidencia;
   - si no aparece en ninguna, mantener el fallback al inicio de página **solo** si la página
     no es un TOC y no tiene otro heading; si la página es TOC, no inyectar;
   - no inyectar si el título ya es un `Heading 1`.
5. `src/pdf_to_epub/core/epub/split.py`:
   - en modo `book`, descartar capítulos **sin cuerpo** cuyo título coincide con el
     anterior o el siguiente (stubs que deja el PDF al repetir la misma línea de título,
     como Myst).
6. Tests nuevos/ajustados:
   - `test_chapters.py`: outline con varias entradas en la misma página; `is_toc_page` con
     puntos guía; `_read_hidden` no devuelve capítulos de una página TOC.
   - `test_reflow.py`: un párrafo con `w:sectPr` actúa de barrera y no se fusiona con el
     siguiente; el número de secciones se conserva.
   - `test_headings.py`: outline +1 → el heading se ancla en la página anterior; título no
     encontrado en página TOC → no se inyecta; dos títulos en la misma página.
   - `test_pipeline.py`: PDF con outline y ≥20 headings en DOCX → `report.split_mode ==
     "book"` y `pdf_chapters` = entradas del outline; `--split-mode webnovel` explícito se
     respeta.
   - `test_split.py`: en `book`, un capítulo vacío con el mismo título que el siguiente se
     descarta.
7. Documentación viva: `docs/arquitectura.md` (modos y anclaje) y `docs/features.md`.

## Technical decision

- **El outline manda.** Es la señal más fiable y ya trae título y página; el conteo de
  headings del DOCX solo debe decidir cuando no hay outline.
- **±1 página, no remapeo global.** Los desfases observados son de una página; buscar en la
  vecindad es suficiente y evita introducir una tabla de corrección frágil.
- **Barrera de sección.** El `w:sectPr` marca el final de una página; fusionar texto a
  través de él destruye el mapa. Preferimos dejar un párrafo partido a desplazar capítulos.
- **TOC no es contenido de capítulo.** Las páginas de índice se detectan por puntos guía y
  se excluyen de la detección; su formato legible ya lo resuelve la spec 04.
- **Jerarquía L2 fuera de alcance.** Tres Cuerpos se quedará en 7 capítulos L1 hasta la spec
  de jerarquía; es una mejora parcial, no una regresión.
- **Modo explícito intocable.** Si el usuario fuerza `webnovel`, no se cambia a `book`.
- **Stubs vacíos fuera.** Algunos PDF repiten la línea del título; eso genera un capítulo
  vacío justo antes del real. En `book` se descarta el vacío cuando comparte título con un
  vecino con cuerpo; el capítulo real se conserva.

## Affected files

- `src/pdf_to_epub/core/pipeline.py`
- `src/pdf_to_epub/core/pdf/chapters.py`
- `src/pdf_to_epub/core/docx/headings.py`
- `src/pdf_to_epub/core/docx/reflow.py`
- `src/pdf_to_epub/core/epub/split.py`
- `tests/core/pdf/test_chapters.py`, `tests/core/docx/test_headings.py`,
  `tests/core/docx/test_reflow.py`, `tests/core/epub/test_split.py`,
  `tests/core/test_pipeline.py`
- `docs/arquitectura.md`, `docs/features.md`
- `specs/0.3.0/00-changelog.md`

## Tests

- Outline con 3+ entradas L1 y DOCX con ≥20 headings → `auto` resuelve `book`.
- `--split-mode webnovel` explícito → se respeta aunque haya outline.
- Outline con página N+1 y título en N → el heading queda en N, sin duplicar el capítulo.
- Dos capítulos en la misma página → ambos se detectan y se anclan a su título.
- Reflujo con `w:sectPr` entre dos párrafos → no se fusionan; el número de secciones no baja.
- Página TOC con puntos guía → `_read_hidden` no genera capítulos desde ella.
- Título no encontrado en página TOC → no se inyecta en el inicio de página.
- Capítulo vacío con el mismo título que el siguiente → se descarta en `book`.
- `uv run pytest -q` y `uv run ruff check .` pasan.

## Acceptance criteria

- **Myst, Might, Mayhem**: usa el outline y elimina los stubs repetidos: **106** capítulos
  (antes 41), de los cuales 101 son del outline + front matter + 4 títulos sucios que se
  normalizan en otra spec; **0 duplicados** exactos.
- **My Daughter Left the Nest**: se elimina el desfase de páginas y el orden roto (antes 30
  capítulos); el `Epílogo` repetido que existe en el PDF queda para normalización de títulos.
- **My quiet blacksmith**: 9 capítulos de contenido (Prólogo, C1–C4, Epílogo, Historia I/II,
  Agradecimientos) + front matter, sin C2/C3/C4 duplicados.
- **Tres Cuerpos**: 7 capítulos L1 (antes 5) + front matter; los 35 L2 quedan para la spec de
  jerarquía.
- **Volumen 1 World Project**: `_read_hidden` ya no inventa capítulos desde el TOC.
- **Divine** y **Descent** no cambian en esta spec (sin outline; specs 06/07/12).
- `uv run pytest -q` y `uv run ruff check .` pasan.
