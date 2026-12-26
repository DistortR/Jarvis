#!/bin/sh
set -eu

cd -P -- "$(dirname -- "$0")"
launcher="${XDG_DATA_HOME:-$HOME/.local/share}/applications/jarvis-settings.desktop"
mkdir -p "$(dirname -- "$launcher")"
if [ -e "$launcher" ] && ! grep -Fxq "X-Jarvis-Project=$PWD" "$launcher"; then
    printf 'Existing launcher is not owned by this Jarvis project: %s\n' "$launcher" >&2
    exit 1
fi
cat > "$launcher" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Jarvis Settings
Exec=qs -n -p "$PWD/settings.qml"
Icon=preferences-system
Terminal=false
X-Jarvis-Project=$PWD
DESKTOP
chmod 644 "$launcher"
