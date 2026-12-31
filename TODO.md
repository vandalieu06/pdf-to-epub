# TODO — pdf-to-epub

Contexto persistente para retomar el proyecto en una sesión nueva sin depender solo del prompt.
Léelo junto con `AGENTS.md` y `docs/arquitectura.md`.

## Estado actual

- Versión de specs: **0.3.0**.
- Specs cerradas: `01` web local, `02` logs, `03` anclaje de capítulos al título,
  `04` TOC original legible, `05` outline primero y mapeo de páginas, `06` headings por
  tipografía, `07` patrones de título, normalización y front matter, `08` jerarquía L2 de
  capítulos anidados, `09` portada automática, `10` tablas-marco 1×2, `11` filtro y
  recuperación de imágenes, `12` reflujo geométrico, `13` validación de capítulos, `14`
  títulos repetidos, `15` corpus de regresión, `16` anclaje por frontera para párrafos
  reordenados, `17` salida por partes para libros largos, `18` tablas envoltorio, `19`
  headers repetidos en tablas 1×1, `20` etiquetas de sección sin falsos positivos, `21`
  `Personajes` con su ilustración y stubs reales, `22` tablas 1×3 de texto partido, `23`
  desempate de portada por página, `24` portada renderizada para imagen p1 de baja
  resolución, `25` descarga por partes en la web, `26` troceo con margen y capítulos
  detectados en partes cortas, `27` app Flet de escritorio macOS arm64, `28` marca EPUB-chan
  e icono de libro mágico, `29` PyMuPDF fijado a la rama 1.x, `30` carpeta `apps/epub_chan` e
  icono a mayor escala, `31` alinear verticalmente estados y acciones en la cola, `32`
  historial persistente de conversiones y limpiar completados en EPUB-chan, `33` opciones
  colapsables y autoocultas durante la conversión, `34` conversiones en paralelo con
  selector y modo automático por hardware, `35` contador `XX/XX` de progreso en la cola,
  `36` cancelar conversiones pendientes, `37` conversiones en procesos aislados y UI
  fluida en EPUB-chan, `38` lectura única del outline en el pipeline, `39` headers y
  footers multilínea, `40` UI compacta con filas desplegables en EPUB-chan, `41` ventana
  inicial centrada, `42` icono de carpeta único que abre el directorio de salida, `43`
  checkbox «Sin partes» por fila en la cola, `44` icono «Del PDF al libro», `45` DMG con
  acceso directo a Aplicaciones, `46` presentación cuidada del DMG (fondo, layout, icono de
  volumen).
- Resultado 11 (matriz 14+3): Isekai 414–741 **5/2/2/3** (0 marcos; 525–630 con 72 tablas);
  NGNL 01 **17** (spine 7/7), NGNL 08 **14**; Tales 03 **16** (15/15 recuperadas, spine 9/8);
  Harem 22 (0 franjas); controles Isekai 001–064 **45** y Trench **92** sin pérdida.
- Resultado 12 (matriz + slow): Tales 01 **707 → 2.561** párrafos (106 → **35** largos,
  chars −0,65 %); Myst +0,41 %, Isekai 001–064 +1,56 %, My Daughter +1,13 %, Haburare
  −0,66 %, Trench 0 %; `--no-geometry-reflow` 707, `--no-reflow` 2.346; corpus slow 56
  pares / 0 diffs.
- Resultado 15: CLI `corpus` + test lento opt-in; baseline actual **56 pares / 0 missing /
  15 extra** (204.972 B, sha256 `67a5bbb6…`, regenerado en la 17), **0 diffs** y
  **0 invariantes**; Sentouin ya sin duplicados (35 títulos desambiguados en la 14).
- Resultado 13 (validación): `core/validate.py` valida cobertura de outline, numeración,
  títulos, stubs/vacíos, nav y `ignored_pages` antes de escribir el EPUB. Divine **400
  numerados / 0 missing / 0 gaps / 0 errores** y `--strict-chapters` exit 0 (231 s; normal
  236,6 s, 1.551 p); Harem 1 capítulo + warning y EPUB escrito; DUAL 801–850 contiguo con
  `Capítulo 826`; Myst/Isekai/Tales 0 errores (Myst 1 stub real). `--strict-chapters` →
  exit 7 y `--allow-ignored-pages` cubiertos por tests. Corpus reconciliado: 8 diffs de
  Divine/Harem/DUAL explicados por 12/16, `long_paragraphs` sin subir, baseline 204.820 B
  sha `81a7a381…`, slow 0 diffs/0 invariantes. El **chunking** pasa a la spec 17.
- Resultado 14 (títulos repetidos): `disambiguate_titles` en modo `book` deja la primera
  aparición y sufija las siguientes ` (2)`, ` (3)`… (por `squash_text`, sin tocar
  `in_toc=False` ni ` (n)` existentes), actualiza el primer `<h1>` y marca
  `renamed_duplicate`. Sentouin nav **53/spine 56**, **35 renombrados**, **0 dups
  nav/h1**, h1==nav, **3.412 párrafos**, chars −0,016 %, 14 imágenes; validación 0
  `duplicate_title`/`outline_mismatch` y solo 2 stubs de p261. Paridad export/split 54/54;
  controles idénticos (0 renombrados); corpus 5 diffs solo de Sentouin (dups 35→0),
  baseline 204.958 B sha `91361067…`, slow 0 diffs/0 invariantes. Harem sigue con 1
  capítulo por falta de cortes; OCR descartado con el spike.
- Resultado 16 (anclaje por frontera): Tales 01 **2.561 → 3.015** párrafos (**35 → 16**
  largos, chars −0,16 %, nav 8); **38/63** párrafos recuperados (`fallback_recovered`), +552
  cortes y 25 skipped. Replay **151 párrafos / 2.105 cortes** exactos y texto squash idéntico
  (222.098 chars). Controles Myst/Isekai/My Daughter/Haburare/Trench **0 %** y 0 largos
  nuevos (`fallback_recovered=0`; Trench ejecuta 33 y recupera 0); `--no-geometry-reflow`
  **707** exactos y `--no-reflow` **2.898/25**. Matriz 9 jobs en 149,7 s; corpus/slow 0
  diffs y 0 invariantes.
- Resultado 17 (salida por partes): **split por defecto a 100 capítulos** (cambio de
  comportamiento); `--no-split`/`--split-chapters 0` fuerza una salida. Divine **4 partes**
  (101/100/100/100 entradas, nav 401, texto ±0,0 %, portada solo part01) y Myst **2**
  (100+1, nav 101, 0 missing, texto ±0,0 %); controles y `--no-split` intactos. Nombres
  `base.partNN.epub`, título `— Parte N`, intermedios en `workdir/partNN`, `run_split`
  borra base y `partNN` viejos con `--force`; fallo de parte corta y lista las previas. La
  web usa `run_split` (primera ruta + `N parts`/rutas en el detalle, sin UI de selección) y
  el corpus agrega `partNN` con precedencia sobre la base. Baseline 204.972 B sha
  `67a5bbb6…`, slow 0 diffs/0 invariantes.
- Resultado 18 (tablas envoltorio): vacías de cualquier forma eliminadas; 1×1 con
  imagen/dibujo/tabla anidada desarrolladas (1×1 solo texto intacta: Assassin 252); marcos
  1×2 en cualquier orden (vacía+contenido descarta la vacía; imagen+texto mueve ambas); y
  mobiliario de cualquier forma si no hay texto/anidada y **todas** las imágenes tienen
  `count_image_references >= 5`. Harem **160→0 tablas** (2.667 par, 264.894 chars, 22
  imágenes, nav 1/3; `--keep-tables` **323** crudas), Arco 2 **367→1** (27×3 de datos),
  Isekai 525–630 **72** e Assassin **255** conservadas. Corpus baseline 204.975 B sha
  `ddcb541b…`, slow 0 diffs/0 invariantes.
- Resultado 19 (headers 1×1): Assassin **255→3 tablas** (las 1×3 de datos), **3.495
  párrafos**, **354.116 chars** (−2.016 = 252 × 8 del header), 14 imágenes, nav 21/spine 24;
  `--keep-tables` deja **256** crudas. Controles sin cambios: Harem 0, Isekai 72, Arco 2 1,
  NGNL 1, Myst 0, Tales 0. Corpus baseline 204.973 B sha `0fe77527…`, slow 0 diffs.
  `Personajes principales…` sigue fuera del nav (falso positivo de pattern en la nota del
  autor, deuda aparte).
- Resultado 20 (etiquetas): Assassin **outline 22→21, nav 21, 0 missing** (3 tablas, 3.495
  párrafos, 354.116 chars, 14 imágenes) y Tales 01 **nav 8→7** (281.979 chars, 3.015
  párrafos; la frase queda en `Capítulo 4`). Etiquetas reales intactas: World Project nav 8
  con `Personajes`/`Cortesía` (chars −6/+6 por reflow), Haburare nav 9, Arco 5 nav 29 con
  `Extra: Kimberley` (tablas 450→2), DUAL 50. Corpus baseline 204.910 B sha `58e74b66…`,
  slow 0 diffs; 415 tests + 1 skipped y ruff limpios. Deudas nuevas: World Project
  `Personajes` vacío con `--strict-chapters` (`empty_chapter`) y `Cortesía` stub; TOC
  anidado. El `Epílogo` doble de Imouto viene del PDF (confirmado por el usuario el
  2026-12-13) y **no se considera deuda**.
- Resultado 21 (etiqueta con arte y stubs): World Project **`--strict-chapters` exit 0**, 0
  errores/0 warnings, nav 8; `Personajes` pasa a contener su ilustración (front matter 2→1,
  total **15 imágenes**) y `Cortesía` (123 chars) deja de ser stub; 2.533 párrafos y 308.282
  chars exactos. Haburare nav 9 y Arco 5 nav 29 (`Extra: Kimberley`) intactos; Trench
  idéntico (el arte de capítulos normales no se reordena). Corpus baseline 204.904 B sha
  `2290ecce…`, slow 0 diffs; 422 tests + 1 skipped y ruff limpios.
- Resultado 22 (tablas 1×3 de texto partido): la 1×3 de Imouto 03 (p101) sale como párrafo
  (`He llegado────…`), **0 tablas 1×3**, chars 261.161 idénticos, nav 5/spine 8 y 19 imágenes
  sin cambios; el A/B contra el pre-fix solo cambia la tabla (y un párrafo). Assassin intacto
  (3 tablas, nav 21, 354.116 chars, 3.495 párrafos); Kanojo sin tocar. Corpus baseline
  204.904 B sha `08ca2859…`, slow 0 diffs; 430 tests + 1 skipped y ruff limpios.
- Resultado 23 (desempate de portada): World Project usa **p1** de portada (`img_0000`, arte con
  título) y el cuerpo abre con p2; Haburare sigue en p2 y ninguna otra portada cambia (A/B de
  los 18 libros con ≥2 candidatas). 15 imágenes sin duplicados, nav 8, 2.533 párrafos /
  308.282 chars, strict exit 0; corpus slow 0 diffs; 435 tests + 1 skipped y ruff limpios.
- Resultado 24 (portada renderizada): 12/12 DUAL y Divine part01 con `cover_render.png` de p1
  (1240×1754 en los DUAL) y la miniatura 300×400 conservada en el cuerpo (0 duplicados);
  Arco 6/9/10 siguen sin portada; Trench, World Project y Haburare intactos. Corpus baseline
  204.930 B sha `1b92335e…` (absorbe 12 DUAL, Divine y Arco 10), slow 0 diffs; 441 tests +
  1 skipped y ruff limpios.
