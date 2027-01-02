#!/usr/bin/env bash
set -euo pipefail

# Pinned SHA-256 hashes for Windows driver installers
SHA256_VIGEMBUS="89220a7865076b342892f98865f3499fb7c4cfd673159e89d352c360fd014c6a"
SHA256_INTERCEPTION="ad038963d6413055765128b0b931f6e765147c9916dba79e65d872b261f9af10"
SHA256_HIDHIDE="f4bbbcb82e6258641b887c74bc81c4c5f66e4aa811808dfc304347687b7605f6"

# Store downloaded drivers in a root/user-only temp dir before running SHA-256 verification.
DRIVERS_DIR="${DRIVERS_DIR:-$HOME/.cache/keyboards-as-gamepads/drivers}"
mkdir -p "$DRIVERS_DIR"
chmod 700 "$DRIVERS_DIR"

verify_sha256() {
  local file="$1"
  local expected="$2"
  echo "$expected  $file" | sha256sum -c -
}

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WINEPREFIX="${WINEPREFIX:-$HOME/.wine-pybuild}"
PYTHON_VERSION="3.12.8"
PYTHON_INSTALLER_URL="https://www.python.org/ftp/python/${PYTHON_VERSION}/python-${PYTHON_VERSION}-amd64.exe"
INNO_INSTALLER_URL="https://github.com/jrsoftware/issrc/releases/download/is-7_1_1/innosetup-7.1.1-x64.exe"
CACHE_DIR="$WINEPREFIX/cache"
INSTALLER_EXE="$CACHE_DIR/python-${PYTHON_VERSION}-amd64.exe"
INNO_INSTALLER_EXE="$CACHE_DIR/innosetup.exe"
DIST_DIR="$ROOT_DIR/dist"
BUILD_DIR="$ROOT_DIR/build/windows-wine"

export WINEPREFIX
export WINEDEBUG="${WINEDEBUG:--all}"

if ! command -v wine >/dev/null 2>&1; then
  echo "Error: wine is not installed." >&2
  exit 1
fi

mkdir -p "$WINEPREFIX" "$CACHE_DIR" "$DIST_DIR" "$BUILD_DIR"

# Initialize 64-bit Wine prefix as Windows 10 if needed.
if [[ ! -f "$WINEPREFIX/system.reg" ]]; then
  echo "Initializing Wine prefix at $WINEPREFIX..."
  wineboot --init
  wineserver -w || true
  wine reg add "HKCU\\Software\\Wine" /v Version /t REG_SZ /d win10 /f >/dev/null
fi

# Find or install Windows Python inside the Wine prefix.
WIN_PYTHON=""
for candidate in \
  "$WINEPREFIX/drive_c/Program Files/Python312/python.exe" \
  "$WINEPREFIX/drive_c/users/$USER/AppData/Local/Programs/Python/Python312/python.exe" \
  "$WINEPREFIX/drive_c/Python312/python.exe"; do
  if [[ -f "$candidate" ]]; then
    WIN_PYTHON="$candidate"
    break
  fi
done

if [[ -z "$WIN_PYTHON" ]]; then
  if [[ ! -f "$INSTALLER_EXE" ]]; then
    echo "Downloading Windows Python $PYTHON_VERSION..."
    curl -fsSL "$PYTHON_INSTALLER_URL" -o "$INSTALLER_EXE"
  fi
  echo "Installing Windows Python $PYTHON_VERSION into $WINEPREFIX..."
  wine "$INSTALLER_EXE" /quiet InstallAllUsers=1 PrependPath=1 Include_test=0
  wineserver -w || true

  for candidate in \
    "$WINEPREFIX/drive_c/Program Files/Python312/python.exe" \
    "$WINEPREFIX/drive_c/users/$USER/AppData/Local/Programs/Python/Python312/python.exe" \
    "$WINEPREFIX/drive_c/Python312/python.exe"; do
    if [[ -f "$candidate" ]]; then
      WIN_PYTHON="$candidate"
      break
    fi
  done
fi

