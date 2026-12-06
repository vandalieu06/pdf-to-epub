---
code: "06"
title: "Detección de headings por tipografía"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-06
tags: [spec, sdd, capitulos, tipografia, pdf]
affected_files:
  - src/pdf_to_epub/core/pdf/chapters.py
  - src/pdf_to_epub/core/pipeline.py
  - src/pdf_to_epub/core/epub/split.py
  - tests/core/pdf/test_chapters.py
  - tests/core/test_pipeline.py
  - docs/arquitectura.md
  - docs/features.md
  - specs/0.3.0/00-changelog.md
---

# 06. Detección de headings por tipografía

## Purpose

Recuperar capítulos cuando el PDF **no tiene outline** y los títulos no siguen los patrones
textuales habituales (`Capítulo…`, `Chapter…`): usar tamaño de fuente, negrita, posición en
la página y líneas consecutivas para detectar los headings reales.

## Context

Hoy `core/pdf/chapters.py` solo conoce el outline (`doc.get_toc()`) y los títulos tapados
por una imagen (`_read_hidden`). Si no hay ninguno, el troceado depende de los párrafos del
DOCX y se pierden capítulos. Casos medidos:

- **Incubus Banishement Vol 1**: sin outline; cuerpo **13.9 pt**, títulos **16.1 pt** al
  inicio de página. Salen **38 capítulos para 47 entradas** del índice.
- **Trench Crusade Lore Traducido**: sin outline; cuerpo **14 pt**, secciones **36/48 pt**.
  Sale **1 capítulo**.
- **Imouto ga Onna Kishi Gakuen 01**: sin outline; cuerpo **12 pt**, títulos **17 pt**. El
  Capítulo 1 mide 125 caracteres y se pierde por el límite de `chapter_title` (>100).
- **No Game No Life 01/08**: cuerpo 12/11.2 pt, capítulos 15.8/16 pt; las “Parte N” son
  13/11.2 pt. En el Vol 01, `webnovel` descarta los capítulos reales como stubs.
- **Divine_E...of_Death**: sin outline; 400 títulos de **24 pt** y cuerpo pequeño; el
  índice se coló como capítulos y faltan 56.
- **Volumen 1 World Project**: sin outline; puede haber secciones por tipografía, pero
  `_read_hidden` puede devolver falsos positivos antes.
- **Descent** (`C1 - Título`, 12 pt = cuerpo), **Isekai Nonbiri 414–741** (14 pt bold =
  cuerpo, dentro de tablas) y **Harem Bandit** (títulos-imagen/folios) no se arreglan aquí:
  necesitan patrones/normalización (07), tablas (09) o títulos-imagen (13).

## Proposed change

1. `src/pdf_to_epub/core/pdf/chapters.py`:
   - nuevo `_read_typography(doc) -> list[PdfChapterStart]` con `source="typography"`:
     - calcula el **tamaño de cuerpo** como la mediana de los tamaños de línea;
     - recorre las líneas de cada página (`page.get_text("dict")`);
     - descarta páginas de índice (`is_toc_page`), páginas con menos de 200 caracteres de
       cuerpo (portadillas/créditos), líneas que son solo número de página y líneas vacías;
     - una línea es candidata si:
       - la mayoría de sus caracteres (≥60 %) usa un tamaño `>= body * 1.4`, **o**
         `>= body + 1.5 pt` y está en negrita;
       - está en la banda superior de la página (35 %);
       - no es un drop cap (un carácter grande seguido de texto de cuerpo);
       - no es una etiqueta de front matter (`Autor`/`Ilustrador`/`Traducción`…);
       - tiene entre 2 y 200 caracteres;
     - une líneas candidatas consecutivas con tamaño a ±5 pt y poco espacio vertical en un
       solo título (títulos de dos líneas o título + subtítulo);
     - deduplica por `(page, title.casefold())` y descarta títulos repetidos en ≥20 % de
       las páginas (running headers).
   - `read_pdf_chapters` usa el orden **outline → typography → hidden**:
     - si hay outline, manda;
     - si no y `allow_hidden=False`, devuelve `[]` (el pre-chequeo de `auto` solo quiere
       outline);
     - si no y `allow_hidden=True`, usa typography si aporta ≥3 capítulos; si no, prueba
       `_read_hidden` y, como último recurso, devuelve lo que haya encontrado typography.
2. `src/pdf_to_epub/core/pipeline.py`:
   - usar el **`.clean.pdf`** para `read_pdf_chapters` (cabeceras/pies ya redactados) en
     lugar del PDF original;
   - en `auto`, si no hay outline, leer la detección PDF (typography/hidden); si aporta
     **≥3 capítulos**, resolver a `book`; si aporta menos, ignorarla y decidir por headings;
   - en `book`, usar los capítulos detectados; si no hay y el modo fue explícito, volver a
     `read_pdf_chapters` con `allow_hidden=True`;
   - `webnovel` explícito sigue sin usar la detección PDF.
3. `src/pdf_to_epub/core/epub/split.py` y `core/export.py`:
   - `heading_level(..., textual=False)` para que solo cuenten estilos `Heading`/`Title`;
   - `split_chapters(..., textual_headings=...)` y
     `extract_docx_chapters(..., textual_headings=...)`;
   - cuando el PDF aporta capítulos, el pipeline pasa `textual_headings=False`: los
     `Capítulo…` del DOCX no crean capítulos duplicados; solo los headings inyectados;
   - se ignora un heading cuyo título sea igual al capítulo actual (títulos repetidos en la
     fuente, p. ej. Incubus/Myst) y su cuerpo se une al capítulo.
4. `src/pdf_to_epub/core/docx/headings.py`: `_has_heading(..., textual=False)` en modo PDF,
   para que un `Capítulo…` textual no bloquee la inyección del heading real.
