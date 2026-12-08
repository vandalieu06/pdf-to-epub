---
code: "11"
title: "Filtro y recuperación de imágenes"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-08
tags: [spec, sdd, imagenes, docx, epub]
affected_files:
  - src/pdf_to_epub/core/image_filter.py
  - src/pdf_to_epub/core/docx/images.py
  - src/pdf_to_epub/core/docx/pages.py
  - src/pdf_to_epub/core/docx/recover.py
  - src/pdf_to_epub/core/docx/headings.py
  - src/pdf_to_epub/core/models.py
  - src/pdf_to_epub/core/pipeline.py
  - src/pdf_to_epub/cli.py
  - tests/core/test_image_filter.py
  - tests/core/docx/test_pages.py
  - tests/core/docx/test_recover.py
  - tests/core/docx/test_images.py
  - tests/core/test_pipeline.py
  - tests/test_cli.py
  - docs/arquitectura.md
  - docs/uso.md
  - docs/features.md
  - TODO.md
  - specs/0.3.0/00-changelog.md
---

# 11. Filtro y recuperación de imágenes

## Purpose

Que el EPUB contenga **solo ilustraciones reales**: descartar los rasters que pdf2docx
inventa (marcos de celda vacíos, franjas, tiras lilas) y recuperar del PDF las
ilustraciones a página completa que pdf2docx no emite. La portada (spec 09) no cambia y
ninguna ilustración legítima se pierde.

## Context

`docx/images.py` ya deduplica por SHA-256, descarta imágenes menores que `--min-image-px`,
sustituye los rasters deformados por el original del PDF (`apply_pdf_images`,
`--keep-docx-images`) y elimina banners repetidos en bandas (`is_margin_repeat` y el umbral
de referencias). Eso no cubre los artefactos del corpus, medidos en
`reports/spec-11/image-baseline.md` (commit `2c072ce`, sin conversiones):

- **Isekai 414–741**: PNG **1848×3668 casi blancos**: blancos en 525–630 (`white_frac`
  0,91–0,94) y **gris 236** en 414–473 (`white_frac` 0,10–0,16). `std<8` **no** los caza.
  Son marcos de celda vacíos, no ilustraciones: 36/1/43/2 por volumen
  (`reports/spec-11/threshold-check.md`); en 525–630 son el **86 % de los bytes de imagen**
  (1,74 MB). Solo 5/41, 2/3, 2/45 y 3/5 imágenes del EPUB existen en el PDF; el resto son
  inventadas.
- **No Game No Life 01/08**: 8 tiras lilas sólidas RGB(126,77,185) de 81–91 px de alto
  (`std` 0,05–0,11) y 1 tira en NGNL 08. El lila por media RGB da falsos positivos (marca 4
  ilustraciones reales de NGNL 01 y 1 de NGNL 08): hay que exigir geometría de franja.
- **Tales of Harem 03**: 16 full-page en el PDF; la de p1 ya es portada (spec 09) y
  **faltan 15** (páginas 4, 31, 51, 70, 96, 120, 138, 143, 157, 179, 195, 217, 240, 246,
  253, ≈1150×1630). Además 5 franjas (1260×112, 1738×376, 875×64, 236×80, 495×44).
- **Harem Bandit**: 22/22 full-page ya están en el EPUB; el problema es la basura: 6 franjas
  (aspecto 3,5–7,1) y 4 bandas con `occ` 185.
- **Controles**: Isekai 001–064 (45 imágenes, 8 marcadas “franja” por alto <300 pero todas
  presentes en el PDF y con lado corto 81–419) y Trench (92 imágenes, incluida
  `cover_render.png`, casi blanca por definición) no deben perder nada. La regla
  miniatura por área <5 % marca 7/45 del control y 3 de Trench: **descartada**.

Huecos en el código: la uniformidad solo se mide en las páginas 1–3 y solo para la portada;
no hay señal de blanco, color ni geometría frente a la página; `apply_pdf_images` solo
**sustituye**, nunca **añade**; y el mapa página PDF → sección DOCX vive privado en
`headings._pages`.

## Proposed change

### 1. Estadísticas y clasificación (`core/image_filter.py`, nuevo)

- `ImageStats(gray_std, white_frac, light_frac, mean_gray, chroma, pixel_size)` con
  `pymupdf.Pixmap` submuestreado (~20 k px, mismo método que
  `pdf/images.image_gray_std`; sin Pillow). `white_frac` = px con R,G,B ≥ 245;
  `light_frac` = px con `min(R,G,B) >= 235`; `mean_gray` = luma media (0-255);
  `chroma` = saturación media.
