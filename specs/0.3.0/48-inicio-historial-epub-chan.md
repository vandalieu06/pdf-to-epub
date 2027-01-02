---
code: "48"
title: "Pantallas Inicio e Historial de EPUB-chan con componentes M3"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2027-01-02
tags: [spec, sdd]
affected_files:
  - apps/epub_chan/src/main.py
  - apps/epub_chan/src/ui/shell.py
  - apps/epub_chan/src/ui/pages/__init__.py
  - apps/epub_chan/src/ui/pages/home.py
  - apps/epub_chan/src/ui/pages/history.py
  - apps/epub_chan/src/ui/components/queue_row.py
  - apps/epub_chan/src/ui/components/__init__.py
  - apps/epub_chan/src/app_logic.py
  - tests/test_app_logic.py
  - tests/test_theme_tokens.py
  - apps/epub_chan/README.md
  - docs/arquitectura.md
  - docs/uso.md
  - docs/features.md
  - specs/0.3.0/00-changelog.md
---

# 48 — Pantallas Inicio e Historial de EPUB-chan con componentes M3

## Purpose

Migrar las pantallas de escritorio **Inicio** (vacío y cola en curso) e **Historial** al
sistema de diseño de la spec 47 y a los frames desktop del canvas Doop `GCUIVhqfxd`,
repartiendo la UI en `ui/shell.py` y `ui/pages/` y dejando `main.py` como bootstrap y
controlador de estado. Se conserva toda la lógica de conversión, cola, paralelismo,
cancelación, «Sin partes» e historial.

## Context

- La spec 47 dejó tokens, tema y componentes base en `ui/components/`, pero `main.py`
  sigue construyendo la UI antigua (cabecera `EPUB-chan`, botones `ft.Button`, tarjetas
  propias y `ConversionRow`/`JobRow` con colores sueltos), con el `NavigationRail` nativo
  de dos destinos.
- En la captura de la spec 47 el rail nativo no ocupa todo el alto: queda dentro de
  `page.padding = 20` + `SafeArea`, mostrando `background` alrededor y
  `surface-container-low` solo en el bloque interior; tampoco tiene icono de marca.
- Frames de referencia (página **Desktop** de `GCUIVhqfxd`):
  - `Inicio — vacío`: `PageHeader` «Inicio», `HomeActions` (Elegir PDFs tonal, Cambiar
    carpeta outlined, Convertir filled deshabilitado, Cancelar outlined deshabilitado,
    Opciones text a la derecha), `OptionsPanel` abierto, `OutputFolderBar`, y
    `SectionCard` «Cola de conversión» con contador `0/0`, acción «Limpiar completados»
    deshabilitada y `EmptyState`.
  - `Inicio — cola en curso`: `HomeActions` estado busy (Opciones colapsado/deshabilitado,
    Cancelar activo), sin `OptionsPanel`, `SectionCard` con contador `X/N` y filas
    `QueueRow` (píldoras por tono, checkbox «Sin partes», carpeta, chevron, detalle de
    error desplegado; sin barras de progreso).
  - `Historial`: `PageHeader` «Historial», `SectionCard` «Historial de conversiones» con
    contador de entradas y acción «Vaciar historial», filas `QueueRow` en tono `done` con
    fecha, detalle con salidas en mono y aviso «El historial se guarda solo en este Mac.».
- **«Pendiente de confirmar» no aplica en escritorio**: no existe frame desktop ni flujo
  de confirmación en la app; al elegir PDFs las filas nacen «En cola» y Convertir se
  habilita. No se añade un paso nuevo.
- Comportamiento actual a conservar: `pick_files`, `choose_dir`, `convert` (procesos
  `spawn`, `asyncio.Semaphore`, progreso por `Pipe`), `request_cancel`,
  `clear_completed`, `with_single_epub`, contador `queue_progress`, historial con
  `asyncio.Lock` + `save_history` atómico, diálogo de confirmación de «Vaciar historial»,
  apertura de carpeta con `open <carpeta>`, ventana 980×780 centrada.

## Proposed change

### 1. Shell y estructura (`ui/shell.py`, `main.py`)

- `ui/shell.py` (`AppShell`): compone `page` sin padding (`page.padding = 0`), un `Row`
  `expand=True`, `spacing=0`, `CrossAxisAlignment.STRETCH` con el `navigation_rail` de la
  spec 47 (ancho 88, alto completo, fondo `surface-container-low` y borde derecho
  `outline-variant`) y el contenedor de la vista activa (`expand=True`, fondo
  `background`, padding 28/36/30 como los frames). El rail llega de borde a borde sin
  dejar `background` alrededor.
- En esta spec el rail muestra icono de marca + destinos **Inicio** e **Historial**
  (Ajustes se añade con su vista en la spec 49). `AppShell.select(index)` actualiza
  `selected_index`, reconstruye el rail con el indicador activo y alterna la visibilidad
  de las vistas (sin router ni ventana aparte).
