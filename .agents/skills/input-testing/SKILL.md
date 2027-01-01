---
name: input-testing
description: Use when changing backends or device handling, to test with fake devices and know what needs real hardware.
---

# Input testing

## Fakes
- `tests/conftest.py` blocks real `InputDevice` and `UInput` in every test.
- Use the `fake_pad` fixture for Linux bridge tests. It records writes to the virtual pad.
- For Windows, put fake `vgamepad`, `pygame` or `interception` modules in `sys.modules`.
  A fake must copy the real library's method names. Check them in the installed package.

## Needs real hardware (ask the user to run these)
- [ ] Keyboard start, toggle with F10 and NumLock, stop: no stuck or leaked keys
- [ ] Xbox or PlayStation pad bridged: buttons, both sticks, triggers, D-pad
- [ ] Generic USB pad: right stick
- [ ] Unplug while running, then replug
- [ ] Game sees one pad per player
- [ ] Windows: all of the above on a real Windows machine
