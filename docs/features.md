# Features

Estado de las funcionalidades de `pdf-to-epub` (v0.3.0).

## Implementadas

- **CLI `pdf-to-epub convert`** con opciones de metadatos, portada, márgenes, imágenes y
  control de intermedios (ver `docs/uso.md`).
- **Web local `pdf-to-epub-web`** con el extra `web`: subida de varios PDFs, cola FIFO,
  estados pendiente/procesando/procesado/error y ajustes de lote, reutilizando el mismo
  pipeline que la CLI.
- **Ruta de salida editable por lote** en la web, con validación en servidor y nombres
  alternativos (`novela (1).epub`) cuando el EPUB existe y no se marca sobrescribir.
- **Sin descarga, historial ni autenticación**: la web escucha en `127.0.0.1` y deja los
  EPUB en la carpeta indicada.
- **Logs rotativos de la web** en `logs/web.log` (2 MB por archivo, 5 backups): arranque,
  subidas, estados de job, errores con traza y HTTP 4xx/5xx. La carpeta se versiona, los
  `.log` no.
- **Export de capítulos en texto plano** desde el DOCX intermedio
  (`core/export.extract_docx_chapters`) con la misma detección de capítulos que el EPUB
  rico, para que otros proyectos (p. ej. `translate_novels`) traduzcan/analicen el texto.
- **Portada expuesta en el report** (`ConversionReport.cover_path`): la primera imagen del
  PDF se escribe como `workdir/cover.<ext>` durante la conversión.
- **Índice original legible** (`core/docx/toc.py`): los TOC extraídos del PDF se parten en
  una entrada por párrafo, conservando puntos guía, números de página y formato, sin que el
  índice se convierta en capítulos; `--no-format-toc` lo desactiva.
- **Pipeline `pdf -> clean.pdf -> docx -> epub`** con etapas desacopladas y testeables.
- **Lectura de metadatos del PDF** (título, autor, descripción, palabras clave, fechas,
  procedencia) y mapeo a Dublin Core en el EPUB, con fallbacks (UUID4, `es`, nombre de
  archivo).
- **Eliminación de cabeceras/pies/pies de página** en dos pasadas: redacción geométrica en
  el PDF (huella con dígitos enmascarados) y limpieza de `section.header/footer` en el
  DOCX.
- **Preservación de imágenes** PDF -> DOCX -> EPUB, con deduplicación por hash, filtro de
  decorativas y portada (la primera imagen del PDF, o `--cover`).
- **Uso de las imágenes originales del PDF** en vez de los rasters de página de pdf2docx
  (conserva aspecto/resolución); `--keep-docx-images` lo desactiva.
- **Eliminación de banners/logos repetidos** en los márgenes (p. ej. el logo de un scan),
  por detección en el PDF y por número de referencias en el DOCX.
- **Optimización de imágenes** a JPEG (`--image-quality`, por defecto 85) para reducir el
  peso del EPUB (~32 MB -> ~6 MB en la novela de validación); `--keep-original-images`
  conserva los originales.
- **Portada al inicio del orden de lectura** (portada → índice → capítulos), sin duplicarla
  en el cuerpo.
- **Detección de capítulos** por estilos Word y por marcadores de texto
  (`Capítulo`/`CAP N`/`Prólogo`/`Interludio`/`Epílogo`/...), con TOC en el EPUB.
- **Modos de capítulos** (`--split-mode auto|book|webnovel`): si el PDF tiene un outline
  usable, `auto` usa `book`; `book` ancla el `Heading 1` al título real, aunque esté a media
  página, soldado al cuerpo o desfasado ±1 página (así los capítulos no arrastran el final
  del anterior), ignora las páginas de índice y descarta los stubs vacíos repetidos;
  `webnovel` descarta capítulos vacíos y líneas de TOC/breadcrumb duplicadas.
- **Detección de capítulos por tipografía**: sin outline, detecta headings por tamaño,
  negrita y posición (banda superior), ignorando drop caps, TOC, portadillas, front matter
  y running headers. Cuando el PDF aporta capítulos, no se vuelven a trocear los
  `Capítulo…` textuales del DOCX ni se duplican títulos repetidos.
- **Patrones de título y normalización**: reconoce `C1 - …`, `Capítulo N`, `1. Título`,
  `Prólogo/Epílogo/Interludio/Sinopsis/Personajes/Cortesía/Palabras del Autor/Extra/Parte`;
  capitaliza, corrige `Capitulo/Prologo/Epilogo` y añade el `:` que falta tras el número.
  El outline descarta el título del libro, portada/créditos/ilustraciones y volúmenes
  sueltos, y expande entradas que agrupan varios capítulos (`Cap 3, 4 y Epilogo`).
- **Front matter fuera del nav**: la portadilla, el índice y los créditos siguen en el
  spine, pero no aparecen como primera entrada del TOC.
- **Limpieza de títulos**: quita fragmentos repetidos al inicio del capítulo y fragmentos
  del título siguiente al final; compone subtítulos de títulos genéricos
  (`Capítulo 55: Sociedad Cielo y Tierra`).
- **Índice sin puntos guía**: los TOC que pdf2docx dejó como un solo párrafo se parten en
  entradas legibles cuando empiezan por una cabecera de índice.
- **Jerarquía L2 conservadora**: un `Capítulo N` anidado como level 2 bajo otro capítulo se
  promueve a capítulo (DUAL 801–850); las `Parte N`, subpartes numeradas y relatos siguen
  fuera del troceado L1 hasta que exista un TOC anidado real.
- **Aviso de páginas ignoradas** por pdf2docx (`warning: pdf2docx ignored pages …`).
- **Reparación de tablas falsas** de una fila (palabra por celda) que `pdf2docx` genera en
  líneas justificadas, para que el texto se copie como prosa; `--keep-tables` lo desactiva.
- **Reflujo de párrafos**: separa diálogos que `pdf2docx` había pegado con saltos de línea o
  en la misma línea (comilla de cierre + comilla de apertura) y une frases cortadas por
  saltos de página; `--no-reflow` lo desactiva.
- **Manejo de errores** con códigos de salida documentados (1-6).

## Limitaciones

- Se asume que la primera imagen del PDF es la portada; si no lo es, se usará como portada
  y se quitará del cuerpo (`--cover` no evita ese descarte).
- La detección de cabeceras/pies, capítulos y el reflujo de párrafos son heurísticos; el
  `.docx` intermedio está pensado para corregirlos a mano.
- La jerarquía level-2 del outline (subpartes de Tres Cuerpos, “Parte N” de NGNL, relatos
  de Poison) todavía no genera un TOC anidado: los capítulos de nivel 1 siguen planos.
- La web es de uso personal y no tiene autenticación; no está pensada para exponerse en una
  red compartida.

## Pendientes / ideas

- `--json` para salida legible por máquinas.
- Ajuste fino de estilos CSS y metadatos EPUB por plantilla.
- Detección de cabeceras/pies con clustering cuando la heurística de huella no basta.
- OCR para PDFs escaneados.
- Modo por lotes en la CLI (la web ya cubre el lote).
