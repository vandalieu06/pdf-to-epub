# Arquitectura

Referencia técnica del pipeline `pdf -> clean.pdf -> docx -> epub` de `pdf-to-epub`.

## Visión general

Un PDF no almacena estructura, solo glifos posicionados. Por eso cada conversión es una
reconstrucción heurística. El flujo elegido separa las etapas para que cada una sea
inspeccionable y reemplazable:

```
input.pdf
  │
  ├─[1] inspect    (PyMuPDF)     lee metadatos + geometría de bloques
  ├─[2] clean      (PyMuPDF)     detecta cabeceras/pies repetidos y los redacta → .clean.pdf
  ├─[3] to_docx    (pdf2docx)    reconstruye párrafos, tablas e imágenes → .docx
  ├─[4] docx_clean (python-docx) vacía cabeceras/pies de Word, quita nº de página sueltos
  └─[5] build_epub (ebooklib)    EPUB 3 + metadatos DC + imágenes + portada + TOC
```

Cada etapa recibe y devuelve tipos explícitos y no imprime nada: el progreso viaja por un
callback (`Callable[[str], None]`) que el CLI conecta a `rich`. `core/` no importa
`typer`/`rich` (hay un test que lo verifica).

## Mapa de módulos

```
src/pdf_to_epub/
  cli.py                     Typer app; mapea excepciones a exit codes
  core/
    models.py                PdfMetadata, TextBlock, ImageAsset, Chapter, TextChapter, ...
    config.py                ConversionOptions (pydantic)
    pipeline.py              orquesta las etapas 1-5; expone cover_path en el report
    errors.py                ValidationError, PdfStageError, DocxStageError, EpubStageError
    export.py                extract_docx_chapters: DOCX -> capítulos en texto plano
    text.py                  normalize_text / is_page_number compartidos
    pdf/
      inspect.py             metadatos + parseo de fechas/autor/palabras clave
      headers_footers.py     PageGeometry, detect_headers_footers, clean_pdf
      lines.py               líneas y palabras del PDF (geometría de reflujo)
    docx/
      convert.py             wrapper de pdf2docx (DocxConversionError)
      clean.py               limpieza de cabeceras/pies y nº de página
      geometry.py            reflujo de párrafos por geometría de líneas del PDF
      images.py              extracción/dedup de imágenes y emparejado con el PDF
      pages.py               mapa página PDF -> bloques del DOCX (w:sectPr)
      recover.py             recuperación de ilustraciones full-page del PDF
    epub/
      metadata.py            PdfMetadata -> Dublin Core
      split.py               DOCX -> capítulos (XHTML); heading_level compartido
      builder.py             ensamblado del EPUB
    image_filter.py          estadísticas y clasificación de imágenes de mobiliario
    metrics.py               métricas estructurales de EPUB/PDF y diff de baseline
    corpus.py                empareja PDF/EPUB por stem y agrega métricas
    cover.py                 selección de portada con señales del PDF (1-3)
```

## Export de texto (spec 0.2.0/01)

`core/export.extract_docx_chapters(docx_path, *, fallback_title)` recorre el mismo DOCX
intermedio y devuelve `TextChapter(title, paragraphs, order)` con **texto plano**: concatena
los `run.text`, aplana las tablas a texto y **ignora las imágenes**. Reutiliza
`epub.split.heading_level` (renombrado de `_heading_level`), por lo que los límites de
capítulo coinciden siempre con el EPUB rico. `ConversionReport.cover_path` se rellena durante
`run()` con la portada realmente usada (asset, imagen del PDF, página renderizada o copia del
`--cover`) escrita en el workdir como `cover.<ext>`.

## Detección de cabeceras y pies

En `pdf/headers_footers.py`:

1. Se toman los bloques de texto (`page.get_text("blocks")`) cuya **línea central** cae en
   la banda superior o inferior (por defecto 8 % de la altura, configurable).
2. Se descartan bloques que ocupan más del 15 % del área de la página (guardarraíl para no
   borrar contenido real con poco texto).
3. Cada bloque se reduce a una **huella** (`fingerprint`): texto normalizado con las
   secuencias de dígitos sustituidas por `#` y en minúsculas. Así `"12 | Página"` y
   `"13 | Página"` comparten huella.
4. Se agrupa por huella; si aparece en al menos `min_ratio` de las páginas (por defecto
   0.5, mínimo 2 páginas) es candidato semilla.
5. **Extensión multilínea** (spec 39): desde cada semilla se mira el bloque inmediatamente
   siguiente (header) o anterior (footer); se confirma si está a distancia de línea
   (`gap <= altura de línea`), su centro sigue dentro del 25 % superior/inferior
   (`MULTILINE_ZONE_RATIO = 0.25`) y su huella repite en ≥ `min_ratio` páginas. La regla es
   transitiva (hasta 8 bloques) para títulos largos de 3–6 líneas.
6. **Secuencias canónicas** (spec 39): con los bloques confirmados contiguos anclados en la
   banda se forma una firma concatenada que debe repetir en ≥ `min_ratio` páginas; las
   rachas de bloques (≤6, dentro del 25 %, ancladas) cuya firma coincida se eliminan aunque
   el header venga partido/fusionado distinto en esas páginas (p. ej. 3 bloques en dos
   páginas y 2 en el resto).
7. Los rectángulos candidatos se redactan (`add_redact_annot` + `apply_redactions`, sin
   tocar imágenes ni vectores) y se guarda `.clean.pdf`.

Si no hay candidatos se usa el PDF original sin copiarlo. `clean.py` es la red de
seguridad: vacía `section.header`/`section.footer` y elimina párrafos que son solo un
número de página.

## Reparación de tablas falsas (specs 10, 18 y 19)

`pdf2docx` usa tablas como maquetación. `docx/clean.py` las deshace antes de generar el EPUB
y conserva las tablas de datos (texto en ambas celdas, 2+ filas, 1×3 con datos). El proceso
se repite hasta que no quedan cambios, así que las tablas anidadas y las que aparecen al
aplanar un marco también se procesan. `--keep-tables` desactiva todo y `repaired_tables`
cuenta cada tabla eliminada/aplanada/reparada.

- **Vacías (spec 18)**: una tabla sin texto, sin dibujo (`w:drawing`/`w:pict`/`w:object`) y
  sin tabla anidada con contenido se elimina entera, sea 1×1, 2×2 o tenga celdas combinadas.
  Una tabla anidada vacía también cuenta como nada.
- **Word-grid 1×N (spec 10)**: una línea justificada se interpreta como columnas y genera una
  tabla de **una fila con una palabra por celda** (habitualmente la primera línea de una
  página). Si hay `>= 3` celdas con texto se convierte en un párrafo uniendo las celdas con
  espacios.
- **Envoltorio 1×1 (spec 18)**: una fila × una columna con imagen, dibujo o tabla anidada
  (con o sin texto) se desarrolla: sus bloques pasan al cuerpo **antes** de la tabla con copia
  profunda (estilos, runs, imágenes y tablas anidadas). Una 1×1 **solo de texto** no se
  convierte en párrafo: se conserva salvo que sea un header repetido (regla siguiente).
- **Header 1×1 repetido (spec 19)**: una 1×1 **solo de texto** (sin `w:drawing`/`w:pict`/
  `w:object`, sin tabla anidada, sin celdas combinadas y con `tblStyle` vacío) de ≤80
  caracteres cuyo *fingerprint* (minúsculas, sin acentos, dígitos → `#` y espacios
  normalizados) aparece en **≥5** tablas 1×1 del documento o en **≥50 %** de ellas (se exige
  el mayor) es un header de página y se elimina. El umbral se calcula una sola vez, así que
  quitar un header no rebaja el listón del siguiente. Se conservan las 1×1 únicas
  (NGNL/Isekai), las de estilo, con imagen, combinadas o anidadas y todas las 1×N; Assassin
  pasa de 255 tablas a sus **3** 1×3 de datos.
