# Features

Estado de las funcionalidades de `pdf-to-epub` (v0.3.0).

## Implementadas

- **CLI `pdf-to-epub convert`** con opciones de metadatos, portada, márgenes, imágenes y
  control de intermedios (ver `docs/uso.md`).
- **Salida por partes para libros largos** (specs 17/26): por defecto, un libro de **más de
  130 capítulos** (100 por parte + margen de 30) se convierte en EPUB independientes
  (`base.partNN.epub`) cortando solo en inicio de capítulo y manteniendo juntos los
  capítulos que comparten página; 101–130 quedan en un solo EPUB. Título `— Parte N`,
  portada automática solo en la parte 1 (`--cover` externo en todas) e intermedios en
  `workdir/partNN`. Cada parte tiene ≤100 capítulos y acepta desde 1 capítulo detectado en
  el PDF para conservar `<h1>`/nav en partes cortas; con `--force` se limpian las partes
  obsoletas si el libro vuelve a un solo EPUB. `--no-split`/`--split-chapters 0`
  fuerza una salida; el corpus agrega `partNN.epub` como un solo libro. La web también
  parte por defecto y en cada trabajo terminado ofrece **descarga por parte** (`Descargar`
  si hay una sola salida; `N partes` y `Parte i/N · nombre · tamaño` si hay varias,
  spec 25).
- **Corpus de regresión** (spec 15): `pdf-to-epub corpus` mide PDFs y EPUB ya generados
  (spine/nav, duplicados, imágenes, tablas, párrafos) y escribe un JSON determinista
  diffeable contra un baseline; test lento opt-in con `PDF_TO_EPUB_CORPUS=1`. Exención
  documentada de duplicados para Sentouin (títulos-imagen `PARTE N`, spec 14), acotada por
  un test que fija las claves.
- **Web local `pdf-to-epub-web`** con el extra `web`: subida de varios PDFs, cola FIFO,
  estados pendiente/procesando/procesado/error y ajustes de lote, reutilizando el mismo
  pipeline que la CLI.
- **App de escritorio EPUB-chan para macOS (specs 27/28/31/32/33/34/35/36/37/40/41/42/43/44/47/48/49/50/51)**: `.app` arm64 y
  `.dmg` que reutilizan `core.pipeline.run_split` sin servidor; `NavigationRail` con Inicio e
  Historial, cabecera sin subtítulo, botón «Opciones» a la derecha de la fila de acciones con
  panel desplegable autooculto durante la conversión, cola compacta de una línea por PDF
  (icono, nombre, píldora de estado, carpeta y chevron) con **detalle desplegable inline**
  (resumen, progreso/error, salidas), checkbox por fila «Sin partes» para forzar un único
  EPUB (override de `split_chapters` por trabajo), barra de carpeta redondeada, conversiones en paralelo
  reales en procesos aislados (selector Automático/1/2/3 con heurística CPU/RAM; la UI no
  comparte GIL con las conversiones), botón Cancelar (cancela pendientes y deja terminar
  las activas), opciones básicas (modo, split, calidad, portada, estricto), icono de
  carpeta único por fila que abre el directorio de salida sin seleccionar ningún EPUB,
  limpieza de completados, historial persistente en JSON
  (`~/Library/Application Support/EPUB-chan/history.json`) con la misma fila compacta y
  «Vaciar historial», ventana 980×780 centrada al abrir (spec 41) e icono propio
  «Del PDF al libro» (libro abierto crema con hoja amarilla de esquina doblada sobre
  bermellón; SVG → PNG 1024×1024, spec 44).
- **Sistema de diseño M3 de EPUB-chan (spec 47)**: tokens claro/oscuro del canvas Doop
  (`theme_tokens.py`, única fuente de hex), tema Flet con `ThemeMode` sistema/claro/oscuro
  y preferencia persistente atómica en `settings.json`, fuentes Manrope/Roboto/JetBrains
  Mono empaquetadas en `src/assets/fonts/` (OFL, sin red) y componentes base en
  `ui/components/` (botones M3, campos/checkbox, `PageHeader`, `NavigationRail`,
  `SectionCard`, `EmptyState`, `OutputFolderBar`, `OptionsPanel`, `HomeActions`,
  `QueueRow` sin barras de progreso). `main.py` queda como bootstrap/cableado; la lógica
  pura (`app_logic.py`, `theme_tokens.py`, `conversion_worker.py`) no importa Flet.
