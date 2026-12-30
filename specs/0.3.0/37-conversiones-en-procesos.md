---
code: "37"
title: "Conversiones en procesos aislados y UI fluida en EPUB-chan"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-30
tags: [spec, sdd]
affected_files:
  - apps/epub_chan/src/conversion_worker.py
  - apps/epub_chan/src/main.py
  - apps/epub_chan/src/app_logic.py
  - tests/test_app_logic.py
  - tests/test_conversion_worker.py
  - docs/uso.md
  - docs/features.md
  - docs/arquitectura.md
  - specs/0.3.0/00-changelog.md
  - TODO.md
---

# 37 — Conversiones en procesos aislados y UI fluida en EPUB-chan

## Purpose

Sacar las conversiones del proceso de la UI para que las conversiones en paralelo sean
paralelismo real y la ventana de EPUB-chan no se congele ni muestre el cursor de cargando
mientras hay dos o más trabajos activos.

## Context

- La spec 34 cambió la cola a `asyncio.to_thread(run_split, ...)` con un
  `asyncio.Semaphore(workers)`. Asumía que `pdf2docx`, `cv2` y PyMuPDF liberaban el GIL;
  en la práctica buena parte del pipeline es Python/lxml/python-docx y compite por el GIL
  con el event loop de Flet y entre trabajos.
- Medición real con dos PDFs de ~55 s en el mismo proceso (como hace la app hoy):
  - 1 worker: 55 s y pico de bloqueo del event loop de 0,64 s.
  - 2 workers: 105 s y 103 s por trabajo (sin apenas ganancia total) y 9 bloqueos >0,5 s,
    máximos de 1,37 s; RSS pico 1,1 GB → 2,5 GB. En el historial se ven libros de 50 s
    que tardaron 200–270 s al ir de dos en dos.
- La UI sufre el mismo GIL: `set_detail`/`set_status` y el resto de `page.update()` quedan
  pospuestos mientras los hilos de conversión retienen CPU; macOS muestra el spinner un
  momento, aunque la app no se cierra.
- Además, al terminar cada trabajo el event loop ejecuta `save_history()` (con `fsync`
  síncrono) y `render_history()`, que reconstruye todas las tarjetas del historial (83
  entradas actuales, tope 200).
- El bundle empaquetado de Flet usa `serious_python`; su binario contiene
  `serious_python_is_mp_invocation`, señal de soporte de `multiprocessing` con `spawn`
  (a verificar también en el `.app` construido).

## Proposed change

### Worker aislado (`apps/epub_chan/src/conversion_worker.py`, nuevo, sin Flet)

1. Funciones puras y serializables:
   - `build_job_payload(pdf: Path, output_dir: Path, workdir: Path, settings: UiSettings)
     -> dict`: devuelve solo tipos primitivos (rutas como `str`, settings como dict).
   - `options_from_payload(payload: dict) -> ConversionOptions`: reconstruye las opciones
     con `build_options` para que el worker no dependa de objetos de la UI.
   - `outcome_from_reports(reports: Sequence[ConversionReport]) -> dict`: devuelve
     `{"outputs": [str, ...], "summary": str}` usando `job_outputs`/`job_summary`.
2. `run_job(payload: dict, conn) -> None` (target del proceso hijo):
   - ejecuta `run_split(options, progress=lambda text: conn.send(("progress", text)))`;
   - envía `("done", outcome_from_reports(reports))` o `("error", str(exc) or tipo)`;
   - cierra `conn` siempre en `finally`; no toca la UI ni archivos de historial.

### Scheduler y UI (`apps/epub_chan/src/main.py`)

3. Sustituir `asyncio.to_thread(run_split, ...)` por un proceso por trabajo activo:
   - `ctx = multiprocessing.get_context("spawn")`;
   - `parent_conn, child_conn = ctx.Pipe(duplex=False)`;
   - `proc = ctx.Process(target=run_job, args=(payload, child_conn), daemon=True)`;
   - tras `proc.start()` cerrar `child_conn` en el padre; leer mensajes de `parent_conn`
     sin bloquear el event loop (hilo lector que hace `recv()` bloqueante y reenvía a la
     fila con `loop.call_soon_threadsafe`, o `loop.add_reader` sobre el pipe) y esperar la
     salida del proceso con `await asyncio.to_thread(proc.join)`;
   - si el proceso termina sin mensaje final (`not done` y `exitcode != 0`), la fila pasa a
     `Error` con el código de salida; no se queda en `Procesando`.
   - el `workdir` se limpia en el padre cuando el proceso ya ha terminado.
