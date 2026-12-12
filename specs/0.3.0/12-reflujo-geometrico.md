---
code: "12"
title: "Reflujo geométrico de párrafos"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-08
tags: [spec, sdd, reflujo, parrafos, pdf]
affected_files:
  - src/pdf_to_epub/core/pdf/lines.py
  - src/pdf_to_epub/core/docx/geometry.py
  - src/pdf_to_epub/core/docx/clean.py
  - src/pdf_to_epub/core/docx/reflow.py
  - src/pdf_to_epub/core/config.py
  - src/pdf_to_epub/core/models.py
  - src/pdf_to_epub/core/pipeline.py
  - src/pdf_to_epub/cli.py
  - tests/core/pdf/test_lines.py
  - tests/core/docx/test_geometry.py
  - tests/core/docx/test_clean.py
  - tests/core/test_pipeline.py
  - tests/test_cli.py
  - docs/arquitectura.md
  - docs/uso.md
  - docs/features.md
  - TODO.md
  - specs/0.3.0/00-changelog.md
---

# 12. Reflujo geométrico de párrafos

## Purpose

Reconstruir los párrafos cuando el PDF no marca separadores: pdf2docx pega varios
párrafos en uno y deja bloques de 20–50 líneas. La señal no es la sangría (no hay) sino el
**hueco ragged-right**: una línea termina antes de donde cabría la primera palabra de la
siguiente. Objetivo: Tales of Harem 01 de **707 a ~2.500–2.850** párrafos de texto (medido:
2.561) sin tocar capítulos, imágenes ni los controles.

## Context

- **Tales 01** (`reports/spec-12/layout-baseline.md`): 196 páginas, 4.894 líneas, leading
  **25,8 pt** (MAD 0,0), `x0` **85,1** (99,8 % de las líneas, MAD 0,02), `x1` mediana 524
  con máximo 529. **Sin sangría** (0,2 %), ragged-right: **83 % de líneas “cortas”** a 2 %
  del margen, así que “línea corta” a secas no discrimina.
- EPUB actual: **707 párrafos**, **106 >800 chars**, 284.287 chars, nav 8. DOCX: 1.124
  párrafos (407 vacíos, 8 `Heading 1`), **0 `w:br`**, 196 grupos `sectPr` (196 páginas),
  2–16 párrafos por página. pdf2docx **no** emite uno por página ni por línea, y a veces
  arranca a mitad de frase (`regresado!” El Héroe…`).
- La regla “línea corta + vuelta al margen” da **4.067** en Tales (+3.360) pero **+7,1 %**
  en Myst y **+27 %** en Isekai: no sirve.
- **Regla B (ragged-right)**: corte si `x0(siguiente) - x1(actual) >= ancho de la primera
  palabra de la siguiente línea`. Tales **3.405** (−2 % del objetivo ~3.477), Myst +2,4 %,
  Isekai +8,9 %. El **94,8 %** de los cortes acaban en puntuación de frase; los falsos a
  mitad de frase son 39 (Tales) y 2 (Isekai).
- Controles actuales: Myst 20.192 párrafos/0 largos; Trench 356/20; Isekai 001–064
  5.705/0; My Daughter 2.203/1; Haburare 2.711/0.
- Mapa página→DOCX: **196/196** páginas con grupo; 16 páginas de imagen tienen grupo e
  imagen; ninguna página sin mapear. `docx/pages.page_groups` ya existe (spec 11).

## Proposed change

### 1. Líneas y palabras del PDF (`core/pdf/lines.py`, nuevo)

- `PdfLine`: `page`, `text`, `x0`, `x1`, `y0`, `y1`, `words: tuple[PdfWord, ...]`.
  `PdfWord`: `text`, `x0`, `x1`.
- `extract_lines(pdf_path) -> dict[int, list[PdfLine]]` con
  `page.get_text("words")` agrupado por `(block_no, line_no)`:
  - descarta líneas vacías y las que caen en las bandas de margen (`header_margin` /
    `footer_margin`, 8 % por defecto);
  - concatena las palabras con un espacio y conserva el ancho de cada una;
  - ordena por `y0` y `x0`; si una página no tiene líneas de texto (página de imagen),
    queda fuera del mapa.