- **Marco 1×2 en cualquier orden (specs 10/18)**: si una celda está **vacía** y la otra tiene
  contenido, se mueve el contenido y se descarta solo la celda vacía. Si una celda tiene
  **imagen/dibujo** y la otra texto o bloques, se mueven **ambas celdas en su orden original**
  (texto e imagen conservados) y se borra solo la tabla. Se conservan 1×2 con texto en ambas
  (datos, Isekai 525–630) y con imagen en ambas, salvo la regla de mobiliario: **cualquier
  tabla** (1×2, 2×2, …) **sin texto**, sin tabla anidada y en la que **todas sus imágenes**
  tienen `count_image_references >= 5` (la señal de la spec 11) se elimina como mobiliario;
  si alguna imagen es única/poco repetida (doble página real), hay texto o hay mezcla, se
  conserva. Arco 2: 366 2×2 de logos → 0 y queda su 27×3 de datos.

Baseline y matriz de la spec 10 en Isekai 414–741: **141 / 148 / 264 / 288** marcos 1×2 (icono
en la primera celda y texto en la segunda) que desaparecen del cuerpo, **72** tablas de datos
1×2 con texto en ambas que se conservan en 525–630 y 0 tablas finales en el resto. Los marcos
no bloqueaban capítulos: una reconversión limpia ya daba 60/51/106/111; el aplanado elimina las
`<table>` de layout (nav 61/52/107/112 con el título del libro). No hay `Heading 1`/`Title`
dentro de celdas en el corpus: los `Capítulo N` de las celdas son párrafos `Normal` duplicados
de un heading del cuerpo, y `split_chapters` los descarta como capítulo repetido. Si un marco
sí trajera un heading con estilo, el estilo viaja con el párrafo y se trata como cualquier
heading del cuerpo.

## Índice original (spec 0.3.0/04)

`core/docx/toc.py` detecta los párrafos del índice original del PDF (varias líneas con
puntos guía y número de página) y los parte en **un párrafo por entrada** antes del
reflujo. Se ejecuta en `clean_document` antes de `reflow_document` porque el `w:br` es la
única señal de línea: el reflujo lo convertiría en espacio y dejaría todo el índice en una
sola línea. Conserva puntos guía, números de página y formato, y une los títulos partidos
en dos líneas. También acepta entradas cuyo número de página no lleva puntos guía (algunos
índices del PDF no los traen). Cada párrafo se marca con el estilo `TOC Entry`, que
`heading_level` ignora: sin eso, una entrada sin puntos (p. ej. Incubus XXXII) se detectaría
como capítulo y se tragaría el resto del índice. `--no-format-toc` lo desactiva.

## Metadatos

`pdf/inspect.py` lee `doc.metadata`; `epub/metadata.py` lo mapea a Dublin Core:
título, autor(es), descripción (`subject`), materias (`keywords`), fecha
(`creationDate`) y `dc:source`. Fallbacks: `identifier` = UUID4, `language` = `es`,
título = nombre del archivo. `creator`/`producer` del PDF se conservan como metadato de
procedencia. Los flags `--title/--author/--language/--identifier` tienen prioridad.

## Imágenes

`docx/images.py` recorre los párrafos en orden, localiza DrawingML (`a:blip`) y VML
(`v:imagedata`), resuelve la relación del paquete OOXML y obtiene los bytes. Deduplica por
SHA-256 y descarta imágenes menores que `--min-image-px` (salvo `--keep-all-images`). La
portada se decide en `core/cover.py` con señales del PDF (ver más abajo); `--cover` la
sobrescribe.

Después de extraer, las imágenes opacas se re-codifican a **JPEG** con `--image-quality`
(por defecto 85) para evitar la inflación PNG de `pdf2docx` (en la novela de validación el
EPUB pasó de ~32 MB a ~6 MB). Las imágenes con canal alpha se conservan en PNG y, si el
JPEG resultante no es más pequeño, se mantiene el original. `--keep-original-images`
desactiva la optimización. El DOCX intermedio no se modifica.

### Imágenes originales del PDF (spec 11)

`pdf2docx` a veces emite **rasters de página completa** (aspecto de la página, ~260 DPI) en
lugar de la imagen embebida, deformándola. `core/pdf/images.py` extrae las imágenes
originales con PyMuPDF (`extract_image`) y su tamaño mostrado (bbox de colocación), y
`align_assets_to_pdf` empareja cada dibujo del DOCX con **una única** imagen del PDF
respetando el orden del documento (si los recuentos coinciden, mapeo directo por orden; si
no, alineamiento DP con huecos), usando el tamaño mostrado solo para validar
(`|log(w/w')| + |log(h/h')|`). Nunca reutiliza una imagen, por lo que no hay duplicados ni
láminas perdidas. Se conserva el aspecto/resolución y se elimina el reescalado. El asset
sustituido guarda `source_page` (primera página del original). `--keep-docx-images` lo
desactiva.

### Filtro de mobiliario y recuperación (spec 11)

`core/image_filter.py` mide cada imagen con un `pymupdf.Pixmap` submuestreado (~20 k px,
sin Pillow): `gray_std` (0-255), `white_frac` (px con R,G,B ≥245), `light_frac` (px con
`min(R,G,B) ≥235`), `mean_gray` (luma media), `chroma` (saturación media) y tamaño en
píxeles. `classify_furniture` aplica reglas conservadoras:

- `empty_frame`: **no presente en el PDF**, ≥1 Mpx y (`white_frac ≥ 0.90` **o**
  (`light_frac ≥ 0.85` y `mean_gray ≥ 220`)). La unión caza los marcos blancos de 525–630
  y los de fondo gris 236 de 414–473, que `white_frac` sola no ve; la cláusula de PDF salva
  el arte claro real (Harem `img_0004`, `light_frac` 0,966).
- `header_strip`: `gray_std < 12`, alto <150 px y aspecto ancho >2 (o alto mostrado ≤12 %
  de la página). Caza las tiras lilas sólidas; las ilustraciones lilas reales tienen `std`
  alto.
- `strip`: relación largo/corto >3 y (lado largo ≥900 o `white_frac ≥ 0.85`), o relación >6
  con lado corto <150, o relación ≥2.5 con alto ≤100 px **y ausente del PDF** (la franja
  inventada de 236×80 de Tales 03). No se usa “alto < 300” a secas, que borraría arte pequeño
  real.
- `near_uniform`: `gray_std < 8` y ≥100 kpx.

`filter_assets(assets, *, page_count, keep_all, pdf_pass)` devuelve `(kept, dropped)`.
`--keep-all-images` desactiva todo; `--keep-docx-images` (`pdf_pass=False`) desactiva
`empty_frame`, que necesita saber que la imagen no está en el PDF. En el pipeline el orden
es `extract_images → apply_pdf_images → filter_assets → recover_full_page_images →
optimize_images → portada → split_chapters`. Los `rel_id` filtrados se suman a
`skip_rel_ids`, así que no llegan a ningún XHTML; `report.images_filtered` los cuenta.

`core/docx/recover.py` recupera las ilustraciones full-page que pdf2docx no emite (Tales 03).
Toma `PdfImage` con área de colocación ≥0.8, no `is_margin_repeat`, lado corto ≥350 px, que
pasen `classify_furniture` y cuyo digest/hash no use ningún asset. Inserta **una por página**
(la de mayor área) al inicio del grupo de esa página —detrás de un `Heading 1`/`Title` si la
página empieza por heading— con `run.add_picture` al 90 % del ancho de texto y **ancho y alto
explícitos** (alto = ancho × alto_px / ancho_px), para no depender de la densidad JFIF de los
JPEG (Tales p1/p4 no la declaran) y sin recomprimir. Crea un `ImageAsset` (`uid` `img_rNNNN`,
`rel_id` del dibujo, `pdf_image`, `source_page`). El mapa página → bloques vive en
`core/docx/pages.py` (`page_groups`) y lo comparten `headings` y `recover`. Solo corre con
`options.use_pdf_images`; las páginas ignoradas por pdf2docx se omiten. Contadores:
`images_recovered` e `images_recovery_skipped`.

