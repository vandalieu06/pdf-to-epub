---
code: "46"
title: "Presentación cuidada del DMG de EPUB-chan (fondo, posiciones e icono de volumen)"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-31
tags: [spec, sdd]
affected_files:
  - apps/epub_chan/make_dmg.sh
  - apps/epub_chan/dmg_settings.py
  - apps/epub_chan/dmg/background.svg
  - apps/epub_chan/dmg/background.png
  - apps/epub_chan/dmg/background@2x.png
  - apps/epub_chan/README.md
  - docs/uso.md
  - docs/arquitectura.md
  - specs/0.3.0/00-changelog.md
  - TODO.md
---

# 46 — Presentación cuidada del DMG de EPUB-chan

## Purpose

Mejorar lo que se ve al abrir `EPUB-chan.dmg`: ventana compacta con fondo de marca,
iconos colocados (EPUB-chan a la izquierda, Applications a la derecha) con flecha que
indica el arrastre, y el icono de la app como icono del volumen, en vez de dos iconos
sueltos sobre fondo oscuro.

## Context

- La spec 45 añadió el symlink `Applications -> /Applications`, pero `make_dmg.sh`
  seguía usando `hdiutil create -srcfolder`: Finder mostraba una ventana grande por
  defecto, iconos arriba a la izquierda, sin fondo, sin flecha y sin icono de volumen.
- En este entorno no hay permiso de automatización para Finder (`osascript` devuelve
  -1743), así que no se puede maquetar el DMG con AppleScript. `dmgbuild` (disponible
  vía `uvx --from dmgbuild`) genera `.DS_Store`, `.background` y `.VolumeIcon.icns`
  directamente sin Finder, y produce un DMG con formato/fondo/posiciones fijos.

## Proposed change

1. Nuevo `apps/epub_chan/dmg/background.svg` + PNG 680×365 y PNG @2x 1360×730 (el área de contenido real de Finder tras título y barra inferior):
   fondo papel crema, cabecera `EPUB-chan` / `CONVERSOR PDF → EPUB`, dos bandejas
   redondeadas de 190×190 con margen para el icono y su etiqueta de Finder, flecha punteada coral `EPUB-chan → Applications` y pie
   «Arrastra EPUB-chan a Aplicaciones · PDF → EPUB · CONVERSIÓN LOCAL».
2. Nuevo `apps/epub_chan/dmg_settings.py` para `dmgbuild`:
   - `files`: `build/macos/EPUB-chan.app`; `symlinks`: `Applications -> /Applications`.
   - `background`: `dmg/background.png` (dmgbuild detecta `background@2x.png`).
   - `icon`: `AppIcon.icns` de la app como icono de volumen.
   - `window_rect` 680×420, `icon_size=116`, `text_size=14`,
     `icon_locations = {"EPUB-chan.app": (170,160), "Applications": (510,160)}`,
     barras/sidebar/toolbar ocultas, `format=UDZO`, `filesystem=HFS+`.
3. `make_dmg.sh`: desmonta un volumen viejo `EPUB-chan` si existe, hace `cd` a
   `apps/epub_chan` y ejecuta `uvx --from dmgbuild dmgbuild -s dmg_settings.py
   "EPUB-chan" "$DMG"` (requiere `uvx`, ya usado por el proyecto; sin dependencias
   nuevas en `pyproject.toml`).
4. README/docs actualizados con el resultado y el requisito de `uvx`.

## Technical decision

- **dmgbuild en vez de AppleScript**: no necesita permisos de Automatización y sintetiza
  `.DS_Store`/alias/fondo; `dmgbuild` se descarga con `uvx` sin ensuciar el entorno del
  proyecto.
- **Fondo e icono propios**: mantiene la identidad «Del PDF al libro» (spec 44) y
  convierte la apertura del DMG en una pantalla de instalación clara de un vistazo.
- **`background@2x.png`** se compila a TIFF HiDPI por dmgbuild; se ve nítido en Retina.
- Sin cambios en la app, pipeline ni tests.

## Affected files

- `apps/epub_chan/make_dmg.sh`, `apps/epub_chan/dmg_settings.py`, `apps/epub_chan/dmg/*`.
- `apps/epub_chan/README.md`, `docs/uso.md`, `docs/arquitectura.md`.
- `specs/0.3.0/00-changelog.md`, `TODO.md`.

## Tests

1. `apps/epub_chan/make_dmg.sh` exit 0; el DMG resultante contiene
   `EPUB-chan.app`, `Applications -> /Applications`, `.background.tiff`, `.DS_Store` y
   `.VolumeIcon.icns`; la app conserva su firma ad-hoc.
2. Abrir el DMG en Finder: ventana de 680×420 con fondo crema 680×365, iconos centrados en sus bandejas con las etiquetas dentro, flecha y texto; el volumen muestra el icono de EPUB-chan; sin franja blanca inferior.
3. `uv run pytest -q` y `uv run ruff check .` limpios (sin cambios de código Python).

## Acceptance criteria

| # | Criterio | Cómo se mide | Esperado |
|---|---|---|---|
| 1 | Fondo y layout | abrir el DMG | Ventana 680×420 con fondo de marca, EPUB-chan a la izquierda y Applications a la derecha |
| 2 | Flecha/instrucción | revisión visual | Flecha coral entre ambos y texto «Arrastra EPUB-chan a Aplicaciones» |
| 3 | Icono de volumen | Finder/escritorio | El volumen usa el icono de EPUB-chan |
| 4 | App y symlink | montar y `ls -la` | `.app` firmado intacto + `Applications -> /Applications` |
| 5 | Sin regresión | `uv run pytest -q`, `uv run ruff check .` | Verde |

## Resultado (2026-12-31)

- `make_dmg.sh` usa `uvx --from dmgbuild dmgbuild`; `dmg_settings.py` con fondo,
  posiciones, icono de volumen y symlink; `dmg/background.svg` + PNG 1x/@2x.
- Primer montaje detectó que Finder dejaba una franja blanca abajo (el área de contenido era 680×365, no 420) y las etiquetas pisaban el borde de las bandejas; se rehizo el fondo a 680×365 con bandejas 190×190 e iconos en y=160, verificado por captura de la ventana. DMG regenerado (112 MB) y verificado al montar: `Applications -> /Applications`,
  `EPUB-chan.app` firmado, `.background.tiff`, `.DS_Store` y `.VolumeIcon.icns`.
- README/docs actualizados; `491 passed, 1 skipped` y `ruff` limpio.