- Sin `pdf2docx`; coste lineal.

### 2. Reflujo geométrico (`core/docx/geometry.py`, nuevo)

- `geometry_reflow(document, pdf_path, *, min_chars=250, space_width=None)`:
  1. `page_groups(document)` (spec 11) da los bloques por página.
  2. Para cada grupo, toma las líneas del PDF de esa página y construye el flujo de
     palabras normalizado (`normalize_text`, guiones de partición unidos).
  3. Para cada párrafo de cuerpo del grupo (no heading, no imagen, no tabla, no estilo
     `TOC*`), si `len(texto) > min_chars`, localiza sus palabras como subsecuencia
     consecutiva del flujo de líneas de su página **y de las páginas contiguas** (ventana
     `página-1 .. página+1`), porque pdf2docx funde algunos párrafos a través del salto de
     página. Se permite mapear el prefijo contenido en la página y continuar en la
     siguiente; los cortes solo se calculan entre líneas consecutivas del tramo mapeado.
     - **Mapeo tolerante**: palabras normalizadas con `squash_text`; una palabra del
       párrafo casa con la del flujo si son iguales o (longitud ≥4) su distancia de
       edición es ≤1. Búsqueda voraz monotónica en una ventana de 8 palabras del flujo.
     - Se exige **≥80 % de palabras casadas** y que la primera y la última casen; si no,
       el párrafo **no se toca** y se cuenta `skipped` (texto duplicado o corrupto por
       pdf2docx: `ppodrian`, `kh ohhh`).
     - Solo se aceptan cortes entre líneas cuyas palabras limítrofes casaron.
     - **Residual medido**: ~18 % de los párrafos >250 chars de Tales 01 (65 de 365) no
       mapean porque pdf2docx duplica o corrompe el texto (`ppodrian`, `kh ohhh`,
       diálogos repetidos). Se dejan intactos; limpiarlos es otra spec.
  4. Con las líneas cubiertas, calcula cortes con **regla B**:
     `gap = right_edge(página de la línea) - x1(current)` y se corta si
     `gap >= first_word_width(next)`. `right_edge` es el **p95 de `x1`** de las líneas de
     cuerpo de esa página (fallback: `max(x1)`); en Tales 524. No se usa `x0(next)` (es el
     margen y el hueco sale negativo).
     Veto de seguridad: no cortar si la siguiente línea empieza en minúscula **y** la
     actual no termina en `TERMINALS` ni la siguiente en `LINESTARTS` (frase partida).
     Si el corte cae en un salto de página, se usa el `right_edge` de la página de la
     línea actual y el ancho de la primera palabra de la siguiente.
  5. Corta el párrafo en el offset de palabra calculado clonando runs con su `rPr`; los
     párrafos nuevos copian el `pPr` original. El primero conserva el original.
  6. Devuelve `GeometryReport(split_paragraphs, created_paragraphs, skipped_unmapped,
     pages_used)`.
- El mapeo puede abarcar el salto de página (ventana de tres páginas); si el texto no
  casa con las líneas, se omite y se cuenta, nunca se corta a ciegas.
- La medición real (pipeline, con puerta 250, veto, protección y materialización
  corregida) da **2.978 párrafos DOCX, 2.571 con texto** y **35 >800**; el EPUB refleja los
  de texto (**2.561**). El 3.405 del baseline era una cota superior de la regla B línea a
  línea, sin puerta, veto ni skips. Los **63 párrafos >250 chars sin mapear** (17 %) son
  texto corrupto/duplicado por pdf2docx y no se fuerzan: cortarlos a ciegas empeoraría.
  Bajar `min_chars` a 200/150 solo añadiría ~80–100 párrafos y subiría el riesgo en los
  controles; queda como palanca para una spec de limpieza de duplicados.
