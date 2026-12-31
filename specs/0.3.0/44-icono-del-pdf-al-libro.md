---
code: "44"
title: "Nuevo icono de EPUB-chan: Del PDF al libro (dirección C)"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-31
tags: [spec, sdd]
affected_files:
  - apps/epub_chan/src/assets/icon.svg
  - apps/epub_chan/src/assets/icon.png
  - apps/epub_chan/pyproject.toml
  - apps/epub_chan/README.md
  - docs/arquitectura.md
  - docs/features.md
  - specs/0.3.0/00-changelog.md
  - TODO.md
---

# 44 — Nuevo icono de EPUB-chan: Del PDF al libro (dirección C)

## Purpose

Sustituir el icono genérico de libro mágico B/N (specs 28 y 30) por la dirección C
elegida por el usuario: un libro abierto con una hoja PDF de esquina doblada sobre
bermellón editorial, que habla de novelas ligeras y de conversión PDF → EPUB sin
depender de una mascota ni de una letra genérica.

## Context

- Propuestas exploradas en `prototypes/epub-chan-icon/index.html`: A (Libro-chan,
  mascota), B (Pila E, descartada por el usuario porque no expresa conversión), C
  (Del PDF al libro, elegida) y D (fusión A+C). El usuario se quedó con **C**.
- Icono C (`prototypes/epub-chan-icon/direction-c-pagina-al-libro.svg`): fondo
  bermellón `#E8462F → #D93824`, libro abierto crema `#FFF4DD` con tinta `#1D1716`
  y una hoja amarilla `#FFD25A` con esquina doblada que se levanta de las páginas
  (hoja PDF → libro). Full-bleed 1024×1024 opaco; Flet lo compone en el tile macOS
  (squircle 824/1024) y conserva el arte hasta el borde.
- El icono actual (`icon.svg`/`icon.png` 1024×1024 RGBA) es el libro B/N con
  destellos; Flet lo usa para `AppIcon.icns` en el build macOS.

## Proposed change

1. Copiar el SVG de la dirección C a `apps/epub_chan/src/assets/icon.svg` (fuente
   editable) y renderizar `icon.png` 1024×1024 RGBA con
   `rsvg-convert -w 1024 -h 1024`.
2. `apps/epub_chan/pyproject.toml`: `icon_background = "#e8462f"` (color del
   icono; no hay zonas transparentes en el arte final, pero evita fondos blancos
   en contextos derivados).
3. Actualizar `apps/epub_chan/README.md`, `docs/arquitectura.md` y
   `docs/features.md` para describir el nuevo icono; registrar la spec en
   `specs/0.3.0/00-changelog.md` y `TODO.md`.
4. Rebuild `.app`/`.dmg` para regenerar `AppIcon.icns` y validar el resultado en
   el Dock; sin cambios de código Python ni de UI.

## Technical decision

- **Dirección C**: comunica el trabajo real del conversor (PDF → EPUB) con un
  motivo editorial japonés/libro impreso y mantiene la calidez de «EPUB-chan»; el
  bermellón destaca en el Dock y no se confunde con iconos de lectores.
- **SVG como fuente + PNG 1024 opaco**: Flet en `macos_style=auto` aplica su
  rejilla/squircle al detectar arte full-bleed; al ser opaco no se re-encuadra ni
  añade fondo blanco.
- **Fuera de alcance**: cambios de UI/colores de la ventana, nuevos ajustes del
  pipeline o rediseño de la marca textual.

## Affected files

- `apps/epub_chan/src/assets/icon.svg`, `apps/epub_chan/src/assets/icon.png`.
- `apps/epub_chan/pyproject.toml`, `apps/epub_chan/README.md`.
- `docs/arquitectura.md`, `docs/features.md`.
- `specs/0.3.0/00-changelog.md`, `TODO.md`.

## Tests

1. `rsvg-convert -w 1024 -h 1024 icon.svg -o icon.png` → PNG 1024×1024 RGBA
   opaco; `magick identify` correcto.
2. `cd apps/epub_chan && uv run flet build macos --python-version 3.13 --arch arm64`
   → `AppIcon.icns` regenerado y app con el icono nuevo en Dock/Finder.
3. `apps/epub_chan/make_dmg.sh` → DMG actualizado.
4. `uv run pytest -q` y `uv run ruff check .` limpios (sin cambios funcionales).

## Acceptance criteria

| # | Criterio | Cómo se mide | Esperado |
|---|---|---|---|
| 1 | Icono C en assets | `icon.svg`/`icon.png` y revisión visual | Libro crema + hoja amarilla doblada sobre bermellón; PNG 1024×1024 |
| 2 | App/Dock | rebuild `.app`/`.dmg` y abrir app | El icono nuevo aparece en Dock/Finder, sin bordes blancos ni recorte raro |
| 3 | Docs | `docs/` y README | Describen el icono nuevo (sin «libro mágico B/N») |
| 4 | Sin regresión | `uv run pytest -q`, `uv run ruff check .` | Verde; sin cambios de código funcional |

## Resultado (2026-12-31)

- `apps/epub_chan/src/assets/icon.svg` = `direction-c-pagina-al-libro.svg`;
  `icon.png` renderizado 1024×1024 RGBA opaco con `rsvg-convert`.
- `apps/epub_chan/pyproject.toml`: `icon_background = "#e8462f"`.
- Docs/README actualizados; `AppIcon.icns` y `.dmg` regenerados en el build.
- `prototypes/epub-chan-icon/` conserva el HTML comparativo y los SVG de las
  direcciones A/B/C/D como referencia de diseño.
