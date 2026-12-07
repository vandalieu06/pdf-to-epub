---
code: "10"
title: "Tablas-marco 1×2 y headings en celdas"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-07
tags: [spec, sdd, tablas, docx, capitulos]
affected_files:
  - src/pdf_to_epub/core/docx/clean.py
  - src/pdf_to_epub/core/docx/headings.py
  - src/pdf_to_epub/core/models.py
  - src/pdf_to_epub/core/pipeline.py
  - tests/core/docx/test_clean.py
  - tests/core/docx/test_headings.py
  - tests/core/epub/test_split.py
  - tests/core/test_pipeline.py
  - docs/arquitectura.md
  - docs/features.md
  - TODO.md
  - specs/0.3.0/00-changelog.md
---

# 10. Tablas-marco 1×2 y headings en celdas

## Purpose

Aplanar las tablas de 1 fila × 2 columnas que pdf2docx genera como marco (primera celda
vacía, segunda con el texto/heading) sin perder estilos ni imágenes. Los headings que
aparezcan en la segunda celda conservan su estilo; los capítulos del TOC ya se recuperan
en una reconversión limpia, así que el objetivo es eliminar el ruido de tablas, no
“recuperar” capítulos perdidos.

## Context

`docx/clean.py` solo repara tablas de una fila con **≥3 celdas** de texto (palabra por
celda) y las convierte en un párrafo unido. Las tablas-marco de **1 fila × 2 columnas** con
la primera celda vacía no se tocan: el texto de la segunda celda queda atrapado dentro de
la tabla y `split_chapters` lo renderiza como `<table>`, ensuciando el cuerpo. En Isekai
Nonbiri aparecen 141–336 tablas de este tipo.

Las salidas viejas de `output/` parecían tener 28–64 capítulos menos, pero el baseline
demuestra que una reconversión limpia **ya** da los capítulos del TOC; el problema real es
el layout de tablas, no la detección de capítulos.

Los tests actuales cubren el word-grid 1×N y las tablas reales 3×2, pero no el marco 1×2
con texto en la segunda celda.

### Baseline de tablas (2026-12-07)

Evidencia: `reports/spec-10/table-baseline.md`.

- **Salidas viejas** en `output/`: 32/21/43/66 capítulos. **No son el estado actual**:
  una reconversión limpia pre-spec10 da nav 61/52/107/112; descontando el título del libro
  son **60/51/106/111**, ya en el objetivo del TOC.
- **Frames 1×2** en el DOCX: 141 (414–473), 148 (474–524), 264 (525–630), 0 (631–741).
- **Tablas de datos 1×2** con texto en ambas celdas: 72 en 525–630; se deben conservar.
- **Headings 1/Title en celdas**: 0. Hay 22/22/47 párrafos `Normal` con “Capítulo N” dentro
  de frames, todos duplicados de headings del cuerpo; 0 títulos exclusivos de celda.
- **631–741**: el baseline inicial quedó contaminado por un cambio concurrente; la corrida
  final confirma **288 frames** en el DOCX, que se aplanan a 0 tablas en el EPUB. Las 288
  tablas del EPUB viejo no eran artefactos obsoletos: eran frames.
- Conclusión: el problema es **layout** (frames como tabla), no pérdida de capítulos.
  Aplanar 141/148/264/288 y preservar las 72 tablas de datos.

## Proposed change

1. **Aplanar tablas-marco (`docx/clean.py`)**
   - `_is_frame_table(table)`:
     - exactamente 1 fila y 2 columnas;
     - primera celda sin texto (puede tener una imagen/icono decorativo);
     - segunda celda con al menos un párrafo/tabla/imagen.
   - `_flatten_frame_table(table)`:
     - mover al cuerpo, antes de la tabla, copias profundas de todos los bloques de la
       segunda celda (párrafos, tablas anidadas, imágenes), **preservando estilos**
       (`Heading 1`, `Title`, listas, runs, relaciones de imagen);
     - descartar el contenido de la primera celda (banner/icono de margen);
     - eliminar la tabla.
   - `repair_false_tables` intenta primero el aplanado de marcos 1×2; si no, aplica el
     word-grid 1×N actual. `--keep-tables` desactiva ambos.
   - El contador `repaired_tables` incluye marcos aplanados y word-grids.