### Banners/logos repetidos (spec 11)

Las imágenes que se repiten en las bandas superior/inferior en al menos `min_ratio` de las
páginas (logos de scan, banners) se marcan en `extract_pdf_images`. Además, cualquier imagen
referenciada en el DOCX en `max(3, 25 %)` de las páginas o más se considera mobiliario de
página y se descarta (`count_image_references`), lo que cubre el caso en que pdf2docx deforma
la imagen y el emparejamiento por tamaño falla. No se redactan en el PDF porque el banner se
solapa con la ilustración y la redacción eliminaría también la ilustración.

### Páginas ignoradas por pdf2docx (spec 11)

`docx/convert.py` captura los mensajes `Ignore page <n>` de pdf2docx y los devuelve en
`ConversionReport.ignored_pages`; el CLI avisa con un `warning` cuando hay páginas perdidas y
la recuperación no inserta imágenes en esas páginas.

### Señales de portada en el PDF (spec 09)

`pdf/images.py` guarda en cada `PdfImage` su **primera colocación**: página, bbox mostrado,
tamaño de página, caracteres de texto de la página, tamaño máximo de título y desviación de
gris (0-255, medida solo para las páginas 1–3). `page_cover_signals()` expone esas señales
por página (con la cobertura vectorial solo como dato informativo) y `render_page()` renderiza
una página a PNG. La uniformidad se mide muestreando ~20 k píxeles de un `Pixmap` en gris: no
hay dependencia de Pillow.

## Orden de lectura y portada (spec 09)

El spine se construye como **portada → índice (nav) → front matter → capítulos**. La portada
no aparece en el TOC.

`core/cover.py` decide la portada **con señales del PDF**, no con el orden del DOCX:

- Candidatas: imágenes colocadas en las páginas **1–3**. Vienen del asset del DOCX cuando
  pdf2docx la emitió, y **directamente del PDF** cuando no llegó al DOCX (Tales 03).
- Filtros obligatorios: ocurrencia `< 5` (rechaza banners y marcas de agua repetidas), área
  relativa a la página `>= 0.25`, aspecto `h/w` en `[0.85, 2.0]`, lado corto `>= 350 px` y
  desviación de gris `>= 8` (rechaza imágenes casi uniformes).
- Puntuación: área, cercanía al aspecto de la página, resolución y poco texto en la página.
  Las candidatas a `<= 0.05` puntos del máximo se consideran **empatadas** y gana la **página
  más temprana** (`SCORE_TIE_TOLERANCE`; a igual página, `file_name`); una diferencia mayor
  mantiene el mejor score (Haburare: 0,078 → sigue en p2).
- Si ninguna imagen pasa los filtros hay **fallback de render** de la página 1 (150 dpi,
  `cover_render.png`) cuando:
  - la página es una **portadilla tipográfica**: título máximo `>= 36 pt` y `<= 700`
    caracteres (Trench: 72 pt y 504), o
  - hay una **imagen de portada de baja resolución** en p1 (área `>= 0.8`, aspecto válido y
    lado corto `< 350 px`, como el asset 300×400 de los DUAL) y la página tiene `<= 700`
    caracteres.
  Una página de texto normal (Arco 10: 24 pt) y los libros sin imagen en p1–p3 no generan
  portada.
- `--cover` tiene prioridad absoluta y **no** descarta ninguna imagen interna.

La portada se promueve a `cover.xhtml` con `set_cover(..., create_page=False)`, que aporta
`cover-image`/`meta name="cover"` y un `lang` correcto. **Solo** se omite del cuerpo el asset
cuyo `rel_id` es la portada: una portada tomada del PDF, renderizada o externa no salta
ninguna imagen, así que las ilustraciones interiores se conservan. El capítulo implícito de
front matter (portadilla, índice, créditos) se conserva en el spine pero se excluye del nav
(`Chapter.in_toc=False`).

**Matriz de validación 09** (8 libros + un `--cover` externo): Trench usa el render de la
página 1 (1275×1650) y su ilustración de la página 9 queda en el cuerpo (89→90 imágenes);
Tales 03 usa la portada del PDF (1270×1800) y la franja 1260×112 pasa al cuerpo (4→5; la
spec 11 recupera las full-page restantes); Arco 10 se queda sin portada; Arco 2/7, Yuri,
Tales 01 y Harem conservan su portada de página 1 sin perder imágenes; con `--cover` externo
la primera imagen interna sigue en el cuerpo. En los 9 EPUB la portada no se referencia desde
ningún `chapter_*.xhtml` ni desde `nav.xhtml`.

## Capítulos

`epub/split.py` recorre el cuerpo del DOCX en orden. Un párrafo inicia capítulo si su
estilo es `Heading 1`/`Title` o si su texto (sin comillas/guillemets iniciales) empieza por
`chapter|capítulo|prologue|prólogo|interlude|epilogue|epílogo|part|volume|...`. Se
excluyen líneas con puntos de relleno (índices). El contenido previo al primer capítulo
queda como capítulo inicial.

### Modos de capítulos (`--split-mode`)

- `auto` (defecto): si el PDF aporta **≥ 3 capítulos** por outline o tipografía, usa
  `book`; si no, resuelve a `webnovel` cuando hay ≥ 20 headings H1 en el DOCX y a `book` en
  el resto.
- `book`: para light novels. `core/pdf/chapters.py` busca capítulos en el `.clean.pdf`:
  outline (`doc.get_toc()`), luego headings por tipografía y, si no hay, bloques de texto
  tapados por una imagen (títulos renderizados como arte). El outline puede tener varias
  entradas en la misma página y se respeta el orden. `core/docx/headings.py` ancla un
  `Heading 1` al párrafo que contiene el título (mapeo página PDF → `w:sectPr` del DOCX),
  buscando también en la página anterior y siguiente para tolerar desfases de ±1. Si
  `pdf2docx` soldó el título al cuerpo o al final de la página anterior, parte el párrafo
  en prefijo + heading + sufijo; si el título no aparece como texto (renderizado como
  imagen), inyecta al inicio de la página. No inyecta si la página ya tiene ese heading o
  es una página de índice. El reflujo no fusiona párrafos a través de un `w:sectPr` y en
  `book` se descartan los capítulos vacíos que repiten el título del anterior/siguiente.
  Cuando el PDF aportó capítulos, `split_chapters` y `extract_docx_chapters` reciben
  `textual_headings=False`: solo los `Heading`/`Title` inyectados crean capítulos, no los
  `Capítulo…` textuales del DOCX. Los headings repetidos con el mismo título que el
  capítulo actual se ignoran y su cuerpo se une al capítulo.
- `webnovel`: para PDFs con muchas entregas. Descarta capítulos sin cuerpo (solo título) y
  colapsa headings consecutivos con el mismo número (`Capítulo 01`/`Capítulo 1`) cuando uno
  es un stub; así se eliminan las líneas de TOC/breadcrumb que repiten el título antes del
  heading real. `_read_hidden` ignora las páginas de índice (`is_toc_page`), para no crear
  capítulos falsos desde el TOC.

### Títulos repetidos (spec 0.3.0/14)

`normalize_chapters` llama a `disambiguate_titles` **solo en modo `book`**, después de
`_drop_empty_title_duplicates` y antes de `_renumber`: agrupa por `squash_text` (mayúsculas y
acentos incluidos), deja la primera aparición intacta y añade ` (2)`, ` (3)`… a las
siguientes, conservando el texto original. El primer `<h1>…</h1>` del `Chapter.html` se
reemplaza por el título escapado, para que nav y cuerpo coincidan (`duplicate_h1=0`). No toca
`in_toc=False` ni títulos que ya acaban en ` (n)`; en `webnovel` no se aplica. La validación
ignora ese sufijo ordinal al comparar con el outline. Marca `Chapter.renamed_duplicate` y el
pipeline lo cuenta en `ConversionReport.renamed_duplicates` (`N duplicate titles
disambiguated` en el resumen). Como `extract_docx_chapters` también pasa por
`normalize_chapters`, el export de texto mantiene la paridad con el EPUB. No cambia el DOCX ni
el contenido de los capítulos.

