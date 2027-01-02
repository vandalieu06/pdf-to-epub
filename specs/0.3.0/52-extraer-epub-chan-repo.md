---
code: "52"
title: "Extraer EPUB-chan a su propio repo y limpiar pdf-to-epub"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2027-01-02
tags: [spec, sdd]
affected_files:
  - pyproject.toml
  - README.md
  - docs/arquitectura.md
  - docs/uso.md
  - docs/features.md
  - specs/0.3.0/
  - TODO.md
  - tests/test_app_logic.py
  - tests/test_conversion_worker.py
  - tests/test_theme_tokens.py
  - apps/epub_chan/ (se mueve a ~/Dev/projects/tools-novel/epub-chan)
  - specs/0.3.0/00-changelog.md
---

# 52 — Extraer EPUB-chan a su propio repo y limpiar pdf-to-epub

## Purpose

Separar la app de escritorio **EPUB-chan** en su propio repositorio
(`~/Dev/projects/tools-novel/epub-chan`, remoto `vandalieu06/epub-chan`) consumiendo
`pdf-to-epub` como dependencia Git etiquetada, mover allí el código, tests, docs y specs
de la app, y dejar `pdf-to-epub` libre de código, configuración, tests y documentación de
la app.

## Context

- `pdf-to-epub` (GitHub `vandalieu06/pdf-to-epub`, público, rama `main`) contiene la app
  embebida en `apps/epub_chan/` (Flet 1.2.0, ~10 archivos de código + `ui/` + assets +
  fuentes + DMG), sus tests en `tests/test_app_logic.py`,
  `tests/test_conversion_worker.py` y `tests/test_theme_tokens.py`, secciones de la app
  en `docs/{arquitectura,uso,features}.md`, 22 specs de la app en `specs/0.3.0/`
  (`27, 28, 30–37, 40–51`) y restos en `TODO.md`.
- La app hoy depende del paquete local (`[tool.uv.sources] pdf-to-epub = { path = "../.." }`
  y `[tool.flet].dev_packages`), lo que impide vivir en otro repo sin acoplarse al
  monorepo.
- `gh` está autenticado como `vandalieu06` con scope `repo`; el directorio
  `~/Dev/projects/tools-novel/` ya contiene `pdf-to-epub`, `translate_novels` y
  `novel-library-mobile`. No existe `epub-chan/` todavía.
- La spec 29 (pin de PyMuPDF `<2` en CLI y app) toca ambos lados: se queda en
  `pdf-to-epub` como historial del pipeline; la app conserva su propio pin en su
  `pyproject.toml`.
- Objetivo acordado: modelo de dos repos con `pdf-to-epub` como librería/CLI y
  `epub-chan` como app; dependencia Git fijada a tag (`@v0.3.0`) para builds
  reproducibles, sin `path` ni `dev_packages`.

## Proposed change

### 1. Preparar el contenido a mover

- Copiar desde `pdf-to-epub` a `~/Dev/projects/tools-novel/epub-chan/` (sin `.venv`,
  `build/`, `.flet/`, `__pycache__`, `.DS_Store`):
  - `apps/epub_chan/{src,pyproject.toml,README.md,make_dmg.sh,dmg_settings.py,dmg,.gitignore}`
    → raíz del repo nuevo (`src/` conserva `assets/` con iconos y `fonts/` OFL).
  - `tests/{test_app_logic.py,test_conversion_worker.py,test_theme_tokens.py}` →
    `tests/` del repo nuevo.
  - Specs de la app (`27, 28, 30, 31, 32, 33, 34, 35, 36, 37, 40, 41, 42, 43, 44, 45,
    46, 47, 48, 49, 50, 51`) → `specs/0.3.0/` con sus nombres originales y un
    `00-changelog.md` con las filas correspondientes.
  - Secciones de app de `docs/{arquitectura,uso,features}.md` → `docs/` del repo nuevo,
    adaptadas a rutas del repo (`apps/epub_chan/...` → `src/...`, `cd apps/epub_chan` →
    raíz del repo).
  - `TODO.md` nuevo con las notas/backlog de la app que se retiran de `pdf-to-epub`.
