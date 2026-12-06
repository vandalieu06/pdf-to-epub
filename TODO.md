# TODO — pdf-to-epub

Contexto persistente para retomar el proyecto en una sesión nueva sin depender solo del prompt.
Léelo junto con `AGENTS.md` y `docs/arquitectura.md`.

## Estado actual

- Versión de specs: **0.3.0**.
- Specs cerradas: `01` web local, `02` logs, `03` anclaje de capítulos al título,
  `04` TOC original legible, `05` outline primero y mapeo de páginas, `06` headings por
  tipografía, `07` patrones de título, normalización y front matter, `08` jerarquía L2 de
  capítulos anidados, `09` portada automática.
- Último commit: ver `git log --oneline -5` (cada spec va en un commit).
- Verificación: `uv run pytest` (**229 passed**) y `uv run ruff check .` (limpio).
- Documentación autoritativa: `docs/arquitectura.md`, `docs/uso.md`, `docs/features.md`.
- Portadas: desde la spec 09 la portada se elige con señales del PDF (páginas 1–3, área,
  aspecto, resolución, uniformidad, ocurrencia y texto). La matriz 09 regeneró en `output/`
  Trench, Tales 03, Arco 2/7/10, Yuri, Tales 01 y Harem con el resultado esperado.
- Corpus de pruebas: `data/pdfs/test-books/` (56 PDFs: 44 normales + 12 volúmenes DUAL;
  incluye Trench Crusade) con síntomas en `data/pdfs/test-books/README.md`. `data/`,
  `output/` y `.DS_Store` no se versionan.
- Salidas: en `output/` hay EPUB de casi todo el corpus; los 20 libros de la matriz 07
  están regenerados con 07 (Descent 001–244, My Daughter, Tres Cuerpos, Sentouin, Assassin,
  Rakuraku, Imouto, Poison, NGNL 01/08, Divine, Trench, Volumen World Project, Haburare,
  Myst, blacksmith, Incubus, Isekai 001–064). Los 12 DUAL se convirtieron en la prueba de
  paralelismo `run-04`; 801–850 se recuperó en la spec 08. El resto sigue con salidas más
  antiguas.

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
- Corridas completas: 3 subagentes en paralelo, uno por lote, con **máximo 3 `pdf2docx`
  concurrentes**. Validado en `run-04` (12 DUAL, 230 s, CPU pico 74,6 %, RSS 2,9 GB,
  swap 0); si la CPU sostenida pasa de ~85–90 % o hay presión de memoria, bajar a 2.

## Roadmap (orden recomendado)

### 06 — Detección de headings por tipografía (completada)

- **Resultado**: Incubus 47, Trench 43, Imouto 8, Divine 402, Haburare 10, Poison 15,
  Myst 101, My Daughter 19, DUAL 101; NGNL 4/7; controles Isekai 64/32.
- **Spec**: `specs/0.3.0/06-deteccion-headings-tipografia.md` (`completed`).
- **Aprendizaje**: cuando el PDF aporta capítulos, se desactivan los headings textuales del
  DOCX; si no, cada capítulo aparece dos veces. Los títulos repetidos de la fuente se
  ignoran y su cuerpo se une al capítulo.

### 07 — Patrones de título, normalización y front matter (completada)

- **Resultado**: Descent C001–100 103/102, C101–200 102/101, C201–244 46/45 (títulos
  `C1 -`); My Daughter 19/18 (índice ya no es un blob); Tres Cuerpos 7/6 (sin título de
  portada); Sentouin 54/53; Assassin 22/21 (incluye VIII, XIII y perfiles); Rakuraku 7/6;
  Imouto 8/7 (`Batalla a Muerte`, `Epílogo`); Poison 15/14; NGNL01 8/7 (outline agrupado
  expandido); NGNL08 7/6; Divine 402/401 (títulos `Capítulo N:`); Trench 43/43 (sin
  duplicados ni fragmentos); Volumen World Project 9/8 (Personajes/Cortesía); Haburare
  10/9; Myst 102/101 (`Capítulo 55: Sociedad Cielo y Tierra`); blacksmith 10/9; Incubus
  48/47; Isekai 001–064 65/64. DUAL no entró en la matriz 07; se midió en la 08.
