---
code: "07"
title: "Patrones de título, normalización y front matter"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-06
tags: [spec, sdd, capitulos, titulos, normalizacion, front-matter]
affected_files:
  - src/pdf_to_epub/core/text.py
  - src/pdf_to_epub/core/models.py
  - src/pdf_to_epub/core/pdf/chapters.py
  - src/pdf_to_epub/core/docx/headings.py
  - src/pdf_to_epub/core/docx/toc.py
  - src/pdf_to_epub/core/epub/split.py
  - src/pdf_to_epub/core/epub/builder.py
  - src/pdf_to_epub/core/export.py
  - tests/core/test_text.py
  - tests/core/pdf/test_chapters.py
  - tests/core/docx/test_headings.py
  - tests/core/docx/test_toc.py
  - tests/core/epub/test_split.py
  - tests/core/epub/test_builder.py
  - tests/core/test_export.py
  - docs/arquitectura.md
  - docs/features.md
  - TODO.md
  - specs/0.3.0/00-changelog.md
---

# 07. Patrones de título, normalización y front matter

## Purpose

Reconocer capítulos cuyos títulos no cumplen la heurística tipográfica actual, normalizar
el texto que llega al TOC y sacar del nav el front matter (portadilla, índice, créditos y
título del libro) sin perderlo del cuerpo del EPUB.

## Context

Tras la spec 06 el pipeline detecta capítulos por outline o tipografía, pero quedan casos
sistemáticos:

- **Descent**: sin outline; los títulos `C1 - …` están en negrita a 12 pt, el mismo tamaño
  que el cuerpo, así que la tipografía no los ve. Salen 2 capítulos para 100.
- **Assassin**: la tipografía une el título de 16.1 pt con la primera línea de cuerpo de
  12 pt y descarta el título por longitud; faltan `Capítulo VIII` y `XIII`.
- **Imouto 01**: el título se parte en dos líneas (`(Batall` / `a a Muerte)`) y la unión
  mete un espacio dentro de la palabra; además `epílogo` sale en minúscula.
- **NGNL 01**: el outline agrupa `Cap 3, 4 y Epilogo` en una sola entrada y los títulos
  son genéricos o llevan prefijo de scan (`[KKLR] … - Cap 1`).
- **Divine**: 400 títulos `Capítulo N Título` sin dos puntos y `Sinopsis :` con espacio.
- **Myst / Trench**: el título real está partido o repetido en el cuerpo
  (`Capítulo 55` + `Sociedad Cielo y Tierra.`; dos o tres párrafos que recomponen el
  título) y Trench deja al final del capítulo fragmentos del título siguiente.
- **Tres Cuerpos / Sentouin / Rakuraku / Poison / Haburare**: el primer capítulo del EPUB
  es el front matter y aparece en el nav como si fuera el título del libro.
- **Volumen 1 World Project**: `Personajes` y `Cortesía` no se detectan porque su página
  tiene menos de 200 caracteres de cuerpo.
- **My Daughter**: el índice original sin puntos guía queda en un solo párrafo (“blob”)
  dentro del front matter.

`data/pdfs/test-books/Trench Crusade Lore Traducido.pdf` se añadió al corpus para esta
spec; el resto del corpus también está en `test-books/`.

## Proposed change

1. **Normalización compartida (`core/text.py`)**
   - Nuevo `normalize_title(text)`:
     - colapsa espacios y quita el espacio antes de `:`;
     - capitaliza la primera letra alfabética, respetando comillas y guillemets;
     - corrige etiquetas: `Capitulo` → `Capítulo`, `Prologo` → `Prólogo`,
       `Epilogo` → `Epílogo`;
     - inserta `: ` cuando falta separador tras el número/romano:
       `Capítulo 397 De regreso…` → `Capítulo 397: De regreso…`;
     - convierte `-`, `–` y `—` en `: ` solo para `Capítulo`/`Chapter`/`Cap`;
     - conserva estilos existentes: `C1 - Título`, `Capítulo 1 | “…”` y `Capítulo 1: …`;
     - reduce una etiqueta suelta con dos puntos (`Sinopsis :` → `Sinopsis`).
   - Nuevo `is_bare_volume_title(text)` para `Volumen N`, `Volume N`, `Tomo N`, `Libro N`.
   - `chapter_title()` devuelve el título normalizado y rechaza los volúmenes sueltos.