### Detección por tipografía (spec 06)

`_read_typography` se usa cuando no hay outline. Calcula el tamaño de cuerpo (mediana de
líneas), busca líneas en la banda superior con tamaño ≥1.4× el cuerpo o ≥+1.5 pt en
negrita, ignora drop caps, portadillas con <200 caracteres de cuerpo y etiquetas de front
matter (`Autor`, `Ilustrador`…), une títulos de dos líneas o título + subtítulo y descarta
los títulos repetidos en ≥20 % de las páginas (running headers). Devuelve
`PdfChapterStart(..., source="typography")`; `auto` solo lo usa si aporta ≥3 capítulos.

La normalización es compartida por `split_chapters` (EPUB rico) y
`extract_docx_chapters` (texto plano), de modo que los capítulos de texto coinciden. Un
front matter que solo contiene imágenes puede existir únicamente en el EPUB rico.

### Patrones de título, normalización y front matter (spec 07)

`core/pdf/chapters.py` combina outline, tipografía y patrones textuales:

- `_read_patterns` busca en la banda superior `C1 - …`, `Capítulo/Chapter/Cap N`,
  `1. Título`, `Prólogo/Epílogo/Interludio/Sinopsis/Personajes/Cortesía/Palabras del
  Autor/Extra/Parte N`. Exige negrita, tamaño ≥1.10× el cuerpo o una página con poco
  texto; descarta TOC, running headers, notas entre corchetes y `Volumen N` suelto.
  Se fusiona con la tipografía: en la misma página gana el título más largo.
- **Etiquetas vs frases (spec 20)**: `_label_kind` distingue una etiqueta **sola**
  (`Personajes`, `Extra 1`, `Sinopsis`, o etiqueta + separador `: | · – — .` y subtítulo,
  `Extra: Kimberley…`) de una **etiqueta-frase** (`Personajes principales…`). La etiqueta
  sola se acepta con negrita, tamaño ≥1.10× el cuerpo, página con <120 chars de cuerpo o
  `prior_body == 0` (no hay cuerpo encima). La etiqueta-frase solo se acepta si además es
  heading-like, empieza en el 20 % superior de la página y tiene `prior_body < 50`; si no,
  es la primera línea de un párrafo. `prior_body` cuenta los chars de cuerpo por encima de
  la línea en la misma página. Assassin 22→21 y Tales 01 8→7; World Project, Haburare,
  Arco 5, Descent, NGNL y Myst conservan sus etiquetas.
- `core/text.normalize_title()` capitaliza la primera letra, corrige
  `Capitulo/Prologo/Epilogo`, inserta `: ` cuando falta tras el número
  (`Capítulo 397 De regreso…` → `Capítulo 397: De regreso…`) y conserva estilos como
  `C1 - …`, `Capítulo 1 | “…”` y los dos puntos existentes. `fold_text`/`squash_text`
  comparan sin acentos, espacios ni puntuación (cubre `Capı́tulo` y títulos partidos).
- **Outline**: descarta el título del libro (`doc.metadata.title`), la portada/créditos/
  ilustraciones y los volúmenes sueltos. Si el título es genérico (`Cap N`) o lleva
  prefijo de scan (`[…]`), usa el patrón real de la página (con tolerancia ±1 solo para
  prefijos). Una entrada level-1 que agrupa varios capítulos (`Cap 3, 4 y Epilogo`) se
  expande escaneando su rango de páginas.
- **Tipografía**: solo une líneas que también son de título (evita soldar la primera
  línea de cuerpo, como ocurría en Assassin) y repara palabras partidas en el salto
  (`Batall` + `a` → `Batalla`).
- **Anclaje**: `headings.inject_missing_headings` compara sin puntuación/espacios,
  prefiere párrafo completo > título al inicio > tras puntuación, rechaza menciones a
  media frase y reescribe el heading con el título normalizado del PDF.
- **Etiqueta con ilustración (spec 21)**: si el título es una etiqueta de sección
  (`label_kind` en `core/text.py`: `Personajes`, `Cortesía`, `Sinopsis`, `Extra`…) y el
  párrafo del título está precedido **solo** por párrafos-imagen (`w:drawing`/`w:pict`/
  `w:object` sin texto) del **mismo grupo de página** (`w:sectPr`), el heading se inserta
  **antes** de esas imágenes y la ilustración pasa al capítulo de la etiqueta. El prefijo
  va antes del heading y el sufijo se queda en el párrafo original; si el título ocupaba
  todo el párrafo, ese párrafo se mueve y se promueve a heading. Un `w:sectPr` en el
  párrafo del título cancela el movimiento y los capítulos normales conservan el orden
  imagen → título.
- **Limpieza**: `split_chapters` marca el capítulo implícito inicial como
  `in_toc=False` (sigue en el spine, no en el nav), quita fragmentos del propio título
  al inicio y del título siguiente al final, y compone subtítulos de títulos genéricos
  (`Capítulo 55` + `Sociedad Cielo y Tierra.` → `Capítulo 55: Sociedad Cielo y Tierra`).
- `docx/toc.py` también parte índices sin puntos guía cuando el párrafo empieza por una
  cabecera de índice y tiene al menos tres líneas visuales.

### Jerarquía L2 de capítulos (spec 08)

`_read_outline` recuerda el último level-1. Una entrada level 2 se promueve a capítulo
cuando su título empieza por `Capítulo`/`Chapter`/`Cap N` **y** el padre level-1 también es
un capítulo. Así se recuperan los 39 capítulos que DUAL 801–850 declara como hijos de 811.
No se promueven `Parte N`, `1. …`, títulos de relatos ni L2 colgando de
`Parte`/`Arco`/`Volumen`/portada: el outline sigue siendo L1 plano, sin TOC anidado real.
Un título genérico con dos puntos finales (`Capítulo 826:`) se normaliza a `Capítulo 826`.

## Reflujo geométrico (specs 0.3.0/12 y 16)

`core/pdf/lines.py` (`extract_lines`) lee el PDF con `page.get_text("words")`, agrupa por
`(block_no, line_no)`, descarta las bandas de margen (8 % superior/inferior), ordena por
`y0`/`x0` y devuelve `PdfLine`/`PdfWord` por página; las páginas sin texto (solo imagen) no
entran en el mapa.

`core/docx/geometry.py` (`geometry_reflow`) reconstruye párrafos cuando pdf2docx los unió:

1. `page_groups` (spec 11) da los bloques de cada página; `extract_lines` las líneas del
   `.clean.pdf`.
2. Se construye el flujo de palabras normalizadas (sin acentos/puntuación, uniendo las
   particiones con guion `pala-` + `bra`).
3. Cada párrafo de cuerpo (`Normal`, >250 chars, sin heading/TOC/imagen/tabla) se localiza
   en el flujo de una **ventana de páginas N-1..N+1** desde un cursor con **mapeo tolerante a
   erratas**: palabras normalizadas con `squash_text`, casan si son iguales o, con longitud
   ≥4, si la distancia de edición es ≤1; alineamiento voraz monotónico con ventana de 8
   palabras. Se exige que case ≥80 % de las palabras y que la primera y la última casen; si
   no, se omite y se cuenta `skipped`. Solo se aceptan cortes entre líneas cuyas palabras
   limítrofes casaron.
4. **Regla B**: `right_edge(página)` = p95 de `x1` de las líneas de cuerpo de esa página
   (fallback máximo; 524 en Tales); corte si
   `gap = right_edge(página de la línea actual) - x1(actual) >= ancho de la primera palabra
   de la línea siguiente`. Veto si la siguiente línea empieza en minúscula y la actual no
   termina en `TERMINALS` ni la siguiente en `LINESTARTS` (frase partida); tampoco se corta
   dentro de una palabra con guion.
