#!/bin/sh
# Install "Scan Photos" for this user (no sudo): the app, its icon and menu entry.
# Needs: python3-pyqt6 python3-numpy python3-scipy python3-pil sane-utils
# (and python3-opencv for Turn upright).
set -e
here=$(cd "$(dirname "$0")" && pwd)
app="$HOME/.local/share/scan-photos"
icons="$HOME/.local/share/icons/hicolor/256x256/apps"
mkdir -p "$app/models" "$app/icons" "$icons" "$HOME/.local/share/applications"
for f in photofind.py scanners.py wia.py; do install -m 644 "$here/$f" "$app/$f"; done
for f in photoscan.py brighten.py orient.py; do install -m 755 "$here/$f" "$app/$f"; done
install -m 644 "$here/models/face_detection_yunet_2023mar.onnx" "$here/models/LICENSE-YuNet.txt" "$app/models/"
install -m 644 "$here/icons/scan-photos.png" "$app/icons/"
install -m 644 "$here/icons/scan-photos.png" "$icons/scan-photos.png"
sed "s|@APP@|$app|" "$here/scan-photos.desktop" > "$HOME/.local/share/applications/scan-photos.desktop"
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
kbuildsycoca6 >/dev/null 2>&1 || true
echo "installed: app menu > Graphics > Scan Photos"
