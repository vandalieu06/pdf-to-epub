---
code: "13"
title: "Validación de capítulos antes de publicar"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-12
tags: [spec, sdd, validacion, capitulos, toc]
affected_files:
  - src/pdf_to_epub/core/validate.py
  - src/pdf_to_epub/core/errors.py
  - src/pdf_to_epub/core/models.py
  - src/pdf_to_epub/core/pipeline.py
  - src/pdf_to_epub/core/config.py
  - src/pdf_to_epub/cli.py
  - tests/core/test_validate.py
  - tests/core/test_pipeline.py
  - tests/test_cli.py
  - docs/arquitectura.md
  - docs/uso.md
  - docs/features.md
  - TODO.md
  - specs/0.3.0/00-changelog.md
---

# 13. Validación de capítulos antes de publicar

## Purpose

Detectar **antes de escribir el EPUB** que faltan capítulos, que la numeración tiene saltos
o duplicados, que hay stubs (solo título) o que pdf2docx ignoró páginas. Avisar siempre y
bloquear con `--strict-chapters`. Es la capa que convierte una corrupción silenciosa
(Divine: 400 capítulos declarados, 368 emitidos) en un mensaje accionable.

## Context

- **Divine** (`Divine_E...of_Death 1 - 400.pdf`): 1.551 páginas, 400 capítulos declarados,
  EPUB actual con **401 nav** y 22.142 párrafos. Históricamente la matriz 07 midió
  **368 reportados vs 400**, 24 stubs del índice y 56 fusionados; las specs 07/08 lo
  arreglaron en parte, pero hoy **no hay ninguna comprobación** que lo garantice.
- **Harem Bandit**: 185 páginas y **1 capítulo**; hoy sale un EPUB válido pero el usuario
  no recibe ninguna señal de que la detección falló.
- **DUAL 801–850**: 50 capítulos; un número corrupto (`Capítulo 826` sin dos puntos) ya se
  normalizó, pero no se comprueba que la secuencia 801–850 esté completa.
- **pdf2docx `ignored_pages`** se avisa por CLI, pero no entra en el reporte estructurado
  ni condiciona el resultado.
- `split_chapters` ya cuenta capítulos y descarta stubs en `webnovel`, pero no compara con
  el outline ni detecta huecos; `ConversionReport` solo expone `chapters`.
- El corpus de la 15 mide nav/duplicados/párrafos **a posteriori**; esta spec valida
  **durante** el pipeline, antes de `build_epub`.
- **Chunking**: 13 y el troceo se separan. El troceo necesita primero saber qué rangos
  cubre cada parte y validar cada una; fusionar EPUB/nav es un cambio distinto (imágenes,
  OPF y renumeración). Pasa a la **spec 17**, con esta como dependencia.

## Proposed change

### 1. Validador (`core/validate.py`, nuevo)

- `ChapterIssue(severity: "warning"|"error", kind, detail, title=None, number=None)`.
  `kind` ∈ `missing_chapter`, `number_gap`, `number_duplicate`, `number_order`,
  `duplicate_title`, `stub`, `empty_chapter`, `ignored_pages`, `outline_mismatch`.
- `ValidationReport(issues, checked_chapters, expected, missing_numbers, stub_titles,
  ignored_pages)` con `errors`/`warnings` y `ok`.
- `validate_chapters(chapters, pdf_chapters, *, page_count, ignored_pages, mode)`:
  1. **Cobertura de outline** (solo `book` con `pdf_chapters`): normaliza títulos con
     `squash_text`; cada entrada del outline debe existir como capítulo. Faltantes →
     `missing_chapter`; capítulos que no están en el outline y no son front matter
     (`in_toc=False`) → `outline_mismatch` (warning).
  2. **Numeración**: extrae `Capítulo N` de los títulos (`chapter_number`). Si ≥20 capítulos
     y ≥80 % numerados, calcula `min..max`: huecos → `number_gap` (error si el hueco es un
     rango contiguo de ≤5 números; warning si es mayor), duplicados → `number_duplicate`,
     orden no creciente → `number_order`.
  3. **Títulos**: duplicados normalizados → `duplicate_title` (warning; en `webnovel` ya se
     colapsan).
  4. **Stubs**: capítulo con título y cuerpo de texto `< 200` chars y sin imagen/tabla →
     `stub` (warning); sin texto ni objetos → `empty_chapter` (error).
  5. **Estructura**: toda entrada del nav debe tener `chapter_*.xhtml` (error); el primer
     capítulo implícito debe ser `in_toc=False` (warning).
  6. **Páginas ignoradas**: `ignored_pages` no vacío → `ignored_pages` (error; son páginas
     perdidas).
- Umbral de error de cobertura: `missing >= max(1, ceil(0.03 * expected))` → error; menos,
  warning. Divine histórico (32/400 = 8 %) habría bloqueado.

### 2. Integración en pipeline y CLI

- `pipeline.run`: tras `normalize_chapters` (dentro de `split_chapters`) y antes de
  `build_epub`, ejecuta `validate_chapters` con `pdf_chapters`, `metadata.page_count` y
  `report.ignored_pages`.
- `ConversionReport` gana `validation_errors`, `validation_warnings`,
  `missing_chapters: list[str]`, `stub_chapters: list[str]`,
  `chapter_number_gaps: list[str]`.
