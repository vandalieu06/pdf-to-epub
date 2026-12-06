---
code: "08"
title: "Jerarquía L2: capítulos anidados bajo un capítulo"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-06
tags: [spec, sdd, capitulos, outline, l2]
affected_files:
  - src/pdf_to_epub/core/pdf/chapters.py
  - src/pdf_to_epub/core/text.py
  - tests/core/pdf/test_chapters.py
  - tests/core/test_text.py
  - docs/arquitectura.md
  - docs/features.md
  - TODO.md
  - specs/0.3.0/00-changelog.md
---

# 08. Jerarquía L2: capítulos anidados bajo un capítulo

## Purpose

Recuperar los capítulos que el outline del PDF declara como **nivel 2** pero que en
realidad son capítulos completos, sin convertir en capítulos las subpartes legítimas
(`Parte N`, `1. Título`, relatos cortos).

## Context

`DUAL CULTIVATION 801- 850.pdf` tiene 50 capítulos reales (801–850), pero su outline los
declara en dos niveles:

- 11 entradas level 1: `Cultivación Dual – Capítulo 801…` hasta `…811`.
- 39 entradas level 2: `Capítulo 812…` hasta `…850`, colgando de 811.

No son subapartados: cada una tiene su página y su contenido. El pipeline actual solo lee
level 1 (`_read_outline`), así que produce **12 spine / 11 nav** (front matter + 801–811) y
el capítulo 811 absorbe los 39 capítulos restantes (~246.000 caracteres frente a ~6.000 de
un capítulo normal). No se pierde texto, pero se pierde navegación y se rompe el troceado.

El resto del corpus con L2 no tiene este problema: Tres Cuerpos usa `1. …`/`2. …`, NGNL
usa `Parte N` y My Daughter usa títulos de relatos. Ninguno empieza por `Capítulo N`.

## Proposed change

1. **Promover L2 de capítulo (`core/pdf/chapters.py`)**
   - Al recorrer el outline, recordar el último level-1 (padre).
   - Si una entrada level 2 cumple **todas** estas condiciones, se trata como level 1:
     - su título empieza por `Capítulo`/`Chapter`/`Cap N`;
     - el padre level-1 también empieza por `Capítulo`/`Chapter`/`Cap N`.
   - Se conserva el orden, la página y la normalización de título de la spec 07; se
     deduplica por `(page, squash(title))`.
   - **No** se promueven L2 cuyo título es `Parte N`, numerado (`1. …`) o un título de
     relato, ni L2 colgando de `Parte`/`Arco`/`Volumen`/portada. Esos siguen fuera del
     troceado L1 (TOC anidado queda para otra spec).
   - La promoción se hace antes del refinamiento de la spec 07 (patrones y entradas
     agrupadas), de modo que 812–850 siguen pasando por `_read_patterns` y el anclaje
     normal.

2. **Normalización de `Capítulo N:` sin subtítulo (`core/text.py`)**
   - `normalize_title()` quita el `:` final cuando el título es solo etiqueta + número
     (`Capítulo 826:` → `Capítulo 826`). No afecta a títulos con subtítulo.

3. **Documentación y roadmap**
   - `docs/arquitectura.md`: regla de promoción L2 y su límite (no es TOC anidado).
   - `docs/features.md`: recuperación de capítulos L2 bajo un capítulo.
   - `TODO.md`: nueva 08 completada y renumeración del roadmap:
     - 09 portada automática (antes 08)
     - 10 tablas 1×2 (antes 09)
     - 11 imágenes (antes 10)
     - 12 reflujo (antes 11)
     - 13 validación/chunking (antes 12)
     - 14 títulos-imagen (antes 13)
     - 15 regresión (antes 14)
   - Actualizar las referencias cruzadas “Depende de” del roadmap.

## Technical decision

- **Promoción conservadora.** Solo se promueven L2 que son capítulos por título y cuyo
  padre también es un capítulo. Así se recupera DUAL sin convertir `Parte N` (NGNL) ni
  `1. …` (Tres Cuerpos) en capítulos falsos.
- **Sin TOC anidado todavía.** No se añade `level` a `Chapter` ni un nav de dos niveles;
  los capítulos promovidos quedan planos, como el resto. Un TOC anidado real (partes con
  capítulos hijos) es una spec posterior.
- **Sin cambios en el anclaje.** Al ser level 1, `inject_missing_headings` y
  `split_chapters` funcionan igual que con 801–811; no hace falta tocar el DOCX splitter.
- **Riesgo controlado.** El corpus solo tiene un caso con L2 `Capítulo N` (DUAL 801–850);
  los controles confirman que Tres Cuerpos, NGNL, My Daughter y Poison no cambian.

## Affected files

- `src/pdf_to_epub/core/pdf/chapters.py`
- `src/pdf_to_epub/core/text.py`
- `tests/core/pdf/test_chapters.py`, `tests/core/test_text.py`
- `docs/arquitectura.md`, `docs/features.md`, `TODO.md`
- `specs/0.3.0/00-changelog.md`

## Tests

- Outline sintético: L1 `Capítulo 1` + L2 `Capítulo 2`/`Capítulo 3` → tres capítulos.
- L2 `Parte 1` bajo L1 `Capítulo 1` → no se promueve.
- L2 `1. Subparte` bajo L1 `Primera parte` → no se promueve.
- L2 `Capítulo 2` bajo L1 `Parte 1` → no se promueve.
- `Capítulo 826:` → `Capítulo 826`.
- Los tests de la 07 (patrones, agrupados, front matter) siguen pasando.
- `uv run pytest -q` y `uv run ruff check .`.

## Acceptance criteria

- **DUAL 801–850**: **51 spine / 50 nav**; aparecen 812–850 como capítulos, sin
  duplicados; el capítulo 811 vuelve a un tamaño normal (<15.000 caracteres de texto).
- **Controles sin regresión**: Tres Cuerpos 7/6, NGNL01 8/7, NGNL08 7/6, My Daughter 19/18,
  Myst 102/101, Haburare 10/9, Trench 43/43.
- **Otros DUAL**: 1–100…751–800 y 851–900 mantienen sus conteos (101/100 o 51/50).
- `uv run pytest -q` y `uv run ruff check .` pasan.
- Fuera de alcance: TOC anidado de partes/subpartes, L2 bajo `Parte N`, títulos-imagen.