2. **Detección por patrones (`core/pdf/chapters.py`)**
   - Nuevo escaneo `_read_patterns(doc)` sobre la banda superior (35 %):
     - reconoce `C1 - Título`, `Capítulo/Chapter/Cap N`, `1. Título`,
       `Prólogo/Epílogo/Interludio/Sinopsis/Personajes/Cortesía/Palabras del Autor`,
       `Extra`, `Parte N` y `Arco/Tomo/Volumen` **con subtítulo**;
     - exige negrita, tamaño `>= body * 1.15` o página con menos de 200 caracteres de
       cuerpo; así entran `Sinopsis` (Descent), `Personajes`/`Cortesía` (World Project) y
       los títulos a tamaño de cuerpo en negrita;
     - descarta páginas de índice, números de página, `Volumen N` suelto y líneas
       repetidas en `max(3, 20 %)` de las páginas (running headers);
     - normaliza cada título con `normalize_title()`.
   - `_read_typography()`:
     - solo une líneas si el tamaño difiere <= 1 pt, o si ambas son >= 1.15× el cuerpo y
       difieren <= 5 pt; el hueco vertical máximo baja a 1.6× el tamaño. Esto evita unir
       título y cuerpo (Assassin VIII/XIII);
     - une líneas partidas sin espacio cuando la siguiente empieza por `a`/`e`/`o` y la
       anterior termina en consonante (`Batall` + `a a Muerte` → `Batalla a Muerte`);
     - normaliza los títulos detectados.
   - Sin outline y con `allow_hidden=True`, se fusionan tipografía y patrones: en la misma
     página se prefiere el título más largo cuando uno contiene al otro; se deduplica por
     `(page, title.casefold())` y se ordena por página. `allow_hidden=False` sigue
     devolviendo `[]` si no hay outline.

3. **Outline limpio y agrupado (`core/pdf/chapters.py`)**
   - `_read_outline()` descarta:
     - entradas que coinciden con `doc.metadata.title` (Tres Cuerpos);
     - `Cubrir`, `Portada`, `Portadilla`, `Créditos`, `Copyright`, `Dedicatoria`,
       `Ilustraciones`, `Tabla de contenidos`/`Contents`/`Índice`;
     - `Volumen N`/`Volume N`/`Tomo N` sueltos (Sentouin).
   - Si el título del outline es genérico (`Cap N`, `Capítulo N`) o lleva prefijo de scan
     (`[…]`), se prefiere el patrón real de esa página
     (`Capítulo 1 - Principiante/Amateur`).
   - Si una entrada level-1 agrupa varios capítulos (≥ 2 marcas de capítulo), se expande
     escaneando su rango de páginas hasta la siguiente entrada level-1: NGNL 01 pasa de
     `Cap 3, 4 y Epilogo` a `Capítulo 3`, `Capítulo 4` y `Epílogo`.

4. **Anclaje de headings más seguro (`core/docx/headings.py`)**
   - El título se busca con una comparación “squashed” (minúsculas, solo letras/números):
     así un título normalizado con `:` encuentra el DOCX sin `:`, y un título partido
     (`Batall a a Muerte`) casa con el del PDF (`Batalla a Muerte`).
   - Se ordenan los candidatos: párrafo completo > título al inicio del párrafo > título
     tras puntuación de cierre; se evita el match a media frase sin puntuación previa
     (Trench: no se parte “Durante trescientos años, el Principado…”).
   - Cuando el título ocupa todo el párrafo, el heading se reescribe con el título del
     PDF, conservando `pPr`/`sectPr`; si está soldado, se inserta el heading con el título
     normalizado y se recorta el resto.