- Resultado 25 (descarga por partes en la web): `Job.outputs` con `download_url` por parte y
  `GET /api/jobs/{id}/parts/{part_index}/download` (solo archivos registrados, 404 con motivo);
  UI con `Descargar` o `N partes` + `Parte i/N`. Validado: Myst 2 partes descargadas (200,
  `application/epub+zip`, bytes idénticos), Haburare 1 salida, traversal no sirve `secreto.epub`;
  445 tests + 1 skipped y ruff limpios.
- Resultado 26 (troceo con margen y partes cortas): 100 por parte + margen de 30 → no se parte
  hasta superar 130; Descent C001–100/C101–200/C201–244, Myst e Isekai 525–630/631–741 quedan en
  un solo EPUB (C99/C100/C200 con `<h1>` y nav; 0 `.partNN` obsoletos), Divine sigue 4×100.
  Parte corta con `--split-chapters 2` conserva `<h1>`/nav; corpus 27 libros/69 campos, 0
  invariantes; baseline 204.842 B sha `c6685fc1…`, slow 0 diffs; 455 tests + 1 skipped y ruff.
- Resultado 27 (app Flet macOS arm64): `apps/epub_chan` reutiliza `core.pipeline.run_split`;
  `flet build macos --python-version 3.13 --arch arm64 --yes` exit 0 → `.app` (456 MB, firma
  ad-hoc, módulos Python nativos arm64, Python 3.13, `pdf_to_epub`/`pymupdf`/`pdf2docx`
  embebidos) y `make_dmg.sh` → `.dmg` (237 MB); arranque de humo OK; 461 tests + 1 skipped y
  ruff limpios. Colores de la UI con tokens de tema (modo oscuro/claro legibles).
- Resultado 46 (presentación del DMG): `make_dmg.sh` usa `uvx --from dmgbuild dmgbuild`
  con `dmg_settings.py`; fondo `dmg/background.svg` + PNG/@2x (680×365, área de contenido real), ventana 680×420, EPUB-chan y Applications en bandejas 190×190 con etiquetas dentro y flecha, icono de volumen propio y symlink; DMG 112 MB
  verificado al montar (`.background.tiff`, `.DS_Store`, `.VolumeIcon.icns`), app firmada
  intacta. `491 passed + 1 skipped` y ruff limpios.
- Resultado 45 (DMG con Aplicaciones): `make_dmg.sh` monta un staging temporal con
  `EPUB-chan.app` + symlink `Applications -> /Applications` y genera el DMG; verificado al
  montar (`ls -la`). `491 passed + 1 skipped` y ruff limpios.
- Resultado 44 (icono «Del PDF al libro»): elegida la dirección C entre las propuestas de
  `prototypes/epub-chan-icon/`; `icon.svg`/`icon.png` 1024×1024 opaco actualizados,
  `icon_background="#e8462f"`, docs/README ajustados; `AppIcon.icns` y `.dmg` regenerados;
  pendiente de validación visual del usuario en el Dock.
- Resultado 43 («Sin partes» por fila): `with_single_epub` en `app_logic.py`;
  `ConversionRow`/`JobRow` con checkbox compacto en la fila de cola, deshabilitado al
  convertir y ausente en historial; `convert()` construye el payload con el `split_chapters`
  efectivo por trabajo. Tests unitarios de `with_single_epub`; 491 passed + 1 skipped y
  ruff limpios; `.app`/`.dmg` regenerados y validación visual pendiente del usuario.
- Resultado 42 (icono de carpeta único): eliminado el botón de carpeta por salida del
  desplegable y `reveal_in_finder`; único `folder_btn` por fila llama a `reveal_folder`
  (`open <carpeta>`) sin seleccionar EPUB, igual para una salida o multiparte. 488 passed
  + 1 skipped y ruff limpios; `.app`/`.dmg` regenerados y pendiente de validación visual.
- Resultado 41 (ventana centrada): `main(page)` async, `page.update()` +
  `await page.window.wait_until_ready_to_show()` + `await page.window.center()` tras montar
  la UI; mantiene 980×780 y mínimos 760×600. `488 passed + 1 skipped` y ruff limpios;
  build `.app`/`.dmg` regenerado y validación visual pendiente del usuario.
- Resultado 40 (UI compacta en EPUB-chan): `ConversionRow` reutilizada en cola (`JobRow`) e
  historial con fila de una línea (icono, nombre con elipsis/tooltip, píldora de estado con
  `ProgressRing` en `Procesando`, botón carpeta y chevron) y detalle desplegable
  (fecha/resumen/progreso/error/salidas con botón propio); errores auto-desplegados; icono
  de carpeta colapsado abre el directorio de salida (`reveal_folder`) y cada salida usa
  `open -R`. Cabecera sin subtítulo, `Opciones` (`FilledTonalButton`) a la derecha en la
  fila de botones, panel de opciones desplegable debajo, carpeta de salida en barra
  redondeada con elipsis/tooltip. Sin cambios en `history.json`/worker/pipeline; 488
  passed + 1 skipped y ruff limpios; build `.app`/`.dmg` regenerado y pendiente de
  validación visual del usuario.
- Resultado 39 (headers/footers multilínea): `detect_headers_footers` extiende las semillas
  de la banda del 8 % al bloque contiguo (gap ≤ altura de línea) dentro del 25 %
  superior/inferior si repite ≥ `min_ratio` páginas, de forma transitiva (hasta 8 bloques),
  y una pasada de firmas canónicas concatenadas elimina variantes partidas/fusionadas
  ancladas en banda. Chillin’ 01–04 reconvertidos en paralelo: 953/1068/1000/956 líneas
  eliminadas; 0 residuos repetidos del header en EPUB (solo 1 título legítimo en la
  portadilla); se mantienen 7/8/7/7 capítulos y 12/13/12/13 imágenes. En Vol. 03 se expone
  un `empty_chapter` preexistente («Extra Especial de la Edición Digital» sin cuerpo tras
  limpiar su última línea de header). Tests nuevos de multilínea, variante partida,
  zona/línea y footer; 488 passed + 1 skipped y ruff limpios. Validación visual en la app
  pendiente del usuario.
- Resultado 38 (lectura única del outline): `plan_chunks(..., chapters=None)` reutiliza la
  lista si se la pasan; `run_split` lee `read_pdf_chapters(options.input_pdf)` una vez y la
  pasa a `plan_chunks` y a `run(..., detected_chapters=...)` en una parte (modo `auto` con
  umbral 3/1 y modo `book` explícito), manteniendo multiparte; tests nuevos en
  `test_chunk.py`/`test_pipeline.py`; perfilado DUAL 101–200 55,96→50,5–51,5 s, Haburare
  33,5→31,3 s, Imouto 05 39,2→35,1 s, Incubus 56,1→51,2 s, `reads=1` en los 4; A/B DUAL
  601–650 paridad exacta; suite completa y ruff limpios.
- Resultado 37 (procesos aislados en EPUB-chan): `conversion_worker.py` nuevo (sin Flet) con
  `build_job_payload`/`options_from_payload`/`outcome_from_reports`/`run_job`; `main.py`
  sustituye `asyncio.to_thread(run_split)` por un proceso `multiprocessing` spawn por
  trabajo (`Pipe` + `_collect_worker_messages` en hilo, semáforo de workers y limpieza del
  `workdir`), historial con `asyncio.Lock`, `save_history` en `asyncio.to_thread` e
  inserción incremental de tarjeta; `tests/test_conversion_worker.py`. Medido con DUAL
  101–200 e Incubus: cada job 58,3/58,5 s y total 58,5 s (antes con hilos 105,1/103,5 s y
  105,1 s) con heartbeat del event loop ≤0,05 s; 480 tests + 1 skipped y ruff limpios;
  validación manual en la app y build `.app` pendientes del usuario.
- Resultado 36 (cancelar pendientes): botón «Cancelar» en el lote; `queued` → `Cancelado`
  al instante y las activas terminan su conversión; `TERMINAL_OUTCOMES` incluye `cancelled`
  para contador y limpieza; 474 tests + 1 skipped y ruff limpios; prueba manual de
  cancelación pendiente del usuario.
- Resultado 35 (contador de cola): cabecera con `XX/XX` (`queue_progress` cuenta `done` y
  `error`); se actualiza al añadir, terminar/fallar cada fila y limpiar completados; 472
  tests + 1 skipped y ruff limpios; prueba manual pendiente del usuario.
- Resultado 34 (conversiones en paralelo): selector Automático/1/2/3 en Opciones; heurística
  CPU/RAM en `app_logic.py` (`auto_parallel_jobs`; este Mac 10 CPU/24 GiB → 2); scheduler con
  `asyncio.Semaphore` + `asyncio.gather` por fila; 471 tests + 1 skipped y ruff limpios;
  prueba manual con 4 PDFs pendiente del usuario.
- Resultado 33 (opciones colapsables): panel «Opciones» toggle con icono; se colapsa solo
  al convertir y restaura el estado previo al terminar; 468 tests + 1 skipped y ruff limpios;
  corrección: botón compacto (`height=32`, densidad compacta, icono 16, tarjeta padding 8);
  prueba visual manual pendiente del usuario.
- Resultado 32 (historial en EPUB-chan): `NavigationRail` con Inicio/Historial, historial
  persistente en `~/Library/Application Support/EPUB-chan/history.json` (atómico, tope 200),
  «Limpiar completados» y «Vaciar historial» con confirmación; `HistoryEntry` y helpers en
  `app_logic.py`; Flet MCP 1.2.0 vía `uvx` en `~/Dev/opencode.jsonc` (sin tocar deps del
  proyecto); 468 tests + 1 skipped y ruff limpios; corrección: destinos del `NavigationRail`
  centrados verticalmente (`group_alignment=0.0`, `Row` con `CrossAxisAlignment.STRETCH`) y
  `min_width=64` (72 − 8); prueba manual visual en `flet run` pendiente del usuario.
- Resultado 31 (alinear estados en la cola): `JobRow` con columna de contenido a la izquierda
  y riel derecho con estado + «Mostrar en Finder» por salida, centrado verticalmente con
  `CrossAxisAlignment.CENTER`; 461 tests + 1 skipped y ruff limpios; revisión visual en
  `flet run` pendiente del usuario.
- Resultado 30 (apps/epub_chan e icono grande): app movida a `apps/epub_chan` (rutas activas
  actualizadas); icono B/N escalado ×1,27 (arte 888×965 sobre 1024, 87 %×94 %), `icon.png`
  regenerado; probado con `flet run`; release `.app`/`.dmg` pendiente de que el usuario lo
  pida.
- Resultado 29 (PyMuPDF `<2`): CLI y app con **pymupdf 1.28.2** (sin `onnxruntime`,
  `pymupdf-layout`, `pymupdf4llm` ni `networkx`); `EPUB-chan.app` baja a **304 MB** (antes 456) y
  el `.dmg` a **142 MB** (antes 227); 461 tests + 1 skipped y ruff limpios.
- Resultado 28 (EPUB-chan): app renombrada a `EPUB-chan` (`epub-chan`, bundle id
  `dev.pdf2epub.epub-chan`) con icono propio de libro mágico B/N (`icon.svg` →
  `icon.png` 1024×1024 RGBA) y `EPUB-chan.app`/`EPUB-chan.dmg`; 461 tests + 1 skipped y ruff
  limpios.
