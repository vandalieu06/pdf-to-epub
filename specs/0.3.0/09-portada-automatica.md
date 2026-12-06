---
code: "09"
title: "Portada automática"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-07
tags: [spec, sdd, portada, imagenes, epub]
affected_files:
  - src/pdf_to_epub/core/cover.py
  - src/pdf_to_epub/core/models.py
  - src/pdf_to_epub/core/pdf/images.py
  - src/pdf_to_epub/core/docx/images.py
  - src/pdf_to_epub/core/pipeline.py
  - src/pdf_to_epub/core/epub/builder.py
  - tests/core/test_cover.py
  - tests/core/pdf/test_images.py
  - tests/core/docx/test_images.py
  - tests/core/epub/test_builder.py
  - tests/core/test_pipeline.py
  - docs/arquitectura.md
  - docs/features.md
  - TODO.md
  - specs/0.3.0/00-changelog.md
---

# 09. Portada automática

## Purpose

Elegir una portada real en lugar de usar a ciegas la primera imagen del PDF. La portada
debe salir de las páginas 1–3, parecerse a una cubierta (área, aspecto, tamaño, color y
texto de la página) o, si la página 1 es una portadilla con un título grande, renderizarse.
Nunca debe borrar ilustraciones interiores.

## Context

Hoy `docx.images.select_cover()` devuelve `assets[0]` y `pipeline` pasa siempre el
`rel_id` de esa primera imagen a `split_chapters`, así que se elimina del cuerpo. Eso falla
en:

- **Trench Crusade**: la primera imagen es una ilustración de la página 9 (`img_0000.jpg`,
  1005×594, xref 31); se usa como portada y desaparece del cuerpo. La página 1 tiene un
  título de 72 pt y 504 caracteres, pero **no tiene dibujos vectoriales ni imágenes**.
- **Tales of Harem 03**: la “portada” actual es una franja de 1260×112 (aspecto h/w
  0.089). La portada real está en la página 1 (1270×1800), pero **no está en el DOCX/EPUB**
  actual; hay que tomarla del PDF.
- **The Death Mage Arco 10**: no tiene imágenes ni portada; hoy ya sale sin `cover.xhtml`.
  La página 1 mide 24 pt de título y 275 caracteres, así que no debe renderizarse.
- **Arco 2/7, Yuri, Tales 01, Harem**: ya tienen portadas correctas (área 0.59–1.00,
  página 1); son controles contra regresión.
- **`--cover`**: aunque el usuario pase una portada externa, el pipeline sigue saltando la
  primera imagen interna del cuerpo (`cover_rel_ids` y `first_image` en `builder`). Debe
  conservarla.

### Baseline de portada (2026-12-07)

Evidencia: `reports/spec-09/cover-baseline.md` y
`reports/logs/spec-09-cover-baseline.json`.

- **Trench p1**: 504 chars (397 sin espacios), **0 dibujos, 0 imágenes**, título 72 pt en
  dos líneas. Los vectores no sirven como señal de portadilla.
- **Vectores**: cobertura ≤0.0133 en p1 de los 8 casos; Arco 7 p3 (texto+tabla) llega a
  0.561. No es un discriminador de cubierta.
- **Tales 03**: franja 1260×112 (h/w 0.089); su portada real p1 1270×1800 no está en el
  EPUB.
- **Arco 2 p2**: 26 imágenes casi uniformes (std 0.0), una de área 10.9 % y 1223×303.
  Área sola no basta.
- **Harem**: banner repetido en todas las páginas (occ 80); Arco 2 logo occ 46. Las
  portadas reales tienen occ 1.
- **Arco 10**: 0 imágenes; ya sin portada.
- Los EPUB de `output/` son previos a esta spec.

## Proposed change

1. **Señales de página en `pdf/images.py`**
   - `PdfImage` añade `first_page`, `first_bbox`, `first_page_size`,
     `first_page_text_chars` y `first_page_title_size` (tamaño máximo de texto).
   - `extract_pdf_images()` guarda esos datos en la primera colocación.
   - Nuevo `page_cover_signals(pdf_path, pages=(1, 2, 3))` con: tamaño de página, chars de
     texto, tamaño máximo de título, cobertura vectorial (solo informativa) e imágenes.
   - Nuevo `render_page(pdf_path, page=1, dpi=150)`.

2. **Selección de portada en `core/cover.py`**
   - `CoverImage(file_name, data, media_type, source_rel_id=None)`.
   - Candidatos:
     - assets del DOCX con `source_page` en 1–3;
     - **imágenes del PDF en páginas 1–3 que no llegaron al DOCX** (p. ej., Tales 03 p1),
       usando `PdfImage.data` directamente.
   - Filtros obligatorios:
     - ocurrencia `< 5` (rechaza banners; las portadas reales tienen occ 1);
     - área relativa `>= 0.25` (rechaza Arco 2 p2 0.109);
     - aspecto `h/w` en `[0.85, 2.0]` (rechaza franjas 0.089 y paisajes);
     - lado corto `>= 350 px`;
     - desviación de color `>= 8` (rechaza casi uniformes con std 0.0).
   - Puntuación:
     - área relativa;
     - cercanía al aspecto de la página;
     - resolución (lado corto);
     - poco texto de página (bonus, no filtro duro);
     - página 1 como desempate.
   - Si ningún candidato supera el umbral, **fallback**: renderizar la página 1 solo si
     `first_page_title_size >= 36 pt` y `first_page_text_chars <= 700`. Así Trench (72 pt,
     504 chars) se renderiza y Arco 10 (24 pt, 275 chars) no.
   - `--cover` externo tiene prioridad absoluta y **no** selecciona ni descarta ninguna
     imagen interna.
   - `report.cover_path` refleja la portada realmente usada (asset, PDF, render o copia del
     `--cover`).

