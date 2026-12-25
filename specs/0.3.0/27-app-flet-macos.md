---
code: "27"
title: "App de escritorio Flet para macOS (Apple Silicon)"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-19
tags: [spec, sdd]
affected_files:
  - apps/flet/pyproject.toml
  - apps/flet/src/main.py
  - apps/flet/src/app_logic.py
  - apps/flet/src/assets/icon.svg
  - apps/flet/README.md
  - apps/flet/uv.lock
  - apps/flet/make_dmg.sh
  - tests/test_app_logic.py
  - pyproject.toml
  - docs/uso.md
  - docs/features.md
  - docs/arquitectura.md
  - specs/0.3.0/00-changelog.md
  - TODO.md
---

# 27 — App de escritorio Flet para macOS (Apple Silicon)

## Purpose

Tener una app nativa de macOS (`.app` / `.dmg`) que convierta PDF → EPUB reutilizando la
lógica Python existente (`core.pipeline.run_split`), local-first, sin servidor ni navegador,
para uso personal en este Mac (Apple Silicon; sin Intel).

## Context

- El proyecto ya tiene CLI, web local (FastAPI) y el `core` aislado de las interfaces. La app
  Flet solo pone una UI encima de `ConversionOptions` + `run_split`, que ya acepta un callback
  `progress(str)`.
- Flet `flet build macos` empaqueta CPython embebido + dependencias en un `.app` (por defecto
  universal; se puede limitar a `arm64`) y `flet build` instala las dependencias en la
  plataforma destino. Versiones: Flet soporta 3.12/3.13/3.14; se fija **3.13** para alinear con
  los wheels verificados de PyMuPDF/pdf2docx.
- El usuario confirmó: macOS primero, **solo chips Apple (arm64)**, para uso propio; Android
  (para terceros, en su móvil) será una spec posterior y el entorno Android (SDK, adb, JDK) ya
  está instalado en la máquina.
- Flet MCP (`flet-mcp`) es opcional para el agente durante la implementación; no forma parte
  del producto.

## Proposed change

### Proyecto Flet (`apps/flet/`)

1. Estructura mínima de `flet create`:
   `apps/flet/pyproject.toml`, `apps/flet/src/main.py`, `apps/flet/src/assets/icon.svg`,
   `apps/flet/README.md`.
2. `apps/flet/pyproject.toml`:
   - `[project]`: `name = "pdf-to-epub-app"`, `version = "0.1.0"`,
     `requires-python = ">=3.12,<3.14"` (resuelve 3.13), `dependencies = ["flet", "pdf-to-epub"]`.
   - `[tool.flet]`: `product = "PDF a EPUB"`, `org = "dev.pdf2epub"`, `app.path = "src"`,
     `dev_packages = { pdf-to-epub = "../.." }` (la dependencia local es el paquete de este
     repo) y `[tool.flet.macos] target_arch = "arm64"`.
   - `[tool.flet].app.include`/exclude según haga falta para no empaquetar `reports/`, `data/`
     ni `tests/` (el `dev_packages` instala solo el paquete).
3. `apps/flet/src/app_logic.py` (sin importar `flet`, testeable con pytest):
   - `build_options(pdf: Path, output_dir: Path, workdir: Path, settings) -> ConversionOptions`
     con `force=True`, `split_mode`, `split_chapters`, `image_quality`, `auto_cover`,
     `strict_chapters` y `output_epub = output_dir / (pdf.stem + ".epub")`.
   - `job_outputs(reports) -> list[Path]` (cada `output_epub` no nulo, en orden).
   - `job_summary(reports) -> str` (capítulos, imágenes, partes, errores/avisos de validación).
   - `format_elapsed(seconds) -> str`.
4. `apps/flet/src/main.py` (UI Flet, una sola página):
   - Cabecera y botón **«Elegir PDFs»** (FilePicker, selección múltiple, `.pdf`).
   - Carpeta de salida editable con **«Cambiar carpeta»** (FilePicker `get_directory_path`;
     por defecto `~/Documents/PDF-to-EPUB`, se crea si no existe).
   - Panel **«Opciones»** (visible): Modo de capítulos (`auto`/`book`/`webnovel`), Capítulos por
     parte (número, por defecto 100; 0 = sin trocear; recuerda el margen 30 de la spec 26),
     Calidad de imagen (1–100, por defecto 85), Portada automática (sí/no), Estricto de
     capítulos (sí/no).
   - **Cola secuencial** de los PDFs elegidos: cada fila muestra nombre, estado
     (`En cola`/`Procesando`/`Hecho`/`Error`), detalle/progreso (mensajes del callback
     `progress`, actualizados en el hilo de UI) y tiempo. Un solo trabajo a la vez; la UI no se
     bloquea (`asyncio.to_thread`).
   - Al terminar cada trabajo: lista de archivos generados (`base.epub` o `base.partNN.epub`) con
     botón **«Mostrar en Finder»** (`open -R <ruta>`) y resumen (capítulos, imágenes, partes,
     validación). En error: mensaje de `PipelineError` en rojo y la cola sigue con el siguiente.
   - `workdir` temporal por trabajo (`tempfile.mkdtemp(prefix="pdf-to-epub-")`) y borrado al
     terminar (el pipeline ya limpia intermedios salvo `keep_intermediate`).
   - Sin cancelación en esta spec (el pipeline no tiene hook de cancelación; fuera de alcance).