- Último commit: ver `git log --oneline -5` (cada spec va en un commit).
- Verificación: `uv run pytest` (**474 passed, 1 skipped**) y `uv run ruff check .` (limpio).
- Documentación autoritativa: `docs/arquitectura.md`, `docs/uso.md`, `docs/features.md`.
- Portadas: desde la spec 09 la portada se elige con señales del PDF (páginas 1–3, área,
  aspecto, resolución, uniformidad, ocurrencia y texto); la 23 desempata por página más
  temprana a ≤0,05 de score y la 24 renderiza p1 cuando la única imagen de portada es de baja
  resolución (DUAL y Divine part01). Arco 6/9/10 siguen sin portada a propósito.
- Corpus de pruebas: `data/pdfs/test-books/` (56 PDFs: 44 normales + 12 volúmenes DUAL;
  incluye Trench Crusade) con síntomas en `data/pdfs/test-books/README.md`. `data/`,
  `output/` y `.DS_Store` no se versionan.
- Salidas: en `output/` hay EPUB de casi todo el corpus; los 20 libros de la matriz 07
  están regenerados con 07 (Descent 001–244, My Daughter, Tres Cuerpos, Sentouin, Assassin,
  Rakuraku, Imouto, Poison, NGNL 01/08, Divine, Trench, Volumen World Project, Haburare,
  Myst, blacksmith, Incubus, Isekai 001–064). Los 12 DUAL se convirtieron en la prueba de
  paralelismo `run-04`; 801–850 se recuperó en la spec 08. La matriz 09 regeneró las portadas
  de Trench, Tales 03, Arco 2/7/10, Yuri, Tales 01 y Harem, y la matriz 10 regeneró los cuatro
  Isekai 414–741 y los controles Isekai 001–064, DUAL 801–850, Myst, Trench y My Daughter. Las
  salidas viejas de Isekai 414–741 estaban desactualizadas (menos capítulos y tablas de más);
  el resto sigue con salidas más antiguas.

## Reglas de trabajo

- SDD: primero la spec (`proposed`), aprobación explícita, luego `in-progress`, código,
  tests, docs, `completed`.
- **Un commit por spec**: spec + código + tests + docs + fila del changelog. Nada de
  commits separados solo para el changelog.
- El changelog **no lleva hashes de commit** (`specs/<version>/00-changelog.md`).
- Tests: `uv run pytest -q`. Lint: `uv run ruff check .`.
- No commitear PDFs, EPUBs, `.DS_Store`, `output/` ni `data/`.

## Reportes de tests

- La tab `tests` escribe `reports/spec-NN/run-MM.md` con el resumen y deja los logs
  completos en `reports/logs/`. Todo `reports/` es local y no se versiona; la convención
  está en `reports/README.md` en disco.
- `main` recibe solo estado + ruta + resumen ≤15 líneas; no lee logs completos salvo para
  un fallo concreto.
- Si la tab `tests` pierde contexto, se reinicia y se le pide leer el último
  `reports/spec-NN/run-MM.md` antes de continuar.
- `TODO.md` es la fuente de verdad del estado; los reportes son evidencia.
- Corridas completas: 3 subagentes en paralelo, uno por lote, con **máximo 3 `pdf2docx`
  concurrentes**. Validado en `run-04` (12 DUAL, 230 s, CPU pico 74,6 %, RSS 2,9 GB,
  swap 0); si la CPU sostenida pasa de ~85–90 % o hay presión de memoria, bajar a 2.

## Roadmap (orden recomendado)

### 06 — Detección de headings por tipografía (completada)

- **Resultado**: Incubus 47, Trench 43, Imouto 8, Divine 402, Haburare 10, Poison 15,
  Myst 101, My Daughter 19, DUAL 101; NGNL 4/7; controles Isekai 64/32.
- **Spec**: `specs/0.3.0/06-deteccion-headings-tipografia.md` (`completed`).
- **Aprendizaje**: cuando el PDF aporta capítulos, se desactivan los headings textuales del
  DOCX; si no, cada capítulo aparece dos veces. Los títulos repetidos de la fuente se
  ignoran y su cuerpo se une al capítulo.

### 07 — Patrones de título, normalización y front matter (completada)

- **Resultado**: Descent C001–100 103/102, C101–200 102/101, C201–244 46/45 (títulos
  `C1 -`); My Daughter 19/18 (índice ya no es un blob); Tres Cuerpos 7/6 (sin título de
  portada); Sentouin 54/53; Assassin 22/21 (incluye VIII, XIII y perfiles); Rakuraku 7/6;
  Imouto 8/7 (`Batalla a Muerte`, `Epílogo`); Poison 15/14; NGNL01 8/7 (outline agrupado
  expandido); NGNL08 7/6; Divine 402/401 (títulos `Capítulo N:`); Trench 43/43 (sin
  duplicados ni fragmentos); Volumen World Project 9/8 (Personajes/Cortesía); Haburare
  10/9; Myst 102/101 (`Capítulo 55: Sociedad Cielo y Tierra`); blacksmith 10/9; Incubus
  48/47; Isekai 001–064 65/64. DUAL no entró en la matriz 07; se midió en la 08.
- **Spec**: `specs/0.3.0/07-patrones-titulos-normalizacion-front-matter.md` (`completed`).
- **Aprendizaje**: el front matter implícito se queda en el spine y sale del nav con
  `Chapter.in_toc=False`; los títulos se comparan sin acentos/puntuación (`squash_text`) y
  se normalizan al detectar, pero el anclaje del DOCX usa la forma “squashed”. Las
  entradas de outline que agrupan capítulos se expanden por rango de páginas. La limpieza
  de fragmentos solo toca párrafos cortos al inicio/fin y líneas solo-símbolo.

### 08 — Jerarquía L2 de capítulos anidados (completada)

- **Resultado**: DUAL 801–850 pasa de 12/11 a **51/50**; se recuperan 812–850 como
  capítulos y el 811 deja de absorber ~246.000 caracteres. Controles sin cambios
  (Tres Cuerpos 7/6, NGNL01 8/7, NGNL08 7/6, My Daughter 19/18, Myst 102/101).
- **Spec**: `specs/0.3.0/08-jerarquia-l2-capitulos-anidados.md` (`completed`).
- **Aprendizaje**: solo se promueven L2 `Capítulo N` cuyo padre L1 también es un capítulo;
  `Parte N`, `1. …` y L2 bajo partes/volúmenes siguen fuera. El TOC anidado real (partes
  con capítulos hijos) queda pendiente.

### 09 — Portada automática (completada)

- **Objetivo**: no usar a ciegas la primera imagen como portada. Candidatas de las páginas
  1–3 (asset del DOCX o imagen directa del PDF) filtradas por ocurrencia, área, aspecto,
  resolución y uniformidad; fallback a renderizar la página 1 si es una portadilla
  tipográfica (título ≥36 pt, ≤700 caracteres). Solo sale del cuerpo la imagen elegida.
- **Resultado (matriz 09, 9 conversiones)**: Trench pasa a renderizar la página 1
  (1275×1650) y la ilustración de p9 queda en el cuerpo (89→90 imágenes); Tales 03 usa la
  portada del PDF (1270×1800) y la franja 1260×112 pasa al cuerpo (4→5), con las 16
  full-page pendientes de la spec 11; Arco 10 sin `cover.xhtml` ni borrados; Arco 2/7,
  Yuri, Tales 01 y Harem sin regresión (conteos de imágenes del cuerpo idénticos); con
  `--cover` externo la primera imagen interna se conserva. La portada no se referencia desde
  ningún `chapter_*.xhtml` ni desde `nav.xhtml`.
- **Spec**: `specs/0.3.0/09-portada-automatica.md` (`completed`). Reporte local:
  `reports/spec-09/run-01.md`.
- **Aprendizaje**: el área sola no basta (Arco 2 p2 tiene imágenes grandes y uniformes); la
  ocurrencia distingue banners (occ 80/46) de portadas (occ 1); los vectores no son señal
  (Trench p1 no tiene y Arco 7 p3 llega a 0.561 con una tabla); la señal útil para una
  portadilla sin imágenes es el tamaño máximo de título, no el dibujo. La portada PDF-only
  solo es segura cuando el cuerpo usa las imágenes del PDF (`--keep-docx-images` la
  desactiva).

### 10 — Tablas-marco 1×2 y headings en celdas (completada)

- **Objetivo**: aplanar las tablas de 1 fila × 2 columnas que pdf2docx genera como marco
  (primera celda con icono/banner, segunda con el texto) sin perder estilos, imágenes ni
  tablas anidadas; conservar las tablas de datos y no inventar capítulos desde celdas.
- **Resultado (matriz 10)**: Isekai 414–473/474–524/525–630/631–741 → nav **61/52/107/112**
  (60/51/106/111 sin el título del libro), `repaired_tables` **141/148/264/288**, `<table>` en
  el EPUB **0/0/72/0** y 0 duplicados. 525–630 conserva sus **72** tablas 1×2 de datos.
  631–741 pasa de 288 marcos a 0 tablas. Con `--keep-tables` (414–473) no se aplana nada:
  `repaired_tables=0` y los 141 marcos siguen en el cuerpo. Controles Isekai 001–064 65/64,
  DUAL 801–850 51/50, Myst 102/101, Trench 43/43 y My Daughter 19/18 sin regresión.
  `extract_docx_chapters` = `split_chapters` (60/60, títulos idénticos).
- **Spec**: `specs/0.3.0/10-tablas-marco-1x2.md` (`completed`). Reporte local:
  `reports/spec-10/run-01.md`.
- **Aprendizaje**: las salidas viejas de `output/` estaban desactualizadas y hacían pensar que
  faltaban 28–64 capítulos; la reconversión limpia ya daba el TOC. El problema era de
  **layout**: 141/148/264/288 `<table>` de marco llegaban al cuerpo. Los `Capítulo N` dentro de
  celdas son párrafos `Normal` duplicados de headings del cuerpo (0 `Heading 1` en celdas), así
  que aplanar no cambia el conteo de capítulos. El baseline inicial de 631–741 quedó
  contaminado por una edición concurrente de `clean.py`; la corrida final vio 288 marcos.

### 11 — Filtro y recuperación de imágenes (completada)

- **Objetivo**: descartar imágenes casi uniformes (PNG 1848×3668), franjas vectoriales
  (aspecto >3, alto <300, >85 % blanco), tiras lilas de cabecera y miniaturas; recuperar
  desde el PDF las ilustraciones full-page que pdf2docx no emite.
- **Implementación**: `core/image_filter.py` (`ImageStats`, `classify_furniture`,
  `filter_assets`) con reglas `empty_frame` / `near_uniform` / `header_strip` / `strip`;
  `core/docx/pages.py` (`page_groups`, compartido con `headings._pages`) y
  `core/docx/recover.py` (una full-page por página, área ≥0.8, detrás del heading, ancho
  90 %). En el pipeline: extract → apply → filter → recover → optimize → portada → split.
  Contadores `images_filtered`, `images_recovered` e `images_recovery_skipped`.
- **Resultado (matriz 14+3)**: Isekai 414–741 **5/2/2/3** (0 marcos, 525–630 con sus 72
  tablas y −1,74 MB); NGNL 01 **17** (0 lilas; spine 7/7, la portadilla vacía se descarta),
  NGNL 08 **14** (todas reales: no hay tira lila en ese libro); Tales 03 **16** (portada p1 +
  15/15 full-page recuperadas una vez y en su capítulo; spine 9/8 por el front matter
  implícito con la ilustración de p4); Harem 22 (0 franjas, 0 recuperadas, 1 capítulo);
  Isekai 001–064 45 y Trench 92 sin pérdidas; `--keep-all-images` 41/0/0;
  `--keep-docx-images` **43** (inventario DOCX, sin portada). **0 bytes inflados** en las
  recuperadas (3.799.929 B = suma del PDF). Reportes: `reports/spec-11/run-01.md` y
  `run-03.md`.
