#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
APP="$ROOT/build/macos/EPUB-chan.app"
DMG="$ROOT/build/macos/EPUB-chan.dmg"

if [ ! -d "$APP" ]; then
  echo "No existe '$APP'. Ejecuta antes: (cd apps/epub_chan && uv run flet build macos --python-version 3.13 --arch arm64)" >&2
  exit 1
fi

if ! command -v uvx >/dev/null 2>&1; then
  echo "Se necesita 'uv' (uvx) para construir el DMG con dmgbuild." >&2
  exit 1
fi

# Avoid "EPUB-chan 1" when an older image is still mounted.
if [ -d "/Volumes/EPUB-chan" ]; then
  hdiutil detach "/Volumes/EPUB-chan" -force >/dev/null 2>&1 || true
fi

rm -f "$DMG"
cd "$ROOT"
uvx --from dmgbuild dmgbuild \
  -s "$ROOT/dmg_settings.py" \
  "EPUB-chan" "$DMG"
echo "DMG creado: $DMG"
