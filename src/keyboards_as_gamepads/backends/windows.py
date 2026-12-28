"""Windows backend scaffold (ViGEmBus via vgamepad + Interception)."""

from __future__ import annotations

import threading
from typing import Callable

from .base import DeviceInfo


def check_permissions(_denied_paths: list[str]) -> str | None:
    missing: list[str] = []
    try:
        import vgamepad  # noqa: F401
    except ImportError:
        missing.append("vgamepad (and ViGEmBus 1.22.0 driver)")
    try:
        import interception  # noqa: F401
    except ImportError:
        missing.append("interception-python (and Interception driver)")
    if not missing:
        return None
    return (
        "Windows backend requires: "
        + ", ".join(missing)
        + "\nInstall with: pip install keyboards-as-gamepads[windows]"
    )


def list_input_devices() -> tuple[list[DeviceInfo], list[str]]:
    # TODO: Enumerate Interception keyboard/device handles on Windows.
    return [], []


class DeviceMonitor:
    def __init__(self) -> None:
        self._stop = threading.Event()

    def set_paths(self, paths: list[str]) -> None:
        pass

    def stop(self) -> None:
        self._stop.set()

    def run(self, on_activity: Callable[[str, str], None]) -> None:
        self._stop.wait()


class ControllerWorker:
    def __init__(self, kbd_path: str, name: str, profile: str = "x360", **kwargs) -> None:
        self.gamepad_mode = True
        self._on_status = kwargs.get("on_status")
        self._on_log = kwargs.get("on_log")

    def stop(self) -> None:
        pass

    def toggle_mode(self) -> None:
        pass

    def run(self) -> None:
        msg = "Windows Interception + ViGEmBus worker is not implemented yet."
        if self._on_log:
            self._on_log(msg)
        if self._on_status:
            self._on_status("error", msg)


class GamepadBridgeWorker(ControllerWorker):
    pass
