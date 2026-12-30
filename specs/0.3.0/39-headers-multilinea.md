---
code: "39"
title: "Headers y footers multilínea que desbordan el margen de detección"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-30
tags: [spec, sdd]
affected_files:
  - src/pdf_to_epub/core/pdf/headers_footers.py
  - tests/core/pdf/test_headers_footers.py
  - docs/arquitectura.md
  - docs/features.md
  - specs/0.3.0/00-changelog.md
  - TODO.md
---

# 39 — Headers y footers multilínea que desbordan el margen de detección

## Purpose

Eliminar completos los headers/footers de varias líneas cuyo título es tan largo que
desborda la banda de detección del 8 % (`header_margin`/`footer_margin`), sin tocar texto
del cuerpo.

## Context

Caso real: los **4 volúmenes de *Chillin’ on an Uninhabited Island in Another World***
(que en español llevan el título largo «Vida Relajada en una Isla Desierta en Otro Mundo:
Solo Yo, que Elegí la Habilidad de Creación Durante la Transferencia de Clase, Parezco
Capaz de Llevar una Vida Tranquila con las Chicas Hermosas – Volumen 0N»).

- El header ocupa 3 líneas, y 66,6–80,2 pt sobre páginas de 842–851 pt (4,3 %–9,5 % de la
  altura). `detect_headers_footers` decide por `center_y`: las líneas 1–2 caen dentro del
  8 % (`≤ 0,08 × alto`), pero la **línea 3** tiene centro ~8,65–8,8 % y queda fuera.
- Resultado actual en EPUB (verificado en el historial y en el EPUB de Volumen 01):
  - Volumen 01: se eliminan líneas 1–2 (bloque fusionado con centro 5,96 %, 315 páginas),
    pero sobrevive `con las Chicas Hermosas – Volumen 01` en **315 páginas**; además las
    páginas 5–6 (variante en la que el mismo header viene partido en 3 bloques) quedan
    enteras (6 bloques). La línea repetida aparece 315 veces en el EPUB.
  - Volúmenes 02/03/04: sobreviven `Tranquila con las Chicas Hermosas – Volumen 0N` en
    **267 / 250 / 239 páginas**; se eliminan las líneas 1 y 2 pero no la 3.
- El mismo patrón aparece ya en el corpus de test (`02. Isekai Rakuraku Mujintou Life 2…`:
  267 bloques de esa línea sin eliminar) y en otros libros con headers/footers que
  desbordan el margen o vienen partidos de forma distinta entre páginas (p. ej.
  `Hasure Skill…`: 253 bloques `ASSASSIN`; variantes de 1–7 bloques en 6 libros más).
- Subir el margen fijo a un 12–15 % es frágil (depende de la longitud del título y puede
  alcanzar la primera línea del cuerpo) y el pase DOCX (`_remove_repeated_headers`) solo
  limpia tablas 1×1 de ≤80 caracteres, no párrafos sueltos ni bloques partidos. Si se
  elimina en el PDF (`clean_pdf`) antes de `pdf2docx`, el residuo nunca llega al DOCX.
- Prototipo validado sobre los 56 PDFs de `data/test-books`: la regla propuesta añade
  solo bloques de header/footer (la línea `Tranquila…` 267×, `ASSASSIN` 253× y variantes
  pequeñas de headers/footers partidos o fuera de margen), sin bloques de cuerpo.

## Proposed change

Todo en `src/pdf_to_epub/core/pdf/headers_footers.py` (sin tocar pipeline, CLI, web ni
app):

1. **Semillas** (igual que hoy): agrupar por `fingerprint` (normaliza espacios, minúsculas
   y enmascara runs de dígitos con `#`) los bloques cuyo `center_y` cae en la banda del
   8 % superior/inferior; un grupo es semilla si aparece en
   `min_pages = max(2, ceil(page_count * min_ratio))` páginas (ratio 0,5 por defecto).