- **Fuera de alcance**: las 160 tablas 1×1/1×2 de Harem (spec de tablas aparte).
- **Casos**: Isekai 414–741 (imágenes inventadas), Harem Bandit (6 franjas + 22
  ilustraciones), No Game No Life (tiras lilas), Tales 03 (15 full-page perdidas).
- **Aprendizaje**: `std<8` no basta (los marcos de Isekai tienen `std` 27–38 por el borde
  negro); la firma es fondo casi blanco + ≥1 Mpx + ausencia en el PDF. En 525–630 los
  marcos son blancos (`white_frac` 0,91–0,94), pero en 414–473 son **gris 236**
  (`white_frac` 0,10–0,16, `light_frac` 0,911–0,960, `mean_gray` 229–237): la regla final
  es `white_frac ≥0.90` **o** (`light_frac ≥0.85` y `mean_gray ≥220`), con `light_frac` a
  235 (no 225/230) y la cláusula `not in_pdf`, que salva Harem `img_0004`. El color lila
  por media RGB da falsos positivos: hay que exigir geometría de tira y `std` bajo. No usar
  “alto <300” ni miniatura por área: borran arte pequeño real del control. Una franja
  inventada puede tener glifos (`std` 51) y colarse como arte; por eso `strip` también marca
  banda ausente del PDF con relación ≥2.5 y alto ≤100 px (Tales 236×80). La recuperación
  con área ≥0.8 solo aporta full-page reales; bajar a 0.6 metería 10 imágenes de Trench.
  Además, python-docx deduplica partes de imagen idénticas: si el original ya está en el
  DOCX, el `rel_id` se reutiliza y se perdería del cuerpo; por eso la recuperación compara
  también el hash SHA-256 de los bytes, no solo `pdf_image.digest`. `run.add_picture` debe
  recibir **ancho y alto explícitos** (alto = ancho × alto_px / ancho_px): con solo el ancho,
  python-docx calcula la escala con la densidad JFIF y los JPEG de Tales p1/p4 (`horz_dpi=0`)
  lanzan `ZeroDivisionError`; pasar ambos evita recomprimir y conserva el original.
- **Depende de**: 09 (portada decidida antes de `split_chapters`).

### 12 — Reflujo geométrico (completada)

- **Objetivo**: reconstruir párrafos cuando el PDF no tiene separadores (leading y x0
  uniformes, sin sangría). Usar el hueco ragged-right y la geometría del PDF; evitar
  párrafos de 50 líneas.
- **Implementación**: `core/pdf/lines.py` (`extract_lines`: palabras por `(block,line)`,
  bandas de margen fuera, páginas sin texto omitidas) y `core/docx/geometry.py`
  (`geometry_reflow`: ventana de páginas N-1..N+1, mapeo tolerante a erratas —palabras
  normalizadas, igualdad o edición ≤1 con longitud ≥4, ventana de 8, ≥80 % casadas y
  primera/última casadas—, regla B `right_edge(página) - x1(actual) >= ancho de la primera
  palabra siguiente` con `right_edge = p95(x1)` de la página, veto de minúscula sin
  puntuación y cortes solo entre palabras limítrofes casadas; clona runs con `rPr` y copia
  `pPr`, conserva `w:sectPr` en el último segmento, deduplica offsets, descarta segmentos
  vacíos y devuelve los `w:p` creados en `report.protected`; `reflow_document(protected=...)`
  no fusiona esos párrafos ni sus vecinos). Se ejecuta en `clean_document` tras tablas/TOC y
  antes del reflujo textual, con el `.clean.pdf`; `--no-geometry-reflow` lo desactiva y
  `--no-reflow` no. Contadores `geometry_splits`/`geometry_skipped` en reporte y CLI.
- **Resultado (run-03)**: Tales 01 **707 → 2.561** párrafos y **106 → 35** largos, chars
  −0,65 % (2.500–2.850, ≤40); Myst +0,41 %, Isekai 001–064 +1,56 %, My Daughter +1,13 %,
  Haburare −0,66 %, Trench 0 %; 0 largos nuevos y nav/spine/tablas/imágenes/duplicados
  idénticos. `--no-geometry-reflow` = 707/106; `--no-reflow` = 2.346/61 con geometría activa.
  Corpus slow 56 pares / 0 diffs (baseline 204.749 B, sha `0dbceb43…`).
- **Deuda**: **63 párrafos largos sin mapear** (`geometry_skipped`) por texto duplicado o
  corrupto de pdf2docx; se dejan intactos y son deuda de una spec de duplicados. La cota
  3.477 del roadmap era superior; la aceptación vigente es 2.500–2.850 / ≤40.
- **Aprendizaje**: “línea corta” no discrimina (83 % de líneas en Tales); el hueco al margen
  derecho ≥ ancho de la palabra siguiente sí. `right_edge = p95(x1)` de la página, **no**
  `x0(next)` (es el margen izquierdo y daría 0 cortes). El mapeo tolerante con
  `squash_text` + edición ≤1 y ≥80 % recupera typos, pero exige primera y última palabra
  casadas; los párrafos con mucho ruido/cola fuera se saltan (63). Los cortes geométricos
  deben ser **barreras de fusión** del reflujo textual (`protected`), o el reflujo deshace
  parte del trabajo. La materialización importa: `created_paragraphs` cuenta los `w:p`
  realmente insertados, no los candidatos.
- **Depende de**: 06/07/08 para no mezclar títulos; 11 para `page_groups`.

### 13 — Validación de capítulos antes de publicar (completada)

- **Objetivo**: detectar antes de escribir el EPUB que faltan capítulos, que la numeración
  tiene saltos/duplicados, que hay stubs o que pdf2docx ignoró páginas; avisar siempre y
  bloquear con `--strict-chapters`.
- **Implementación**: `core/validate.py` (`ChapterIssue`, `ValidationReport`,
  `validate_chapters`) valida cobertura de outline con `squash_text` (umbral
  `missing >= max(1, ceil(0.03 * expected))`), numeración (≥20 capítulos y ≥80 % numerados;
  huecos de ≤5 error, mayores warning; duplicados; orden), títulos duplicados, stubs
  (<200 chars sin imagen/tabla), capítulos vacíos, entradas del nav sin `chapter_*.xhtml`,
  `ignored_pages` y el caso de 1 capítulo en un libro de ≥50 páginas. El pipeline valida tras
  `split_chapters` y antes de `build_epub`; `ConversionReport` gana `validation_errors`,
  `validation_warnings`, `missing_chapters`, `stub_chapters` y `chapter_number_gaps`. CLI:
  contadores + primeros títulos; `--strict-chapters` → `ChapterValidationError` exit 7;
  `--allow-ignored-pages` degrada páginas perdidas a warning. Web pasa los flags por
  `ConversionOptions` sin UI nueva.
- **Resultado (run-02)**: Divine **400 numerados (1–400), 0 missing/gaps/errores** y strict
  exit 0 (231 s strict; normal 236,6 s, 1.551 p); Harem 1 capítulo + warning y EPUB escrito;
  DUAL 801–850 contiguo con `Capítulo 826`; Myst/Isekai/Tales 0 errores (Myst 1 stub real).
  Corpus reconciliado: 8 diffs de Divine/Harem/DUAL explicados por 12/16, `long_paragraphs`
  sin subir, 55/56 sin duplicados (Sentouin exento; la 14 lo elimina), baseline 204.820 B
  sha `81a7a381…`,
  slow 0 diffs/0 invariantes. Reporte: `reports/spec-13/run-02.md`.
- **Aprendizaje**: validar **antes** de publicar convierte la corrupción silenciosa en un
  mensaje accionable. El umbral 3 % distingue faltar 1 capítulo (warning) de Divine 8 %
  (error); un hueco contiguo de ≤5 números es error y uno mayor warning. `ignored_pages` es
  error por defecto (contenido perdido) y el flag existe para corpus donde se acepta.
  Strict es opt-in para no romper conversiones. El troceo se separa: la validación deja los
  contadores que necesitará la spec 17.
- **Depende de**: 06/07/08 (detección) y 15 (corpus).

### 14 — Títulos repetidos por reinicio de sección (completada)

- **Objetivo**: que dos capítulos distintos nunca compartan título en el nav. En Sentouin
  la numeración de `PARTE N` reinicia cada bloque y el EPUB publicaba 35 entradas
  duplicadas (`Parte 1` ×6, `Reporte Provisional` ×3).
- **Implementación**: `disambiguate_titles` en `core/epub/split.py`, llamado desde
  `normalize_chapters` **solo en `book`** tras `_drop_empty_title_duplicates` y antes de
  `_renumber`: agrupa por `squash_text`, deja la primera aparición y sufija las siguientes
  ` (2)`, ` (3)`… sin tocar `in_toc=False` ni ` (n)` existentes; reemplaza el primer `<h1>`
  del `Chapter.html` por el título escapado. `Chapter.renamed_duplicate` y
  `ConversionReport.renamed_duplicates` + frase CLI. `validate._title_matches` ignora el
  sufijo ordinal al comparar con el outline. `KNOWN_ISSUES` del corpus queda vacío.
- **Resultado (run-02)**: Sentouin nav **53/spine 56**, **35 renombrados** (`PARTE 1
  (2..6)`… y `Reporte Provisional (2/3)`), **0 dups nav/h1**, h1==nav, **3.412 párrafos**,
  chars −0,016 %, 14 imágenes; validación 0 `duplicate_title`/`outline_mismatch` y solo 2
  stubs de p261. Paridad export/split 54/54; controles DUAL/Myst/Isekai/Tales/Harem
  idénticos (0 renombrados); corpus 5 diffs solo de Sentouin, baseline 204.958 B sha
  `91361067…`, slow 0 diffs/0 invariantes. Reporte: `reports/spec-14/run-02.md`.
- **Harem**: sigue con 1 capítulo por falta de cortes; el TOC en imagen de p5 no tiene
  páginas y el OCR (RapidOCR) no recupera títulos de capítulo (0/22 en Harem, 0 `PARTE` en
  Sentouin). **OCR descartado** con evidencia de `reports/spec-14/ocr-spike.md`; no se
  añade dependencia.
- **Aprendizaje**: el ordinal por duplicado es determinista y honesto (no inventa
  volúmenes); hay que actualizar también el `<h1>` o el nav y el cuerpo discrepan
  (`duplicate_h1`); la validación debe comparar el título sin el sufijo para no generar 35
  `outline_mismatch`; retirar la exención del corpus cuando el fallo se arregla. El +64 de
  párrafos de Sentouin (3.348→3.412) es de los reflujos 12/16, no de los títulos.
- **Depende de**: 13 (validación) y 15 (corpus).

### 15 — Corpus de regresión (completada)

- **Objetivo**: script/test lento con métricas por libro (capítulos, duplicados, TOC,
  párrafos, imágenes, tablas) para detectar regresiones entre specs. Los PDF no se
  versionan; el test puede saltarse si no están.
- **Implementación**: `core/metrics.py` (`EpubMetrics`/`PdfMetrics`/`BookMetrics`,
  `measure_epub`, `measure_pdf`, `to_dict` determinista y `diff_metrics`) y
  `core/corpus.py` (`measure_corpus` empareja por stem normalizado y devuelve
  books/missing/extra). CLI `pdf-to-epub corpus PDF_DIR --epub-dir DIR --json OUT
  [--baseline FILE]`; JSON con claves ordenadas, sin rutas ni timestamps; exit 1 solo por
  diff de baseline. Test lento `tests/test_corpus_regression.py` con marker `slow` y
  `PDF_TO_EPUB_CORPUS=1` (override `PDF_TO_EPUB_CORPUS_DIR`/`PDF_TO_EPUB_EPUB_DIR` y
  `PDF_TO_EPUB_BASELINE`); no escribe `reports/`.
