#!/usr/bin/env bash
set -euo pipefail

APP_NAME="keyboards-as-gamepads"
APP_TITLE="Keyboards as Gamepads"
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DIST_DIR="$ROOT_DIR/dist"
BUILD_DIR="$ROOT_DIR/build/appimage"
APPDIR="$BUILD_DIR/$APP_NAME.AppDir"

if ! command -v pyinstaller >/dev/null 2>&1; then
  echo "Error: pyinstaller not found. Install with: pip install pyinstaller" >&2
  exit 1
fi

if ! command -v appimagetool >/dev/null 2>&1; then
  echo "Error: appimagetool not found in PATH." >&2
  echo "Download from https://github.com/AppImage/AppImageKit/releases" >&2
  exit 1
fi

rm -rf "$BUILD_DIR"
mkdir -p "$APPDIR/usr/bin" "$DIST_DIR"

pyinstaller \
  --noconfirm \
  --clean \
  --windowed \
  --name "$APP_NAME" \
  --paths "$ROOT_DIR/src" \
  --add-data "$ROOT_DIR/assets/icon.svg:assets" \
  --distpath "$BUILD_DIR/pyi-dist" \
  --workpath "$BUILD_DIR/pyi-work" \
  --specpath "$BUILD_DIR" \
  "$ROOT_DIR/src/keyboards_as_gamepads/gui.py"

cp -a "$BUILD_DIR/pyi-dist/$APP_NAME/." "$APPDIR/usr/bin/"
cp "$ROOT_DIR/assets/icon.svg" "$APPDIR/$APP_NAME.svg"

cat > "$APPDIR/AppRun" <<EOF
#!/usr/bin/env bash
HERE="\$(dirname "\$(readlink -f "\$0")")"
exec "\$HERE/usr/bin/$APP_NAME" "\$@"
EOF
chmod +x "$APPDIR/AppRun"

cat > "$APPDIR/$APP_NAME.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=$APP_TITLE
Comment=Use multiple keyboards and controllers as virtual gamepads
Exec=$APP_NAME
Icon=$APP_NAME
Terminal=false
Categories=Game;Utility;
EOF

ARCH="${ARCH:-$(uname -m)}"
OUT_FILE="$DIST_DIR/Keyboards_as_Gamepads-$ARCH.AppImage"
ARCH="$ARCH" appimagetool "$APPDIR" "$OUT_FILE"

echo "Built AppImage: $OUT_FILE"
