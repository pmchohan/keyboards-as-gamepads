It had no skills or AGENTS.md to guide the audit. Your repo is unchanged.

## Release blockers

| # | Problem | Effect | How sure |
|---|---|---|---|
| 1 | `dev_keys` is never defined (`linux.py` ~892) | Bridging a normal Xbox or PlayStation-style pad crashes on Start | Reproduced with a fake pad |
| 2 | `_scale` doesn't exist, it's `_scale_axis` (~967) | Generic pads crash when the right stick moves | pyflakes |
| 3 | `_X360_BTN_MAP` and `_DS4_BTN_MAP` don't exist (`windows.py` ~529) | Windows controller bridging crashes right after starting | pyflakes |
| 4 | `gui.py` imports `evdev`, which isn't installed on Windows | The Windows app won't even open. The import isn't used, so delete it | Code + `pyproject.toml` |
| 5 | Windows backend calls `get_hardware_id`, `wait` and `receive`, which `Interception` doesn't have | No keyboards detected | Checked against `interception-python` 1.13.6 |

1 to 3 are in your **uncommitted** changes. 4 is already committed.

## Real bugs, next in line
- **Errors vanish:** workers send `stopped` after `error`, so the ERROR badge is wiped right away. That's why crashes look like "Start did nothing".
- **`pygame` is missing** from dependencies and the Windows build script, so no controllers show up.
- **Windows profile check** looks for `"ds4"`, but yours is called `"sony"`. You get an Xbox pad instead.
- **Windows input blocking can't match:** detection says `BTN_3`, the bridge expects `BTN_NORTH`.

## Security
- **hidraw udev rule:** it gives the `input` group read/write on *every* raw HID device, not just gamepads. Narrow it.
- **`input` group:** any program running as that user can read all keystrokes. Say so in the README.
- **Windows installer:** it downloads drivers and runs them as admin without checking a hash.

## Housekeeping
- The README lists two files that no longer exist and still says Linux-only.
- The Inno script says version 0.3.0, the project says 0.4.0.
- There's no license and there are no tests.
- A corrupt `bindings.json` loads as empty, and the next save overwrites everything.

## My take
The Linux keyboard side looks reasonably solid from reading it, with proper cleanup and ungrab. The problem is process: code went into the changelog and a build without the new paths ever being run. `pyflakes src` catches 1 to 3 in seconds, so put it in your build scripts.