5. **Front matter fuera del nav (`models.py`, `split.py`, `builder.py`, `export.py`)**
   - `Chapter` añade `in_toc: bool = True`.
   - El capítulo implícito anterior al primer heading se marca `in_toc=False` cuando hay
     al menos otro capítulo; sigue en el spine (texto e imágenes) y deja de aparecer en el
     nav. Si el libro tiene un único capítulo, se mantiene en el nav.
   - `builder` construye `book.toc` solo con `in_toc=True`.
   - `extract_docx_chapters` aplica la misma normalización y limpieza de títulos.

6. **Limpieza de títulos en el cuerpo (`epub/split.py` + `export.py`)**
   - Helper compartido que compara con la forma “squashed”.
   - **Al inicio del capítulo**: se consumen hasta 3 párrafos cortos (<= 120 caracteres)
     cuya concatenación recompone el propio título (`Armamento de la` +
     `Cruzada de Trincheras`; `Capítulo 55` repetido). Si el título es genérico y el
     siguiente párrafo corto parece subtítulo (`Sociedad Cielo y Tierra.`), se compone
     `Capítulo 55: Sociedad Cielo y Tierra` y se elimina del cuerpo.
   - **Al final del capítulo**: se consumen hasta 3 párrafos cortos cuya concatenación es
     sufijo del título del capítulo siguiente (Trench deja de cerrar un capítulo con el
     título del siguiente).
   - No se aplica a párrafos con imagen/tabla, diálogo ni frases de cuerpo en minúscula.

7. **Índice sin puntos guía (`core/docx/toc.py`)**
   - `_looks_like_toc` acepta también un párrafo que empieza por cabecera de índice y
     tiene >= 3 líneas visuales/runs. Se parte en `TOC Entry` como ya hace con puntos
     guía, sin crear capítulos.
   - My Daughter deja de tener el índice en un solo párrafo.

8. **Documentación viva**
   - `docs/arquitectura.md`: patrones, normalización, front matter/nav y limpieza de
     títulos.
   - `docs/features.md`: nuevas capacidades y límites (jerarquía L2 pendiente).
   - `TODO.md` y `specs/0.3.0/00-changelog.md` al cerrar.

## Technical decision

- **Patrones como complemento, no sustituto.** La tipografía sigue detectando secciones
  sin prefijo (`Sección`, `Armamento de la Cruzada…`); los patrones cubren títulos a
  tamaño de cuerpo, etiquetas y páginas con poco texto.
- **Normalizar al detectar, anclar sin normalizar.** El título que se muestra se normaliza,
  pero el anclaje compara sin puntuación ni espacios para no romper el DOCX.
- **Front matter con `in_toc`, no borrado.** Se conserva el texto/imágenes de portadilla,
  índice y créditos en el spine; solo desaparece del nav. `TODO`/reportes distinguirán
  “capítulos (spine)” de “entradas de nav”.
- **Volumen suelto = front matter.** `Volumen 01`, `Volume 2`, etc. no son capítulos; un
  `Volumen N: Título` sí.
- **Limpieza acotada.** Solo párrafos cortos (<= 120 caracteres), máximo 3, al inicio/fin
  del capítulo y con comparación completa/sufijo; no se tocan párrafos largos ni con
  imágenes.
- **Jerarquía L2 fuera de alcance.** Los niveles 2 del outline (Tres Cuerpos, NGNL
  “Parte N”, relatos de Poison) no se convierten en capítulos ni en TOC anidado en esta
  spec; se evaluará en una spec posterior.
- **Sin OCR ni cambios de imágenes.** Trench se limita a texto; portada e imágenes siguen
  en 08/10.

## Affected files

- `src/pdf_to_epub/core/text.py`, `models.py`
- `src/pdf_to_epub/core/pdf/chapters.py`
- `src/pdf_to_epub/core/docx/headings.py`, `docx/toc.py`
- `src/pdf_to_epub/core/epub/split.py`, `epub/builder.py`
- `src/pdf_to_epub/core/export.py`
- `tests/core/test_text.py` (nuevo), `tests/core/pdf/test_chapters.py`,
  `tests/core/docx/test_headings.py`, `tests/core/docx/test_toc.py`,
  `tests/core/epub/test_split.py`, `tests/core/epub/test_builder.py`,
  `tests/core/test_export.py`
