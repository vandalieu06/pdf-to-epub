---
code: "15"
title: "Corpus de regresión"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-08
tags: [spec, sdd, tests, metricas, corpus]
affected_files:
  - src/pdf_to_epub/core/metrics.py
  - src/pdf_to_epub/core/corpus.py
  - src/pdf_to_epub/cli.py
  - tests/core/test_metrics.py
  - tests/test_corpus_regression.py
  - tests/conftest.py
  - pyproject.toml
  - docs/arquitectura.md
  - docs/uso.md
  - docs/features.md
  - TODO.md
  - specs/0.3.0/00-changelog.md
---

# 15. Corpus de regresión

## Purpose

Tener una red objetiva antes de la spec 12 (reflujo) y la 13 (validación/chunking):
medir cada libro del corpus con las mismas métricas (capítulos, duplicados, TOC, párrafos,
imágenes, tablas) y comparar contra un baseline local. Detectar regresiones sin mirar
EPUB a ojo.

## Context

- El corpus son **56 PDFs** en `data/pdfs/test-books/` (44 normales + 12 DUAL) y hay ~59
  EPUB en `output/`, de generaciones distintas (07, 09, 10 y 11). Varios están
  desactualizados respecto al código actual.
- Cada matriz de spec mide cosas distintas con scripts ad hoc en `reports/tools/`
  (`inspect_images_baseline.py`, `run_spec11_*`): no se reutilizan, no están versionados y
  no comparan con una referencia.
- `TODO.md` (spec 15) pide un “script/test lento con métricas por libro”; los PDF no se
  versionan, así que el test debe **saltarse** si no están.
- La spec 12 tocará `docx/reflow.py` y puede mover cortes de capítulo; la 13 añadirá
  validación de cobertura. Sin baseline, una mejora de párrafos puede ocultar capítulos
  perdidos.
- `pytest` no tiene marcadores registrados (`addopts = "-q"`); un `-m slow` sin registrar
  avisa.

## Proposed change

### 1. Métricas puras (`core/metrics.py`, nuevo)

- `EpubMetrics` (dataclass congelada): `spine`, `nav`, `titles: tuple[str, ...]`,
  `duplicate_nav`, `duplicate_h1`, `tables`, `images`, `image_bytes`, `orphan_images`,
  `empty_frames`, `header_strips`, `strips`, `paragraphs`, `long_paragraphs`, `chars`,
  `cover_referenced: bool`.
- `measure_epub(path) -> EpubMetrics` con `zipfile` + `ebooklib`/`xml.etree` en lectura:
  - spine y nav del OPF; títulos del `nav.xhtml`; `duplicate_nav` por título normalizado.
  - `tables` = `<table>` en capítulos; `duplicate_h1` = `<h1>` repetidos.
  - imágenes: entradas de `EPUB/images/`; `orphan_images` = las no referenciadas por
    ningún `chapter_*.xhtml` (excluye `cover*`); bytes sumados.
  - `empty_frames`/`header_strips`/`strips` reutilizan `image_filter.measure_image_stats`
    y `classify_furniture` (misma regla que la spec 11, sin duplicarla).
  - `paragraphs`, `chars`, `long_paragraphs` (más de `LONG_PARAGRAPH_CHARS = 800`, umbral
    compartido con la spec 12) sobre los capítulos.
  - `cover_referenced` = la portada aparece en algún `chapter_*.xhtml` o `nav.xhtml`.
- `PdfMetrics`: `pages`, `embedded_images`, `full_page_images` (área ≥ 0.8),
  `margin_repeats`, `text_chars`; solo PyMuPDF, sin `pdf2docx`.
- `BookMetrics(pdf, epub, pdf_metrics, epub_metrics)` y `to_dict()` con claves ordenadas y
  sin timestamps ni rutas absolutas: el JSON debe ser **determinista byte a byte**.
- `diff_metrics(baseline: dict, current: dict) -> list[str]`: lista de diferencias legibles
  (`book.metric: 101 -> 100`); vacía si son iguales.

### 2. Agregado del corpus (`core/corpus.py`, nuevo)

- `measure_corpus(pdf_dir, epub_dir) -> CorpusReport`: empareja por stem (normalizando
  espacios/guiones y el sufijo ` (1)`), mide los pares, y devuelve `books`, `missing`
  (PDF sin EPUB) y `extra` (EPUB sin PDF).
- No convierte ni escribe nada; solo lee.

### 3. CLI de lectura (`pdf-to-epub corpus`)

- `pdf-to-epub corpus PDF_DIR --epub-dir DIR --json OUT [--quiet]`.
- Imprime una tabla por libro (spine/nav, dups, imágenes, tablas, párrafos) y escribe el
  JSON determinista. Exit 0 aunque haya `missing`; exit 1 si `diff` contra `--baseline` no
  está vacío (permite usarlo en CI manual).
- `--baseline FILE` opcional: compara y lista diferencias.

### 4. Test lento (`tests/test_corpus_regression.py`)

- `pytest.mark.slow` y `skipif` salvo `PDF_TO_EPUB_CORPUS=1`; directorios por defecto
  `data/pdfs/test-books` y `output/` (override con `PDF_TO_EPUB_CORPUS_DIR` y
  `PDF_TO_EPUB_EPUB_DIR`). `skip` si no existe ninguno de los dos.
- Invariantes por libro (siempre):
  - `nav > 0` y `spine >= nav`; `duplicate_nav == 0`; `duplicate_h1 == 0`.
  - cada entrada del nav tiene su `chapter_*.xhtml`.
  - `cover_referenced is False`; `empty_frames == 0`; `header_strips == 0`.
