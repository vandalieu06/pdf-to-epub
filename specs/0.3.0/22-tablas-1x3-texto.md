---
code: "22"
title: "Tablas 1×3 de texto partido"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-13
tags: [spec, sdd]
affected_files:
  - src/pdf_to_epub/core/docx/clean.py
  - tests/core/docx/test_clean.py
  - docs/features.md
  - docs/uso.md
  - specs/0.3.0/00-changelog.md
  - TODO.md
---

# 22 — Tablas 1×3 de texto partido

## Purpose

Que una tabla de 1 fila × 3 columnas que en realidad es **una frase partida** por pdf2docx
salga como párrafo de texto, sin tocar las tablas 1×3 de datos (perfiles de Assassin, menú de
Kanojo) ni las de varias filas.

## Context

- La spec 18 aplana envoltorios 1×1 y marcos 1×2 y deja las 1×3 intactas por prudencia; la 19
  solo toca 1×1 de header repetido. Las 1×3 quedaron como deuda.
- Inventario real del corpus (`reports/review/2026-12-13-1x3-portada.md`): **5 tablas 1×3**,
  4 de datos y 1 de texto partido.
  - **Datos**: Assassin `Maurey` (p47), `Capítulo XII: La Visitante Inesperada` (p168) y
    `Rey Randolf` (p250), todas con `['', 'Nombre', '']`; y Kanojo ga Harem… 1 (`CAP7…`) con
    `['2', '', 'descripción del plato']` e **imagen** en la celda central.
  - **Texto partido**: **Imouto 03**, `Capítulo 3: Tierra Santa`, PDF **p101**, celdas
    `['"He llegado────────────────────', '', '"']`: al concatenar las celdas se lee la frase
    completa y hay una marca de continuación (raya) más un cierre de comillas aislado.
- El usuario revisó el PDF y confirmó que ese contenido **debe ser texto**, no una tabla.
- La primera corrida de validación (`reports/spec-22/run-01.md`) **no desenvolvió** la tabla:
  la celda central lleva un `w:drawing` decorativo que el filtro de imágenes ya descarta del
  EPUB. Ajuste de alcance: los visuales **se conservan** al desenvolver (cada uno pasa a su
  propio párrafo), así no se pierde arte real y el mobiliario lo sigue limpiando el filtro.
- Riesgo a evitar: desenvolver un perfil o un menú convertiría una ficha en párrafo y
  cambiaría el diseño de libros que hoy están bien.

## Proposed change

Al final de `repair_false_tables` (tras las reglas 10/18 y antes de `_remove_repeated_headers`),
añadir una regla **conservadora** para tablas 1×3:

1. Solo 1 fila × 3 columnas, sin `gridSpan`/`vMerge` y sin tabla anidada. Si hay tabla anidada
   → no se toca. Los visuales (`w:drawing`/`w:pict`/`w:object`) **no bloquean**: al desenvolver
   se conservan como párrafos propios, en el orden de las celdas.
2. Al menos **2 celdas no vacías**.
3. La concatenación de las celdas no vacías (en orden) debe parecer **una sola frase con marca
   de continuación**: la primera celda no vacía termina en raya/guion (`─`, `—`, `–`, `-`) o en
   palabra incompleta, **o** la última celda no vacía es solo puntuación (`"`, `”`, `.`, `…`).
4. Si las celdas no vacías son valores cortos e independientes (≤2 palabras, p. ej. un nombre)
   o no se cumple (3) → **no se toca** (caso ambiguo = conservar). Tabla con `tblStyle` no vacío
   → no se toca.
5. Al desenvolver: la tabla se reemplaza por el texto concatenado (preservando orden y `rPr` de
   los runs) más un párrafo por visual, en el orden de las celdas; se elimina la tabla.
   `repaired_tables` suma 1.
6. `--keep-tables` sigue siendo no-op (ni esta regla ni las anteriores se ejecutan).

## Technical decision

