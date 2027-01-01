## Still needs attention

| # | Finding | What to do |
|---|---|---|
| 1 | **New Windows bug:** the permission check now only checks that `vgamepad` is installed. Importing it is what detects a missing ViGEmBus driver, so that warning is lost | Restore the real import, with `# noqa` |
| 2 | Your AppImage (17:06:56) was written only 7 seconds after the last `linux.py` change, so it likely doesn't include it | Rebuild |
| 3 | Plan 1 fixes are in the code but uncommitted and not in the 0.4.1 changelog | Commit them and add them to the changelog |
| 4 | Hardware checklist is ticked for `x360`, `sony` and `tekken`, but I've only seen proof for `x360` | If you didn't test the other two, untick it |
| 5 | 0.4 is ticked, but `ABS_Z` is still blocked in your config | Harmless, just inaccurate |