2. **Extensión multilínea transitiva**:
   - Ordenar los bloques de cada página por `y0` (orden de lectura).
   - Para cada semilla de header, mirar el bloque **inmediatamente siguiente** en esa
     página; para cada semilla de footer, el inmediatamente anterior.
   - Admitir el bloque si su `center_y` sigue en la zona de cabecera/pie, ampliada a
     `MULTILINE_ZONE_RATIO = 0.25` (25 % superior para header, 25 % inferior para footer),
     está a distancia de línea del bloque anterior (`gap <= max(alto anterior, alto nuevo)`,
     para no saltar a un párrafo del cuerpo), su área respeta el filtro actual y su
     `fingerprint` aparece en ≥ `min_pages` páginas entre las páginas donde existe su
     predecesor confirmado.
   - Si se confirma, pasa a ser bloque de header/footer confirmado (nueva semilla de la
     cadena) y se repite hasta que no haya más bloques confirmables (tope de seguridad:
     no salir de la zona del 25 % y máximo 8 bloques por cabecera/pie).
   - Cada `fingerprint` confirmado añade sus ocurrencias a `removals` y a `candidates`
     (con `kind="header"`/`"footer"` y sus páginas), manteniendo la API actual de
     `DetectionResult`.
3. **Pasada de secuencias canónicas** (variantes partidas/fusionadas):
   - Para cada página, formar secuencias con los bloques confirmados consecutivos
     anclados en la banda (cabecera desde arriba, pie desde abajo). La firma de la
     secuencia es `fingerprint(" ".join(textos))`.
   - Conservar las firmas que aparecen en ≥ `min_pages` páginas.
   - Recorrer en todas las páginas las rachas de bloques consecutivos dentro de la zona
     del 25 % (máx. 6 bloques), **ancladas en la banda original** (primer bloque de header
     con centro ≤ `header_margin`; último de footer ≥ `1-footer_margin`) y, si su firma
     concatenada coincide con una firma canónica confirmada, añadir **todos** esos bloques
     a `removals`/`candidates`.
   - Esto cubre el Volumen 01 páginas 5–6 (el mismo título repartido en 3 bloques) y
     headers que en unas páginas se fusionan en un bloque y en otras se parten.
4. `clean_pdf` sigue redactando con `apply_redactions` los rectángulos de `removals`; no
   cambian `HeaderFooterReport`, el pipeline ni el formato de salida. El pase DOCX se
   mantiene como red de seguridad.

## Technical decision

- **Anclaje a bloques repetidos + zona acotada al 25 %**: no se amplía el margen global
  a ciegas; solo se añaden líneas contiguas a un header/footer ya confirmado y que se
  repiten en al menos la mitad de las páginas. El límite del 25 % deja margen de sobra
  para títulos de 4–6 líneas sin alcanzar el cuerpo (en estos libros el cuerpo empieza
  al ~11–13 %).
- **Transitividad** permite títulos de longitud arbitraria línea a línea sin reglas fijas
  de número de líneas.
- **Firmas canónicas concatenadas** resuelven el wrap distinto entre páginas sin comparar
  geometría exacta; al exigir la firma completa del header, no se confunde con una línea
  suelta del cuerpo.
- **Mismo `fingerprint` y umbrales** que la spec 19/11: dígitos enmascarados, `min_ratio`
  0,5, filtro de área máxima por bloque; sin cambios de configuración expuestos.
- **Fuera de alcance**: headers dentro del DOCX que no vengan del PDF, OCR de títulos en
  imagen, cambios de `header_margin`/`footer_margin` por defecto y la UI.

## Affected files

- `src/pdf_to_epub/core/pdf/headers_footers.py` — extensión multilínea + pasada canónica.
- `tests/core/pdf/test_headers_footers.py` — unitarios nuevos con `PageGeometry`.
- `docs/arquitectura.md`, `docs/features.md`.
- `specs/0.3.0/00-changelog.md`, `TODO.md`.
- Sin cambios en `apps/epub_chan/`, web, CLI ni pipeline.

## Tests

Unitarios (`tests/core/pdf/test_headers_footers.py`, con `PageGeometry` sintético):

1. Header de 3 líneas donde la 3ª tiene centro en ~9 % (fuera del 8 % pero dentro del
   25 %), repetido en ≥50 % de páginas: se eliminan las 3 líneas; el cuerpo (líneas
   únicas) no.
2. Variante de wrap: en la mayoría de páginas el header son 2 bloques (líneas 1+2
   fusionadas + línea 3) y en 2 páginas son 3 bloques con el mismo texto concatenado:
   la pasada canónica elimina también los 3 bloques de la variante.
3. Límite de zona: una línea repetida al 30–40 % de la altura (cuerpo) no se añade aunque
   sea contigua; una línea repetida con menos de `min_pages` páginas tampoco.
4. Footer multilínea: la extensión va hacia arriba (bloque anterior) y respeta la zona
   inferior del 25 % sin tocar cuerpo.
5. Los tests existentes de header/footer de una línea, numeración con dígitos, ratio
   insuficiente, bloque sobresaliente y `clean_pdf` siguen verdes.
