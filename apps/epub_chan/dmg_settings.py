# dmgbuild settings for EPUB-chan (run by make_dmg.sh via `uvx --from dmgbuild`).
# Paths are relative to apps/epub_chan (the script changes into it before running).
from pathlib import Path

ROOT = Path(".")
APP = ROOT / "build" / "macos" / "EPUB-chan.app"
DMG_DIR = ROOT / "dmg"

files = [str(APP)]
symlinks = {"Applications": "/Applications"}

background = str(DMG_DIR / "background.png")
icon = str(APP / "Contents" / "Resources" / "AppIcon.icns")

window_rect = ((260, 160), (680, 420))
default_view = "icon-view"
icon_size = 116
text_size = 14
label_pos = "bottom"

icon_locations = {
    "EPUB-chan.app": (170, 160),
    "Applications": (510, 160),
}

show_status_bar = False
show_tab_view = False
show_toolbar = False
show_pathbar = False
show_sidebar = False
show_item_info = False
show_icon_preview = False

format = "UDZO"
filesystem = "HFS+"
