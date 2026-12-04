---
code: "01"
title: "Web local de conversión por lotes"
project: "pdf-to-epub"
status: in-progress
version: "0.3.0"
date: 2026-12-04
tags: [spec, sdd]
affected_files:
  - src/pdf_to_epub/web/__init__.py
  - src/pdf_to_epub/web/app.py
  - src/pdf_to_epub/web/jobs.py
  - src/pdf_to_epub/web/routes.py
  - src/pdf_to_epub/web/static/index.html
  - src/pdf_to_epub/web/static/app.css
  - src/pdf_to_epub/web/static/app.js
  - pyproject.toml
  - tests/web/test_routes.py
  - tests/web/test_jobs.py
  - tests/test_architecture.py
  - docs/arquitectura.md
  - docs/uso.md
  - docs/features.md
  - specs/0.3.0/00-changelog.md
---

# 01. Web local de conversión por lotes

## Purpose

Añadir una web local mínima para subir varios PDFs, convertirlos a EPUB y ver en qué
carpeta quedan, sin pasar por la CLI. La web no vende nada ni compite con la CLI: es una
segunda forma de lanzar el mismo pipeline, pensada para uso personal.

El resultado debe sentirse como una herramienta, no como una landing: cabecera compacta,
zona de subida a ancho completo, ruta de salida visible, ajustes en una fila y tabla de
estados. El diseño aprobado es A · Tankōbon compacto.

## Context

`core.pipeline.run()` ya es una API limpia y síncrona:

- recibe `ConversionOptions`,
- escribe el EPUB de forma atómica,
- crea el directorio de salida si falta,
- no imprime nada y reporta el progreso por callback.

Por eso la web solo necesita envolverlo: guardar el archivo, encolarlo, ejecutarlo en un
hilo y actualizar el estado. No hace falta tocar el pipeline.

Decisiones de alcance tomadas con el usuario:

- uso personal, sin autenticación;
- sin barra de progreso, solo estados;
- sin botón de descarga: la ruta de salida se muestra y se edita;
- sin historial persistente;
- lote de varios archivos;
- una sola dirección de diseño, A · Tankōbon compacto, con la estructura de C;
- la B y las demás direcciones de la fase de prototipado quedan descartadas.

Los prototipos están en `prototypes/web-demos/`:

- `dir-1-tankobon.html` es la referencia visual aprobada;
- `screens/dir-1-tankobon-desktop.png` y `-mobile.png` son las capturas;
- `directions.md` y `polish-log.md` documentan las decisiones.

Los prototipos no se empaquetan ni se sirven en producción. La implementación porta su
HTML, CSS y JS a `src/pdf_to_epub/web/static/`.

## Proposed change (antes → después)

- **Antes:** solo existe `pdf-to-epub convert` en la CLI.
- **Después:** existe `pdf-to-epub-web`, una página local con la estructura de A y una API
  mínima para encolar conversiones.

### 1. Empaquetado

En `pyproject.toml`:

```toml
[project.optional-dependencies]
web = [
    "fastapi>=0.115,<0.116",
    "uvicorn[standard]>=0.30",
    "python-multipart>=0.0.9",
]

[project.scripts]
pdf-to-epub-web = "pdf_to_epub.web.app:main"
```

`httpx` se añade al grupo `dev` para `TestClient`. La CLI actual no cambia y no arrastra
FastAPI: la web se instala con `uv sync --extra web`.

### 2. Módulo web

Nuevo `src/pdf_to_epub/web/`:

```
web/
  __init__.py
  app.py       create_app() + main() con argparse y uvicorn
  jobs.py      Job, JobManager, cola asyncio y worker
  routes.py    API /api/*
  static/
    index.html
    app.css
    app.js
```

`app.create_app(output_dir: Path, max_upload_mb: int, workers: int) -> FastAPI` monta los
estáticos y el router, y arranca los workers en el lifespan.

`main()` acepta:

- `--host` (defecto `127.0.0.1`),
- `--port` (defecto `8765`),
- `--output-dir` (defecto `PDF_TO_EPUB_OUTPUT_DIR` o `./output`),
- `--max-upload-mb` (defecto `250`),
- `--workers` (defecto `1`),
- `--open` (abre el navegador; opcional).

### 3. API

- `GET /` sirve `index.html`.
- `GET /api/config` devuelve la ruta de salida, el límite de subida y los workers.
- `POST /api/upload` recibe multipart:
  - `files[]`: uno o varios PDFs,
  - `output_dir`: ruta editable del lote,
  - `split_mode`: `auto`, `book` o `webnovel`,
  - `image_quality`: entero 1-100,
  - `keep_intermediate`: booleano,
  - `overwrite`: booleano.
  Devuelve `{"jobs": [{"id", "filename"}]}`.
- `GET /api/jobs` devuelve todos los jobs de la sesión:
  - `id`, `filename`, `status`, `detail`, `output_name`, `output_path`, `error`,
    `elapsed_s`.
