---
code: "14"
title: "Títulos repetidos por reinicio de sección"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-12
tags: [spec, sdd, capitulos, toc, sentouin]
affected_files:
  - src/pdf_to_epub/core/epub/split.py
  - src/pdf_to_epub/core/validate.py
  - tests/core/epub/test_split.py
  - tests/core/test_validate.py
  - tests/test_corpus_regression.py
  - docs/arquitectura.md
  - docs/uso.md
  - docs/features.md
  - TODO.md
  - specs/0.3.0/00-changelog.md
---

# 14. Títulos repetidos por reinicio de sección

## Purpose

Que dos capítulos distintos nunca compartan el mismo título en el nav. En Sentouin la
numeración de `PARTE N` **reinicia** cada bloque (6 secuencias) y el EPUB publica 35
entradas duplicadas; el lector ve seis `Parte 1` idénticas. El arreglo es desambiguar las
repeticiones con un ordinal, sin inventar estructura ni tocar el contenido.

## Context

Baseline y spike en `reports/spec-14/` (`signals-baseline.md`, `ocr-spike.md`,
`sentouin-structure.md`):

- **Sentouin** (272 p, sin outline): 53 títulos por tipografía (43 `PARTE`, 4 reportes, 3
  extras, 3 otros), **35 duplicados** de nav/h1. Los `PARTE N` están en la **capa de
  texto**; no son títulos-imagen. `_read_hidden=0`. EPUB: 53 nav / 56 spine, 3.348
  párrafos, 14 imágenes.
- Duplicados reales: `PARTE 1..8` ×6 (pp. 10/70/109/132/169/200 para `PARTE 1`) y
  `Reporte Provisional` ×3 (pp. 108/131/168). Ninguno es contiguo; los cortes que abren
  bloque llevan una imagen pequeña (~0,15 de página), el resto no. No hay etiqueta de
  volumen/arco en el PDF (solo “Volumen 01” en portada). Son **6 secuencias contiguas**,
  no 6 volúmenes etiquetados.
- **Harem Bandit** (185 p): 0 capítulos; 22 páginas full-image, 184/185 con número suelto
  (números de parte, no folios). El OCR de RapidOCR (spike, 72 imágenes, 12,9 s) lee
  créditos, arte y un TOC en imagen (p5, `Capítulo 1..6`) **sin números de página**: 0
  títulos de capítulo recuperables. En Sentouin, 0/14 `PARTE` por OCR. **OCR descartado**:
  no resuelve límites de capítulo y añadiría ~40 MB de dependencias.
- Controles sin títulos duplicados: DUAL 50/52, Myst 101/104, Isekai 64/67, Tales 8/11.
- La spec 15 exime a Sentouin de los invariantes de duplicados (`KNOWN_ISSUES`) porque
  este fallo es conocido; al arreglarlo, la exención debe desaparecer.

## Proposed change

### 1. Desambiguación en `normalize_chapters` (modo `book`)

- Nueva función `disambiguate_titles(chapters) -> int` en `core/epub/split.py`, llamada
  desde `normalize_chapters` **solo en modo `book`**, después de
  `_drop_empty_title_duplicates` y antes de `_renumber`.
- Agrupa por `squash_text(title)`; la **primera** ocurrencia conserva el título y cada
  ocurrencia siguiente recibe el sufijo ` (n)` con `n` = ordinal de aparición (2, 3, …),
  conservando el texto original (mayúsculas, acentos y `|`/`:`).
- Ejemplos: `Parte 1`, `Parte 1 (2)`, …, `Parte 1 (6)`; `Reporte Provisional`,
  `Reporte Provisional (2)`, `Reporte Provisional (3)`.
- **El `<h1>` se actualiza con el título nuevo**: tras sufijar se reemplaza el primer
  `<h1>…</h1>` de `chapter.html` por el título escapado. Sin esto el nav queda único pero
  el cuerpo sigue mostrando el duplicado.
- No se aplica a `webnovel` (allí ya se colapsan stubs por número) ni a capítulos con
  `in_toc=False`; si un título ya termina en ` (n)`, no se vuelve a sufijar.
- Devuelve el número de títulos renombrados; `DocxCleanReport`/`ConversionReport` no
  cambian (no es una etapa nueva), pero el resumen del CLI añade
  `N duplicate titles disambiguated` solo si `>0` (vía `report` desde `pipeline`, campo
  nuevo `renamed_duplicates`).
- Los títulos del DOCX no se reescriben: solo los `Chapter.title` del EPUB/nav.

### 2. Consecuencias en validación y corpus

- `validate_chapters` ya detecta `duplicate_title`; tras el cambio debe dar **0** en
  Sentouin. Además `_title_matches` compara con el título **sin el sufijo ` (n)`**, para
  que los 35 renombrados no generen `outline_mismatch` (0 en Sentouin; los 2 stubs reales
  de p261 se mantienen como warning).
