---
code: "20"
title: "Etiquetas de sección sin falsos positivos"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-13
tags: [spec, sdd, capitulos, patrones, etiquetas]
affected_files:
  - src/pdf_to_epub/core/pdf/chapters.py
  - tests/core/pdf/test_chapters.py
  - docs/arquitectura.md
  - docs/uso.md
  - docs/features.md
  - TODO.md
  - specs/0.3.0/00-changelog.md
---

# 20. Etiquetas de sección sin falsos positivos

## Purpose

Evitar que una **frase** que empieza por una etiqueta (`Personajes…`, `Cortesía…`) se
convierta en capítulo. En Assassin, `personajes principales geniales e insensibles.` (nota
del autor, p252) crea una entrada de outline falsa: EPUB 21 nav vs 22 del outline y
`validation` la marca missing. Debe quedar en 21, conservando todas las etiquetas reales
del corpus (World Project, Haburare, Arcos, Descent, DUAL…).

## Context

Baseline en `reports/spec-20/label-baseline.md` (commit `f5f21e4`):

- **Assassin p252**: línea falsa `personajes principales geniales e insensibles.`,
  y0 **32,83 %**, 13,92 pt (tamaño de cuerpo), no bold, 46 chars, `prior_body` 554. Pasa
  porque `_pattern_gate` tiene un atajo: si `_LABEL_RE` casa y la línea mide ≤70, devuelve
  `True` **antes** de mirar bold/tamaño/página. No es `page_chars < 120` ni una línea
  grande: es el atajo de etiqueta.
- La etiqueta real de esa página es `Palabras Del Autor` (y 13,1 %, 16,08 pt, bold); la
  frase queda como párrafo `Normal` de la nota en `chapter_0021`.
- Corpus (56 PDFs, 85 líneas de etiqueta, 22 libros con entradas): **solo 2 falsas**:
  Assassin p252 y **Tales 01 p119** (`Personajes como si…`, y 18,9 %, cuerpo, no bold,
  `prior_body` 433).
- Reales que hay que conservar: World Project `Personajes`/`Cortesía`, Haburare `Extra 1/2`
  y `Epílogo` (18 pt bold), Arco 5 `Extra: Kimberley…` (y 33,5 %, bold), Descent y DUAL
  `Sinopsis` (y 24–27 %, bold/outline), NGNL/Myst/Incubus. Un corte por `y ≤ 20 %` perdería
  Sinopsis (24–27 %) y Extra (33,5 %): la señal no es solo la posición.
- Efecto esperado: **Assassin 22→21** (nav 21, 0 missing) y **Tales 01 8→7** (mismo bug;
  el texto se queda en el capítulo anterior); el resto sin cambios.

## Proposed change

### En `core/pdf/chapters.py` (`_read_patterns` / `_pattern_gate`)

- Clasificar la línea candidata en:
  - **Etiqueta sola (bare)**: el texto es una etiqueta (`_LABEL_RE`), opcionalmente con
    ordinal 1–3, y fin de línea o un separador `: | · – — .` seguido de subtítulo
    (`Extra: Kimberley…`, `Sinopsis`). Se acepta con el guard actual:
    `bold` **o** `size >= body * 1.10` **o** `page_chars < 120` **o** `prior_body == 0`.
  - **Etiqueta-frase**: tras la etiqueta viene directamente una palabra sin separador
    (`Personajes principales…`, `Personajes como si…`). **Se rechaza** salvo que sea
    claramente un título: `bold` o `size >= body * 1.10`, **y** `y0 <= 20 %`, **y**
    `prior_body < 50`.
- Calcular `prior_body` en `_read_patterns`: caracteres de cuerpo (tamaño < body*1.2, fuera
  de bandas) **por encima** de la línea candidata en la misma página. Barato y local.
- El atajo `len(text) <= _MAX_LABEL_CHARS` deja de devolver `True` por sí solo; solo se
  aplica dentro de la rama bare con el guard.
- No cambia la detección de outline, tipografía ni el resto de patrones (`Capítulo N`,
  `C1 - …`, `Parte N`, etc.).

### Tests y docs

