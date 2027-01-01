"""Shared fakes. No test may touch real input devices or the user's config."""

from types import SimpleNamespace
import os

import pytest
from evdev import ecodes as e

from keyboards_as_gamepads import config
from keyboards_as_gamepads.backends import linux


def _forbidden(*args, **kwargs):
    raise AssertionError("test tried to open a real input device")


@pytest.fixture(autouse=True)
def isolate(monkeypatch, tmp_path):
    monkeypatch.setattr(linux.evdev, "InputDevice", _forbidden)
    monkeypatch.setattr(linux, "UInput", _forbidden)
    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "bindings.json")


class FakeUInput:
    def __init__(self, *args, **kwargs):
        self.writes = []

    def write(self, ev_type, code, value):
        self.writes.append((ev_type, code, value))

    def syn(self):
        pass

    def close(self):
        pass


@pytest.fixture
def fake_pad(monkeypatch):
    """Run a GamepadBridgeWorker against a fake pad with the given axes and events."""
    read_fd, write_fd = os.pipe()
    os.write(write_fd, b"x")  # keeps select() ready

    def run(axes, events=(), profile="x360", blocked_inputs=None, blocked_replacements=None, abs_values=None, active_keys=None):
        statuses, outputs = [], []
        worker = linux.GamepadBridgeWorker(
            "/dev/input/fake", "test",
            profile=profile,
            on_status=lambda state, detail: statuses.append(state),
            on_log=lambda msg: None,
            blocked_inputs=blocked_inputs,
            blocked_replacements=blocked_replacements,
        )

        class Device:
            name, phys = "Fake pad", ""

            def __init__(self, path):
                pass

            def capabilities(self, **kwargs):
                return {e.EV_ABS: [(a, SimpleNamespace(min=0, max=255)) for a in axes]}

            def absinfo(self, axis):
                return SimpleNamespace(value=(abs_values or {}).get(axis, 128))

            def active_keys(self):
                return list(active_keys or ())

            def read(self):
                worker.stop()
                return [SimpleNamespace(type=t, code=c, value=v) for t, c, v in events]

            def fileno(self):
                return read_fd

            def grab(self):
                pass

            ungrab = close = grab

        def make_uinput(*args, **kwargs):
            outputs.append(FakeUInput())
            return outputs[-1]

        monkeypatch.setattr(linux.evdev, "InputDevice", Device)
        monkeypatch.setattr(linux, "UInput", make_uinput)
        monkeypatch.setattr(linux, "_find_matching_hidraw", lambda *a: [])
        worker.run()
        return statuses, outputs[0].writes

    yield run
    os.close(read_fd)
    os.close(write_fd)
