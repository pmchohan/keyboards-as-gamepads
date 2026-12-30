# Changelog

All notable changes to **Keyboards as Gamepads** are documented in this file.

## [v1.1b] (0.3.0) - 2026-12-30

### Added
- **Per-controller faulty input blocking** (`Block Keys` button): automatically detects drifting/stuck axes (e.g. `ABS_Z`) or pressed buttons/triggers and lets you block them per controller, saved in `~/.config/keyboards-as-gamepads/bindings.json`.
- **Exclusive `/dev/hidraw*` locking** on Linux when bridging physical controllers so SDL2/Wine/Proton/Steam don't see a duplicate raw controller alongside the virtual Xbox 360 / DualShock 4 pad.
- Added `SUBSYSTEM=="hidraw", GROUP="input", MODE="0660"` to `install.sh` and the GUI permission banner.

## [v1.0b] (0.2.0) - 2026-12-28

### Added
- Refactored into `pyproject.toml` package (`src/keyboards_as_gamepads/`) with Linux (`evdev`/`uinput`) and Windows (`vgamepad` + `interception-python`) backends.
- Interactive **2D controller button mapping** dialog with dual Xbox / PlayStation labels, Right Stick (defaulting to Arrow keys), and 2 configurable Connect/Disconnect toggle keys.
- Smart Linux installer (`install.sh`) and interactive uninstaller (`scripts/uninstall_linux.sh`).
- Windows setup installer (`KAG-Windows-Setup.exe`) with automatic ViGEmBus 1.22.0 & Interception driver installation, portable `.exe`, and Linux `.AppImage`.
