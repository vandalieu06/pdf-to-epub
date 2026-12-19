---
code: "26"
title: "Troceo con margen y capítulos detectados en partes cortas"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-19
tags: [spec, sdd]
affected_files:
  - src/pdf_to_epub/core/chunk.py
  - src/pdf_to_epub/core/config.py
  - src/pdf_to_epub/core/pipeline.py
  - tests/core/test_chunk.py
  - tests/core/test_pipeline.py
  - docs/arquitectura.md
  - docs/uso.md
  - docs/features.md
  - specs/0.3.0/00-changelog.md
  - TODO.md
---

# 26 — Troceo con margen y capítulos detectados en partes cortas

## Purpose

1. Que el troceo automático solo se active en libros **de verdad largos**: hoy un libro de 101
   o 112 capítulos se parte en 2 EPUB (100+1, 100+12), incómodo de leer; con un margen de 30
   sobre el máximo de 100 (no dividir hasta superar 130) quedan en un solo EPUB.
2. Que una **parte** generada por `run_split` conserve como capítulos (con `<h1>` y entrada en
   el nav) los capítulos que el detector del PDF encuentra en su porción aunque sean menos de
   3 (protección para futuros libros con una parte final corta).

## Context

- La spec 17 fija el troceo por defecto a **100 capítulos** (`plan_chunks`, `max_chapters=100`):
  divide si el presupuesto de capítulos supera 100. En el corpus eso parte también libros que
  caben de sobra en un EPUB: Myst (101), Descent C001–100 (102), Isekai 525–630 y 631–741
  (107/112). El usuario pidió dejarlos en un solo EPUB y reservar el troceo para libros largos
  (margen de 10–30); decisión: **se mantiene `100` como máximo por parte y se añade un margen
  de 30** (no dividir hasta superar 130). Divine (400 caps) sigue partiéndose.
- Reconversión completa del corpus (2026-12-19, `reports/reconversion/2026-12-19-full.md`) y
  diagnóstico (`reports/reconversion/2026-12-19-descent-diagnosis.md`): al partir,
  **Descent C001–100** y **C101–200** dejan en la parte 2 un solo `chapter_0000.xhtml` sin
  `<h1>` y nav solo con `… — Parte 2`; `C99 - La Asociación Murim (3)`, `C100 - Rendición (1)`
  y `C200 - Emboscada (3)` quedan como `<p><strong>` y fuera del nav (texto conservado).
  - Causa: `run_split` convierte cada parte con `split_chapters=0` pero `split_mode="auto"`;
    en `run`, con `auto`, `detected = candidates if len(candidates) >= 3 else []` descarta las
    2 (C99/C100) o 1 (C200) detecciones del slice; `resolve_split_mode("auto", ...)` resuelve
    a `book`, pero el fallback `elif options.split_mode == "book"` no corre y
    `inject_missing_headings` no se llama. El reconocedor textual de `split.py` no cubre el
    patrón `C99 -`.
  - Control: con `--no-split` el libro completo sí produce `C99`/`C100`/`C200` con `<h1>`;
    `Isekai 631–741` parte limpio porque sus títulos `Capítulo N:` sí casan con `_CHAPTER_RE`.
- `plan_chunks` corta bien (la parte 2 empieza en la página de C99/C200); el problema es el
  umbral de detección en la parte.
- Validación run-01: al reconvertir con `--force` un libro antes partido que ahora da **un
  solo chunk**, `run_split` sale por `if len(chunks) <= 1: return [run(options)]` **antes** de
  limpiar los `base.partNN.epub` obsoletos (la limpieza vive solo en la rama multiparte). El
  EPUB único es correcto (C99/C100/C200 con `<h1>` y nav completos), pero quedan `part01/02`
  viejos al lado y `measure_corpus` prioriza las partes sobre el EPUB plano.

## Proposed change

### A. Margen de troceo (`core/chunk.py`)

1. Nueva constante `SPLIT_MARGIN = 30` (documentada): el margen se suma al `max_chapters` solo
   para decidir si el libro se parte:
   `if sum(budget) <= max_chapters + SPLIT_MARGIN and (max_pages <= 0 or page_count <=
   max_pages):` → un solo rango.
