# EPUB-chan — app Flet para macOS (Apple Silicon)

**EPUB-chan** es una app de escritorio local que convierte PDF a EPUB reutilizando el pipeline
Python de este repositorio (`pdf_to_epub.core.pipeline.run_split`). No necesita servidor ni
red. Icono: libro abierto crema con hoja amarilla de esquina doblada sobre bermellón (`src/assets/icon.svg`, `icon.png` 1024×1024, spec 44).

## Desarrollo

```bash
cd apps/epub_chan
uv sync
uv run flet run
```

La dependencia `pdf-to-epub` apunta al repositorio (`../..`) tanto en desarrollo
(`tool.uv.sources`) como en el build (`tool.flet.dev_packages`).

## Estructura

```
src/
  main.py             bootstrap: ventana, fuente/tema y cableado de la UI
  app_logic.py        helpers puros (sin Flet), incluida la preferencia de tema
  theme_tokens.py     tokens M3 puros (Light/Dark, radios, espaciado, tipos, fuentes)
  conversion_worker.py worker de procesos (sin Flet)
  ui/theme.py         Theme/ColorScheme claro y oscuro, fuentes y ThemeMode
  ui/shell.py         AppShell: rail edge-to-edge + vista activa
  ui/components/      primitivos M3 reutilizables (re-exportados en __init__.py),
                      incluidos SettingsGroup/SettingsRow/ThemeSelector
  ui/pages/           HomePage (Inicio), HistoryPage (Historial) y SettingsPage (Ajustes)
  assets/             icon.png/svg y fonts/ (Manrope, Roboto, JetBrains Mono + OFL)
```

- **Tema**: claro/oscuro/sistema con tokens del canvas Doop `GCUIVhqfxd`; la preferencia
  se guarda en `~/Library/Application Support/EPUB-chan/settings.json`.
- **Fuentes**: TTF empaquetados como assets (`fonts/...`), sin descargas en ejecución; si
  falta un archivo se cae a la fuente del sistema.
- **Campos de Inicio**: wrappers `M3TextField`/`M3Dropdown` (relleno `surface-container-highest`,
  label estático, borde inferior 2 px) y `M3Checkbox` compuesto de ancho intrínseco; botones con
  `elevation=0`.
- Los módulos puros no importan Flet; las pruebas de UI usan `pytest.importorskip("flet")`.

## Opciones de la UI

- Modo de capítulos: automático (recomendado), libro o web novel.
- Capítulos por parte (por defecto 100; `0` = sin trocear; el troceo tiene un margen de 30).
- Calidad de imagen (1–100).
- Portada automática y modo estricto de capítulos.

## Build para macOS (arm64)

```bash
cd apps/epub_chan
uv run flet build macos --python-version 3.13 --arch arm64
```

Genera `build/macos/EPUB-chan.app` (arm64, firmado ad-hoc: válido para este Mac). Flet toma
la arquitectura y la versión de Python también de `pyproject.toml` (`target_arch = "arm64"`,
`requires-python = ">=3.12,<3.14"`). El icono sale de `src/assets/icon.png` (1024×1024 RGBA);
`icon.svg` es la fuente editable.

> **PyMuPDF**: dependencia fijada a `<2` (`pymupdf>=1.26.7,<2`, misma versión que la CLI:
> 1.28.2). Las 2.x arrastraban `onnxruntime`, `pymupdf-layout`, `pymupdf4llm` y `networkx`
> que no usamos; con el pin el `.app` baja de 456 a 304 MB y el `.dmg` de 227 a ~142 MB.

> **Importante**: el build lleva `--no-compile-packages` (`[tool.flet.compile] packages =
> false`). Con el `.pyc` de paquetes (valor por defecto), OpenCV (`cv2`, usado por `pdf2docx`)
> falla al importar porque su loader lee `cv2/config.py` del disco; sin compilar paquetes el
> `.py` está presente y funciona.

## DMG

```bash
apps/epub_chan/make_dmg.sh
```

Crea `apps/epub_chan/build/macos/EPUB-chan.dmg` con `dmgbuild` (vía `uvx`): fondo de marca,
icón `EPUB-chan` a la izquierda, `Applications -> /Applications` a la derecha con flecha,
icono de volumen propio y ventana de 680×420. Requiere `uv`/`uvx` (la primera vez descarga
dmgbuild).

> Distribuir el `.app` a otros Macs exigiría firmarlo con Developer ID y notarizarlo
> (fuera del alcance de la spec 27).
