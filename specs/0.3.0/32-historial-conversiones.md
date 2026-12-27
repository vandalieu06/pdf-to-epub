---
code: "32"
title: "Historial persistente de conversiones y limpiar completados en EPUB-chan"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-27
tags: [spec, sdd]
affected_files:
  - apps/epub_chan/src/app_logic.py
  - apps/epub_chan/src/main.py
  - tests/test_app_logic.py
  - docs/uso.md
  - docs/features.md
  - docs/arquitectura.md
  - specs/0.3.0/00-changelog.md
  - TODO.md
---

# 32 — Historial persistente de conversiones y limpiar completados en EPUB-chan

## Purpose

1. Añadir una acción en la pantalla inicial para limpiar de la cola las conversiones
   terminadas (`Hecho`/`Error`) sin perder las completadas.
2. Añadir una pestaña «Historial» en un `ft.NavigationRail` (tabs Inicio / Historial) con las
   conversiones completadas, persistente en JSON entre reinicios, consultable aunque se hayan
   limpiado de la cola inicial.

Se implementa después de la spec 31.

## Context

- Tras convertir, las filas de `jobs_col` permanecen en pantalla y `queue` se vacía; no hay
  botón para retirar las completadas, ni forma de volver a consultar una conversión pasada.
- La app es de una sola ventana (`main(page)`): no hay navegación ni almacenamiento local.
- El usuario pidió: un botón/acción para limpiar el historial de completados y un «mini
  historial» en una página nueva, de modo que lo que se quite de la pantalla inicial siga
  consultándose ahí. Precisó que la navegación sea un **`NavigationRail` con tabs Home (lo
  actual) e Historial**, y que el historial use el JSON local de consultas.
- La web tiene «sin historial» por diseño; este cambio es solo para la app de escritorio
  EPUB-chan.

## Proposed change

### Lógica pura (`apps/epub_chan/src/app_logic.py`, sin Flet)

1. `HistoryEntry` (dataclass congelada): `pdf_name`, `pdf_path`, `outputs` (tupla de rutas),
   `completed_at` (ISO 8601 local), `summary` (cadena de `job_summary`).
   - `to_dict()` / `from_dict()` tolerantes a campos faltantes o tipos inesperados (entrada
     inválida se descarta, no rompe la carga).
2. `default_history_path() -> Path`: `~/Library/Application Support/EPUB-chan/history.json`
   (macOS; sin dependencias nuevas).
3. `load_history(path) -> list[HistoryEntry]`: archivo inexistente, vacío o JSON corrupto →
   lista vacía; conserva el orden guardado.
4. `save_history(path, entries) -> None`: crea la carpeta padre, escribe JSON determinista
   (`ensure_ascii=False`, indentado) de forma atómica (temporal + `os.replace`) y limita a
   las 200 entradas más recientes (las más antiguas se descartan). Los errores de escritura
   no se propagan a la UI.
5. `add_history_entry(entries, entry, limit=200) -> list[HistoryEntry]`: devuelve una lista
   nueva con la entrada al principio (más reciente primero) y el límite aplicado, para
   testear sin tocar disco.

### UI (`apps/epub_chan/src/main.py`)

6. `JobRow` guarda su estado terminal (`outcome`: `queued` / `running` / `done` / `error`).
7. Cabecera de la tarjeta «Cola de conversión»: `Row` con el título y el botón
   **«Limpiar completados»** (icono `DELETE_SWEEP`, deshabilitado si no hay filas terminales).
   Al pulsarlo se quitan de `jobs_col` (y de `state["queue"]`) las filas `Hecho` y `Error`,
   dejando intactas las pendientes/en curso; si no queda ninguna, se muestra la nota vacía.
   No borra archivos del disco ni entradas del historial.
