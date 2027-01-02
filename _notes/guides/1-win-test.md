# Windows Testing Guide (`4.1` / `4.2`)

## Before Testing
1. Verify downloaded driver installers against the pinned SHA-256 hashes in `scripts/build_windows_wine.sh`:
   - `ViGEmBus_1.22.0_x64_x86_arm64.exe` (`89220a7865076b342892f98865f3499fb7c4cfd673159e89d352c360fd014c6a`)
   - `Interception.zip` (`ad038963d6413055765128b0b931f6e765147c9916dba79e65d872b261f9af10`)
   - `HidHide_1.5.230_x64.exe` (`f4bbbcb82e6258641b887c74bc81c4c5f66e4aa811808dfc304347687b7605f6`) *(optional, hides physical controllers)*
2. Install ViGEmBus 1.22.0 + Interception 1.0.1 (and optionally HidHide 1.5.230), then **reboot**.
3. Confirm the rebuilt Windows app (`dist/KeyboardsAsGamepads`) contains `pygame` and `vgamepad` (`ViGEmClient.dll`) (**2.3**).

## Hardware Checklist (`4.2`)
1. Open the app and verify connected keyboards and physical controllers appear in **Available Devices**.
2. Press keys on an unassigned keyboard and buttons/sticks on an unassigned controller to confirm the golden glow works even when no keyboard key is pressed.
3. Add a keyboard as **Player 1** (default name `Virtual Pad P1`), start it with `x360`, verify it shows up on `hardwaretester.com/gamepad`, and verify toggle keys (`F10` / `NumLock`) switch cleanly between **Gamepad** and **Passthrough**.
4. Add a physical controller as **Player 2**, test both `x360` and `sony` profiles, and verify **Block Keys** & replacement mapping work cleanly.
5. Verify no keys are stolen between the passive monitor and active players. If needed, update `DeviceMonitor.run()` and `ControllerWorker.run()` in `src/keyboards_as_gamepads/backends/windows.py` to use `await_input()` and `devices[i].receive()` (**4.1**).
6. Test in a game (e.g. Blur) and confirm no duplicate controller appears when HidHide is configured.