- El resumen imprime `N validation warnings` y, si hay errores,
  `N validation errors` + los primeros 5 títulos afectados (sin texto del libro).
- `--strict-chapters`: convierte cualquier `error` en `ValidationError` (etapa EPUB) con
  mensaje agregado; **exit 7** (nuevo código “validación de capítulos”). Sin el flag, el
  EPUB se escribe igualmente y solo se avisa.
- `--ignore-page-warnings` (o `--allow-ignored-pages`) relaja `ignored_pages` a warning;
  por defecto es error porque implica contenido perdido.
- La web no cambia de UI; el job refleja el error si `strict` está activo (se pasa en
  `ConversionOptions`).

### 3. Sin tocar la detección

- No cambia `read_pdf_chapters`, `split_chapters` ni la normalización de títulos: valida
  sobre lo que producen. Si el validador encuentra un fallo, el arreglo es de otra spec.

### 4. Tests y docs

- `tests/core/test_validate.py`: secuencia 1–5 sin huecos → 0 issues; falta el 3 → error;
  `Capítulo 1/2/2/3` → duplicado; orden 2,1 → error; stub de 100 chars → warning; capítulo
  vacío → error; outline con 10 entradas y 8 capítulos → 2 missing + error por umbral;
  front matter fuera del outline → 0; `ignored_pages` → error y con flag → warning;
  nav sin fichero → error.
- `tests/core/test_pipeline.py`: inyección de capítulo faltante/stub → reporte y
  `--strict-chapters` → `ValidationError`; sin flag → EPUB y warnings.
- `tests/test_cli.py`: flag, exit 7, resumen con contadores y primeros títulos.
- Docs: `arquitectura.md` (sección “Validación de capítulos”), `uso.md` (flag, exit 7,
  interpretación), `features.md`, `TODO.md`, `changelog`.

## Technical decision

- **Validar, no corregir**: el validador no inventa capítulos ni fusiona; solo evidencia.
  Corregir es de las specs de detección (06/07/08) o del usuario en el DOCX.
- **Outline como fuente de verdad** cuando existe: comparar títulos normalizados es más
  fiable que contar; la numeración cubre el caso sin outline.
- **Error vs warning con umbral explícito**: faltar 1 capítulo es warning; faltar ≥3 % o
  un rango contiguo es error. Divine (8 %) bloquea; Harem (1 capítulo, sin outline) no.
- **`ignored_pages` es error** por defecto: una página perdida es contenido perdido; el
  flag existe para corpus donde se acepta.
- **Strict opt-in**: no romper conversiones existentes; el usuario decide cuándo quiere que
  el job falle.
- **Chunking fuera de esta spec**: primero rangos y validación por parte (13), después el
  troceo/fusión (17). Un solo cambio por spec y los EPUB fusionados tienen su propio riesgo.

## Tests

Matriz (tab `tests`, 3 workers máximo; Divine en 1 worker por tamaño):

| Libro | Qué se mide | Esperado |
| --- | --- | --- |
| Divine (1.551 p) | capítulos, nav, validación | 400 capítulos, 0 missing/gaps; `--strict-chapters` exit 0 |
| Divine con un capítulo quitado (fixture DOCX) | strict | exit 7 y mensaje con el título |
| Harem Bandit (185 p, 1 cap.) | warning | 1 capítulo, warning de cobertura, EPUB se escribe |
| DUAL 801–850 | numeración | 801–850 completos, 0 gaps, `Capítulo 826` presente |
| Myst / Isekai 001–064 | control | 0 errores, 0–1 warnings; nav sin cambios |
| Tales 01 | control | 0 errores; warnings solo si hay stubs reales |
| `ignored_pages` | flag | error por defecto; warning con `--allow-ignored-pages` |

- `uv run pytest -q` y `uv run ruff check .` limpios.
- Corpus slow: sin regresión de nav/duplicados; el baseline no cambia (la validación no
  altera el EPUB).
- Los conteos de la matriz 07 para Divine (368) deben aparecer como error si se reproduce
  el caso; con el código actual, 400 y 0 missing.

## Acceptance criteria

| Caso | Esperado |
| --- | --- |
| Divine | 400 capítulos, 0 missing, 0 gaps, 0 stubs nuevos; `--strict-chapters` exit 0 |
| Faltante simulado | Warning por defecto; con `--strict-chapters` exit 7 con el título |
| Harem | 1 capítulo → warning de cobertura; EPUB generado |
| DUAL 801–850 | 50 números contiguos, 0 gaps, 826 presente |
| Controles | 0 errores; nav/duplicados del corpus sin cambios |
| `ignored_pages` | Error por defecto; `--allow-ignored-pages` lo degrada |
| Reporte/CLI | `validation_errors`/`validation_warnings` + primeros títulos visibles |

- `uv run pytest -q` y `uv run ruff check .` pasan.
- Fuera de alcance: troceo y fusión de EPUB (spec 17), corrección automática de capítulos,
  OCR (14), dedup de imágenes y las 160 tablas de Harem.

## No ejecutados / pendiente

- Divine a 1.551 páginas: conversión larga; el tester la corre en 1 worker y anota tiempo
  y RSS.
- El troceo (>1.200 páginas o >250 capítulos) queda para la 17; esta spec solo deja la
  validación y los contadores que la 17 usará.
- Revisión visual de los stubs de Divine/Harem para confirmar que el umbral de 200 chars no
  marca capítulos cortos legítimos (epílogos breves).