- **Resultado (run-02)**: baseline local **56 pares / 0 missing / 11 extra**, 204.678 B y
  sha256 `7ed00378…`; `PDF_TO_EPUB_CORPUS=1 pytest -m slow` en verde con **0 diffs** y
  **0 invariantes**; CLI determinista byte a byte. La reconversión puntual del tester dejó
  verdes Imouto 02–06, Arco 2–6 y Arco 11. Sentouin queda exento **solo** de
  `duplicate_nav`/`duplicate_h1` (35, títulos-imagen `PARTE N`, spec 14); el baseline fija
  esa cuenta y el resto de invariantes sigue. Reporte: `reports/spec-15/run-02.md`.
- **Aprendizaje**: el corpus tenía **11 salidas obsoletas**; conviene reconvertir solo esas
  antes de fijar un baseline, no todas. Los invariantes estrictos (nav/spine, duplicados,
  portada, mobiliario) detectan regresiones de estructura, pero el baseline exacto es lo que
  congela las cifras conocidas: una exención acotada por libro y solo para la métrica
  justificada evita ocultar el resto. Reutilizar `measure_image_stats`/`classify_furniture`
  exige pasar la presencia en el PDF (hashes SHA-256 de las imágenes embebidas) o el arte
  claro real se confunde con un marco vacío; la portada (`cover*`) nunca cuenta como
  mobiliario. El stem normalizado debe quitar ` (1)`/`_1` y unificar espacios/guiones; los
  duplicados de EPUB del corpus van a `extra`, no se miden.
- **Depende de**: todas. Útil antes de tocar `split`/`headings` de nuevo.

### 16 — Anclaje por frontera para párrafos reordenados (completada)

- **Objetivo**: recuperar los párrafos que pdf2docx concatena en otro orden y que la spec 12
  deja sin cortar, sin tocar los 151 ya mapeados ni los controles.
- **Implementación**: `core/docx/geometry.py` mantiene el mapeo secuencial intacto y, solo
  cuando falla, recorre las fronteras de la regla B de la ventana N-1..N+1. Para cada
  frontera localiza las **últimas 6 palabras** de la línea `i` (squash, errata ≤1); una
  ocurrencia única corta tras ella, varias se desambiguan con las **primeras 6 de la línea
  `i+1`** (deben aparecer después) y, si sigue ambigua, se descarta **solo esa frontera**.
  Basta una frontera válida; se deduplican/ordenan, se exigen **≥2 palabras a cada lado**,
  no inicio/fin y texto concatenado idéntico. No reordena bloques. Contadores
  `fallback_used`/`fallback_recovered`/`fallback_skipped` en `GeometryReport`,
  `DocxCleanReport`, `ConversionReport` y frase CLI
  `N paragraphs recovered from reordered blocks` solo si >0.
- **Resultado (run-02)**: Tales 01 **2.561 → 3.015** párrafos, **35 → 16** largos, chars
  −0,16 %, nav 8; **38/63 recuperados** (+552 cortes), 25 skipped. `--no-geometry-reflow`
  **707** (fallback no se ejecuta) y `--no-reflow` **2.898/25**. Controles Myst/Isekai/My
  Daughter/Haburare/Trench **0 %**, 0 largos nuevos y `fallback_recovered=0` (Trench ejecuta
  33 y recupera 0). Replay **151/2.105 exactos** y squash idéntico (222.098 chars); paridad
  de capítulos 8/8; corpus baseline 204.820 B (`de2fc489…`), slow 0 diffs/0 invariantes.
  Matriz: 9 jobs en 149,7 s, CPU pico 50,5 %. Reporte: `reports/spec-16/run-02.md`.
- **Residual**: los 25 skipped tienen cortes localizados pero `_valid_cut_offsets` rechaza
  el párrafo entero porque algún segmento quedaría con <2 palabras (`segment_too_short`);
  un diagnóstico offline estima **21/25 recuperables** descartando solo la frontera culpable
  (cambio de alcance, no implementado). Revisión visual de los 38 recuperados pendiente.
- **Aprendizaje**: anclar **fronteras**, no cobertura de página: el gate del 80 % castigaba
  párrafos que cubren solo parte de la página (35 casos) y el no-solapamiento otros 11. El
  corte parcial es válido (basta 1 frontera); la desambiguación por la línea siguiente evita
  cortes falsos en frases repetidas y, si falla, solo se pierde esa frontera. El fallback no
  debe activarse en controles: con `fallback_recovered=0` el resultado es idéntico.
- **Depende de**: 12 (`protected`, regla B y ventana) y 11 (`page_groups`).

### 17 — Salida por partes para libros largos (completada)

- **Objetivo**: que un libro largo salga en EPUB independientes manejables (≤100 capítulos
  por defecto) sin fusionar EPUB ni refactorizar las etapas; cortar solo en inicio de
  capítulo y mantener juntos los que comparten página.
- **Implementación**: `core/chunk.py` (`ChunkRange`, `plan_chunks`, `slice_pdf`), split por
  defecto 100 en `ConversionOptions` (`--split-chapters`, `--no-split`),
  `pipeline.run_split` (1 rango = `run` normal; varios = slice + `run` con
  `output=base.partNN.epub`, `split_chapters=0`, título `— Parte N` y portada automática
  solo en la parte 1), `auto_cover` en el pipeline, campos `part_index/part_total/part_range`
  y resumen CLI por parte + agregado. `run_split` borra base y `partNN` viejos con
  `--force`; la web usa `run_split` (primera ruta + `N parts`/rutas en el detalle). El
  corpus agrega `partNN` con precedencia sobre la base (`merge_epub_metrics`).
- **Resultado (run-02)**: Divine **4 partes** (101/100/100/100 entradas, nav 401, 22.584
  párrafos, texto ±0,0 %, portada solo part01) y Myst **2** (100+1, nav 101, 0 missing, texto
  ±0,0 %, 1 warning stub `Datos`); controles y `--no-split` idénticos; 3 fixes verificados
  (validate exacto, corpus `.partNN` con puntos/corchetes, limpieza con `[`). Corpus
  56/0/15, Divine 401/Myst 101, baseline 204.972 B sha `67a5bbb6…`, slow 0 diffs/0
  invariantes. Reporte: `reports/spec-17/run-02.md`.
- **Aprendizaje**: el split por defecto es un **cambio de comportamiento**; `--no-split`
  debe seguir siendo idéntico al flujo anterior. Las partes son independientes (no hay EPUB
  fusionado): el coste es el mismo, el beneficio es memoria/reintento. Los capítulos que
  comparten página se agrupan y los starts de front matter (Sinopsis) no consumen el
  presupuesto de 100. La base vieja y los `partNN` obsoletos deben limpiarse con `--force`
  o fallar sin él; el corpus debe preferir `partNN` y reconocer nombres con puntos/corchetes.
  La web comparte `run_split` sin UI de selección.
- **Pendiente**: revisión visual de las fronteras entre partes y del EPUB `--no-split`;
  descarga de partes en la web resuelta en la spec 25.
- **Depende de**: 13 (validación por parte) y 15 (corpus).

### 18 — Tablas envoltorio 1×1 y 1×2 (completada)

- **Objetivo**: quitar las tablas de maquetación de pdf2docx (vacías, envoltorios 1×1 y
  marcos 1×2 en cualquier orden) sin perder texto, imágenes ni estilos y sin tocar las
  tablas de datos.
- **Implementación**: `core/docx/clean.py` elimina vacías de cualquier forma (sin texto,
  dibujo ni anidada con contenido), desarrolla 1×1 con imagen/dibujo/tabla anidada (una 1×1
  solo texto se conserva), aplana 1×2 cuando una celda está vacía (mueve la otra) o una
  tiene imagen/dibujo y la otra contenido (mueve **ambas** en orden), y elimina como
  mobiliario cualquier tabla sin texto/anidada con **todas** sus imágenes repetidas
  (`count_image_references >= 5`). Proceso recursivo con `--keep-tables` como no-op;
  `repaired_tables` cuenta cada tabla.
- **Resultado (run-03)**: Harem **160→0 tablas** (2.667 par, 264.894 chars, 22 imágenes,
  nav 1/3); `--keep-tables` deja **323** crudas (160 contenido + 163 logos). Isekai 525–630
  **72** tablas de datos, Assassin **255** (252 1×1 de texto + 3), Arco 2 **367→1** (la 27×3
  de datos), NGNL/Myst/Tales sin cambios. Corpus baseline 204.975 B sha `ddcb541b…`, slow
  0 diffs/0 invariantes. Reporte: `reports/spec-18/run-03.md`.
- **Aprendizaje**: borrar vacías primero es lo más seguro y barato; una 1×1 solo texto debe
  conservarse (Assassin 252 headers) y una 1×1 con imagen/estilo se desarrolla; en 1×2,
  vacía+contenido descarta solo la vacía, pero imagen+texto debe mover **ambas** (perder la
  imagen baja el conteo); el mobiliario no es solo 1×2: cualquier forma con todas las
  imágenes repetidas ≥5 se elimina (366 2×2 de Arco 2). `--keep-tables` da 323 en Harem, no
  160 (el 160 era el EPUB ya limpio). Los deltas de chars de Isekai/Assassin/Arco son del
  reflow 12/16, no de las tablas. Assassin headers 1×1 siguen como deuda de la 02.
- **Pendiente**: Arcos 3–6 completos, revisión visual de Harem/Assassin, 1×3 de Imouto.
- **Depende de**: 10 (word-grid y marco base).

### 19 — Headers repetidos en tablas 1×1 (completada)

- **Objetivo**: eliminar los headers de página que pdf2docx deja como tablas 1×1 de texto
  repetidas (Assassin: 252 `ASSASSIN`) sin tocar tablas de datos, notas únicas ni tablas con
  imágenes.
- **Implementación**: al final de `repair_false_tables` (`core/docx/clean.py`), tras las
  reglas 10/18, se agrupan las tablas **1×1 solo de texto** candidatas por *fingerprint*
  (minúsculas, sin acentos, dígitos → `#`, espacios normalizados): una fila × una columna, sin
  `w:drawing`/`w:pict`/`w:object`, sin tabla anidada, sin `gridSpan`/`vMerge`, con `tblStyle`
  vacío y ≤80 caracteres. Si un fingerprint aparece en **≥5** tablas 1×1 o en **≥50 %** de
  las candidatas (se exige el mayor) se eliminan todas las de ese grupo. El umbral se calcula
  sobre una única foto del documento para que quitar un header no rebaje el listón del
  siguiente. `--keep-tables` desactiva todo y `repaired_tables` suma cada eliminada.
- **Resultado (run-01)**: Assassin **255→3 tablas** (las 1×3 de datos), **3.495 párrafos**,
  **354.116 chars** (−2.016 = 252 × 8 del header), 14 imágenes, nav 21/spine 24; con
  `--keep-tables` quedan **256** crudas. Controles sin cambios: Harem 0, Isekai 525–630 72,
  Arco 2 1, NGNL 1, Myst 0, Tales 0. Corpus baseline 204.973 B sha `0fe77527…`, slow
  0 diffs; 407 tests + 1 skipped y ruff limpios.
