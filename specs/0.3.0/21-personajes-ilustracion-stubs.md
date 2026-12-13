---
code: "21"
title: "Personajes con su ilustración y stubs reales"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-13
tags: [spec, sdd, capitulos, imagenes, validacion, world-project]
affected_files:
  - src/pdf_to_epub/core/docx/headings.py
  - src/pdf_to_epub/core/validate.py
  - src/pdf_to_epub/core/text.py
  - tests/core/docx/test_headings.py
  - tests/core/test_validate.py
  - docs/arquitectura.md
  - docs/uso.md
  - docs/features.md
  - TODO.md
  - specs/0.3.0/00-changelog.md
---

# 21. Personajes con su ilustración y stubs reales

## Purpose

Cerrar los dos falsos positivos de validación de **World Project**: `Personajes` sale
`empty_chapter` porque su ilustración full-page queda en el front matter (antes del
heading) y el capítulo solo conserva el `<h1>`; `Cortesía` es un stub de 123 chars que es
texto real. Objetivo: `--strict-chapters` en verde, nav 8 y las 15 imágenes intactas.

## Context

Baseline en `reports/spec-21/worldproject-baseline.md` (commit `182fbc3`):

- World Project: nav 8/spine 11, 2.533 párrafos, 308.282 chars, 15 imágenes, 0 tablas.
  Validación: **1 error `empty_chapter: Personajes`** y **1 warning `stub: Cortesía`
  (123 chars)**.
- **Personajes (p4)**: hay una imagen full-page **1827×2573** (área 1,0) **antes** del
  `Heading 1` en el DOCX. `split_chapters` la asigna al capítulo implícito inicial
  (`chapter_0000`, front matter) y `Personajes` queda con el heading solo. El arte no se
  pierde (15 imágenes), está en el capítulo equivocado.
- **Cortesía (p198)**: 123 chars reales de agradecimiento al grupo de traducción; no es un
  capítulo falso. El warning viene del umbral `STUB_MAX_CHARS = 200` de la spec 13.
- Otros libros con etiquetas (`Haburare Extra 1/2`, `Arco 5 Extra: Kimberley`) no tienen
  imágenes antes del heading y no se ven afectados.

## Proposed change

### 1. El heading de una etiqueta se coloca antes de sus imágenes de apertura

- En `docx/headings.py`, al inyectar/anclar un heading cuyo título es una **etiqueta de
  sección** (`_LABEL_RE`: `Personajes`, `Cortesía`, `Sinopsis`, `Extra`…):
  - si el párrafo del título está precedido, **en el mismo grupo de página**, solo por
    párrafos que contienen una imagen y ningún texto;
  - insertar el heading **antes** de esos párrafos (en vez de antes del párrafo del
    título), de modo que la imagen quede dentro del capítulo nuevo;
  - si el párrafo del título queda vacío tras mover el texto al heading, se elimina; si
    tenía prefijo/sufijo, se conserva como hoy.
- **Solo para etiquetas de sección**: no se reordena el arte de capítulos normales (una
  portadilla ilustrada antes de `Capítulo N` mantiene su orden actual), para no cambiar el
  diseño del resto del corpus.
- Funciona con headings inyectados por outline/tipografía/patrón y respeta las barreras de
  `w:sectPr` (no cruza de página).

### 2. Umbral de stub más realista

- `validate.STUB_MAX_CHARS` pasa de **200 a 100**: `Cortesía` (123) deja de ser warning;
  un capítulo con <100 chars sigue avisando. No cambia errores ni `empty_chapter`.
- No se exime por etiqueta: el umbral bajo ya cubre el caso real.

### 3. Tests y docs

- `tests/core/docx/test_headings.py`:
  - DOCX con `[imagen][párrafo "Personajes"]` en la misma página → heading antes de la
    imagen; el capítulo resultante contiene la imagen (split integrado);
  - `[imagen][párrafo "Capítulo 2"]` → orden intacto (no es etiqueta);
  - etiqueta con prefijo/sufijo de texto → se conserva el texto y la imagen queda antes
    del heading;
  - imagen en otra página/sectPr → no se mueve; heading sin imágenes → igual que hoy.
- `tests/core/test_validate.py`: 99 chars → warning; 123 (`Cortesía`) → sin warning;
  capítulo vacío sigue error; `--strict-chapters` sin fake stub.
- Docs: `arquitectura.md` (anclaje de headings/etiquetas, umbral de stub), `uso.md`,
  `features.md`, `TODO.md`, `changelog`.

## Technical decision

- **Solo etiquetas**: mover el heading antes de imágenes en capítulos normales cambiaría
  el diseño de muchas novels (arte antes del título). La etiqueta de sección
  (`Personajes`) es una apertura de sección donde el arte pertenece al capítulo.
- **Mismo grupo de página**: no se mueve arte de la página anterior; se usan los grupos
  `sectPr` de `docx/pages.py`/`headings`.
- **No crear un capítulo vacío**: la imagen pasa al capítulo de la etiqueta y el
  `empty_chapter` desaparece sin tocar `split_chapters`.
- **Umbral 100, no exención**: 123 chars es contenido real; 100 sigue detectando stubs de
  una línea sin inventar reglas por título.
- **Cortesía no se fusiona**: es una sección real; solo deja de avisar.

## Tests

Matriz (tab `tests`):

| Libro | Hoy | Objetivo |
| --- | --- | --- |
| World Project | nav 8, `Personajes` vacío, `Cortesía` stub | nav 8, **Personajes con su imagen**, `Cortesía` sin warning, 15 imágenes, chars iguales; `--strict-chapters` exit 0 |
| Haburare | 10/9, Extra 1/2/Epílogo | sin cambios |
| Arco 5 | 29 nav, Extra: Kimberley | sin cambios |
| Assassin / Tales / Harem | — | sin cambios (no son etiquetas con imagen) |
| Corpus slow | — | solo World Project cambia en distribución de imagen; baseline regenerado; 0 diffs |

- `uv run pytest -q` y `uv run ruff check .` limpios.

## Acceptance criteria

| Caso | Esperado |
| --- | --- |
| World Project | `Personajes` contiene la ilustración p4; `empty_chapter` 0; `Cortesía` sin stub; nav 8, 15 imágenes, chars ±0,1 % |
| `--strict-chapters` | exit 0 en World Project |
| Haburare / Arco 5 | etiquetas y nav intactos |
| Capítulos normales | orden imagen→título sin cambios |
| Stub | <100 warning; 123 sin warning; vacío sigue error |

- `uv run pytest -q` y `uv run ruff check .` pasan.
- Fuera de alcance: mover arte de capítulos normales, Imouto `Epílogo` duplicado, tablas
  1×3, TOC anidado y OCR.

## No ejecutados / pendiente

- Regla no implementada; la matriz reconvertirá World Project y los controles con
  etiquetas (Haburare, Arco 5) y verificará `--strict-chapters`.
- Revisión visual de la página de `Personajes` (arte y título) en el EPUB.
- Si otra novela tiene una etiqueta con arte en otra página, no se moverá (limitación
  documentada).
