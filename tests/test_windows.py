"""Windows backend checked with fake libraries. This is not a real Windows test."""

import subprocess
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock

import pytest

from keyboards_as_gamepads.backends import windows

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.xfail(strict=True, reason="plan 1.3: gui imports evdev on Windows")
def test_gui_imports_without_evdev():
    code = (
        "import sys, PySide6.QtWidgets; sys.modules['evdev'] = None; sys.platform = 'win32';"
        "import keyboards_as_gamepads.gui"
    )
    result = subprocess.run(
        [sys.executable, "-B", "-c", code], cwd=ROOT / "src", capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr


def bridge(monkeypatch, profile):
    pygame, vg = MagicMock(), MagicMock()
    joy = pygame.joystick.Joystick.return_value
    joy.get_numbuttons.return_value = 1
    joy.get_numaxes.return_value = 0
    joy.get_button.return_value = True
    monkeypatch.setitem(sys.modules, "pygame", pygame)
    monkeypatch.setitem(sys.modules, "vgamepad", vg)
    statuses = []
    worker = windows.GamepadBridgeWorker(
        "joy:0", "test", profile=profile,
        on_status=lambda state, detail: statuses.append(state),
        on_log=lambda msg: None,
    )
    pygame.event.pump.side_effect = worker.stop
    worker.run()
    return statuses, vg


@pytest.mark.xfail(strict=True, reason="plan 1.4: button maps are undefined")
def test_controller_bridge_runs(monkeypatch):
    statuses, _ = bridge(monkeypatch, "x360")
    assert "error" not in statuses


@pytest.mark.xfail(strict=True, reason="plan 2.2: profile checks 'ds4', not 'sony'")
def test_sony_profile_makes_ds4(monkeypatch):
    _, vg = bridge(monkeypatch, "sony")
    assert vg.VDS4Gamepad.called


@pytest.mark.xfail(strict=True, reason="plan 2.3: pygame is not a dependency")
def test_pygame_is_declared():
    assert "pygame" in (ROOT / "pyproject.toml").read_text(encoding="utf-8")


@pytest.mark.xfail(strict=True, reason="plan 4.1: wrong interception-python API")
def test_keyboards_are_listed(monkeypatch):
    # Same shape as interception-python 1.13.6: devices[i].get_HWID()
    class Interception:
        def __init__(self):
            self.devices = [SimpleNamespace(get_HWID=lambda: "HID\\KBD")] + [
                SimpleNamespace(get_HWID=lambda: None) for _ in range(19)
            ]

        def destroy(self):
            pass

    module = ModuleType("interception")
    module.Interception, module.MAX_DEVICES = Interception, 20
    monkeypatch.setitem(sys.modules, "interception", module)
    monkeypatch.setitem(sys.modules, "pygame", None)
    devices, _ = windows.list_input_devices()
    assert [d.kind for d in devices] == ["keyboard"]