3. **Pipeline y builder**
   - `pipeline` resuelve la portada **antes** de `split_chapters`.
   - `cover_rel_ids`: solo el `rel_id` de la portada elegida si viene de un asset; vacío si
     es PDF-only, renderizada o externa.
   - `build_epub(..., cover=CoverImage|None)` recibe la portada ya resuelta.
   - `builder` deja de saltar `images[0]` por defecto: omite únicamente el asset cuyo
     `rel_id` es la portada. Con `--cover` externo, la primera imagen interna se queda en
     el cuerpo.
   - La portada sigue al inicio del spine y fuera del TOC.

4. **Tests y docs**
   - `tests/core/test_cover.py`: selección por página/área/aspecto/tamaño/uniformidad/
     ocurrencia, rechazo de franja y casi uniforme, PDF-only, render por título grande,
     sin candidato → `None`, `--cover` externo no descarta la primera imagen.
   - `tests/core/pdf/test_images.py`: señales de página, `title_size`, render.
   - `tests/core/epub/test_builder.py`: actualizar `test_external_cover_...` para exigir
     que `img_0000` siga en el cuerpo; portada elegida no se referencia en el cuerpo.
   - `tests/core/test_pipeline.py`: `cover_rel_ids` solo para portada asset; PDF-only y
     render no saltan imágenes.
   - `docs/arquitectura.md` (sección de portada), `docs/features.md`, `TODO.md`,
     `00-changelog.md`.

## Technical decision

- **La portada se decide con señales del PDF, no con el orden del DOCX.** Página, área,
  aspecto, tamaño, uniformidad, ocurrencia y texto de página distinguen una cubierta de una
  ilustración interior.
- **Solo páginas 1–3.** La ilustración de Trench está en p9 y queda fuera por página;
  además su aspecto 0.59 la rechazaría.
- **Portada PDF-only.** Tales 03 demuestra que pdf2docx puede perder la imagen de p1; la
  portada puede venir directamente de `PdfImage` sin pasar por el DOCX y sin saltar nada
  del cuerpo.
- **Render por título grande, no por vectores.** Trench p1 no tiene vectores; su título de
  72 pt es la señal. Arco 10 (24 pt) queda fuera.
- **Uniformidad y ocurrencia obligatorias.** Área y aspecto solos no bastan: Arco 2 p2 y
  Harem tienen imágenes grandes pero uniformes o repetidas.
- **No borrar ilustraciones interiores.** El único asset que sale del cuerpo es la portada
  elegida y solo si viene del DOCX. Las franjas y las full-page ausentes se gestionan en
  la spec 11.
- **`--cover` manda.** Una portada externa no altera el cuerpo.

## Tests

- Baseline: `reports/spec-09/cover-baseline.md` (ya ejecutado).
- Selección: imagen p1 grande portrait gana a una imagen pequeña, a una de p9 y a una
  franja.
- Rechazo: aspecto 0.089, área 0.109, std 0.0, occ ≥5, lado corto <350.
- PDF-only: imagen de p1 ausente del DOCX se usa como portada y no se salta del cuerpo.
- Render: p1 con título ≥36 pt y ≤700 chars → render; p1 con 24 pt → sin portada.
- `--cover` externo: primera imagen interna sigue en el cuerpo; OPF usa la externa.
- Integración: portada al inicio del spine, fuera del TOC, sin referencias duplicadas en
  el cuerpo.
- `uv run pytest -q` y `uv run ruff check .`.

## Acceptance criteria

| Caso | Esperado |
| --- | --- |
| Trench Crusade | Portada renderizada de p1 (72 pt, 504 chars); **no** la ilustración de p9; esa ilustración sigue en el cuerpo |
| Tales of Harem 03 | Portada = imagen p1 1270×1800 tomada del PDF; la franja 1260×112 no se usa; ninguna imagen interior existente se elimina por portada (recuperar las 16 ausentes es spec 11) |
| Death Mage Arco 10 | Sin imagen válida y título 24 pt → sin `cover.xhtml`; no se borra ninguna imagen |
| Death Mage Arco 2/7 | Conservan su portada de p1; sin regresión |
| Yuri / Tales 01 / Harem | Conservan portada de p1; sin regresión; no se pierden imágenes interiores |
| `--cover` externo | Portada externa en OPF/spine; la primera imagen interna sigue en el cuerpo |
| `report.cover_path` | Apunta a la portada realmente usada |

- `uv run pytest -q` y `uv run ruff check .` pasan.
- Fuera de alcance: filtro/recuperación de imágenes (spec 11), OCR y diseño de portada.
