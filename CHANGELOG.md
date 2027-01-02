# Changelog

All notable changes to **Keyboards as Gamepads** are documented in this file.

## [0.4.1] - 2027-01-01

### Fixed
- Generic HID / DragonRise USB controller axis mapping (`ABS_RX` kept as Right Stick X, `ABS_RZ` remapped to Right Stick Y, and `BTN_TRIGGER`–`BTN_BASE6` + digital triggers mapped). `ABS_Z` is no longer auto-ignored—users can block it per controller if noisy.
- `_event_label` now picks canonical button names (`BTN_SOUTH`, `BTN_EAST`, `BTN_NORTH`, `BTN_WEST`, `BTN_TRIGGER`) instead of alias tuples.
- Friendly input names in `Block Faulty Inputs` dialog (`Right Stick X`, `Button 1 (Y / Triangle)`, etc.).
- Default player name changed to `Virtual Pad P{N}` so switching profiles doesn't keep `X360` in the name.
- Atomic `bindings.json` saves with automatic `bindings.json.bak` backup if a corrupt config is detected.
- Prevented `stopped` status from overwriting `error` status in Linux and Windows workers.
- Restored the broad Linux `hidraw` udev rule (`SUBSYSTEM=="hidraw", GROUP="input", MODE="0660"`) so controller locking works reliably, and documented the `input` group security risk in `README.md`.
- Windows backend: removed Linux-only imports from `gui.py`, defined X360/DS4 button maps, fixed `sony` profile check, declared `pygame`, pinned `interception-python==1.13.6`, used `devices[idx].get_HWID()` for listing, polled controllers when idle, and restored real driver imports in `check_permissions()`.
- Added GPL-3.0 `LICENSE` and pinned SHA-256 hashes for Windows driver downloads (`ViGEmBus`, `Interception`, `HidHide`).

## [v1.2b] (0.4.0) - 2026-12-30

### Added
- Agent instructions, skills, tests, `scripts/check.sh` and single-source versioning (`scripts/bump_version.py`).
- **Fix Permissions** button in the Linux permission banner with graphical password prompt (`pkexec` + dark-themed Qt password dialog fallback).

### Changed
- Replaced the green card background highlight with a **subtle golden outer glow** (`380 ms`) and extended live input glow to **Player cards** as well as Available devices (filtering out blocked inputs).
- Styled `QDialog`, `QMessageBox`, and `QInputDialog` with the dark theme so all popups are readable.

### Fixed
- Fixed `NameError: name 'hidraw_fds' is not defined` when stopping a keyboard player on Linux.
- Fixed `OSError: [Errno 19] No such device` crash in `DeviceMonitor` when a device disconnects while stopped.
- Ignored already-blocked inputs in the `Block Keys` dialog so drifting axes don't drown out other inputs.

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