- **Spec**: `specs/0.3.0/07-patrones-titulos-normalizacion-front-matter.md` (`completed`).
- **Aprendizaje**: el front matter implícito se queda en el spine y sale del nav con
  `Chapter.in_toc=False`; los títulos se comparan sin acentos/puntuación (`squash_text`) y
  se normalizan al detectar, pero el anclaje del DOCX usa la forma “squashed”. Las
  entradas de outline que agrupan capítulos se expanden por rango de páginas. La limpieza
  de fragmentos solo toca párrafos cortos al inicio/fin y líneas solo-símbolo.

### 08 — Jerarquía L2 de capítulos anidados (completada)

- **Resultado**: DUAL 801–850 pasa de 12/11 a **51/50**; se recuperan 812–850 como
  capítulos y el 811 deja de absorber ~246.000 caracteres. Controles sin cambios
  (Tres Cuerpos 7/6, NGNL01 8/7, NGNL08 7/6, My Daughter 19/18, Myst 102/101).
- **Spec**: `specs/0.3.0/08-jerarquia-l2-capitulos-anidados.md` (`completed`).
- **Aprendizaje**: solo se promueven L2 `Capítulo N` cuyo padre L1 también es un capítulo;
  `Parte N`, `1. …` y L2 bajo partes/volúmenes siguen fuera. El TOC anidado real (partes
  con capítulos hijos) queda pendiente.

### 09 — Portada automática (completada)

- **Objetivo**: no usar a ciegas la primera imagen como portada. Candidatas de las páginas
  1–3 (asset del DOCX o imagen directa del PDF) filtradas por ocurrencia, área, aspecto,
  resolución y uniformidad; fallback a renderizar la página 1 si es una portadilla
  tipográfica (título ≥36 pt, ≤700 caracteres). Solo sale del cuerpo la imagen elegida.
- **Resultado (matriz 09, 9 conversiones)**: Trench pasa a renderizar la página 1
  (1275×1650) y la ilustración de p9 queda en el cuerpo (89→90 imágenes); Tales 03 usa la
  portada del PDF (1270×1800) y la franja 1260×112 pasa al cuerpo (4→5), con las 16
  full-page pendientes de la spec 11; Arco 10 sin `cover.xhtml` ni borrados; Arco 2/7,
  Yuri, Tales 01 y Harem sin regresión (conteos de imágenes del cuerpo idénticos); con
  `--cover` externo la primera imagen interna se conserva. La portada no se referencia desde
  ningún `chapter_*.xhtml` ni desde `nav.xhtml`.
- **Spec**: `specs/0.3.0/09-portada-automatica.md` (`completed`). Reporte local:
  `reports/spec-09/run-01.md`.
- **Aprendizaje**: el área sola no basta (Arco 2 p2 tiene imágenes grandes y uniformes); la
  ocurrencia distingue banners (occ 80/46) de portadas (occ 1); los vectores no son señal
  (Trench p1 no tiene y Arco 7 p3 llega a 0.561 con una tabla); la señal útil para una
  portadilla sin imágenes es el tamaño máximo de título, no el dibujo. La portada PDF-only
  solo es segura cuando el cuerpo usa las imágenes del PDF (`--keep-docx-images` la
  desactiva).

### 10 — Tablas-marco 1×2 y headings en celdas

- **Objetivo**: aplanar tablas de 1 fila × 2 columnas con primera celda vacía (banner +
  icono de margen) y extraer headings/texto de celdas; la spec 06 actual solo repara
  1 fila con ≥3 celdas.
- **Casos**: Isekai Nonbiri 414–473/474–524/525–630/631–741 (141–336 tablas 1×2; faltan
  28–64 capítulos).
- **Depende de**: 06 (detección tipográfica) para los títulos dentro de celdas.

### 11 — Filtro y recuperación de imágenes

- **Objetivo**: descartar imágenes casi uniformes (PNG 1848×3668), franjas vectoriales
  (aspecto >3, alto <300, >85 % blanco), tiras lilas de cabecera y miniaturas; recuperar
  desde el PDF las ilustraciones full-page que pdf2docx no emite.
- **Casos**: Isekai 414–741 (imágenes inventadas), Harem Bandit (6 franjas + 21
  ilustraciones), No Game No Life (5 lilas + grises), Tales 03 (16 full-page perdidas).
- **Depende de**: 09.

### 12 — Reflujo geométrico

- **Objetivo**: reconstruir párrafos cuando el PDF no tiene separadores (leading y x0
  uniformes, sin sangría). Usar línea corta final, comilla/mayúscula y geometría del PDF;
  evitar párrafos de 50 líneas.
