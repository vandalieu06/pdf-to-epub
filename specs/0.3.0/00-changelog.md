# Changelog 0.3.0

| Fecha | Spec | Cambio |
| ----- | ---- | ------ |
| 2026-12-04 | 01 | Web local `pdf-to-epub-web`: lote, cola, estados, ruta editable y diseño A compacto |
| 2026-12-04 | 02 | Logs rotativos en `logs/web.log`, 4xx/5xx y errores de job |
| 2026-12-05 | 03 | Capítulos anclados al título real en modo `book`: sin títulos duplicados ni arrastre del capítulo anterior |
| 2026-12-06 | 04 | TOC original legible: una entrada por párrafo, conservando puntos guía y números de página |
| 2026-12-06 | 05 | Outline primero, anclaje ±1 página, TOC fuera de capítulos y stubs vacíos |
| 2026-12-06 | 06 | Detección de headings por tipografía y sin duplicar capítulos del PDF |
| 2026-12-06 | 07 | Patrones de título, normalización y front matter: nav limpio, títulos reparados y TOC sin puntos guía |
| 2026-12-06 | 08 | Jerarquía L2: se promueven capítulos anidados bajo un capítulo (DUAL 801–850 completo) |
| 2026-12-07 | 09 | Portada automática por señales del PDF (páginas 1–3), imagen PDF-only si falta en el DOCX, render de portadilla tipográfica y `--cover` sin descartar imágenes interiores; matriz: Trench renderiza p1 y conserva p9, Tales 03 toma la portada del PDF, Arco 10 sin portada, controles sin regresión |
| 2026-12-07 | 10 | Tablas-marco 1×2: se aplanan al cuerpo 141/148/264/288 marcos con sus estilos e imágenes, se conservan las 72 tablas de datos de Isekai 525–630 y los capítulos del TOC no cambian |
| 2026-12-08 | 11 | Filtro de mobiliario: marcos vacíos blancos o gris 236 (`light_frac` 235), tiras de cabecera lilas y franjas inventadas; recuperación de ilustraciones full-page con ancho/alto explícitos (JPEG sin JFIF, sin recomprimir), `images_filtered`/`images_recovered` y mapa de páginas compartido. Matriz: Isekai 5/2/2/3, NGNL 17/14, Tales 16, Harem 22, controles 45/92 |
| 2026-12-08 | 15 | Métricas de corpus: `core/metrics.py` (EPUB/PDF, mobiliario de la spec 11, JSON determinista y `diff_metrics`), `core/corpus.py` (emparejado por stem) y CLI `corpus`; test lento opt-in `PDF_TO_EPUB_CORPUS=1` con invariantes y baseline local **56/0/11 (204.678 B, 0 diffs)**, exención acotada `KNOWN_ISSUES` para los duplicados de Sentouin (spec 14) |
| 2026-12-12 | 12 | Reflujo geométrico: `core/pdf/lines.py` y `core/docx/geometry.py` reconstruyen párrafos por `right_edge(p95 x1) - x1` con veto de frase partida, mapeo tolerante (squash, edición ≤1, ≥80 %, primera/última) en ventana N-1..N+1 y cortes que el reflujo textual no fusiona (`protected`); `--no-geometry-reflow`, contadores `geometry_splits`/`geometry_skipped` y orden tablas→TOC→geometría→reflujo. Tales 01 707→2.561 (35 largos) y controles ≤±1,56 %; corpus slow 56/0 |
| 2026-12-12 | 16 | Anclaje por frontera para párrafos reordenados: `geometry.py` recorre las fronteras de la regla B y busca las últimas 6 palabras de la línea i (errata ≤1), desambigua con las primeras 6 de i+1 y descarta solo la frontera ambigua; basta una válida, con ≥2 palabras a cada lado e integridad. Solo en fallidos (`fallback_used/recovered/skipped`, frase CLI); los 151/2.105 secuenciales intactos. Tales 01 2.561→**3.015** (35→**16** largos, **38/63** recuperados, chars −0,16 %), controles 0 % y `--no-geometry-reflow` 707; corpus/slow 0 diffs |
