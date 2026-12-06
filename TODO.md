# TODO — pdf-to-epub

Contexto persistente para retomar el proyecto en una sesión nueva sin depender solo del prompt.
Léelo junto con `AGENTS.md` y `docs/arquitectura.md`.

## Estado actual

- Versión de specs: **0.3.0**.
- Specs cerradas: `01` web local, `02` logs, `03` anclaje de capítulos al título,
  `04` TOC original legible, `05` outline primero y mapeo de páginas, `06` headings por
  tipografía.
- Último commit: ver `git log --oneline -5` (las specs 03–06 van en un commit cada una).
- Verificación: `uv run pytest` (**169 passed**) y `uv run ruff check .` (limpio).
- Documentación autoritativa: `docs/arquitectura.md`, `docs/uso.md`, `docs/features.md`.
- Corpus de pruebas: `data/pdfs/test-books/` (44 PDFs) con síntomas en
  `data/pdfs/test-books/README.md`. `data/`, `output/` y `.DS_Store` no se versionan.
- Salidas: en `output/` hay EPUB de casi todo el corpus; la mayoría de los casos de trabajo
  están regenerados con 05/06 (Incubus, Trench, Imouto, Myst, My Daughter, Divine, DUAL,
  Haburare, Poison, blacksmith, Tres Cuerpos, Volumen, controles Isekai). El resto de la
  lista de 44 sigue con salidas más antiguas.

## Reglas de trabajo

- SDD: primero la spec (`proposed`), aprobación explícita, luego `in-progress`, código,
  tests, docs, `completed`.
- **Un commit por spec**: spec + código + tests + docs + fila del changelog. Nada de
  commits separados solo para el changelog.
- El changelog **no lleva hashes de commit** (`specs/<version>/00-changelog.md`).
- Tests: `uv run pytest -q`. Lint: `uv run ruff check .`.
- No commitear PDFs, EPUBs, `.DS_Store`, `output/` ni `data/`.

## Reportes de tests

- La tab `tests` escribe `reports/spec-NN/run-MM.md` con el resumen y deja los logs
  completos en `reports/logs/`. Todo `reports/` es local y no se versiona; la convención
  está en `reports/README.md` en disco.
- `main` recibe solo estado + ruta + resumen ≤15 líneas; no lee logs completos salvo para
  un fallo concreto.
- Si la tab `tests` pierde contexto, se reinicia y se le pide leer el último
  `reports/spec-NN/run-MM.md` antes de continuar.
- `TODO.md` es la fuente de verdad del estado; los reportes son evidencia.

## Roadmap (orden recomendado)

### 06 — Detección de headings por tipografía (completada)

- **Resultado**: Incubus 47, Trench 43, Imouto 8, Divine 402, Haburare 10, Poison 15,
  Myst 101, My Daughter 19, DUAL 101; NGNL 4/7; controles Isekai 64/32.
- **Spec**: `specs/0.3.0/06-deteccion-headings-tipografia.md` (`completed`).
- **Aprendizaje**: cuando el PDF aporta capítulos, se desactivan los headings textuales del
  DOCX; si no, cada capítulo aparece dos veces. Los títulos repetidos de la fuente se
  ignoran y su cuerpo se une al capítulo.

### 07 — Patrones de título, normalización y front matter

- **Objetivo**: reconocer `C1 - Título`, `1. Título`, `Arco/Tomo/Volumen/Parte/Extra`;
  capitalizar, unir palabras rotas (`Batall a a Muerte`), quitar títulos soldados
  (`Capítulo 55 Sociedad Cielo y Tierra.`), descartar el título del libro/front matter del
  nav y tratar `Volumen N` como front matter salvo capítulo real.
- **Casos**: Descent (2 capítulos; títulos `C1 -`), My Daughter (blob de front matter
  “Epílogo Ilustraciones…”), Tres Cuerpos (título duplicado de portada), Sentouin/Assassin/
  Isekai Rakuraku (front matter como primer capítulo), Imouto (`epílogo` en minúscula y
  palabras rotas), Poison (subentradas), Trench/Divine (títulos con prefijo o sin dos
  puntos), No Game No Life (el outline agrupa “Cap 3, 4 y Epílogo”).
- **Depende de**: 06. **Nota**: puede dividirse en “patrones+normalización” y “front matter/nav”.

### 08 — Portada automática

- **Objetivo**: no usar a ciegas la primera imagen como portada. Puntuar imagen de
  páginas 1–3 por área, aspecto, tamaño, color y texto de la página; fallback a renderizar
  la página 1 si es portadilla; no borrar ilustraciones interiores.
- **Casos**: Trench (usa una ilustración de p.9 y la quita del cuerpo), Tales 03 (franja
  como portada; pierde 16 full-page), Death Mage Arco 10 (sin imagen → sin portada),
  Arco 2/7 (sí tienen), controles Yuri/Tales 01/Harem.
- **Depende de**: 10 (recuperar imágenes full-page ausentes del DOCX).
- **Nota**: `--cover` no debería descartar la primera imagen del cuerpo.

### 09 — Tablas-marco 1×2 y headings en celdas

- **Objetivo**: aplanar tablas de 1 fila × 2 columnas con primera celda vacía (banner +
  icono de margen) y extraer headings/texto de celdas; la spec 06 actual solo repara
  1 fila con ≥3 celdas.