- Crear `AGENTS.md` del repo nuevo (flujo SDD adaptado, verificación
  `uv run pytest -q`, `uv run ruff check .`, `flet build macos --python-version 3.13
  --arch arm64`, `make_dmg.sh`, y nota de que `pdf-to-epub` viene de Git).

### 2. Limpiar `pdf-to-epub` (este repo)

- Eliminar `apps/epub_chan/` completa (tracked y, tras verificar el repo nuevo, también
  las carpetas locales ignoradas `.venv/`, `build/`, `.flet/`).
- Eliminar los tres archivos de tests de la app de `tests/`; actualizar
  `pyproject.toml`:
  - `[tool.pytest.ini_options] pythonpath = ["src"]`.
  - `[tool.ruff] extend-exclude = ["specs", ".agents"]` (sin rutas de la app).
- `docs/arquitectura.md`, `docs/uso.md` y `docs/features.md`: retirar las secciones y
  viñetas de EPUB-chan; dejar el pipeline, CLI y web intactos. En `README.md` raíz se
  puede dejar como máximo una línea de enlace al repo de la app (sin dependencias,
  comandos ni configuración).
- Mover a `specs/0.3.0/` del repo nuevo los archivos de specs de la app y quitar sus
  filas de `specs/0.3.0/00-changelog.md` de este repo; añadir la fila de esta spec 52.
  Se quedan aquí `29` y todas las specs del pipeline/CLI/web; esta spec `52` se queda
  aquí como registro de la extracción.
- `TODO.md`: retirar las entradas de estado/resultados/roadmap exclusivas de la app
  (27, 28, 30, historial/cola/M3/DMG), manteniendo las del pipeline; las notas de app
  pasan al `TODO.md` nuevo.
- `opencode.jsonc` (untracked) no se toca.

### 3. Configurar el repo nuevo (`epub-chan`)

- `pyproject.toml`:
  - `dependencies`: `flet>=1.2.0`,
    `"pdf-to-epub @ git+https://github.com/vandalieu06/pdf-to-epub.git@v0.3.0"` y
    `"pymupdf>=1.26.7,<2"`.
  - Eliminar `[tool.uv.sources]` y `[tool.flet].dev_packages`; mantener `[tool.flet]`
    (org/product/icon/compile `packages=false`), `[tool.flet.app] path = "src"` y
    `[tool.flet.macos] target_arch = "arm64"`.
  - `[dependency-groups].dev`: añadir `ruff>=0.5.0` junto a `pytest`, `flet-cli` y
    `flet-desktop`.
  - Añadir `[tool.pytest.ini_options]` (`testpaths=["tests"]`, `pythonpath=["src"]`) y
    `[tool.ruff]` (`line-length=100`, `target-version="py312"`, `select=["E","F","I","UP","B"]`,
    `extend-exclude=["specs"]`).
- Regenerar `uv.lock` con `uv sync` contra el tag remoto (sin ruta local).
- `tests/test_theme_tokens.py`: `APP_SRC` pasa de
  `parents[1]/"apps"/"epub_chan"/"src"` a `parents[1]/"src"`; el resto de tests se
  mueven sin cambios de lógica.
- `README.md`: documentar dependencia Git al tag, `uv sync`, `uv run flet run`,
  `uv run pytest -q`, `uv run ruff check .`, `uv run flet build macos --python-version
  3.13 --arch arm64`, `make_dmg.sh` y flujo para desarrollar contra `pdf-to-epub` local
  (override temporal `[tool.uv.sources]`/`uv add --editable ../pdf-to-epub`, nunca
  commiteado).
- Specs importadas conservan su numeración `0.3.0/27…51`; los cambios futuros de la app
  abren versión nueva de specs (`0.4.0/01-...`).

### 4. Git, tag y publicación

1. Copiar archivos al repo nuevo (aún sin `origin`).
2. En `pdf-to-epub`: commit único de limpieza (`refactor!: extract EPUB-chan to its own
   repo (spec 0.3.0/52)`), `uv run pytest -q` y `uv run ruff check .` limpios; crear tag
   `v0.3.0` en ese commit; `git push origin main --tags` para que el tag exista en
   GitHub (lo necesita `uv sync` del repo nuevo).
