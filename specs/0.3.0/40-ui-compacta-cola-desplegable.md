---
code: "40"
title: "UI compacta en EPUB-chan con filas desplegables de detalle"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-31
tags: [spec, sdd]
affected_files:
  - apps/epub_chan/src/main.py
  - docs/uso.md
  - docs/features.md
  - docs/arquitectura.md
  - specs/0.3.0/00-changelog.md
  - TODO.md
---

# 40 — UI compacta en EPUB-chan con filas desplegables de detalle

## Purpose

Simplificar la pantalla de Inicio de EPUB-chan para que se parezca al diseño
minimalista pedido: sin subtítulo, botón «Opciones» en la misma fila que los botones
principales, panel de opciones desplegable, fila de carpeta integrada y una fila por
conversión con icono + nombre + estado + botón de carpeta, ocultando el detalle de cada
conversión detrás de un desplegable (para no perder la información de capítulos,
imágenes, validación, tiempo y salidas).

## Context

- La UI actual (`apps/epub_chan/src/main.py`) muestra:
  - título + subtítulo `Convierte libros PDF a EPUB en local, sin servidor.`;
  - fila de botones (Elegir PDFs, Cambiar carpeta, Convertir, Cancelar) y, debajo,
    una tarjeta `options_card` con el botón «Opciones» y su cuerpo;
  - `folder_row` con icono y texto;
  - cola con `JobRow` de dos columnas: título + detalle + salida (3 líneas) y estado +
    botón `Mostrar en Finder` con texto;
  - historial con tarjetas propias de 3+ líneas, botón de texto por salida y resumen
    siempre visible.
- El mockup de referencia pide:
  1. eliminar el subtítulo;
  2. botón «Opciones» alineado a la derecha en la misma fila de botones, con su panel
     debajo (campos de la spec 33/34 en dos filas);
  3. fila de carpeta de salida como barra redondeada de ancho completo;
  4. cada fila de la cola en una sola línea: icono PDF en caja redondeada, nombre del
     PDF (elipsis), píldora de estado (`Hecho` verde, etc.) y botón circular con **solo
     icono de carpeta** («Mostrar en Finder»).
- La información que hoy se muestra en la fila (resumen `48 capítulos · 1 imagen · 2
  errores de validación · 35 s`, salida(s) y detalle de progreso/error) no debe
  perderse; la pregunta es dónde colocarla sin volver a llenar la fila.
- Flet 1.2.0 dispone de `ExpansionTile`, `ListTile`, `IconButton`, `Tooltip`,
  `PopupMenuButton`, `ProgressRing` y `Colors.with_opacity`. Se ha comprobado que
  `ExpansionTile` impone padding/fondo/divisor Material y un chevron propio que no encaja
  con la fila compacta del mock; una fila propia con `Container`/`Row`/`Column` y estado
  `expanded` da control total y se reutiliza igual en cola e historial.

## Proposed change

### Cabecera y controles (`apps/epub_chan/src/main.py`)

1. **Eliminar el subtítulo** y dejar solo `EPUB-chan` (`title`).
2. **Fila de botones**: `Elegir PDFs`, `Cambiar carpeta`, `Convertir`, `Cancelar` a la
   izquierda y `Opciones` a la derecha en la misma `Row` (con contenedor expandible entre
   ambos grupos para alinear a la derecha; `wrap` para ventanas estrechas). `Opciones`
   mantiene su chevron (`EXPAND_LESS`/`EXPAND_MORE`), se deshabilita durante el lote y
   colapsa/restaura como hoy (spec 33).
3. **Panel de opciones**: `options_body` dentro de un `Container` redondeado con borde
   sutil (`SURFACE_CONTAINER_LOW`/`HIGHEST`), debajo de la fila de botones y visible solo
   si está expandido; mismo contenido actual (modo, capítulos por parte, calidad, portada
   automática, estricto, conversiones en paralelo) en las dos filas del mock.
4. **Fila de carpeta**: `folder_row` como `Container` de ancho completo, redondeado y con
   borde/fondo sutil: icono de carpeta + `Carpeta de salida: {ruta}` en una línea con
   elipsis y tooltip de la ruta completa (la ruta sigue siendo seleccionable/copiable).

### Fila compacta desplegable (cola e historial)

5. Crear una fila visual reutilizable (clase/helper en `main.py` o
   `conversion_row.py`) con este estado colapsado, de una sola línea:
   `[icono documento en caja 36–40px] [nombre PDF expand + elipsis + tooltip]
   [píldora estado] [IconButton carpeta] [chevron]`
   - **Píldora de estado** (`Container` redondeado con texto): `En cola` (gris),
     `Procesando` (primario, con `ProgressRing` pequeño si cabe), `Hecho` (verde/
     terciario), `Error` (rojo), `Cancelado` (gris). Texto siempre visible (no solo
     color) y fondo con `Colors.with_opacity`.
   - **Botón carpeta**: `IconButton` circular con `Icons.FOLDER`, tooltip
     «Abrir carpeta de salida»; visible/habilitado solo cuando hay salidas. En colapsado
     abre **la carpeta de salida** (directorio donde están los EPUB, útil cuando hay
     varias partes); en el desplegable cada salida tiene su propio botón que selecciona
     ese archivo concreto en Finder (`open -R`).
   - **Chevron**: `IconButton` discreto (`EXPAND_MORE`/`EXPAND_LESS` o
     `KEYBOARD_ARROW_DOWN/UP`) con tooltip «Ver detalles»/«Ocultar detalles»; también se
     puede pulsar la fila (sin el botón carpeta) para alternar.
   - El nombre del PDF no se parte en varias líneas (`max_lines=1`,
     `TextOverflow.ELLIPSIS`).