- `docs/arquitectura.md`, `docs/features.md`, `TODO.md`,
  `specs/0.3.0/00-changelog.md`

## Tests

- `normalize_title`: mayúscula inicial, `Capitulo/Prologo/Epilogo`, `Sinopsis :`,
  `Capítulo 397 De regreso…`, `C1 - …`, `Capítulo 1 | “…”`, `Volumen 01`.
- Patrones: `C1 -` a 12 pt negrita; `Personajes`/`Cortesía` en página con poco texto;
  `Capítulo N` a tamaño de cuerpo; descarte de `Volumen 01` suelto y de running headers.
- Tipografía: no unir 16 pt con 12 pt (Assassin); unir `(Batall` + `a a Muerte)`.
- Outline: descartar título del libro/volumen/ilustraciones; preferir patrón de página;
  expandir `Cap 3, 4 y Epilogo` en tres capítulos.
- Headings: anclaje sin `:`; título reescrito desde el PDF; no partir a media frase;
  paréntesis de cierre conservados.
- Split/export: front matter `in_toc=False`; título repetido al inicio eliminado; subtítulo
  genérico compuesto; fragmentos del título siguiente eliminados; `Volumen 01` no crea
  capítulo; export de texto coincide con el EPUB.
- Builder: capítulo `in_toc=False` sigue en spine y no en `book.toc`.
- TOC: índice sin puntos guía se parte en entradas.
- `uv run pytest -q` y `uv run ruff check .`.

## Acceptance criteria

Se medirá sobre los PDFs de `data/pdfs/test-books/`. `spine` incluye el front matter;
`nav` lo excluye.

| Libro | Spine / nav medidos | Comprobación |
| --- | --- | --- |
| Descent C001–100 | 103 / 102 | Sinopsis, Prólogo y C1–C100; títulos `C1 - …` |
| Descent C101–200 | 102 / 101 | Sinopsis y C101–C200 |
| Descent C201–244 | 46 / 45 | Sinopsis y C201–C244 |
| My Daughter | 19 / 18 | Front matter fuera del nav; índice ya no es un blob |
| Tres Cuerpos | 7 / 6 | Sin la entrada de portada; L2 sigue fuera |
| Sentouin | 54 / 53 | `Volumen 01` fuera; incluye reportes y back matter reales |
| Assassin | 22 / 21 | Incluye Personajes, VIII, XIII y perfiles finales |
| Isekai Rakuraku | 7 / 6 | Front matter fuera; incluye `«Palabras del Autor»` |
| Imouto 01 | 8 / 7 | `Batalla a Muerte` unido; `Epílogo` capitalizado |
| Poison | 15 / 14 | Front matter fuera; subentradas planas |
| NGNL 01 | 8 / 7 | Prólogo, Cap 1–4, Epílogo y `Palabras del Autor` |
| NGNL 08 | 7 / 6 | Sin regresiones |
| Divine | 402 / 401 | Títulos `Capítulo N: …`; `Sinopsis` |
| Trench Crusade | 43 / 43 | Sin títulos duplicados ni fragmentos del siguiente |
| Volumen 1 World Project | 9 / 8 | Incluye Personajes y Cortesía |
| Haburare | 10 / 9 | Incluye `【 Contenido Extra… 】` sin fragmentos |
| Myst | 102 / 101 | `Capítulo 55: Sociedad Cielo y Tierra`; sin duplicados |
| blacksmith | 10 / 9 | Sin regresiones |
| Incubus | 48 / 47 | Sin regresiones |
| Isekai 001–064 | 65 / 64 | Sin regresiones |

DUAL no se midió: el PDF no está en `data/pdfs/test-books/` (solo hay un EPUB en
`output/`).

- Sin fallos nuevos en `uv run pytest -q` ni en `uv run ruff check .`.
- Fuera de alcance: jerarquía L2/TOC anidado, títulos-imagen (Sentouin), headers
  multilínea de Assassin, portada (08) e imágenes (10); se anotan como pendientes.
