---
code: "28"
title: "Marca EPUB-chan e icono de libro mágico"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-25
tags: [spec, sdd]
affected_files:
  - apps/flet/pyproject.toml
  - apps/flet/src/main.py
  - apps/flet/src/assets/icon.svg
  - apps/flet/src/assets/icon.png
  - apps/flet/make_dmg.sh
  - apps/flet/README.md
  - docs/uso.md
  - docs/features.md
  - docs/arquitectura.md
  - specs/0.3.0/00-changelog.md
  - TODO.md
---

# 28 — Marca EPUB-chan e icono de libro mágico

## Purpose

Renombrar la app de escritorio a **EPUB-chan** y darle un icono propio: un libro mágico
sencillo en blanco y negro, dibujado en SVG y convertido a PNG 1024×1024.

## Context

- La spec 27 entregó la app con el nombre de producto «PDF a EPUB» y el icono por defecto de
  la plantilla de Flet (`icon.svg` de Flet).
- El usuario pidió que la app se llame **EPUB-chan** en todos los sitios visibles y que el
  icono sea un libro mágico simple en blanco y negro, con SVG editable y PNG final.
- Flet lee el icono de la app de `src/assets/icon.png` (1024×1024 RGBA, transparente y
  ocupando el lienzo); `icon.svg` queda como fuente editable.

## Proposed change

1. `apps/flet/pyproject.toml`: `[project].name = "epub-chan"` y
   `[tool.flet].product = "EPUB-chan"` (el bundle id pasa a `dev.pdf2epub.epub-chan` y el
   artefacto macOS a `EPUB-chan.app`).
2. `apps/flet/src/main.py`: título de ventana y cabecera `EPUB-chan`; subtítulo igual.
3. `apps/flet/src/assets/icon.svg`: libro abierto (páginas blancas con contorno negro, lomo
   y tapas negras, líneas de texto) con tres destellos mágicos encima; fondo transparente.
   `icon.png`: render 1024×1024 con `rsvg-convert -w 1024 -h 1024` (RGBA).
4. `apps/flet/make_dmg.sh`: `EPUB-chan.app` / `EPUB-chan.dmg` y volumen `EPUB-chan`.
5. `apps/flet/README.md`, `docs/uso.md`, `docs/features.md`, `docs/arquitectura.md`,
   changelog y TODO actualizados con el nombre nuevo.

## Technical decision

- Se mantiene el SVG como fuente y el PNG como lo que consume Flet: si hay que retocar el
  dibujo se edita el SVG y se regenera el PNG con un comando reproducido en el README.
- Estilo minimalista blanco/negro, sin fondo, para que Flet aplique el fondo de icono por
  plataforma (tile de macOS) y siga legible en pequeño.
- `[project].name` cambia también para que el bundle id refleje la marca; el slug del
  proyecto (directorio `apps/flet`) y las rutas no cambian.

## Tests

- `uv run pytest` y `uv run ruff check .` (sin cambios de lógica; 461 passed + 1 skipped).
- `file icon.png`/`magick identify` → PNG 1024×1024 RGBA.
- `flet build macos --python-version 3.13 --arch arm64 --yes` → `build/macos/EPUB-chan.app`
  con `AppIcon.icns` regenerado y `Info.plist` con `CFBundleDisplayName` EPUB-chan.
- `apps/flet/make_dmg.sh` → `build/macos/EPUB-chan.dmg`.

## Acceptance criteria

| # | Criterio | Cómo se mide | Esperado |
|---|---|---|---|
| 1 | Nombre visible | ventana, cabecera, `Info.plist`, `.app`/`.dmg` | `EPUB-chan` |
| 2 | Icono propio | `AppIcon.icns` del `.app` y `icon.png` | libro mágico B/N, PNG 1024×1024 RGBA |
| 3 | Fuente editable | `apps/flet/src/assets/icon.svg` | SVG sencillo reproducible |
| 4 | Build y DMG | `flet build` + `make_dmg.sh` | `.app` y `.dmg` con el nombre nuevo |
| 5 | Sin regresión | `pytest -q`, `ruff check .` | Verde |

## Cómo verificarlo a mano

Abrir `apps/flet/build/macos/EPUB-chan.app`: el Dock muestra el libro con destellos y la
ventana se titula EPUB-chan.

## Resultado (2026-12-25)

- Icono: `icon.svg` (libro abierto + 3 destellos) → `icon.png` 1024×1024 RGBA con
  `rsvg-convert`. `icon.svg`/`icon.png` en `apps/flet/src/assets/`.
- `epub-chan` / producto `EPUB-chan`; `main.py` con ventana y cabecera `EPUB-chan`;
  `make_dmg.sh` actualizado; docs y README con el nombre nuevo.
- Build real: `build/macos/EPUB-chan.app` (mismo contenido arm64, `AppIcon.icns` propio) y
  `build/macos/EPUB-chan.dmg`; arranque de humo OK; 461 tests + 1 skipped, ruff limpio.
