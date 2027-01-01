---
name: release
description: Use when preparing a release or building installers and packages.
---

# Release

1. `./scripts/check.sh` passes.
2. `python3 scripts/bump_version.py patch|minor|major`, then write the changelog entry.
3. `./scripts/check.sh` again.
4. Build: `scripts/build_appimage.sh`, `scripts/build_windows_wine.sh`.
5. Run the built app. Do the hardware checklist in `input-testing` with the user.
6. Do not publish or tag unless the user asks. Do not call untested platforms working.