- **Aprendizaje**: el header de Assassin está en el 9,14 % de la página y la banda del
  detector es del 8 %, así que el arreglo de raíz sería subir el margen a 9,5 %, pero eso
  cambia la detección en todo el corpus; la tabla 1×1 repetida es una firma local y segura.
  Normalizar los dígitos evita escapatorias con `Capítulo N`. Las 1×1 con imagen ya las
  desarrolla la spec 18, así que la regla nueva no las ve; las combinadas, con estilo o con
  tabla anidada quedan fuera por forma. Las 252 tablas `ASSASSIN` eran 252 párrafos y 2.016
  chars: quitarlas no altera nav, capítulos ni imágenes.
- **Pendiente**: revisión visual de Assassin; `Personajes principales…` es un falso positivo
  de pattern en la nota del autor (`chapter_0021`), no un capítulo perdido, y queda como deuda
  aparte de detección/validación.
- **Depende de**: 10 (forma de tabla) y 18 (orden y 1×1 solo texto).

### 20 — Etiquetas de sección sin falsos positivos

- **Objetivo**: que una frase que empieza por una etiqueta (`Personajes principales…`,
  `Personajes como si…`) no se convierta en capítulo, sin perder las etiquetas reales del
  corpus (World Project, Haburare, Arcos, Descent, DUAL…).
- **Implementación**: `core/pdf/chapters.py` clasifica la línea candidata con `_label_kind`:
  **etiqueta sola** (etiqueta, ordinal 1–3, fin de línea o separador `: | · – — .` +
  subtítulo) o **etiqueta-frase** (etiqueta + palabra sin separador). La bare se acepta con
  negrita, tamaño ≥1.10× el cuerpo, página con <120 chars de cuerpo o `prior_body == 0`; la
  frase solo si además es heading-like, empieza en el 20 % superior y tiene `prior_body < 50`.
  `_prior_body_chars` cuenta los chars de cuerpo (tamaño <1.2× cuerpo y fuera de bandas) por
  encima de la línea en la misma página y `_pattern_gate` lo recibe. El atajo por longitud ya
  no acepta por sí solo; outline, tipografía, TOC y `Capítulo N` no cambian.
- **Resultado (run-01)**: Assassin **outline 22→21, nav 21, 0 missing** (3 tablas, 3.495
  párrafos, 354.116 chars, 14 imágenes) y Tales 01 **nav 8→7** (281.979 chars, 3.015
  párrafos; la frase queda en el cuerpo de `Capítulo 4`). Etiquetas reales intactas: World
  Project nav 8 con `Personajes`/`Cortesía`, Haburare nav 9 (`Extra 1/2`, `Epílogo`), Arco 5
  nav 29 con `Extra: Kimberley` (tablas 450→2) y DUAL 50. Corpus baseline 204.910 B sha
  `58e74b66…`, slow 0 diffs.
- **Aprendizaje**: el problema es morfológico, no de posición: bajar el corte a `y ≤ 20 %`
  perdería `Sinopsis` de Descent/DUAL (24–27 %) y `Extra` de Arco 5 (33,5 %). `prior_body`
  distingue una etiqueta que abre la página de la primera línea de un párrafo enterrado en
  una nota, sin mapa de páginas. Poison (`extra por la cerveza…`, 47,8 %) queda fuera del top
  35 % y no se detecta. Clasificar la **primera línea del grupo** evita rechazar una etiqueta
  con el subtítulo en la línea siguiente.
- **Pendiente**: World Project `Personajes` sale vacío con `--strict-chapters`
  (`empty_chapter`) y `Cortesía` es stub (sin changes de detección); TOC anidado. `Epílogo`
  repetido de Imouto: descartado, es del PDF.
- **Depende de**: 07 (patrones y normalización) y 06 (tipografía).

### 21 — Personajes con su ilustración y stubs reales (completada)

- **Objetivo**: que `Personajes` de World Project no salga `empty_chapter` porque su
  ilustración full-page queda antes del heading, y que `Cortesía` (123 chars reales) deje de
  ser `stub`, sin tocar el arte de capítulos normales.
- **Implementación**: `headings.inject_missing_headings`/`_split_at_title` colocan el heading
  de una **etiqueta de sección** (`label_kind` compartido en `core/text.py` con
  `is_section_label`) antes de los párrafos-imagen que lo preceden dentro del mismo grupo de
  página (`w:sectPr`), con el prefijo antes del heading y el sufijo en el párrafo original; un
  `w:sectPr` en el párrafo del título cancela el movimiento. `validate.STUB_MAX_CHARS` pasa de
  200 a 100 (Cortesía deja de avisar; <100 sigue warning, vacío sigue error).
- **Resultado (run-01)**: World Project **`--strict-chapters` exit 0**, 0 errores/0
  warnings, nav 8; `Personajes` con 1 `<img>` (front matter 2→1, total **15 imágenes**),
  `Cortesía` sin stub; **2.533 párrafos y 308.282 chars exactos**. Haburare nav 9 y Arco 5
  nav 29 (`Extra: Kimberley`) intactos; Trench idéntico (el arte de capítulos normales no se
  reordena). Corpus baseline 204.904 B sha `2290ecce…`, slow 0 diffs; 422 tests + 1 skipped y
  ruff limpios.
- **Aprendizaje**: mover el arte solo para etiquetas evita cambiar el diseño imagen → título
  de las novels; el grupo de página debe ser el del párrafo encontrado (puede ser la página
  anterior del outline, tolerancia ±1). Extraer `label_kind`/`is_section_label` a `text.py`
  evita que `docx` importe `pdf.chapters` (y el ciclo potencial). Las imágenes de la misma
  página pasan al capítulo sin tocar `split_chapters`: el `empty_chapter` desaparece por
  contenido, no por exención. El umbral 100 no es una exención por título y sigue detectando
  cuerpos de una línea.
- **Pendiente**: TOC anidado sigue fuera de alcance; las tablas 1×3 pasan a la spec 22.
  `Epílogo` repetido de Imouto: **descartado**, viene así en el PDF (decisión del usuario,
  2026-12-13).
- **Depende de**: 13 (validación), 20 (etiquetas) y 07 (anclaje de headings).

### 22 — Tablas 1×3 de texto partido

- **Objetivo**: que una tabla 1 fila × 3 columnas que en realidad es una **frase partida**
  (Imouto 03 p101, `"He llegado────` + `"`) salga como párrafo, sin tocar las 1×3 de datos
  (perfiles de Assassin, menú de Kanojo con imagen) ni las de varias filas.
- **Implementación**: al final de `repair_false_tables`, tras las reglas 10/18 y antes de
  `_remove_repeated_headers`, `_split_sentence_1x3` exige 1×3 (sin tabla anidada, celdas
  combinadas ni `tblStyle`), ≥2 celdas no vacías y una **marca de continuación** (primera
  celda acaba en raya/guion, última es solo puntuación o una palabra partida en el borde) más
  un guard de valores cortos (≤2 palabras → datos); los visuales **no bloquean**: cada dibujo
  se copia a un párrafo propio después del texto. `_replace_table_with_runs` copia los runs
  (con `rPr`) a un único párrafo y elimina la tabla; `repaired_tables` suma 1 y
  `--keep-tables` sigue siendo no-op.
- **Aprendizaje**: el discriminador es positivo (exige marca) y ante la duda se conserva; una
  1×3 con tres celdas de texto ya la aplana la regla 10 (word-grid), así que el guard de
  valores cortos se mide con dos celdas llenas. Copiar los runs, no el texto plano, mantiene
  negritas/cursivas de la frase. La primera validación falló porque la regla rechazaba
  cualquier tabla con visual y la de Imouto 03 lleva un `w:drawing` decorativo en la celda
  central: los visuales se conservan como párrafos propios y el filtro de imágenes decide
  después si son mobiliario (nunca se borra arte aquí).
- **Resultado (run-02/03)**: Imouto 03 **0 tablas 1×3** y `He llegado────` como párrafo (chars
  261.161 idénticos, nav 5/spine 8 y 19 imágenes sin cambios; el A/B contra el pre-fix solo
  cambia la tabla y un párrafo). Assassin intacto (3 tablas, nav 21, 354.116 chars, 3.495
  párrafos); Kanojo sin tocar (PDF ausente). Corpus baseline 204.904 B sha `08ca2859…`, slow
  **0 diffs / 0 invariantes**; 430 tests + 1 skipped y ruff limpios.
- **Pendiente**: revisión visual del capítulo 3 de Imouto 03.
- **Depende de**: 10 (forma de tabla) y 18 (orden y helpers).

### 23 — Desempate de portada por página

- **Objetivo**: cuando dos imágenes de las páginas 1–3 puntúan casi igual como portada, que gane
  la **página más temprana** (la que el libro presenta primero) en vez de la ligeramente más
  uniforme; World Project debe usar p1 y dejar p2 como primera imagen del cuerpo.
- **Implementación**: `core/cover.py` añade `SCORE_TIE_TOLERANCE = 0.05` junto a los pesos.
  `select_candidate` puntúa los válidos, toma el máximo y considera empatados los que están a
  `<= 0.05` del máximo (sin redondear); entre ellos gana la página más temprana y, a igual
  página, `file_name` como antes. `is_cover_candidate`, los pesos, `--cover` y `_render_cover`
  no cambian.
- **Aprendizaje**: el score sigue siendo el orden principal; la tolerancia solo evita que una
  diferencia irrelevante (0,0014 en World Project) decida entre dos páginas equivalentes. Un
  desempate «página primero» cambiaría Haburare (p1 peor, brecha 0,078) y no está justificado.
  El intercambio portada/cuerpo no necesita código extra: la imagen elegida sale del cuerpo y
  la otra se queda en el front matter.
- **Resultado (run-01)**: A/B sobre los 18 libros con ≥2 candidatas: **solo World Project**
  cambia (p2→p1); Haburare sigue p2 y ninguna otra portada se mueve. World Project con
  `--force`: `cover.xhtml` → `img_0000` (p1), el cuerpo abre con `img_0001` (p2) antes de
  `Personajes`, **15 imágenes** (14 cuerpo + 1 portada) sin duplicados, nav 8/spine 11, 2.533
  párrafos / 308.282 chars, `--strict-chapters` exit 0. Haburare: portada p2 y todos los campos
  iguales al baseline. Corpus slow **0 diffs / 0 invariantes** (el cambio de portada no entra en
  las métricas: las 15 imágenes son las mismas y solo cambia la referencia de `cover.xhtml`).
  435 tests + 1 skipped y ruff limpios.
- **Pendiente**: nada de esta spec. La deuda de los DUAL sin portada y las 11 portadas 300×400
  pre-spec 09 se resolvió en la 24; los Arco 6/9/10 siguen sin portada por decisión del usuario.
- **Depende de**: 09 (selección por señales del PDF).

### 24 — Portada renderizada para imagen p1 de baja resolución

- **Objetivo**: que un libro cuya página 1 **sí tiene la portada** pero el asset embebido es de
  baja resolución (300×400, típico de los DUAL; Divine part01 300×439) salga con portada
  renderizando la p1, sin inventar portada en libros sin ilustración en p1–p3 (Arco 6/9/10).
- **Implementación**: `resolve_cover` pasa `pdf_images` a `_render_cover`; el render de la
  página 1 (150 dpi, `cover_render.png`) se activa con la portadilla tipográfica de siempre
  (`title_size >= 36`, `<= 700` chars) **o** con una imagen en p1 que ocupe la página
  (`area_ratio >= 0.8`), tenga aspecto válido y `short_side < MIN_SHORT_SIDE`, y página con
  `<= 700` chars. `MIN_SHORT_SIDE`, `is_cover_candidate`, la tolerancia de la 23, `--cover`,
  `allow_pdf_only=False` y el filtro de imágenes no cambian.