2. El bucle de troceo no cambia: cuando se parte, las partes siguen teniendo hasta
   `max_chapters` capítulos (greedy actual; Divine 400 → 4 partes de 100). `max_chapters <= 0`
   sigue desactivando el troceo. El margen aplica también a un `--split-chapters N`
   explícito (se documenta; `--split-chapters 0`/`--no-split` lo desactiva todo).

### B. Capítulos detectados en partes cortas (`core/config.py`, `core/pipeline.py`)

3. `ConversionOptions`: campo interno `part_of_split: bool = False` (no se expone en CLI ni en
   la web; solo lo usa `run_split`).
4. `run_split`: añade `"part_of_split": True` a `part_options` de cada parte.
5. `run`: en la rama `options.split_mode == "auto"`, el umbral de `detected` pasa a ser
   `minimum = 1 if options.part_of_split else 3` y
   `detected = candidates if len(candidates) >= minimum else []`.
6. Todo lo demás igual: orden `read_pdf_chapters(allow_hidden=False)` y luego
   `allow_hidden=True`; `resolve_split_mode`; `inject_missing_headings(...,
   textual_headings=False)`; fallback `options.split_mode == "book"`; `split_chapters(0)` de la
   parte. No se toca `_CHAPTER_RE` de `split.py` ni la validación.

### C. Limpieza de partes obsoletas al volver a EPUB único (`core/pipeline.py`)

7. En `run_split`, la limpieza con `--force` de `base.partNN.epub` (patrón actual
   `^<stem>\.part\d{2}\.epub$`, más sus `.tmp`) se ejecuta **antes** del early return
   `if len(chunks) <= 1`, no solo en la rama multiparte: reconvertir un libro antes partido a
   un solo EPUB debe dejar solo el EPUB plano. Sin `--force` no se borra nada (el
   comportamiento de error si existe la base sigue igual). El bloque duplicado de la rama
   multiparte se retira.

## Technical decision

- **Margen**: se mantiene `100` como tamaño de parte (cambio mínimo frente a la 17, sin tocar
  defaults de CLI/web) y se tolera hasta 130 entradas antes de partir; un libro que cabe en un
  EPUB no se parte aunque pase de 100 por poco. `--split-chapters 0` sigue siendo la vía para
  forzar una sola salida.
- **Umbral en partes**: el `>=3` de `auto` protege de 1–2 falsos positivos del detector por
  patrón en libros normales; dentro de una parte de `run_split` el corte ya salió de ese mismo
  detector y el slice empieza en un capítulo, así que aceptar `>=1` ahí es seguro y no cambia
  `--no-split` ni `auto` fuera de partes. Se descarta forzar `split_mode="book"` en las partes
  (cambiaría `resolve_split_mode` y la normalización de todas las partes) y ampliar
  `_CHAPTER_RE` con `C99 -` (superficie de falsos positivos innecesaria).
- Con el margen, Descent C001–100, C101–200, Myst e Isekai 631–741 dejan de partirse y el
  bloqueo desaparece en el corpus; B queda como protección de las partes cortas (p. ej. un
  libro de 402 capítulos → 100+100+100+100+2).

## Affected files

- `src/pdf_to_epub/core/chunk.py` — `SPLIT_MARGIN = 30` y condición de un solo rango.
- `src/pdf_to_epub/core/config.py` — `ConversionOptions.part_of_split`.
- `src/pdf_to_epub/core/pipeline.py` — marcar la parte y umbral 1/3 en `auto`.
- `tests/core/test_chunk.py` — fronteras 130/131 (y ajustar las de 100/101 que cambian).
- `tests/core/test_pipeline.py` — `part_of_split` y umbral en partes.
- `docs/arquitectura.md`, `docs/uso.md`, `docs/features.md` — troceo con margen de 30 y
  detección en partes.
- `specs/0.3.0/00-changelog.md` y `TODO.md`.

## Tests

`tests/core/test_chunk.py`:

1. Libro con 101 entradas → **1 chunk** (antes 2); 130 → **1 chunk**.
2. Libro con 131 entradas → **2 chunks** (100 + 31).
3. Divine (400, mixto Sinopsis + numerados) → sigue en **4 chunks** de 100.
4. `max_chapters=0` sigue dando 1 chunk; actualizar los tests de frontera de la 17 que asuman
   corte a 101.

