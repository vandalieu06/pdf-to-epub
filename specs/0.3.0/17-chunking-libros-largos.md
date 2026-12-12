---
code: "17"
title: "Salida por partes para libros largos"
project: "pdf-to-epub"
status: completed
version: "0.3.0"
date: 2026-12-12
tags: [spec, sdd, chunking, partes, libros-largos]
affected_files:
  - src/pdf_to_epub/core/chunk.py
  - src/pdf_to_epub/core/pipeline.py
  - src/pdf_to_epub/core/config.py
  - src/pdf_to_epub/core/models.py
  - src/pdf_to_epub/core/corpus.py
  - src/pdf_to_epub/core/metrics.py
  - src/pdf_to_epub/cli.py
  - src/pdf_to_epub/web/jobs.py
  - tests/core/test_chunk.py
  - tests/core/test_pipeline.py
  - tests/core/test_metrics.py
  - tests/test_cli.py
  - docs/arquitectura.md
  - docs/uso.md
  - docs/features.md
  - TODO.md
  - specs/0.3.0/00-changelog.md
---

# 17. Salida por partes para libros largos

## Purpose

Convertir un libro largo en **EPUB independientes de ≤100 capítulos por defecto** (p. ej.
Divine 400 → 4 EPUB de 100). Es el comportamiento por defecto: si el usuario quiere una
sola salida (sabemos que no es lo mejor para libros largos) debe pedirlo con `--no-split`.
Sin refactorizar el pipeline: cada parte es una conversión normal sobre una rebanada del
PDF, cortada en inicio de capítulo. Los libros ≤100 capítulos siguen saliendo como un
único EPUB con el nombre de siempre.

## Context

Baseline en `reports/spec-17/chunk-baseline.md`:

- **Divine**: 1.551 p, 401 starts, 0 páginas compartidas, 0 huecos/solapes, mediana 4 p por
  capítulo (máx 10); 18 p antes del primer capítulo; último en p1.548. Conversión completa:
  236,6 s, RSS ~2,5 GB.
- 3 partes naturales 134/134/133 o 4 partes de 100 capítulos: páginas alineadas a los
  starts; slice p1–535 convertido en **78,1 s / 1,19 GB**, 134/134 títulos idénticos,
  0 duplicados, 1 imagen.
- **Myst** también es largo (1.420 p, 101 capítulos); el resto del corpus está por debajo
  (siguiente: Descent C001–100, 1.054 p).
- 8/56 libros tienen 2–3 capítulos por página: un corte por capítulo debe agrupar los que
  comparten página.
- La 13 valida cobertura/numeración por conversión; en partes, cada una se valida con su
  propio rango y el plan garantiza que no se pierde ningún capítulo entre partes.
- Un EPUB fusionado exigiría refactorizar `prepare`/`build_epub` y deduplicar assets entre
  partes. El coste/riesgo no compensa: el usuario quiere un máximo por salida y acepta
  varios ficheros.

## Proposed change

### 1. Planificación y rebanadas (`core/chunk.py`, nuevo)

- `ChunkRange(index, first_page, last_page, first_chapter, last_chapter,
  chapter_count)`.
- `plan_chunks(pdf_path, *, max_chapters=100, max_pages=0) -> list[ChunkRange]`:
  1. `read_pdf_chapters` del PDF original.
  2. Agrupa capítulos que comparten página (no se parte un grupo).
  3. Acumula hasta `max_chapters` (o `max_pages` si >0); primer chunk desde p1 (incluye
     front matter), último hasta `page_count`.
  4. Sin solapes ni huecos; si no hay capítulos o no se supera el máximo, **1 chunk**.
- `slice_pdf(pdf_path, chunk, workdir) -> Path`: `doc.select` a
  `workdir/name.partNN.pdf`, conserva metadatos.

### 2. `convert` con partes por defecto (sin tocar las etapas)

- Nueva opción `split_chapters: int = 100` (0 = una sola salida) en `ConversionOptions`.
- CLI: `--split-chapters INT` (defecto **100**) y `--no-split` (equivale a
  `--split-chapters 0`). El caso normal no necesita flags: los libros ≤100 capítulos salen
  como hoy y los largos se parten solos.