- Se implementa como regla local en `core/docx/clean.py`, en el mismo bucle de
  `repair_false_tables`, reutilizando los helpers existentes (`_cells`, `_cell_has_visual`,
  `_nested_tables`, `_replace_table_with_paragraph`, `_remove_table`) en lugar de un nuevo
  módulo: el criterio depende de la forma de la tabla y de su estilo, igual que 18/19.
- El discriminador es **positivo** (exige marca de continuación) y no “todo lo que no es dato”:
  ante la duda se conserva la tabla. Así el corpus solo puede cambiar donde hay una frase
  partida demostrable.
- No se toca `split_chapters`, validación ni corpus; el cambio de métricas de Imouto 03 es
  consecuencia del contenido, no una exención.

## Affected files

- `src/pdf_to_epub/core/docx/clean.py` — regla 1×3 + conteo en `repaired_tables`.
- `tests/core/docx/test_clean.py` — casos unitarios (texto partido, nombre, imagen, estilo,
  `--keep-tables`).
- `docs/features.md`, `docs/uso.md` — dejar de listar las 1×3 como deuda y explicar el criterio.
- `specs/0.3.0/00-changelog.md` y `TODO.md` — fila y estado.

## Tests

Unitarios (`tests/core/docx/test_clean.py`):

1. 1×3 con celdas `['"He llegado────', '', '"']` → 0 tablas y 1 párrafo con el texto completo.
2. 1×3 con `['', 'Maurey', '']` → tabla intacta.
3. 1×3 con un `w:drawing` decorativo en la celda central y marca de continuación → se
   desenvuelve y **el drawing se conserva** en un párrafo propio.
4. 1×3 con imagen y **sin** marca de continuación → tabla intacta (no se mueve arte).
5. 1×3 con `tblStyle` no vacío → tabla intacta (no arriesgar estilo).
6. 1×3 con celdas de texto independiente corto → intacta.
7. `--keep-tables`: documento sin cambios.

Verificación completa (tester, tras aprobación):

- `uv run pytest -q` y `uv run ruff check .`.
- Conversión de **Imouto 03** y **Assassin** (control) con `--force` a `output/`.
- A/B de Imouto 03: el EPUB pre-fix de `run-01` (mismo código, regla inactiva) contra el nuevo;
  el delta debe ser **solo la tabla** (tables 1→0, texto como párrafo, mismas imágenes).
- Corpus (`PDF_TO_EPUB_CORPUS=1 pytest -q -m slow`): Imouto 03 cambia (`tables 1→0` y el
  arrastre de párrafos/chars de la reconversión ya visto en `run-01`: 3.047→3.074 párrafos,
  261.188→261.161 chars); el resto 0 diffs.

## Acceptance criteria

| # | Criterio | Cómo se mide | Esperado |
|---|---|---|---|
| 1 | La 1×3 de Imouto 03 desaparece | EPUB de Imouto 03 | 0 tablas 1×3; el texto de las celdas sale como párrafo |
| 2 | No se pierde texto ni arte | `squash_text` celdas vs párrafo; imágenes del DOCX/EPUB | Texto idéntico salvo separadores; el visual decorativo se conserva en el DOCX (y el filtro lo descarta del EPUB como antes) |
| 3 | Perfiles de Assassin intactos | EPUB de Assassin | 3 tablas 1×3; nav 21; chars 354.116 |
| 4 | Kanojo ga Harem… 1 intacta | EPUB (si existe) | 1×3 con imagen sigue siendo tabla |
| 5 | Sin regresiones de estructura | corpus slow | 0 diffs salvo Imouto 03 (`tables 1→0` + arrastre de reconversión), 0 invariantes |
| 6 | Suite y lint | `pytest -q`, `ruff check .` | Verde, sin nuevos skips |

## No ejecutados (al redactar esta spec)

- Conversiones, corpus y `pytest`: no ejecutados; los hará el tester después de la aprobación.
- Kanojo ga Harem… 1: su PDF no está en `data/pdfs/test-books/`; solo hay evidencia del EPUB
  existente.

## Cómo verificarlo a mano

En el EPUB de Imouto 03, buscar `He llegado` en el capítulo **`Capítulo 3: Tierra Santa`**
(PDF p101): debe leerse como texto corrido y no como tabla.