- `FurnitureReason` (str enum): `empty_frame`, `near_uniform`, `strip`, `header_strip`.
- `classify_furniture(stats, *, pixel_size, display_size, page_size, present_in_pdf)` con
  reglas medidas en el baseline (conservadoras; en duda se conserva):
  - `empty_frame`: `present_in_pdf is False` **y** área de píxeles `>= 1 000 000` **y**
    (`white_frac >= 0.90` **o** (`light_frac >= 0.85` **y** `mean_gray >= 220`)). La unión
    es necesaria: en 525–630 los marcos son blancos (`white_frac` 0,91–0,94), pero en
    414–473 son **gris 236** (`white_frac` 0,10–0,16, `mean_gray` 228,9–236,7,
    `light_frac` 0,911–0,960). Con la cláusula de PDF se salva Harem `img_0004`
    (1068×1500, `light_frac` 0,966), que es arte real.
  - `near_uniform`: `gray_std < 8` y área de píxeles `>= 100 000`.
  - `header_strip`: `gray_std < 12`, alto de píxeles `< 150` y (aspecto `> 2` o alto
    mostrado `<= 12 %` de la página). Caza las lilas 912×81/81–91 px; las ilustraciones
    lilas tienen `std` alto y se conservan.
  - `strip`: aspecto `h/w > 3` **y** (`max(w,h) >= 900` o `white_frac >= 0.85`), o aspecto
    `> 6` con lado corto `< 150`, o **aspecto `>= 2.5` con alto `<= 100 px` que no esté en
    el PDF** (franja inventada de 236×80 con glifos en Tales 03). No usa “alto < 300” a
    secas: eso borraría 8 imágenes reales del control 001–064.
- `filter_assets(assets, *, page_count, keep_all, pdf_pass) -> (kept, dropped)` usa
  `asset.pdf_image` (página, bbox, tamaño de página, digest) cuando existe; si no, bytes y
  tamaño mostrado. `keep_all` (`--keep-all-images`) desactiva todo. `pdf_pass=False`
  (`--keep-docx-images`) desactiva `empty_frame`, que necesita saber si la imagen está en
  el PDF.

### 2. Filtro en el pipeline

- Orden: `extract_images` → `apply_pdf_images` → `filter_assets` → `optimize_images` →
  portada → `split_chapters`.
- Los `rel_id` filtrados se unen a `banner_rel_ids`; `split_chapters` ya recibe
  `skip_rel_ids` y no los renderiza aunque el DOCX los referencie.
- `report.images_filtered` (nuevo) cuenta las descartadas; `images_dropped` sigue siendo
  el contador de extracción.

### 3. Mapa de páginas compartido (`core/docx/pages.py`, nuevo)

- `page_groups(document) -> dict[int, list[element]]`: la lógica actual de `headings._pages`
  (un `w:sectPr` cierra página). `headings.py` pasa a importarla; sin cambio de conducta.

### 4. Recuperación de full-page (`core/docx/recover.py`, nuevo)

- Candidatas: `PdfImage` con **`area_ratio >= 0.8`** (umbral del baseline: Tales 16,
  Isekai 0, Trench 0, Harem/NGNL ya presentes), `not is_margin_repeat`, lado corto de
  píxeles `>= 350`, que pasen `classify_furniture` y cuyo `digest` no esté usado por ningún
  asset ni por otra recuperación.
- **Una por página** (la de mayor área); se incluyen páginas 1–3 (si la portada sale de
  ahí, el asset se omite del cuerpo como en la spec 09).
- Inserción en el DOCX: párrafo nuevo con `run.add_picture(BytesIO(data), width=...,
  height=...)`, ancho `90 %` del ancho de texto de la sección y **alto derivado del tamaño
  en píxeles del PDF** (nunca se deja que python-docx lo infiera de la densidad JFIF: hay
  JPEG sin densidad que provocan `ZeroDivisionError`), aspecto intacto y centrado.
  - Al **inicio** del grupo de la página; si el primer bloque es `Heading 1`/`Title`, justo
    **después**, para que la ilustración pertenezca al capítulo.
  - Página ausente del DOCX (`ignored_pages`): se omite y se cuenta.
- Un `ImageAsset` por imagen recuperada: `rel_id` del dibujo insertado (`picture_rids`),
  `pdf_image` asociado, `source_page=page`, `uid=f"img_r{index:04d}"`; se añade a `assets`
  antes de `split_chapters`.
- Solo con `options.use_pdf_images`; `--keep-docx-images` desactiva sustitución **y**
  recuperación. `--keep-all-images` no desactiva la recuperación (es aditiva).
- Contadores: `report.images_recovered`, `report.images_recovery_skipped`.