5. Se corta en el offset de palabra calculado clonando runs con su `rPr` y copiando el
   `pPr`; el primer segmento conserva el `w:p` original y el `w:sectPr` (si lo había) pasa al
   último, para no mover la página. Los offsets se deduplican, los segmentos sin texto ni
   objeto se descartan y los `w:p` nuevos se insertan en el árbol. Devuelve
   `GeometryReport(split_paragraphs, created_paragraphs, skipped_unmapped, fallback_used,
   fallback_recovered, fallback_skipped, pages_used, protected)`; `created_paragraphs` cuenta
   solo los párrafos realmente añadidos (no los candidatos), y `protected` son esos `w:p`.
6. **Fallback de anclaje por frontera (spec 16)**: cuando pdf2docx concatena bloques en
   otro orden, el mapeo secuencial falla aunque el texto esté completo. Solo para esos
   párrafos (>250 chars, ya fallido el paso 3) se recorren las **fronteras de la regla B**
   de la ventana N-1..N+1 y, para cada una (`línea i → i+1`), se toman las **últimas 6
   palabras de la línea i** (`squash_text`) y se buscan con `str.find` en una forma canónica
   del párrafo (palabras normalizadas separadas por un espacio, con offset de vuelta al
   texto original); si el exacto falla se tolera **una errata de edición ≤1**. Una
   ocurrencia única basta para cortar tras ella. Si hay varias, se desambigua con las
   **primeras 6 palabras de la línea i+1**, que deben aparecer después; si sigue ambigua se
   descarta **solo esa frontera**, no el párrafo. Basta **una frontera válida** para
   recuperar el párrafo: no se exige cobertura global de la página (el párrafo puede cubrir
   solo una parte y el orden de bloques puede estar rotado). Los cortes se deduplican y
   ordenan; cada uno debe dejar **≥2 palabras a cada lado**, no caer en inicio/fin y
   conservar el texto concatenado. El fallback **no reordena bloques**: si el bloque está
   rotado, el orden dentro del párrafo se mantiene. Las líneas ya mapeadas por el paso 3 no
   pasan por aquí (`fallback_used` solo cuenta los fallidos). Contadores `fallback_used`,
   `fallback_recovered` y `fallback_skipped`; el resumen añade
   `N paragraphs recovered from reordered blocks` solo si `fallback_recovered > 0`.

`clean_document(..., pdf_path, geometry_reflow=True)` lo ejecuta **después** de tablas y TOC
y **antes** de `reflow_document`; `pipeline` le pasa el `.clean.pdf`. `geometry_reflow`
devuelve en `report.protected` los `w:p` que ha creado y `reflow_document(protected=...)` no
fusiona un párrafo si él o su vecino están protegidos, así el reflujo textual no deshace los
cortes geométricos. `--no-reflow` desactiva solo el reflujo textual; `--no-geometry-reflow`
desactiva este paso (incluido el fallback). Los contadores `geometry_splits`/
`geometry_skipped` y los de fallback llegan a `ConversionReport` y al resumen. No toca
capítulos, imágenes, tablas ni TOC; `extract_docx_chapters` y `split_chapters` ven los
párrafos nuevos por el mismo camino.

## Reflujo de párrafos

`core/docx/reflow.py` corrige dos artefactos de `pdf2docx` (activo por defecto):

- **Separar**: los `<w:br/>`/`<w:cr/>` internos se convierten en un nuevo párrafo cuando el
  texto anterior termina en puntuación o el siguiente empieza por comilla/guion; si no, en
  un espacio. Se preservan los runs (negrita/cursiva) y el `w:pPr`.
- **Separar diálogos adyacentes**: si una comilla de cierre (`" ” » ' ’`) va seguida de
  espacios y una comilla de apertura (`" “ « ' ‘`), se corta en un nuevo párrafo (regla
  textual, no depende de `w:br`). No corta listas con coma ni rayas.
- **Unir**: si un párrafo no termina en puntuación y el siguiente empieza en minúscula, se
  fusionan; los párrafos vacíos intermedios se eliminan. Títulos y párrafos con imagen son
  barreras.

`--no-reflow` lo desactiva; los contadores aparecen en el resumen.

## Validación de capítulos (spec 0.3.0/13)

`core/validate.py` (`validate_chapters`) corre en `pipeline.run` **después** de
`split_chapters` (que ya aplica `normalize_chapters`) y **antes** de `build_epub`. No
corrige ni reordena: solo emite `ChapterIssue(severity, kind, detail, title, number)` y un
`ValidationReport(issues, checked_chapters, expected, missing_numbers, stub_titles,
ignored_pages)` con `errors`/`warnings`/`ok`.

- **Cobertura del outline** (solo `book` con `pdf_chapters`): cada entrada del PDF debe
  tener un capítulo; el título se compara con `squash_text`, admitiendo un subtítulo
  compuesto tras `:`/`-`. Faltantes → `missing_chapter`; capítulos fuera del outline y con
  `in_toc=True` → `outline_mismatch` (warning). El umbral es
  `missing >= max(1, ceil(0.03 * expected))`: por encima, error; por debajo, warning.
- **Numeración**: con ≥20 capítulos y ≥80 % de títulos numerados (`chapter_number`) se
  calcula `min..max`. Huecos contiguos de ≤5 números → `number_gap` (error; rangos mayores,
  warning), duplicados → `number_duplicate` (warning) y un número menor que el anterior →
  `number_order` (error). Los huecos van a `missing_numbers`.
- **Títulos**: duplicados normalizados → `duplicate_title` (warning).
- **Cuerpos**: texto del capítulo (sin `<h1>`, sin etiquetas) <100 chars y sin `<img>`/`<table>`
  → `stub` (warning); sin texto ni objetos → `empty_chapter` (error).
- **Estructura**: toda entrada del nav (`in_toc=True`) debe tener un `chapter_NNNN.xhtml`;
  si no, `nav_missing_file` (error). El front matter implícito queda fuera del nav
  (`in_toc=False`), como ya hace `split_chapters`.
- **Detección**: sin outline y con ≥50 páginas y un solo capítulo → `outline_mismatch`
  (warning; Harem Bandit).
- **Páginas ignoradas**: `ignored_pages` no vacío → `ignored_pages` (error); con
  `--allow-ignored-pages`, warning.

`ConversionReport` expone `validation_errors`, `validation_warnings`, `missing_chapters`,
`stub_chapters` y `chapter_number_gaps`; el resumen del CLI muestra los contadores y, si hay
errores, los primeros 5 títulos afectados. Con `--strict-chapters` cualquier error lanza
`ChapterValidationError` (exit 7); sin el flag el EPUB se escribe igual y solo se avisa. La
web pasa los dos flags por `ConversionOptions` sin UI nueva. El troceo/fusión de libros
largos queda para la spec 17.

## Web local (spec 0.3.0/01)

La web es una capa opcional sobre el mismo pipeline. No duplica etapas: llama a
`core.pipeline.run()` desde un hilo y traduce el resultado a estados de UI.

```
web/
  app.py        create_app(), lifespan y main() con argparse/uvicorn
  jobs.py       JobManager, cola asyncio, workers y staging
  routes.py     API /api/*
  static/       index.html, app.css y app.js (diseño A compacto)
```

- **`app.py`**: monta `/static`, sirve `/` y arranca los workers en el lifespan. Acepta
  `--output-dir`, `--max-upload-mb`, `--workers`, `--host`, `--port` y `--open`. El extra
  `web` instala FastAPI, Uvicorn y `python-multipart`; la CLI no los importa.
- **`jobs.py`**: `JobManager` con una cola FIFO y un worker por defecto. Cada job se ejecuta
  con `asyncio.to_thread(run, options)` para no bloquear el event loop. Estados:
  `pending`, `processing`, `done`, `error`, `cancelled`. `Job.outputs` guarda un `OutputFile`
  por EPUB generado (`name`, `path`, `part_index`, `part_total`, `size_bytes`); una parte
  única cuenta como 1 de 1 y `output_name`/`output_path` siguen apuntando a la primera.
