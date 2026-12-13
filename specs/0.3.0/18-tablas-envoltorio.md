---
code: "18"
title: "Tablas envoltorio 1×1 y 1×2 en cualquier orden"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-13
tags: [spec, sdd, tablas, docx, harem]
affected_files:
  - src/pdf_to_epub/core/docx/clean.py
  - tests/core/docx/test_clean.py
  - tests/core/test_pipeline.py
  - docs/arquitectura.md
  - docs/uso.md
  - docs/features.md
  - TODO.md
  - specs/0.3.0/00-changelog.md
---

# 18. Tablas envoltorio 1×1 y 1×2 en cualquier orden

## Purpose

Quitar las tablas que pdf2docx usa como **maquetación** y no como datos: tablas vacías de
cualquier forma, envoltorios 1×1 con imagen y marcos 1×2 en los que el texto y la imagen
están en cualquier orden. En Harem Bandit las **160 tablas** deben desaparecer sin perder
texto, imágenes ni estilos, y las tablas de datos (Isekai 525–630, Arcos, Incubus) deben
conservarse.

## Context

Baseline en `reports/spec-18/harem-tables-baseline.md` (commit `f5169cd`):

- **Harem** (185 p, 1 capítulo): 160 tablas top-level = **145 de 1×1** (111 vacías, 33 con
  texto+imagen, 1 solo imagen) + **15 de 1×2 con texto en la primera celda e imagen en la
  segunda**; además 49 tablas 1×1 anidadas vacías. La spec 10 solo aplana 1×2 con primera
  celda **vacía**, por eso estas 15 se quedan; las 1×1 nunca se tocaron.
- EPUB actual: 160 `<table>`; texto y chars idénticos si se aplana. Ninguna tabla lleva
  estilo; no hay datos tabulares reales en Harem.
- Corpus (19 libros, 2.580 tablas): Isekai 525–630 (72), Arcos 9/10/11, Soudouki e Incubus
  son **1×2 de datos** (texto en ambas) y deben conservarse. **Assassin** tiene 252 tablas
  1×1 con el texto repetido `ASSASSIN` (header): aplanarlas a ciegas metería ruido.
  Arcos 2–6 tienen ~1.988 tablas 2×2 **vacías** (deuda aparte; esta regla las limpiaría).
- Riesgos: tablas 1×1 reales con texto (NGNL/Isekai usan marcos de título), dibujos
  flotantes en celdas, celdas combinadas, tablas 1×3 de Imouto.

## Proposed change

### Extender `repair_false_tables` (`core/docx/clean.py`)

Se mantiene lo de la spec 10 (word-grid y marco 1×2 con primera celda vacía) y se añade,
en este orden:

1. **Eliminar tablas vacías** de cualquier forma (todas las celdas sin texto, sin imagen y
   sin tabla anidada): se borra la tabla entera. Incluye las 111 de Harem y las 2×2 de los
   Arcos. No se considera vacía una celda con dibujo flotante (`w:drawing`/`w:pict`).
2. **Desenvolver tablas 1×1 con contenido visual**: una fila × una columna que contenga
   imagen, dibujo o tabla anidada (con o sin texto) → los bloques de la celda pasan al
   cuerpo antes de la tabla, con copia profunda (estilos, runs, imágenes, tablas
   anidadas) y la tabla se elimina.
   - **No** se desenvuelve una 1×1 **solo de texto** (Assassin `ASSASSIN` ×252): se queda
     como está para no convertir headers repetidos en párrafos.
3. **Extender el marco 1×2 a cualquier orden**: si una celda está **vacía** y la otra
   tiene contenido, se mueve el contenido al cuerpo y se descarta la vacía. Si una celda
   tiene **imagen/dibujo** y la otra texto o bloques, se mueven **ambas** al cuerpo
   conservando el orden de las celdas (el texto y la imagen se conservan; solo desaparece
   la tabla). **No** se toca 1×2 con texto en ambas (datos) ni con imagen en ambas (dos
   ilustraciones lado a lado). Así Harem conserva sus 22 imágenes.
4. **Tablas de mobiliario de cualquier forma**: si **ninguna** celda tiene texto, no hay
   tabla anidada y **todas** las imágenes de la tabla están repetidas (cada `rel_id` con
   `count_image_references >= 5`, la señal de la 11), se elimina la tabla y sus logos.
   Cubre las 1×2 y las 2×2 de Arcos. Si alguna imagen es única/poco repetida (ilustración
   a doble página) o hay texto/datos, la tabla se conserva (p. ej. la 27×3 de Arco 2).
5. **Recursivo**: tras desenvolver, se vuelven a evaluar las tablas expuestas y las
   anidadas (las 49 1×1 vacías de Harem se eliminan).
- `--keep-tables` desactiva todo (comportamiento actual).
- `repaired_tables` sigue contando las tablas reparadas/eliminadas; el resumen no cambia.

### Tests y docs

