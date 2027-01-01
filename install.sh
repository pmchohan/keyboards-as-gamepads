#!/usr/bin/env bash
set -euo pipefail

APP_NAME="keyboards-as-gamepads"
APP_TITLE="Keyboards as Gamepads"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

BIN_DIR="$HOME/.local/bin"
APPS_DIR="$HOME/.local/share/applications"
ICON_DIR="$HOME/.local/share/icons/hicolor/scalable/apps"
VENV_DIR="$HOME/.local/share/$APP_NAME/venv"

LAUNCHER_PATH="$BIN_DIR/$APP_NAME"
DESKTOP_PATH="$APPS_DIR/$APP_NAME.desktop"
ICON_DEST="$ICON_DIR/$APP_NAME.svg"
UDEV_RULE="/etc/udev/rules.d/99-uinput.rules"
UDEV_CONTENT='KERNEL=="uinput", GROUP="input", MODE="0660", OPTIONS+="static_node=uinput"'
UDEV_HIDRAW='SUBSYSTEM=="hidraw", ENV{ID_INPUT_JOYSTICK}=="1", GROUP="input", MODE="0660"'

if [[ "$(uname -s)" != "Linux" ]]; then
  echo "Error: $APP_TITLE installer supports Linux only." >&2
  exit 1
fi

if ! command -v python3 >/dev/null 2>&1; then
  echo "Error: python3 was not found in PATH. Please install Python 3.10+ first." >&2
  exit 1
fi

PYTHON_BIN="$(command -v python3)"
echo "Found Python: $PYTHON_BIN ($("$PYTHON_BIN" --version))"

# 1. Check required Python packages and install only what is missing.
missing_mods=()
for mod in evdev PySide6; do
  if ! "$PYTHON_BIN" -c "import $mod" >/dev/null 2>&1; then
    missing_mods+=("$mod")
  fi
done

RUN_PYTHON="$PYTHON_BIN"
if (( ${#missing_mods[@]} > 0 )); then
  echo "Missing Python module(s): ${missing_mods[*]}"
  echo "Creating/updating lightweight venv (reusing existing system packages)..."
  "$PYTHON_BIN" -m venv --system-site-packages "$VENV_DIR"
  "$VENV_DIR/bin/python" -m pip install --upgrade pip >/dev/null
  "$VENV_DIR/bin/python" -m pip install "${missing_mods[@]}"
  RUN_PYTHON="$VENV_DIR/bin/python"
else
  echo "All Python dependencies (evdev, PySide6) are already installed."
fi

# 2. Check system permissions (input group + udev rule) before prompting for root.
TARGET_USER="${SUDO_USER:-$USER}"
NEED_GROUP=false
NEED_UDEV=false

if ! id -nG "$TARGET_USER" | tr ' ' '\n' | grep -qx "input"; then
  NEED_GROUP=true
fi

if [[ ! -f "$UDEV_RULE" ]] || ! grep -qxF "$UDEV_CONTENT" "$UDEV_RULE" 2>/dev/null || ! grep -qxF "$UDEV_HIDRAW" "$UDEV_RULE" 2>/dev/null; then
  NEED_UDEV=true
fi

RELOG_NEEDED=false
if [[ "$NEED_GROUP" == true || "$NEED_UDEV" == true ]]; then
  echo ""
  echo "Administrator permission is needed once to configure input device access:"
  if [[ "$NEED_GROUP" == true ]]; then
    echo "  • Add '$TARGET_USER' to the 'input' group (read keyboards/controllers without sudo)"
  fi
  if [[ "$NEED_UDEV" == true ]]; then
    echo "  • Write $UDEV_RULE and reload udev (create virtual gamepads without sudo)"
  fi
  echo ""
  read -r -p "Proceed with system permission setup? [Y/n] " reply
  if [[ -n "$reply" && ! "$reply" =~ ^[Yy]$ ]]; then
    echo "Skipped permission setup. You can still run the app, or configure permissions later."
  else
    ROOT_CMD="set -e"
    if [[ "$NEED_GROUP" == true ]]; then
      ROOT_CMD="$ROOT_CMD; usermod -aG input '$TARGET_USER'"
    fi
    if [[ "$NEED_UDEV" == true ]]; then
      ROOT_CMD="$ROOT_CMD; printf '%s\n%s\n' '$UDEV_CONTENT' '$UDEV_HIDRAW' > '$UDEV_RULE'; udevadm control --reload-rules; udevadm trigger"
    fi

    if command -v pkexec >/dev/null 2>&1 && [[ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]]; then
      pkexec sh -c "$ROOT_CMD"
    else
      sudo sh -c "$ROOT_CMD"
    fi
    RELOG_NEEDED=true
  fi
else
  echo "System permissions (input group & udev rule) are already configured."
fi

# 3. Install launcher, icon, and desktop entry.
echo "Installing launcher, icon, and desktop entry..."
mkdir -p "$BIN_DIR" "$APPS_DIR" "$ICON_DIR"

if [[ -f "$SCRIPT_DIR/assets/icon.svg" ]]; then
  cp "$SCRIPT_DIR/assets/icon.svg" "$ICON_DEST"
fi

cat > "$LAUNCHER_PATH" <<EOF
#!/usr/bin/env bash
set -euo pipefail
export PYTHONPATH="$SCRIPT_DIR/src\${PYTHONPATH:+:\$PYTHONPATH}"
exec "$RUN_PYTHON" -m keyboards_as_gamepads.gui "\$@"
EOF
chmod +x "$LAUNCHER_PATH"

cat > "$DESKTOP_PATH" <<EOF
[Desktop Entry]
Type=Application
Name=$APP_TITLE
Comment=Use multiple keyboards and controllers as virtual gamepads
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
if [[ "$RELOG_NEEDED" == true ]]; then
  echo ""
  echo "IMPORTANT: Sign out and log back in (or reboot) so your 'input' group membership takes effect."
fi
echo "Then launch '$APP_NAME' from your terminal or app menu."