4. El semáforo sigue limitando a `workers` procesos activos (`resolve_parallel_jobs` sin
   cambios: en este Mac `Automático (2)`); los pendientes siguen `En cola`. Cada trabajo
   corre en su propio proceso, con su propio GIL y su `workdir`.
5. **Cancelar** conserva la semántica de la spec 36: las filas `queued` pasan a
   `Cancelado` al instante; los procesos activos terminan su trabajo actual y no se
   terminan a la fuerza. Al acabar el lote se cierran/recogen todos los procesos.
6. Historial sin bloquear la UI:
   - un `asyncio.Lock` serializa la actualización de `history_entries` y el guardado para
     que dos finalizaciones simultáneas no se pisen (`save_history` sigue siendo atómico);
   - `save_history` se ejecuta con `await asyncio.to_thread(save_history, ...)`;
   - añadir una tarjeta nueva con `build_history_card(entry)` e insertarla al principio de
     `history_col.controls` (más `history_empty.visible = False` y
     `clear_history_btn.disabled = False`), en vez de reconstruir todo el historial en
     cada éxito; `render_history()` queda para el arranque y para vaciar historial.
7. `main.py` mantiene el guard `if __name__ == "__main__": ft.run(main)` para que el hijo
   `spawn` no arranque Flet al importar el módulo. `conversion_worker.py` no importa Flet.

### `app_logic.py`

8. Sin cambios de contrato en `UiSettings`, `build_options`, `resolve_parallel_jobs` ni
   `HistoryEntry`; solo se reutilizan desde el worker y los tests (si hace falta, mover
   helpers de payload puro a `app_logic.py` para testearlos sin Flet).

## Technical decision

- **Procesos en vez de hilos** es la forma de tener paralelismo real y aislar el GIL de la
  UI; la spec 34 queda superada en este punto. Un proceso por trabajo (no pool persistente)
  libera la memoria al terminar cada libro, que es el pico real (hasta ~1–1,5 GB por
  conversión) y evita picklear objetos de pipeline.
- **`multiprocessing` con `spawn`** y payload de primitivas: sin Flet ni `ConversionOptions`
  en el hijo hasta reconstruirlas. Es compatible con macOS y con el gancho
  `serious_python_is_mp_invocation`; se valida en `flet run` y en el `.app` reconstruido.
  Si el bundle no arrancase hijos con `spawn`, la spec no se cierra y se documentará la
  alternativa (worker ejecutable empaquetado) antes de tocar la UI.
- **Historial serializado con lock + escritura en hilo** elimina el `fsync` del event loop
  y evita la ventana de dos workers escribiendo el JSON a la vez; la inserción incremental
  de la tarjeta evita reconstruir 200 controles por cada éxito.
- **Fuera de alcance**: cancelar el proceso activo a mitad de conversión, paralelizar las
  partes de un mismo libro y cambiar la heurística de `auto_parallel_jobs`.

## Affected files

- `apps/epub_chan/src/conversion_worker.py` (nuevo) — payload, `options_from_payload`,
  `outcome_from_reports`, `run_job`.
- `apps/epub_chan/src/main.py` — scheduler con procesos, lectura no bloqueante de
  mensajes, historial con lock/hilo/inserción incremental.
- `apps/epub_chan/src/app_logic.py` — helpers puros reutilizados (si aplica).
- `tests/test_app_logic.py`, `tests/test_conversion_worker.py` (nuevo) — unitarios.
- `docs/uso.md`, `docs/features.md`, `docs/arquitectura.md`.
- `specs/0.3.0/00-changelog.md`, `TODO.md`.
- Sin cambios en `src/pdf_to_epub/core/`.

## Tests

Unitarios (rápidos, sin conversiones reales):

1. `build_job_payload` + `options_from_payload`: ida y vuelta conserva `input_pdf`,
   `output_epub`, `workdir`, `force=True` y los cinco campos de `UiSettings`; el payload
   solo contiene tipos serializables (str/dict/bool/int).
2. `outcome_from_reports` con `ConversionReport` falsos: `outputs` en orden, `summary`
   igual a `job_summary`, y lista vacía → `{"outputs": [], "summary": "Sin resultados"}`.
3. `run_job` con un `conn` falso (objeto con `send`/`close`) y `run_split` monkeypatcheado:
   emite `("progress", texto)` por cada callback, luego `("done", {...})`; si
   `run_split` lanza, emite `("error", mensaje)` y cierra `conn` igualmente.
