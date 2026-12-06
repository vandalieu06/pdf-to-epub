---
code: "03"
title: "Capítulos anclados al título real en PDFs de scroll"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-05
tags: [spec, sdd, capitulos, docx]
affected_files:
  - src/pdf_to_epub/core/docx/headings.py
  - tests/core/docx/test_headings.py
  - tests/core/test_pipeline.py
  - docs/arquitectura.md
  - docs/features.md
  - specs/0.3.0/00-changelog.md
---

# 03. Capítulos anclados al título real en PDFs de scroll

## Purpose

Que los capítulos se corten **donde está el título real** y no al principio de la página,
para que un PDF de webnovel en modo scroll (sin salto de página por capítulo) no genere
capítulos que empiezan con el final del anterior ni títulos duplicados en el cuerpo.

## Context

Muchos PDFs de webnovel se generan imprimiendo una página web en scroll: los capítulos **no
empiezan en una página nueva**, así que el título cae a media página, a veces justo después
del final del capítulo anterior. El outline del PDF sí es correcto; el problema es dónde se
ancla el corte en el DOCX.

Caso real: `data/pdfs/DUAL CULTIVATION 1- 100.pdf`.

- 412 páginas y un outline de **100 entradas correctas** (título + página).
- 92 de 100 títulos empiezan por debajo de `y=150` (mediana `y≈376` de 842): están a
  media página.
- `auto` resuelve a `book` porque los títulos llevan prefijo de serie
  (`Cultivación Dual – Capítulo 1: …`) y `chapter_title()` solo reconoce líneas que
  **empiezan** por `Capítulo/Chapter`.
- `inject_missing_headings` inserta el `Heading 1` en `children[0]` de la página
  (`src/pdf_to_epub/core/docx/headings.py:86`), así que el corte queda hasta una página
  antes del título real.

Resultado medido en el EPUB/DOCX actual:

- 102 capítulos (2 de front matter + 100 reales).
- **100/100 capítulos con el título duplicado**: `<h1>` inyectado + título original que
  sigue en el cuerpo como párrafo en negrita.
- **94/100 capítulos empiezan con texto del capítulo anterior**: 555 párrafos y 89 342
  caracteres (~12 % del libro) asignados al capítulo equivocado.
- Ejemplo: `chapter_0100.xhtml` (Cap. 99) arranca con el final del Cap. 98; el Cap. 2
  arranca con 7 párrafos del Cap. 1.
- 13 títulos están soldados al primer párrafo del cuerpo y el del Cap. 1 al front matter,
  así que no siempre son un párrafo independiente que se pueda "promover".

## Proposed change

1. `src/pdf_to_epub/core/docx/headings.py`:
   - Helper de comparación: `normalize_text(...).casefold()` (reutiliza `core/text.py`).
   - `_find_title(children, title, document)`: busca el título normalizado como subcadena
     en el texto normalizado de los `w:p` de la página; devuelve el párrafo y los offsets
     `[inicio, fin)` del título.
   - `_split_paragraph_at(...)`: parte el párrafo en `[prefijo] [título] [sufijo]`,
     conservando runs, formato inline y `w:pPr` en prefijo/sufijo; el título se convierte
     en `Heading 1` con `_heading_paragraph`.
   - `inject_missing_headings(...)`: para cada capítulo del outline, en su página:
     1. Si el título ya es un párrafo `Heading 1` → no hacer nada.
     2. Si el título es un párrafo suelto (texto normalizado igual al título) → darle
        estilo `Heading 1`, sin insertar otro párrafo.
     3. Si el título está embebido (al principio del párrafo con el cuerpo, o en medio con
        front matter delante) → dividir el párrafo; el título desaparece del cuerpo.
     4. Si no se encuentra el título:
        - si la página ya tiene otro `Heading 1` → no inyectar (evita dos capítulos en la
          misma página);
        - si no → mantener el fallback actual `children[0].addprevious(...)`, para PDFs
          con títulos renderizados como imagen.
   - `_has_heading` sigue como guardarraíl, pero la decisión principal pasa a ser la
     coincidencia con el título del outline.
2. Tests unitarios en `tests/core/docx/test_headings.py` con DOCX sintéticos (páginas por
   `w:sectPr`), cubriendo título suelto, embebido al inicio, embebido en medio, título no
   encontrado y página con heading ajeno.
3. Test de integración en `tests/core/test_pipeline.py` con un PDF sintético creado con
   PyMuPDF: outline de 2 capítulos cuyos títulos caen a media página; se comprueba que el
   contenido de cada capítulo es el correcto y que el título no se duplica.
4. Documentación viva: `docs/arquitectura.md` (la inyección se ancla al título, no a la
   página) y `docs/features.md`.

## Technical decision

- **Anclar al título, no a la página.** El outline ya aporta el texto exacto del capítulo;
  la página solo dice dónde buscar. Es la señal más fiable y no depende de heurísticas de
  estilo ni de la posición vertical.
- **Partir párrafos en lugar de insertar encima.** `pdf2docx` fusiona el título con el
  párrafo siguiente (13 casos) o con el anterior (Cap. 1); promover el párrafo entero
  convertiría el cuerpo en heading. La partición conserva el orden y el texto.
- **Fallback conservador.** Si el título no aparece en el texto del DOCX (título como
  imagen), se mantiene el comportamiento por página actual; no se rompe el caso `book`
  ya soportado.
- **Sin cambios en `split.py`.** Los párrafos resultantes son `Heading 1` normales;
  `split_chapters`, `extract_docx_chapters` y `normalize_chapters` no cambian.
- **Fuera de alcance (posibles specs futuras):** reconocer el prefijo `Serie – Capítulo N`
  en `chapter_title()` para PDFs sin outline, y permitir dos capítulos que empiezan en la
  misma página (`_read_outline` deduplica por página).

## Affected files

- `src/pdf_to_epub/core/docx/headings.py`
- `tests/core/docx/test_headings.py`
- `tests/core/test_pipeline.py`
- `docs/arquitectura.md`, `docs/features.md`
- `specs/0.3.0/00-changelog.md`

## Tests

- Título suelto a media página → el `Heading 1` queda en su posición, no al inicio de la
  página, y no se duplica el texto.
- Título al inicio de un párrafo con cuerpo (`Título Cuerpo…`) → heading + párrafo de
  cuerpo sin repetir el título.
- Título en medio de un párrafo (`front matter + Título + cuerpo`) → párrafo de front
  matter, heading y párrafo de cuerpo en ese orden.
- Título no encontrado en la página y sin heading → fallback al inicio de página.
- Título no encontrado y página con otro `Heading 1` → no se inyecta.
- Se conservan las negritas/cursivas de los runs en prefijo y sufijo.
- Integración: PDF sintético con outline y títulos a media página → capítulos correctos y
  sin títulos duplicados.
- `uv run pytest -q` y `uv run ruff check .` pasan.

## Acceptance criteria

- Con `data/pdfs/DUAL CULTIVATION 1- 100.pdf` se obtienen los 100 capítulos reales (más el
  front matter) y **ningún capítulo tiene el título repetido en el cuerpo**.
- El Cap. 99 ya no empieza con el final del Cap. 98; cada capítulo empieza después de su
  título.
- En el DOCX intermedio, 0 párrafos del capítulo anterior quedan al inicio del siguiente.
- Un PDF con heading ya presente en la página no genera un heading duplicado.
- Un PDF con el título renderizado como imagen mantiene el fallback por página.
- `uv run pytest -q` y `uv run ruff check .` pasan.
