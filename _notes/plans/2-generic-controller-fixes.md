# Plan 2: generic controller fixes (DragonRise USB Joystick)

Overlaps plan 1 phase 1.1 (`dev_keys`). Do it once and tick both.
Follow `.agents/skills/systematic-debugging` and `input-testing`.

## The device (read on 2027-01-01)
`DragonRise Inc. Generic USB Joystick`, `0079:0006`
- Axes: `ABS_X`, `ABS_Y`, `ABS_Z`, `ABS_RX`, `ABS_RZ`, `ABS_HAT0X`, `ABS_HAT0Y`. No `ABS_RY`.
- Buttons: 12, `0x120`-`0x12b` (`BTN_TRIGGER` to `BTN_BASE6`)
- All axes centred at rest (126-127), no buttons held

## Expected layout (confirm in phase 0)
| Physical | Source | Virtual |
| --- | --- | --- |
| Right stick X / Y | `ABS_Z` / `ABS_RZ` | `ABS_RX` / `ABS_RY` |
| 1 / 2 / 3 / 4 | `BTN_TRIGGER` / `THUMB` / `THUMB2` / `TOP` | Y / B / A / X |
| LB / RB | `BTN_TOP2` / `BTN_PINKIE` | LB / RB |
| LT / RT | `BTN_BASE` / `BTN_BASE2` | LT / RT |
| `ABS_RX` | seems unused | ignored |

## Phase 0: confirm on hardware
- [ ] 0.1 With the app closed and analog light on, record each control pressed once, in a set order (no grab)
- [ ] 0.2 Check whether `ABS_RX` ever moves
- [ ] 0.3 Correct the table above from the recording
- [ ] 0.4 Unblock `ABS_Z` for this pad (ask the user first)

## Phase 1: tests first
- [ ] 1.1 Change `GENERIC_AXES` in `tests/test_linux.py` to this pad's real axes
- [ ] 1.2 xfail tests: bridge starts; sticks centred and triggers 0 at start; right stick X and Y; LT/RT
- [ ] 1.3 xfail tests: button 1 label is a string; sony profile emits `BTN_TL2`/`BTN_TR2`

## Phase 2: fixes (`backends/linux.py`)

### 2.1 Bridge starts
- [ ] Define `dev_keys`; replace `_scale` with `_scale_axis`

### 2.2 One axis mapping
- [ ] Apply the `Z`/`RZ` to `RX`/`RY` remap in `_sync_state` too (start and `SYN_DROPPED`)
- [ ] Ignore the source `ABS_RX` when `Z`/`RZ` are the right stick

### 2.3 Input names
- [ ] `_event_label` returns one string when evdev gives a tuple or list
- [ ] Pick the name deliberately (`BTN_SOUTH`, not whichever alias is first)

### 2.4 Digital triggers on sony
- [ ] Emit `TRIGGER_BUTTONS[axis]`, not the source button code, in the event loop and `_sync_state`

### 2.5 X and Y
- [ ] Check on a gamepad tester whether `x360` swaps X and Y (bridge and keyboard), then fix if so

## Phase 3: blocking that makes sense
- [ ] 3.1 Blocking and replacement act on the physical input, same result on every profile (add tests)
- [ ] 3.2 Show friendly names ("Right stick X", "Button 1"); keep Linux codes in the saved config
- [ ] 3.3 Blocking a stick axis leaves it centred, not at a trigger value

## Phase 4: verify
- [ ] 4.1 `./scripts/check.sh`
- [ ] 4.2 Hardware checklist on `x360`, `sony` and `tekken`, checking the virtual pad, not the raw one
- [ ] 4.3 Rebuild, bump patch version, changelog
