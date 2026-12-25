---
code: "30"
title: "Carpeta apps/epub_chan e icono a mayor escala"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-25
tags: [spec, sdd]
affected_files:
  - apps/epub_chan/ (renombrada desde apps/flet/)
  - apps/epub_chan/src/assets/icon.svg
  - apps/epub_chan/src/assets/icon.png
  - apps/epub_chan/pyproject.toml
  - apps/epub_chan/README.md
  - apps/epub_chan/make_dmg.sh
  - pyproject.toml
  - docs/uso.md
  - docs/arquitectura.md
  - specs/0.3.0/00-changelog.md
  - TODO.md
---

# 30 — Carpeta apps/epub_chan e icono a mayor escala

## Purpose

1. Que la carpeta de la app se llame como el producto (`apps/epub_chan`) y no por el
   toolkit (`apps/flet`).
2. Que el icono llene el tile de macOS/Dock como los iconos vecinos: el dibujo original solo
   ocupaba ~66 % del ancho y ~73 % del alto del PNG 1024, y Flet añade además su margen de
   tile, así que se veía pequeño.

## Context

- La app se entregó en `apps/flet/` (spec 27); la decisión de monorepo ligero es mantenerla en
  `apps/` con proyecto propio (`pyproject.toml`, `uv.lock`) dependiendo de `pdf-to-epub` local.
- El icono B/N de la spec 28 se dibujó con mucho margen interno: bbox del dibujo 672×746
  sobre 1024 (65,6 % × 72,9 %). En el Dock se veía un libro pequeño dentro del tile blanco.
- El usuario pidió: renombrar la carpeta, rehacer el SVG más grande, y por ahora probar solo
  con `flet run` (el build release `.app`/`.dmg` se hará cuando lo pida).

## Proposed change

1. Renombrar `apps/flet/` → `apps/epub_chan/` (mover; `.venv` y `build` locales se regeneran
   y no se versionan).
2. Actualizar rutas activas: `pyproject.toml` raíz (`extend-exclude` y `pythonpath` de
   pytest), `docs/uso.md`, `docs/arquitectura.md`, `apps/epub_chan/README.md`,
   `apps/epub_chan/make_dmg.sh`, `TODO.md`. Los specs 27–29 y filas históricas del changelog
   conservan la ruta antigua como registro.
3. `apps/epub_chan/src/assets/icon.svg`: mismo libro mágico B/N, escalado ×1,27 y centrado
   (contenido original envuelto en `transform="translate(512 512) scale(1.27) translate(-512
   -469)"`); `icon.png` regenerado a 1024×1024 RGBA con `rsvg-convert`.
4. `apps/epub_chan/pyproject.toml`: `icon_background = "#ffffff"` explícito en `[tool.flet]`.

## Technical decision

- Se mantiene un solo `icon.svg`/`icon.png`; el fondo blanco del tile de macOS lo pone Flet
  con `icon_background`, así que basta con que el arte llene el lienzo (~87 % × 94 %) sin
  dibujar esquinas redondeadas propias.
- El renombrado no toca código: `dev_packages = { "pdf-to-epub" = "../.." }` sigue apuntando
  a la raíz del repo desde la nueva ubicación.

## Tests / verificación

- `uv run pytest` = 461 passed + 1 skipped; `uv run ruff check .` limpio.
- `apps/epub_chan`: `uv sync` OK en la ruta nueva; `uv run flet run` arranca (proceso activo,
  sin errores en el log).
- `icon.png`: 1024×1024 RGBA; bbox del arte `888×965+68+38` (86,7 % × 94,2 % del lienzo, antes
  ~66 % × 73 %).
- Build release `.app`/`.dmg`: **no ejecutado** en esta spec; el usuario lo pedirá más adelante.

## Acceptance criteria

| # | Criterio | Cómo se mide | Esperado |
|---|---|---|---|
| 1 | Carpeta renombrada | `ls apps/` + `pyproject.toml` | `apps/epub_chan` y sin referencias activas a `apps/flet` |
| 2 | App funciona en dev | `uv run flet run` | arranca sin errores |
| 3 | Icono más grande | `magick icon.png -trim info:` | arte ≥85 % del lienzo en ancho y alto |
| 4 | Sin regresión | `pytest -q`, `ruff check .` | Verde |

## Resultado (2026-12-25)

- `apps/flet` → `apps/epub_chan`; `pyproject.toml` raíz, docs, README, `make_dmg.sh` y TODO
  con la ruta nueva.
- `icon.svg` con arte escalado ×1,27; `icon.png` regenerado (bbox 888×965+68+38).
- `uv run flet run` lanzado para la prueba del usuario (app de desarrollo abierta); no se
  regeneró `.app`/`.dmg` (pendiente de la orden de release del usuario).

## Cómo verificarlo a mano

Con la ventana abierta de `flet run`, convertir un PDF; el icono nuevo se verá tras el
próximo release en el Dock.