if [[ -z "$WIN_PYTHON" ]]; then
  echo "Error: Could not locate Windows python.exe inside $WINEPREFIX" >&2
  exit 1
fi

echo "Using Windows Python: $WIN_PYTHON"
wine "$WIN_PYTHON" -m pip install --upgrade pip
wine "$WIN_PYTHON" -m pip install pyinstaller PySide6 vgamepad interception-python==1.13.6 pygame

ROOT_WIN="$(winepath -w "$ROOT_DIR")"
DIST_WIN="$(winepath -w "$DIST_DIR")"
BUILD_WIN="$(winepath -w "$BUILD_DIR")"

echo "Building KeyboardsAsGamepads.exe..."
wine "$WIN_PYTHON" -m PyInstaller \
  --noconfirm \
  --clean \
  --windowed \
  --name "KeyboardsAsGamepads" \
  --paths "$ROOT_WIN\\src" \
  --add-data "$ROOT_WIN\\assets\\icon.svg;assets" \
  --distpath "$DIST_WIN" \
  --workpath "$BUILD_WIN" \
  --specpath "$BUILD_WIN" \
  "$ROOT_WIN\\scripts\\pyinstaller_entry.py"

echo "Building UninstallKeyboardsAsGamepads.exe..."
wine "$WIN_PYTHON" -m PyInstaller \
  --noconfirm \
  --clean \
  --onefile \
  --console \
  --name "UninstallKeyboardsAsGamepads" \
  --distpath "$DIST_WIN\\KeyboardsAsGamepads" \
  --workpath "$BUILD_WIN\\uninstall" \
  --specpath "$BUILD_WIN" \
  "$ROOT_WIN\\scripts\\uninstall_windows.py"

# Find or install Inno Setup to build KeyboardsAsGamepads-Setup.exe.
ISCC_EXE=""
for candidate in \
  "$WINEPREFIX/drive_c/Program Files/Inno Setup 7/ISCC.exe" \
  "$WINEPREFIX/drive_c/Program Files (x86)/Inno Setup 6/ISCC.exe" \
  "$WINEPREFIX/drive_c/Program Files/Inno Setup 6/ISCC.exe"; do
  if [[ -f "$candidate" ]]; then
    ISCC_EXE="$candidate"
    break
  fi
done

if [[ -z "$ISCC_EXE" ]]; then
  if [[ ! -f "$INNO_INSTALLER_EXE" ]]; then
    echo "Downloading Inno Setup..."
    curl -fsSL "$INNO_INSTALLER_URL" -o "$INNO_INSTALLER_EXE"
  fi
  echo "Installing Inno Setup into $WINEPREFIX..."
  wine "$INNO_INSTALLER_EXE" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-
  wineserver -w || true
  for candidate in \
    "$WINEPREFIX/drive_c/Program Files/Inno Setup 7/ISCC.exe" \
    "$WINEPREFIX/drive_c/Program Files (x86)/Inno Setup 6/ISCC.exe" \
    "$WINEPREFIX/drive_c/Program Files/Inno Setup 6/ISCC.exe"; do
    if [[ -f "$candidate" ]]; then
      ISCC_EXE="$candidate"
      break
    fi
  done
fi

if [[ -n "$ISCC_EXE" ]]; then
  echo "Building KeyboardsAsGamepads-Setup.exe..."
  VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT_DIR/src/keyboards_as_gamepads/__init__.py")"
  wine "$ISCC_EXE" "/DMyAppVersion=$VERSION" "$ROOT_WIN\\scripts\\windows_installer.iss"
else
  echo "Warning: ISCC.exe not found; skipped KeyboardsAsGamepads-Setup.exe." >&2
fi

echo ""
echo "Built Windows executables:"
echo "  $DIST_DIR/KeyboardsAsGamepads/KeyboardsAsGamepads.exe"
echo "  $DIST_DIR/KeyboardsAsGamepads/UninstallKeyboardsAsGamepads.exe"
if [[ -f "$DIST_DIR/KeyboardsAsGamepads-Setup.exe" ]]; then
  echo "  $DIST_DIR/KeyboardsAsGamepads-Setup.exe"
fi