- **Inicio e Historial con diseño M3 de EPUB-chan (spec 48)**: UI repartida en
  `ui/shell.py` (`AppShell`: rail lateral de alto completo con icono de marca, indicador
  `primary-container` y fondo propio) y `ui/pages/` (`HomePage`, `HistoryPage`); `main.py`
  queda como bootstrap/controlador. Inicio usa `PageHeader`, `HomeActions`, panel de
  opciones plegable, `OutputFolderBar`, `SectionCard` con contador/«Limpiar completados»,
  `EmptyState` y filas `JobRow`; Historial usa `SectionCard` con contador/«Vaciar
  historial», filas con fecha legible (`Hoy`/`Ayer`/`D MMM`), salidas en mono y aviso local.
  Estados `En cola`/`Procesando`/`Procesado`/`Error`/`Cancelado` en píldoras por tono
  (spinner solo al procesar, sin barras de progreso); se conserva toda la lógica de cola,
  paralelismo, cancelar, «Sin partes» e historial JSON.
- **Ajustes y selector de tema de EPUB-chan (spec 49)**: tercera vista del rail con
  grupos/filas M3 compactas (`SettingsGroup`/`SettingsRow`): Apariencia con `ThemeSelector`
  segmentado Automático/Claro/Oscuro, Conversión con resumen de opciones que abre Inicio,
  Datos (carpeta de salida e historial) y Acerca de en una fila (sin `AboutCard`). El tema
  se aplica en caliente reconstruyendo las vistas con la paleta nueva sin perder cola,
  opciones, carpeta ni historial; persiste en `settings.json`, sigue al sistema en modo
  Automático, se deshabilita durante una conversión y difiere los cambios de brillo del
  sistema al terminar el lote.
- **Inicio fiel al panel Doop (spec 50)**: campos rellenos compuestos con label estático
  dentro y borde inferior 2 px (`M3TextField`/`M3Dropdown`), tres columnas flexibles,
  checkboxes compuestos horizontales + selector de paralelo de 300 px con wrap limpio, y
  botones planos sin elevación/sombra; misma lógica y callbacks.
- **OptionsPanel responsive (spec 51)**: `ResponsiveRow` para campos (3 columnas en
  desktop, apilados a 760 px sin truncar) y para checkboxes + selector de paralelo (mismo
  row alineado a la derecha en ancho normal, wrap ordenado en ancho mínimo).
- **Ruta de salida editable por lote** en la web, con validación en servidor y nombres
  alternativos (`novela (1).epub`) cuando el EPUB existe y no se marca sobrescribir.
- **Sin historial en la web, autenticación ni descarga combinada**: la web escucha en
  `127.0.0.1` y deja los EPUB en la carpeta indicada; los trabajos terminados se descargan
  por parte desde la propia fila (spec 25). El historial persistente es solo de la app de
  escritorio (spec 32).
- **Logs rotativos de la web** en `logs/web.log` (2 MB por archivo, 5 backups): arranque,
  subidas, estados de job, errores con traza y HTTP 4xx/5xx. La carpeta se versiona, los
  `.log` no.
- **Export de capítulos en texto plano** desde el DOCX intermedio
  (`core/export.extract_docx_chapters`) con la misma detección de capítulos que el EPUB
  rico, para que otros proyectos (p. ej. `translate_novels`) traduzcan/analicen el texto.
- **Portada expuesta en el report** (`ConversionReport.cover_path`): la portada realmente
  usada (asset, imagen del PDF, página renderizada o copia del `--cover`) se escribe como
  `workdir/cover.<ext>` durante la conversión.