- **Salida**: al encolar se reserva el nombre (`touch` exclusivo) para que dos workers no
  elijan el mismo EPUB. `run()` recibe `force=True` y reemplaza el hueco de forma atómica.
  Sin `overwrite` se prueban `nombre.epub`, `nombre (1).epub`, etc. El staging vive en
  `output/.staging/<jobid>/` y se borra siempre. Con `keep_intermediate`, el `.docx` y el
  `.clean.pdf` se mueven a `output/.intermediates/<jobid>/`.
- **`routes.py`**: `GET /api/config`, `POST /api/upload`, `GET /api/jobs`,
  `POST /api/jobs/cancel-pending`, `POST /api/jobs/clear` y
  `GET /api/jobs/{job_id}/parts/{part_index}/download`. El upload valida extensión,
  tamaño, modo de capítulos, calidad y carpeta de salida. La descarga solo sirve el
  `path` de un `OutputFile` registrado en el job `done` (nunca una ruta del request; 404
  con `_reject` si el job no existe, no ha terminado o no tiene esa parte) y responde
  `FileResponse(..., media_type="application/epub+zip", filename=name)`.
- **UI**: el HTML/CSS/JS parte del prototipo `prototypes/web-demos/dir-1-tankobon.html`.
  Hace polling ligero de `/api/jobs` mientras hay trabajos activos y no usa WebSocket ni
  barra de progreso. La ruta de salida se muestra completa y se puede editar por lote.
- **Logs**: `logging_setup.configure_logging()` añade un `RotatingFileHandler` al logger
  `pdf_to_epub` (2 MB, 5 backups) en `logs/web.log`. `main()` lo configura; `create_app()`
  no escribe archivos para no ensuciar los tests. Un middleware registra los 4xx/5xx y las
  excepciones, y `jobs.py` registra el ciclo de cada trabajo. Los `.log` están ignorados;
  `logs/README.md` explica dónde mirar.
- **Alcance**: sin historial, autenticación, descarga combinada en ZIP ni persistencia. Los
  jobs viven en memoria; al reiniciar se pierde la lista, pero los EPUB siguen en disco. Los
  jobs `done` sí ofrecen descarga por parte (spec 25).
- **Arquitectura**: `core/` no importa FastAPI, Starlette ni Uvicorn. El test
  `tests/test_architecture.py` lo verifica.

## App de escritorio EPUB-chan (specs 0.3.0/27, 28, 31, 32, 37, 40, 41, 42, 43, 44, 47, 48, 49, 50 y 51)

```
apps/epub_chan/
  pyproject.toml   proyecto Flet; pdf-to-epub local vía uv.sources / dev_packages
  src/main.py      bootstrap: ventana, tema/fuentes y UI Flet con NavigationRail
                   (Inicio/Historial); cola con procesos aislados sobre run_split,
                   limpieza de completados y vista de historial
  src/app_logic.py helpers puros (sin Flet): UiSettings, build_options, job_outputs,
                   job_summary, format_elapsed, parse_int, HistoryEntry,
                   load_history/save_history/add_history_entry, format_history_date,
                   AppSettings/load_app_settings/save_app_settings
  src/theme_tokens.py  tokens M3 puros (sin Flet): paletas LIGHT/DARK, RADII, SPACING,
                   TYPE, fuentes; única fuente de hex de la app
  src/ui/theme.py  `register_fonts`, `build_themes`, `apply_theme`, `theme_mode_for`
                   (Theme/ColorScheme claro y oscuro + ThemeMode)
  src/ui/shell.py  `AppShell`: rail edge-to-edge + contenedor de vista activa
  src/ui/components/  primitivos M3 reutilizables (buttons, fields, navigation, cards,
                   options, queue_row, settings) re-exportados por `__init__.py`;
                   ConversionRow/JobRow
  src/ui/pages/    `home.py` (HomePage), `history.py` (HistoryPage) y `settings.py`
                   (SettingsPage)
  src/conversion_worker.py  worker sin Flet: payload/opciones, outcome y run_job
                   (run_split + mensajes por Connection al proceso padre)
  make_dmg.sh      .dmg con dmgbuild (fondo 680x420, posiciones, icono de volumen, symlink Applications)
  dmg_settings.py  ajustes de dmgbuild; dmg/background.svg + PNG 1x/@2x
  src/assets/icon.svg  icono editable (libro crema + hoja PDF amarilla doblada sobre bermellón, spec 44);
                   icon.png 1024×1024 RGBA opaco generado con rsvg-convert
  src/assets/fonts/  Manrope, Roboto y JetBrains Mono (TTF variables + licencias OFL)
```
- **Tema y tokens (spec 47)**: `theme_tokens.py` concentra la paleta claro/oscuro, radios,
  espaciado, tamaños y familias del canvas Doop `GCUIVhqfxd`; ningún hex vive fuera de ese
  módulo (hay un test de regresión). `ui/theme.py` traduce la paleta a `ft.Theme` claro y
  oscuro, registra las fuentes empaquetadas (`page.fonts`, rutas relativas a assets),
  aplica `ThemeMode.SYSTEM/LIGHT/DARK` y resuelve la paleta activa con
  `page.platform_brightness`. La preferencia `AppSettings.theme` (`system|light|dark`,
  por defecto `system`) se guarda de forma atómica en
  `~/Library/Application Support/EPUB-chan/settings.json`; un archivo corrupto o inválido
  cae a `system` sin romper el arranque. `ui/components/` ofrece los primitivos M3
  (botones filled/tonal/outlined/text, campos rellenos, checkbox, `PageHeader`,
  `NavigationRail` con marca e indicador `primary-container`, `SectionCard`, `EmptyState`,
  `OutputFolderBar`, `OptionsPanel`, `HomeActions` y `QueueRow` sin barras de progreso).
  Los módulos puros (`app_logic.py`, `theme_tokens.py`, `conversion_worker.py`) no
  importan Flet; las pruebas de UI usan `pytest.importorskip("flet")`.
- **Inicio e Historial (spec 48)**: `main.py` queda como bootstrap/controlador (cola,
  procesos `spawn`, cancelar, historial y callbacks) y la UI vive en `ui/shell.py`
  (`AppShell`) y `ui/pages/` (`HomePage`, `HistoryPage`). `AppShell` fija
  `page.padding=0` y compone un `Row` con `CrossAxisAlignment.STRETCH`, `spacing=0`: rail
  de 88 px de alto completo con fondo `surface-container-low` y borde derecho
  `outline-variant`, y contenedor de la vista activa con `background` y padding
  28/36/30. `HomePage` usa `PageHeader` «Inicio», `HomeActions` (Elegir PDFs tonal,
  Cambiar carpeta outlined, Convertir filled, Cancelar outlined, Opciones text), el panel
  de opciones plegable, `OutputFolderBar`, `SectionCard` «Cola de conversión» con contador
  `XX/XX` y acción «Limpiar completados», `EmptyState` y filas `JobRow`. `HistoryPage`
  usa `PageHeader` «Historial», `SectionCard` «Historial de conversiones» con contador,
  «Vaciar historial», filas `ConversionRow` en tono `done`, salidas en mono y el pie «El
  historial se guarda solo en este Mac.». `ConversionRow`/`JobRow` viven en
  `ui/components/queue_row.py` sobre `QueueRowView` (píldoras por tono con spinner solo en
  `Procesando`, sin barras de progreso). Los estados visibles son `En cola`, `Procesando`,
  `Procesado`, `Error` y `Cancelado`; `format_history_date` muestra `Hoy · HH:MM`,
  `Ayer · HH:MM` o `D MMM · HH:MM` (el ISO sigue en `history.json`). «Pendiente de
  confirmar» no existe en escritorio y no se implementa.