- `pipeline.run_split(options, progress) -> list[ConversionReport]`:
  1. `plan_chunks` sobre el PDF de entrada con `max_chapters=split_chapters`.
  2. Si hay un solo chunk → `run(options)` como hoy (una salida, nombres y
     comportamiento intactos).
  3. Si hay varios: por cada chunk, rebanada temporal y **`run` normal** con opciones
     copiadas:
     - `input_pdf` = rebanada; `output_epub` = `<base>.partNN.epub` (base = `-o` o el
       nombre del PDF); `force` igual que el usuario.
     - `title` = `f"{título} — Parte N"` (solo si hay >1 parte); autor/idioma/identificador
       por defecto del PDF.
     - **Portada**: la parte 1 resuelve la portada automática; las partes ≥2 no usan
       portada automática (evita renderizar una página de capítulo). `--cover` externo se
       aplica a todas si el usuario lo pasa.
     - `split_chapters=0` en las opciones de la parte (evita recursión).
     - `keep_intermediate` conserva `.clean.pdf`/`.docx` en
       `workdir/partNN/`.
  4. Devuelve los reportes por parte; el proceso termina con error si una parte falla
     (las anteriores quedan en disco y se listan).
- `ConversionReport` gana `part_index`, `part_total` y `part_range`; el resumen del CLI
  muestra `part 2/4 (chapters 101–200, pages 536–979)` y el total de partes.
- El flujo normal (`run`) no cambia: `--no-split` es idéntico al actual.

### 3. CLI, web, validación y corpus

- `pdf-to-epub convert big.pdf` → `big.part01.epub` … automáticamente si supera 100
  capítulos; `--split-chapters 100` lo explicita y `--no-split` fuerza un único EPUB.
- Sin `-o` los EPUB quedan junto al PDF; con `-o base.epub` → `base.part01.epub`…
- La web pasa `split_chapters=100` en `ConversionOptions` (sin UI nueva en esta spec).
- Cada parte ejecuta la validación de la 13 con su propio outline; el plan garantiza que
  el rango de capítulos es contiguo y completo. Mensaje final: `4 parts · 400 chapters ·
  0 missing in each` (agregado de los reportes).
- **Corpus (spec 15)**: si no existe `<stem>.epub` pero sí `<stem>.partNN.epub`,
  `measure_corpus` mide cada parte y **agrega** (`EpubMetrics` suma contadores; `titles`
  concatenados; booleanos con OR; bytes sumados). Así Divine (4 partes) y Myst (2) siguen
  entrando en el slow test con nav/spine sumados (401/102) y sin aparecer como `missing` ni
  `extra`.

### 4. Tests y docs

- `tests/core/test_chunk.py`: PDF sintético 60 p/6 capítulos con `max_chapters=2` → 3
  rangos sin solapes; capítulos que comparten página se agrupan; sin capítulos → 1;
  `max_chapters` no superado; `slice_pdf` conserva páginas/metadatos.
- `tests/core/test_pipeline.py`: `--split-chapters 2` con mock de `run` → 3 llamadas con
  `output` partNN, títulos con sufijo, portada solo en la 1, `split_chapters=0`, reportes
  agregados; fallo de una parte → error y partes previas listadas; `0` → una sola llamada.
- `tests/test_cli.py`: `--split-chapters` (defecto 100), `--no-split`, nombres
  `partNN.epub`, resumen por parte.
- `tests/core/test_metrics.py`: agregación de partes (suma de spine/nav/duplicados,
  `titles` concatenados, OR de portada) y que `<stem>.epub` manda si existe.
- Docs: `arquitectura.md` (sección Partes), `uso.md` (comportamiento por defecto, ejemplos
  Divine/Myst, `--no-split`, nombres, portada, intermedios), `features.md`, `TODO.md`,
  `changelog`.

## Technical decision

- **Partes independientes, no EPUB fusionado**: evita refactorizar `prepare`/`build_epub`,
  deduplicar assets y renumerar capítulos globalmente. Cada parte es el pipeline actual con
  otro `input_pdf`; el riesgo se limita a la planificación y a los nombres.