- **Aprendizaje**: renderizar la página 1 da una portada legible sin bajar `MIN_SHORT_SIDE`, que
  protege de banners y miniaturas en todo el corpus; exigir que la imagen esté en p1 y ocupe la
  página evita renderizar por una franja o una imagen de p2/p3. Es un fallback: solo se evalúa
  cuando no hay ninguna candidata válida.
- **Resultado (run-01/02)**: 13 reconversiones (12 DUAL + Divine) exit 0. Los 12 DUAL salen con
  `cover_render.png` (1240×1754, página 595×842 pt) y la miniatura 300×400 **se queda en el
  cuerpo** referenciada una vez (0 duplicados, huérfanas 1→0); Divine part01 con render
  1275×1650 y part02–04 sin portada; spine de Divine 406→407 y nav/chars/párrafos iguales.
  Controles: Arco 6 y Arco 10 sin portada, Trench con su render, World Project p1 y Haburare p2
  intactos. Corpus: 65 líneas de diff en 14 libros (12 DUAL, Divine y Arco 10), todas explicadas
  (portada nueva o reflujo de una salida vieja; 801–850 coincide exacto por la 17); baseline
  nuevo **204.930 B sha `1b92335e…`** y slow **0 diffs / 0 invariantes**; 441 tests + 1 skipped.
- **Pendiente**: revisión visual de las portadas renderizadas de los DUAL y Divine part01.
- **Depende de**: 09 (render de portadilla y señales) y 23 (selección vigente).

### 25 — Descarga por partes en la web

- **Objetivo**: que desde la web local se vean y descarguen **cada una de las partes**
  (`partNN`) de una conversión larga, y el EPUB único cuando no hay split, sin buscar rutas a
  mano (la spec 17 lo dejó como pendiente).
- **Implementación**: `web/jobs.py` añade `OutputFile(name, path, part_index, part_total,
  size_bytes)` y `Job.outputs`, rellenado en `_execute` con cada `report.output_epub` de
  `run_split` (una parte = 1 de 1; tamaño con `stat().st_size` si existe). `Job.public()`
  expone `outputs` con `name`, `part_index`, `part_total`, `size_bytes` y
  `download_url=/api/jobs/{id}/parts/{part_index}/download`; `output_name`/`output_path` siguen
  siendo la primera parte y `_format_reports` multiparte ya no lista rutas
  (`N parts, X capítulos, Y imágenes`). `web/routes.py` añade
  `GET /api/jobs/{job_id}/parts/{part_index}/download` → `FileResponse` con
  `application/epub+zip`; 404 con `_reject` si el job no existe, no está `done` o no hay esa
  parte. La UI (`app.js`/`app.css`) pinta `Descargar` + nombre + tamaño con una salida, y
  `N partes` + enlaces `Parte i/N · name · tamaño` en `<div class="parts">` con varias.
- **Aprendizaje**: `Job.outputs` es la **lista blanca** de archivos servibles; la ruta indexa
  por `part_index` (entero) y nunca por un nombre o ruta del request, así no hay path
  traversal. Se descarga una parte por petición (sin ZIP combinado): las partes son EPUB
  independientes y el navegador ya gestiona `attachment`. Si `outputs` no llega (job de
  servidor antiguo), la fila cae al texto `output_name`.
- **Resultado (run-01)**: `uv run pytest` 445 passed + 1 skipped; ruff limpio; 23 tests web.
  Prueba real por API con TestClient (21/21 checks): **Myst → 2 partes** (part01 839.784 B,
  part02 8.303 B), descarga de cada una 200 con `application/epub+zip`, attachment, nombre
  `…part01/02.epub`, bytes = disco y ZIP con `mimetype`; **Haburare → 1 salida** descargable;
  404 con motivo para job desconocido, en curso, parte inexistente y 3 variantes de traversal
  (un `secreto.epub` en `output_dir` no se sirve); `app.js` usa `download_url` y cae a
  `output_name` sin `outputs`. `detail` multiparte = `2 parts, 102 capítulos, 1 imagen`.
- **Pendiente**: revisión en navegador real de los enlaces (el usuario).
- **Depende de**: 17 (salida por partes y `run_split`).

### 26 — Troceo con margen y capítulos detectados en partes cortas

- **Objetivo**: (1) que el troceo automático solo se active en libros de verdad largos: un
  libro de 101–130 capítulos (Myst 101, Descent 102, Isekai 107/112) debe salir en un solo
  EPUB; (2) que una parte de `run_split` conserve como capítulos (con `<h1>` y nav) los
  capítulos que el detector encuentra en su porción aunque sean <3 (Descent C001–100/C101–200
  dejaban C99/C100/C200 como `<strong>` fuera del nav).
- **Implementación**: `core/chunk.py` añade `SPLIT_MARGIN = 30`: el rango único se decide con
  `sum(budget) <= max_chapters + SPLIT_MARGIN` (manteniendo `max_pages`); el bucle greedy no
  cambia (partes ≤ `max_chapters`) y `max_chapters <= 0` sigue desactivando el troceo.
  `ConversionOptions.part_of_split` (interno, sin CLI/web) se marca en
  `run_split(part_options)`; en `run` con `split_mode="auto"`, `minimum = 1 if
  options.part_of_split else 3`. Además, la limpieza con `--force` de los `base.partNN.epub`
  (y `.tmp`) obsoletos se mueve **antes** del early return `len(chunks) <= 1` (y se quita el
  bloque duplicado de la rama multiparte), para que volver a un solo EPUB deje solo el plano
  (sección C, tras el fallo de run-01); sin `--force` no se borra nada. Nada más de la
  detección cambia.
- **Aprendizaje**: el margen va en la decisión de partir, no en el tamaño de parte: se
  mantiene 100 por parte (Divine sigue en 4) y se tolera hasta 130 antes de partir; aplica
  también a `--split-chapters N`. En una parte el corte ya salió del mismo detector y el
  slice empieza en capítulo, así que aceptar ≥1 es seguro y no toca `auto` fuera de partes ni
  `--no-split`. No se force `split_mode="book"` en las partes (cambiaría
  `resolve_split_mode`/normalización) ni se amplía `_CHAPTER_RE` con `C99 -`.
- **Resultado (run-02)**: reconvertidos con `--force` y sin restos de `partNN`: **Descent
  C001–100 / C101–200 / C201–244** en un solo EPUB cada uno, con `C99`/`C100` y `C200` como
  `<h1>` y en el nav (nav 102/101/45, 0 duplicados, títulos completos); **Myst** (101),
  **Isekai 525–630** (107, 72 tablas) e **Isekai 631–741** (112) en un solo EPUB; **Divine**
  reconvertido como control: 4 partes de 100 idénticas al baseline. Prueba de parte corta:
  Descent C201 con `--split-chapters 2` → 23 partes y la última (1 capítulo) con `<h1>`/nav.
  Corpus: 27 libros / 69 campos, **0 invariantes**, todo explicado (reflujo y libros que pasan
  a único; Divine sin diffs); baseline nuevo **204.842 B sha `c6685fc1…`**, slow **0 diffs /
  0 invariantes**; 455 tests + 1 skipped y ruff limpios.
- **Pendiente**: nada.
- **Depende de**: 17 (troceo y `run_split`) y 03/07 (detección de capítulos).

### 27 — App de escritorio Flet para macOS (Apple Silicon)

- **Objetivo**: app nativa `.app`/`.dmg` para macOS arm64 que reutiliza `core.pipeline.run_split`
  sin servidor, para uso personal.
- **Implementación**: `apps/epub_chan/` (proyecto Flet 1.2.0, `requires-python >=3.12,<3.14` → 3.13,
  `[tool.flet]` con `product="PDF a EPUB"`, `org="dev.pdf2epub"`, `dev_packages` →
  `pdf-to-epub = "../.."`, `[tool.flet.macos] target_arch="arm64"`, `[tool.uv.sources]` local
  para desarrollo). `src/app_logic.py` (sin Flet): `UiSettings`, `build_options` (`force=True`,
  `output_epub = out/stem.epub`), `job_outputs`, `job_summary`, `format_elapsed`, `parse_int`.
  `src/main.py`: UI de una página (elegir PDFs múltiples con FilePicker CUSTOM `pdf`, carpeta de
  salida `~/Documents/PDF-to-EPUB` cambiable, opciones modo/split/calidad/portada/estricto,
  cola secuencial en `asyncio.to_thread(run_split, progress=…)` con `call_soon_threadsafe` para
  la UI, «Mostrar en Finder» con `open -R`, errores por fila). `make_dmg.sh` con `hdiutil`;
  `README.md`; `tests/test_app_logic.py`; `pythonpath` de pytest con `apps/epub_chan/src`; ruff
  excluye `.venv`/`build` de la app.
- **Aprendizaje**: `uvx flet` no trae `flet_cli`; se usa el `flet` del venv de `apps/epub_chan`
  (`flet-cli` en dev deps). `flet build` pide Flutter 3.50.4 (el del sistema con fvm era 3.47.7)
  y sin TTY hay que pasar `--yes` para que lo descargue. `--arch arm64` deja los módulos Python
  nativos solo `arm64`, pero el runner Flutter queda universal (`x86_64 arm64`); la app es
  arm64-only por sus `.so`. Flet 1.x usa `ft.run(main)`, servicios con métodos async
  (`await FilePicker.pick_files/get_directory_path`) y `ft.Button`/`FilledButton` (no
  `ElevatedButton`). `ft.FilePickerFileType.CUSTOM` + `allowed_extensions=["pdf"]`.
- **Resultado**: build exit 0 en 2 min (`.app` 456 MB, `Python.framework` 3.13, 91 paquetes
  embebidos con `pdf_to_epub`, `pymupdf`, `pdf2docx`, `python-docx`, `ebooklib`, `flet`;
  `main.pyc`/`app_logic.pyc` en `…/Resources/app/`; firma ad-hoc). DMG 237 MB. Arranque de humo
  del binario 8 s sin errores. `uv run pytest` 461 passed + 1 skipped; ruff limpio. Prueba
  visual/conversión en la UI: pendiente del usuario.
- **Pendiente**: prueba manual del usuario en su Mac; Android (spec futura), firma Developer
  ID/notarización, cancelar conversión, persistencia de ajustes y opciones avanzadas.
- **Corrección (2026-12-25)**: faltaba `convert_btn.on_click = convert` en `main.py` (Convertir
  no hacía nada); añadido y `.app`/`.dmg` recompilados. `tests` no cubría el cableado de botones:
  conviene una prueba de integración de la UI en el futuro. Corrección 2: `cv2` fallaba al
  importar en el bundle (*missing configuration file: config.py*) porque Flet compila los
  paquetes a `.pyc`; se añadió `[tool.flet.compile] packages = false` +
  `--no-compile-packages` y se verificó `cv2/config.py` dentro del `.app`.
- **Depende de**: 17/26 (troceo y `run_split`).

### 30 — Carpeta apps/epub_chan e icono a mayor escala

- **Objetivo**: nombre de carpeta = producto y icono que llene el tile del Dock.
- **Implementación**: `apps/flet` → `apps/epub_chan` (`.venv`/`build` se regeneran);
  `pyproject.toml` raíz (`extend-exclude`, `pythonpath`), docs, README, `make_dmg.sh` y TODO
  con la ruta nueva; `icon.svg` con el arte escalado ×1,27 (bbox 888×965+68+38 sobre 1024) y
  `icon.png` regenerado; `icon_background = "#ffffff"` explícito.
- **Aprendizaje**: Flet añade su propio margen de tile al icono; el arte debe llenar ~90 % del
  lienzo. El renombrado no cambia `dev_packages = { "pdf-to-epub" = "../.." }`.