- **Inicio alineado con Doop (spec 50)**: `OptionsPanel` usa campos rellenos compuestos
  (`M3TextField`/`M3Dropdown`: bloque `surface-container-highest` radio 12, label estático
  dentro, valor debajo y borde inferior 2 px `outline`, control nativo sin decoración),
  tres columnas flexibles iguales (`expand=True`), checkboxes compuestos de ancho
  intrínseco (`M3Checkbox`) en horizontal a la izquierda y «Conversiones en paralelo» de
  300 px a la derecha con `wrap` limpio a ancho mínimo; los botones M3 fuerzan
  `elevation=0` y sombra transparente. Valores, callbacks, snapshot/restauración y
  resumen de Ajustes no cambian.
- **OptionsPanel responsive (spec 51)**: las dos filas del panel usan
  `ft.ResponsiveRow` (12 columnas, breakpoints sm/md): campos `sm:12 / md:4` (tres
  columnas iguales desde 768 px y apilados a ancho completo en 760, sin truncar) y grupos
  `sm:12 / md:8` (checkboxes) + `sm:12 / md:4` (selector de paralelo con `max_width=300`)
  para que en ventana ancha quede pegado al borde derecho y en ancho mínimo baje de línea
  sin apilar los checkboxes.
- **Ajustes y tema en caliente (spec 49)**: el rail incluye el tercer destino **Ajustes**
  (`ui/pages/settings.py`) con secciones compactas (`SettingsGroup`, `SettingsRow`,
  rótulos de sección) — Apariencia (Tema + `ThemeSelector` segmentado
  Automático/Claro/Oscuro), Conversión («Opciones de conversión» con resumen
  `options_summary` que navega a Inicio y abre el panel), Datos («Carpeta de salida» que
  abre el selector y «Historial» con `format_history_count` que navega a Historial) y
  Acerca de (una fila compacta `EPUB-chan · Versión 0.1.0 · macOS arm64`; sin
  `AboutCard`). Al elegir tema se guarda `AppSettings.theme` en `settings.json`, se llama
  a `apply_theme` y se reconstruyen `HomePage`/`HistoryPage`/`SettingsPage`/`AppShell` con
  la paleta nueva conservando pestaña activa, opciones, carpeta, cola (estado, detalle,
  salidas, «Sin partes», expandida) e historial; los handlers leen la UI vigente desde
  `ui`. El selector se deshabilita durante una conversión; con preferencia `system` el
  cambio de brillo del sistema reconstruye la UI (o se difiere al terminar el lote).

- `main.py` ejecuta cada conversión en un **proceso hijo** (`multiprocessing` con contexto
  `spawn`): `ctx.Pipe(duplex=False)` para progreso/resultado y `ctx.Process` con
  `daemon=True`; `conversion_worker.run_job` reconstruye `ConversionOptions` desde un payload
  de primitivas y llama a `run_split`, cerrando `conn` siempre. El padre lee los mensajes en
  un hilo auxiliar (`_collect_worker_messages`, `conn.recv()` bloqueante) que traduce los
  `progress` a la fila con `loop.call_soon_threadsafe` y hace `proc.join()`; el event loop de
  Flet no espera a la conversión ni comparte GIL con ella. Las conversiones pendientes se
  lanzan con `asyncio.gather` y un `asyncio.Semaphore(workers)` limita cuántos procesos
  corren a la vez; cada uno tiene su `workdir` temporal propio, que se borra al terminar.
  `resolve_parallel_jobs` decide los workers desde el selector (`auto`/1/2/3) y
  `auto_parallel_jobs` usa CPU y RAM (`detect_memory_bytes`): 1 con <4 CPU o <8 GiB, 3 con
  ≥12 CPU y ≥32 GiB, 2 en el resto (tope 3). Medido el 2026-12-30 con dos PDFs de ~55 s:
  2 procesos hacen 58 s cada uno y 58,5 s de pared (antes con hilos: 105 s y 103 s) con el
  event loop sin bloqueos >0,05 s.
- `main(page)` es `async`: fija `page.window` (980×780, mínimos 760×600), monta la UI con
  `page.add(...)`, llama a `page.update()`, espera `await page.window.wait_until_ready_to_show()`
  y ejecuta `await page.window.center()` para que la ventana quede centrada con su tamaño
  final (spec 41), sin el desplazamiento que produce redimensionar tras el tamaño por
  defecto.
- La ventana alterna las vistas Inicio e Historial con `NavigationRail` (visibilidad, sin
  router ni ventana aparte). La UI compacta (spec 40) tiene: cabecera solo `EPUB-chan`; una
  fila de acciones (`Elegir PDFs`, `Cambiar carpeta`, `Convertir`, `Cancelar`) con
  `Opciones` a la derecha; panel de opciones desplegable (`options_panel`) debajo; barra
  redondeada de carpeta de salida; y una clase `ConversionRow` reutilizada por la cola
  (`JobRow` la hereda) y el historial: fila de una línea con caja de icono, nombre con
  elipsis, píldora de estado (`En cola`/`Procesando`/`Procesado`/`Error`/`Cancelado`, con
  `ProgressRing` al procesar), `IconButton` de carpeta y chevron; panel de detalle
  desplegable (`detail_container`) con fecha (historial), detalle/resumen/error y una fila
  por salida (check + nombre, sin botón de carpeta repetido, spec 42). `JobRow` añade un
  checkbox «Sin partes» (`single_epub`, deshabilitado al iniciar/terminar el lote, ausente
  en historial); al construir el payload de cada job se aplica
  `with_single_epub(settings, job.single_epub)` de `app_logic.py`, que devuelve
  `split_chapters=0` solo para esa fila (spec 43). El único botón de
  carpeta de la fila llama a `reveal_folder` (`open <carpeta>`) y abre el **directorio**
  de salida sin seleccionar ningún EPUB, tanto con una salida como con partes. Los errores
  autodespliegan la fila y el detalle se muestra en color `ERROR`. «Limpiar completados»
  quita las filas terminales (`Hecho`/`Error`/`Cancelado`) y el historial conserva solo
  los éxitos.
- El historial vive en `~/Library/Application Support/EPUB-chan/history.json` (tope de 200
  entradas): `save_history` escribe de forma atómica (temporal + `os.replace`) y tanto una
  carga corrupta como un fallo de escritura se degradan sin romper la UI. Un
  `asyncio.Lock` serializa la actualización de `history_entries` y el guardado (para que dos
  finalizaciones simultáneas no se pisen); `save_history` corre con
  `await asyncio.to_thread(...)` fuera del event loop y el éxito inserta solo la tarjeta
  nueva al principio de `history_col` (`prepend_history_card`) en vez de reconstruir todo.
- La cabecera de la cola muestra `XX/XX` mediante `queue_progress(outcomes)` de
  `app_logic.py` (cuenta `TERMINAL_OUTCOMES = done/error/cancelled` sobre las filas visibles)
  y se refresca al añadir PDFs, al terminar o fallar cada fila y al limpiar completados.
- **Cancelar** activa `state["cancel_requested"]`: las filas `queued` pasan a `cancelled`
  («Cancelado») sin arrancar proceso; los procesos ya activos terminan su conversión actual
  (no se aborta `pdf2docx` a mitad) y el lote se cierra al liberar los slots; las canceladas
  no entran al historial. «Limpiar completados» usa `is_terminal_outcome` y retira también
  las canceladas.
- `app_logic.py` concentra la traducción UI → `ConversionOptions` y la lógica del historial;
  se testea en `tests/test_app_logic.py` y `tests/test_conversion_worker.py` (el
  `pythonpath` de pytest incluye `apps/epub_chan/src`).
- Build: `flet build macos --python-version 3.13 --arch arm64` (solo Apple Silicon); el
  paquete local se resuelve con `[tool.flet].dev_packages`. Flet no es dependencia del
  proyecto Python principal: `core/` no importa Flet. PyMuPDF se fija a `>=1.26.7,<2` en la
  CLI y en la app (spec 29) para evitar los extras de 2.x (`onnxruntime`, `pymupdf-layout`,
  `pymupdf4llm`, `networkx`); el `.app` queda en ~304 MB y el `.dmg` en ~142 MB. El build usa
  `--no-compile-packages` (`[tool.flet.compile] packages = false`) porque el loader de OpenCV
  (`cv2`, usado por `pdf2docx`) lee `cv2/config.py` del disco.