- `tests/test_corpus_regression.py`: eliminar la exención `KNOWN_ISSUES` (queda vacía y el
  test exige que no haya claves) y bajar el baseline de Sentouin a `duplicate_nav/h1 = 0`
  tras reconvertir.
- Harem no cambia: sigue con 1 capítulo y se documenta como limitación conocida (OCR
  evaluado y descartado; el TOC en imagen de p5 no tiene páginas).

### 3. Tests y docs

- Tests: test_split (3 Parte 1 -> sufijos; variantes de mayúsculas/acentos; Reporte
  Provisional x3; únicos intactos; webnovel intacto; idempotencia; in_toc=False intacto;
  paridad export/split con los mismos títulos; **el `<h1>` del HTML coincide con el título
  renombrado**), test_validate (0 duplicate_title y 0 outline_mismatch con sufijo),
  corpus (KNOWN_ISSUES vacío).
- Docs: `arquitectura.md` (sección Capítulos/nav), `uso.md` (títulos repetidos), `features.md`,
  `TODO.md` (14 cerrada; Harem como limitación; OCR descartado con enlace al spike),
  `changelog`.

## Technical decision

- **Ordinal, no estructura inventada**: el PDF no etiqueta los 6 bloques; `Parte 1 (2)` es
  determinista y honesto. Poner “Bloque 2” inventaría una estructura que la fuente no
  declara.
- **Solo duplicados**: renombrar únicamente la 2.ª ocurrencia en adelante deja intactos los
  43 títulos únicos y los controles.
- **Solo modo `book`**: en `webnovel` la repetición de números ya se colapsa y el riesgo de
  cambiar TOC es mayor.
- **Títulos, no contenido**: no se toca el DOCX ni los párrafos; solo `Chapter.title`, que
  alimenta nav y `<h1>`.
- **OCR descartado con evidencia**: RapidOCR funciona técnicamente, pero 0 títulos de
  capítulo en Harem y 0 `PARTE` en Sentouin; no se añade dependencia.
- **La exención del corpus se retira**: un fallo arreglado no debe seguir exento.

## Tests

Matriz (tab `tests`):

| Caso | Esperado |
| --- | --- |
| Sentouin | nav 53, spine 56, **0 dups nav/h1**; `Parte 1 (2..6)`, `Reporte Provisional (2/3)` en nav y `<h1>`; 53 capítulos; 14 imágenes; párrafos 3.350–3.450 y chars ±1 % (el 3.348 venía de un EPUB anterior a 12/16) |
| Sentouin validación | 0 `duplicate_title` y 0 `outline_mismatch`; 2 stubs reales de p261 como warning |
| DUAL 801–850 / Myst / Isekai 001–064 / Tales 01 | nav/spine/títulos idénticos al baseline; 0 renombrados |
| Harem | sin cambios (1 capítulo); sin dependencia OCR |
| Corpus | `KNOWN_ISSUES` vacío; Sentouin 0 dups; baseline regenerado; slow 0 diffs/0 invariantes |

- Unitarios de split/validate/corpus en verde; `uv run pytest -q` y `uv run ruff check .`.
- `--no-reflow`/`--no-geometry-reflow` no interactúan con este cambio.

## Acceptance criteria

| Caso | Esperado |
| --- | --- |
| Sentouin | 53 nav, 56 spine, 0 duplicados de nav y `<h1>`; títulos con ordinal; contenido intacto |
| Controles | Sin cambios de títulos, nav ni párrafos; 0 renombrados |
| Validación | 0 `duplicate_title`; el resto de contadores igual que la matriz 13 |
| Corpus | Exención eliminada; Sentouin 0 dups; baseline nuevo; slow verde |
| Harem | Sin cambios; limitación documentada (OCR descartado) |

- `uv run pytest -q` y `uv run ruff check .` pasan.
- Fuera de alcance: recuperar capítulos de Harem (OCR/TOC sin páginas), chunking (17),
  jerarquía L2/volúmenes, y renombrar títulos únicos.

## No ejecutados / pendiente

- OCR: descartado con el spike `reports/spec-14/ocr-spike.md`; no se instala en el
  proyecto. **Prerrequisito de limpieza**: quitar `rapidocr`/`onnxruntime` del grupo dev
  (`uv remove --dev rapidocr onnxruntime`) antes del commit; no deben quedar en
  `pyproject.toml`/`uv.lock`.
- Harem: el TOC en imagen de p5 lista `Capítulo 1..6` sin páginas; mapearlos requeriría
  revisión manual o una spec futura de TOC-imagen. Se documenta como limitación.
- Revisión visual del nav de Sentouin (6 secuencias) antes de publicar.
