"""Windows uninstaller for Keyboards as Gamepads (compiled to .exe by build_windows.ps1)."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil


def main() -> None:
    parser = argparse.ArgumentParser(description="Uninstall Keyboards as Gamepads.")
    parser.add_argument("--purge", action="store_true", help="Also remove saved keybindings.")
    args = parser.parse_args()

    local_appdata = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    appdata = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))

    install_dir = local_appdata / "Programs" / "KeyboardsAsGamepads"
    shortcut = appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Keyboards as Gamepads.lnk"
    config_dir = Path.home() / ".config" / "keyboards-as-gamepads"

    if shortcut.exists():
        shortcut.unlink()
        print(f"Removed Start Menu shortcut: {shortcut}")

    if install_dir.exists():
        shutil.rmtree(install_dir, ignore_errors=True)
        print(f"Removed install directory: {install_dir}")

    if args.purge and config_dir.exists():
        shutil.rmtree(config_dir, ignore_errors=True)
        print(f"Removed config directory: {config_dir}")

    print("Uninstalled Keyboards as Gamepads.")
    print("Note: ViGEmBus and Interception drivers (if installed) can be removed via Windows Settings -> Apps.")


if __name__ == "__main__":
    main()
