import pytest
from evdev import ecodes as e

from conftest import FakeUInput
from keyboards_as_gamepads.backends import linux

XBOX_AXES = [e.ABS_X, e.ABS_Y, e.ABS_RX, e.ABS_RY, e.ABS_Z, e.ABS_RZ]
GENERIC_AXES = [e.ABS_X, e.ABS_Y, e.ABS_Z, e.ABS_RX, e.ABS_RZ, e.ABS_HAT0X, e.ABS_HAT0Y]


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


def test_xbox_pad_bridges(fake_pad):
    statuses, _ = fake_pad(XBOX_AXES)
    assert "bridged" in statuses


def test_generic_pad_right_stick(fake_pad):
    _, writes = fake_pad(GENERIC_AXES, [(e.EV_ABS, e.ABS_RX, 255), (e.EV_ABS, e.ABS_RZ, 255)])
    assert (e.EV_ABS, e.ABS_RX, 32767) in writes
    assert (e.EV_ABS, e.ABS_RY, 32767) in writes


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


def test_generic_sync_state_centers_sticks_and_zeroes_triggers(fake_pad):
    _, writes = fake_pad(GENERIC_AXES, [])
    assert (e.EV_ABS, e.ABS_RX, 0) in writes
    assert (e.EV_ABS, e.ABS_RY, 0) in writes
    assert (e.EV_ABS, e.ABS_Z, 0) in writes
    assert (e.EV_ABS, e.ABS_RZ, 0) in writes


def test_event_label_returns_string():
    label = linux.DeviceMonitor._event_label(e.EV_KEY, e.BTN_SOUTH)
    assert isinstance(label, str)
    assert label == "BTN_SOUTH"


def test_sony_digital_triggers_emit_tl2_tr2(fake_pad):
    _, writes = fake_pad(
        GENERIC_AXES,
        [(e.EV_KEY, e.BTN_BASE, 1), (e.EV_KEY, e.BTN_BASE2, 1)],
        profile="sony",
    )
    assert (e.EV_KEY, e.BTN_TL2, 1) in writes
    assert (e.EV_KEY, e.BTN_TR2, 1) in writes


def test_generic_sync_state_remaps_held_stick_at_start(fake_pad):
    _, writes = fake_pad(GENERIC_AXES, [], abs_values={e.ABS_RZ: 255})
    assert (e.EV_ABS, e.ABS_RY, 32767) in writes


def test_sony_sync_state_trigger_held_at_start_emits_tl2(fake_pad):
    _, writes = fake_pad(GENERIC_AXES, [], profile="sony", active_keys={e.BTN_BASE})
    assert (e.EV_KEY, e.BTN_TL2, 1) in writes


def test_blocking_stick_axis_leaves_it_centered(fake_pad):
    _, writes = fake_pad(
        GENERIC_AXES,
        [(e.EV_ABS, e.ABS_X, 255)],
        blocked_inputs=["ABS_X"],
    )
    assert (e.EV_ABS, e.ABS_X, 0) in writes
    assert (e.EV_ABS, e.ABS_X, 32767) not in writes


def test_blocking_and_replacement_same_across_profiles(fake_pad):
    for profile in ("x360", "sony"):
        _, writes = fake_pad(
            GENERIC_AXES,
            [(e.EV_KEY, e.BTN_TRIGGER, 1), (e.EV_KEY, e.BTN_PINKIE, 1)],
            profile=profile,
            blocked_inputs=["BTN_TRIGGER"],
            blocked_replacements={"BTN_TRIGGER": "BTN_PINKIE"},
        )
        assert (e.EV_KEY, e.BTN_NORTH, 1) in writes
        assert (e.EV_KEY, e.BTN_TR, 1) not in writes