### 5. CLI y reporte

- Resumen: `N furniture images dropped` y `M illustrations recovered` cuando no son cero,
  con el estilo de `margin images removed`. Sin flags nuevos.

### 6. Tests y docs

- `tests/core/test_image_filter.py`: 1848×3668 blanco sin PDF → `empty_frame`; marco gris
  236 (`white_frac` 0,12, `light_frac` 0,93, `mean_gray` 233) → `empty_frame`; el mismo
  blanco con `pdf_image` → conservado; 1848×3668 con `pdf_pass=False` → conservado; 2688×2024
  claro → `empty_frame`; tira 236×80 con glifos y sin PDF → `strip`; la misma tira con
  `pdf_image` → conservada; lila sólida 912×81 → `header_strip`; ilustración lila con `std`
  alto → conservada; franja 1059×246 → `strip`; arte real 419×296 (control) → conservado;
  arte claro real 1068×1500 (Harem) → conservado por `present_in_pdf`; `keep_all` → nada
  filtrado; `filter_assets` con y sin `pdf_image`.
- `tests/core/docx/test_pages.py`: secciones por página y página final sin `sectPr`.
- `tests/core/docx/test_recover.py`: inserta una por página; detrás de `Heading 1` si la
  página empieza con heading; no duplica un digest usado; ignora `is_margin_repeat`, área
  <0.8, página inexistente y miniatura; ancho/aspecto correctos; **JPEG sin JFIF
  (`horz_dpi=0`) se inserta sin error**; `asset.rel_id` válido y renderizable por
  `split_chapters`.
- `tests/core/test_pipeline.py`: orden filtro → portada → split; `images_filtered` y
  `images_recovered`; `--keep-docx-images` no recupera ni aplica `empty_frame`; la imagen
  elegida como portada nunca se filtra.
- `tests/test_cli.py`: flags existentes intactos; los contadores nuevos aparecen en el
  resumen.
- `docs/arquitectura.md` (sección Imágenes), `docs/uso.md` (tabla de flags y resumen),
  `docs/features.md`, `TODO.md` y `specs/0.3.0/00-changelog.md`.

## Technical decision

- **Un solo módulo de estadísticas** para portada y cuerpo: la uniformidad ya existía; dos
  implementaciones acabarían divergiendo.
- **`empty_frame` exige “no presente en el PDF”**: es la señal que separa el marco
  inventado (36/41 en Isekai) del arte blanco real (Harem `img_0004`, `light_frac` 0,966).
  Por eso necesita `pdf_pass`; con `--keep-docx-images` no se aplica.
- **Blanco o gris muy claro + área, no solo desviación**: los marcos de Isekai tienen `std`
  27–38 por el borde negro; su firma es un fondo casi blanco (blanco puro en 525–630, gris
  236 en 414–473) sobre 5–7 Mpx. El umbral se queda en 235 (no 225/230): 414–473 solo pasa
  con `light_frac` a 235 y los controles tienen un máximo medido de 0,766.
- **La portada nunca pasa por el filtro**: `cover_render.png` (Trench) es casi blanca por
  definición y sería un falso positivo; el filtro corre sobre assets del DOCX y la portada
  se resuelve después, así que no la ve.
- **Lila con geometría**: exigir `std` bajo y alto <150 px evita los falsos positivos de
  color (4 ilustraciones de NGNL 01).
- **Sin regla de miniatura por área**: el baseline la descarta (7/45 en el control). Los
  iconos pequeños reales se quedan; `--min-image-px` sigue siendo el único filtro de
  tamaño.
- **Recuperación con área ≥ 0.8**: con 0.6 Trench aportaría 10 imágenes y el control 1;
  con 0.8 el corpus solo aporta las 15 de Tales 03 y nada más.
- **Insertar en el DOCX**, no en el XHTML: la imagen pasa por el mismo camino (extracción,
  optimización, portada, fragmentación, export de texto) sin lógica paralela.
- **`add_picture` con ancho y alto explícitos**: la altura sale del tamaño en píxeles del
  PDF; así no depende de la densidad JFIF y no falla con los JPEG que no la declaran
  (Tales 03 p1/p4), sin recomprimir la imagen.
- **Mapa de páginas compartido** entre `headings` y `recover`: una sola lectura del
  `w:sectPr`.
- **Sin recuperación con `--keep-docx-images`**: ese modo promete el DOCX tal cual.

## Tests

Matriz en la tab `tests`: reconversión con `--force` (las salidas actuales son anteriores
a la 10 en varios libros), 3 en paralelo como máximo. Baseline:
`reports/spec-11/image-baseline.md`.