`tests/core/test_pipeline.py` (mocks ya usados en `test_run_split*`):

5. `auto` + `part_of_split=True` + 2 detectados → `pdf_chapters=2`, se llama a
   `inject_missing_headings` y el report lo refleja.
6. `auto` + `part_of_split=False` + 2 detectados → se descartan (comportamiento actual).
7. `auto` + `part_of_split=True` + 0 detectados → sin cambios.
8. `run_split` pasa `part_of_split=True` (y `split_chapters=0`) en todas las partes.
9. `split_mode="book"`/`"webnovel"` explícitos no cambian en partes.
10. `run_split` con un solo chunk y `--force`: si existían `base.part01.epub`/`base.part02.epub`
    se eliminan y queda solo `base.epub`; sin `--force` no se borran.

Verificación completa (tester, tras aprobación):

- `uv run pytest -q`, `uv run ruff check .`.
- Reconversión con `--force` de los libros afectados por el margen: **Descent C001–100,
  C101–200 y C201–244**, **Myst**, **Isekai 525–630**, **Isekai 631–741** y **Divine** (4
  partes, control):
  - Descent C001–100 y C101–200: un solo EPUB (sin `.partNN`), nav 103 y 102, `C99`/`C100` y
    `C200` con `<h1>` y en el nav; sin restos de `part02` viejos en `output/`.
  - Myst 101, Isekai 525–630 (107) e Isekai 631–741 (112): un solo EPUB; nav/spine/tablas de
    su baseline; sin `partNN`.
  - Divine: sigue en 4 partes de 100; sin cambios frente al baseline.
  - `--split-chapters 2` sobre un libro de ≥3 capítulos cortos: parte como hoy (no hay margen
    negativo) y sus partes conservan `<h1>`/nav (prueba de B con parte final de 1–2 caps si
    aplica; si no, basta el unitario).
- Corpus: regenerar la medición; diffs esperados = los 73 de la reconversión (clases
  explicadas) con los libros antes partidos ahora como EPUB único; 0 invariantes; actualizar el
  baseline local, guardar el anterior y dejar el slow en **0 diffs / 0 invariantes**.

## Acceptance criteria

| # | Criterio | Cómo se mide | Esperado |
|---|---|---|---|
| 1 | 101–130 capítulos no se parte | `plan_chunks` + EPUB de Myst/Descent | 1 archivo único, sin `.partNN` |
| 2 | >130 sí se parte y a ≤100 | `plan_chunks` (131 → 100+31) | 2 chunks |
| 2b | Reconvertir a único con `--force` limpia partes viejas | `output/` tras Descent/Myst/Isekai | quedan solo los EPUB planos; 0 `.partNN` obsoletos |
| 3 | Divine sigue en 4 partes | EPUB Divine | 4 partes de 100, nav 401 |
| 4 | Descent sin pérdida de capítulos | EPUB Descent C001–100 / C101–200 | C99/C100/C200 con `<h1>` y entrada en nav; nav 103/102 |
| 5 | Parte corta conserva capítulos | tests unitarios + (si se da) matriz | `pdf_chapters >= 1` inyecta headings en partes |
| 6 | Sin regresión fuera del troceo | corpus slow | 0 invariantes; diffs solo de libros antes partidos; baseline actualizado |
| 7 | Suite y lint | `pytest -q`, `ruff check .` | Verde, sin nuevos skips |

## No ejecutados (al redactar esta spec)

- Conversiones, corpus y `pytest`: los hará el tester tras la aprobación.
- El baseline sigue sin actualizarse (204.930 B sha `1b92335e…`); se fijará al cerrar esta spec
  con el diff completo de la reconversión + este cambio ya revisado.

## Cómo verificarlo a mano

- `output/Myst…epub`: debe haber **un solo** EPUB (no `part01`/`part02`).
- `output/Divine…`: siguen `part01`–`part04`.
- `Descent of the Demon God - C001-100.epub`: un solo archivo y en el nav `C99 - La Asociación
  Murim (3)` y `C100 - Rendición (1)` como capítulos.
