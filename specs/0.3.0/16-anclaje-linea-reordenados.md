---
code: "16"
title: "Anclaje por línea para párrafos reordenados"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-12
tags: [spec, sdd, reflujo, parrafos, dedup]
affected_files:
  - src/pdf_to_epub/core/docx/geometry.py
  - src/pdf_to_epub/core/models.py
  - src/pdf_to_epub/core/docx/clean.py
  - src/pdf_to_epub/cli.py
  - tests/core/docx/test_geometry.py
  - tests/core/docx/test_clean.py
  - tests/core/test_pipeline.py
  - docs/arquitectura.md
  - docs/uso.md
  - docs/features.md
  - TODO.md
  - specs/0.3.0/00-changelog.md
---

# 16. Anclaje por línea para párrafos reordenados

## Purpose

Recuperar los párrafos que la spec 12 deja sin cortar porque pdf2docx **concatena bloques
en otro orden**: el texto está completo pero no en el orden de las líneas del PDF, así que
el mapeo secuencial falla. Objetivo: recuperar **≥30 de los 63** párrafos largos sin tocar
los 151 ya mapeados ni los controles.

## Context

Baseline de la spec 12 y diagnóstico nuevo en `reports/spec-16/unmapped-baseline.md`
(Tales Of Harem 01, commit `6ee8b70`):

- La spec 12 mapea 151 párrafos >250 chars y genera **2.105 cortes**; deja **63**
  (`geometry_skipped`) sobre un total de **214** >250 (29,4 %, no 17 %).
- **61/63 son >800 chars**, máximo 1.982. El EPUB queda en 2.561 párrafos y 35 largos.
- **No hay corrupción OCR ni duplicación**: 63/63 tienen *bag of words* ≥0,99 y 61/63 no
  repiten 12-gramas; los 2 casos son frases que existen de verdad en el libro.
- Clasificación: **58 desordenados** (39 de ellos, rotación cíclica de bloques), 3 fallan
  por la puerta de última palabra, 2 repeticiones legítimas.
- Una heurística de línea (localizar las primeras 8 palabras de cada línea del PDF dentro
  del párrafo y cortar en esos offsets, ≥70 % de líneas) recupera **36/63 con 509 cortes**,
  pero aplicada también a los 151 ya mapeados sobrecorta **+23 %** (2.589 vs 2.105): es una
  **cota superior**, no una regla. Hay que aplicarla solo a los párrafos que fallan el
  mapeo secuencial y cortar solo donde la regla B manda.
- El primer intento (anclaje con gate de cobertura 80 % + spans) recuperó solo **12/63**
  (`reports/spec-16/run-01.md`): el gate castigaba a 35 párrafos que cubren solo parte de la
  página. El rediseño por **fronteras** recupera **38/63** con 552 cortes, 3.015 párrafos y
  16 largos en la medición local.

## Proposed change

### 1. Fallback de anclaje en `core/docx/geometry.py`

- Se mantiene el camino actual (mapeo secuencial + regla B) **sin cambios**: los 151
  párrafos mapeados conservan sus 2.105 cortes exactos.
- Si el mapeo secuencial falla, se intenta **anclaje por frontera** (no por cobertura de
  página):
  1. Se calculan las fronteras de la regla B sobre las líneas del PDF de la ventana
     `página-1 .. página+1`.
  2. Para cada frontera (línea `i` → `i+1`), se toman las **últimas 6 palabras** de la
     línea `i`, normalizadas con `squash_text`, y se buscan en el texto del párrafo con
     `str.find` (tolerancia ≤1 edición solo si el exacto falla).
     - Una única ocurrencia → candidata a corte tras ella.
     - Varias ocurrencias → se intenta desambiguar con las **primeras 6 palabras de la
       línea `i+1`** (deben aparecer después); si sigue ambigua, **se descarta esa
       frontera**, no el párrafo.
  3. Los cortes aceptados se deduplican y ordenan; cada uno debe dejar ≥2 palabras a cada
     lado y el texto concatenado de los segmentos debe ser idéntico al original.
  4. Basta **una frontera válida** para recuperar el párrafo; no se exige cobertura global
     de la página (el párrafo puede cubrir solo una parte de ella, y el orden de bloques
     puede estar rotado). Si no hay ninguna, `fallback_skipped`.
- Solo se aplica a párrafos `> min_chars` (250) que fallaron el mapeo secuencial.
- Contadores nuevos en `GeometryReport`: `fallback_used`, `fallback_recovered`,
  `fallback_skipped`; `DocxCleanReport`/`ConversionReport` y resumen del CLI
  (`N paragraphs recovered from reordered blocks`, solo si `>0`).

### 2. Sin tocar el resto del pipeline

