# Direcciones · web de conversión por lotes

## Spec compartido

- **Qué:** herramienta local para subir PDFs en lote, convertirlos a EPUB y ver en qué carpeta quedan.
- **Quién:** el dueño del proyecto. Uso personal en macOS, no es un producto para vender.
- **Dónde:** navegador de escritorio (1440 px). Debe reflowear hasta 375 px.
- **Tono:** moderno y simple, con mundo de libros, manga y light novel. Nada corporativo.
- **Estructura compacta:** cabecera de 56 a 64 px, sin hero ni párrafo de presentación. Un `h1` visible y pequeño en la cabecera. La zona de subida y la ruta van primero; la tabla empieza sobre los 450-560 px.
- **Contenido fijo:**
  - nombre `pdf-to-epub` y título `Convertir PDFs a EPUB`;
  - ruta de salida editable, con `/Users/jhonnyc/Dev/projects/tools-novel/pdf-to-epub/output` como valor inicial;
  - zona de arrastre, ajustes del lote, tabla con estados Pendiente, Procesando, Procesado y Error;
  - seis filas de ejemplo, etiquetadas como datos de ejemplo en el pie.
- **Formato:** una sola página, HTML autocontenido, sin fuentes ni imágenes externas.
- **Interacción:** elegir o arrastrar PDFs añade filas; "Convertir lote" simula la cola y cambia los estados; "Vaciar" deja el estado vacío; la ruta se puede editar.
- **Corrección aplicada:** las primeras versiones tenían un hero de 200 a 270 px con titular y descripción. El usuario las señaló como landing. Se eliminó el hero y se mantuvo la identidad en la cabecera, la tipografía y los estados.

## Direcciones

### A · Tankōbon compacto

- **Lógica:** Richard Turley / Bloomberg Businessweek. Se toma la rejilla de reglas y el contraste tipográfico, no su paleta periodística.
- **Forma:** barra negra de 64 px con sello rojo, wordmark y título pequeño; debajo, zona de arrastre a ancho completo con icono, ruta en su propia fila, ajustes en tres columnas y cabecera de lote con contador y botón. Es la estructura de C con la identidad de A.
- **Paleta:** blanco, negro y bermellón. El bermellón solo marca el sello, el foco y el error.
- **Tipografía:** Helvetica Neue en pesos altos; mono para rutas y estados.
- **Forma del contenido:** la lista se lee como el índice de un volumen: número, título, estado.
- **Dial:** ENERGY 2 / RHYTHM 2 / MOTION 1.

### C · Estantería nocturna compacta

- **Lógica:** Nendo para la calma y Letterboxd para la lista con estado. Se toma la fila como unidad de lectura, no su vocabulario de cine.
- **Forma:** barra oscura de 56 px; zona de arrastre a ancho completo; ruta debajo; ajustes y lista de lomos con barra de estado a la izquierda.
- **Paleta:** azul tinta casi negro, crema, ámbar de lámpara. Verde solo para "procesado".
- **Tipografía:** serif para el título de la cabecera; sans para la interfaz; mono para nombres y ruta.
- **Forma del contenido:** cada archivo ocupa un lomo; el color del lomo es el estado.
- **Dial:** ENERGY 2 / RHYTHM 2 / MOTION 1.

## Descartadas

- **B · Colofón:** eliminada por el usuario. Se borraron su HTML, capturas y carpeta de pulido.
- **The Verge 2022, Fitzcarraldo Editions, Kenya Hara White Gallery y Japanese Lifestyle Magazine Dense:** quedaron como alternativas de la fase de seis candidatos. No se construyeron.

## Notas de honestidad

- Los nombres de archivo, capítulos, imágenes y tiempos son datos de ejemplo. El pie de cada página lo dice.
- No hay logotipo: se usa el nombre del proyecto como marca tipográfica.
- No hay métricas, testimonios ni claims.
- "Convertir lote" simula la conversión en el prototipo. En la implementación llamará al backend real.