| Libro | Imágenes hoy | Esperado | Capítulos / tablas |
| --- | --- | --- | --- |
| Isekai 414–473 | 41 (36 inventadas) | **5**; 0 marcos vacíos | nav 61/60; 0 tablas |
| Isekai 474–524 | 3 (1 inventada) | **2** | nav 52/51; 0 tablas |
| Isekai 525–630 | 45 (43 inventadas) | **2**; −1,74 MB | nav 107/106; 72 tablas |
| Isekai 631–741 | 5 (2 inventadas) | **3** | nav 112/111; 0 tablas |
| NGNL 01 | 25 (8 tiras lilas) | **17**; 0 tiras; spine 7/7 (la portadilla vacía se descarta) | nav 7 |
| NGNL 08 | 14 (sin tiras lilas reales) | **14** (todas reales) | nav 7/6 |
| Tales 03 | 6 (1 portada + 5 franjas) | **16** (portada + 15 full-page); 0 franjas | spine/nav 9/8; portada 1270×1800 |
| Harem Bandit | 28 (22 arte + 6 franjas) | **22**; 0 franjas; 0 recuperadas | sigue 1 capítulo (spec 14) |
| Isekai 001–064 | 45 | **45** (ninguna perdida) | nav 65/64 |
| Trench Crusade | 92 (incl. `cover_render.png`) | **92**; portada render intacta | nav 43/43 |
| Myst / My Daughter | control | misma cuenta | 102/101 y 19/18 |
| `--keep-all-images` (414–473) | 41 | **41**; 0 filtradas, 0 recuperadas | nav 61/60 |
| `--keep-docx-images` (414–473) | 43 (inventario DOCX) | **43**; 0 filtradas, 0 recuperadas; sin portada (documentado) | nav 61/60 |

- `uv run pytest -q` y `uv run ruff check .` limpios.
- 0 duplicados de nav y de `<h1>`; `extract_docx_chapters` == `split_chapters`.
- Cada full-page recuperada aparece **una** vez y en el capítulo de su página.
- La portada no se referencia desde ningún `chapter_*.xhtml` ni desde `nav.xhtml`.

## Acceptance criteria

| Caso | Esperado |
| --- | --- |
| Isekai 414–741 | 5/2/2/3 imágenes; 0 marcos 1848×3668; 525–630 libera ~1,74 MB; capítulos y tablas de la matriz 10 intactos |
| NGNL 01/08 | 17/14 imágenes; 0 tiras lilas; ilustraciones lilas reales conservadas; NGNL 01 spine 7/7 (front matter vacío descartado) |
| Tales 03 | 16 imágenes (portada p1 + 15 full-page recuperadas); 5 franjas fuera; portada sin cambios; spine/nav 9/8 (front matter implícito con portadilla/créditos y la ilustración de p4) |
| Harem Bandit | 22 imágenes (todas full-page); 6 franjas fuera; 0 recuperadas; 1 capítulo |
| Isekai 001–064 / Trench | 45/92 imágenes, ninguna perdida; `cover_render.png` intacta |
| Myst / My Daughter | Sin cambios de imágenes, nav 102/101 y 19/18 |
| `--keep-all-images` | Nada filtrado; inventario actual |
| `--keep-docx-images` | Sin filtro `empty_frame` ni recuperación; inventario actual |
| Reporte/CLI | `images_filtered` e `images_recovered` visibles |

- `uv run pytest -q` y `uv run ruff check .` pasan.
- Fuera de alcance: títulos-imagen/OCR (spec 14), reflujo (12), validación/chunking (13),
  las 160 tablas 1×1/1×2 de Harem (spec 10 no las aplana; spec de tablas aparte) y los
  iconos 210×241 dentro de celdas de Isekai (occ 7–19, no son bandas de margen).

## No ejecutados / pendiente

- Conversiones: la matriz las hará el tester; el baseline y el chequeo de umbral son solo
  lectura de `output/` (`reports/spec-11/threshold-check.md`).
- **Deduplicación**: en 414–473, 2 de las 5 imágenes que quedan son la misma ilustración a
  dos tamaños (1055×1500, 339 KB y 242 KB) por dedup de bytes distinta; queda para otra
  spec, no la resuelve el filtro.
- NGNL, Harem y Tales no se regeneraron con el código de la 10: sus conteos de cuerpo
  pueden variar al reconvertir; el objetivo de imágenes es el del baseline.
- Revisión visual 1-a-1 de las imágenes recuperadas y de las conservadas.
- Si un control pierde una imagen en la matriz, se sube el umbral (o se retira la regla) en
  vez de aceptar la pérdida.
