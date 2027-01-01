# Keyboards as Gamepads

Turns physical keyboards and controllers into virtual Xbox 360 / DualShock 4 pads.
Python 3.10+, PySide6, evdev/uinput (Linux), vgamepad + Interception (Windows).

## Layout

- `src/keyboards_as_gamepads/` app code; `backends/linux.py`, `backends/windows.py`
- `tests/` runs with fake devices only
- `scripts/` checks, version bump, build, install helpers
- `_notes/reports/`, `_notes/plans/` audits and plans; tick plan boxes as you finish them

## Check your work

Run `./scripts/check.sh` before saying anything is done. It runs pyflakes and pytest.

- Known bugs are `xfail(strict=True)` tests. When you fix one, delete its marker.
- Never add an xfail or delete a test just to get a green run.
- Until phase 1 of `_notes/plans/1-audit-fixes.md` is done, pyflakes fails. Add no new findings.

## Safety

- Do not grab real input devices, create real uinput devices, or run the app, `install.sh`,
  `sudo`, `pkexec` or `udevadm` without asking. A bad grab can lock the user out of their keyboard.
- Tests must not touch `/dev/input`, `/dev/uinput` or `~/.config`.

## Rules

- `gui.py`, `block_dialog.py` and other shared modules must import on Windows.
  Import `evdev` only in the Linux backend or behind a platform check.
- Virtual pads keep `phys` starting with `multi-kbd/`, or the app detects its own pads.
- Windows is not tested on real hardware. Never report it as working.

## Version

One version, in `src/keyboards_as_gamepads/__init__.py`. Never write it anywhere else.
For each shipped change run `python3 scripts/bump_version.py patch|minor|major`, then fill in
the changelog entry. patch: bugfix. minor: new feature or behavior change. major: breaking change.
One bump per release, not per commit.

## Git

Commit only when the user asks. Keep their uncommitted work intact.

## Skills (`.agents/skills/`)

| Skill | Use when |
| --- | --- |
| `systematic-debugging` | Any bug or failing test, before proposing a fix |
| `verification-before-completion` | Before claiming done or fixed |
| `ponytail` | Writing or changing code |
| `git-workflow` | Committing (only when asked) |
| `input-testing` | Touching backends or device handling |
| `release` | Preparing a release |
