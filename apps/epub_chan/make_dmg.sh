#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
APP="$ROOT/build/macos/EPUB-chan.app"
DMG="$ROOT/build/macos/EPUB-chan.dmg"

if [ ! -d "$APP" ]; then
  echo "No existe '$APP'. Ejecuta antes: (cd apps/epub_chan && uv run flet build macos --python-version 3.13 --arch arm64)" >&2
  exit 1
fi

STAGING="$(mktemp -d "${TMPDIR:-/tmp}/epub-chan-dmg.XXXXXX")"
trap 'rm -rf "$STAGING"' EXIT
ditto "$APP" "$STAGING/EPUB-chan.app"
ln -s /Applications "$STAGING/Applications"

rm -f "$DMG"
hdiutil create -volname "EPUB-chan" -srcfolder "$STAGING" -ov -format UDZO "$DMG"
echo "DMG creado: $DMG"