- `POST /api/jobs/cancel-pending` marca como cancelados los jobs que siguen en cola. Un job
  en curso no se interrumpe; el worker lo termina.
- `POST /api/jobs/clear` cancela los pendientes y elimina de la lista los terminados,
  fallidos y cancelados. Un job en curso se conserva. Es lo que usa el botón "Vaciar".

No hay endpoint de descarga ni de historial. El usuario mira la carpeta directamente.

### 4. Jobs

`JobManager` mantiene un `asyncio.Queue` y un diccionario de jobs.

- Estados: `pending`, `processing`, `done`, `error`, `cancelled`.
- Worker por defecto: 1. `pdf2docx` es CPU y memoria intensivo; varios a la vez solo se
  estorban. `--workers N` permite subirlo.
- Cada job se ejecuta con `await asyncio.to_thread(run, options)` para no bloquear el event
  loop.
- El callback de progreso del pipeline no se conecta a la UI en esta versión. Solo se
  guardan las transiciones de estado y el tiempo transcurrido.
- La cola es FIFO. Los pendientes muestran su posición.
- `cancel-pending` vacía la cola lógica marcando los pendientes; el worker salta los
  cancelados antes de ejecutarlos.

### 5. Archivos y salida

Al recibir una subida:

1. Se valida la extensión `.pdf` y el tamaño máximo.
2. Se crea `output/.staging/<jobid>/` y se copia el archivo por chunks.
3. Se calcula el nombre de salida:
   - `<stem>.epub` si no existe o si `overwrite` está marcado;
   - `<stem> (1).epub`, `<stem> (2).epub`, etc. si existe y no se sobrescribe.
4. Se construye `ConversionOptions`:
   - `input_pdf`: el archivo staged,
   - `output_epub`: la ruta calculada,
   - `workdir`: `output/.staging/<jobid>/`,
   - `force`: `overwrite`,
   - `keep_intermediate`: el checkbox,
   - `split_mode`, `image_quality`: los ajustes del formulario.
5. Se llama `run()` y, al terminar, se borra el staging. Si `keep_intermediate` está
   marcado, el `.docx` y el `.clean.pdf` se mueven a `output/.intermediates/<jobid>/` antes
   de borrar el staging.
6. Si falla, se guarda el mensaje de `PipelineError` en el job y se borra el staging.

La ruta de salida se valida en el servidor: debe ser absoluta o resolverse desde el
directorio de trabajo, debe poder crearse y debe ser escribible. Si falla, el lote no se
crea y la UI muestra el error.

### 6. UI

Una sola página, sin framework, con el HTML/CSS/JS del prototipo A:

- cabecera negra de 64 px con sello rojo, wordmark `pdf-to-epub`, `h1` de 15 px
  “Convertir PDFs a EPUB” y “uso personal”;
- subida a ancho completo con icono de libro, “Arrastra tus PDFs aquí” y
  “o elige archivos, hasta 250 MB por PDF”;
- fila de ruta con etiqueta “Carpeta de salida” a la izquierda y `textarea` a la derecha;
- ajustes en tres columnas: modo de capítulos, calidad de imagen y “Opciones” con
  “Conservar intermedios” y “Sobrescribir EPUB existentes”;
- cabecera de lote: “Lote”, contador, “Vaciar” y “Convertir lote”;
- tabla con número, archivo, detalle y estado. Sellos de estado: pendiente gris,
  procesando ámbar, procesado verde, error rojo;
- estado vacío con “No hay PDFs en este lote” y un botón para elegir archivos;
- pie con “Prototipo de uso personal” y la ruta de salida.

La UI no pide título, autor, idioma ni portada. Esos valores se toman del PDF y de los
defaults del pipeline. Se pueden añadir después si hacen falta.

La tabla se actualiza por polling ligero a `GET /api/jobs` mientras haya jobs pendientes o
en proceso. No hay WebSocket ni porcentaje.

## Technical decision

- **FastAPI + uvicorn + python-multipart.** Es el mismo stack que translate_novels, ya
  conocido, y `TestClient` simplifica las pruebas. La web es un extra opcional para no
  engordar la CLI. Se fija `fastapi<0.116` y `httpx<0.29`: la combinación de FastAPI 0.165
  con OpenTelemetry 1.46 rompe `TestClient` en este entorno.
- **Un worker por defecto.** `pdf2docx` bloquea CPU y consume memoria. La cola secuencial es
  predecible y suficiente para uso personal. Se puede subir con `--workers`.
- **`asyncio.to_thread(run, options)`.** `run()` es síncrono; el hilo libera el event loop
  para que la UI y el polling sigan respondiendo.
- **Ruta editable en la UI, validada en el servidor.** El usuario quiere poder cambiar la
  carpeta por lote sin reiniciar. El valor inicial viene de `--output-dir` o
  `PDF_TO_EPUB_OUTPUT_DIR`.
- **Sin descarga.** El navegador no puede escribir en una ruta del disco, así que la ruta se
  muestra y se edita; los archivos se leen desde el Finder. Añadir descarga después es un
  endpoint pequeño, pero no entra en v1.
