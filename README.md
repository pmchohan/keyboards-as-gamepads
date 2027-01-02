# Keyboards as Gamepads

<p align="center">
  <img src="./assets/icon.svg" alt="Keyboards as Gamepads Icon" width="120">
</p>

![Platform](https://img.shields.io/badge/Platform-Linux-FCC624?logo=linux&logoColor=black) ![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white) ![GUI](https://img.shields.io/badge/GUI-PySide6-41CD52?logo=qt&logoColor=white) ![Input](https://img.shields.io/badge/Input-evdev%20%2F%20uinput-blue)

Turn multiple physical keyboards **and** wired/wireless controllers (DualShock 4, DualSense, Xbox, Switch Pro, generic HID pads) into separate virtual Xbox 360 or DualShock 4 gamepads on Linux for local multiplayer games—with live device identification and leak-free passthrough toggling.

<details>
<summary>Table of Contents</summary>

- [Quick Start](#quick-start)
- [Features](#features)
- [Usage](#usage)
- [Profiles](#profiles)
- [Key Mappings](#key-mappings)
- [Project Structure](#project-structure)
- [Requirements](#requirements)
- [License](#license)

</details>

## Quick Start

```bash
git clone https://github.com/pmchohan/keyboards-as-gamepads.git
cd keyboards-as-gamepads && ./install.sh
keyboards-as-gamepads
```

> **Note:** After running `./install.sh`, **log out and back in** once so your user picks up the `input` group permission for `/dev/input/event*` and `/dev/uinput`.
>
> **Security note:** Membership in the `input` group lets any process running as your user read raw keyboard and mouse events, and the `hidraw` udev rule (`SUBSYSTEM=="hidraw", GROUP="input", MODE="0660"`) grants access to raw HID devices.

## Features

- **Multi-player keyboards & controllers**: Use internal/external keyboards plus any wired or Bluetooth controller as independent virtual gamepads (`x360`, `tekken`, or `sony`).
- **Live device identification**: Press any key, button, D-pad, trigger, or move a stick past the deadzone to light up its row in the GUI so you instantly know which device is which.
- **Zero key-leak passthrough toggle**: Press `F10` or `NumLock` on a player's keyboard to switch between **Gamepad** and **Passthrough** mode without leaking `^[[21~` or triggering shortcuts.
- **Controller profiles**: Choose `x360` (Blur / general Xbox 360 games), `tekken` (D-pad only), or `sony` (DualShock 4 v2).
- **GUI & CLI**: Use the `PySide6` desktop app (also added to your app launcher) or run `keyboards-as-gamepads-cli` directly from the terminal.
- **Platforms**: Linux (`evdev` / `uinput`) is supported. Windows (`vgamepad` / `interception-python` / `pygame`) is experimental until verified on a real Windows machine.

## Usage

### Desktop App (GUI)

Launch **Keyboards as Gamepads** from your application menu or run:

```bash
keyboards-as-gamepads
```

1. Press any key on each keyboard to see which row lights up.
2. Double-click a keyboard (or click **Add as Player**) to create a player slot.
3. Choose a profile (`x360`, `tekken`, or `sony`) and click **Start**.
4. Press **`F10`** or **`NumLock`** on that keyboard (or click **To Passthrough / To Gamepad**) to switch modes anytime.

### Command Line (CLI)

```bash
# Default (Xbox 360: D-pad + Left Stick, best for Blur)
keyboards-as-gamepads-cli /dev/input/event24 "Virtual Pad P1"

# Tekken (Xbox 360: D-pad only)
keyboards-as-gamepads-cli --profile tekken /dev/input/event24 "Virtual Pad P1"

# Sony DualShock 4 v2 (054c:09cc)
keyboards-as-gamepads-cli --profile sony /dev/input/event24 "Virtual Pad P1"
```

## Profiles

| Profile | Emulated Device | USB ID | `WASD` Behavior | Triggers (`Q` / `E`) |
| --- | --- | --- | --- | --- |
| `x360` (default) | Xbox 360 Controller | `045e:028e` | D-pad + Left Stick (`-32768..32767`) | Analog `ABS_Z` / `ABS_RZ` |
| `tekken` | Xbox 360 Controller | `045e:028e` | D-pad only | Analog `ABS_Z` / `ABS_RZ` |
| `sony` | DualShock 4 v2 | `054c:09cc` | D-pad + Left Stick (`0..255`) | Analog + digital `BTN_TL2` / `BTN_TR2` |

## Key Mappings

| Keyboard Key | Gamepad Input | Description |
| --- | --- | --- |
| `W` / `A` / `S` / `D` | `ABS_HAT0Y` / `ABS_HAT0X` (+ Left Stick in `x360`/`sony`) | Up / Left / Down / Right |
| `J` / `U` / `K` / `I` | `BTN_WEST` / `BTN_NORTH` / `BTN_SOUTH` / `BTN_EAST` | X / Y / A / B |
| `L` / `O` | `BTN_TL` / `BTN_TR` | LB / RB (L1 / R1) |
| `Q` / `E` | `ABS_Z` / `ABS_RZ` | LT / RT (L2 / R2) |
| `Enter` / `Backspace` | `BTN_START` / `BTN_SELECT` | Start / Back |
| `F10` / `NumLock` | Toggle | Switch Gamepad ↔ Passthrough |

## Project Structure

```text
keyboards-as-gamepads/
├── assets/
│   └── icon.svg                        # Scalable app & README icon
├── src/keyboards_as_gamepads/
│   ├── backends/
│   │   ├── base.py                     # Shared backend types
│   │   ├── linux.py                    # evdev/uinput backend
│   │   └── windows.py                  # Experimental Windows backend
│   ├── block_dialog.py                 # Faulty input block & replace dialog
│   ├── cli.py                          # CLI entry point
│   ├── config.py                       # Config & atomic bindings persistence
│   ├── gui.py                          # PySide6 desktop app
│   └── mapping_dialog.py               # 2D controller mapping dialog
├── scripts/                            # Build, check & uninstall scripts
├── tests/                              # pytest test suite
├── install.sh                          # Linux installer (udev/group + launcher)
├── pyproject.toml
├── CHANGELOG.md
└── README.md
```

## Requirements

- **Linux**: `uinput` kernel support, Python 3.10+, `evdev`, `PySide6`
- **Windows 10/11**: Python 3.10+, `PySide6`, `vgamepad` (ViGEmBus 1.22.0), `interception-python` (Interception driver)

## Credits & Third-Party Tools

- [PySide6 (Qt for Python)](https://doc.qt.io/qtforpython-6/) — Desktop UI
- [python-evdev](https://github.com/gvalkov/python-evdev) — Linux `evdev` / `uinput` bindings
- [ViGEmBus](https://github.com/nefarius/ViGEmBus) & [vgamepad](https://github.com/yannbouteiller/vgamepad) — Windows virtual Xbox 360 / DualShock 4 emulation
- [Interception](https://github.com/oblitum/Interception) & [interception-python](https://github.com/kennyhcy/interception-python) — Windows per-keyboard input capture & blocking
- [HidHide](https://github.com/nefarius/HidHide) — Windows driver for hiding physical controllers from games
- [PyInstaller](https://pyinstaller.org/) & [AppImageKit](https://github.com/AppImage/AppImageKit) — Standalone packaging

## License

Licensed under the [GNU General Public License v3.0](LICENSE) — Copyright (C) 2027 `pmchohan`.
