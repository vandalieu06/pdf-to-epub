---
code: "24"
title: "Portada renderizada para imagen p1 de baja resolución"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-13
tags: [spec, sdd]
affected_files:
  - src/pdf_to_epub/core/cover.py
  - tests/core/test_cover.py
  - docs/features.md
  - docs/uso.md
  - docs/arquitectura.md
  - specs/0.3.0/00-changelog.md
  - TODO.md
---

# 24 — Portada renderizada para imagen p1 de baja resolución

## Purpose

Que un libro cuya página 1 **sí tiene la portada** pero el asset embebido es de baja
resolución (300×400, típico de los DUAL) salga con portada renderizando la página 1, en vez de
quedarse sin portada. Los libros que no tienen ninguna ilustración en p1–p3 siguen sin portada:
no se inventa una.

## Context

- `is_cover_candidate` exige `short_side >= MIN_SHORT_SIDE` (350). Los 12 volúmenes DUAL tienen
  en p1 una imagen de **300×400** con `area_ratio` 1,03, `occ` 1 y 9 chars de texto: es la
  portada, pero el asset es de baja resolución y se rechaza.
- 11 de esos EPUB conservan una portada 300×400 generada **antes** de la spec 09; al reconvertir
  con el código actual **desaparecería** (no hay candidata y `_render_cover` exige una portadilla
  tipográfica con título ≥36 pt, que estos libros no tienen). DUAL 801–850 ya está sin portada.
- Divine part01 también tiene p1 de **300×439** (área 1,0, 23 chars) y sale sin portada.
- El usuario confirmó que **renderizar p1 es aceptable aunque el asset sea de 300 px**, y que en
  los Arco (sin ilustración de portada en p1–p3) lo correcto es **no tener portada**.
- Arco 6/9/10 no tienen ninguna full-page en p1–p3: fuera de alcance por decisión del usuario.
- Baseline: `reports/spec-23/cover-baseline.md` (51 con portada, 5 sin portada).

## Proposed change

En `core/cover.py`:

1. `resolve_cover` pasa las `pdf_images` a `_render_cover` (hoy solo recibe `pdf_path` y
   `signals`).
2. `_render_cover` renderiza la página 1 (`RENDER_PAGE`, 150 dpi, `cover_render.png`) si se
   cumple **cualquiera** de estas dos condiciones:
   - **Portadilla tipográfica** (comportamiento actual): `title_size >= RENDER_MIN_TITLE_SIZE`
     y `text_chars <= RENDER_MAX_TEXT_CHARS`.
   - **Imagen de portada de baja resolución**: existe en el PDF una imagen en p1 con
     `area_ratio >= 0.8`, aspecto válido (`MIN_ASPECT`–`MAX_ASPECT`) y `short_side <
     MIN_SHORT_SIDE`, y la página tiene `text_chars <= RENDER_MAX_TEXT_CHARS`.
3. Nada más cambia: candidatos válidos, tolerancia de desempate (spec 23), `--cover` externo,
   `--keep-docx-images` (`allow_pdf_only=False`) y el filtro de imágenes siguen igual.
4. Sin imagen en p1–p3 (Arco 6/9/10) → sin portada, como ahora.

## Technical decision

- Se reutiliza el render existente (`render_page`, 150 dpi, PNG) en lugar de aceptar el asset de
  300 px: el render da una portada legible (1275×1650) y no obliga a bajar `MIN_SHORT_SIDE`, que
  protege de banners y miniaturas en todo el corpus.
- La condición nueva exige que la imagen esté **en la página 1** y ocupa la página: así no se
  renderiza una portada por una imagen pequeña de p2/p3 ni por una franja.
- Es un fallback: solo se evalúa cuando **no hay ninguna candidata válida**, igual que el render
  de portadilla de la spec 09.

## Affected files

- `src/pdf_to_epub/core/cover.py` — `_render_cover` recibe `pdf_images`; segunda condición.
- `tests/core/test_cover.py` — casos de baja resolución, sin imagen, texto largo y aspecto malo.
- `docs/features.md` (portada), `docs/uso.md`, `docs/arquitectura.md` (flujo de portada).
- `specs/0.3.0/00-changelog.md` y `TODO.md`.

## Tests

Unitarios (`tests/core/test_cover.py`):

1. p1 con imagen 300×400 full-page y página con 9 chars → render de p1.
2. p1 sin ninguna imagen (Arco 10) → `None` (sin portada).
3. p1 con imagen pequeña pero **no** full-page (área <0,8) → `None`.
4. p1 con imagen de baja resolución y texto largo en la página (>700 chars) → `None`.
5. Portadilla tipográfica de Trench → render como hoy (no regresión).
6. Candidata válida en p1 → gana la candidata, sin render (no regresión).

Verificación completa (tester, tras aprobación):

- `uv run pytest -q`, `uv run ruff check .`.
- Reconversión de los **12 DUAL** y de **Divine part01** con `--force` en `output/`:
  `cover_render.png` presente, portada = p1 renderizada, sin pérdida de imágenes del cuerpo,
  nav/spine/chars iguales al baseline.
- Control: **Arco 6/9/10** siguen sin portada; **Trench** sigue con su render; **World Project**
  y **Haburare** con portada de asset sin cambios (spec 23).
- Corpus slow: diffs esperados solo en los libros que ganan portada; resto 0 diffs y 0
  invariantes.

## Acceptance criteria

| # | Criterio | Cómo se mide | Esperado |
|---|---|---|---|
| 1 | DUAL con imagen p1 de 300 px gana portada | `cover.xhtml` + media type | `cover_render.png` (PNG 1275×1650), `source=render` |
| 2 | Divine part01 gana portada | idem | render de p1 |
| 3 | Arcos sin imágenes no inventan portada | EPUB Arco 6/9/10 | sin `cover.xhtml`, como hoy |
| 4 | Sin regresión en portadas válidas | World Project, Haburare, Trench, Assassin, Tales 03 | idénticas al baseline de la 23 |
| 5 | Sin regresión de estructura | corpus slow | 0 diffs salvo los libros que ganan portada; 0 invariantes |
| 6 | Suite y lint | `pytest -q`, `ruff check .` | Verde, sin nuevos skips |

## No ejecutados (al redactar esta spec)

- Conversiones y corpus: los hará el tester; la reconversión de los 12 DUAL + Divine part01 es
  la matriz de esta spec.
- Arco 6/9/10 quedan sin portada por decisión del usuario (no hay ilustración de portada).
- Revisión visual de las portadas renderizadas: la hará el usuario en su lector.

## Cómo verificarlo a mano

En cualquier DUAL reconvertido, la portada debe verse como la página 1 del PDF (legible, no la
miniatura de 300 px). En Arco 6/9/10 no debe aparecer portada.
