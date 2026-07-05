#!/usr/bin/env bash
set -euo pipefail
APP_DIR="$(cd "$(dirname "$0")" && pwd)"
DESKTOP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$DESKTOP_DIR"
cat > "$DESKTOP_DIR/m4b-library-player.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=M4B Library Player
Comment=Local audiobook player for .m4b files
Exec=$APP_DIR/run.sh
Path=$APP_DIR
Terminal=false
Categories=AudioVideo;Audio;Player;
EOF
chmod +x "$DESKTOP_DIR/m4b-library-player.desktop"
echo "Installed launcher: $DESKTOP_DIR/m4b-library-player.desktop"
echo "You may need to log out/in or run: update-desktop-database ~/.local/share/applications"