- Umbral `min_chars=250`: en el baseline deja actuar solo sobre los 402 párrafos largos de
  Tales (y 333 de Trench) y no toca los controles.
- `--no-geometry-reflow` desactiva el paso; `--no-reflow` sigue desactivando solo el
  reflujo textual existente. La geometría corre **antes** del reflujo textual y **después**
  de tablas y TOC en `clean_document`.

### 3. Integración

- `clean_document(..., pdf_path: Path | None = None, geometry_reflow: bool = True)`: si hay
  `pdf_path` y el flag está activo, ejecuta `geometry_reflow` tras `format_toc` y antes de
  `reflow_document`; suma sus contadores a `DocxCleanReport` (campos nuevos
  `geometry_splits`, `geometry_skipped`).
- **Los cortes de geometría son barreras de fusión**: `reflow_document` recibe el conjunto
  de párrafos creados por geometría y `_merge_continuations` no fusiona un párrafo
  protegido con el siguiente ni el siguiente con uno protegido. Sin esto, el reflujo
  textual deshace ~341 cortes (Tales: 3.104 → 2.763 en el DOCX).
- `pipeline` pasa el **`.clean.pdf`** (no el original) a `clean_document`, respetando
  `--no-geometry-reflow` y `--no-reflow`.
- `ConversionReport` gana `geometry_splits` y `geometry_skipped`; el resumen del CLI añade
  `N paragraphs rebuilt from PDF geometry` solo si `>0`.
- `extract_docx_chapters` y `split_chapters` no cambian de código: los párrafos nuevos
  entran por el mismo camino; la paridad texto/rico debe seguir.

### 4. Tests y docs

- `tests/core/pdf/test_lines.py`: PDF sintético de 2 páginas con 3 líneas y huecos;
  agrupación por línea, orden, anchos de palabra, exclusión de bandas y página sin texto.
- `tests/core/docx/test_geometry.py`:
  - párrafo largo con hueco ≥ ancho de la primera palabra → 2 párrafos;
  - hueco menor → 1 párrafo;
  - siguiente línea en minúscula sin terminal → veto (1 párrafo);
  - párrafo ≤250 chars → intacto;
  - heading, imagen y `TOC Entry` → intactos;
  - texto que no casa con el PDF → `skipped`, sin cambios;
  - estilos/runs conservados (`w:rPr`) y `pPr` copiado;
  - palabra cortada con guion (`pala-` + `bra`) → cuenta como una palabra y no rompe el
    mapeo.
- `tests/core/docx/test_clean.py`: orden tablas → TOC → geometría → reflujo; `pdf_path=None`
  no ejecuta geometría; un corte geométrico seguido de minúscula **no se vuelve a
  fusionar** (barrera), mientras el reflujo sí fusiona otros párrafos no protegidos.
- `tests/core/test_pipeline.py` y `tests/test_cli.py`: flag, contadores y que
  `--no-reflow` no desactiva la geometría (y `--no-geometry-reflow` sí).
- `docs/arquitectura.md` (nueva sección “Reflujo geométrico”), `docs/uso.md` (flag y
  resumen), `docs/features.md`, `TODO.md`, `specs/0.3.0/00-changelog.md`.

## Technical decision

- **Regla B, no “línea corta”**: con 83 % de líneas cortas, el margen derecho no
  discrimina; el hueco ragged-right sí, porque en texto justificado la línea se estira
  hasta el margen y en el fin de párrafo no cabría la primera palabra siguiente.
- **Puerta por longitud (>250 chars)**: el movimiento real es pdf2docx **uniendo**
  párrafos; los párrafos cortos ya están bien y tocarlos sube los controles (+27 % en
  Isekai con la regla sin puerta).
- **Mapeo por palabras con tolerancia a erratas**: pdf2docx no solo cambia espacios y
  particiones; también duplica letras o introduce ruido (`ppodrian`, `kh ohhh`). Se
  compara con `squash_text` y se acepta una errata de edición ≤1 en palabras de ≥4 letras,
  con ≥80 % de palabras casadas; lo que no casa se omite en vez de adivinar.