- **Casos**: Isekai Nonbiri 414–473/474–524/525–630/631–741 (141–336 tablas 1×2; faltan
  28–64 capítulos).
- **Depende de**: 06 (detección tipográfica) para los títulos dentro de celdas.

### 10 — Filtro y recuperación de imágenes

- **Objetivo**: descartar imágenes casi uniformes (PNG 1848×3668), franjas vectoriales
  (aspecto >3, alto <300, >85 % blanco), tiras lilas de cabecera y miniaturas; recuperar
  desde el PDF las ilustraciones full-page que pdf2docx no emite.
- **Casos**: Isekai 414–741 (imágenes inventadas), Harem Bandit (6 franjas + 21
  ilustraciones), No Game No Life (5 lilas + grises), Tales 03 (16 full-page perdidas).
- **Depende de**: 08.

### 11 — Reflujo geométrico

- **Objetivo**: reconstruir párrafos cuando el PDF no tiene separadores (leading y x0
  uniformes, sin sangría). Usar línea corta final, comilla/mayúscula y geometría del PDF;
  evitar párrafos de 50 líneas.
- **Caso**: Tales of Harem 01 (703 párrafos vs ~3.477 estimados; 107 >800 chars).
- **Depende de**: 06/07 para no mezclar títulos.

### 12 — Validación y chunking de libros largos

- **Objetivo**: validar cobertura/orden/duplicados/stubs antes de publicar; avisar o
  bloquear si faltan capítulos. Para >1.200 páginas o >250 capítulos, trocear por rangos y
  fusionar EPUB/nav.
- **Casos**: Divine (368 reportados vs 400; 24 stubs del índice; 56 fusionados), Harem
  (185 p, 1 capítulo), cualquier TOC con saltos.
- **Depende de**: 06/07. **No** es solo longitud: Divine es corrupción silenciosa.

### 13 — Títulos-imagen y folios

- **Objetivo**: capítulos cuyos títulos son imágenes sin capa de texto (Sentouin) o
  páginas full-image con solo folio (Harem): detectar la página como corte y obtener el
  título por OCR/folio/nombre.
- **Casos**: Sentouin (solo `PARTE N`), Harem (1 capítulo; páginas de imagen).
- **Depende de**: 10/12. Es la tarea más incierta; posponer.

### 14 — Corpus de regresión

- **Objetivo**: script/test lento con métricas por libro (capítulos, duplicados, TOC,
  párrafos, imágenes, tablas) para detectar regresiones entre specs. Los PDF no se
  versionan; el test puede saltarse si no están.
- **Depende de**: todas. Útil antes de tocar `split`/`headings` de nuevo.

## Problemas residuales por libro (estado tras 06)

| Libro | Estado | Pendiente |
|---|---|---|
| Myst | 101, sin duplicados ni títulos sucios | Nada; usar como control |
| My Daughter | 19, sin duplicados | Blob de front matter (07) |
| My quiet blacksmith | 10 (front matter + 9), sin duplicados | Nada; portada/TOC según 08 |
| Tres Cuerpos | 8 (front matter + 7 L1) | Jerarquía L2 (07/13), título duplicado de portada |
| Volumen World Project | 7, sin 198 falsos | Faltan `Personajes`/`Cortesía` (07) |
| Incubus | 47, TOC completo, sin duplicados | Numeración corrupta del PDF; no tocar |
| Descent | 2 (front matter + Prólogo) | Títulos `C1 -` (07) |
| Divine | 402 (front matter + Sinopsis + 400) | Títulos sin dos puntos y escala (07/12) |
| Trench Crusade | 43 secciones + portadilla | Portada (08), títulos (07) |
| Isekai Nonbiri 414–741 | 32; tablas 1×2, faltan capítulos | 09/10 |
| No Game No Life | 4/7 (outline; sin partes) | El outline agrupa capítulos; jerarquía (07) |
| Tales of Harem 01 | Párrafos gigantes | 11 |
| Tales of Harem 03 | Faltan 16 full-page | 10 |
| Harem Bandit | 1 capítulo | 13 (títulos-imagen/folios), 10 |
| Sentouin | Solo `PARTE N` | 13 |
| Assassin | `ASSASSIN` en el cuerpo | Limpieza de headers multilínea (spec nueva o extender 02) |
| Haburare / Poison | 10 / 15, sin duplicados | Usar como control; Poison: revisar subentradas |
| Isekai 001–064 / DUAL | 64 / 101 | Control; no tocar |

## Cómo retomar en una sesión nueva

1. Lee `AGENTS.md`, `docs/arquitectura.md`, este `TODO.md` y el último
   `reports/spec-NN/run-MM.md` si existe.
2. Comprueba `git status` y `git log --oneline -5`.
3. Ejecuta `uv run pytest -q` y `uv run ruff check .`.
4. Elige la siguiente spec; redáctala en `specs/0.3.0/NN-...md` con `status: proposed` y
   espera aprobación antes de tocar código.
5. Implementa, prueba con los PDF de `data/pdfs/test-books/`, actualiza docs/spec/changelog
   y haz **un solo commit**.
6. Regenerar una salida de prueba:
   ```bash
   uv run pdf-to-epub convert "data/pdfs/test-books/<libro>.pdf" \
     -o "output/<libro>.epub" --force
   ```
   Para el lote completo, recorre los PDFs de `data/pdfs/test-books/` (uno a uno; pdf2docx
   consume CPU).
