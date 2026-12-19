---
code: "25"
title: "Descarga por partes en la web"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-19
tags: [spec, sdd]
affected_files:
  - src/pdf_to_epub/web/jobs.py
  - src/pdf_to_epub/web/routes.py
  - src/pdf_to_epub/web/static/app.js
  - src/pdf_to_epub/web/static/app.css
  - tests/web/test_jobs.py
  - tests/web/test_routes.py
  - docs/uso.md
  - docs/features.md
  - docs/arquitectura.md
  - specs/0.3.0/00-changelog.md
  - TODO.md
---

# 25 — Descarga por partes en la web

## Purpose

Que desde la web local se puedan ver y descargar **cada una de las partes** (`partNN`) de una
conversión larga, y el EPUB único cuando no hay split, sin depender de buscar rutas a mano.

## Context

- Desde la spec 17 el pipeline trocea por defecto a 100 capítulos y genera
  `base.partNN.epub` independientes (`run_split`). La web ya usa `run_split` y guarda todas
  las partes en `output_dir`.
- Hoy `Job` solo conserva `output_path`/`output_name` de la **primera** parte; `detail` escribe
  las rutas absolutas unidas por ` · ` y la UI solo muestra `output_name` como texto. **No hay
  ninguna ruta HTTP de descarga**.
- El usuario confirmó que la web debe poder corregir esto (spec 17 lo dejó como pendiente y
  la spec 25 es la única feature viva).

## Proposed change

### `web/jobs.py`

1. Nuevo dataclass `OutputFile(name: str, path: str, part_index: int, part_total: int,
   size_bytes: int | None)`.
2. `Job.outputs: list[OutputFile]` (por defecto vacía). Se rellena en `_execute` con cada
   `report` de `run_split` que tenga `output_epub` (en el orden de los reports, con
   `part_index`, `part_total` y tamaño `stat().st_size` si el archivo existe).
   Un trabajo de una parte deja **un** elemento (`part_total=1`).
3. `Job.public()` añade `"outputs": [{"name", "part_index", "part_total", "size_bytes",
   "download_url"}]`, con `download_url = f"/api/jobs/{job.id}/parts/{part_index}/download"`.
   `output_name` y `output_path` siguen existiendo (primera parte) para compatibilidad.
4. `_format_reports`: en multiparte el `detail` deja de listar las rutas absolutas
   (`N parts, X capítulos, Y imágenes`); la parte única queda igual que hoy.

### `web/routes.py`

5. Nueva ruta `GET /api/jobs/{job_id}/parts/{part_index}/download`:
   - 404 si el job no existe, si no está `done` o si no hay un `OutputFile` con ese
     `part_index` (el 404 usa el mismo `_reject` que loguea el motivo).
   - Sirve el archivo registrado con `FileResponse(..., media_type="application/epub+zip",
     filename=output.name)` (Content-Disposition `attachment`).
   - La ruta **nunca** acepta una ruta del cliente: solo sirve `OutputFile.path` de la lista
     del job, así no hay path traversal.

### UI (`app.js` / `app.css`)

6. En la fila de un trabajo `done`, en vez del texto `output_name`:
   - **1 salida**: enlace `Descargar` + `output_name` + tamaño (`1,2 MB`).
   - **N salidas**: línea `N partes` y, debajo, un enlace por parte
     `Parte i/N · name · tamaño`, todos a su `download_url`.
   - Helper de tamaño (KB/MB, 1 decimal); `<div class="parts">` con estilos mínimos.
   - Si `outputs` no viene (job de servidor antiguo), se mantiene el texto `output_name`.

## Technical decision

- Se descarga una parte por petición (sin ZIP combinado): las partes son EPUB independientes y
  el navegador ya gestiona el attachment.
- `Job.outputs` guarda la **lista blanca** de archivos servibles; la ruta HTTP indexa por
  `part_index` y no por nombre, lo que evita cualquier construcción de rutas con datos del
  request.
- No se persiste nada entre reinicios del servidor (como el resto de empleos): si la pestaña
  recarga, los trabajos terminados en memoria siguen mostrando sus enlaces.

## Affected files

- `src/pdf_to_epub/web/jobs.py`, `routes.py`, `static/app.js`, `static/app.css`.
- `tests/web/test_jobs.py`, `tests/web/test_routes.py`.
- `docs/uso.md` (sección web), `docs/features.md`, `docs/arquitectura.md` (API).
- `specs/0.3.0/00-changelog.md` y `TODO.md`.

## Tests

Unitarios/integración (`tests/web/`):

1. `test_jobs`: `run_split` falso con 2 reports → `job.outputs` de 2 en orden y `public()`
   expone `outputs` con `download_url` y tamaños; job de una parte → 1 salida; job fallido →
   `outputs` vacío.
2. `test_routes`: descarga de la parte 1 y la 2 devuelve 200, bytes idénticos, `content-type`
   `application/epub+zip` y `content-disposition` con el nombre de la parte.
3. `test_routes`: job de una parte → descarga con `part_index=1` (200).
4. `test_routes`: job desconocido, `part_index` inexistente y job no terminado → 404.
5. `test_routes`: el `detail` multiparte no contiene rutas absolutas.
6. Regresión: cola, cancelar pendientes, clear y upload siguen verdes.

Verificación completa (tester, tras aprobación):

- `uv run pytest -q` y `uv run ruff check .`.
- Prueba real por la API (TestClient o servidor): conversión multiparte de un libro del
  corpus (p. ej. Myst → 2 partes o Divine → 4); `GET /api/jobs` lista `outputs`; descargar cada
  parte devuelve EPUB válidos, distintos y con su nombre `base.partNN.epub`.
- Una conversión de una parte (p. ej. Haburare o Assassin) devuelve un solo enlace.

## Acceptance criteria

| # | Criterio | Cómo se mide | Esperado |
|---|---|---|---|
| 1 | Job de una parte | `/api/jobs` + descarga | 1 `output` con URL; 200 y bytes idénticos al EPUB |
| 2 | Job multiparte | `/api/jobs` + descargas | N `outputs` con `Parte i/N`; cada descarga devuelve su `partNN` correcto |
| 3 | Errores | job/parte inexistente o en curso | 404 con motivo, sin servir ningún archivo |
| 4 | Seguridad | rutas servibles | solo `OutputFile.path` registrados; nada del request forma ruta |
| 5 | Sin rutas absolutas en la UI | `detail` multiparte | `N parts, capítulos, imágenes` |
| 6 | Regresión web y suite | `pytest -q`, `ruff check .` | Verde, sin nuevos skips |

## No ejecutados (al redactar esta spec)

- Conversiones, corpus y `pytest`: los hará el tester tras la aprobación.
- Prueba en navegador real (ver los enlaces y descargar): la hará el usuario.
- Fuera de alcance: descarga combinada en ZIP, borrado de partes desde la web, persistencia de
  trabajos entre reinicios y reconversión del resto de `output/` (tarea aparte).

## Cómo verificarlo a mano

Arranca la web local, convierte un libro largo (Divine o Myst) y en la fila terminada pulsa
cada `Parte i/N`: debe descargarse el `base.partNN.epub` correspondiente con su nombre.
