# Logs

La web local escribe aquí sus logs de ejecución.

- Archivo: `logs/web.log`.
- Rotación: 2 MB por archivo, hasta 5 backups (`web.log.1`, ...).
- Formato: fecha, nivel, módulo y mensaje.
- Se registran arranques, configuración, subidas, cambios de estado de los jobs, errores de
  conversión y respuestas HTTP 4xx/5xx.
- No se registra el contenido de los PDFs, solo nombres, rutas, estados y mensajes.
- Los `.log` no se versionan (`logs/*.log` está en `.gitignore`). La carpeta y este README
  sí se versionan.

Para seguirlo en vivo:

```bash
tail -f logs/web.log
```

Para cambiar la carpeta:

```bash
uv run pdf-to-epub-web --log-dir /ruta/a/logs
```

Antes de diagnosticar un fallo, revisa el final del log y contrástalo con lo que reporta el
usuario.
