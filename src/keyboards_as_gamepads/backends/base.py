"""Base types and backend interface for platform-specific input/gamepad drivers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Protocol


@dataclass(frozen=True)
class DeviceInfo:
    path: str
    name: str
    phys: str
    by_id: str | None = None
    kind: str = "keyboard"  # "keyboard" | "gamepad"
    vendor: int = 0
    product: int = 0


class WorkerProtocol(Protocol):
    gamepad_mode: bool

    def run(self) -> None: ...
    def stop(self) -> None: ...
    def toggle_mode(self) -> None: ...


class DeviceMonitorProtocol(Protocol):
    def set_paths(self, paths: list[str]) -> None: ...
    def stop(self) -> None: ...
    def run(self, on_activity: Callable[[str, str], None]) -> None: ...