3. En `epub-chan`: `git init -b main`, commit inicial
   (`chore: import EPUB-chan from pdf-to-epub (specs 27-51)`), crear el remoto con
   `gh repo create vandalieu06/epub-chan --public --source=. --remote=origin --push`
   (si el remoto se crea antes, `git remote add origin` + `git push -u origin main`).
4. Verificar en `epub-chan`:
   - `uv sync` resuelve `pdf-to-epub` desde `git+https://github.com/vandalieu06/pdf-to-epub.git@v0.3.0`
     (sin ruta local/dev_packages);
   - `uv run pytest -q` y `uv run ruff check .` limpios;
   - `uv run flet build macos --python-version 3.13 --arch arm64` exit 0 con
     `pdf_to_epub` incluido desde el tag y sin rutas al monorepo;
   - `git status` limpio y push realizado.
5. Solo después de verificar el repo nuevo, borrar las carpetas ignoradas sobrantes
   `pdf-to-epub/apps/`.

## Technical decision

- **Dependencia Git con tag**: `pdf-to-epub @ git+https://...@v0.3.0` + `uv.lock`
  garantiza builds reproducibles y desacopla versiones; se requiere red en `uv sync` y
  `flet build`, aceptable para esta app local.
- **Repo nuevo sin historial Git del monorepo**: se copian archivos y specs con un commit
  inicial; preservar historia con subtree split se descarta por mezclar cambios root/app
  y no aportar valor operativo (las specs y changelog conservan el registro).
- **Se mueven specs app-only; 29 y 52 se quedan en root**: 29 fija PyMuPDF también en la
  CLI y 52 documenta la limpieza del monorepo. La 30 (rename `apps/flet`→`apps/epub_chan`)
  se mueve porque es historial de la app.
- **Root sin cosas de la app**: se eliminan código, tests, config, specs, docs y TODO de
  la app; solo se admite un enlace informativo en README si no molesta.
- **Fuera de alcance**: publicación en PyPI de `pdf-to-epub`, firma Developer ID/notarización
  del `.app`, CI/CD nuevo (se puede añadir después), reescritura de las specs históricas
  (mantienen rutas `apps/epub_chan/...` como registro).

## Tests

En `pdf-to-epub` (raíz):

1. `uv run pytest -q` y `uv run ruff check .` limpios tras retirar tests/código/app.
2. `grep` de control: sin referencias a `apps/epub_chan` en `pyproject.toml`, `tests/`,
   `docs/` ni `specs/0.3.0/` (salvo spec 52/README link permitido).
3. `git status` limpio tras el commit; tag `v0.3.0` apunta al commit de extracción y
   existe en `origin`.

En `epub-chan` (repo nuevo):

4. `uv sync` instala `pdf-to-epub` desde el tag Git (`uv.lock` sin `path` local).
5. `uv run pytest -q` y `uv run ruff check .` limpios.
6. `uv run flet build macos --python-version 3.13 --arch arm64` exit 0; verificar que
   `pdf_to_epub` está dentro del `.app` empaquetado y que las fuentes/icono se incluyen.
7. `make_dmg.sh` (si el entorno lo permite) o al menos build `.app`; repo remoto
   `vandalieu06/epub-chan` creado y con push inicial.

## Acceptance criteria

- Existe `~/Dev/projects/tools-novel/epub-chan` (`vandalieu06/epub-chan`) con código,
  `src/assets` (iconos + fuentes OFL), `tests/`, `docs/`, `specs/0.3.0/` (specs 27…51),
  `README.md`, `AGENTS.md`, `make_dmg.sh`, `dmg_settings.py`, `dmg/` y `uv.lock`.
- La app instala `pdf-to-epub` desde el tag Git `v0.3.0` (sin `apps/` ni rutas
  relativas/dev_packages) y su build de macOS funciona.
- `pdf-to-epub` ya no contiene `apps/`, tests de la app, specs app-only ni secciones de
  docs de la app; sus tests/lint pasan y la CLI/web no cambian.
- `pdf-to-epub` publica `main` y el tag `v0.3.0`; `epub-chan` publica su commit inicial.
- Docs y changelog de ambos repos actualizados; commits claros (uno de extracción en
  root y uno inicial en el repo nuevo).
