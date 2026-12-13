---
code: "19"
title: "Headers repetidos en tablas 1×1"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-13
tags: [spec, sdd, tablas, headers, assassin]
affected_files:
  - src/pdf_to_epub/core/docx/clean.py
  - tests/core/docx/test_clean.py
  - tests/core/test_pipeline.py
  - docs/arquitectura.md
  - docs/uso.md
  - docs/features.md
  - TODO.md
  - specs/0.3.0/00-changelog.md
---

# 19. Headers repetidos en tablas 1×1

## Purpose

Eliminar los headers de página que pdf2docx deja como **tablas 1×1 de texto** repetidas
(Assassin: 252 veces `ASSASSIN`) sin tocar tablas de datos, notas únicas ni tablas con
imágenes. Assassin debe pasar de **255 a 3 tablas** (las 1×3 de datos) y conservar texto,
imágenes, capítulos y nav.

## Context

Baseline en `reports/spec-19/assassin-headers-baseline.md` (commit `e0c6126`):

- **Assassin**: 253 p, nav 21/spine 24, 3.747 párrafos, 356.132 chars, 14 imágenes. DOCX:
  256 tablas = **252 1×1 `ASSASSIN`** + 1 anidada + **3 1×3 de datos** (`Maurey`, `Rey
  Randolf` ×2, con imágenes). No hay otros textos repetidos (solo `Rey Randolf` ×2).
- El header `ASSASSIN` está en el PDF en **x119–184, y70–84**, centro **9,14 %** de la
  página; la banda del detector (spec 02) es 8 % por centro, así que **no se redacta** y
  pdf2docx lo convierte en una tabla 1×1 por página. Con margen 9,5 % sí se detectaría
  (253 páginas), pero es un cambio global de margen con riesgo para todo el corpus.
- **Corpus**: solo Assassin repite tablas 1×1 de texto; NGNL e Isekai tienen 1 tabla 1×1
  única (nota/título), Harem 0, Myst/Tales 0. La regla no afecta a los demás.
- **Deuda aparte**: el capítulo `Personajes principales…` (outline p252) está absorbido en
  un párrafo de `Palabras Del Autor`; existe en el cuerpo pero falta en el nav. No es un
  header y queda fuera de esta spec.

## Proposed change

### Regla en `repair_false_tables` (`core/docx/clean.py`)

- Antes/después de las reglas de la 10/18, se calcula el **fingerprint** (texto normalizado
  con dígitos → `#`, minúsculas, sin acentos) de cada tabla **1×1 de solo texto**:
  - una fila × una columna, sin imágenes (`w:drawing`/`w:pict`/`w:object`), sin tabla
    anidada, sin celdas combinadas y con estilo vacío/`None`;
  - texto ≤80 caracteres tras `normalize_text`.
- Si el fingerprint aparece en **≥5 tablas 1×1** del documento (o ≥50 % de las páginas con
  tabla; se usa el mayor), se consideran headers repetidos y **se eliminan todas** las
  tablas de ese fingerprint.
- Se conservan: tablas 1×1 únicas (NGNL/Isekai), tablas con imagen/anidada/estilo, 1×N y
  cualquier tabla con más de una fila o columna.
- `--keep-tables` desactiva todo; `repaired_tables` suma las eliminadas.

### Tests y docs

- `tests/core/docx/test_clean.py`:
  - 6 tablas 1×1 con `ASSASSIN` → todas eliminadas; una 1×1 única → conservada;
  - 6 tablas 1×1 con texto repetido pero **con imagen** → conservadas;
  - repetidas con tabla anidada, celdas combinadas o estilo → conservadas;
  - 1×3 de datos (Maurey/Randolf) → conservadas; 2 textos repetidos distintos → cada
    fingerprint por separado;
  - texto >80 chars repetido → conservado; `--keep-tables` → nada cambia.
- `tests/core/test_pipeline.py`: `--keep-tables` conserva las 252 (fixture sintético).
- Docs: `arquitectura.md` (Reparación de tablas), `uso.md`, `features.md`, `TODO.md`,
  `changelog`.

## Technical decision

- **Regla documental, no margen global**: subir `DEFAULT_MARGIN` a 9,5 % arreglaría el PDF,
  pero cambiaría la detección de headers en todo el corpus; el riesgo no compensa. La tabla
  1×1 repetida es una firma local y segura.
- **Repetición + forma**: se exige 1×1, texto corto, sin imagen/anidada/estilo y ≥5
  apariciones; cualquier tabla real o nota única queda fuera.
- **Fingerprint con dígitos normalizados**: cubre headers con número de página o capítulo
  variable sin borrar tablas distintas.
- **Assassin esperado: 3 tablas** (las 1×3 de datos); el texto del header desaparece con
  sus 252 párrafos y **2.016 chars** exactos (252 × 8), sin tocar texto real.
- **La deuda de `Personajes principales…` no se toca**: es detección de capítulo/nav, no un
  header.

## Tests

Matriz (tab `tests`):

| Libro | Hoy | Objetivo |
| --- | --- | --- |
| Assassin | 255 tablas, 3.747 párrafos, 356.132 chars, 14 imágenes | **3 tablas** (1×3), **3.495 párrafos** (252 `<p>` de header eliminados), **354.116 chars** (−2.016 = 252×8), 14 imágenes, nav 21/spine 24 |
| Assassin `--keep-tables` | 255 | **256** crudas (DOCX crudo: 252 + anidada + 3) |
| Harem | 0 | 0 (sin cambios) |
| Isekai 525–630 | 72 | 72 de datos intactas |
| Arco 2 | 1 | 1 (27×3) |
| NGNL/Isekai 1×1 única | 4 | conservadas |
| Corpus slow | — | solo Assassin cambia (tablas/chars); baseline regenerado; 0 diffs |

- `uv run pytest -q` y `uv run ruff check .` limpios.
- 0 cambios de nav/capítulos/imágenes en Assassin; `Personajes principales…` sigue missing
  (documentado).

## Acceptance criteria

| Caso | Esperado |
| --- | --- |
| Assassin | 255 → **3 tablas** 1×3; 3.495 párrafos, 354.116 chars, nav 21/spine 24, 14 imágenes |
| `--keep-tables` | 256 tablas crudas |
| Harem / Isekai / Arco 2 | 0 / 72 / 1 tablas, sin cambios |
| Regla | Solo elimina 1×1 de texto repetido (≥5), corto, sin imagen/anidada/estilo |
| Deuda missing | `Personajes principales…` sigue fuera del nav; no se toca |

- `uv run pytest -q` y `uv run ruff check .` pasan.
- Fuera de alcance: cambiar el margen global a 9,5 %, recuperar el capítulo missing, tablas
  1×3 de Imouto, headers multilínea con imágenes y el resto del corpus.

## No ejecutados / pendiente

- Regla implementada y validada; la matriz reconvirtió Assassin y midió los controles sin
  reconvertir.
- El margen 9,5 % se probó en solo lectura (detecta el header); no se adopta.
- `Personajes principales…` es un falso positivo de pattern en la nota del autor
  (`chapter_0021`), no un capítulo perdido; queda como deuda aparte.
- Revisión visual de Assassin tras quitar los headers.
