---
code: "02"
title: "Logs rotativos de la web local"
project: "pdf-to-epub"
status: in-progress
version: "0.3.0"
date: 2026-12-04
tags: [spec, sdd, logs]
affected_files:
  - src/pdf_to_epub/web/logging_setup.py
  - src/pdf_to_epub/web/app.py
  - src/pdf_to_epub/web/jobs.py
  - src/pdf_to_epub/web/routes.py
  - tests/web/test_logging.py
  - .gitignore
  - logs/.gitkeep
  - logs/README.md
  - AGENTS.md
  - docs/arquitectura.md
  - docs/uso.md
  - docs/features.md
  - specs/0.3.0/00-changelog.md
---

# 02. Logs rotativos de la web local

## Purpose

Guardar en archivos `.log` los arranques, las conversiones y los errores de la web local,
para diagnosticar fallos con evidencia y no depender solo de la descripción del usuario. El
agente debe poder leer el log y contrastarlo con lo que se reporta.

## Context

La web ya tiene una cola, estados y errores de job, pero solo escribe en la consola. Cuando
algo falla, el mensaje se pierde al cerrar la terminal y no queda rastro del archivo, la
ruta de salida, el estado o la excepción. Hace falta un archivo persistente y rotativo,
fácil de encontrar y fuera de git.

## Proposed change

1. Nuevo `web/logging_setup.py`:
   - `configure_logging(log_dir: Path, level: int = logging.INFO) -> Path`;
   - crea la carpeta, añade un `RotatingFileHandler` a `logs/web.log` con 2 MB por archivo y
     5 backups;
   - formato `%(asctime)s %(levelname)s %(name)s: %(message)s`;
   - idempotente: reemplaza su propio handler si ya existe.
2. `app.py`:
   - opciones `--log-dir` (defecto `./logs` o `PDF_TO_EPUB_LOG_DIR`) y `--log-level`;
   - `main()` configura consola y archivo, y registra host, puerto, salida, workers y límite;
   - middleware HTTP que registra 4xx/5xx y las excepciones no controladas.
3. `jobs.py`:
   - registra `queued`, `start`, `done`, `failed`, `cancelled` y `cleared`;
   - incluye job id, nombre de archivo y ruta de salida;
   - los fallos inesperados usan `logger.exception` para guardar el traceback.
4. `routes.py`:
   - registra el motivo de rechazo de una subida, la carpeta inválida y los límites.
5. Carpetas y control de versiones:
   - `logs/.gitkeep` y `logs/README.md` se versionan;
   - `logs/*.log` y `logs/*.log.*` se ignoran;
   - `.agents/` también se ignora, porque son skills locales de 55 MB.
6. `AGENTS.md` añade una sección de logs: revisar `logs/web.log` antes de diagnosticar y
   contrastar con la descripción del usuario.

## Technical decision

- **stdlib `logging` + `RotatingFileHandler`.** Sin dependencias nuevas y con rotación
  suficiente para uso personal.
- **El archivo se configura en `main()`, no en `create_app()`.** Los tests no escriben en el
  repo y la app se puede montar desde tests sin efectos secundarios.
- **Logger `pdf_to_epub`.** Los módulos `web.app`, `web.jobs` y `web.routes` propagan al
  mismo logger; un único handler de archivo cubre todo.
- **Middleware para HTTP.** Evita llenar el log con cada 200, pero deja constancia de los
  4xx/5xx y de las excepciones.
- **Logs fuera de git.** Son datos de ejecución, pueden contener rutas y nombres de archivo
  del usuario, y crecen con el uso. La carpeta y su README sí se versionan.
- **Sin datos del contenido.** Se registran nombres, rutas, estados y mensajes de error, no
  el texto de los PDFs.

## Affected files

- `src/pdf_to_epub/web/logging_setup.py` (nuevo)
- `src/pdf_to_epub/web/app.py`, `jobs.py`, `routes.py`
- `tests/web/test_logging.py` (nuevo)
- `.gitignore`, `logs/.gitkeep`, `logs/README.md`
- `AGENTS.md`, `docs/arquitectura.md`, `docs/uso.md`, `docs/features.md`
- `specs/0.3.0/00-changelog.md`

## Tests

- `configure_logging` crea `logs/web.log` y escribe una línea con el formato esperado.
- Un job que falla con `PdfStageError` deja en el log el id, el archivo y el mensaje.
- Una subida rechazada deja una línea `http POST /api/upload -> 400`.
- El handler se puede reconfigurar sin duplicar líneas.
- `uv run pytest -q` y `uv run ruff check .` pasan.

## Acceptance criteria

- `uv run pdf-to-epub-web` crea `logs/web.log` al arrancar.
- El log contiene el arranque, una conversión correcta y un error de conversión.
- Un 400 de la API queda registrado con método, ruta y estado.
- El archivo rota a los 2 MB y conserva hasta 5 backups.
- `logs/*.log` no aparece en `git status`; `logs/README.md` sí está versionado.
- `.agents/` no aparece en `git status`.
- La documentación explica dónde mirar y cómo cambiar `--log-dir`.
