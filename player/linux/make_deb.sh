#!/bin/bash
# Package dist/AIArcade as dist/ai-arcade_<version>_amd64.deb (run on Linux after player/build.py).
# Installs to /opt/ai-arcade with an applications-menu entry. The player's data and settings live in
# ~/.local/share/aiarcade, which an update or removal never touches.
set -euo pipefail
VERSION=${1:?usage: make_deb.sh <version>}
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
STAGE=$ROOT/build/deb
rm -rf "$STAGE"
mkdir -p "$STAGE/DEBIAN" "$STAGE/opt/ai-arcade" "$STAGE/usr/bin" "$STAGE/usr/share/applications"
cp -a "$ROOT/dist/AIArcade/." "$STAGE/opt/ai-arcade/"
ln -s /opt/ai-arcade/AIArcade "$STAGE/usr/bin/ai-arcade"
cat > "$STAGE/usr/share/applications/ai-arcade.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=AI Arcade
Comment=Three games where the other players are AI
Exec=/opt/ai-arcade/AIArcade
Terminal=false
Categories=Game;
EOF
SIZE=$(du -sk "$STAGE/opt" | cut -f1)
cat > "$STAGE/DEBIAN/control" <<EOF
Package: ai-arcade
Version: $VERSION
Section: games
Priority: optional
Architecture: amd64
Installed-Size: $SIZE
Depends: libc6, xdg-utils
Maintainer: AI Arcade <noreply@example.invalid>
Description: AI Arcade
 Three small games where a language model writes the words and plain code decides
 everything that matters. Needs a Google Gemini key, asked for on first run.
EOF
dpkg-deb --root-owner-group --build "$STAGE" "$ROOT/dist/ai-arcade_${VERSION}_amd64.deb"
echo "built dist/ai-arcade_${VERSION}_amd64.deb"
