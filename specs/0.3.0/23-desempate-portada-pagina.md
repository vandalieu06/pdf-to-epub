---
code: "23"
title: "Desempate de portada por página"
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

# 23 — Desempate de portada por página

## Purpose

Que, cuando dos imágenes de las páginas 1–3 son candidatas a portada y su puntuación es
prácticamente la misma, gane **la página más temprana** (la que el libro presenta primero),
en vez de la que resulta un poco más uniforme.

## Context

- En **World Project** hay dos full-page en p1–p3: p1 (`img_0000`, 2196×3056, área 1,001,
  std 72,3, con el título encima) y p2 (`img_0001`, 2192×3068, área 1,008, std 53,7, arte
  limpio). El selector elige **p2** (score 0,9974 vs 0,9960) porque `candidate_score` premia
  área/aspecto/resolución/texto y la uniformidad entra por `gray_std` vía el filtro.
- El usuario revisó el EPUB y espera **p1 como portada** (ilustración de portada) y que la
  ilustración limpia (p2) quede como primera imagen del cuerpo. Hoy están intercambiadas: la
  portada es p2 y p1 está en el front matter (`chapter_0000`).
- Baseline medido (`reports/spec-23/cover-baseline.md`, commit `b35bfdc`): 56 pares, portada
  resuelta en 51 (49 en p1, 2 en p2), **18 libros con ≥2 candidatas válidas** en p1–p3.
  Aplicando «página más temprana a ±0,05 de score» cambia **solo World Project**.
- **Haburare** está en p2 con una brecha de 0,078 (p1 0,6638 vs p2 0,7420): queda fuera de la
  tolerancia y no cambia, que es lo correcto (su p1 es una imagen peor).
- Fuera de alcance (deudas medidas en el baseline): 5 libros sin portada (Divine part01, DUAL
  801–850, Arco 6/9/10) y 11 EPUB DUAL con portada 300×400 anterior a la spec 09.

## Proposed change

En `core/cover.py`:

1. Nueva constante `SCORE_TIE_TOLERANCE = 0.05` junto a los pesos.
2. `select_candidate`: calcula los scores, toma el máximo y considera **empatados** todos los
   candidatos válidos cuyo score esté a menos de la tolerancia del máximo
   (`max_score - score <= SCORE_TIE_TOLERANCE`). Entre los empatados gana **la página más
   temprana** (y, a igual página, `file_name`, como hoy).
3. Nada más cambia: `is_cover_candidate` sigue filtrando (área, aspecto, lado corto,
   ocurrencia, `gray_std`), los pesos no se tocan, `--cover` externo mantiene prioridad y el
   render de portadilla (Trench) no se ve afectado.

## Technical decision

- Se mantiene el score como orden principal: la tolerancia solo evita que diferencias
  irrelevantes decidan el orden de dos páginas equivalentes. Un desempate «página primero»
  cambiaría Haburare (p1 peor) y no está justificado por la evidencia.
- La tolerancia se expresa como constante con docstring y se compara con el score **sin
  redondear** (hoy el `round(..., 3)` solo sirve para ordenar): 0,05 cubre con holgura la
  diferencia real de World Project (0,0014) y queda lejos de Haburare (0,0782).
- El intercambio portada/cuerpo no requiere código extra: la imagen elegida sale del cuerpo
  (mecanismo actual) y la otra se queda donde ya estaba (front matter).

## Affected files

- `src/pdf_to_epub/core/cover.py` — constante y desempate en `select_candidate`.
- `tests/core/test_cover.py` — casos de tolerancia, brecha grande y candidata única.
- `docs/features.md`, `docs/uso.md`, `docs/arquitectura.md` — documentar el desempate por
  página dentro de la tolerancia.
- `specs/0.3.0/00-changelog.md` y `TODO.md` — fila y estado.

## Tests

Unitarios (`tests/core/test_cover.py`), con candidatos sintéticos:

1. Dos candidatas en p1 y p2 con scores a 0,0014 → gana **p1**.
2. Dos candidatas con brecha 0,078 (tipo Haburare) → gana la de **mayor score** (p2).
3. Una sola candidata válida → sin cambios.
4. Empate exacto en la misma página → `file_name` como hoy.
5. Candidata p1 inválida (uniforme o área baja) y p2 válida → gana p2.

Verificación completa (tester, tras aprobación):

- `uv run pytest -q` y `uv run ruff check .`.
- Reconversión de **World Project** (`--force`): portada = `img_0000` (p1) y el cuerpo empieza
  con `img_0001` (p2) en el front matter; 15 imágenes en total (14 cuerpo + 1 portada); nav 8,
  spine y chars iguales; `--strict-chapters` exit 0.
- Controles: **Haburare** sigue en p2; reconversión de **Assassin** y **Tales 03** con portada
  sin cambios (p1).
- Corpus slow: cambio esperado solo en World Project (hash/nombre de portada; sin cambios de
  conteos); resto 0 diffs y 0 invariantes; baseline actualizado solo si el diff es ese.

## Acceptance criteria

| # | Criterio | Cómo se mide | Esperado |
|---|---|---|---|
| 1 | World Project usa p1 de portada | `cover.xhtml` + hash contra el PDF | `img_0000` (p1); p2 en el cuerpo como primera imagen |
| 2 | Sin pérdida ni duplicado | imágenes totales y del cuerpo | 15 totales (14 cuerpo + 1 portada), 0 duplicados nuevos |
| 3 | Haburare no cambia | EPUB de Haburare | portada en p2 (brecha 0,078) |
| 4 | Resto de portadas estables | baseline A (tabla) vs después | 49 en p1 y 2 en p2 → solo World Project pasa a p1 |
| 5 | Sin regresiones de estructura | corpus slow | 0 diffs salvo World Project; 0 invariantes |
| 6 | Suite y lint | `pytest -q`, `ruff check .` | Verde, sin nuevos skips |

## No ejecutados (al redactar esta spec)

- Conversiones, corpus y `pytest`: los hará el tester después de la aprobación.
- Los 5 libros sin portada (Divine part01, DUAL 801–850, Arco 6/9/10) y las 11 portadas DUAL
  300×400 pre-spec 09 no se tocan en esta spec; quedan como deuda medida.
- Revisión visual de portadas en el lector: la hará el usuario.

## Cómo verificarlo a mano

En el EPUB de World Project, la portada debe ser la ilustración **con el título** (PDF p1) y
la primera imagen del cuerpo, antes de `Personajes`, debe ser el arte limpio (PDF p2).