- `main.py` conserva el estado compartido, el multiproceso y los callbacks; crea
  `HomePage` e `HistoryPage`, los conecta con `AppShell` y llama a `page.add(...)`.
  Deja de declarar controles y layouts propios.

### 2. Filas de cola/historial (`ui/components/queue_row.py`)

- Se migran `ConversionRow` y `JobRow` desde `main.py` sobre `QueueRowView`/`queue_row`
  de la spec 47, conservando su API usada por la lógica (`outcome`, `status_text`,
  `detail`, `outputs`, `expanded`, `single_epub`, `set_status`, `set_detail`,
  `add_output`, `set_expanded`, `toggle_expanded`, `container`, `single_cb`).
- Tonos: `queued`/`cancelled` → `pending`; `running` →
  `running` (`ProgressRing` en la píldora); `done` → `done`; `error` → `error` (fila
  auto-desplegada y detalle en `error`). Sin barras de progreso. Textos de estado
  alineados con Doop: `En cola`, `Procesando`, `Procesado`, `Error`, `Cancelado`.
- El botón de carpeta (`secondary-container`, circular) abre la carpeta de salida
  (callback existente `reveal_folder`) y es visible cuando hay salidas. El checkbox
  «Sin partes» solo aparece en filas de cola y se deshabilita al arrancar/terminar el
  lote como hoy.
- Las salidas del detalle usan `output_row` (check `success` + nombre en JetBrains Mono);
  la fecha del historial va como línea secundaria de la fila (`date`), el resumen como
  detalle y, si hay varias salidas, cabecera «Salidas · N» en mayúsculas 11/600.

### 3. Inicio (`ui/pages/home.py`)

- `HomePage` construye y expone los controles y métodos de estado que usa `main.py`:
  - `PageHeader("Inicio")`; `HomeActions` a 22 px; `OptionsPanel` colapsable a 16 px;
    `OutputFolderBar` a 16 px (ruta en mono, elipsis y tooltip); `SectionCard` «Cola de
    conversión» con contador `queue_progress` y botón text «Limpiar completados».
  - `OptionsPanel`: mismos campos, defaults y anchos mínimos que hoy — modo de capítulos
    (`auto`/`book`/`webnovel`, `Automático (recomendado)` por defecto), capítulos por
    parte (`100`, `0 = sin trocear`), calidad (`85`), checkboxes «Portada automática»
    (marcado) y «Estricto de capítulos», y selector «Conversiones en paralelo»
    (`Automático (N)` con `auto_parallel_jobs()`, 1 secuencial, 2, 3).
  - `set_options_expanded`, auto-colapso y restauración durante la conversión,
    habilitación/deshabilitación de botones y checkbox por fila (estado busy de
    `HomeActions`) igual que hoy.
  - Cola vacía: `EmptyState` con icono de la app, título «Aún no hay PDFs en la cola» y
    texto «Elige uno o varios PDF y ajusta las opciones antes de convertir. Tus archivos
    no salen de este Mac.». Con filas, las `JobRow` en una columna con separación 8.
  - Se conserva `DEFAULT_OUTPUT_DIR = ~/Documents/PDF-to-EPUB` (el frame de Doop muestra
    una ruta de ejemplo distinta; no se cambia la carpeta por defecto para no romper el
    comportamiento actual).
- El contador se refresca al añadir PDFs, terminar/fallar/cancelar filas y limpiar
  completados; las filas nuevas nacen con «Sin partes» desmarcado.

### 4. Historial (`ui/pages/history.py`)

- `HistoryPage`: `PageHeader("Historial")`, `SectionCard` «Historial de conversiones» con
  `count = len(history_entries)`, acción text «Vaciar historial» (deshabilitada sin
  entradas) y columna de `ConversionRow` en tono `done` (más reciente primero).
- Cada fila: nombre del PDF, fecha formateada, píldora `Procesado`, carpeta visible si hay
  salidas, chevron y detalle desplegable con resumen y salidas en mono. Las filas nacen
  colapsadas; abrir el chevron muestra el detalle. Se mantiene el botón de carpeta que
  abre la carpeta de salida y el diálogo de confirmación de «Vaciar historial» (botones
  M3: Cancelar text, Vaciar filled).
- Pie de la tarjeta con icono de información y «El historial se guarda solo en este Mac.».
- Vacío: `EmptyState` con título «Aún no hay conversiones» y texto «Cuando conviertas un
  PDF aparecerá aquí. El historial se guarda solo en este Mac.».
- `format_history_date` en `app_logic.py` pasa a formato legible: `Hoy · HH:MM`,
  `Ayer · HH:MM` y, para fechas anteriores, `D MMM · HH:MM` (mes corto en español);
  si el ISO es inválido devuelve el texto original. Se conserva el formato ISO en
  `history.json`.

### 5. Sin cambios de lógica

- No se tocan `conversion_worker.py`, `core/`, `web/` ni el formato de `history.json`.
  Las firmas de `app_logic` usadas por el worker (`UiSettings`, `build_options`,
  `with_single_epub`, `build_job_payload`) no cambian.

## Technical decision

