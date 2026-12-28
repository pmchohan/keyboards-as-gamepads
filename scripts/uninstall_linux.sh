#!/usr/bin/env bash
set -euo pipefail

APP_NAME="keyboards-as-gamepads"
LAUNCHER="$HOME/.local/bin/$APP_NAME"
DESKTOP="$HOME/.local/share/applications/$APP_NAME.desktop"
ICON="$HOME/.local/share/icons/hicolor/scalable/apps/$APP_NAME.svg"
DATA_DIR="$HOME/.local/share/$APP_NAME"
CONFIG_DIR="$HOME/.config/$APP_NAME"
UDEV_RULE="/etc/udev/rules.d/99-uinput.rules"
TARGET_USER="${SUDO_USER:-$USER}"

AUTO_YES=false
PURGE=false
REMOVE_UDEV=false
REMOVE_GROUP=false

for arg in "$@"; do
  case "$arg" in
    -y|--yes) AUTO_YES=true ;;
    --purge) PURGE=true ;;
    --remove-udev) REMOVE_UDEV=true ;;
    --remove-group) REMOVE_GROUP=true ;;
    *)
      echo "Usage: $0 [-y|--yes] [--purge] [--remove-udev] [--remove-group]" >&2
      exit 1
      ;;
  esac
done

echo "Checking installed components for $APP_NAME:"
HAS_LAUNCHER=false; [[ -f "$LAUNCHER" ]] && HAS_LAUNCHER=true
HAS_DESKTOP=false; [[ -f "$DESKTOP" ]] && HAS_DESKTOP=true
HAS_ICON=false; [[ -f "$ICON" ]] && HAS_ICON=true
HAS_DATA=false; [[ -d "$DATA_DIR" ]] && HAS_DATA=true
HAS_CONFIG=false; [[ -d "$CONFIG_DIR" ]] && HAS_CONFIG=true
HAS_UDEV=false; [[ -f "$UDEV_RULE" ]] && HAS_UDEV=true
HAS_GROUP=false; id -nG "$TARGET_USER" | tr ' ' '\n' | grep -qx "input" && HAS_GROUP=true

echo "  [$( $HAS_LAUNCHER && echo x || echo ' ' )] Launcher ($LAUNCHER)"
echo "  [$( $HAS_DESKTOP && echo x || echo ' ' )] Desktop entry ($DESKTOP)"
echo "  [$( $HAS_ICON && echo x || echo ' ' )] Icon ($ICON)"
echo "  [$( $HAS_DATA && echo x || echo ' ' )] App venv/data ($DATA_DIR)"
echo "  [$( $HAS_CONFIG && echo x || echo ' ' )] Saved bindings ($CONFIG_DIR)"
echo "  [$( $HAS_UDEV && echo x || echo ' ' )] udev rule ($UDEV_RULE)"
echo "  [$( $HAS_GROUP && echo x || echo ' ' )] User '$TARGET_USER' in 'input' group"
echo ""

if [[ "$AUTO_YES" == false ]]; then
  read -r -p "Remove app launcher, desktop entry, icon, and venv? [Y/n] " ans
  if [[ -n "$ans" && ! "$ans" =~ ^[Yy]$ ]]; then
    echo "Aborted."
    exit 0
  fi

  if [[ "$HAS_CONFIG" == true && "$PURGE" == false ]]; then
    read -r -p "Also delete saved keybindings ($CONFIG_DIR)? [y/N] " ans
    [[ "$ans" =~ ^[Yy]$ ]] && PURGE=true
  fi

  if [[ "$HAS_UDEV" == true && "$REMOVE_UDEV" == false ]]; then
    read -r -p "Also remove $UDEV_RULE (requires admin password)? [y/N] " ans
    [[ "$ans" =~ ^[Yy]$ ]] && REMOVE_UDEV=true
  fi

  if [[ "$HAS_GROUP" == true && "$REMOVE_GROUP" == false ]]; then
    read -r -p "Also remove '$TARGET_USER' from 'input' group (other input apps may use it)? [y/N] " ans
    [[ "$ans" =~ ^[Yy]$ ]] && REMOVE_GROUP=true
  fi
fi

rm -f "$LAUNCHER" "$DESKTOP" "$ICON"
rm -rf "$DATA_DIR"

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$HOME/.local/share/applications" >/dev/null 2>&1 || true
fi

if [[ "$PURGE" == true && "$HAS_CONFIG" == true ]]; then
  rm -rf "$CONFIG_DIR"
  echo "Removed saved keybindings: $CONFIG_DIR"
fi

if [[ ( "$REMOVE_UDEV" == true && "$HAS_UDEV" == true ) || ( "$REMOVE_GROUP" == true && "$HAS_GROUP" == true ) ]]; then
  ROOT_CMD="set -e"
  if [[ "$REMOVE_UDEV" == true && "$HAS_UDEV" == true ]]; then
    ROOT_CMD="$ROOT_CMD; rm -f '$UDEV_RULE'; udevadm control --reload-rules; udevadm trigger"
  fi
  if [[ "$REMOVE_GROUP" == true && "$HAS_GROUP" == true ]]; then
    ROOT_CMD="$ROOT_CMD; gpasswd -d '$TARGET_USER' input"
  fi

  if command -v pkexec >/dev/null 2>&1 && [[ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]]; then
    pkexec sh -c "$ROOT_CMD"
  else
    sudo sh -c "$ROOT_CMD"
  fi
fi

echo "Uninstalled $APP_NAME."