- **Portada automática con señales del PDF** (spec 09): candidatas de las páginas 1–3
  (del DOCX o directamente del PDF si pdf2docx perdió la imagen), filtradas por ocurrencia,
  área, aspecto, resolución y uniformidad; si no hay imagen válida y la página 1 es una
  portadilla tipográfica (título ≥36 pt, ≤700 caracteres) se renderiza. También se renderiza
  la página 1 cuando su imagen de portada es de baja resolución (llena la página pero el lado
  corto es <350 px, como los DUAL), para no quedarse sin portada. Solo sale del cuerpo
  la imagen elegida; `--cover` no descarta ninguna imagen interna. Las candidatas a ≤0,05
  puntos del máximo empatan y gana la página más temprana (World Project pasa a p1; Haburare,
  con 0,078, no cambia).
- **Portadas verificadas en la matriz 09**: Trench renderiza la página 1 y su ilustración de
  p9 queda en el cuerpo; Tales 03 toma la portada del PDF (la franja pasa al cuerpo); Arco 10
  se queda sin portada; Arco 2/7, Yuri, Tales 01 y Harem no cambian.
- **Índice original legible** (`core/docx/toc.py`): los TOC extraídos del PDF se parten en
  una entrada por párrafo, conservando puntos guía, números de página y formato, sin que el
  índice se convierta en capítulos; `--no-format-toc` lo desactiva.
- **Pipeline `pdf -> clean.pdf -> docx -> epub`** con etapas desacopladas y testeables.
- **Lectura de metadatos del PDF** (título, autor, descripción, palabras clave, fechas,
  procedencia) y mapeo a Dublin Core en el EPUB, con fallbacks (UUID4, `es`, nombre de
  archivo).
- **Eliminación de cabeceras/pies/pies de página** en dos pasadas: redacción geométrica en
  el PDF (huella con dígitos enmascarados) y limpieza de `section.header/footer` en el
  DOCX. Soporta **headers/footers multilínea** (spec 39): extiende la detección desde los
  bloques de la banda del 8 % hasta el 25 % superior/inferior, con distancia de línea y
  repetición ≥ `min_ratio`, y absorbe variantes partidas/fusionadas con firmas canónicas
  (p. ej. títulos largos en español de 3 líneas repetidos en cada página).
- **Preservación de imágenes** PDF -> DOCX -> EPUB, con deduplicación por hash, filtro de
  decorativas y portada elegida por señales del PDF (páginas 1–3) o `--cover`.
- **Uso de las imágenes originales del PDF** en vez de los rasters de página de pdf2docx
  (conserva aspecto/resolución); `--keep-docx-images` lo desactiva.
- **Filtro de mobiliario de página** (spec 11): descarta marcos de celda vacíos inventados
  (PNG casi blancos o gris muy claro y enormes), tiras de cabecera sólidas (bandas lilas) y
  franjas anchas,
  conservando las ilustraciones reales aunque sean claras si vienen del PDF.
  `--keep-all-images` lo desactiva; `--keep-docx-images` no aplica la regla de marcos
  vacíos. `report.images_filtered` y el resumen (`N furniture images dropped`) lo cuentan.
- **Recuperación de ilustraciones full-page** que pdf2docx no emite (spec 11): se insertan
  del PDF al inicio de su página, detrás del `Heading 1` si lo hay, al 90 % del ancho de
  texto y con su aspecto. Una por página, sin reutilizar digests ya presentes.
  `report.images_recovered` y `N illustrations recovered`.
- **Eliminación de banners/logos repetidos** en los márgenes (p. ej. el logo de un scan),
  por detección en el PDF y por número de referencias en el DOCX.
- **Optimización de imágenes** a JPEG (`--image-quality`, por defecto 85) para reducir el
  peso del EPUB (~32 MB -> ~6 MB en la novela de validación); `--keep-original-images`
  conserva los originales.
- **Portada al inicio del orden de lectura** (portada → índice → capítulos), sin duplicarla
  en el cuerpo: si la portada es una imagen del libro, esa única imagen se omite del cuerpo;
  las demás ilustraciones se conservan.
- **Detección de capítulos** por estilos Word y por marcadores de texto
  (`Capítulo`/`CAP N`/`Prólogo`/`Interludio`/`Epílogo`/...), con TOC en el EPUB.