- **Sin autenticación.** Es una herramienta local que escucha en `127.0.0.1`. Si algún día
  se expone en LAN, se añade token y validación de `Origin`.
- **Sin persistencia.** Los jobs viven en memoria. Al reiniciar se pierde la lista, pero los
  EPUB siguen en disco. No se promete historial.
- **Colisiones.** Sin `overwrite`, se usa un sufijo numérico para no pisar un EPUB existente.
  Es preferible a fallar o a sobrescribir sin querer.
- **Staging y limpieza.** Cada job tiene su carpeta temporal. El staging se borra siempre;
  los intermedios solo se conservan si el usuario lo pide, en `.intermediates/<jobid>/`.
- **`core/` no cambia.** El test de arquitectura se amplía para que `core/` tampoco importe
  `fastapi`, `starlette` ni `uvicorn`.

## Diseño elegido (A · Tankōbon compacto)

- **Identidad:** barra negra de 64 px, sello bermellón, tipografía Helvetica en pesos altos,
  mono para rutas y estados, sellos de estado con borde y numeración de filas.
- **Estructura:** la de C. Subida a ancho completo, ruta debajo, ajustes en tres columnas,
  cabecera de lote con contador y acciones, tabla.
- **Paleta:** blanco, negro y bermellón. Verde y ámbar solo para estado.
- **Medidas de referencia:** cabecera 64 px, subida en `y=82`, ruta en `y=216`, ajustes en
  `y=321`, tabla en `y=551` a 1440×900. La tabla entra en la primera pantalla.
- **Responsive:** a 390 px la subida se apila, la ruta pasa a una columna, los ajustes a dos
  columnas y la tabla a bloques con `data-label`.
- **Accesibilidad:** `lang="es"`, un `h1`, landmarks, labels visibles, foco visible,
  `aria-live` en el contador, controles nativos y objetivos táctiles de 44 px.

## Affected files

- `src/pdf_to_epub/web/__init__.py`, `app.py`, `jobs.py`, `routes.py`
- `src/pdf_to_epub/web/static/index.html`, `app.css`, `app.js`
- `pyproject.toml` (extra `web`, script y `httpx` en dev)
- `tests/web/test_routes.py`, `tests/web/test_jobs.py`
- `tests/test_architecture.py` (imports prohibidos en `core/`)
- `docs/arquitectura.md`, `docs/uso.md`, `docs/features.md`
- `specs/0.3.0/00-changelog.md`

## Tests

- `test_routes.py`:
  - `GET /` devuelve HTML y `GET /api/config` devuelve la configuración;
  - `POST /api/upload` acepta varios PDFs y crea un job por archivo;
  - rechaza extensión distinta de `.pdf`, archivo vacío y tamaño por encima del límite;
  - rechaza una ruta de salida no escribible o vacía;
  - `cancel-pending` marca solo los pendientes;
  - `clear` elimina los terminados y conserva el job en curso;
  - `GET /api/jobs` devuelve los estados y no expone rutas internas de staging.
- `test_jobs.py`:
  - un job pasa por `pending`, `processing` y `done` con `run` mockeado;
  - un fallo de `run` deja `error` y borra el staging;
  - `keep_intermediate` mueve los intermedios y el staging se borra;
  - colisión de nombres: `x.epub`, `x (1).epub`, `x (2).epub`;
  - `cancel-pending` seguido de worker no ejecuta el job cancelado.
- `test_architecture.py`: `core/` no importa FastAPI, Starlette ni Uvicorn.
- E2E opcional con el `make_pdf()` de `tests/conftest.py`: subir un PDF sintético,
  esperar `done` y comprobar que el EPUB existe. Se marca como lento si el pipeline tarda.
- `uv run pytest -q` y `uv run ruff check .`.

## Acceptance criteria

- `uv sync --extra web` instala la web sin cambiar el comportamiento de la CLI.
- `uv run pdf-to-epub-web` arranca en `http://127.0.0.1:8765` y sirve la página de A.
- Se pueden subir varios PDFs y aparecen como `Pendiente`.
- El worker los procesa en orden; cada fila pasa a `Procesando` y luego a `Procesado` en
  verde, con el nombre del EPUB. Un fallo muestra `Error` y el mensaje.
- La ruta de salida se ve completa, se puede editar por lote y los EPUB se escriben ahí.
- Sin `Sobrescribir`, un EPUB existente no se pisa: se crea con sufijo.
- `Vaciar` cancela los pendientes, limpia los terminados y deja el estado vacío. Si hay una
  conversión en curso, avisa y no borra la fila activa.
- No hay botón de descarga, historial ni autenticación.
- A 1440 y 390 no hay overflow horizontal, el foco es visible y la tabla se lee.
- `uv run pytest -q` y `uv run ruff check .` pasan.
- `docs/uso.md` explica cómo arrancar la web y qué hace cada ajuste.
- La spec se marca `completed` y se anota el commit en `specs/0.3.0/00-changelog.md`.