- **Pages como clases Flet**: `HomePage`/`HistoryPage` encapsulan controles y métodos de
  estado; `main.py` mantiene la orquestación async/procesos y los callbacks de negocio.
  Así la UI queda testeable/legible sin mover la lógica de conversión.
- **Rail compuesto edge-to-edge**: se usa el `navigation_rail` de la spec 47 dentro del
  `Row` con `STRETCH` y `page.padding = 0`, corrigiendo el fondo parcial del rail nativo
  visto en la spec 47. El contenedor principal aplica el padding interno del frame.
- **Reutilizar `QueueRowView`**: `ConversionRow`/`JobRow` actualizan píldora, spinner,
  chevron y detalle mediante `set_tone`/`set_expanded`, sin duplicar estilos ni usar
  barras de progreso.
- **`format_history_date` relativo** en `app_logic.py` (puro, testeable) manteniendo el
  ISO intacto en disco; `Hoy`/`Ayer` se calculan con la fecha local actual.
- **Fuera de alcance**: Ajustes y selector de tema (spec 49), extracción de la app a otro
  repo (se hará tras 48/49), cambios de pipeline/CLI/web y rediseño mobile.

## Affected files

- `apps/epub_chan/src/main.py` — bootstrap/controlador, usa `AppShell`, `HomePage`,
  `HistoryPage`, `ConversionRow` migrada.
- `apps/epub_chan/src/ui/shell.py`, `ui/pages/__init__.py`, `ui/pages/home.py`,
  `ui/pages/history.py` (nuevos).
- `apps/epub_chan/src/ui/components/queue_row.py` (+ `__init__.py`) — `ConversionRow`,
  `JobRow`, salidas y helpers de detalle.
- `apps/epub_chan/src/app_logic.py` — `format_history_date` relativo.
- `tests/test_app_logic.py`, `tests/test_theme_tokens.py`.
- `apps/epub_chan/README.md`, `docs/arquitectura.md`, `docs/uso.md`,
  `docs/features.md`, `specs/0.3.0/00-changelog.md`.

## Tests

Unitarios:

1. `format_history_date`: mismo día → `Hoy · HH:MM`; día anterior → `Ayer · HH:MM`;
   fechas antiguas → `D MMM · HH:MM` (p. ej. `28 dic · 18:40`); ISO inválido → texto
   original; se conserva `history.json` con el ISO original.
2. Smoke con Flet (`pytest.importorskip("flet")`): construir `HomePage`, `HistoryPage`,
   `AppShell` con `LIGHT`/`DARK`; el shell pone `page.padding = 0` y el rail ocupa el
   alto completo (contenedor del rail sin margen exterior); añadir una fila `JobRow` y
   recorrer tonos `queued`→`running`→`done`/`error`/`cancelled`; `HistoryPage.render`
   con 0 y 2 entradas; `set_options_expanded` y contador `0/0` → `1/1`.
3. Regresión de lógica: `with_single_epub`, `queue_progress`, historial atómico y worker
   sin cambios; tests existentes verdes.

Manual con la app (`cd apps/epub_chan && uv run flet run`):

1. Inicio vacío: cabecera «Inicio», botones en jerarquía M3, opciones abiertas, barra de
   carpeta mono, tarjeta con contador `0/0`, EmptyState y «Limpiar completados»
   deshabilitado. Rail con icono de marca, Inicio/Historial y fondo a alto completo.
2. Elegir 3 PDFs (uno con «Sin partes»): opciones se colapsan al convertir, Cancelar se
   activa, Opciones se deshabilita; filas con tonos y spinner en «Procesando»; al terminar
   se restauran opciones y botones; errores se auto-despliegan en color `error`; carpeta
   abre el directorio de salida.
3. Cancelar pendientes, limpiar completados y contador `XX/XX` funcionan igual.
4. Historial: filas con fecha legible, píldora `Procesado`, detalle con salidas en mono,
   pie «El historial se guarda solo en este Mac.», vaciar con confirmación y EmptyState
   al quedar vacío; sobrevive reinicio.
5. Modo oscuro y claro se leen correctamente en ambos frames; sin hex fuera de tokens.

## Acceptance criteria

- Inicio e Historial se componen con los componentes de `ui/components/` y el layout de
  los frames Doop; `main.py` queda como bootstrap/controlador y la UI vive en
  `ui/shell.py` y `ui/pages/`.
- El rail lateral ocupa el alto completo de la ventana, con fondo
  `surface-container-low` y borde derecho `outline-variant`; la zona de contenido usa
  `background` con padding 28/36/30.
- No hay barras de progreso; los estados usan píldoras por tono con spinner solo en
  `Procesando`.
- Se conservan intactos: `run_split`, cola, paralelismo, cancelar, limpiar completados,
  checkbox «Sin partes», carpeta de salida, historial JSON atómico, contador `XX/XX`,
  diálogo de vaciado y apertura de carpeta.
- «Pendiente de confirmar» no se implementa (no existe en escritorio).
- `uv run pytest -q` y `uv run ruff check .` limpios; docs, README y changelog
  actualizados; commit único de la spec.
