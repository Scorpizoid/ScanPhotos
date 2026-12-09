#!/bin/sh
# Remove "Scan Photos". Scanned photos and the settings file stay.
rm -f "$HOME/.local/share/applications/scan-photos.desktop"
rm -f "$HOME/.local/share/icons/hicolor/256x256/apps/scan-photos.png"
rm -rf "$HOME/.local/share/scan-photos" "${XDG_CACHE_HOME:-$HOME/.cache}/scan-photos"
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
kbuildsycoca6 >/dev/null 2>&1 || true
echo "removed (photos in ~/Pictures/Scanned photos and ~/.config/scan-photos.ini kept)"
