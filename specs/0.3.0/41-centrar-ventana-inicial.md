---
code: "41"
title: "Centrar la ventana inicial de EPUB-chan tras aplicar su tamaño"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-31
tags: [spec, sdd]
affected_files:
  - apps/epub_chan/src/main.py
  - docs/uso.md
  - docs/features.md
  - docs/arquitectura.md
  - specs/0.3.0/00-changelog.md
  - TODO.md
---

# 41 — Centrar la ventana inicial de EPUB-chan tras aplicar su tamaño

## Purpose

Hacer que la ventana de EPUB-chan se abra ya centrada en la pantalla al iniciar, en
lugar de aparecer centrada con el tamaño por defecto y desplazarse al aplicarse
`980×780`.

## Context

- `main.py` fija al arrancar:
  `page.window.width = 980`, `height = 780`, `min_width = 760`, `min_height = 600`.
- Flutter/Flet crea primero la ventana nativa con su tamaño por defecto (centrada);
  después aplica las propiedades de `page.window` enviadas desde Python. Al cambiar el
  tamaño, macOS conserva el origen superior izquierdo, así que la ventana deja de estar
  centrada (se ve el “salto” al abrir: primero centrada, luego redimensionada y
  desplazada).
- Flet 1.2.0 expone `await page.window.center()` (método async del control `Window`) y
  `await page.window.wait_until_ready_to_show()`; `ft.run(main)` acepta un `main`
  coroutine.

## Proposed change

1. En `apps/epub_chan/src/main.py`, cambiar `def main(page: ft.Page) -> None:` a
   `async def main(page: ft.Page) -> None:` (mismo cuerpo; los manejadores de eventos ya
   son sync/async independientes).
2. Al final de `main`, después de `page.add(...)`, esperar a que la ventana esté lista y
   centrarla:
   ```python
   await page.window.wait_until_ready_to_show()
   await page.window.center()
   ```
   (si `wait_until_ready_to_show()` no resuelve cuando la ventana ya está visible, usar
   `page.update(); await page.window.center()`; se validará en `flet run` y en `.app`).
3. Mantener `width=980`, `height=780`, `min_width=760`, `min_height=600` y el resto de la
   UI (spec 40) sin cambios.

## Technical decision

- **`window.center()` tras aplicar el tamaño** es la forma nativa de recalcular la
  posición con las dimensiones finales; no se calculan coordenadas a mano ni se depende
  del tamaño de pantalla.
- El cambio es mínimo y solo afecta al arranque de la ventana; no toca el pipeline, la
  cola ni el historial.

## Affected files

- `apps/epub_chan/src/main.py` — `main` async + `wait_until_ready_to_show`/`center`.
- `docs/uso.md`, `docs/features.md`, `docs/arquitectura.md`.
- `specs/0.3.0/00-changelog.md`, `TODO.md`.

## Tests

Verificación manual (debido a UI nativa):

1. `cd apps/epub_chan && uv run flet run`: la ventana aparece directamente a 980×780 y
   centrada en la pantalla, sin salto visible de tamaño/posición.
2. Rebuild `.app` y abrir `EPUB-chan.app` (cerrando cualquier instancia previa): misma
   comprobación; repetir cerrar/abrir 2–3 veces.
3. Redimensionar a mano por encima de 760×600 y volver a abrir: sigue abriendo centrada
   a 980×780.
4. `uv run pytest -q` y `uv run ruff check .` limpios.

## Acceptance criteria

| # | Criterio | Cómo se mide | Esperado |
|---|---|---|---|
| 1 | Ventana centrada al abrir | `flet run` y `.app` | 980×780 y centrada; sin desplazamiento tras el arranque |
| 2 | Tamaño mínimo intacto | redimensionar | No baja de 760×600; resto de UI sin cambios |
| 3 | Sin regresión | `uv run pytest -q`, `uv run ruff check .` | Verde; solo cambia el arranque de ventana |

## Resultado (2026-12-31)

- `apps/epub_chan/src/main.py`: `main(page)` ahora es `async`; tras `page.add(...)` se
  llama a `page.update()`, `await page.window.wait_until_ready_to_show()` y
  `await page.window.center()`. Tamaño 980×780 y mínimos 760×600 sin cambios.
- `uv run pytest -q` (`488 passed, 1 skipped`) y `uv run ruff check .` limpios; `.app` y
  `.dmg` regenerados; validación visual del centrado pendiente del usuario.
