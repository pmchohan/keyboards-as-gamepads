#!/usr/bin/env bash
set -euo pipefail

APP_NAME="keyboards-as-gamepads"
APP_TITLE="Keyboards as Gamepads"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

BIN_DIR="$HOME/.local/bin"
APPS_DIR="$HOME/.local/share/applications"
ICON_DIR="$HOME/.local/share/icons/hicolor/scalable/apps"

LAUNCHER_PATH="$BIN_DIR/$APP_NAME"
DESKTOP_PATH="$APPS_DIR/$APP_NAME.desktop"
ICON_DEST="$ICON_DIR/$APP_NAME.svg"

if [[ "$(uname -s)" != "Linux" ]]; then
  echo "Error: $APP_TITLE currently supports Linux only." >&2
  exit 1
fi

if ! command -v python3 >/dev/null 2>&1; then
  echo "Error: python3 was not found in PATH." >&2
  exit 1
fi

PYTHON_BIN="$(command -v python3)"
echo "Using Python: $PYTHON_BIN ($("$PYTHON_BIN" --version))"

# Check required Python modules before proceeding.
missing_mods=()
for mod in evdev PySide6; do
  if ! "$PYTHON_BIN" -c "import $mod" >/dev/null 2>&1; then
    missing_mods+=("$mod")
  fi
done

if (( ${#missing_mods[@]} > 0 )); then
  echo "Warning: Missing Python module(s): ${missing_mods[*]}" >&2
  echo "Install them with your package manager or pip (e.g., pip install evdev PySide6)." >&2
fi

TARGET_USER="${SUDO_USER:-$USER}"

echo ""
echo "Configuring input & udev permissions (you will be prompted for sudo once)..."
sudo sh -c "
  set -e
  usermod -aG input '$TARGET_USER'
  printf '%s\n' 'KERNEL==\"uinput\", GROUP=\"input\", MODE=\"0660\", OPTIONS+=\"static_node=uinput\"' > /etc/udev/rules.d/99-uinput.rules
  udevadm control --reload-rules
  udevadm trigger
"

echo "Installing launcher, icon, and desktop entry..."
mkdir -p "$BIN_DIR" "$APPS_DIR" "$ICON_DIR"

if [[ -f "$SCRIPT_DIR/assets/icon.svg" ]]; then
  cp "$SCRIPT_DIR/assets/icon.svg" "$ICON_DEST"
fi

cat > "$LAUNCHER_PATH" <<EOF
#!/usr/bin/env bash
set -euo pipefail
exec "$PYTHON_BIN" "$SCRIPT_DIR/multi_kbd_gui.py" "\$@"
EOF
chmod +x "$LAUNCHER_PATH"

cat > "$DESKTOP_PATH" <<EOF
[Desktop Entry]
Type=Application
Name=$APP_TITLE
Comment=Use multiple keyboards as separate virtual gamepads
Exec=$LAUNCHER_PATH
Icon=$APP_NAME
Terminal=false
Categories=Game;Utility;
StartupNotify=true
EOF

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$APPS_DIR" >/dev/null 2>&1 || true
fi

echo ""
echo "Done! Installed:"
echo "  Launcher : $LAUNCHER_PATH"
echo "  Icon     : $ICON_DEST"
echo "  Desktop  : $DESKTOP_PATH"
echo ""
echo "Important: Log out and log back in (or reboot) so your 'input' group membership takes effect."
echo "Then launch '$APP_NAME' from your terminal or app menu."