- **Caso**: Tales of Harem 01 (703 párrafos vs ~3.477 estimados; 107 >800 chars).
- **Depende de**: 06/07/08 para no mezclar títulos.

### 13 — Validación y chunking de libros largos

- **Objetivo**: validar cobertura/orden/duplicados/stubs antes de publicar; avisar o
  bloquear si faltan capítulos. Para >1.200 páginas o >250 capítulos, trocear por rangos y
  fusionar EPUB/nav.
- **Casos**: Divine (368 reportados vs 400; 24 stubs del índice; 56 fusionados), Harem
  (185 p, 1 capítulo), cualquier TOC con saltos.
- **Depende de**: 06/07/08. **No** es solo longitud: Divine es corrupción silenciosa.

### 14 — Títulos-imagen y folios

- **Objetivo**: capítulos cuyos títulos son imágenes sin capa de texto (Sentouin) o
  páginas full-image con solo folio (Harem): detectar la página como corte y obtener el
  título por OCR/folio/nombre.
- **Casos**: Sentouin (solo `PARTE N`), Harem (1 capítulo; páginas de imagen).
- **Depende de**: 11/13. Es la tarea más incierta; posponer.

### 15 — Corpus de regresión

- **Objetivo**: script/test lento con métricas por libro (capítulos, duplicados, TOC,
  párrafos, imágenes, tablas) para detectar regresiones entre specs. Los PDF no se
  versionan; el test puede saltarse si no están.
- **Depende de**: todas. Útil antes de tocar `split`/`headings` de nuevo.

## Problemas residuales por libro (estado tras 08)

| Libro | Estado | Pendiente |
|---|---|---|
| Myst | 102/101, sin duplicados; `Capítulo 55: Sociedad Cielo y Tierra` | Nada; usar como control |
| My Daughter | 19/18; índice partido en párrafos, sin blob | Nada; L2 de relatos fuera de alcance |
| My quiet blacksmith | 10/9, sin duplicados | Nada; portada/TOC según 09 |
| Tres Cuerpos | 7/6 (front matter + Elenco, 3 partes, Autor, Notas) | Jerarquía L2/TOC anidado |
| Volumen World Project | 9/8, incluye `Personajes` y `Cortesía` | Nada |
| Incubus | 48/47, TOC completo, sin duplicados | Numeración corrupta del PDF; no tocar |
| Descent C001–100 / C101–200 / C201–244 | 103/102, 102/101, 46/45; títulos `C1 -` | Nada |
| Divine | 402/401; 400 títulos `Capítulo N: …` + `Sinopsis` | Escala/chunking (13) |
| Trench Crusade | 43/43; sin duplicados ni fragmentos del siguiente | Portada renderizada de p1 (09); la ilustración de p9 sigue en el cuerpo; `Capitán Yüzba ş i` cosmético |
| Isekai Nonbiri 414–741 | 32; tablas 1×2, faltan capítulos | 10/11 |
| No Game No Life | NGNL01 8/7, NGNL08 7/6; outline agrupado resuelto | Jerarquía L2 “Parte N” (TOC anidado) |
| Tales of Harem 01 | Párrafos gigantes | 12 |
| Tales of Harem 03 | Portada real de p1 tomada del PDF (09); faltan 16 full-page | 11 |
| Harem Bandit | 1 capítulo | 14 (títulos-imagen/folios), 11 |
| Sentouin | 54/53; `Volumen 01` fuera del nav | 14 (títulos-imagen) |
| Assassin | 22/21; VIII/XIII recuperados | Limpieza de headers multilínea (spec nueva o extender 02) |
| Haburare / Poison | 10/9 y 15/14, sin duplicados | Control; Poison: subentradas planas (L2) |
| Isekai 001–064 | 65/64 | Control; no tocar |
| DUAL 1–100 … 751–800, 851–900 | 101/100 o 51/50 | Nada |
| DUAL 801–850 | 51/50; 812–850 recuperados; `Capítulo 826` sin dos puntos | Nada; TOC anidado real fuera de alcance |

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
   Para el lote completo, usa 3 subagentes en paralelo (máximo 3 `pdf2docx`
   concurrentes), uno por lote de 5–8 libros; si la CPU sostenida pasa de ~85–90 % o hay
   presión de memoria, baja a 2.