2. **Headings en celdas**
   - Al aplanar, los `Heading 1`/`Title` de la segunda celda pasan al cuerpo con su estilo,
     de modo que `split_chapters` y `extract_docx_chapters` los detectan si aparecen.
   - El baseline real no encontró ningún Heading 1/Title en celdas: los “Capítulo N” dentro
     de frames son párrafos `Normal` duplicados de headings del cuerpo. No se inventan
     capítulos desde texto `Normal`.
   - No se buscan headings en tablas reales multilínea/multicolumna: si una tabla no es un
     marco 1×2, se conserva. Ese caso queda fuera de alcance.
   - `headings.inject_missing_headings` sigue anclando en el cuerpo; no necesita buscar
     dentro de tablas si el marco ya se aplanó. Añadir un test que lo confirme.

3. **Baseline del tester**
   - Medir en los cuatro volúmenes de Isekai 414–741, antes de implementar:
     - tablas por forma (1×2 con primera vacía, 1×2 con dos celdas, 1×N word-grid, reales);
     - capítulos actuales vs capítulos del TOC (414–473 = 60, 474–524 = 51,
       525–630 = 106, 631–741 = 111);
     - headings atrapados en celdas.
   - El coder ajusta el detector con esa evidencia; los objetivos de aceptación no cambian.

4. **Tests y docs**
   - `tests/core/docx/test_clean.py`: marco 1×2 vacío+heading → aplanado; marco con icono
     en la primera celda → icono descartado y segunda preservada; 1×2 con texto en ambas →
     se conserva; 1×N word-grid sigue igual; `--keep-tables` no aplana; tabla real 3×2 se
     conserva; imagen/tabla anidada en la segunda celda se mueve.
   - `tests/core/docx/test_headings.py` / `tests/core/epub/test_split.py`: tras aplanar,
     el heading crea capítulo y el texto no queda dentro de `<table>`.
   - `tests/core/test_pipeline.py`: integración con un DOCX de marco 1×2.
   - `docs/arquitectura.md` (reparación de tablas), `docs/features.md`, `TODO.md`,
     `00-changelog.md`.

## Technical decision

- **Marco 1×2 = layout, no tabla de datos.** Primera celda vacía + segunda con contenido es
  el patrón de pdf2docx para un banner/icono al margen; aplanar conserva el texto y elimina
  el marco.
- **Preservar estilos, no unir texto.** El word-grid 1×N se une en un párrafo porque son
  palabras de una línea; un marco 1×2 puede contener un `Heading 1`, listas o imágenes.
  Copiar los bloques completos evita perder la estructura.
- **Solo marcos 1×2.** No se tocan tablas reales con dos celdas de datos ni tablas
  multilínea; así no se rompen tablas de contenido.
- **La primera celda se descarta.** Es el banner/icono de margen; el contenido útil está en
  la segunda. Si la primera tuviera texto, no se considera marco.
- **Sin búsqueda de headings en tablas reales.** El caso Isekai son marcos; los títulos
  dentro de tablas de datos quedan para otra spec si aparecen.
- **Umbrales/forma con baseline.** El tester mide las formas reales antes de codificar; el
  detector no se ajusta a ciegas.

## Affected files

- `src/pdf_to_epub/core/docx/clean.py`
- `src/pdf_to_epub/core/docx/headings.py` (solo si el test de integración lo requiere)
- `src/pdf_to_epub/core/models.py` (si se separa el contador de marcos)
- `src/pdf_to_epub/core/pipeline.py` (propagar el contador si aplica)
- `tests/core/docx/test_clean.py`, `tests/core/docx/test_headings.py`,
  `tests/core/epub/test_split.py`, `tests/core/test_pipeline.py`