5. Tests nuevos/ajustados:
   - PDF sintético con cuerpo 12 y títulos 20 al inicio de página → `source="typography"`;
   - drop cap (72 pt + cuerpo) no se detecta;
   - título de dos líneas se une;
   - página TOC no genera headings;
   - título de >100 caracteres se conserva (no pasa por `chapter_title`);
   - `allow_hidden=False` sigue devolviendo `[]` sin outline;
   - pipeline: detección PDF con ≥3 capítulos y muchos headings en DOCX → `book`;
   - headings textuales desactivados + heading estilizado → solo el estilizado;
   - título repetido con cuerpo entre medias → un solo capítulo;
   - heading textual no bloquea el fallback estricto.
6. Documentación viva: `docs/arquitectura.md` (detección de capítulos y modo `auto`) y
   `docs/features.md`.

## Technical decision

- **Tipografía solo cuando no hay outline.** El outline sigue siendo la fuente más fiable;
  la tipografía es el fallback para libros sin outline.
- **Cuerpo relativo al documento.** La mediana de tamaños de línea da el cuerpo real:
  16.1/13.9 (Incubus) solo se detecta por la negrita; 36/14 (Trench) por ratio; 13/12
  (partes de NGNL) queda fuera.
- **Banda superior + primera línea.** Los títulos de capítulo suelen abrir página; exigir
  la banda superior evita pull quotes, captions y texto destacado a media página.
- **Páginas de poco texto fuera.** Las portadillas, créditos y páginas de cubierta tienen
  <200 caracteres de cuerpo; no generan capítulos.
- **Drop caps fuera.** Un “D” de 72 pt seguido de cuerpo no es un título; se exige que la
  mayoría de caracteres de la línea sea grande.
- **Multilínea.** Los títulos de dos líneas —o título + subtítulo con tamaños cercanos— se
  unen antes de crear el `PdfChapterStart`.
- **Headers repetidos fuera.** Un título que aparece en ≥20 % de las páginas es un running
  header, no un capítulo.
- **`.clean.pdf`.** Detectar sobre el PDF limpio evita que un running header de 14 pt se
  convierta en un capítulo en cada página (Harem, Assassin).
- **Sin headings textuales cuando el PDF manda.** Si el PDF aporta capítulos, el DOCX no
  vuelve a trocear por `Capítulo…` textuales; se usan los headings inyectados. Si no, cada
  título aparecía dos veces (Incubus 70, Divine 443, NGNL 34).
- **Títulos repetidos.** Un heading con el mismo título que el capítulo actual se ignora y
  su cuerpo se une al capítulo (páginas que repiten el título, Incubus/Myst).
- **Riesgo controlado.** Si la detección PDF devuelve menos de 3 capítulos, `auto` no
  cambia de modo; los libros sin títulos de texto siguen como hoy.

## Affected files

- `src/pdf_to_epub/core/pdf/chapters.py`
- `src/pdf_to_epub/core/pipeline.py`
- `src/pdf_to_epub/core/epub/split.py`
- `src/pdf_to_epub/core/export.py`
- `src/pdf_to_epub/core/docx/headings.py`
- `tests/core/pdf/test_chapters.py`, `tests/core/test_pipeline.py`
- `tests/core/epub/test_split.py`, `tests/core/test_export.py`,
  `tests/core/docx/test_headings.py`
- `docs/arquitectura.md`, `docs/features.md`, `TODO.md`
- `specs/0.3.0/00-changelog.md`

## Tests

- Cuerpo 12 + títulos 20 al inicio → un capítulo por título, `source="typography"`.
- Título de dos líneas (20 pt) → un solo capítulo con el texto unido.
- Drop cap 72 pt + cuerpo 12 → no se detecta.
- Página de índice con puntos guía → no se detecta.
- Título de 125 caracteres → se conserva (sin límite de `chapter_title`).
- `allow_hidden=False` sin outline → `[]`.
- Pipeline: detección PDF con ≥3 capítulos y DOCX con ≥20 headings → `auto` resuelve
  `book`; `--split-mode webnovel` explícito se respeta.
- `textual_headings=False` ignora un `Capítulo 1` sin estilo y mantiene el heading
  estilizado.
- Título repetido con cuerpo entre medias → un solo capítulo.
- Heading textual no bloquea el fallback estricto de inyección.
- `uv run pytest -q` y `uv run ruff check .` pasan.

## Acceptance criteria

- **Incubus**: pasa de 38 a **47 capítulos** (los del índice), sin el capítulo falso del
  TOC y sin títulos duplicados.
- **Trench Crusade**: pasa de 1 capítulo a **43** secciones (incluye portadilla); el resto
  es contenido del libro, no capítulos falsos.
- **Imouto 01**: **8** capítulos (front matter + 7); se recupera el Capítulo 1 de 125
  caracteres.
- **No Game No Life 01/08**: **4/7** entradas (outline; sin las “Parte N”); los capítulos
  reales no se pierden.
- **Divine**: **402** (front matter + Sinopsis + 400 capítulos), sin los 24 stubs del
  índice ni los 56 capítulos perdidos.
- **Haburare**: 10 (front matter + 9), completo según su TOC; **Poison King**: 15, completo.
- **Controles**: Isekai 001–064 sigue en 64; Isekai 414–473 en 32; Myst 101 sin títulos
  sucios; My Daughter 19 sin duplicados; blacksmith 10; Tres Cuerpos 8; DUAL 101; Descent 2
  (Prólogo textual, se afina en 07).
- **Fuera de alcance**: Descent (`C1 -`), Isekai 414–741 (tablas/bold), Harem y Sentouin
  (títulos-imagen). `uv run pytest -q` y `uv run ruff check .` pasan.
