### What to test when you have a Windows machine (`4.2`)
1. Install ViGEmBus 1.22.0 + Interception driver and reboot.
2. Open the app and verify connected keyboards and controllers appear in **Available Devices**.
3. Press keys on an unassigned keyboard and buttons/sticks on an unassigned controller to confirm the golden glow.
4. Add a keyboard as **Player 1**, start it with `x360`, verify it shows up on `hardwaretester.com/gamepad` and toggle keys (`F10` / `NumLock`) switch cleanly between Gamepad and Passthrough.
5. Add a physical controller as **Player 2**, test both `x360` and `sony` profiles, and verify no keys are stolen between the monitor and active players.