- **Resultado**: `uv run flet run` arranca; 461 tests + 1 skipped y ruff limpios. Release
  `.app`/`.dmg` no regenerado (se hará cuando el usuario lo pida).
- **Pendiente**: prueba visual del icono en el próximo release; funcionalidad futura de
  arrastrar y soltar libros (drag & drop).

### 29 — Fijar PyMuPDF < 2 en CLI y app

- **Objetivo**: evitar PyMuPDF 2.x en la app (arrastraba `onnxruntime`, `pymupdf-layout`,
  `pymupdf4llm`, `networkx` sin usarlos) y alinear app y CLI en 1.28.2.
- **Implementación**: `pymupdf>=1.26.7,<2` en `pyproject.toml` raíz y `apps/epub_chan/pyproject.toml`;
  `uv lock` en ambos; rebuild de la app con `--no-compile-packages`.
- **Aprendizaje**: `uv sync` en raíz sin `--extra web` desinstala fastapi/uvicorn (tests web
  fallan); hay que usar `uv sync --extra web`. El límite `<2` en la app es necesario porque
  Flet resuelve las dependencias por su cuenta al empaquetar.
- **Resultado**: `.app` 304 MB (antes 456), `.dmg` 142 MB (antes 227); `pymupdf 1.28.2` en
  bundle y venv; `cv2/config.py` sigue presente; 461 tests + 1 skipped, ruff limpio; app
  relanzada para prueba del usuario.
- **Pendiente**: confirmar conversión real desde la UI tras el cambio de versión.

### 28 — Marca EPUB-chan e icono de libro mágico

- **Objetivo**: renombrar la app a **EPUB-chan** e icono propio de libro mágico B/N.
- **Implementación**: `apps/epub_chan/pyproject.toml` `name = "epub-chan"`, `product = "EPUB-chan"`;
  `main.py` ventana/cabecera `EPUB-chan`; `src/assets/icon.svg` (libro abierto + 3 destellos,
  sin fondo) y `icon.png` 1024×1024 RGBA con `rsvg-convert`; `make_dmg.sh` y docs con el
  nombre nuevo.
- **Aprendizaje**: Flet toma el icono de `src/assets/icon.png` (el `icon.svg` de la plantilla
  solo era fuente); `rsvg-convert -w 1024 -h 1024` genera el PNG exacto. FVM tenía dos
  versiones (3.47.7 global y 3.50.1 sin usar); se eliminó la 3.50.1 con `fvm remove` y se
  mantiene 3.47.7 para el otro proyecto del usuario; Flet usa su propia copia 3.50.4 en
  `~/flutter/3.50.4`.
- **Resultado**: `build/macos/EPUB-chan.app` + `EPUB-chan.dmg` con `AppIcon.icns` propio;
  arranque de humo OK; 461 tests + 1 skipped y ruff limpios.
- **Pendiente**: prueba visual del usuario con el icono y nombre nuevos.

## Problemas residuales por libro (estado tras 30)

| Libro | Estado | Pendiente |
|---|---|---|
| Myst | un solo EPUB (nav 101, spec 26), sin duplicados; `Capítulo 55: Sociedad Cielo y Tierra` | Nada; usar como control |
| My Daughter | 19/18; índice partido en párrafos, sin blob | Nada; L2 de relatos fuera de alcance |
| My quiet blacksmith | 10/9, sin duplicados | Nada; portada/TOC según 09 |
| Tres Cuerpos | 7/6 (front matter + Elenco, 3 partes, Autor, Notas) | Nada: TOC plano revisado y aceptado por el usuario (2026-12-13) |
| Volumen World Project | nav 8; portada = p1 (`img_0000`, arte con título) y el cuerpo abre con p2; `Personajes` con su ilustración (15 imágenes en total), `Cortesía` 123 chars sin stub; `--strict-chapters` exit 0 | Nada; revisión visual de la portada |
| Incubus | 48/47, TOC completo, sin duplicados | Numeración corrupta del PDF; no tocar |
| Descent C001–100 / C101–200 / C201–244 | un solo EPUB cada uno (nav 102/101/45, spine 105/104/48; C99/C100/C200 con `<h1>` y nav, spec 26); títulos `C1 -` | Nada |
| Divine | **4 partes** (nav 401, 101/100/100/100); validación 400/0 missing/0 gaps; texto ±0,0 %; part01 con portada renderizada (p1) | Revisión visual de fronteras entre partes |
| Trench Crusade | 43/43; sin duplicados ni fragmentos del siguiente | Portada renderizada de p1 (09); la ilustración de p9 sigue en el cuerpo; `Capitán Yüzba ş i` cosmético |
| Isekai Nonbiri 414–741 | 5/2/2/3 imágenes; 525–630 y 631–741 en un solo EPUB desde la 26 (nav 107 y 112; 72 tablas en 525–630), 414–473/474–524 nav 62/53; 0 marcos; 72 tablas de datos intactas en 525–630 | Nada: 414–473 revisado; cadenas repetidas y duplicados son del PDF (2026-12-13) |
| No Game No Life | NGNL01 17 imágenes, spine 7/7 (nav 7); NGNL08 14 imágenes, 7/6 (todas reales); outline agrupado resuelto | Nada: TOC plano revisado y aceptado por el usuario (2026-12-13) |
| Tales of Harem 01 | **nav 7** (8 antes de la 20); **3.015 párrafos / 16 largos**, 281.979 chars; la frase `Personajes como si…` queda en `Capítulo 4`; 38/63 reordenados recuperados | 25 skipped `segment_too_short`: aceptado sin cambio (específico del PDF, no impide lectura, 2026-12-13); revisión visual con textos ancla |
| Tales of Harem 03 | Portada p1 1270×1800; **16 imágenes** (15/15 full-page recuperadas); spine 9/8 (front matter implícito con la ilustración de p4) | Nada |
| Harem Bandit | 1 capítulo (sin cortes); 22 imágenes (0 franjas); **0 tablas** (160→0; `--keep-tables` 323 crudas) | OCR/TOC-imagen descartado con evidencia (spec 14) |
| Imouto 03 | `Capítulo 3: Tierra Santa` (p101): la 1×3 de la frase partida sale como párrafo (spec 22); `Epílogo` doble es del PDF | Nada; revisión visual del párrafo |
| Sentouin | 54/53; `Volumen 01` fuera del nav; **0 duplicados** (35 títulos con ordinal ` (2)`…` (6)` desde la 14) | Revisión visual de los 35 títulos/h1 |
| Assassin | outline/nav **21**, 0 missing; VIII/XIII recuperados; **3 tablas** (252 headers `ASSASSIN` eliminados, 354.116 chars) | Revisión visual |
| Haburare / Poison | 10/9 y 15/14, sin duplicados | Control; Poison: subentradas planas (L2) |
| Isekai 001–064 | 65/64 | Control; no tocar |
| DUAL 1–100 … 751–800, 851–900 | 101/100 o 51/50; portada renderizada de p1 (spec 24) y miniatura 300×400 en el cuerpo | Nada |
| DUAL 801–850 | 51/50; 812–850 recuperados; `Capítulo 826` sin dos puntos; portada renderizada de p1 (spine 53) | Nada: TOC plano revisado y aceptado por el usuario (2026-12-13) |

### Revisión visual del usuario (2026-12-13)

- **A (TOC anidado)**: cerrada. Tres Cuerpos, NGNL y DUAL 801–850 revisados y correctos.
- **B (16 párrafos largos de Tales 01)**: aceptada sin cambio. El text layer del PDF agrupa
  bloques (al seleccionar un párrafo se selecciona un bloque amplio, no la línea inline), así
  que los 16 largos son esperables y no impiden la lectura.
- **C (tabla 1×3 de Imouto 03, p101)**: confirmada como fallo de formato; debe salir como
  texto → **spec 22**.
- **D (Isekai 414–473)**: cerrada. Las cadenas repetidas pertenecen a párrafos distintos, el
  párrafo de p241 y los duplicados de p297 son correctos. Deuda nueva y menor: en p67 no hay
  corte de párrafo tras un cierre `」`, así que varios diálogos quedan en un solo párrafo
  (candidato a spec futura, no bloquea).
- **F**: Harem, Assassin, Sentouin, Divine y Tales revisados correctos. World Project correcto
  salvo el orden portada/arte, ya resuelto por la spec 23 (portada = p1, cuerpo abre con p2).

## Entorno multiagente (sesión nueva)

- Arranque automático:
  ```bash
  cd /Users/jhonnyc/Dev/projects/tools-novel/pdf-to-epub
  sdd-bootstrap   # crea/reutiliza main, coder y tests con su agente
  sdd-status      # rol, tab, terminal, contexto y estado
  ```
  No uses `shift+tab`: `sdd-launch` crea la sesión con `sdd-planner`/`sdd-coder`/
  `sdd-tester` y abre la TUI en ella. Si una tab existe pero está en otro `cwd`,
  `sdd-bootstrap` avisa y crea un slot nuevo (`main-2`); no la reutilices a ciegas.
- En `main`: pide el **preflight SDD** (`AGENTS.md`, `TODO.md`, `docs/arquitectura.md`,
  `reports/index.md`, último `reports/spec-NN/run-MM.md`; `git status` y
  `git log --oneline -5`; baseline de tests/lint al tester; siguiente spec `proposed`).
- El planner despacha `coder`/`tests` con `hc send` y recoge con `hc wait`/`hc read`.
  `coder` y `tests` reportan a `main` (estado + ruta + resumen ≤15 líneas + `Contexto: NN%`),
  pasando su `$HC_TERMINAL_ID` en la tarea.
- Contexto y relevo: 55 % aviso, 65 % rotación, 75 % crítico. Al 65 %, el worker escribe
  `reports/handoffs/<spec>-<rol>-NN.md` y reporta `ROTAR`; el planner ejecuta
  `sdd-rotate <rol>`. Si el planner llega al umbral, escribe
  `reports/handoffs/planner-NN.md` y rota a `main-2`; la vieja queda dormida como
  `main-old`. La tab vieja se cierra al cerrar la spec.
- Cierre: **un commit por spec**, con asunto + cuerpo breve (qué cambió, por qué y qué se
  verificó); spec + código + tests + docs + TODO + changelog en el mismo commit.
- Detalle del método en la skill global `sdd-multiagent`
  (`references/hc-launcher.md`, `references/context-rotation.md`,
  `references/session-bootstrap.md`).
- Guía de uso paso a paso (fuera del repo):
  `/Users/jhonnyc/Dev/docs/guia-multiagente.md`.

## Cómo retomar en una sesión nueva

1. Lee `AGENTS.md`, `docs/arquitectura.md`, este `TODO.md` y el último
   `reports/spec-NN/run-MM.md` si existe.
2. Comprueba `git status` y `git log --oneline -5`.
3. Ejecuta `uv run pytest -q` y `uv run ruff check .`.
4. Elige la siguiente spec; redáctala en `specs/0.3.0/NN-...md` con `status: proposed` y
   espera aprobación antes de tocar código.
5. Implementa, prueba con los PDF de `data/pdfs/test-books/`, actualiza docs/spec/changelog
   y haz **un solo commit**.
6. Regenerar una salida de prueba:
   ```bash
   uv run pdf-to-epub convert "data/pdfs/test-books/<libro>.pdf" \
     -o "output/<libro>.epub" --force
   ```
   Para el lote completo, usa 3 subagentes en paralelo (máximo 3 `pdf2docx`
   concurrentes), uno por lote de 5–8 libros; si la CPU sostenida pasa de ~85–90 % o hay
   presión de memoria, baja a 2.