- `docs/arquitectura.md`, `docs/features.md`, `TODO.md`,
  `specs/0.3.0/00-changelog.md`

## Tests

- Baseline de formas en Isekai 414–473/474–524/525–630/631–741.
- Marco 1×2 con heading en la segunda celda → tabla desaparece, heading conserva estilo y
  `split_chapters` crea capítulo.
- Marco con icono en la primera celda → icono descartado, contenido de la segunda movido.
- 1×2 con texto en ambas celdas → tabla conservada.
- 1×2 con imagen o tabla anidada en la segunda → se mueve al cuerpo.
- 1×N word-grid → se sigue uniendo como párrafo.
- `--keep-tables` → no se aplana ni se une.
- Tabla real 3×2 → se conserva.
- `extract_docx_chapters` coincide con el EPUB rico.
- `uv run pytest -q` y `uv run ruff check .`.

## Estado de implementación (2026-12-07)

- Regla implementada en `docx/clean.py` y contrastada con el baseline corregido: detecta los
  **141/148/264/288** marcos (la primera celda tiene icono, no texto), conserva las **72**
  tablas 1×2 con texto en ambas celdas de 525–630 y no toca tablas reales.
- `repaired_tables` cuenta marcos aplanados y word-grids; `--keep-tables` desactiva ambos.
- El aplanado no cambia los capítulos: la reconversión limpia ya daba 60/51/106/111 y los
  `Capítulo N` en celdas son `Normal` duplicados que `split_chapters` descarta como capítulo
  repetido. Un heading con estilo dentro de un marco viaja con el párrafo y se trata como
  cualquier heading del cuerpo (caso defensivo sintético, 0 en el corpus).
- Tests: marco con heading, marco con icono, imagen y tabla anidada, marco anidado, 1×2 de
  datos conservada, word-grid, `--keep-tables`, documento sin tablas, `Normal "Capítulo N"`
  duplicado sin capítulo duplicado y paridad `extract_docx_chapters`/`split_chapters`.
- Matriz 10 (`reports/spec-10/run-01.md`): nav 61/52/107/112 (60/51/106/111 sin título),
  `repaired_tables` 141/148/264/288, `<table>` en EPUB 0/0/72/0, controles sin regresión,
  `--keep-tables` deja los 141 marcos y `extract_docx_chapters` = `split_chapters` (60/60).
  Suite: 241 tests verdes, `ruff` limpio.

## Acceptance criteria

| Caso | Esperado |
| --- | --- |
| Isekai 414–473 | nav 61 (60 de contenido + título); 0 marcos 1×2; sin duplicados |
| Isekai 474–524 | nav 52 (51 + título); 0 marcos 1×2; sin duplicados |
| Isekai 525–630 | nav 107 (106 + título); 0 marcos 1×2; 72 tablas de datos conservadas |
| Isekai 631–741 | nav 112 (111 + título); 288 frames aplanados; 0 tablas en EPUB; sin duplicados |
| Isekai 001–064 | 65/64 sin regresión |
| DUAL 801–850 / Myst / Trench / My Daughter | 51/50, 102/101, 43/43, 19/18 sin regresión |
| Tablas reales | Se conservan; no se aplanan tablas con dos celdas de datos |
| Headings en celdas | 0 en el corpus real; el test sintético cubre el caso defensivo |

- La reconversión limpia **ya** da los capítulos del TOC antes de esta spec; la 10 no
  “recupera” capítulos perdidos, elimina los frames de tabla y conserva las tablas reales.
- `uv run pytest -q` y `uv run ruff check .` pasan.
- Fuera de alcance: recuperación de imágenes (11), headings en tablas reales y títulos-imagen.
