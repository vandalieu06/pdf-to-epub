# 打磨记录

Cada ronda: mirar las capturas a tamaño real, anotar las tres cosas más graves, corregir y volver a capturar.

## A · Tankobon

### Ronda 1 · 2026-12-04

- La ruta de salida se cortaba en el input y no se podía comprobar la carpeta.
- El hero negro ocupaba un tercio de la página y comprimía los controles.
- Los textos de apoyo en gris claro eran el eslabón más flojo de legibilidad.

Cambios: ruta en `textarea` de dos líneas, titular más pequeño, grises más oscuros y suelo de 14 / 12.5 px.

### Ronda 2 · 2026-12-04

- La tabla de seis filas ocupa tres pantallas en móvil; es el contenido, no un fallo.
- El hero negro sigue siendo el elemento más pesado de la página.
- Los sellos de estado y las etiquetas mono comparten tamaño; se distinguen por caja y color.

Cambios: verificación de estados, vaciado, ruta completa y 1440/390 sin overflow ni errores.

### Ronda 3 · 2026-12-04

Medidas después del cambio: cabecera 64 px, zona de subida a ancho completo en `y=82`, ruta debajo, tabla en `y=496`, página 1049 px. Antes la tabla empezaba en `y=688`.

- La columna derecha (ruta y botón) pesa más que la zona de arrastre; el botón queda pequeño bajo la ruta.
- En móvil, la lista de seis filas sigue ocupando tres pantallas.
- El bloque de ajustes abierto añade una fila densa entre la ruta y la tabla.

Cambios: se eliminó el hero y el párrafo de presentación; el `h1` pasó a 15 px dentro de la barra negra. La subida quedó a ancho completo y la ruta pasó debajo, con el botón a la derecha. La tabla subió 192 px. Se mantuvieron el sello, las reglas y los sellos de estado.

### Ronda 4 · 2026-12-04

Medidas: cabecera 64 px, subida en `y=82` y 118 px de alto, ruta en `y=216`, ajustes en `y=321` y 160 px de alto, cabecera del lote en `y=499`, tabla en `y=551`, página 1104 px.

- El bloque de ajustes ocupa 160 px y empuja la tabla 55 px más abajo que en la ronda 3.
- La subida con icono y texto apilado es más alta que la barra anterior, pero coincide con la estructura de C.
- El botón vuelve a la cabecera del lote; en la fila de la ruta queda solo el campo.

Cambios: se aplicó la estructura de C a A. Icono de libro, subida a ancho completo, ruta debajo con la etiqueta a la izquierda, ajustes en tres columnas con "Opciones" y contador + Vaciar + Convertir en la cabecera del lote. Se mantuvieron la barra negra, el sello, los sellos de estado y la tipografía de A.

## C · Estantería nocturna

### Ronda 1 · 2026-12-04

- La ruta se cortaba y el destino no se podía verificar.
- La columna derecha del hero comprimía el subtítulo.
- Los checkboxes flotaban sin etiqueta y el botón se separaba del contador.

Cambios: barra de ruta a ancho completo, hero a una columna, grupo "Opciones", contador y botón separados, gris más claro.

### Ronda 2 · 2026-12-04

- La barra de ruta y la zona de carga sumaban altura antes de la lista.
- El detalle en mono se partía en dos líneas en algunas filas.
- El contraste de los textos secundarios era más bajo que en A.

Cambios: verificación de la barra, el grupo de opciones, el contador y 1440/390 sin overflow ni errores.

### Ronda 3 · 2026-12-04

Medidas después del cambio: cabecera 56 px, zona de subida en `y=72`, tabla en `y=535`, página 1070 px. Antes la tabla empezaba en `y=826`.

- Los textos secundarios siguen siendo más suaves que en A, aunque se aclaró el gris.
- La tabla es más densa que la de A; las barras de estado ayudan, pero son finas.
- En móvil, la lista de seis filas sigue ocupando tres pantallas.

Cambios: se eliminó el hero; el `h1` pasó a 16 px serif dentro de la barra. La zona de subida subió al primer lugar, la ruta quedó debajo y la tabla subió 291 px. Se añadió el filete ámbar superior, se aclaró el gris y se ensanchó la columna de detalle para que no parta el texto.

## Nota sobre las advertencias de "solo texto"

`polish.py` avisa cuando varias pantallas seguidas no tienen gráficos ni titulares grandes. En esta herramienta es esperable: no es una landing, es una sola tarea con un formulario y una lista. La tabla es el contenido; no se añaden gráficos decorativos para llenar pantallas.