- **Exención acotada** `KNOWN_ISSUES` en el test: un mapa `clave normalizada -> motivo`,
  con **una sola entrada** (Sentouin: títulos renderizados como imagen, `PARTE N` repetido;
  spec 14). Solo exime de `duplicate_nav`/`duplicate_h1`; el resto de invariantes y la
  comparación con el baseline siguen aplicando (el baseline fija el 35 exacto, así que un
  empeoramiento sí falla). Un test comprueba que el mapa tiene exactamente las claves
  documentadas y que un libro cualquiera con duplicados sigue fallando.
- Si existe `reports/spec-15/corpus-baseline.json` (o `PDF_TO_EPUB_BASELINE`), comparar
  con `diff_metrics` y fallar mostrando las diferencias (máx. 20 líneas).
- Baseline de la corrida anterior: se regenera a mano con el CLI; el test no escribe
  `reports/`.
- Registrar `markers = ["slow: ..."]` en `pyproject.toml`.

### 5. Tests y docs

- `tests/core/test_metrics.py`: EPUB sintético (2 capítulos, un nav duplicado, una imagen
  huérfana, una tabla, un `<h1>` duplicado) → métricas exactas; portada referenciada;
  `long_paragraphs` con 799/800/801; JSON determinista (dos `to_dict` iguales);
  `diff_metrics` vacío y con diferencias.
- `tests/test_corpus_regression.py`: el skip por defecto; invariantes sobre un par
  sintético temporal; un cambio inyectado en el JSON produce diff (sin tocar `reports/`).
- `docs/arquitectura.md` (sección “Métricas de corpus”), `docs/uso.md` (comando `corpus`),
  `docs/features.md`, `TODO.md`, `specs/0.3.0/00-changelog.md`.

## Technical decision

- **Medir EPUB + PDF, no convertir**: el test corre en segundos y no depende de pdf2docx;
  las conversiones siguen siendo de la matriz de cada spec y del tester.
- **Baseline local, no versionado**: `reports/` ya es la convención de evidencia y los
  EPUB de `output/` no se versionan. En una máquina limpia el test valida invariantes y
  no compara.
- **Reutilizar el clasificador de la spec 11**: las métricas deben ver el mismo
  `empty_frame`/`header_strip`/`strip` que el pipeline; duplicar umbrales los haría
  divergir.
- **JSON determinista y sin rutas**: permite `diff` y evita ruido de máquina; el emparejado
  PDF/EPUB normaliza el stem porque los nombres no coinciden al 100 % (sufijos ` (1)`,
  `_1`, comillas).
- **Umbral de párrafo compartido** (`LONG_PARAGRAPH_CHARS = 800`, usado por la spec 12):
  la métrica y la heurística no pueden discrepar.
- **Sin auto-fix**: el test detecta; arreglar es de cada spec.

## Tests

- `uv run pytest -q`: el corpus se salta; unitarios nuevos verdes; sin aviso de marcador.
- `PDF_TO_EPUB_CORPUS=1 uv run pytest -q -m slow`: mide todos los pares de `output/`;
  invariantes en verde; 0 diffs contra `reports/spec-15/corpus-baseline.json`.
- `uv run pdf-to-epub corpus data/pdfs/test-books --epub-dir output --json /tmp/c1.json`
  dos veces → bytes idénticos; tabla con los 56 PDFs y la lista de `missing`.
- Baseline real (tab `tests`): cobertura `pares/N`, tabla por libro y lista de ausentes.
- Regresión sembrada: cambiar un contador en una copia del JSON → `diff_metrics` lo
  reporta y el test falla con el mensaje esperado.

## Acceptance criteria

| Caso | Esperado |
| --- | --- |
| `pytest` por defecto | Corpus saltado; 274+ tests verdes; ruff limpio |
| `PDF_TO_EPUB_CORPUS=1 -m slow` | Mide los pares existentes; 0 invariantes violados; 0 diffs vs baseline |
| CLI `corpus` | JSON determinista (2 corridas idénticas), sin rutas absolutas ni timestamps |
| Cobertura | 56 pares, 0 missing (Arco 11 se reconvierte); 11 extra documentados; ningún PDF se ignora en silencio |
| Exención | Solo Sentouin, solo duplicados, con motivo y test que impide ampliarla sin spec |
| Baseline | `reports/spec-15/corpus-baseline.json` con una fila por par y fecha de corte |
| Regresión | Un contador alterado produce diff con libro, métrica, antes y después |
| Sin conversiones | La spec no reconvierte el corpus; mide `output/` tal cual. Si un EPUB viola invariantes por ser anterior al código actual, el tester reconvierte **solo ese libro** (con `--force`) antes del baseline y lo documenta |

- `uv run pytest -q` y `uv run ruff check .` pasan.
- Fuera de alcance: reconvertir el corpus completo, arreglar regresiones detectadas, chunking
  (13), reflujo (12) y validación de cobertura contra el outline (13). La reconversión
  puntual de un libro con invariantes rojos por salida antigua es parte del baseline.

## No ejecutados / pendiente

- Baseline real: lo genera el tester al validar (no existe aún). Antes de tomarlo, reconvierte
  solo los libros que violan invariantes por ser de una generación anterior del código
  (Imouto 02–06, Sentouin, Arco 2–6 y el PDF sin EPUB); el resto de `output/` se mide tal cual.
- Los EPUB de `output/` son de generaciones distintas: el baseline **retrata** ese estado;
  si un libro está desactualizado, se anota en el reporte, no se “corrige” aquí.
- Sin revisión visual; las métricas son estructurales.
