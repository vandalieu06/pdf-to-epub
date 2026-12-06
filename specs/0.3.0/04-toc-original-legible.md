---
code: "04"
title: "TOC original legible en el EPUB"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-06
tags: [spec, sdd, docx, toc]
affected_files:
  - src/pdf_to_epub/core/docx/toc.py
  - src/pdf_to_epub/core/docx/clean.py
  - src/pdf_to_epub/core/models.py
  - src/pdf_to_epub/core/config.py
  - src/pdf_to_epub/cli.py
  - tests/core/docx/test_toc.py
  - docs/arquitectura.md
  - docs/features.md
  - docs/uso.md
  - specs/0.3.0/00-changelog.md
---

# 04. TOC original legible en el EPUB

## Purpose

Conservar el índice/TOC original del PDF como texto legible en el EPUB: una entrada por
párrafo (una línea visible), manteniendo puntos guía y números de página, en vez de
convertirlo en un único párrafo ilegible.

## Context

`pdf2docx` entrega cada página de TOC como **un solo párrafo**: a veces con `w:br` entre
líneas y a veces con **un run por línea y sin ningún salto explícito**. El reflujo no corta
esas líneas (la anterior termina en número de página y la siguiente empieza en mayúscula),
así que las une con espacios y todo el índice queda en una línea.

Ejemplo real, `output/Volumen 1 World Project.epub`:

- El TOC es **un `<p>` de 933 caracteres** con **8 entradas** y 8 grupos de puntos guía.
- En el DOCX no hay `w:br`: `pdf2docx` deja **un run por línea** y el reflujo los une con
  espacios, así que el índice queda en una sola línea:
  `Personajes .... 4 Prologo .... 5 Capítulo I: ... 17 ...`
- En otros libros pasa lo mismo con `w:br` internos (Volumen Premium/My quiet blacksmith,
  9/9; Haburare 9/9; Poison King 15/15; Isekai Soudouki 5/5; Incubus 47/47).
- Caso límite de Incubus: la línea de `Capítulo XXXII` termina en `200` **sin puntos guía**
  en el PDF; el pase debe cerrar también una línea con título y página al final aunque no
  tenga puntos.
- Las entradas **no se pierden** en ningún caso; el problema es solo de presentación.

El mismo patrón aparece en `Volumen 1 World Project` (TOC en p3), `ISEKAI TENSEI SOUDOUKI 1`
(p6), `Incubus Banishement Vol 1` (p3–4) y en los libros marcados como correctos. Es un
problema de **presentación**, independiente del troceado de capítulos.

Fuera de alcance de esta spec: excluir las páginas de TOC del cuerpo/nav y corregir
capítulos duplicados o desordenados por el mapeo página→sección (spec 05). En
`My quiet blacksmith life in another world 1.epub` los capítulos 2, 3 y 4 aparecen
duplicados; eso **no** lo arregla esta spec.

## Proposed change

1. Nuevo `src/pdf_to_epub/core/docx/toc.py`:
   - `_TOC_CLOSE_RE`: línea que cierra una entrada, con puntos guía y número de página al
     final (`(?:\.{4,}|·{3,}|…{2,})\s*(?:\d{1,4}|[ivxlcdm]{1,7})\s*$`). Además, una línea
     que empieza por un título de capítulo/parte y termina en número de página **sin puntos**
     también cierra (caso Incubus XXXII).
   - `looks_like_toc(text) -> bool`: no es heading ni contiene imagen, y el texto tiene al
     menos **3** cierres con puntos guía + página y **3** grupos de puntos. Conservador:
     prosa con `...` no cumple.
   - `format_toc_paragraphs(document) -> int`:
     - recorre los párrafos del cuerpo y detecta sobre `paragraph.text` (sin consumir);
     - construye las líneas visuales: parte por `w:br`/`w:cr` si existen; si no, usa **un
       grupo por run** (pdf2docx suele emitir un run por línea);
     - agrupa las líneas en entradas: una línea que **no** cierra es continuación del
       título anterior y se une con un espacio; una que cierra con puntos + página (o con
       título + página sin puntos) termina la entrada;
     - las líneas sin puntos anteriores a la primera entrada se emiten como párrafo aparte
       (p. ej. `Contenido`/`TABLA DE CONTENIDO`);
     - fallback si todo el TOC vive en **un solo run**: partir el texto por el patrón de
       cierre (una entrada por coincidencia) y separar entradas pegadas
       (`200 Capítulo XXXIII…`) antes de crear los párrafos; en ese caso se pierde el
       formato inline;
     - reemplaza el párrafo original por un `w:p` por entrada/encabezado, conservando
       `w:pPr`, runs y formato inline en el caso normal;
     - marca cada párrafo con el estilo `TOC Entry`; `heading_level` devuelve 0 para los
       estilos que empiezan por `TOC`, para que una entrada como `Capítulo XXXII … 200`
       no se convierta en capítulo;
     - devuelve el número de entradas formateadas.