- **Veto de minúscula sin puntuación**: elimina los cortes a mitad de frase (39 en Tales)
  sin perder los finales reales (94,8 % acaban en puntuación).
- **Se ejecuta en el DOCX y antes del reflujo textual**: el DOCX es el punto de
  intervención; el reflujo textual de la spec 05 sigue igual, pero **no puede deshacer** un
  corte geométrico (párrafo protegido como barrera). El reflujo solo fusiona continuaciones
  que la geometría no separó.
- **Sin tocar capítulos**: geometría solo reparte cuerpo; `headings.inject_missing_headings`
  corre después y ancla los títulos como hoy.

## Tests

Baseline en `reports/spec-12/layout-baseline.md`. Matriz con la tab `tests` (3 workers
máximo):

| Libro | Párrafos hoy | Objetivo | Largos >800 | Capítulos |
| --- | --- | --- | --- | --- |
| Tales 01 | 707 | **2.500–2.850** | 106 → **≤40**; chars ±1 % | nav 8 sin cambios |
| Myst | 20.192 | ±2 % | 0 → 0 | 102/101 |
| Trench | 356 | 356–380 | 20 → no empeora | 43/43 |
| Isekai 001–064 | 5.705 | ±2 % | 0 → 0 | 65/64 |
| My Daughter | 2.203 | ±2 % | 1 → ≤1 | 19/18 |
| Haburare | 2.711 | ±2 % | 0 → 0 | 10/9 |

- Sin cambios en TOC, imágenes ni tablas; 0 duplicados de nav/h1.
- `extract_docx_chapters` == `split_chapters` en Tales 01 (títulos y cortes).
- Corpus: `long_paragraphs` por libro no aumenta en ningún par; el baseline de la spec 15
  se regenera a propósito y los diffs se documentan (Tales 01 y, como máximo, ±2 % en
  controles).
- `uv run pytest -q` y `uv run ruff check .` limpios; slow del corpus verde con el baseline
  nuevo.

## Acceptance criteria

| Caso | Esperado |
| --- | --- |
| Tales 01 | 2.500–2.850 párrafos; `long_paragraphs` ≤40; chars ±1 %; nav 8 y capítulos iguales; `geometry_skipped` ≤20 % de los párrafos largos, documentado |
| Controles | Myst/Isekai/My Daughter/Haburare ±2 % de párrafos; Trench ≤+7 %; 0 largos nuevos |
| Capítulos/TOC | Sin cambios en nav/spine ni duplicados; `extract_docx_chapters` == `split_chapters` |
| `--no-geometry-reflow` | EPUB idéntico al actual (707 párrafos en Tales) |
| `--no-reflow` | Geometría sigue activa (Tales ~3.4k) |
| Mapeo | Páginas sin texto (16 de imagen) no generan cortes; desajustes se cuentan y no rompen |
| Reporte/CLI | `geometry_splits`/`geometry_skipped` visibles |

- `uv run pytest -q` y `uv run ruff check .` pasan.
- Fuera de alcance: OCR/títulos-imagen (14), validación/chunking (13), columnas múltiples
  (el corpus es a una columna) y reconstruir párrafos a partir de fuentes sin capa de
  texto.

## No ejecutados / pendiente

- Geometría de Trench, My Daughter y Haburare no medida en el baseline; se validará en la
  matriz (la puerta >250 los deja casi intactos).
- Objetivo de Tales medido: 2.561 párrafos y 35 largos. Los **63 párrafos >250 chars que no
  mapean** (texto duplicado/corrupto por pdf2docx, 17 %) quedan como residual para una spec
  de limpieza de duplicados; no se fuerzan cortes sin geometría. Bajar `min_chars` a 200/150
  aporta poco (~80–100 párrafos) y arriesga los controles.
- Revisión visual de una muestra de capítulos de Tales 01 (inicio/fin de párrafo).