- `tests/core/docx/test_clean.py`:
  - 1×1 vacía → eliminada; 1×1 texto+imagen → desarrollada conservando imagen y texto;
    1×1 solo texto → intacta; 1×1 con tabla anidada vacía → desarrollada y anidada
    eliminada.
  - 1×2 vacía+texto (spec 10) → texto al cuerpo; 1×2 **texto+imagen** y **imagen+texto**
    → **texto e imagen** al cuerpo en el orden de celdas, sin tabla; 1×2 texto+texto →
    intacta (datos); 1×2 imagen+imagen → intacta.
  - 2×2 solo con **logo repetido** → eliminada; 2×2 con arte único → conservada; 1×2 con
    dos logos repetidos → eliminada; 1×2 con dos ilustraciones distintas → intacta; mezcla
    (repetida + única) → intacta; 27×3 con datos → intacta; tabla con celdas combinadas
    vacías → eliminada; 1×3 de Imouto con datos → intacta.
  - `repair_tables=False`/`--keep-tables` → no cambia nada; contador correcto.
- `tests/core/test_pipeline.py`: `--keep-tables` conserva todas las tablas del fixture
  sintético (contenido + logos), sin reparación.
- Docs: `arquitectura.md` (sección Reparación de tablas), `uso.md` (qué se aplana),
  `features.md`, `TODO.md`, `changelog`.

## Technical decision

- **Eliminar vacías primero**: una tabla sin contenido no aporta nada y es el mayor volumen
  (111 de Harem, ~1.988 en Arcos); borrarla es seguro y barato.
- **1×1 solo si tiene contenido visual**: protege el caso Assassin (headers 1×1 de texto) y
  cualquier tabla real de una celda; los marcos de título con texto se quedan.
- **1×2 por “vacía + contenido” o “imagen + texto”**, no por posición: el marco original
  (vacía+texto) descarta solo la vacía; el invertido de Harem (texto+imagen) mueve ambas
  celdas y **conserva la imagen**. La tabla exterior solo aporta el borde.
- **Logos repetidos fuera**: las tablas sin texto cuyas imágenes se repiten son mobiliario
  (163 logos 170×170 en Harem, 366 2×2 en Arco 2); se eliminan. Las de ilustraciones
  distintas o con datos se conservan para no perder arte ni tablas reales.
- **Copiar bloques, no celdas**: se conservan párrafos, estilos, runs, imágenes y tablas
  anidadas; la tabla exterior solo aporta el borde, que no tiene estilo.
- **No inventar datos**: si ambas celdas tienen texto, es una tabla de datos y se conserva.

## Tests

Matriz (tab `tests`):

| Libro | Hoy | Objetivo |
| --- | --- | --- |
| Harem Bandit | 160 contenido + 163 logos, 2.667 párrafos, 264.894 chars, 22 imágenes | **0 tablas**; párrafos/chars/imágenes idénticos; 1 capítulo |
| Harem `--keep-tables` | 323 crudas (160 contenido + 163 logo) | **323** (desactiva toda reparación) |
| Isekai 525–630 | 72 tablas | **72** conservadas (datos 1×2); chars ±0,1 % (reflow 12/16) |
| Assassin | 252 1×1 `ASSASSIN` + 3 1×N | **255** conservadas (texto, no visual); chars ±0,1 % |
| NGNL / Myst / Tales | tablas/1×1 | sin cambios de estructuras ni nav |
| Arco 2 | 366 2×2 con logo + 1 27×3 de datos | **1** tabla (la 27×3); logos eliminados; texto/nav ±reflow |

- `uv run pytest -q` y `uv run ruff check .` limpios.
- Corpus slow: solo cambian los libros reconvertidos (Harem/Arco control); baseline
  regenerado y documentado; el resto 0 diffs.

## Acceptance criteria

| Caso | Esperado |
| --- | --- |
| Harem | 0 `<table>`; 2.667 párrafos, 264.894 chars, 22 imágenes; 1 capítulo; nav igual |
| Harem `--keep-tables` | 323 tablas crudas (160 contenido + 163 logo) |
| Isekai 525–630 | 72 tablas de datos intactas |
| Assassin | 255 tablas (252 1×1 de texto + 3 1×N) intactas |
| Arco 2 | 1 tabla de datos (27×3); 366 tablas de logo eliminadas |
| Vacías/mobiliario | Tablas vacías y de solo logos repetidos eliminadas; arte único conservado |
| Controles | Sin cambios de nav/párrafos/imágenes |

- `uv run pytest -q` y `uv run ruff check .` pasan.
- Fuera de alcance: tablas 1×3 de Imouto, headers multilínea de Assassin (deuda de la 02),
  tablas 2×N con datos de TOC, y reordenar contenido.

## No ejecutados / pendiente

- Regla no implementada; la matriz reconvertirá Harem, Isekai 525–630, Assassin y un Arco
  para verificarla. El resto del corpus no se reconvierte.
- Revisión visual de Harem (imágenes y texto fuera de tabla) y de Assassin (headers).
- Arcos 2–6 (~1.988 tablas 2×2 vacías): la regla las limpiaría, pero su reconversión
  completa queda fuera de esta matriz; se medirá un Arco como control.