- El orden sigue: tablas → TOC → geometría (secuencial + fallback) → reflujo textual.
- Los cortes geométricos siguen siendo **barreras de fusión** (spec 12).
- `--no-geometry-reflow` desactiva todo (incluido el fallback).
- No se reordenan bloques: solo se corta en las fronteras localizadas; el texto y su orden
  dentro de cada párrafo no cambian. Si el bloque está rotado, el EPUB conserva ese orden
  (problema de pdf2docx, fuera de alcance).

### 3. Tests y docs

- `tests/core/docx/test_geometry.py`:
  - párrafo con dos bloques **intercambiados** que falla el mapeo secuencial → fallback
    recupera 1 corte y el texto concatenado no cambia;
  - frontera con **una** ocurrencia → corta; con **varias** y desambiguación por la línea
    siguiente → corta en la correcta; ambigua sin desambiguar → descarta esa frontera y
    sigue con las demás;
  - párrafo con solo 1 frontera válida de 4 → recupera 1 corte (no exige cobertura);
  - frontera cuya última palabra no aparece → no corta esa frontera;
  - párrafo ya mapeado por el camino secuencial → `fallback_used == 0` y mismos cortes;
  - corte al inicio/fin o con <2 palabras a un lado → descartado;
  - frase repetida legítima → no duplica ni pierde texto.
- `tests/core/docx/test_clean.py`: orden y propagación de contadores; `--no-geometry-reflow`
  no ejecuta fallback.
- `tests/core/test_pipeline.py`: contadores en el reporte; Tales no cambia con el flag.
- Docs: `arquitectura.md` (ampliar “Reflujo geométrico”), `uso.md` (resumen), `features.md`,
  `TODO.md`, `changelog`.

## Technical decision

- **Fallback, no reemplazo**: el mapeo secuencial es correcto y barato para el 70 % de los
  párrafos; el anclaje por frontera solo entra cuando el orden de bloques no coincide.
- **Anclar fronteras, no líneas**: exigir cobertura del 80 % de la ventana castigaba
  párrafos que cubren solo parte de la página (35 casos medidos). Solo importan las líneas
  donde la regla B marca corte; se ancla su última palabra y se desambigua con la primera
  de la línea siguiente.
- **Corte parcial permitido**: cada frontera se acepta por separado; un párrafo puede
  recuperar 1 de 4 cortes. Es preferible a no cortar nada, y la integridad se valida igual.
- **Integridad antes que cobertura**: se exige texto concatenado idéntico y ≥2 palabras a
  cada lado; si no, no se corta. Nunca se inventa texto.
- **No reordenar**: recomponer el orden de bloques es otro problema (y la spec 12 ya
  demostró que el lector tolera el orden actual); aquí solo se reparte en párrafos.

## Tests

Matriz (tab `tests`, 3 workers máximo):

| Libro | Hoy (spec 12) | Objetivo |
| --- | --- | --- |
| Tales 01 | 2.561 párrafos, 35 largos, 63 skipped | **2.850–3.200** párrafos, **≤20** largos, ≥30 de los 63 recuperados, chars ±0,2 %, nav 8 |
| Myst | 20.274 | ±2 %, 0 largos nuevos, fallback_used 0 o despreciable |
| Isekai 001–064 | 5.794 | ±2 %, 0 largos nuevos |
| My Daughter / Haburare / Trench | 2.228 / 2.693 / 356 | ±2 % / ≤+7 %, 0 largos nuevos |
| `--no-geometry-reflow` | 707 | 707 exactos |

- `extract_docx_chapters` == `split_chapters` en Tales (descontando párrafos-imagen).
- Corpus slow: solo cambia Tales; `long_paragraphs` no sube en ningún libro; baseline de la
  15 regenerado y documentado.
- `uv run pytest -q` y `uv run ruff check .` limpios.

## Acceptance criteria

| Caso | Esperado |
| --- | --- |
| Tales 01 | 2.850–3.200 párrafos; ≤20 largos; ≥30/63 recuperados; texto concatenado idéntico; chars ±0,2 %; nav 8 |
| Ya mapeados | Los 151 párrafos y 2.105 cortes de la spec 12 **no cambian** (`fallback_used` solo en los fallidos) |
| Controles | Myst/Isekai/My Daughter/Haburare ±2 %, Trench ≤+7 %, 0 largos nuevos |
| Integridad | Sin pérdida ni duplicación de caracteres; cortes descartados si <2 palabras a un lado |
| Flags | `--no-geometry-reflow` = 707; el fallback no se ejecuta |
| Reporte/CLI | `fallback_used`/`fallback_recovered`/`fallback_skipped` visibles |

- `uv run pytest -q` y `uv run ruff check .` pasan.
- Fuera de alcance: reordenar bloques, OCR (14), dedup de imágenes, tablas de Harem y
  chunking (13).

## No ejecutados / pendiente

- La recuperación exacta (38/63 en la medición local) puede bajar al validar controles e
  integridad en la matriz; el objetivo es ≥30/63.
- Revisión visual de los párrafos recuperados en Tales 01 (5–10 muestras).
- Los 2 casos de repetición legítima no se tocan.