6. **Panel desplegado** dentro de la misma tarjeta, separado por un `Divider` sutil y
   con padding compacto:
   - **Resumen**: el texto de resumen existente (`job_summary`/`entry.summary`: partes,
     capítulos, imágenes, errores/avisos de validación, tiempo). Para historial, añadir
     fecha/hora (`format_history_date`) en la primera línea del panel.
   - **Salidas**: una fila por EPUB con icono de check/folder + nombre seleccionable
     (`max_lines=1`/elipsis + tooltip) + `IconButton` de carpeta propio que hace
     `reveal_in_finder` (selecciona ese EPUB concreto), útil para multiparte.
   - **Estado de la conversión**:
     - `Procesando`: texto de `detail` en vivo (Preparando…, Convirtiendo PDF a DOCX…,
       parte N/M, etc.).
     - `Error`: mensaje de error completo en color `ERROR` (la fila se **auto-despliega**
       al fallar para que el motivo sea visible sin clic extra).
     - `En cola`: «Esperando turno…»; `Cancelado`: «Cancelado antes de empezar».
     - `Hecho`: resumen + salidas (sin detalle de progreso).
   - Estados por defecto: cola e historial nacen colapsados; si el usuario despliega una
     fila mientras corre, sigue abierta y se actualiza con el progreso y el resultado.
7. **Historial**: sustituir `build_history_card` por la misma fila compacta desplegable
   (estado `Hecho`, fecha/hora en el detalle, salidas con botón carpeta). Se mantiene
   `HistoryEntry`/`history.json` sin cambios de esquema (`summary`, `outputs`,
   `completed_at` ya bastan) y la inserción incremental de la spec 37.
8. **Comportamiento existente preservado**: Elegir PDFs, Cambiar carpeta, Convertir,
   Cancelar, contador `XX/XX`, Limpiar completados, Vaciar historial, auto-colapso de
   opciones al convertir, cola en procesos (spec 37), expandir filas no bloquea la UI
   (solo `page.update()` en el event loop) y estados de error/cancelado no rompen el
   lote.

### Detalle visual

9. Espaciados compactos coherentes con el mock (filas ~56–64 px colapsadas), bordes
   redondeados y fondos `SURFACE_CONTAINER_LOW`/`HIGHEST`; sin texto «Mostrar en Finder»
   (solo icono + tooltip); sin subtítulo; sin resumen visible en colapsado.
10. `reveal_in_finder` se mantiene igual (`open -R`); las rutas se pasan como `Path`.

## Technical decision

- **Fila propia con panel `visible` + chevron** en vez de `ft.ExpansionTile`: control
  exacto del mock (altura, padding, sin divisores/fondo Material extra), y el mismo
  componente sirve para cola e historial. Si se quiere animación, usar
  `animate_size`/`AnimatedSwitcher` en el panel sin cambiar la estructura.
- **Detalle bajo demanda**: el colapsado queda en una línea (icono, nombre, estado,
  carpeta, chevron) y el resumen/salidas/errores/progreso viven en el desplegable. Así
  no se pierde información frente a la UI actual (specs 31/32/36) pero desaparece la
  sobreinformación permanente.
- **Sin migración de historial**: `HistoryEntry.summary` ya contiene el resumen y
  `outputs`/`completed_at` las salidas y fecha; no hace falta cambiar `app_logic.py` ni
  el JSON para esta spec. (Si en el futuro se quieren píldoras separadas por métrica,
  sería otra spec con campos estructurados opcionales.)
- **Errores auto-desplegados** y carpeta con tooltip: mantiene la línea compacta sin
  esconder fallos accionables; el botón de carpeta es icono solo como pide el mock. El
  icono de carpeta en colapsado lleva al **directorio de salida**; los botones por salida
  del desplegable seleccionan el archivo exacto en Finder.
- **Fuera de alcance**: cambios en el pipeline/worker, nuevos ajustes de conversión,
  tema claro/oscuro nuevo, animaciones complejas, rediseño de la vista Historial más
  allá de reutilizar la fila compacta.

## Affected files

- `apps/epub_chan/src/main.py` — cabecera sin subtítulo, fila de botones con Opciones a
  la derecha, panel de opciones, carpeta redondeada, `JobRow`/fila compacta
  desplegable para cola e historial.
- `docs/uso.md`, `docs/features.md`, `docs/arquitectura.md`.
- `specs/0.3.0/00-changelog.md`, `TODO.md`.
- Sin cambios en `core/`, `conversion_worker.py`, `app_logic.py` ni tests de lógica
  (salvo que se extraiga un helper puro de presentación, que se testearía en
  `tests/test_app_logic.py`).