- **Modos de capítulos** (`--split-mode auto|book|webnovel`): si el PDF tiene un outline
  usable, `auto` usa `book`; `book` ancla el `Heading 1` al título real, aunque esté a media
  página, soldado al cuerpo o desfasado ±1 página (así los capítulos no arrastran el final
  del anterior), ignora las páginas de índice y descarta los stubs vacíos repetidos;
  `webnovel` descarta capítulos vacíos y líneas de TOC/breadcrumb duplicadas.
- **Lectura única del outline** (spec 38): en conversiones de una parte,
  `run_split` lee el outline una vez y lo reutiliza en `plan_chunks` y en `run`
  (`detected_chapters`), ahorrando ~2–5 s por libro sin cambiar la salida; las partes de un
  libro multiparte siguen leyendo su propio PDF recortado.
- **Detección de capítulos por tipografía**: sin outline, detecta headings por tamaño,
  negrita y posición (banda superior), ignorando drop caps, TOC, portadillas, front matter
  y running headers. Cuando el PDF aporta capítulos, no se vuelven a trocear los
  `Capítulo…` textuales del DOCX ni se duplican títulos repetidos.
- **Patrones de título y normalización**: reconoce `C1 - …`, `Capítulo N`, `1. Título`,
  `Prólogo/Epílogo/Interludio/Sinopsis/Personajes/Cortesía/Palabras del Autor/Extra/Parte`;
  capitaliza, corrige `Capitulo/Prologo/Epilogo` y añade el `:` que falta tras el número.
  El outline descarta el título del libro, portada/créditos/ilustraciones y volúmenes
  sueltos, y expande entradas que agrupan varios capítulos (`Cap 3, 4 y Epilogo`).
- **Etiquetas de sección sin falsos positivos** (spec 20): distingue una etiqueta sola
  (`Personajes`, `Extra 1`, `Sinopsis`, `Extra: Kimberley…`) de una frase que empieza por
  etiqueta (`Personajes principales…`). La etiqueta sola se acepta con negrita, tamaño,
  página con poco texto o sin cuerpo encima; la frase solo si es un título claro (negrita o
  tamaño, 20 % superior y sin cuerpo encima). Assassin 22→21 y Tales 01 8→7 sin perder
  `Personajes`/`Cortesía` de World Project, `Extra` de Arco 5 ni `Sinopsis` de Descent.
- **Etiqueta con su ilustración** (spec 21): si el título de una etiqueta de sección
  (`Personajes`) está precedido solo por párrafos-imagen de la misma página, el heading se
  coloca **antes** de esas imágenes y la ilustración pasa al capítulo de la etiqueta (antes
  caía en el front matter y el capítulo salía vacío); los capítulos normales conservan el
  orden imagen → título. El umbral de stub baja a <100 chars, así que `Cortesía` (123)
  deja de avisar mientras un capítulo de una línea sigue siendo warning.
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
- **Títulos repetidos desambiguados** (spec 14): en modo `book`, si varios capítulos
  comparten título (ignorando mayúsculas/acentos) el primero se conserva y los siguientes
  reciben ` (2)`, ` (3)`… (`Parte 1`, `Parte 1 (2)`…) y el `<h1>` del cuerpo se actualiza
  para que nav y capítulo coincidan. No toca `in_toc=False`, no re-sufija ` (n)` existentes
  ni cambia `webnovel`; la validación ignora el ordinal al comparar con el outline y el
  export de texto mantiene la paridad. El resumen muestra `N duplicate titles
  disambiguated`.
- **Validación de capítulos antes de publicar** (spec 13): `core/validate.py` compara los
  capítulos con el outline (faltantes y extras), revisa numeración (huecos, duplicados,
  orden), títulos duplicados, stubs (<100 chars sin imagen/tabla), capítulos vacíos, entradas
  del nav sin fichero y páginas ignoradas. El reporte expone `validation_errors`/
  `validation_warnings`, `missing_chapters`, `stub_chapters` y `chapter_number_gaps`; el
  resumen muestra contadores y los primeros títulos. `--strict-chapters` bloquea con exit 7;
  `--allow-ignored-pages` degrada las páginas perdidas a warning. No corrige ni cambia el
  EPUB.
