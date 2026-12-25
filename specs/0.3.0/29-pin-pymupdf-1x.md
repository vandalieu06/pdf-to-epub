---
code: "29"
title: "Fijar PyMuPDF < 2 en CLI y app"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-25
tags: [spec, sdd]
affected_files:
  - pyproject.toml
  - uv.lock
  - apps/flet/pyproject.toml
  - apps/flet/uv.lock
  - apps/flet/README.md
  - docs/uso.md
  - docs/features.md
  - docs/arquitectura.md
  - specs/0.3.0/00-changelog.md
  - TODO.md
---

# 29 — Fijar PyMuPDF < 2 en CLI y app

## Purpose

Evitar que las versiones 2.x de PyMuPDF (que arrastran `onnxruntime`, `pymupdf-layout`,
`pymupdf4llm` y `networkx` sin usarlos) entren en la app o en la CLI: fijar
`pymupdf>=1.26.7,<2` para quedarse en la 1.28.2 que ya usa el proyecto raíz.

## Context

- El `uv.lock` raíz resolvía **pymupdf 1.28.2** (59 MB instalados), pero `apps/flet` resolvió
  por su cuenta **pymupdf 2.3** (109 MB) que arrastra `onnxruntime` (80 MB), `networkx` (9 MB),
  `pymupdf4llm` y `pymupdf-layout`. Nada de eso lo usa el pipeline (solo `pymupdf`/`fitz`).
- Efecto en el bundle: `.app` 456 MB y `.dmg` 227 MB.
- La API que usa el proyecto (`pymupdf.open`, `Page.get_text`, `Pixmap`, redacciones, `select`,
  `get_pixmap`, `get_toc`, `get_drawings`) es la de la rama 1.x; la CLI corre y pasa tests y
  corpus con 1.28.2.

## Proposed change

1. `pyproject.toml` raíz: `pymupdf>=1.26.7,<2`.
2. `apps/flet/pyproject.toml`: añadir `pymupdf>=1.26.7,<2` a `dependencies` (explícito para el
   build de Flet) y regenerar `uv.lock` (elimina `onnxruntime`, `pymupdf4llm`, `pymupdf-layout`,
   `networkx`, `tabulate`).
3. Rebuild de `EPUB-chan.app`/`.dmg` y verificación del bundle.

## Technical decision

- Un límite superior `<2` en lugar de pin exacto: mantiene parches 1.x y coincide con la
  versión que la CLI ya validaba (1.28.2); el lock fija la versión exacta en cada entorno.
- No se cambia de librería PDF: `pdf2docx` depende de PyMuPDF y la API usada es estable en 1.x.

## Tests / verificación

- `uv run pytest` = 461 passed + 1 skipped; `uv run ruff check .` limpio (raíz).
- `apps/flet`: `uv sync` instala pymupdf 1.28.2 (59 MB) y sin extras; build
  `flet build macos --python-version 3.13 --arch arm64 --yes --no-compile-packages` exit 0.
- Bundle: `.app` **304 MB** (antes 456), `.dmg` **142 MB** (antes 227); sitio de paquetes:
  `cv2` 66 MB, `pymupdf` 51 MB, sin `onnxruntime`/`pymupdf4llm`/`networkx`; `cv2/config.py`
  presente (lección de la corrección OpenCV); `pymupdf-1.28.2.dist-info` en el bundle.
- Arranque de humo de la app OK. Prueba funcional: el usuario.

## Acceptance criteria

| # | Criterio | Cómo se mide | Esperado |
|---|---|---|---|
| 1 | CLI con pymupdf 1.x | `uv.lock` raíz + tests | `pymupdf 1.28.2`, 461 tests verdes |
| 2 | App con pymupdf 1.x | `apps/flet/uv.lock` + build | 1.28.2, sin extras 2.x |
| 3 | Bundle más ligero | tamaño `.app`/`.dmg` | ~304 MB / ~142 MB |
| 4 | Conversión intacta | prueba manual del usuario | idéntica a antes |

## Resultado (2026-12-25)

- `pyproject.toml` y `apps/flet/pyproject.toml` con `pymupdf>=1.26.7,<2`; locks en 1.28.2;
  `apps/flet/uv.lock` sin `onnxruntime`, `pymupdf4llm`, `pymupdf-layout`, `networkx`, `tabulate`.
- `.app` 304 MB / `.dmg` 142 MB; app relanzada para prueba del usuario. Tests 461 + 1 skipped y
  ruff limpios. Nota: al hacer `uv sync` en raíz sin `--extra web` se desinstalaron fastapi/uvicorn;
  se restauró con `uv sync --extra web`.