- `tests/core/pdf/test_chapters.py`:
  - PDF sintético con nota: `Personajes principales…` (cuerpo, y 33 %, prior_body alto) →
    no es capítulo; `Palabras Del Autor` (bold, top) → sí.
  - `Personajes` (bare, top, cuerpo) → capítulo; `Personajes` con `prior_body=0` → capítulo;
    `Extra: Kimberley` bold y 33 % → capítulo; `Sinopsis` bold 25 % → capítulo;
    `Personajes como si…` no bold 19 % → no.
  - `Prólogo`/`Epílogo` altos y bold → capítulos; `Extra 1`/`Extra 2` → capítulos.
  - No tocar TOC (`is_toc_page`) ni `Capítulo N`.
- Docs: `arquitectura.md` (patrones/etiquetas), `uso.md` (qué cuenta como sección),
  `features.md`, `TODO.md`, `changelog`.

## Technical decision

- **Estructura, no posición**: bajar a `y ≤ 20 %` perdería Sinopsis (24–27 %) y Extra
  (33,5 %); la diferencia entre etiqueta y frase es morfológica (separador/subtítulo).
- **Etiqueta-frase solo con señales fuertes**: bold/tamaño + top 20 % + sin cuerpo previo;
  así se conservan títulos-frase reales y se rechazan frases del cuerpo.
- **`prior_body` local**: mide si la etiqueta abre la página (título de sección) o está
  enterrada en una nota; no requiere mapa de páginas ni heurísticas globales.
- **Sin tocar el margen ni la limpieza de PDF**: el problema es la selección de patrones,
  no la banda de headers.
- **Tales 01 8→7**: es el mismo falso positivo; se acepta el cambio de nav y se valida que
  el texto sigue en el capítulo anterior (chars ±0).

## Tests

Matriz (tab `tests`):

| Libro | Hoy | Objetivo |
| --- | --- | --- |
| Assassin | outline 22, nav 21, 1 missing | **outline 21, nav 21, 0 missing**; texto/chars/imágenes iguales |
| Tales 01 | nav 8 | **nav 7** (sin `Personajes como si…`), chars ±0,1 %, capítulos 7 |
| Volumen World Project | 9/8 | `Personajes`/`Cortesía` intactos |
| Haburare | 10/9 | `Extra 1/2`, `Epílogo` intactos |
| Arco 5 / Descent / DUAL | sinopsis/extra | `Extra: Kimberley`, `Sinopsis` intactos |
| Resto del corpus | — | 0 etiquetas falsas nuevas; baseline regenerado; slow 0 diffs |

- `uv run pytest -q` y `uv run ruff check .` limpios.
- Corpus slow: solo Assassin y Tales 01 cambian (nav/outline); validación de Assassin sin
  missing; 0 diffs contra el baseline nuevo.

## Acceptance criteria

| Caso | Esperado |
| --- | --- |
| Assassin | outline 21, nav 21, 0 `missing`; texto 354.116 chars, 14 imágenes, 3 tablas |
| Tales 01 | nav 8→7; texto íntegro (chars ±0,1 %), capítulos 7 |
| World Project / Haburare / Arco 5 / Descent / DUAL | etiquetas reales intactas (mismos nav) |
| Etiqueta-frase falsa | No se convierte en capítulo |
| Etiqueta bare real | Se conserva (top, bold, tamaño o sin cuerpo previo) |

- `uv run pytest -q` y `uv run ruff check .` pasan.
- Fuera de alcance: recuperar capítulos de Harem, tablas 1×3 de Imouto, Imouto `Epílogo`
  duplicado, TOC anidado y OCR.

## No ejecutados / pendiente

- Regla implementada y validada; la matriz reconvirtió Assassin y Tales 01 y midió los
  controles (World Project, Haburare, Arco 5 y DUAL).
- Corpus baseline regenerado: 204.910 B sha `58e74b66…`, slow 0 diffs; 415 tests + 1
  skipped y ruff limpios.
- Revisión visual de la nota del autor de Assassin y del capítulo 4 de Tales 01.
- Deudas nuevas: World Project `Personajes` sale vacío con `--strict-chapters`
  (`empty_chapter`) y `Cortesía` es stub; Imouto `Epílogo` duplicado. `Personajes` en TOC o
  subtítulos separados por espacio quedan como riesgo documentado.