- **Aviso de páginas ignoradas** por pdf2docx (`warning: pdf2docx ignored pages …`).
- **Reparación de tablas falsas** (specs 10/18/19): se eliminan las tablas **vacías** de
  cualquier forma (sin texto, imagen ni anidada con contenido), los **word-grid** de una fila
  se unen en un párrafo, los **envoltorios 1×1** con imagen/dibujo/tabla anidada se desarrollan
  al cuerpo y los **marcos 1×2** se aplanan en cualquier orden: una celda vacía + otra con
  contenido descarta solo la vacía; una celda con imagen/dibujo + otra con texto/bloques mueve
  **ambas** al cuerpo conservando imagen y orden; cualquier tabla sin texto, sin anidada y
  con todas sus imágenes repetidas (≥5 referencias) se elimina como mobiliario (1×2 y las 2×2
  de Arco 2), mientras las ilustraciones únicas o mixtas se conservan. Las 1×1 de solo texto
  se conservan si son **únicas** (notas/títulos de NGNL e Isekai) y se eliminan si su texto
  se repite como header de página (`ASSASSIN`: 252 → 0, spec 19), junto con las
  1×2 con texto en ambas (Isekai 525–630), las 1×3 con datos (perfiles de Assassin, Kanojo) y
  las tablas de varias filas; una 1×3 con una frase partida (marca de continuación en el
  borde de celda) se desarrolla a párrafo conservando los runs y cada visual de sus celdas
  pasa a un párrafo propio (spec 22). El proceso es recursivo y `--keep-tables` lo desactiva.
- **Reflujo de párrafos**: separa diálogos que `pdf2docx` había pegado con saltos de línea o
  en la misma línea (comilla de cierre + comilla de apertura) y une frases cortadas por
  saltos de página; `--no-reflow` lo desactiva.
- **Reflujo geométrico** (spec 12): reconstruye párrafos que pdf2docx unió midiendo el hueco
  hasta el margen derecho de cada página (`p95(x1)`), con veto de frases partidas y mapeo
  tolerante a erratas en una ventana de páginas vecinas; no toca capítulos, imágenes, tablas
  ni TOC. Solo actúa en cuerpos >250 chars y se puede desactivar con
  `--no-geometry-reflow`. Contadores `geometry_splits`/`geometry_skipped` en el reporte y el
  resumen.
- **Recuperación de párrafos reordenados** (spec 16): si pdf2docx concatenó bloques fuera
  de orden y el mapeo secuencial falla, un fallback ancla cada frontera de la regla B con
  las últimas 6 palabras de la línea anterior; una ocurrencia única corta, varias se
  desambiguan con las primeras 6 de la línea siguiente y, si sigue ambigua, se descarta solo
  esa frontera. Basta una frontera válida (no exige cobertura de página), valida ≥2 palabras
  a cada lado y la integridad del texto; no reordena bloques ni toca los párrafos ya
  mapeados. Contadores `fallback_used`/`fallback_recovered`/`fallback_skipped` y
  `N paragraphs recovered from reordered blocks` en el resumen.
- **Manejo de errores** con códigos de salida documentados (1-6).

## Limitaciones

- La portada se decide con heurísticas (páginas 1–3, área, aspecto, resolución,
  uniformidad, ocurrencia y texto de la página). Un PDF con una cubierta fuera de las
  páginas 1–3, muy poco contrastada o con aspecto extremo puede quedarse sin portada; usa
  `--cover` para fijarla. Con `--keep-docx-images` no se usan las imágenes del PDF, así que
  la portada automática solo puede salir de la página renderizada o de `--cover`.
- La detección de cabeceras/pies, capítulos y el reflujo de párrafos son heurísticos; el
  `.docx` intermedio está pensado para corregirlos a mano. La validación de la spec 13
  evidencia los fallos (faltantes, huecos, stubs, páginas perdidas), pero no los corrige.
- El reflujo geométrico depende de que el PDF tenga capa de texto y una columna; páginas de
  imagen o texto a varias columnas no se reconstruyen. Si un párrafo no casa con las líneas
  del PDF se deja intacto y se cuenta como `skipped`.
- El filtro de imágenes y la recuperación full-page son heurísticos (blancos, desviación,
  geometría y área). En duda se conserva; `--keep-all-images` desactiva el filtro y
  `--keep-docx-images` desactiva sustitución, marcos vacíos y recuperación.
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
