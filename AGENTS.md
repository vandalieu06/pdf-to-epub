# AGENTS.md

Python CLI (`pdf-to-epub`) that converts light novels from PDF to EPUB via DOCX as an
intermediate format (`pdf -> docx -> epub`). The DOCX is the intervention point for
cleaning headers, footers, and other PDF noise before generating the EPUB. Documentation
lives in `docs/` (authoritative) and the versioned plan lives in `specs/`.

## Flujo Spec-Driven Development (SDD) — Obligatorio

1. **Regla de oro:** prohibido crear o modificar código fuente sin una spec APROBADA por el
   usuario. Si llega un cambio sin documentar, el primer paso es escribir/actualizar su spec
   y confirmarla antes de implementar.

2. **Creación de spec:** crea `specs/<version>/NN-tema.md` con este frontmatter YAML (es la
   **fuente de verdad** del estado):

   ```yaml
   ---
   code: "NN"
   title: "Título conciso"
   project: "<nombre>"
   status: proposed          # proposed | approved | in-progress | completed
   version: "<version>"
   date: YYYY-MM-DD
   tags: [spec, sdd]
   affected_files:
     - src/pdf_to_epub/...
   ---
   ```

   El cuerpo usa estas secciones: Purpose / Context / Proposed change / Technical decision /
   Affected files / Tests / Acceptance criteria. La spec describe **un** cambio; si supera
   ~300 líneas, divídela en varias specs. El estado completo del sistema vive en `docs/`.

3. **Pausa dura (human-in-the-loop):** al dejar la spec en `status: proposed`, DETÉN la
   ejecución, muestra un resumen y espera confirmación explícita. No pases a `in-progress`
   ni toques código hasta que el usuario apruebe.

4. **Implementación:** con la aprobación, cambia la spec a `status: in-progress` e implementa
   el código y los tests descritos en ella.

5. **Cierre:** cuando los Acceptance criteria estén cumplidos, cambia la spec a
   `status: completed`, actualiza la documentación viva en `docs/` (`arquitectura.md` =
   referencia técnica del pipeline pdf → docx → epub, `uso.md` = guía de usuario,
   `features.md`) y anota el cambio en `specs/<version>/00-changelog.md`. No se registra el
   hash del commit.

6. **Commits:** cada spec se comitea en **un solo commit** junto con su código, tests, docs
   y la fila del changelog. No se hacen commits separados solo para el changelog ni para
   anotar hashes. El commit lleva **asunto + cuerpo breve**:
   - Asunto corto y concreto, con el estilo del repo: `feat(area): ...`,
     `fix(area): ...`, `docs: ...`.
   - Cuerpo con 3–6 puntos que expliquen **qué** cambió, **por qué** y **qué se verificó**
     (tests, lint, matriz). El cuerpo es el apoyo para retomar el trabajo; el asunto solo
     no basta. Para un cambio trivial, un punto es suficiente.
   - Referencia la spec en el asunto o en el cuerpo (`spec 0.3.0/NN`).
   - No metas hashes de commit en el changelog; el hash se consulta con `git log`.

   Ejemplo:

   ```text
   feat(pdf): recover nested L2 chapters (spec 0.3.0/08)

   - Promote level-2 chapter entries when the parent is also a chapter.
   - Keep parts and numbered subentries out of the flattened TOC.
   - Add unit tests; validate DUAL 801-850 and the L2 controls.
   ```

Los specs se organizan por versión en `specs/<version>/`; los cambios nuevos se registran en
la versión actual (`00-changelog.md`) y al liberar un conjunto se sube la versión de specs.
`docs/` es la referencia autoritativa del estado actual; `specs/` es el contrato/plan por
versión. El estado de cada spec se consulta desde Obsidian (vault `docs`, vista
`Dev/Projects/pdf-to-epub/specs.base`); el bloque canónico para replicar este flujo en otros
proyectos está en `Dev/Prompts/sdd-base.md`.

Plantilla de `specs/<version>/00-changelog.md`:

```markdown
# Changelog — <version>

| Fecha | Spec | Cambio |
| ----- | ---- | ------ |
| YYYY-MM-DD | NN | Resumen del cambio |
```

## Entorno multiagente

- Arranque: `sdd-bootstrap` crea/reutiliza las tabs `main` (`sdd-planner`), `coder`
  (`sdd-coder`) y `tests` (`sdd-tester`) con el agente ya asignado. No uses `shift+tab` ni
  crees las tabs a mano salvo que `sdd-bootstrap` lo indique.
- Estado y contexto: `sdd-status` muestra rol, tab, terminal, agente, contexto y estado;
  `sdd-context` mide la sesión actual. Umbrales: 55 % aviso, 65 % rotación, 75 % crítico.
- Relevo: al 65 %, el worker escribe `reports/handoffs/<spec>-<rol>-NN.md` y reporta
  `ROTAR`; el planner ejecuta `sdd-rotate <rol>`. Si el planner llega al umbral, escribe
  `reports/handoffs/planner-NN.md` y rota a `main-2` (la vieja queda dormida). La tab vieja
  se cierra al cerrar la spec.
- El planner despacha el baseline y la validación con `hc send` y recoge con
  `hc wait`/`hc read`; `coder` y `tests` reportan a `main` (estado + ruta + resumen ≤15
  líneas + `Contexto: NN%`).
- Detalle del arranque en `TODO.md` (sección «Entorno multiagente») y en la skill global
  `sdd-multiagent` (`references/hc-launcher.md`, `references/context-rotation.md`,
  `references/session-bootstrap.md`).
- Guía de uso para la persona (fuera del repo):
  `/Users/jhonnyc/Dev/docs/guia-multiagente.md`.

## Verificación

- Tests: `uv run pytest -q`
- Lint: `uv run ruff check .`

## Logs

- La web local escribe `logs/web.log` con rotación (2 MB por archivo, 5 backups).
- Antes de diagnosticar un fallo, revisa el final del log y contrástalo con lo que reporta el
  usuario. El log incluye arranque, configuración, subidas, estados de job, errores y
  respuestas HTTP 4xx/5xx.
- Los `.log` no se versionan. La carpeta `logs/` y su README sí.
- Para cambiar la carpeta: `--log-dir` o `PDF_TO_EPUB_LOG_DIR`.