- **Split por defecto (100 capítulos)**: es la mejor opción conocida para libros largos;
  `--no-split` es la salida explícita para quien quiera un único EPUB. Los libros ≤100
  capítulos no cambian de nombre ni de comportamiento.
- **Cortar solo en inicio de capítulo**: ningún capítulo cruza partes; los grupos que
  comparten página se mantienen juntos.
- **Límite por capítulos, no por páginas** (por defecto): el usuario pidió “máx. 100
  capítulos por EPUB”; `max_pages` queda como opción secundaria del planificador.
- **Portada solo en la parte 1**: una rebanada que empieza en un capítulo no debe renderizar
  una portada falsa; `--cover` externo se respeta en todas.
- **Título con “— Parte N”**: las apps lectoras muestran un título distinto por fichero y
  el usuario sabe qué abrir.
- **Fallo de una parte = error visible**: no se oculta; las partes ya escritas se listan
  para no rehacer trabajo.
- **El corpus agrega partes**: sin esto, Divine/Myst desaparecerían del slow test al no
  existir `<stem>.epub`. La agregación mantiene nav/spine/duplicados y evita falsos
  `missing`/`extra`.
- **Sin UI nueva**: la web hereda la opción; el diseño de selección de partes puede venir
  después.

## Tests

Matriz (tab `tests`, 2–3 workers; Divine/Myst en 1 worker por memoria):

| Libro | Comando | Esperado |
| --- | --- | --- |
| Divine (1.551 p, 400 cap.) | **sin flag** (defecto 100) | **4 EPUB** (100/100/100/100 cap.), cada nav sin dups, 0 missing por parte, suma 400; títulos `… — Parte N`; portada solo parte 1 |
| Myst (1.420 p, 101 cap.) | **sin flag** | **2 EPUB** (100+1), 102/101 global, 0 dups, validación OK |
| Controles (Isekai 001–064, Tales 01, DUAL 801–850, Trench) | sin flag | EPUB idéntico al baseline (1 parte, mismo nombre) |
| Divine `--no-split` | flag | 1 EPUB como hoy |
| Fallo simulado de una parte | mock | exit != 0, partes previas listadas, sin parte incompleta |

- `uv run pytest -q` y `uv run ruff check .` limpios.
- Corpus slow: agrega `partNN` (Divine nav 401, Myst 102) y sigue en 0 diffs/0
  invariantes; el resto, sin cambios.
- Comparación textual Divine: suma de párrafos/chars de las 4 partes ±1 % vs EPUB actual.

## Acceptance criteria

| Caso | Esperado |
| --- | --- |
| Divine (sin flag) | 4 EPUB, ≤100 capítulos cada uno, suma 400, 0 missing/gaps por parte, 0 dups, portada solo en la 1 |
| Myst (sin flag) | 2 EPUB (100+1), 101 capítulos, 0 dups |
| Controles / `--no-split` | Sin cambios; un solo EPUB con el nombre de siempre |
| Fallo de parte | Error visible, partes previas en disco, sin fichero incompleto |
| Nombres | `<base>.partNN.epub`; intermedios en `workdir/partNN/` si se piden |
| Reporte/CLI | `part N/M`, rango de capítulos/páginas y agregado final |
| Corpus | `partNN` agregado; Divine 401 y Myst 102; sin `missing`/`extra` falsos |

- `uv run pytest -q` y `uv run ruff check .` pasan.
- Fuera de alcance: EPUB fusionado, fusión de partes, OCR (14), tablas de Harem, dedup de
  párrafos y UI de selección en la web.

## No ejecutados / pendiente

- Conversión real de las 4 partes de Divine y 2 de Myst con el defecto (100): lo hará la
  matriz; `--no-split` se valida sobre Divine.
- Memoria pico por parte: 1,19 GB medido en p1–535 con 134 capítulos; confirmar 100 capítulos.
- Nombres de partes en la web y descarga: la web no tiene descarga; solo se listan ficheros.
- Revisión visual de las fronteras (última página de una parte y primera de la siguiente).