2. `toc.py` reutiliza `reflow._collect_tokens` para trocear runs y breaks (sin cambios en
   `reflow.py`).
3. `clean.py`: llamar a `format_toc_paragraphs(document)` **antes** de
   `reflow_document(document)`, para que el reflujo no destruya los `w:br`. Añadir
   `format_toc: bool = True` a `clean_document`.
4. `config.py` y `cli.py`: `ConversionOptions.format_toc: bool = True` y flag
   `--no-format-toc` (mismo patrón que `--no-reflow`).
5. `models.py`: `DocxCleanReport.formatted_toc_entries: int = 0`; el CLI puede mostrarlo en
   el resumen si ya muestra contadores de limpieza.
6. Documentación viva: `docs/arquitectura.md` (sección de reflujo/limpieza) y
   `docs/features.md`.

## Technical decision

- **Formatear, no borrar.** El usuario quiere leer el índice original; se conservan puntos
  guía y números de página.
- **Antes del reflujo.** El `w:br` es la única señal de línea; si el reflujo lo convierte en
  espacio, la información se pierde. Por eso el pase va antes.
- **Detección conservadora.** Solo se tocan párrafos con varios puntos guía y cierres con
  página. Un párrafo normal con `...` no cumple y queda intacto. Una entrada sin puntos
  (Incubus XXXII) se acepta solo si la línea empieza por un título reconocible y termina en
  página.
- **Una entrada por párrafo.** El renderizador XHTML ya envuelve cada `w:p` en `<p>`, así
  que no hace falta CSS nuevo ni `<br>`.
- **Continuaciones.** Los títulos partidos en dos líneas se unen con un espacio; es
  preferible a cortar una entrada en dos párrafos.
- **No cambia el troceado.** Solo añade párrafos; si el TOC está dentro de un capítulo,
  sigue ahí. La exclusión del TOC del nav es spec 05.
- **Estilo `TOC Entry`.** Marcar los párrafos del índice evita que `split_chapters` los
  trate como headings por el texto: sin esto, la entrada de Incubus sin puntos se convertía
  en un capítulo falso que se tragaba el resto del índice.
- **Idempotente.** Tras el pase no quedan `w:br` en esos párrafos; ejecutarlo de nuevo no
  hace nada.

## Affected files

- `src/pdf_to_epub/core/docx/toc.py` (nuevo)
- `src/pdf_to_epub/core/docx/clean.py`
- `src/pdf_to_epub/core/epub/split.py`
- `src/pdf_to_epub/core/models.py`, `config.py`, `cli.py`
- `tests/core/docx/test_toc.py` (nuevo)
- `docs/arquitectura.md`, `docs/features.md`, `docs/uso.md`
- `specs/0.3.0/00-changelog.md`

## Tests

- Párrafo con 3 entradas y encabezado `Contenido` separadas por `w:br` → 4 párrafos, texto
  y puntos/números intactos.
- Párrafo con 3 entradas **sin** `w:br` (un run por línea) → mismas entradas separadas.
- TOC entero en **un solo run** → fallback de texto: una entrada por párrafo (sin formato
  inline).
- Entrada sin puntos guía (`Capítulo XXXII … 200`) → se separa de la siguiente.
- Entradas pegadas (`200 Capítulo XXXIII …`) en un solo run → se separan.
- Entrada partida en dos líneas → se une en un solo párrafo.
- Prosa normal con `...` y sin números de página → no se toca.
- Las entradas del TOC reciben el estilo `TOC Entry` y `heading_level` devuelve 0, incluso
  para una entrada sin puntos (`Capítulo XXXII … 200`).
- Heading o párrafo con imagen → no se toca.
- `clean_document` con `format_toc=True` deja el TOC en párrafos separados; con
  `format_toc=False` se mantiene el comportamiento actual.
- El pase es idempotente.
- Integración manual: regenerar `My quiet blacksmith`, `Volumen 1 World Project`,
  `ISEKAI TENSEI SOUDOUKI 1`, `Incubus`, `Haburare` y `Poison King`; comprobar que el TOC
  tiene una entrada por `<p>` y que el número de entradas no baja (9, 8, 5, 47, 9, 15).
- `uv run pytest -q` y `uv run ruff check .` pasan.

## Acceptance criteria

- El TOC original de `My quiet blacksmith life in another world 1.epub` (y del resto de la
  lista) se ve como una entrada por línea, con sus puntos y números de página.
- No se pierde ni se altera ninguna entrada del TOC.
- El TOC **no genera capítulos**: en Incubus, el capítulo `Prologo` es el primero y el índice
  queda completo en el front matter.
- El texto ajeno al TOC no cambia (mismos caracteres, mismos párrafos).
- Con `--no-format-toc` se conserva el comportamiento anterior.
- El troceado de capítulos no cambia en esta spec (los duplicados de Volumen siguen y se
  abordan en la 05).
- `uv run pytest -q` y `uv run ruff check .` pasan.