8. Shell de la ventana con **`ft.NavigationRail`** fijo a la izquierda y dos destinos:
   - **Inicio** (`Icons.HOME`, por defecto): contenido actual del conversor (cabecera,
     botones, opciones, carpeta y cola).
   - **Historial** (`Icons.HISTORY`): cabecera «Historial de conversiones», botón
     **«Vaciar historial»** (con diálogo de confirmación; borra el JSON y la lista en
     memoria, no los EPUB del disco) y lista desplazable de conversiones, más reciente
     primero.
   - `NavigationRail.selected_index` (0/1) con `on_change` alterna `home_view`/`history_view`
     dentro de la misma ventana (visibilidad; sin abrir ventana nueva ni tocar el router), con
     etiquetas visibles (`NavigationRailLabelType.ALL`). La `SafeArea` envuelve el `Row` que
     contiene el rail y el contenedor de la vista activa.
   - Cada entrada del historial muestra: nombre del PDF, fecha/hora local legible
     (`YYYY-MM-DD HH:MM`), resumen, y cada EPUB generado con **«Mostrar en Finder»**.
   - Estado vacío: «Aún no hay conversiones.».
   - Cambiar de tab durante una conversión no la cancela; las filas se siguen actualizando al
     volver a Inicio.
9. Al terminar una conversión con éxito (`Hecho`), se añade una `HistoryEntry` al historial
   en memoria, se guarda en `history.json` y se refresca la vista de historial si está
   abierta. Los errores no se añaden al historial. Si el guardado falla, la conversión sigue
   marcándose `Hecho` (la entrada queda solo en memoria).
10. Al arrancar la app se carga el historial desde `history.json`; la vista lo refleja aunque
    se haya reiniciado.

### Herramienta de desarrollo (Flet MCP)

11. Usar `flet-mcp==1.2.0` vía `uvx` en la configuración de OpenCode
    (`~/Dev/opencode.jsonc`, fuera del repo), sin instalar nada en el proyecto:
    `uvx --from flet==1.2.0 --with flet-cli==1.2.0 --with flet-mcp==1.2.0 flet mcp`.
    El pin 1.2.0 alinea el índice de API del MCP con el `flet 1.2.0` de la app y no entra
    en las dependencias del proyecto ni en el `.app`.

## Technical decision

- **Persistencia en JSON local** en `Application Support` (ruta estándar de macOS), no en el
  repo ni junto a los EPUB: sobrevive reinicios sin tocar la carpeta de salida. JSON es
  suficiente para una lista pequeña y se puede inspeccionar/borrar a mano.
- **`ft.NavigationRail` con dos tabs y vistas conmutadas por `visible`** dentro de la misma
  `Page` (en lugar de abrir otra ventana, botón «Volver» o rutas Flutter): mantiene el estado
  de la cola y la conversión en curso, cumple el patrón de navegación lateral pedido y
  funciona igual en dev y en el `.app`, sin dependencias nuevas de producto.
- **Historial solo de éxitos**: es lo que el usuario quiere conservar al limpiar; los errores
  se quedan visibles en la cola hasta pulsar «Limpiar completados».
- **Desacoplar en `app_logic.py`**: carga/escritura/recorte se testean con `tmp_path` sin
  levantar Flet; `main.py` solo cablea eventos y widgets.
- Límite de 200 entradas para que el archivo no crezca sin control.

## Affected files

- `apps/epub_chan/src/app_logic.py` — `HistoryEntry`, `default_history_path`,
  `load_history`, `save_history`, `add_history_entry`.
- `apps/epub_chan/src/main.py` — estado `outcome` en `JobRow`, botón «Limpiar completados»,
  shell con `NavigationRail` (Inicio/Historial), vista Historial, carga/guardado del historial.
- `~/Dev/opencode.jsonc` (fuera del repo) — servidor MCP local `flet` vía `uvx`, pin 1.2.0.
- `tests/test_app_logic.py` — unitarios de historial.
- `docs/uso.md`, `docs/features.md`, `docs/arquitectura.md` — historial y limpieza.
- `specs/0.3.0/00-changelog.md`, `TODO.md`.

## Tests

Unitarios (`tests/test_app_logic.py`, sin Flet):

1. `HistoryEntry` round trip `to_dict`/`from_dict`; diccionarios incompletos o inválidos se
   rechazan sin excepción.
2. `load_history`: archivo inexistente → `[]`; JSON corrupto → `[]`; lista válida → entradas
   en el mismo orden.
3. `save_history`: crea directorios padre; guarda y recarga idéntico; escritura atómica (no
   deja temporales); archivo resultante es UTF-8 y conserva acentos.