5. `apps/flet/make_dmg.sh`: crea `build/macos/PDF a EPUB.dmg` desde el `.app` con
   `hdiutil create -volname "PDF a EPUB" -srcfolder <app> -ov -format UDZO`.

### Build y documentación

6. Comandos documentados en `apps/flet/README.md`:
   - desarrollo: `uv run --project apps/flet flet run apps/flet` (o `flet run` dentro);
   - build: `flet build macos apps/flet --python-version 3.13 --arch arm64` (o vía
     `[tool.flet.macos].target_arch`);
   - DMG: `apps/flet/make_dmg.sh`.
   - Nota Gatekeeper: el `.app` queda firmado ad-hoc (válido para este Mac); distribuir a
     otros Macs exigiría Developer ID + notarización (fuera de alcance).
7. `pyproject.toml` raíz: añadir `pythonpath = ["src", "apps/flet/src"]` a
   `[tool.pytest.ini_options]` (para importar `app_logic` en tests) y excluir `apps/flet/build`
   del lint si hace falta.
8. Docs: `docs/uso.md` y `docs/features.md` (sección app de escritorio macOS), y
   `docs/arquitectura.md` (Flet como interfaz que reutiliza `core`).

## Technical decision

- **Reutilizar `core` sin duplicar**: `apps/flet` depende del paquete local vía
  `[tool.flet].dev_packages`; no se copia código del pipeline. `app_logic.py` concentra la
  traducción UI → `ConversionOptions` para poder testearla sin levantar la UI.
- **arm64 solo**: `target_arch = "arm64"` reduce tamaño y tiempo de build; este Mac es Apple
  Silicon. Cambiar a universal sería quitar esa clave.
- **Python 3.13** (no el 3.14 por defecto de Flet): es la versión estable soportada con wheels
  de PyMuPDF/pdf2docx; `requires-python` acota a `<3.14`.
- **Una página y cola secuencial**: el pipeline es CPU-bound y cada conversión comparte CPU/RAM;
  ejecutar de uno en uno simplifica estados y coincide con el uso personal.
- **Sin servidor**: Flet embebe Python y la app no abre puertos; local-first real. La web
  FastAPI actual sigue disponible como alternativa.
- **Opciones mínimas**: las que más se usan en el corpus (modo, split, calidad, portada,
  estricto). El resto de `ConversionOptions` (márgenes de header/footer, `keep_tables`,
  `keep_intermediate`, etc.) se deja para ampliaciones posteriores.

## Affected files

- `apps/flet/` (nuevo proyecto: `pyproject.toml`, `src/main.py`, `src/app_logic.py`,
  `src/assets/icon.svg`, `README.md`, `make_dmg.sh`).
- `tests/test_app_logic.py` — unitarios de `app_logic`.
- `pyproject.toml` raíz — `pythonpath` de pytest.
- `docs/uso.md`, `docs/features.md`, `docs/arquitectura.md`.
- `specs/0.3.0/00-changelog.md` y `TODO.md`.

## Tests

Unitarios (`tests/test_app_logic.py`, sin Flet):

1. `build_options`: mapea `split_mode`, `split_chapters`, `image_quality`, `auto_cover`,
   `strict_chapters`; `force=True`; `output_epub == output_dir / (stem + ".epub")`.
2. `job_outputs`: 1 parte → 1 ruta; 4 partes → 4 rutas en orden; ignora `output_epub=None`.
3. `job_summary`: cuenta capítulos/imágenes/errores/avisos agregados (N partes).
4. `format_elapsed`: <10 s con decimal, ≥10 s sin decimal.

Verificación completa (tester, tras aprobación):

- `uv run pytest -q` (raíz: 455 + nuevos) y `uv run ruff check .` limpios.
- `flet build macos apps/flet --python-version 3.13 --arch arm64` → exit 0; existe el `.app`
  en `build/macos` (o la carpeta de salida de Flet), `file`/`lipo -archs` confirman **arm64
  único**, `codesign -dv` muestra firma ad-hoc; el paquete embebido incluye `pdf_to_epub`,
  `pymupdf`, `pdf2docx`, `python-docx`, `ebooklib`.
