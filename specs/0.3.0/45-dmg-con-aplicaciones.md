---
code: "45"
title: "DMG de EPUB-chan con acceso directo a Aplicaciones"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-31
tags: [spec, sdd]
affected_files:
  - apps/epub_chan/make_dmg.sh
  - apps/epub_chan/README.md
  - docs/uso.md
  - docs/arquitectura.md
  - specs/0.3.0/00-changelog.md
  - TODO.md
---

# 45 — DMG de EPUB-chan con acceso directo a Aplicaciones

## Purpose

Hacer que el `.dmg` de EPUB-chan incluya un acceso directo a `/Applications` junto a la
app para que el usuario pueda arrastrarla a Aplicaciones (el gesto habitual de macOS),
en lugar de mostrar solo `EPUB-chan.app`.

## Context

- `apps/epub_chan/make_dmg.sh` ejecuta
  `hdiutil create -volname "EPUB-chan" -srcfolder "$APP" ...`, por lo que la imagen
  contiene únicamente `EPUB-chan.app`.
- En macOS es habitual que los DMG de distribución incluyan un enlace simbólico
  `Applications -> /Applications`; el usuario lo ve como «Aplicaciones» y puede arrastrar
  la app encima para instalarla.
- El usuario preguntó si era normal que no apareciera; no es un fallo de la app, es que
  el script de DMG aún no lo añadía.

## Proposed change

1. En `make_dmg.sh`, crear un directorio temporal de staging, copiar
   `EPUB-chan.app` con `ditto` y crear dentro el symlink
   `Applications -> /Applications`; generar el DMG desde ese staging
   (`-srcfolder "$STAGING"`), limpiando el temporal con `trap`.
2. Mantener el nombre de volumen `EPUB-chan` y la ruta de salida
   `build/macos/EPUB-chan.dmg`; sin cambios en `flet build` ni en la app.
3. Actualizar `apps/epub_chan/README.md` y `docs/uso.md`/`docs/arquitectura.md` para
   indicar que el DMG incluye el enlace a Aplicaciones.

## Technical decision

- **Symlink `/Applications` en el staging**: es el mecanismo estándar de los DMG de
  macOS; no requiere AppleScript ni fondo personalizado y funciona con `hdiutil` sin
  dependencias externas.
- **`ditto`** conserva permisos, recursos y firma ad-hoc del `.app`; `hdiutil` preserva
  el enlace simbólico al crear la imagen.
- El cambio solo afecta al empaquetado DMG; el `.app` y el pipeline no cambian.

## Affected files

- `apps/epub_chan/make_dmg.sh` — staging con app + symlink `Applications`.
- `apps/epub_chan/README.md`, `docs/uso.md`, `docs/arquitectura.md`.
- `specs/0.3.0/00-changelog.md`, `TODO.md`.

## Tests

1. Ejecutar `apps/epub_chan/make_dmg.sh` y montar el DMG:
   `hdiutil attach -nobrowse -readonly build/macos/EPUB-chan.dmg`; comprobar que el
   volumen contiene `EPUB-chan.app` y `Applications -> /Applications` (`ls -la`).
2. Abrir el DMG en Finder: se ve la app y el acceso a Aplicaciones; arrastrar la app
   sobre él funciona como instalación.
3. `uv run pytest -q` y `uv run ruff check .` limpios (sin cambios de código Python).

## Acceptance criteria

| # | Criterio | Cómo se mide | Esperado |
|---|---|---|---|
| 1 | Symlink en el DMG | montar y `ls -la` | `Applications -> /Applications` presente junto a `EPUB-chan.app` |
| 2 | Instalación habitual | abrir DMG en Finder | Se puede arrastrar la app a Aplicaciones |
| 3 | App intacta | comparar contenido del `.app` | Mismo `.app` firmado ad-hoc; sin cambios en la app |
| 4 | Sin regresión | `uv run pytest -q`, `uv run ruff check .` | Verde |

## Resultado (2026-12-31)

- `apps/epub_chan/make_dmg.sh` usa staging temporal con `ditto` + `ln -s /Applications`
  y genera el DMG desde ahí; `trap` limpia el staging.
- DMG regenerado y verificado: contiene `EPUB-chan.app` y `Applications -> /Applications`.
- README/docs actualizados; `491 passed, 1 skipped` y `ruff` limpio.
