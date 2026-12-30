---
code: "33"
title: "Opciones colapsables y autoocultas durante la conversión en EPUB-chan"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-30
tags: [spec, sdd]
affected_files:
  - apps/epub_chan/src/main.py
  - docs/uso.md
  - docs/features.md
  - specs/0.3.0/00-changelog.md
  - TODO.md
---

# 33 — Opciones colapsables y autoocultas durante la conversión en EPUB-chan

## Purpose

Dar prioridad a la cola durante la conversión: el panel «Opciones» pasa a ser un toggle
(mostrar/ocultar) y se colapsa automáticamente mientras hay trabajos en curso.

## Context

- En `apps/epub_chan/src/main.py`, `options_card` es un `Container` fijo con el título y los
  campos (modo, capítulos por parte, calidad, portada, estricto) siempre visibles. Ocupa
  buena parte de la ventana y resta altura a la cola.
- El usuario pidió ocultarlo tras un botón/toggle y que, al convertir, se oculte para que lo
  prioritario sea el listado.
- Hoy los controles de opciones no se deshabilitan durante la conversión (las opciones se
  leen al pulsar «Convertir» y los cambios no afectan al lote en curso).

## Proposed change

1. `options_card` conserva su cabecera como botón toggle **«Opciones»** con icono
   (`EXPAND_MORE`/`EXPAND_LESS`, el que corresponda) y un cuerpo con los campos actuales.
   - Estado inicial: expandido (como ahora).
   - Clic en la cabecera alterna visible/oculto del cuerpo y actualiza icono.
2. Al pulsar «Convertir»:
   - se recuerda si el cuerpo estaba expandido;
   - se colapsa el cuerpo y se deshabilita el toggle mientras `state["running"]` sea `True`;
   - la cola gana la altura libre.
3. Al terminar la conversión (bien o con errores): se rehabilita el toggle y se restaura el
   estado previo (expandido si lo estaba antes de convertir, colapsado si el usuario lo
   había colapsado).
4. Sin cambios en el significado de las opciones ni en `app_logic.py`.

## Technical decision

- Un único `ft.Column` interno (`options_body`) con `visible` controla el colapso; la
  cabecera sigue visible como botón, así el usuario siempre puede reabrirlo tras el lote.
- Deshabilitar el toggle durante la conversión evita cambios visuales accidentales; los
  campos dejan de estar accesibles mientras corre el lote y la cola queda como foco.

## Affected files

- `apps/epub_chan/src/main.py` — estructura de `options_card`, estado expandido y handler.
- `docs/uso.md`, `docs/features.md` — opciones colapsables/autoocultas.
- `specs/0.3.0/00-changelog.md`, `TODO.md`.

## Tests

- `uv run pytest -q` y `uv run ruff check .` limpios.
- Verificación manual con `cd apps/epub_chan && uv run flet run`:
  - el botón «Opciones» muestra/oculta el panel y cambia el icono;
  - al convertir con el panel abierto, se colapsa y la cola ocupa la altura;
  - al terminar, el toggle vuelve a estar activo y el panel recupera su estado previo;
  - si se había colapsado antes de convertir, sigue colapsado después.

## Acceptance criteria

| # | Criterio | Cómo se mide | Esperado |
|---|---|---|---|
| 1 | Toggle manual | clic en «Opciones» | Muestra/oculta el cuerpo y cambia el icono |
| 2 | Autoocultar al convertir | iniciar lote con panel abierto | Panel colapsado y toggle deshabilitado durante el lote |
| 3 | Restaurar al terminar | fin del lote | Toggle activo y estado previo restaurado |
| 4 | Sin regresión | `pytest -q`, `ruff check .` y conversión manual | Verde y opciones aplicadas igual |

## Resultado (2026-12-30)

- `options_card` usa `options_body` (Column de campos) y botón `TextButton` «Opciones» con
  icono `EXPAND_LESS`/`EXPAND_MORE`; `toggle_options` alterna visibilidad.
- `convert()` guarda `options_was_expanded`, colapsa el panel y deshabilita el toggle durante
  el lote; al terminar restaura el estado y rehabilita el toggle.
- Verificado: `uv run pytest -o addopts="" -q` = **468 passed, 1 skipped**, `ruff` limpio y
  smoke de UI con Flet 1.2.0 (toggle cambia visibilidad e icono). Prueba visual manual del
  colapso automático pendiente del usuario.

## Corrección posterior (2026-12-30)

- Botón «Opciones» más compacto: `height=32`, `ButtonStyle` con
  `visual_density=COMPACT`, `icon_size=16`, texto 13 y padding horizontal 8/vertical 2;
  la tarjeta reduce su padding a 8 y spacing a 8.