4. `add_history_entry`: inserta al principio, no muta la lista original y recorta a `limit`.
5. `default_history_path` termina en `Library/Application Support/EPUB-chan/history.json`.

Verificación manual con `cd apps/epub_chan && uv run flet run`:

- Convertir 2 PDFs (uno multiparte), cambiar a la tab «Historial» del `NavigationRail`:
  aparecen con fecha, resumen y botones «Mostrar en Finder» operativos; volver a «Inicio»
  conserva la pantalla y la cola.
- «Limpiar completados» en la vista inicial: quita las filas terminadas y muestra la nota
  vacía; las pendientes/en curso se conservan; las completadas siguen en «Historial».
- Cerrar y reabrir la app: «Historial» conserva las entradas.
- «Vaciar historial» pide confirmación; al aceptar queda vacío y persiste vacío tras reiniciar;
  los EPUB del disco siguen ahí.
- `uv run pytest -q` y `uv run ruff check .` limpios.

## Acceptance criteria

| # | Criterio | Cómo se mide | Esperado |
|---|---|---|---|
| 1 | Limpiar completados | prueba manual + revisión | Botón retira filas `Hecho`/`Error` de la cola inicial; no borra archivos ni historial |
| 2 | Tabs en NavigationRail | prueba manual + revisión | Rail lateral con Inicio (lo actual) e Historial; `selected_index` alterna ambas vistas |
| 3 | Contenido por entrada | prueba manual | Nombre del PDF, fecha/hora, resumen y salidas con «Mostrar en Finder» funcional |
| 4 | Persistencia | cerrar/reabrir app | Las conversiones completadas siguen en el historial |
| 5 | Vaciar historial | confirmación + reinicio | Historial vacío y persiste vacío; EPUB intactos |
| 6 | Robustez | tests unitarios | JSON inexistente/corrupto no rompe; escritura atómica; tope 200 |
| 7 | Sin regresión | `pytest -q`, `ruff check .` y conversión manual | Verde y conversión intacta |
| 8 | Flet MCP disponible | `uvx --from flet==1.2.0 --with flet-cli==1.2.0 --with flet-mcp==1.2.0 flet mcp --help` y config de OpenCode | MCP `flet` 1.2.0 vía `uvx` registrado sin tocar dependencias del proyecto |

## Resultado (2026-12-27)

- `app_logic.py`: `HistoryEntry` (to_dict/from_dict tolerante), `default_history_path`,
  `load_history`, `save_history` (JSON UTF-8 atómico con temporal + `os.replace`, tope 200 y
  errores de E/S silenciosos), `add_history_entry` y `format_history_date`.
- `main.py`: `NavigationRail` con Inicio/Historial y vistas conmutadas por `visible`;
  `JobRow.outcome`; botón «Limpiar completados» (retira `Hecho`/`Error` sin tocar archivos ni
  historial); vista Historial con entradas (PDF, fecha, resumen, salidas + Finder), estado
  vacío y «Vaciar historial» con `AlertDialog` de confirmación; al completar se añade la
  entrada, se guarda y se refresca la vista; el historial se carga al arrancar.
- MCP: `flet-mcp` no se queda en el proyecto; `~/Dev/opencode.jsonc` usa
  `uvx --from flet==1.2.0 --with flet-cli==1.2.0 --with flet-mcp==1.2.0 flet mcp` y el
  servidor activo quedó resuelto desde `uvx` con las versiones 1.2.0.
- Verificado: `uv run pytest -o addopts="" -q` = **468 passed, 1 skipped** (7 tests nuevos de
  historial), `uv run ruff check .` limpio, `py_compile` OK, `main(FakePage)` construye la UI
  con Flet 1.2.0 y el `NavigationRail` alterna Inicio/Historial. `flet run` recargó el
  `main.py` nuevo sin errores; prueba manual visual de conversión/historial pendiente del
  usuario.

## Corrección posterior (2026-12-27)

- Centrar verticalmente los destinos Inicio/Historial del `NavigationRail`:
  `group_alignment=0.0` y `vertical_alignment=ft.CrossAxisAlignment.STRETCH` en el `Row`
  contenedor para que el rail ocupe toda la altura de la ventana. Sin cambios de lógica.
- Ancho del `NavigationRail` a `min_width=72` (estándar de Material, antes 88).
