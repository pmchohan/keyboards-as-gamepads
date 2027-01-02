# Plan 1: audit fixes

Source: `_notes/reports/1-audit-f48cba.md`

Rules: one sub-phase at a time. For a bug with an xfail test, remove the marker, watch it
fail, fix, watch it pass. Run `./scripts/check.sh` after each sub-phase.

## Phase 0: safe starting point
- [x] 0.1 Audited work committed (`f48cba0`)
- [ ] 0.2 Do not publish anything from `dist/`
- [ ] 0.3 Review and commit the tooling changes (agent files, tests, scripts)

## Phase 1: release blockers (ship as a patch)

### 1.1 Xbox / PlayStation pad crash
- [x] Define `dev_keys` from the device's `EV_KEY` capabilities in `GamepadBridgeWorker.run`
- [x] Check that DS4 and Xbox pads are not treated as generic
- [x] `test_xbox_pad_bridges` passes

### 1.2 Generic right stick crash
- [x] Replace `_scale` with `_scale_axis`
- [x] `test_generic_pad_right_stick` passes

### 1.3 Windows app does not open
- [x] Remove unused `evdev`, `selectors` and `threading` imports from `gui.py`
- [x] `test_gui_imports_without_evdev` passes

### 1.4 Windows controller bridge crash
- [x] Define `_X360_BTN_MAP` and `_DS4_BTN_MAP` (handle `BTN_MODE` for both)
- [x] `test_controller_bridge_runs` passes

### 1.5 Green baseline
- [x] Remove the remaining unused imports in `windows.py`
- [x] `./scripts/check.sh` exits 0

## Phase 2: other bugs (patch)

### 2.1 Errors vanish
- [x] Do not send `stopped` after `error`, in all workers on both platforms
- [x] ERROR badge and tooltip stay visible
- [x] `test_error_status_survives` passes

### 2.2 Windows Sony profile
- [x] Compare with `sony`, not `ds4`; pick button map by the same check
- [x] `test_sony_profile_makes_ds4` passes

### 2.3 Missing pygame
- [x] Add `pygame` to the `windows` extra and `build_windows_wine.sh`
- [x] `test_pygame_is_declared` passes
- [ ] Check the built app contains pygame and the vgamepad DLLs

### 2.4 Windows input blocking names
- [x] Use one set of input names in detection and bridge (add a test first)
- [x] Poll controller activity even when no key is pressed

## Phase 3: safety and data

### 3.1 Config
- [x] Keep a backup of a corrupt `bindings.json` and tell the user
- [x] Save atomically (temp file, then `os.replace`)
- [x] `test_corrupt_config_is_not_lost` passes

### 3.2 Permissions
- [x] Limit the hidraw udev rule to game controllers, in `install.sh`, `gui.py`, `linux.py`
- [x] Make install and uninstall handle the old rule
- [x] Explain the `input` group risk in the README

### 3.3 Windows driver downloads
- [x] Pin SHA-256 hashes and verify before running
- [x] Keep the downloaded files where a normal process cannot swap them

## Phase 4: Windows input layer (minor version)

Needs a real Windows machine. Until then, mark Windows experimental or leave it out of releases.

### 4.1 Rewrite against the real API
- [x] Pin `interception-python`
- [x] Device listing with `devices[i].get_HWID()` (`test_keyboards_are_listed`)
- [ ] Read with `await_input()` and `devices[i].receive()`, in monitor and worker
- [ ] Check that the monitor and workers do not steal each other's keys

### 4.2 Test on Windows
- [ ] Run the hardware checklist in `.agents/skills/input-testing/SKILL.md`

## Phase 5: docs and release

### 5.1 README and license
- [x] Fix project structure, CLI commands and platform claims
- [x] Choose a license and add `LICENSE`

### 5.2 Release
- [ ] Follow `.agents/skills/release/SKILL.md`
