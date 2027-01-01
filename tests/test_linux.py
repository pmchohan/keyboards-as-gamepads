import pytest
from evdev import ecodes as e

from conftest import FakeUInput
from keyboards_as_gamepads.backends import linux

XBOX_AXES = [e.ABS_X, e.ABS_Y, e.ABS_RX, e.ABS_RY, e.ABS_Z, e.ABS_RZ]
GENERIC_AXES = [e.ABS_X, e.ABS_Y, e.ABS_Z, e.ABS_RZ]


def test_custom_binding():
    keymap, directions, _ = linux.build_keymap({"up": "KEY_I", "east": "KEY_P"})
    assert directions["up"] == e.KEY_I
    assert keymap[e.KEY_P] == (e.EV_KEY, e.BTN_EAST, 1)


@pytest.mark.parametrize("value, expected", [(0, -32768), (128, 0), (255, 32767)])
def test_scale_to_x360(value, expected):
    assert linux._scale_axis(value, 0, 255, -32768, 32767) == expected


def test_opposite_directions_cancel():
    ui = FakeUInput()
    linux.update_directions(ui, {e.KEY_A, e.KEY_D}, linux.PROFILES["x360"])
    assert (e.EV_ABS, e.ABS_HAT0X, 0) in ui.writes


def test_generic_pad_button(fake_pad):
    statuses, writes = fake_pad(GENERIC_AXES, [(e.EV_KEY, e.BTN_SOUTH, 1)])
    assert "bridged" in statuses
    assert (e.EV_KEY, e.BTN_SOUTH, 1) in writes


@pytest.mark.xfail(strict=True, reason="plan 1.1: dev_keys is undefined")
def test_xbox_pad_bridges(fake_pad):
    statuses, _ = fake_pad(XBOX_AXES)
    assert "bridged" in statuses


@pytest.mark.xfail(strict=True, reason="plan 1.2: _scale is undefined")
def test_generic_pad_right_stick(fake_pad):
    _, writes = fake_pad(GENERIC_AXES, [(e.EV_ABS, e.ABS_Z, 255)])
    assert (e.EV_ABS, e.ABS_RX, 32767) in writes


@pytest.mark.xfail(strict=True, reason="plan 2.1: 'stopped' hides the error")
def test_error_status_survives(monkeypatch):
    def broken(path):
        raise OSError(13, "denied")

    monkeypatch.setattr(linux.evdev, "InputDevice", broken)
    statuses = []
    linux.ControllerWorker(
        "/dev/input/fake", "test",
        on_status=lambda state, detail: statuses.append(state),
        on_log=lambda msg: None,
    ).run()
    assert statuses[-1] == "error"