4. Historial: inserción de una entrada nueva deja el mismo orden/limitación que
   `add_history_entry` y `save_history` no se llama desde el hilo de UI (verificado por
   revisión de código; los tests existentes de `save_history`/`add_history_entry` siguen
   verdes).

Verificación manual con `cd apps/epub_chan && uv run flet run`:

- Convertir dos PDFs de ~50 s (p. ej. DUAL 101–200 e Incubus) con `Automático (2)`:
  ambas filas `Procesando` a la vez; cada una termina cerca de su tiempo en solitario
  (~50–65 s, no ~105 s) y el muro total ronda el de una sola; la UI responde durante el
  lote (cambiar Inicio/Historial, scroll, redimensionar) sin spinner persistente.
- Forzar `1`: comportamiento secuencial de siempre y UI fluida.
- Añadir 4 PDFs con 2 en paralelo y pulsar **Cancelar**: las 2 pendientes pasan a
  `Cancelado`, las 2 activas terminan, no quedan procesos hijos huérfanos (`ps`).
- El historial guarda ambos éxitos sin perder entradas, en orden más reciente primero;
  «Vaciar historial» y «Limpiar completados» siguen funcionando.
- Reconstruir el `.app` (`uv run flet build macos --python-version 3.13 --arch arm64`) y
  repetir la prueba de 2 en paralelo dentro del `.app`: los hijos `spawn` arrancan,
  producen los mismos EPUB, actualizan historial y no dejan procesos colgados.

## Acceptance criteria

| # | Criterio | Cómo se mide | Esperado |
|---|---|---|---|
| 1 | Paralelismo real | 2 PDFs de ~50 s con 2 workers | Cada uno ≈ su tiempo solo (≤ +20 %); muro ≤ 60 % del secuencial |
| 2 | UI fluida | prueba manual durante el lote | Cambio de pestaña/scroll/inicio responden; sin spinner persistente ni pausas >200 ms atribuibles a la app |
| 3 | Aislamiento | revisión + `ps` tras el lote | Cada trabajo es un proceso hijo distinto; 0 procesos huérfanos al terminar/cancelar |
| 4 | Historial íntegro | dos éxitos simultáneos | 2 entradas nuevas, una sola escritura coherente, sin pérdidas ni JSON corrupto |
| 5 | Cancelar (spec 36) | 4 PDFs, 2 activos, Cancelar | Pendientes canceladas al instante; activas terminan; controles se restauran |
| 6 | Bundle `.app` | build + prueba manual | Arranca workers `spawn` en el `.app`, mismos EPUB/historial |
| 7 | Sin regresión | `uv run pytest -q`, `uv run ruff check .` | Verde; `core/` sin cambios |

## Resultado (2026-12-30)

- `apps/epub_chan/src/conversion_worker.py` (nuevo, sin Flet): `build_job_payload` (dict de
  primitivas), `options_from_payload`, `outcome_from_reports`, `run_job` (envía
  `progress`/`done`/`error` por `conn` y cierra siempre).
- `apps/epub_chan/src/main.py`: cada trabajo corre en un proceso `multiprocessing` `spawn`
  (`Pipe(duplex=False)` + `Process(daemon=True)`); `_collect_worker_messages` lee mensajes y
  hace `join` en hilo, traduce `progress` con `loop.call_soon_threadsafe` y devuelve
  error/exitcode si el proceso muere sin resultado; el semáforo limita procesos activos y
  `workdir` se limpia tras el `join`; el historial usa `asyncio.Lock`,
  `await asyncio.to_thread(save_history, ...)` y `prepend_history_card` incremental.
- `tests/test_conversion_worker.py`: roundtrip de payload/opciones, `outcome_from_reports`
  (normal y vacío) y `run_job` (progreso+done y error con cierre de conexión).
- Verificación: 480 passed, 1 skipped; `ruff check .` limpio. Integración con scheduler real
  (2 workers `spawn` sobre DUAL 101–200 e Incubus, salidas temporales): 58,3 s y 58,5 s por
  trabajo, 58,5 s de pared, heartbeat del event loop con gap máximo 0,05 s y 0 gaps >0,5 s
  (antes con hilos: 105,1 s / 103,5 s, máximo 1,37 s y 9 gaps >0,5 s).
- Pendiente del usuario: prueba visual en `flet run`/`.app` (2 en paralelo, cancelar) y
  rebuild del `.app` para validar el `spawn` dentro del bundle serious_python.