## Tests

Verificación manual con `cd apps/epub_chan && uv run flet run`:

1. Arranque: solo `EPUB-chan` (sin subtítulo); botones en una fila con `Opciones` a la
   derecha; panel de opciones cerrado/abierto con toggle y campos editables.
2. Añadir 2–3 PDFs: filas de una línea con icono, nombre (elipsis si es largo), estado
   `En cola`, sin botón de carpeta; el contador `0/N`.
3. Convertir con 2 en paralelo: píldora `Procesando` y spinner; desplegar una fila en
   curso muestra el detalle de progreso en vivo; al terminar pasa a `Hecho` con botón de
   carpeta; desplegar muestra resumen, fecha (en historial) y salida(s) con su botón de
   carpeta; plegar/desplegar no rompe el lote.
4. Error: fila `Error` auto-desplegada con el mensaje completo; `Limpiar completados`
   retira la fila; el historial no guarda el fallo.
5. Historial: misma fila compacta que la cola con estado `Hecho`, fecha/hora y salidas en
   el detalle; «Mostrar en Finder» funciona desde el icono; «Vaciar historial» sigue
   pidiendo confirmación.
6. Ventana estrecha (760 px): la fila de botones envuelve sin solaparse y la carpeta
   muestra elipsis; tooltip con la ruta completa.
7. `uv run pytest -q` y `uv run ruff check .` limpios.

## Acceptance criteria

| # | Criterio | Cómo se mide | Esperado |
|---|---|---|---|
| 1 | Cabecera y opciones como el mock | revisión visual | Sin subtítulo; `Opciones` a la derecha en la fila de botones; panel de opciones debajo con campos en dos filas |
| 2 | Fila compacta de una línea | revisión visual con 3+ PDFs | Icono + nombre (elipsis) + píldora estado + icono carpeta (+ chevron); sin resumen ni «Mostrar en Finder» de texto en colapsado |
| 3 | Detalle desplegable | clic/chevron en fila | Muestra resumen, progreso/error o fecha + salidas con botón carpeta; se pliega/despliega sin bloquear la UI |
| 4 | Estados | conversión real de 2 PDFs + un fallo | `En cola`/`Procesando`/`Hecho`/`Error`/`Cancelado` con texto+píldora; `Error` auto-desplegado; carpeta solo con salidas |
| 5 | Historial coherente | pestaña Historial | Reutiliza la fila compacta desplegable; conserva entradas, fecha y botones de carpeta; JSON sin cambios |
| 6 | Funcionalidad previa | pruebas specs 33/34/36/37 | Elegir/cambiar carpeta/convertir/cancelar/limpiar/vaciar/auto-colapso/contador funcionan igual |
| 7 | Sin regresión | `uv run pytest -q`, `uv run ruff check .` | Verde |

## Resultado (2026-12-31)

- `apps/epub_chan/src/main.py`:
  - Eliminado el subtítulo; `title` pasa directo a `home_view`.
  - `options_btn` = `FilledTonalButton` en la fila de botones (`actions_row` expandible +
    botón a la derecha); `options_panel` redondeado debajo con los mismos campos (segunda
    fila con `Container(expand=True)` para alinear «Conversiones en paralelo» a la derecha);
    `set_options_expanded` oculta/muestra `options_body` y `options_panel` y cambia el icono.
  - `folder_row` como `Container` redondeado; `output_text` con `expand`, `max_lines=1`,
    `ELLIPSIS` y tooltip actualizado al cambiar de carpeta.
  - Nueva clase `ConversionRow` (cola e historial): fila compacta con caja de icono, nombre
    con tooltip/elipsis, píldora de estado (`Colors.with_opacity` + `ProgressRing` si
    `running`), `IconButton` de carpeta (abre el **directorio** de salida vía
    `reveal_folder`) y chevron (`EXPAND_MORE`/`EXPAND_LESS`); detalle desplegable con
    `date_text`, `detail` y `outputs_col` (una fila por EPUB con `reveal_in_finder`).
    `set_status(..., "error")` auto-despliega y pinta el detalle en `ERROR`; `set_detail`
    actualiza el progreso/resumen; `add_output` añade filas y muestra el botón carpeta.
  - `JobRow` hereda de `ConversionRow`; `build_history_card` devuelve una `ConversionRow`
    con estado `Hecho`, fecha «Convertido: ...», resumen y salidas. El resto de manejadores
    (`request_cancel`, `clear_completed`, `render_history`, `prepend_history_card`) se
    mantienen sin cambios de contrato.
- Sin cambios en `app_logic.py`, `conversion_worker.py`, `core/`, `history.json` ni tests
  de lógica; smoke de instanciación de `ConversionRow` (progreso, despliegue, salida,
  error auto-desplegado) OK.
- `uv run pytest -q` (488 passed, 1 skipped) y `uv run ruff check .` limpios; `.app`/`.dmg`
  regenerados para validación visual del usuario (pendiente).