6. Regresión de corpus: sobre los 56 PDFs de `data/test-books`, comparar `removals`
   antes/después; los añadidos deben ser solo headers/footers repetidos (esperado:
   `Tranquila con las Chicas Hermosas – Volumen 02` 267×, `ASSASSIN` 253× y variantes
   pequeñas ya identificadas), nunca bloques de cuerpo.

Verificación real (salidas en carpeta temporal):

- Reconverter los 4 volúmenes de *Chillin’*: el texto de las líneas de header
  (`Vida Relajada…`, `Creación Durante…`, `Tranquila con las Chicas Hermosas…`, `con las
  Chicas Hermosas…`) no aparece en el cuerpo de ningún capítulo del EPUB; se mantienen
  capítulos e imágenes (7/8/7/7 capítulos; 12/13/12/13 imágenes) y la validación (Vol. 03
  con 1 aviso).
- A/B en `02. Isekai Rakuraku Mujintou Life 2…` y `Hasure Skill…`: menos residuos de
  header (`Tranquila…` y `ASSASSIN`), sin cambios en capítulos/imágenes ni pérdida de
  texto de cuerpo.
- `uv run pytest -q` y `uv run ruff check .` limpios.

## Acceptance criteria

| # | Criterio | Cómo se mide | Esperado |
|---|---|---|---|
| 1 | Chillin’ 01–04 sin header residual | reconversión y búsqueda en XHTML | 0 líneas de header en cuerpo (315/267/250/239 → 0); Vol. 01 páginas 5–6 también limpias |
| 2 | Estructura intacta | comparar informes antes/después | Mismos capítulos, imágenes y texto de cuerpo (7/8/7/7; 12/13/12/13); cambio de validación en Vol. 03 documentado abajo |
| 3 | Sin falsos positivos en cuerpo | unitarios + diff de `removals` en 56 PDFs | Solo se añaden headers/footers repetidos; 0 bloques de cuerpo |
| 4 | Compatibilidad | tests existentes de headers/footers y `clean_pdf` | Todos verdes; `HeaderFooterReport`/API sin cambios |
| 5 | Calidad | `uv run pytest -q`, `uv run ruff check .` | Verde; sin cambios en app/web/CLI |

## Resultado (2026-12-30)

- `core/pdf/headers_footers.py`: semillas en banda 8 %; extensión transitiva al bloque
  contiguo (gap ≤ altura de línea, zona 25 %, `min_pages`, área ≤15 %, tope 8 bloques);
  pasada de firmas canónicas concatenadas desde rachas confirmadas ancladas y eliminación
  de rachas ancladas coincidentes (≤6 bloques). `removals`/`candidates` mantienen la API
  de `DetectionResult`/`HeaderFooterReport`.
- `tests/core/pdf/test_headers_footers.py`: 4 tests nuevos (`test_detect_multiline_header_beyond_margin`,
  `test_detect_multiline_header_split_variant_is_removed`,
  `test_detect_multiline_does_not_cross_zone_or_gap`,
  `test_detect_multiline_footer_extends_upwards`); el test existente de header+footer+
  `Body i` destapó que sin guarda de distancia de línea el cuerpo con dígitos enmascarados
  se confundía con una 2ª línea; la guarda lo evita.
- Verificación real (4 volúmenes reconvertidos en paralelo con `pdf-to-epub convert` a un
  temporal): 953/1068/1000/956 líneas eliminadas respectivamente; en los EPUB resultantes
  0 apariciones de las líneas de header en el cuerpo (solo queda 1 título legítimo en la
  portadilla y 1 mención en el epílogo del Vol. 02); 7/8/7/7 capítulos y 12/13/12/13
  imágenes.
- **Efecto colateral documentado (Vol. 03)**: al desaparecer por fin la línea
  `Tranquila con las Chicas Hermosas – Volumen 03` que quedaba en la página 254, el capítulo
  «Extra Especial de la Edición Digital» (que ya se partía como capítulo suelto respecto a
  su subtítulo/cuerpo «La cita del uniforme: El turno de Shōko») queda sin texto y
  `validate_chapters` pasa de 0 errores/1 aviso a **1 error `empty_chapter`**. El contenido
  del capítulo siguiente está intacto; es deuda preexistente de detección de capítulos, no
  del header. Se documenta para una spec aparte si se quiere fusionar título/subtítulo.
- `uv run pytest -q` (488 passed, 1 skipped) y `uv run ruff check .` limpios.
