#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
APP="$ROOT/build/macos/PDF a EPUB.app"
DMG="$ROOT/build/macos/PDF a EPUB.dmg"

if [ ! -d "$APP" ]; then
  echo "No existe '$APP'. Ejecuta antes: (cd apps/flet && uv run flet build macos --python-version 3.13 --arch arm64)" >&2
  exit 1
fi

rm -f "$DMG"
hdiutil create -volname "PDF a EPUB" -srcfolder "$APP" -ov -format UDZO "$DMG"
echo "DMG creado: $DMG"
