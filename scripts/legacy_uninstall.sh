#!/usr/bin/env bash
set -euo pipefail

# Clean up older pre-package installations (which pointed directly to multi_kbd_gui.py).
APP_NAME="keyboards-as-gamepads"
LAUNCHER="$HOME/.local/bin/$APP_NAME"
DESKTOP="$HOME/.local/share/applications/$APP_NAME.desktop"
ICON="$HOME/.local/share/icons/hicolor/scalable/apps/$APP_NAME.svg"

removed=false

if [[ -f "$LAUNCHER" ]] && grep -q "multi_kbd_gui\.py" "$LAUNCHER" 2>/dev/null; then
  rm -f "$LAUNCHER"
  echo "Removed legacy launcher: $LAUNCHER"
  removed=true
fi

if [[ -f "$DESKTOP" ]]; then
  rm -f "$DESKTOP"
  echo "Removed desktop entry: $DESKTOP"
  removed=true
fi

if [[ -f "$ICON" ]]; then
  rm -f "$ICON"
  echo "Removed icon: $ICON"
  removed=true
fi

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$HOME/.local/share/applications" >/dev/null 2>&1 || true
fi

if [[ "$removed" == false ]]; then
  echo "No legacy installation found."
else
  echo "Legacy installation removed. Run ./install.sh to install the new version."
fi
