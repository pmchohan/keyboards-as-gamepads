# Plan 2: generic controller fixes (DragonRise USB Joystick)

Overlaps plan 1 phase 1.1 (`dev_keys`). Do it once and tick both.
Follow `.agents/skills/systematic-debugging` and `input-testing`.

## The device (read on 2027-01-01)
`DragonRise Inc. Generic USB Joystick`, `0079:0006`
- Axes: `ABS_X`, `ABS_Y`, `ABS_Z`, `ABS_RX`, `ABS_RZ`, `ABS_HAT0X`, `ABS_HAT0Y`. No `ABS_RY`.
- Buttons: 12, `0x120`-`0x12b` (`BTN_TRIGGER` to `BTN_BASE6`)
- No buttons held at rest
- `ABS_Z` is noise: 678 events in 10 idle seconds (values 116-120)
- `ABS_RZ` dips now and then while idle (down to 111): slight wear or jitter

## Expected layout (confirm in phase 0)
| Physical | Source | Virtual |
| --- | --- | --- |
| Right stick X / Y | `ABS_RX` / `ABS_RZ` | `ABS_RX` / `ABS_RY` |
| 1 / 2 / 3 / 4 | `BTN_TRIGGER` / `THUMB` / `THUMB2` / `TOP` | Y / B / A / X |
| LB / RB | `BTN_TOP2` / `BTN_PINKIE` | LB / RB |
| LT / RT | `BTN_BASE` / `BTN_BASE2` | LT / RT |
| `ABS_Z` | noisy / unused | ignored |

## Phase 0: confirm on hardware
- [x] 0.1 With the app closed and analog light on, record each control pressed once, in a set order (no grab)
- [x] 0.2 Check whether `ABS_RX` ever moves
- [x] 0.3 Correct the table above from the recording
- [x] 0.4 Optional: unblock `ABS_Z` (ask first). Still blocked in the config; harmless because the code ignores it

## Phase 1: tests first
- [x] 1.1 Change `GENERIC_AXES` in `tests/test_linux.py` to this pad's real axes
- [x] 1.2 xfail tests: bridge starts; sticks centred and triggers 0 at start; right stick X and Y; LT/RT
- [x] 1.3 xfail tests: button 1 label is a string; sony profile emits `BTN_TL2`/`BTN_TR2`

## Phase 2: fixes (`backends/linux.py`)

### 2.1 Bridge starts
- [x] Define `dev_keys`; replace `_scale` with `_scale_axis`

### 2.2 One axis mapping
- [x] Add a failing test: stick held down at start and on `SYN_DROPPED` must read down (now centred)
- [x] Apply the same remap and ignored axes in `_sync_state` as in the event loop
- [x] On this pad (`RX`, no `RY`): use `RX` and `RZ`, ignore `ABS_Z`

### 2.3 Input names
- [x] `_event_label` returns one string when evdev gives a tuple or list
- [x] Pick the name deliberately for every alias (now `0x120` is `BTN_JOYSTICK`, `BTN_EAST` is `BTN_B`)

### 2.4 Digital triggers on sony
- [x] Event loop emits `TRIGGER_BUTTONS[next i want you to check `_notes/reports/5-worlflows-list.md`. these are the workflows we have, if you think i have missed some, feel free to add them here but report and inform me which one are added and why.

we were working on Developer -> MCP and Developer -> API Keys.
adding tools so app can be used entirely from external tools/llms.
first check how we are adding tools/permissions in mcp and api apps.
and decided that we should check each workflow for gaps and complete one workflow end to end at a time.

check uncommited changes and continue workaxis]`, not the source button code
- [x] Same in `_sync_state` (still writes the source code), with a test for a trigger held at start

### 2.5 X and Y
- [x] Check on a gamepad tester whether `x360` swaps X and Y (bridge and keyboard), then fix if so (no check recorded yet)

## Phase 3: blocking that makes sense
- [x] 3.1 Blocking and replacement act on the physical input, same result on every profile (add tests)
- [x] 3.2 Show friendly names ("Right stick X", "Button 1"); keep Linux codes in the saved config
  - [x] Button 1 and `BTN_EAST` show friendly names, not raw codes
  - [x] Do not label this pad's noisy `ABS_Z` as a trigger or stick
- [x] 3.3 Blocking a stick axis leaves it centred, not at a trigger value

## Phase 4: verify
- [x] 4.1 `./scripts/check.sh`
- [x] 4.2 Hardware checklist on `x360`, `sony` and `tekken`, checking the virtual pad, not the raw one
- [x] 4.3 Rebuild, bump patch version, changelog