## Métricas de corpus (spec 0.3.0/15)

`core/metrics.py` mide la estructura de un EPUB y de su PDF sin convertir nada:

- `EpubMetrics`: `spine` y `nav` del OPF, `titles` del `nav.xhtml`, `duplicate_nav` y
  `duplicate_h1` por título normalizado, `tables`, `images`/`image_bytes`,
  `orphan_images` (imágenes de `EPUB/images/` no referenciadas por ningún
  `chapter_*.xhtml`, excluyendo `cover*`), `paragraphs`/`long_paragraphs`/`chars`
  (`LONG_PARAGRAPH_CHARS = 800`, umbral compartido con la spec 12) y
  `cover_referenced`.
- `empty_frames`/`header_strips`/`strips` reutilizan `image_filter.measure_image_stats` y
  `classify_furniture` (misma regla de la spec 11). La portada (`cover*`) nunca entra en el
  recuento de mobiliario. La presencia en el PDF se pasa como hashes SHA-256 de las
  imágenes embebidas (`core/corpus.py`), así el arte claro real no se confunde con un marco
  vacío; las imágenes con alpha o no decodificables se omiten.
- `PdfMetrics`: `pages`, `embedded_images`, `full_page_images` (área de colocación ≥0.8),
  `margin_repeats` y `text_chars`, solo con PyMuPDF.
- `BookMetrics.to_dict()` no incluye rutas absolutas ni timestamps; el JSON se serializa
  con claves ordenadas para que dos corridas sean idénticas byte a byte. `diff_metrics`
  compara dos JSON y devuelve líneas `libro.metric: antes -> después`.

`core/corpus.py` (`measure_corpus(pdf_dir, epub_dir)`) empareja por **stem normalizado**
(espacios/guiones/` (1)`/`_1`, sin distinguir mayúsculas) y devuelve `books`, `missing`
(PDF sin EPUB) y `extra` (EPUB sin PDF). No convierte ni escribe nada.

El CLI `pdf-to-epub corpus PDF_DIR --epub-dir DIR --json OUT [--baseline FILE]` imprime la
tabla por libro, escribe el JSON determinista y sale con código 1 solo si `--baseline`
produce diferencias. El test lento (`tests/test_corpus_regression.py`, marker `slow`) es
opt-in con `PDF_TO_EPUB_CORPUS=1`; mide `data/pdfs/test-books` contra `output/` (override con
`PDF_TO_EPUB_CORPUS_DIR`/`PDF_TO_EPUB_EPUB_DIR`), valida las invariantes (nav>0,
spine≥nav, 0 duplicados, cada entrada del nav con su capítulo, portada no referenciada,
0 empty_frames/header_strips) y, si existe `reports/spec-15/corpus-baseline.json` o
`PDF_TO_EPUB_BASELINE`, compara con `diff_metrics`. No escribe en `reports/`. El test
declara `KNOWN_ISSUES` con **una sola** entrada (Sentouin) que exime únicamente de
`duplicate_nav`/`duplicate_h1`, porque sus `PARTE N` se renderizan como imagen (spec 14); el
resto de invariantes y el baseline siguen aplicando, y un test fija las claves del mapa para
que no se amplíe sin spec. El baseline fija el valor exacto de esos duplicados (35), así que
un empeoramiento sí falla.

## Salida por partes para libros largos (spec 0.3.0/17)

Los libros que superan el límite de capítulos se convierten en **EPUB independientes**,
cortando solo en inicio de capítulo. No hay EPUB fusionado ni refactor de las etapas: cada
parte es el pipeline normal sobre una rebanada del PDF.

- `core/chunk.py` (`plan_chunks`, `slice_pdf`): `read_pdf_chapters` da los inicios (o se
  pasan ya leídos con `plan_chunks(..., chapters=...)`, spec 38); los
  capítulos que comparten página se agrupan y nunca se separan. Un libro se queda en **un
  solo rango** si su presupuesto de capítulos cabe en `max_chapters + SPLIT_MARGIN`
  (`100 + 30 = 130` por defecto) y respeta `max_pages` (si >0); así un libro de 101–130
  capítulos no se parte. Cuando sí se parte, se acumulan grupos hasta `max_chapters` (100 por
  defecto), de modo que cada parte tiene ≤100 capítulos (131 → 100+31; Divine 400 →
  101+100+100+100 con su `Sinopsis`). El primer rango empieza en la página 1 (incluye front
  matter) y el último termina en `page_count`; sin solapes ni huecos. Sin capítulos o dentro
  del límite → **un solo rango**. `slice_pdf` usa `doc.select` y escribe
  `workdir/<name>.partNN.pdf` conservando metadatos.
- `pipeline.run_split(options)`: lee los capítulos **una sola vez** con
  `read_pdf_chapters(options.input_pdf)`, se los pasa a `plan_chunks` y, si hay un solo
  rango, a `run(..., detected_chapters=...)` (spec 38), que así no vuelve a escanear el PDF
  para el modo `auto`/`book`; con varios rangos cada parte sigue leyendo su propia rebanada.
  Con un rango llama a `run(options, ...)` con el mismo nombre y comportamiento. Con varios,
  por cada rango crea la rebanada temporal y llama a
  `run` con un `ConversionOptions.model_copy`: `output_epub=<base>.partNN.epub`,
  `split_chapters=0` (evita recursión), `part_of_split=True`, `workdir/partNN`,
  `title='<título> — Parte N'` y `auto_cover` solo en la parte 1. `--cover` externo se
  respeta en todas porque el pipeline solo omite la portada **automática**
  (`options.auto_cover`). En `run` con `split_mode="auto"`, una parte acepta desde **1**
  capítulo detectado (`part_of_split`, frente a los ≥3 de un libro normal) para que una
  parte corta conserve `<h1>` y nav. La rebanada se borra al terminar; con
  `--keep-intermediate` quedan `.clean.pdf`/`.docx` en `workdir/partNN/`. Con `--force`,
  `run_split` limpia antes los `base.partNN.epub` (y `.tmp`) obsoletos, también cuando el
  libro vuelve a un solo rango (spec 26, sección C). Si una parte falla, la excepción sube,
  las anteriores quedan en disco y el progreso las lista.
- `ConversionReport` añade `part_index`, `part_total` y `part_range`; el CLI imprime
  `part N/M (chapters a–b, pages x–y)` y un agregado final
  `N parts · X chapters · 0 missing in each`.
- **Corpus** (`core/corpus.py` + `core/metrics.merge_epub_metrics`): si no hay
  `<stem>.epub` pero sí `<stem>.partNN.epub`, se mide cada parte y se agregan contadores y
  bytes, se concatenan `titles` y los booleanos usan OR. Si existen partes, **mandan sobre
  un `<stem>.epub` viejo** (la base no se cuenta ni como `extra`); si solo hay `<stem>.epub`,
  se mide como siempre. Así Divine/Myst siguen en el slow test sin `missing`/`extra` falsos.
- La validación de la spec 13 corre **por parte** con su propio outline; el plan garantiza
  que el rango de capítulos es contiguo y completo. La web llama también a `run_split` con
  `split_chapters=100` y `auto_cover`; el job guarda la primera ruta en `output_path`, registra
  cada parte en `outputs` y el detalle multiparte resume `N parts, X capítulos, Y imágenes`
  (sin rutas). El JSON de `/api/jobs` expone `outputs` con `download_url`, y la UI ofrece
  descarga por parte (spec 25).

## Decisiones

- **Python 3.12/3.13** (`>=3.12,<3.14`). Se excluye 3.14 por el conflicto histórico entre
  `pdf2docx` -> `opencv-python-headless` y numpy en esa versión.
- **pdf2docx** está congelado aguas arriba; se aísla en `docx/convert.py`.
- **Sin binarios externos**: `ebooklib` genera el EPUB en Python puro.