- Arranque de humo: `open <app>` y la ventana aparece (lo confirma el usuario); conversión
  manual de un PDF del corpus (p. ej. Arco 2 o Myst) con la UI y comparación visual del EPUB
  generado (mismo nombre, nav/capítulos correctos).
- Script DMG: `apps/flet/make_dmg.sh` genera el `.dmg` sin errores.

## Acceptance criteria

| # | Criterio | Cómo se mide | Esperado |
|---|---|---|---|
| 1 | App empaquetada arm64 | `flet build macos ... --arch arm64` | `.app` exit 0, `lipo -archs` = `arm64` |
| 2 | Reutiliza `core` sin copia | revisión de imports | `main.py`/`app_logic.py` importan `pdf_to_epub.core.*`; 0 código duplicado |
| 3 | Conversión real desde la UI | manual con Arco 2 o Myst | EPUB generado en la carpeta elegida, lista de salidas y «Mostrar en Finder» |
| 4 | Multiparte | manual con Divine (4 partes) | 4 enlaces/rutas listadas y resumen con partes |
| 5 | Error visible | PDF inexistente/inválido | estado Error con mensaje, la cola continúa |
| 6 | Opciones mapeadas | tests unitarios | `ConversionOptions` correcto |
| 7 | Regresión del repo | `pytest -q`, `ruff check .` | Verde, sin nuevos skips |
| 8 | DMG | `make_dmg.sh` | `.dmg` creado con el `.app` |

## Resultado de la verificación (2026-12-25)

- `uv run pytest` = **461 passed, 1 skipped** (6 nuevos de `app_logic`); `uv run ruff check .`
  limpio.
- `flet build macos --python-version 3.13 --arch arm64 --yes` → exit 0 (Flet 1.2.0 pide Flutter
  3.50.4 y lo descarga; `--yes` evita el prompt sin TTY). `.app` de 456 MB, firma ad-hoc,
  Python 3.13 embebido, `pdf_to_epub`/`pymupdf`/`pdf2docx`/`python-docx`/`ebooklib`/`flet` en
  `site-packages`, `main.pyc`/`app_logic.pyc` en `Resources/app/`.
- Matiz de arquitectura: `--arch arm64` deja los **módulos Python nativos solo arm64**, pero el
  runner Flutter del `.app` es universal (`x86_64 arm64`); la app es arm64-only por sus `.so`
  de Python.
- Arranque de humo del binario del `.app`: 8 s sin errores. `apps/flet/make_dmg.sh` → DMG de
  237 MB.
- Pendiente: prueba manual de una conversión real desde la UI (la hace el usuario).
- Enmienda post-commit: la UI usaba colores fijos pensados para modo claro (`#F5F5F7`,
  `#FFFFFF`, grises) y en modo oscuro las tarjetas y textos se volvían ilegibles. Ahora usa
  tokens del tema de Material 3 (`SURFACE_CONTAINER_HIGHEST`/`SURFACE_CONTAINER_LOW`,
  `ON_SURFACE_VARIANT`, `PRIMARY`, `TERTIARY`, `ERROR`), que se adaptan a claro/oscuro; `.app`
  y `.dmg` regenerados.

## No ejecutados (al redactar esta spec)

- `flet build`, arranque de la app y conversión manual: los hará el coder/tester (build) y el
  usuario (prueba visual en su Mac).
- Fuera de alcance: Android (spec posterior), firma Developer ID/notarización, auto-update,
  cancelación en curso, persistencia de ajustes, drag & drop, resto de opciones avanzadas del
  pipeline, i18n.

## Cómo verificarlo a mano

Doble clic en `build/macos/PDF a EPUB.app`, elegir `data/pdfs/test-books/…` (Arco 2 o Myst),
pulsar convertir y abrir el EPUB resultante desde la carpeta de salida (Finder).

## Correcciones posteriores (2026-12-25)

- Modo oscuro (enmienda): colores con tokens del tema; antes las tarjetas fijas claras y los
  textos se volvían ilegibles.
- Botón Convertir (prueba manual): faltaba `convert_btn.on_click = convert`; el PDF quedaba «En
  cola» y no pasaba a «Procesando». Añadido y recompilado; el resto de botones ya estaba
  conectado. Los tests de `app_logic` no cubren el cableado de la UI (pendiente prueba de
  integración).
- El nombre `PDF a EPUB` de arriba quedó renombrado a `EPUB-chan` en la spec 28.
- OpenCV en el bundle: `pdf2docx` depende de `cv2` y su loader lee `cv2/config.py` del disco;
  Flet compilaba los paquetes a `.pyc` y eliminaba los `.py`, de modo que la conversión fallaba
  con *OpenCV loader: missing configuration file: ['config.py']*. Solución: build con
  `--no-compile-packages` y `[tool.flet.compile] packages = false` en `apps/flet/pyproject.toml`;
  verificado que `cv2/config.py` y `cv2/config-3.py` viajan en el `.app`.
