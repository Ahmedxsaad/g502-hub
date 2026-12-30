#!/bin/sh
# Add G502 Hub to the application menu, running it from this checkout.
set -eu
repo=$(cd "$(dirname "$0")/.." && pwd)
data="${XDG_DATA_HOME:-$HOME/.local/share}"
dest="$data/applications/g502-hub.desktop"
mkdir -p "$data/applications" "$data/icons/hicolor/scalable/apps"
cp "$repo/g502hub/gui/assets/logo.svg" "$data/icons/hicolor/scalable/apps/g502-hub.svg"
cat > "$dest" <<ENTRY
[Desktop Entry]
Type=Application
Name=G502 Hub
GenericName=Mouse Settings
Comment=DPI, lighting, buttons and profiles for Logitech G502 mice
Exec=env "PYTHONPATH=$repo" python3 -m g502hub.gui
Icon=g502-hub
Terminal=false
Categories=Settings;HardwareSettings;
Keywords=logitech;g502;mouse;dpi;rgb;ghub;
StartupWMClass=g502-hub
ENTRY
echo "Installed $dest"
