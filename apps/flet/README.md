# PDF a EPUB — app Flet (macOS Apple Silicon)

App de escritorio local que convierte PDF a EPUB reutilizando el pipeline Python de este
repositorio (`pdf_to_epub.core.pipeline.run_split`). No necesita servidor ni red.

## Desarrollo

```bash
cd apps/flet
uv sync
uv run flet run
```

La dependencia `pdf-to-epub` apunta al repositorio (`../..`) tanto en desarrollo
(`tool.uv.sources`) como en el build (`tool.flet.dev_packages`).

## Opciones de la UI

- Modo de capítulos: automático (recomendado), libro o web novel.
- Capítulos por parte (por defecto 100; `0` = sin trocear; el troceo tiene un margen de 30).
- Calidad de imagen (1–100).
- Portada automática y modo estricto de capítulos.

## Build para macOS (arm64)

```bash
cd apps/flet
uv run flet build macos --python-version 3.13 --arch arm64
```

Genera `build/macos/PDF a EPUB.app` (arm64, firmado ad-hoc: válido para este Mac). Flet toma
la arquitectura y la versión de Python también de `pyproject.toml` (`target_arch = "arm64"`,
`requires-python = ">=3.12,<3.14"`).

## DMG

```bash
apps/flet/make_dmg.sh
```

Crea `apps/flet/build/macos/PDF a EPUB.dmg` a partir del `.app`.

> Distribuir el `.app` a otros Macs exigiría firmarlo con Developer ID y notarizarlo
> (fuera del alcance de la spec 27).
