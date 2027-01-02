# Uso

Guía de usuario de `pdf-to-epub`.

## Instalación

Requiere Python 3.12 o 3.13 y [uv](https://docs.astral.sh/uv/).

```bash
uv sync
```

## Conversión básica

```bash
uv run pdf-to-epub convert "novela.pdf" -o "novela.epub"
```

Si omites `-o`, el EPUB se escribe junto al PDF con la misma base (`novela.epub`).

Al terminar, por defecto **solo queda el EPUB**: los intermedios se eliminan tras una
conversión correcta. Usa `--keep-intermediate` para conservarlos (junto al PDF o en
`--workdir`):

- `novela.clean.pdf` — PDF con cabeceras, pies y números de página redactados.
- `novela.docx` — documento editable para corregir a mano.

Si algo no queda perfecto, repite la conversión con `--keep-intermediate`, abre el `.docx`,
ajústalo y vuelve a generar el EPUB (el EPUB final también es editable).

## Portada

La portada se elige **a partir de las señales del PDF**: se buscan imágenes colocadas en las
páginas 1–3 y se descartan las que parecen decoración (franjas, banners repetidos, logos o
imágenes casi uniformes). Se usa la que más se parece a una cubierta por área, aspecto,
resolución y poco texto en la página. Si dos candidatas quedan a **0,05 puntos o menos** de la
mejor puntuación se consideran empatadas y gana la **página más temprana** (a igual página, el
nombre de fichero); una diferencia mayor mantiene la de mejor puntuación. La portada va al
inicio del orden de lectura (portada → índice → capítulos) y no aparece en el índice.

Solo se quita del cuerpo la imagen elegida como portada (si estaba ahí); el resto de
ilustraciones se mantienen donde estaban.

Si la imagen no llegó al DOCX (pdf2docx a veces la pierde) se toma **directamente del PDF**.
Si no hay ninguna imagen válida y la página 1 es una **portadilla tipográfica** (un título de
al menos 36 pt y poco texto), se renderiza esa página como portada. También se renderiza si la
página 1 tiene una **imagen de portada de baja resolución** (ocupa casi toda la página pero su
lado corto es menor de 350 px, como el asset 300×400 de los DUAL) y poco texto, para que la
portada salga legible. Un PDF sin imágenes en las páginas 1–3 se queda sin portada.

`--cover PATH` impone una imagen externa y **no** descarta ninguna imagen interna: la primera
ilustración sigue en el cuerpo.

Probado con Trench Crusade (portada renderizada, su ilustración de p9 se conserva), Tales of
Harem 03 (portada tomada del PDF), Death Mage Arco 2/7/10, Yuri, Tales of Harem 01 y Harem
Bandit.

## Imágenes y peso del EPUB

`pdf2docx` suele convertir las imágenes del PDF a PNG sin pérdida, lo que infla el EPUB. Por
eso, al extraerlas, las imágenes **opacas se re-codifican a JPEG** con `--image-quality`
(por defecto `85`). Las imágenes con transparencia (alpha) se conservan en PNG, y si el JPEG
resultante no es más pequeño que el original, se mantiene el original. El `.docx`
intermedio no se modifica.

En una novela ligera de 198 páginas esto redujo el EPUB de ~32 MB a ~6 MB sin cambiar la
resolución. Usa `--keep-original-images` para desactivar la optimización.

Además, la herramienta **usa las imágenes originales del PDF** en lugar de las copias
rasterizadas que produce pdf2docx (que cambian el aspecto y estropean las ilustraciones), y
**elimina los banners/logos repetidos** en los márgenes (p. ej. el logo de un scan que
aparece en todas las páginas), que de otro modo se insertarían cientos de veces.
`--keep-docx-images` desactiva el uso de las imágenes del PDF (en ese modo la portada
automática solo puede salir de la página renderizada de una portadilla o de `--cover`).

También se descarta el **mobiliario de página** que pdf2docx inventa o repite: marcos de
celda vacíos (PNG casi blancos o gris muy claro y enormes), tiras de cabecera sólidas (las
bandas lilas) y franjas anchas. Las ilustraciones reales —incluidas las que son casi blancas pero vienen del
PDF— se conservan. El filtro es conservador y `--keep-all-images` lo desactiva por completo;
con `--keep-docx-images` no se aplica la regla de marcos vacíos porque no se consulta el PDF.

Si pdf2docx **pierde una ilustración a página completa**, se recupera del PDF y se inserta al
inicio de su página, dentro del capítulo correspondiente, con el 90 % del ancho de texto y su
aspecto original. Es aditivo: `--keep-all-images` no lo desactiva, pero
`--keep-docx-images` sí (ese modo promete el DOCX tal cual).

El resumen de la conversión muestra `N furniture images dropped` y `M illustrations
recovered` cuando hay descartes o recuperaciones.

## Párrafos

`pdf2docx` comete dos errores de párrafo que se corrigen automáticamente (desactivable con
`--no-reflow`):

- **Diálogos pegados**: varias líneas en un mismo párrafo separadas por saltos de línea. Si
  la línea anterior termina en puntuación (`. ! ? … : ; " » )`) o la siguiente empieza por
  comilla o guion (`" ' “ ‘ « - —`), se separan en párrafos distintos; si no, el salto se
  convierte en un espacio (era un salto de línea de maquetación).
- **Frases cortadas por salto de página**: si un párrafo no termina en puntuación y el
  siguiente empieza en minúscula, se unen (ignorando párrafos vacíos intermedios).

Las ilustraciones y los títulos actúan de barrera: nunca se une texto a través de ellos.

Además del reflujo textual, se reconstruyen los párrafos que pdf2docx **unió** usando la
geometría de las líneas del PDF: si una línea termina antes del margen derecho de la página
en al menos el ancho de la primera palabra de la siguiente, se corta el párrafo ahí. El
mapeo es tolerante a erratas (palabras con una edición de distancia) y usa una ventana de
páginas vecinas para párrafos fundidos entre páginas; solo se corta entre líneas cuyas
palabras limítrofes casaron. Solo se aplica a párrafos de cuerpo de más de 250 caracteres,
con veto si la frase continúa en minúscula sin puntuación, y no toca headings, imágenes,
tablas ni el índice. Los contadores aparecen en el resumen como
`N paragraphs rebuilt from PDF geometry`. `--no-geometry-reflow` lo desactiva; `--no-reflow`
solo desactiva el reflujo textual.

Si pdf2docx pegó bloques **en otro orden** y el párrafo no se puede mapear en secuencia, se
intenta un anclaje por frontera: para cada corte que marca la geometría del PDF se localizan
las últimas palabras de la línea anterior dentro del párrafo (con tolerancia a una errata);
si aparecen una sola vez, se corta tras ellas; si aparecen varias, se desambigua con las
primeras palabras de la línea siguiente y, si sigue ambiguo, se descarta solo esa frontera.
Basta una frontera válida para recuperar el párrafo, aunque cubra solo parte de la página.
Si el texto no queda íntegro o un corte deja menos de dos palabras a un lado, no se aplica.
No reordena nada: si el bloque está rotado, el orden del párrafo se mantiene. El resumen
añade `N paragraphs recovered from reordered blocks` cuando recupera alguno.

El índice original del PDF (puntos guía + número de página) también se separa en una
entrada por línea antes del reflujo; `--no-format-toc` lo desactiva.

## Libros largos: salida por partes

Por defecto, un PDF con **más de 130 capítulos** se convierte en varios EPUB independientes
(partes) para que cada fichero sea manejable: el máximo por parte es 100 capítulos y se
tolera un **margen de 30** antes de partir, así que un libro de 101–130 capítulos sigue
saliendo en un solo EPUB. Solo se corta en **inicio de capítulo**; los capítulos que
comparten página se quedan juntos y ninguna parte pierde ni repite páginas. Los libros de
≤130 capítulos salen como un único EPUB con el nombre de siempre.

```bash
# Divine (400 capítulos) sin flags → big.part01.epub … big.part04.epub
uv run pdf-to-epub convert "Divine.pdf"

# Forzar un único EPUB
uv run pdf-to-epub convert "Divine.pdf" --no-split

# Cambiar el límite (p. ej. 50 capítulos por parte)
uv run pdf-to-epub convert "Divine.pdf" --split-chapters 50
```

- Sin `-o` las partes quedan junto al PDF; con `-o base.epub` se llaman
  `base.part01.epub`, `base.part02.epub`… (dos dígitos para orden lexicográfico).
- Cada parte se titula `<título> — Parte N` para distinguirlas en el lector. La portada
  automática solo se busca en la **parte 1**; las siguientes no renderizan una portada
  falsa. `--cover` externo se aplica a todas.
- Con `--keep-intermediate`, los `.clean.pdf`/`.docx` de cada parte quedan en
  `workdir/partNN/`.
- Si una parte falla, el proceso termina con error y las anteriores quedan en disco; el
  mensaje de progreso lista las ya escritas.
- El resumen muestra `part N/M (chapters a–b, pages x–y)` por parte y un agregado final
  (`N parts · X chapters · 0 missing in each`).
- El margen de 30 también se aplica a `--split-chapters N` (no se parte hasta superar
  N + 30); `--no-split` / `--split-chapters 0` sigue forzando una sola salida.
- Dentro de una parte se aceptan desde **1** capítulo detectado en el PDF (en un libro
  normal hacen falta 3), para que una parte corta conserve sus `<h1>` y su entrada en el nav.
- Al reconvertir con `--force` un libro que antes salía en partes (`partNN.epub`) y ahora
  cabe en un EPUB único, se borran las partes obsoletas y queda solo el EPUB plano. Sin
  `--force` no se borra nada.
- En el corpus de regresión, los ficheros `partNN.epub` se miden y agregan como si fueran
  un solo libro y **tienen prioridad** sobre un `<stem>.epub` viejo (la base no se cuenta
  como `extra`); si solo hay `<stem>.epub`, se mide como siempre.

## Capítulos con títulos repetidos

Si dos capítulos distintos comparten el mismo título (ignorando mayúsculas y acentos), en
modo `book` se conserva el primero y los siguientes reciben un ordinal: `Parte 1`,
`Parte 1 (2)`, `Parte 1 (3)`… Esto evita un nav con seis `Parte 1` idénticas en libros que
reinician la numeración por bloques. En `webnovel` no se renombra, y un título que ya acaba
en ` (n)` no se vuelve a sufijar. Solo cambia el título del nav/`<h1>`; el texto del capítulo
y el DOCX no se tocan. El resumen muestra `N duplicate titles disambiguated` cuando hay
renombrados.

## Etiquetas de sección

Cuando el PDF no trae outline, la herramienta reconoce etiquetas como `Prólogo`, `Epílogo`,
`Sinopsis`, `Personajes`, `Cortesía`, `Palabras Del Autor`, `Extra N` o `Extra: subtítulo`.
Una etiqueta **sola** (o con número `1`–`3`, o separador `:` `|` `·` `–` `—` `.` y subtítulo)
cuenta como sección si está en negrita, es mayor que el cuerpo, la página tiene poco texto o
no hay cuerpo encima de la línea. Una **frase** que empieza por una etiqueta
(`personajes principales geniales…`) no es un capítulo salvo que sea un título claro: negrita
o tamaño de título, en el 20 % superior de la página y sin cuerpo encima. Así Assassin pasa
de 22 a 21 entradas y Tales 01 de 8 a 7, mientras `Personajes`/`Cortesía` de World Project,
`Extra` de Arco 5 y `Sinopsis` de Descent siguen siendo capítulos.

Si la página de una etiqueta empieza con su ilustración (`Personajes`), el heading se coloca
antes de esa imagen para que el arte quede **dentro** del capítulo y no en el front matter;
los capítulos normales conservan el orden imagen → título.

## Validación de capítulos

Antes de escribir el EPUB, la herramienta compara los capítulos detectados con el outline
del PDF y revisa la numeración, los títulos y los cuerpos. Sirve para que una detección
incompleta no pase desapercibida (por ejemplo, un libro de 1.551 páginas con 400 capítulos
declarados pero solo 368 emitidos). No corrige nada: solo informa.

- **Faltantes**: cada entrada del outline debe existir como capítulo. Si faltan pocos se
  avisa; si faltan al menos el 3 % (mínimo 1) es error. También avisa si un capítulo del
  EPUB no está en el outline (salvo el front matter, que no va al nav).
- **Numeración**: con al menos 20 capítulos y un 80 % numerados, detecta huecos (error si
  el hueco es un rango de hasta 5 números; warning si es mayor), duplicados y números fuera
  de orden.
- **Cuerpos**: un capítulo con menos de 100 caracteres y sin imágenes ni tablas es un
  *stub* (warning); sin texto ni objetos es un capítulo vacío (error). 123 caracteres
  (p. ej. `Cortesía` de World Project) ya es contenido real y no avisa.
- **Páginas perdidas**: si pdf2docx ignoró páginas, es un error por defecto; usa
  `--allow-ignored-pages` para convertirlo en warning.

El resumen muestra `N validation warnings` y `N validation errors` y, si hay errores, los
primeros títulos afectados. Por defecto el EPUB **se escribe igualmente**; con
`--strict-chapters` la conversión se detiene con **exit 7** y un mensaje con los primeros
errores. La validación no cambia la detección de capítulos ni el contenido del EPUB.

## Tablas

`pdf2docx` inventa tablas donde solo hay maquetación y la herramienta las deshace (desactivable
con `--keep-tables`):

- **Tablas vacías**: una tabla sin texto, sin imágenes y sin tablas anidadas con contenido se
  elimina entera, sea 1×1, 2×2 o tenga celdas combinadas. Es el caso de los marcos de página
  que pdf2docx deja en Harem y en los Arcos de Death Mage.
- **Palabra por celda**: una línea justificada se convierte en una tabla de una fila con una
  palabra por celda; se une de nuevo en un párrafo.
- **Envoltorio 1×1 con imagen**: si la única celda tiene una imagen, un dibujo o una tabla
  anidada, sus párrafos e imágenes pasan al cuerpo y la tabla desaparece. Una 1×1 solo de
  texto se conserva para no convertir notas en párrafos, salvo que sea un header repetido
  (regla siguiente).
- **Header repetido en 1×1 de texto**: si una tabla 1×1 de solo texto (≤80 caracteres, sin
  imagen, tabla anidada, celdas combinadas ni estilo) se repite al menos 5 veces o en la mitad
  de las tablas 1×1, es un header de página y se elimina. Es el caso de `ASSASSIN` (252
  tablas): el libro pasa a sus 3 tablas de personajes. Las notas y títulos únicos (NGNL,
  Isekai) se conservan.
- **Marco 1×2 en cualquier orden**: si una celda está vacía y la otra tiene contenido, se
  mueve el contenido y se descarta la vacía. Si una celda tiene imagen/dibujo y la otra texto
  o bloques, se mueven **ambas** al cuerpo en su orden original (texto e imagen se conservan)
  y solo se borra la tabla. Cubre el marco clásico (vacía+texto) y el invertido de Harem
  (texto+imagen); las 1×2 con texto en ambas son datos y se conservan. Cualquier tabla sin
  texto, sin tabla anidada y con **todas sus imágenes repetidas** (≥5 referencias en el DOCX)
  se elimina como mobiliario (p. ej. las 2×2 de logos de Arco 2); si alguna es una ilustración
  única o hay mezcla, se conserva. En Isekai 414–741 desaparecen 141/148/264/288 marcos.

- **Frase partida en 1×3**: si una tabla de una fila y tres columnas (sin tabla anidada,
  celdas combinadas ni estilo) tiene al menos dos celdas no vacías con una marca de
  continuación (la primera acaba en raya/guion, la última es solo puntuación o una palabra
  queda partida en el borde), se reemplaza por un párrafo con el texto de las celdas en orden
  conservando el formato de los runs. Los visuales no bloquean: cada dibujo de una celda se
  conserva en un párrafo propio después del texto (el filtro de imágenes decide luego si es
  mobiliario). Valores cortos independientes (un nombre, una etiqueta) conservan la tabla. Es
  el caso de Imouto 03 p101 (`"He llegado────` + `"`); los perfiles 1×3 de Assassin y el menú
  de Kanojo (sin marca de continuación) siguen siendo tablas.

Las tablas de verdad se conservan: las 72 tablas de una fila y dos columnas con datos en
ambas celdas de Isekai 525–630, las tablas 1×3 con datos (perfiles de Assassin, menú de
Kanojo) y todas las de varias filas. El proceso es recursivo: las tablas anidadas vacías se
eliminan y las que aparecen al desenvolver un marco se vuelven a evaluar. `--keep-tables`
desactiva todo.

## Opciones

| Opción | Descripción | Defecto |
|--------|-------------|---------|
| `-o, --output PATH` | Ruta del EPUB | `<input>.epub` |
| `--workdir PATH` | Directorio de intermedios | junto al PDF |
| `--force` | Sobrescribe un EPUB existente | no |
| `--keep-intermediate / --clean-intermediate` | Conserva o borra `.clean.pdf`/`.docx` | borra |
| `--no-clean` | Desactiva la limpieza de cabeceras/pies | — |
| `--keep-tables` | No repara tablas falsas (word-grid, marcos 1×2 ni headers 1×1) | repara |
| `--no-reflow` | No separa/une párrafos automáticamente (solo el reflujo textual) | refluye |
| `--no-geometry-reflow` | No reconstruye párrafos con la geometría de líneas del PDF | reconstruye |
| `--no-format-toc` | No separa el índice original en una entrada por línea | formatea |
| `--strict-chapters` | Falla con exit 7 si la validación de capítulos detecta errores | solo avisa |
| `--allow-ignored-pages` | Degrada las páginas ignoradas por pdf2docx a warning | error |
| `--split-mode auto\|book\|webnovel` | Estrategia de capítulos: `book` para light novels (recupera títulos en imagen), `webnovel` para muchas entregas (descarta TOC/vacíos) | `auto` |
| `--split-chapters INT` | Máximo de capítulos por EPUB (0 = una sola salida) | `100` |
| `--no-split` | Fuerza una sola salida (equivale a `--split-chapters 0`) | parte por defecto |
| `--header-margin FLOAT\|auto` | Banda superior como fracción de la altura (`auto` = banda por defecto, 0.08) | `auto` (0.08) |
| `--footer-margin FLOAT\|auto` | Banda inferior como fracción (`auto` = banda por defecto, 0.08) | `auto` (0.08) |
| `--min-header-ratio FLOAT` | Fracción de páginas para considerar una línea repetida | `0.5` |
| `--title TEXT` | Sobrescribe el título | del PDF |
| `--author TEXT` | Sobrescribe el autor | del PDF |
| `--language CODE` | Idioma del EPUB | `es` |
| `--identifier TEXT` | Identificador único del EPUB | UUID4 |
| `--cover PATH` | Imagen de portada (no descarta imágenes internas) | portada automática del PDF |
| `--keep-all-images` | No filtra imágenes pequeñas ni mobiliario de página | — |
| `--min-image-px INT` | Lado mínimo para conservar una imagen | `24` |
| `--image-quality INT` | Calidad JPEG de las imágenes opacas (1-100) | `85` |
| `--keep-original-images` | No re-codifica las imágenes (conserva PNG) | — |
| `--keep-docx-images` | No usa las imágenes originales del PDF (sin sustitución, sin `empty_frame` y sin recuperación) | usa las del PDF |
| `-q, --quiet` | Solo muestra errores | — |
| `-v, --verbose` | Log de depuración | — |
| `--version` | Muestra la versión | — |

## Corpus de regresión

El subcomando `corpus` mide un directorio de PDFs y otro de EPUB ya generados, sin
reconvertir nada. Empareja por nombre normalizado (espacios/guiones, sufijos ` (1)`/`_1`) y
escribe un JSON determinista por libro (spine/nav, duplicados de nav y `<h1>`, imágenes,
tablas, párrafos, tablas de PDF). La tabla sale por pantalla y `missing`/`extra` listan los
PDF o EPUB sin pareja.

```bash
uv run pdf-to-epub corpus data/pdfs/test-books --epub-dir output --json /tmp/corpus.json
uv run pdf-to-epub corpus data/pdfs/test-books --epub-dir output --json /tmp/corpus.json \
  --baseline reports/spec-15/corpus-baseline.json
```

| Opción | Descripción |
|--------|-------------|
| `PDF_DIR` | Directorio con los PDF de origen. |
| `--epub-dir DIR` | Directorio con los EPUB generados. |
| `--json OUT` | Ruta del JSON determinista (se crea el directorio si falta). |
| `--baseline FILE` | Compara con un JSON anterior; sale 1 si hay diferencias. |
| `-q, --quiet` | No imprime la tabla; solo errores y diferencias de baseline. |

El test lento equivalente es opt-in:

```bash
PDF_TO_EPUB_CORPUS=1 uv run pytest -q -m slow
```

Usa `data/pdfs/test-books` y `output/` por defecto; cámbialos con
`PDF_TO_EPUB_CORPUS_DIR` y `PDF_TO_EPUB_EPUB_DIR`, y el baseline con
`PDF_TO_EPUB_BASELINE`. Si los directorios no existen, el test se salta.

El test exime de los duplicados de nav/`<h1>` a **Sentouin** (`KNOWN_ISSUES`, una sola
entrada): sus títulos `PARTE N` se renderizan como imagen y están pendientes de la spec 14.
La exención no cubre el resto de invariantes ni el diff contra el baseline, que fija el
valor exacto de esos 35 duplicados; si empeora, el test falla.

## Ejemplos

```bash
# Convertir conservando intermedios (el .docx editable) en ./work
uv run pdf-to-epub convert novela.pdf -o novela.epub --workdir ./work --keep-intermediate

# Forzar título/autor/idioma y portada
uv run pdf-to-epub convert novela.pdf \
  --title "El Rey del Veneno" \
  --author "LeonarD" \
  --language es \
  --cover portada.jpg

# Un PDF sin cabeceras/pies repetidos
uv run pdf-to-epub convert limpio.pdf --no-clean

# EPUB más ligero (más compresión) o conservar las imágenes originales
uv run pdf-to-epub convert novela.pdf --image-quality 75
uv run pdf-to-epub convert novela.pdf --keep-original-images

# Forzar la estrategia de capítulos
uv run pdf-to-epub convert light-novel.pdf --split-mode book
uv run pdf-to-epub convert webnovel.pdf --split-mode webnovel
```

## Web local

La web es opcional, reutiliza el mismo pipeline y no cambia el comportamiento de la CLI.
Se instala con el extra `web`:

```bash
uv sync --extra web
uv run pdf-to-epub-web
```

Por defecto escucha en `http://127.0.0.1:8765` y escribe los EPUB en `./output`. Añade
`--open` si quieres que abra el navegador al arrancar.

| Opción | Descripción | Defecto |
|--------|-------------|---------|
| `--host` | Interfaz donde escuchar | `127.0.0.1` |
| `--port` | Puerto | `8765` |
| `--output-dir` | Carpeta de salida inicial | `PDF_TO_EPUB_OUTPUT_DIR` o `./output` |
| `--max-upload-mb` | Tamaño máximo por PDF | `250` |
| `--workers` | Conversiones simultáneas | `1` |
| `--open` | Abre el navegador al arrancar | no |

### Flujo

1. Arrastra uno o varios PDFs a la zona de subida, o elige archivos.
2. Revisa la carpeta de salida. Puedes cambiarla para ese lote; la ruta completa se ve en
   el campo.
3. Ajusta el modo de capítulos, la calidad de imagen, los intermedios o la sobrescritura si
   hace falta.
4. Pulsa `Convertir lote`. Los archivos pasan por `Pendiente`, `Procesando` y `Procesado`
   en verde. Si algo falla, la fila queda en `Error` con el mensaje.
5. Al terminar, descarga el EPUB desde la propia fila: con una salida aparece `Descargar`
   junto al nombre y el tamaño; si el libro salió en partes verás `N partes` y un enlace
   `Parte i/N` por cada una. También puedes abrir la carpeta de salida.

`Cancelar pendientes` aparece cuando hay trabajos en cola. `Vaciar` cancela los pendientes,
limpia los terminados y deja la lista vacía. Si hay una conversión en curso, `Vaciar` avisa
y no borra la fila activa.

### Carpetas y nombres

- Sin `Sobrescribir EPUB existentes`, un `novela.epub` existente no se pisa: se crea
  `novela (1).epub`, `novela (2).epub`, etc.
- La web también aplica el split por defecto: un libro de >100 capítulos genera
  `partNN.epub`. En un trabajo terminado, una sola salida muestra un enlace **Descargar**
  con el nombre y el tamaño (`1,2 MB`); si hay varias partes, la fila indica `N partes` y
  lista `Parte i/N · nombre · tamaño`, cada una con su descarga
  (`/api/jobs/<id>/parts/<i>/download`). El detalle ya no lista rutas absolutas
  (`N parts, X capítulos, Y imágenes`) y el JSON de `/api/jobs` expone `outputs` con
  `name`, `part_index`, `part_total`, `size_bytes` y `download_url`.
- Con `Conservar intermedios`, el `.docx` y el `.clean.pdf` quedan en
  `output/.intermediates/<id-del-job>/` (con prefijo `partNN-` si hay varias partes). El
  staging temporal se borra siempre.
- La ruta de salida se valida en el servidor. Si no existe o no es escribible, el lote no se
  crea y la web muestra el error.

### Variables de entorno

- `PDF_TO_EPUB_OUTPUT_DIR`: carpeta de salida por defecto.
- `PDF_TO_EPUB_WEB_HOST`: host por defecto.
- `PDF_TO_EPUB_WEB_PORT`: puerto por defecto.
- `PDF_TO_EPUB_LOG_DIR`: carpeta de logs por defecto.

### Logs

La web escribe `logs/web.log` con rotación de 2 MB por archivo y 5 backups. Registra el
arranque, la configuración, las subidas, los cambios de estado de cada job, los errores de
conversión y las respuestas HTTP 4xx/5xx. No guarda el contenido de los PDFs.

```bash
tail -f logs/web.log
uv run pdf-to-epub-web --log-dir /ruta/a/logs --log-level DEBUG
```

Los archivos `.log` no se versionan. La carpeta `logs/` y su README sí. Antes de reportar un
fallo, revisa el final del log: ahí está el motivo concreto y la traza si fue inesperado.

La web es para uso local y no tiene autenticación. Déjala en `127.0.0.1`; si la expones en
la red, añade una capa de acceso.

## App de escritorio EPUB-chan (macOS, specs 0.3.0/27, 28, 31, 32, 37, 40, 41, 42, 43, 44, 47, 48, 49, 50 y 51)

La app Flet **EPUB-chan** empaqueta el mismo pipeline en un `.app` local para macOS (Apple
Silicon):

```bash
cd apps/epub_chan
uv sync
uv run flet run                 # desarrollo
uv run flet build macos --python-version 3.13 --arch arm64
apps/epub_chan/make_dmg.sh           # crea apps/epub_chan/build/macos/EPUB-chan.dmg
```

- La ventana tiene un rail lateral M3 (icono de marca + Inicio / Historial / Ajustes) de
  alto completo, con fondo propio y separado del contenido por una línea. Las pantallas
  usan cabeceras solo con título y tarjetas M3:
  - **Inicio**: el conversor. La cabecera es solo «Inicio»; en una fila están
    «Elegir PDFs» (tonal), «Cambiar carpeta» (outlined), «Convertir» (filled) y
    «Cancelar» (outlined), con el botón **«Opciones»** (text) a la derecha. «Opciones»
    despliega el panel de ajustes (modo de capítulos, capítulos por parte, calidad de
    imagen, portada automática, estricto de capítulos y conversiones en paralelo; campos
    rellenos en tres columnas en ventana normal —apilados a ancho mínimo— y checkboxes +
    selector de paralelo a la derecha en la segunda fila), se
    colapsa automáticamente durante la conversión y recupera su estado al terminar. La
    carpeta de salida se muestra en una barra redondeada bajo las opciones, con la ruta en
    monoespaciada. La tarjeta «Cola de conversión» muestra el contador `XX/XX` y
    «Limpiar completados»; vacía muestra un estado vacío con el icono de la app. Cada PDF
    tiene una fila compacta: icono de archivo, nombre (con elipsis), checkbox
    **«Sin partes»**, píldora de estado (`En cola`, `Procesando`, `Procesado`, `Error`,
    `Cancelado`), icono de carpeta y chevron desplegable. Si marcas «Sin partes», ese PDF
    concreto se convierte en un único EPUB aunque «Capítulos por parte» sea mayor que 0;
    el resto del lote sigue la opción global (se deshabilita al convertir y las filas
    nuevas nacen desmarcadas; con la opción global en 0 todos salen ya en un único EPUB).
    El único icono de carpeta de la fila abre la **carpeta de salida** sin seleccionar
    ningún EPUB (tanto si hay una salida como varias partes); al desplegar la fila se ve el
    resumen (partes, capítulos, imágenes, validación y tiempo), el progreso en vivo o el
    error, y una línea por EPUB con su nombre en monoespaciada. Los errores se
    auto-despliegan y la fila no desaparece del lote. **Cancelar** detiene las conversiones
    pendientes al instante (pasan a `Cancelado`) y deja terminar las que ya están
    `Procesando`; «Limpiar completados» retira de la cola las filas terminadas sin borrar
    los EPUB del disco ni el historial. Sin barras de progreso.
  - **Historial**: lista de conversiones completadas (más reciente primero) en la tarjeta
    «Historial de conversiones» con contador y «Vaciar historial»; las filas muestran el
    nombre, la fecha legible (`Hoy · HH:MM`, `Ayer · HH:MM` o `D MMM · HH:MM`), la píldora
    `Procesado`, la carpeta y un detalle desplegable con el resumen y las salidas en
    monoespaciada. El pie indica «El historial se guarda solo en este Mac.». Se guarda en
    `~/Library/Application Support/EPUB-chan/history.json` y sobrevive reinicios; «Vaciar
    historial» pide confirmación y no borra los archivos del disco. Vacío muestra un estado
    vacío.
- **Ajustes y apariencia (specs 47 y 49)**: la app carga los tokens Material 3 (paleta
  claro/oscuro, radios y tipografías Manrope/Roboto/JetBrains Mono empaquetadas en
  `src/assets/fonts/`) y aplica el tema según la preferencia guardada en
  `~/Library/Application Support/EPUB-chan/settings.json` (`system` por defecto, o
  `light`/`dark`); un archivo ausente o corrupto cae a `system`. La vista **Ajustes** del
  rail tiene secciones compactas: **Apariencia** con el selector segmentado
  Automático / Claro / Oscuro (el cambio se aplica al instante y se guarda; durante una
  conversión el selector se deshabilita), **Conversión** con el resumen de opciones que
  lleva a Inicio con el panel abierto, **Datos** con la carpeta de salida (permite
  cambiarla) y el historial (contador que lleva a Historial), y **Acerca de** con una sola
  fila de versión. En Automático el tema sigue al brillo del sistema. Al cambiar de tema se
  conservan la cola, las opciones, la carpeta y el historial. La lógica de conversión no
  cambia.
- La ventana abre a 980×780 y centrada en la pantalla (el centrado se aplica después de
  fijar el tamaño para evitar el desplazamiento al arrancar).
- El `.dmg` se abre con un fondo de marca, `EPUB-chan.app` a la izquierda y el acceso
  directo a **Aplicaciones** a la derecha con una flecha; arrastra la app sobre ella para
  instalarla. El volumen usa el icono de la app.
- El `.app` queda firmado ad-hoc (válido para este Mac); no abre puertos ni usa red.
- Detalle de build y DMG en `apps/epub_chan/README.md`.

## Códigos de salida

| Código | Significado |
|--------|-------------|
| `0` | Éxito |
| `1` | Validación (no existe el PDF, no es PDF, salida existente sin `--force`) |
| `2` | Error de uso de la CLI (argumentos faltantes/incorrectos) |
| `3` | Error en la etapa PDF |
| `4` | Error en la etapa DOCX |
| `5` | Error al construir el EPUB |
| `6` | Error de E/S |
| `7` | Validación de capítulos fallida (`--strict-chapters`) |

El subcomando `corpus` usa el código `1` cuando `--baseline` detecta diferencias (permite
usarlo en CI manual); no falla por `missing`/`extra`.

## Limitaciones conocidas

- La detección de cabeceras/pies es heurística. Si el PDF varía el formato entre páginas,
  revisa el `.docx` y edítalo.
- El texto en varias columnas puede desordenarse.
- Si el PDF no trae idioma, se usa `es`; cámbialo con `--language`.
- La portada es heurística: se buscan imágenes en las páginas 1–3 y, si no hay ninguna
  válida, se renderiza la página 1 solo cuando es una portadilla con título grande. Usa
  `--cover` para fijar una portada concreta (no descarta imágenes internas).
- El filtro de mobiliario y la recuperación full-page son heurísticos (blanco, desviación,
  geometría y área). En duda se conserva la imagen; si una ilustración legítima se pierde,
  usa `--keep-all-images` y revisa el `.docx` con `--keep-intermediate`.
- `pdf2docx` puede **ignorar páginas** que no consigue parsear; en ese caso se muestra
  `warning: pdf2docx ignored pages …` y conviene revisar el EPUB.
- pdf2docx a veces pega palabras (p. ej. `DEAOI`); revisa el `.docx` con
  `--keep-intermediate` si necesitas corregirlo.
