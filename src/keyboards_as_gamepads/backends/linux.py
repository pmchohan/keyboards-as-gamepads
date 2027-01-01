"""Linux backend using evdev and uinput."""

from __future__ import annotations

import errno
import fcntl
import os
from pathlib import Path
import re
import selectors
import threading
import time
from typing import Callable

import evdev
from evdev import AbsInfo, UInput, ecodes as e

from ..config import (
    DEFAULT_BINDINGS,
    DEFAULT_TOGGLE_KEYS,
    DIRECTION_ACTIONS,
    RIGHT_STICK_ACTIONS,
    TOGGLE_COOLDOWN,
    format_key_name,
)
from .base import DeviceInfo

STICKS = (e.ABS_X, e.ABS_Y, e.ABS_RX, e.ABS_RY)
TRIGGERS = (e.ABS_Z, e.ABS_RZ)
HAT = (e.ABS_HAT0X, e.ABS_HAT0Y)

ACTION_SPECS: dict[str, tuple[int, int, int]] = {
    "up": (e.EV_ABS, e.ABS_HAT0Y, -1),
    "down": (e.EV_ABS, e.ABS_HAT0Y, 1),
    "left": (e.EV_ABS, e.ABS_HAT0X, -1),
    "right": (e.EV_ABS, e.ABS_HAT0X, 1),
    "rs_up": (e.EV_ABS, e.ABS_RY, -1),
    "rs_down": (e.EV_ABS, e.ABS_RY, 1),
    "rs_left": (e.EV_ABS, e.ABS_RX, -1),
    "rs_right": (e.EV_ABS, e.ABS_RX, 1),
    "north": (e.EV_KEY, e.BTN_NORTH, 1),
    "east": (e.EV_KEY, e.BTN_EAST, 1),
    "west": (e.EV_KEY, e.BTN_WEST, 1),
    "south": (e.EV_KEY, e.BTN_SOUTH, 1),
    "lb": (e.EV_KEY, e.BTN_TL, 1),
    "rb": (e.EV_KEY, e.BTN_TR, 1),
    "lt": (e.EV_ABS, e.ABS_Z, 255),
    "rt": (e.EV_ABS, e.ABS_RZ, 255),
    "start": (e.EV_KEY, e.BTN_START, 1),
    "select": (e.EV_KEY, e.BTN_SELECT, 1),
}

X360_CAP = {
    e.EV_KEY: (
        e.BTN_SOUTH, e.BTN_EAST, e.BTN_WEST, e.BTN_NORTH,
        e.BTN_TL, e.BTN_TR,
        e.BTN_SELECT, e.BTN_START, e.BTN_MODE,
        e.BTN_THUMBL, e.BTN_THUMBR,
    ),
    e.EV_ABS: (
        [(axis, AbsInfo(0, -32768, 32767, 0, 4096, 0)) for axis in STICKS]
        + [(axis, AbsInfo(0, 0, 255, 0, 0, 0)) for axis in TRIGGERS]
        + [(axis, AbsInfo(0, -1, 1, 0, 0, 0)) for axis in HAT]
    ),
}

SONY_CAP = {
    e.EV_KEY: (
        e.BTN_SOUTH, e.BTN_EAST, e.BTN_WEST, e.BTN_NORTH,
        e.BTN_TL, e.BTN_TR, e.BTN_TL2, e.BTN_TR2,
        e.BTN_SELECT, e.BTN_START, e.BTN_MODE,
        e.BTN_THUMBL, e.BTN_THUMBR,
    ),
    e.EV_ABS: (
        [(axis, AbsInfo(128, 0, 255, 0, 15, 0)) for axis in STICKS]
        + [(axis, AbsInfo(0, 0, 255, 0, 0, 0)) for axis in TRIGGERS]
        + [(axis, AbsInfo(0, -1, 1, 0, 0, 0)) for axis in HAT]
    ),
}

TRIGGER_BUTTONS = {e.ABS_Z: e.BTN_TL2, e.ABS_RZ: e.BTN_TR2}

PROFILES = {
    "x360": {
        "cap": X360_CAP,
        "vendor": 0x045e,
        "product": 0x028e,
        "version": 0x0114,
        "stick_range": (-32768, 0, 32767),
        "mirror_stick": True,
        "digital_triggers": False,
    },
    "tekken": {
        "cap": X360_CAP,
        "vendor": 0x045e,
        "product": 0x028e,
        "version": 0x0114,
        "stick_range": (-32768, 0, 32767),
        "mirror_stick": False,
        "digital_triggers": False,
    },
    "sony": {
        "cap": SONY_CAP,
        "vendor": 0x054c,
        "product": 0x09cc,
        "version": 0x0111,
        "stick_range": (0, 128, 255),
        "mirror_stick": True,
        "digital_triggers": True,
    },
}

REQUIRED_KBD_KEYS = {e.KEY_A, e.KEY_D, e.KEY_S, e.KEY_W, e.KEY_ENTER, e.KEY_SPACE}
GAMEPAD_DETECT_KEYS = {
    e.BTN_SOUTH, e.BTN_EAST, e.BTN_NORTH, e.BTN_WEST,
    e.BTN_GAMEPAD, e.BTN_JOYSTICK, e.BTN_TRIGGER_HAPPY1,
}
IGNORED_GAMEPAD_NAME_PARTS = ("motion sensors", "touchpad", "stylus")

GAMEPAD_BUTTON_MAP = {
    e.BTN_SOUTH: e.BTN_SOUTH,
    e.BTN_EAST: e.BTN_EAST,
    e.BTN_WEST: e.BTN_WEST,
    e.BTN_NORTH: e.BTN_NORTH,
    e.BTN_TL: e.BTN_TL,
    e.BTN_TR: e.BTN_TR,
    e.BTN_SELECT: e.BTN_SELECT,
    e.BTN_START: e.BTN_START,
    e.BTN_MODE: e.BTN_MODE,
    e.BTN_THUMBL: e.BTN_THUMBL,
    e.BTN_THUMBR: e.BTN_THUMBR,
    # Generic HID / DragonRise USB joystick buttons (0x120-0x12b)
    e.BTN_TRIGGER: e.BTN_NORTH,
    e.BTN_THUMB: e.BTN_EAST,
    e.BTN_THUMB2: e.BTN_SOUTH,
    e.BTN_TOP: e.BTN_WEST,
    e.BTN_TOP2: e.BTN_TL,
    e.BTN_PINKIE: e.BTN_TR,
    e.BTN_BASE3: e.BTN_SELECT,
    e.BTN_BASE4: e.BTN_START,
    e.BTN_BASE5: e.BTN_THUMBL,
    e.BTN_BASE6: e.BTN_THUMBR,
}

DIGITAL_TRIGGER_TO_AXIS = {
    e.BTN_TL2: e.ABS_Z,
    e.BTN_TR2: e.ABS_RZ,
    e.BTN_BASE: e.ABS_Z,
    e.BTN_BASE2: e.ABS_RZ,
}


def key_code_from_name(key_name: str | None) -> int | None:
    if not key_name:
        return None
    code = e.ecodes.get(key_name)
    return code if isinstance(code, int) else None


def build_keymap(
    bindings: dict[str, str] | None = None,
) -> tuple[dict[int, tuple[int, int, int]], dict[str, int], dict[str, int]]:
    merged = dict(DEFAULT_BINDINGS)
    if bindings:
        merged.update(bindings)
    keymap: dict[int, tuple[int, int, int]] = {}
    dir_codes: dict[str, int] = {}
    rs_codes: dict[str, int] = {}
    for action, spec in ACTION_SPECS.items():
        code = key_code_from_name(merged.get(action))
        if code is None:
            continue
        keymap[code] = spec
        if action in DIRECTION_ACTIONS:
            dir_codes[action] = code
        elif action in RIGHT_STICK_ACTIONS:
            rs_codes[action] = code
    return keymap, dir_codes, rs_codes


def parse_toggle_keys(toggle_names: list[str] | None = None) -> set[int]:
    names = DEFAULT_TOGGLE_KEYS if toggle_names is None else toggle_names
    codes: set[int] = set()
    for name in names:
        code = key_code_from_name(name)
        if code is not None:
            codes.add(code)
    return codes


def make_phys(name: str) -> str:
    slug = re.sub(r"[^a-z0-9_-]+", "-", name.lower()).strip("-") or "pad"
    return f"multi-kbd/{slug}"


def check_permissions(denied_paths: list[str]) -> str | None:
    """Return a human-readable setup message if Linux permissions are missing, else None."""
    uinput_ok = os.access("/dev/uinput", os.R_OK | os.W_OK)
    issues: list[str] = []
    if denied_paths:
        issues.append(f"Cannot read {len(denied_paths)} /dev/input/event* device(s).")
    if not uinput_ok:
        issues.append("No read/write access to /dev/uinput.")
    if not issues:
        return None
    cmd = (
        'sudo usermod -aG input "$USER" && '
        "printf '%s\\n%s\\n' "
        "'KERNEL==\"uinput\", GROUP=\"input\", MODE=\"0660\", OPTIONS+=\"static_node=uinput\"' "
        "'SUBSYSTEM==\"hidraw\", ENV{ID_INPUT_JOYSTICK}==\"1\", GROUP=\"input\", MODE=\"0660\"' "
        "| sudo tee /etc/udev/rules.d/99-uinput.rules && "
        "sudo udevadm control --reload-rules && sudo udevadm trigger"
    )
    return (
        "Permission needed (no-sudo mode): "
        + " ".join(issues)
        + f"\nRun once, then log out and back in:\n{cmd}"
    )


def list_input_devices() -> tuple[list[DeviceInfo], list[str]]:
    by_id_map: dict[str, str] = {}
    by_id_dir = Path("/dev/input/by-id")
    if by_id_dir.exists():
        try:
            for link in by_id_dir.iterdir():
                if not link.is_symlink():
                    continue
                try:
                    target = str(link.resolve())
                except OSError:
                    continue
                if target not in by_id_map or "kbd" in link.name or "joystick" in link.name:
                    by_id_map[target] = link.name
        except PermissionError:
            pass

    devices: list[DeviceInfo] = []
    denied: list[str] = []
    event_paths = sorted(
        Path("/dev/input").glob("event*"),
        key=lambda p: int(p.name[5:]) if p.name[5:].isdigit() else 9999,
    )

    for path_obj in event_paths:
        path = str(path_obj)
        try:
            dev = evdev.InputDevice(path)
        except PermissionError:
            denied.append(path)
            continue
        except OSError:
            continue

        try:
            phys = dev.phys or ""
            if phys.startswith("multi-kbd/"):
                continue
            name = dev.name or path_obj.name
            caps = dev.capabilities(absinfo=False)
            keys = set(caps.get(e.EV_KEY, ()))

            kind: str | None = None
            if REQUIRED_KBD_KEYS.issubset(keys):
                kind = "keyboard"
            elif (
                (keys & GAMEPAD_DETECT_KEYS)
                and not any(part in name.lower() for part in IGNORED_GAMEPAD_NAME_PARTS)
            ):
                kind = "gamepad"

            if kind is None:
                continue

            devices.append(
                DeviceInfo(
                    path=path,
                    name=name,
                    phys=phys,
                    by_id=by_id_map.get(path),
                    kind=kind,
                    vendor=dev.info.vendor,
                    product=dev.info.product,
                )
            )
        finally:
            dev.close()

    return devices, denied


def release_gamepad(ui: UInput, profile_cfg: dict) -> None:
    _, stick_center, _ = profile_cfg["stick_range"]
    for code in profile_cfg["cap"][e.EV_KEY]:
        ui.write(e.EV_KEY, code, 0)
    for axis in STICKS:
        ui.write(e.EV_ABS, axis, stick_center)
    for axis in TRIGGERS + HAT:
        ui.write(e.EV_ABS, axis, 0)
    ui.syn()


def release_passthrough(ui: UInput, pressed_keys: set[int]) -> None:
    if not pressed_keys:
        return
    for code in pressed_keys:
        ui.write(e.EV_KEY, code, 0)
    pressed_keys.clear()
    ui.syn()


def update_directions(
    ui: UInput,
    pressed_keys: set[int],
    profile_cfg: dict,
    dir_codes: dict[str, int] | None = None,
) -> None:
    if dir_codes is None:
        left_code, right_code, up_code, down_code = e.KEY_A, e.KEY_D, e.KEY_W, e.KEY_S
    else:
        left_code = dir_codes.get("left", -1)
        right_code = dir_codes.get("right", -1)
        up_code = dir_codes.get("up", -1)
        down_code = dir_codes.get("down", -1)
    hat_x = int(right_code in pressed_keys) - int(left_code in pressed_keys)
    hat_y = int(down_code in pressed_keys) - int(up_code in pressed_keys)
    ui.write(e.EV_ABS, e.ABS_HAT0X, hat_x)
    ui.write(e.EV_ABS, e.ABS_HAT0Y, hat_y)
    if profile_cfg["mirror_stick"]:
        stick_min, stick_center, stick_max = profile_cfg["stick_range"]
        stick_x = stick_min if hat_x < 0 else (stick_max if hat_x > 0 else stick_center)
        stick_y = stick_min if hat_y < 0 else (stick_max if hat_y > 0 else stick_center)
        ui.write(e.EV_ABS, e.ABS_X, stick_x)
        ui.write(e.EV_ABS, e.ABS_Y, stick_y)
    ui.syn()


def update_right_stick(
    ui: UInput,
    pressed_keys: set[int],
    profile_cfg: dict,
    rs_codes: dict[str, int],
) -> None:
    left_code = rs_codes.get("rs_left", -1)
    right_code = rs_codes.get("rs_right", -1)
    up_code = rs_codes.get("rs_up", -1)
    down_code = rs_codes.get("rs_down", -1)
    rx = int(right_code in pressed_keys) - int(left_code in pressed_keys)
    ry = int(down_code in pressed_keys) - int(up_code in pressed_keys)
    stick_min, stick_center, stick_max = profile_cfg["stick_range"]
    ui.write(e.EV_ABS, e.ABS_RX, stick_min if rx < 0 else (stick_max if rx > 0 else stick_center))
    ui.write(e.EV_ABS, e.ABS_RY, stick_min if ry < 0 else (stick_max if ry > 0 else stick_center))
    ui.syn()


class DeviceMonitor:
    """Passively monitors unassigned Linux evdev devices for activity."""

    def __init__(self) -> None:
        self._stop_event = threading.Event()
        self._paths_lock = threading.Lock()
        self._paths: set[str] = set()
        self._dirty = threading.Event()

    def set_paths(self, paths: list[str]) -> None:
        with self._paths_lock:
            self._paths = set(paths)
        self._dirty.set()

    def stop(self) -> None:
        self._stop_event.set()
        self._dirty.set()

    _PREFERRED_KEY_NAMES: dict[int, str] = {
        e.BTN_SOUTH: "BTN_SOUTH",
        e.BTN_EAST: "BTN_EAST",
        e.BTN_NORTH: "BTN_NORTH",
        e.BTN_WEST: "BTN_WEST",
        e.BTN_TRIGGER: "BTN_TRIGGER",
    }

    @staticmethod
    def _event_label(ev_type: int, code: int) -> str:
        if ev_type == e.EV_KEY:
            if code in DeviceMonitor._PREFERRED_KEY_NAMES:
                return DeviceMonitor._PREFERRED_KEY_NAMES[code]
            name = e.KEY.get(code) or e.BTN.get(code)
            if isinstance(name, (tuple, list)):
                for candidate in name:
                    if isinstance(candidate, str) and (
                        candidate.startswith("BTN_") or candidate.startswith("KEY_")
                    ):
                        return candidate
                return str(name[0]) if name else f"BTN_{code}"
            return str(name) if name else f"BTN_{code}"
        name = e.ABS.get(code)
        if isinstance(name, (tuple, list)):
            return str(name[0]) if name else f"ABS_{code}"
        return str(name) if name else f"ABS_{code}"

    def _close_devices(
        self,
        selector: selectors.BaseSelector,
        open_devs: dict[str, evdev.InputDevice],
    ) -> None:
        for path in list(open_devs.keys()):
            dev = open_devs.pop(path)
            try:
                selector.unregister(dev)
            except (KeyError, ValueError, OSError):
                pass
            try:
                dev.close()
            except OSError:
                pass

    def run(self, on_activity: Callable[[str, str], None]) -> None:
        open_devs: dict[str, evdev.InputDevice] = {}
        abs_ranges: dict[str, dict[int, tuple[int, int, int]]] = {}
        with selectors.DefaultSelector() as selector:
            try:
                while not self._stop_event.is_set():
                    if self._dirty.is_set():
                        self._dirty.clear()
                        with self._paths_lock:
                            desired = set(self._paths)

                        for path in list(open_devs.keys()):
                            if path not in desired:
                                dev = open_devs.pop(path)
                                abs_ranges.pop(path, None)
                                try:
                                    selector.unregister(dev)
                                except (KeyError, ValueError, OSError):
                                    pass
                                try:
                                    dev.close()
                                except OSError:
                                    pass

                        for path in desired:
                            if path in open_devs:
                                continue
                            try:
                                dev = evdev.InputDevice(path)
                                ranges: dict[int, tuple[int, int, int]] = {}
                                for axis, info in dev.capabilities(absinfo=True).get(e.EV_ABS, ()):
                                    if axis in STICKS + TRIGGERS + HAT:
                                        center = 0 if axis in TRIGGERS else (info.min + info.max) // 2
                                        ranges[axis] = (info.min, center, info.max)
                                abs_ranges[path] = ranges
                                selector.register(dev, selectors.EVENT_READ, data=path)
                                open_devs[path] = dev
                            except OSError:
                                continue

                    if not open_devs:
                        self._dirty.wait(timeout=0.15)
                        continue

                    try:
                        ready = selector.select(timeout=0.15)
                    except (OSError, ValueError):
                        self._dirty.set()
                        continue

                    for key, _ in ready:
                        dev = key.fileobj
                        path = key.data
                        try:
                            events = list(dev.read())
                        except BlockingIOError:
                            continue
                        except OSError:
                            open_devs.pop(path, None)
                            abs_ranges.pop(path, None)
                            try:
                                selector.unregister(dev)
                            except (KeyError, ValueError, OSError):
                                pass
                            try:
                                dev.close()
                            except OSError:
                                pass
                            continue

                        ranges = abs_ranges.get(path, {})
                        for event in events:
                            if event.type == e.EV_KEY and event.value == 1:
                                on_activity(path, self._event_label(e.EV_KEY, event.code))
                            elif event.type == e.EV_ABS and event.code in ranges:
                                amin, center, amax = ranges[event.code]
                                span = max(1, amax - amin)
                                if event.code in HAT and event.value != 0:
                                    on_activity(path, self._event_label(e.EV_ABS, event.code))
                                elif event.code in TRIGGERS and (event.value - amin) > span * 0.25:
                                    on_activity(path, self._event_label(e.EV_ABS, event.code))
                                elif event.code in STICKS and abs(event.value - center) > span * 0.25:
                                    on_activity(path, self._event_label(e.EV_ABS, event.code))
            finally:
                self._close_devices(selector, open_devs)


class ControllerWorker:
    """Runs one keyboard -> virtual gamepad + passthrough loop until stopped."""

    def __init__(
        self,
        kbd_path: str,
        name: str,
        profile: str = "x360",
        on_status: Callable[[str, str], None] | None = None,
        on_log: Callable[[str], None] | None = None,
        bindings: dict[str, str] | None = None,
        toggle_keys: list[str] | None = None,
        on_activity: Callable[[str, str], None] | None = None,
    ) -> None:
        if profile not in PROFILES:
            raise ValueError(f"Unknown profile: {profile}")
        self.kbd_path = kbd_path
        self.name = name
        self.profile = profile
        self.profile_cfg = PROFILES[profile]
        self._on_status = on_status
        self._on_log = on_log
        self._on_activity = on_activity
        self._keymap, self._dir_codes, self._rs_codes = build_keymap(bindings)
        self._dir_key_set = set(self._dir_codes.values())
        self._rs_key_set = set(self._rs_codes.values())
        self._toggle_names = list(DEFAULT_TOGGLE_KEYS if toggle_keys is None else toggle_keys)
        self._toggle_codes = parse_toggle_keys(self._toggle_names)
        self._stop_event = threading.Event()
        self._mode_lock = threading.Lock()
        self._pending_mode: bool | None = None
        self.gamepad_mode = True

    def _log(self, msg: str) -> None:
        if self._on_log is not None:
            self._on_log(msg)
        else:
            print(msg)

    def _status(self, state: str, detail: str = "") -> None:
        if self._on_status is not None:
            self._on_status(state, detail)

    def stop(self) -> None:
        self._stop_event.set()

    def toggle_mode(self) -> None:
        with self._mode_lock:
            target = (not self._pending_mode) if self._pending_mode is not None else (not self.gamepad_mode)
            self._pending_mode = target

    def _apply_mode(
        self,
        new_mode: bool,
        gamepad_ui: UInput,
        passthrough_ui: UInput,
        gamepad_pressed: set[int],
        passthrough_pressed: set[int],
    ) -> None:
        if new_mode == self.gamepad_mode:
            return
        if not new_mode:
            release_gamepad(gamepad_ui, self.profile_cfg)
            gamepad_pressed.clear()
            self.gamepad_mode = False
            self._status("passthrough", self.profile)
            self._log(f"[{self.name}] DISCONNECTED (passthrough)")
        else:
            release_passthrough(passthrough_ui, passthrough_pressed)
            self.gamepad_mode = True
            self._status("gamepad", self.profile)
            self._log(f"[{self.name}] CONNECTED (gamepad, profile={self.profile})")

    def run(self) -> None:
        dev = None
        gamepad_ui = None
        passthrough_ui = None
        is_grabbed = False
        gamepad_pressed: set[int] = set()
        passthrough_pressed: set[int] = set()
        last_toggle = 0.0
        had_error = False
        phys_base = make_phys(self.name)

        try:
            dev = evdev.InputDevice(self.kbd_path)
            gamepad_ui = UInput(
                self.profile_cfg["cap"],
                name=self.name,
                vendor=self.profile_cfg["vendor"],
                product=self.profile_cfg["product"],
                version=self.profile_cfg["version"],
                phys=phys_base,
            )
            passthrough_ui = UInput.from_device(
                dev,
                name=f"{self.name} Passthrough",
                phys=f"{phys_base}-kbd",
                filtered_types=(e.EV_SYN, e.EV_FF, e.EV_LED, e.EV_REP),
            )

            dev.grab()
            is_grabbed = True
            self.gamepad_mode = True
            release_gamepad(gamepad_ui, self.profile_cfg)
            self._status("gamepad", self.profile)
            toggle_labels = " / ".join(format_key_name(k) for k in self._toggle_names if k) or "none"
            self._log(f"[{self.name}] CONNECTED (gamepad, profile={self.profile})")
            self._log(f"Press {toggle_labels} on this keyboard to toggle gamepad/passthrough.")

            with selectors.DefaultSelector() as selector:
                selector.register(dev, selectors.EVENT_READ)
                while not self._stop_event.is_set():
                    with self._mode_lock:
                        pending = self._pending_mode
                        self._pending_mode = None
                    if pending is not None:
                        self._apply_mode(pending, gamepad_ui, passthrough_ui, gamepad_pressed, passthrough_pressed)

                    ready = selector.select(timeout=0.1)
                    if not ready:
                        continue

                    try:
                        events = dev.read()
                    except BlockingIOError:
                        continue

                    for event in events:
                        if event.type != e.EV_KEY:
                            continue

                        if event.code in self._toggle_codes:
                            if event.value == 1:
                                if self._on_activity is not None:
                                    self._on_activity(self.kbd_path, "")
                                now = time.monotonic()
                                if now - last_toggle < TOGGLE_COOLDOWN:
                                    continue
                                last_toggle = now
                                self._apply_mode(
                                    not self.gamepad_mode,
                                    gamepad_ui,
                                    passthrough_ui,
                                    gamepad_pressed,
                                    passthrough_pressed,
                                )
                            continue

                        if self.gamepad_mode:
                            if event.code not in self._keymap or event.value == 2:
                                continue
                            if event.value == 1:
                                gamepad_pressed.add(event.code)
                                if self._on_activity is not None:
                                    self._on_activity(self.kbd_path, "")
                            elif event.value == 0:
                                gamepad_pressed.discard(event.code)

                            if event.code in self._dir_key_set:
                                update_directions(gamepad_ui, gamepad_pressed, self.profile_cfg, self._dir_codes)
                            elif event.code in self._rs_key_set:
                                update_right_stick(gamepad_ui, gamepad_pressed, self.profile_cfg, self._rs_codes)
                            else:
                                ev_type, ev_code, val = self._keymap[event.code]
                                pressed = event.value == 1
                                gamepad_ui.write(ev_type, ev_code, val if pressed else 0)
                                if self.profile_cfg["digital_triggers"] and ev_code in TRIGGER_BUTTONS:
                                    gamepad_ui.write(e.EV_KEY, TRIGGER_BUTTONS[ev_code], int(pressed))
                                gamepad_ui.syn()
                        else:
                            if event.value == 1:
                                passthrough_pressed.add(event.code)
                                if self._on_activity is not None:
                                    self._on_activity(self.kbd_path, "")
                            elif event.value == 0:
                                passthrough_pressed.discard(event.code)
                            passthrough_ui.write(e.EV_KEY, event.code, event.value)
                            passthrough_ui.syn()
        except OSError as exc:
            if exc.errno == errno.ENODEV:
                self._log(f"[{self.name}] Device disconnected (ENODEV).")
                self._status("stopped", "disconnected")
            else:
                had_error = True
                self._log(f"[{self.name}] Error: {exc}")
                self._status("error", str(exc))
                if self._on_status is None:
                    raise
        except KeyboardInterrupt:
            pass
        finally:
            if gamepad_ui is not None:
                try:
                    release_gamepad(gamepad_ui, self.profile_cfg)
                except OSError:
                    pass
            if passthrough_ui is not None:
                try:
                    release_passthrough(passthrough_ui, passthrough_pressed)
                except OSError:
                    pass
            if dev is not None and is_grabbed:
                try:
                    dev.ungrab()
                except OSError:
                    pass
                self._log(f"[{self.name}] RELEASED")
            if gamepad_ui is not None:
                gamepad_ui.close()
            if passthrough_ui is not None:
                passthrough_ui.close()
            if dev is not None:
                dev.close()
            if not had_error:
                self._status("stopped", "")


def _scale_axis(value: int, src_min: int, src_max: int, dst_min: int, dst_max: int) -> int:
    if src_max == src_min:
        return (dst_min + dst_max) // 2
    if src_min == 0 and src_max == 255 and dst_min == -32768 and dst_max == 32767:
        return (value - 128) * 256 if value < 128 else (value - 128) * 32767 // 127
    if src_min == -32768 and src_max == 32767 and dst_min == 0 and dst_max == 255:
        return 128 if value == 0 else max(0, min(255, int(round((value + 32768) * 255 / 65535))))
    ratio = max(0.0, min(1.0, (value - src_min) / (src_max - src_min)))
    return int(round(dst_min + ratio * (dst_max - dst_min)))


def _find_matching_hidraw(dev_path: str, phys: str) -> list[str]:
    """Find /dev/hidraw* nodes belonging to the same physical HID device."""
    matches: list[str] = []
    event_name = Path(dev_path).name
    sys_dev = Path(f"/sys/class/input/{event_name}/device")
    try:
        resolved = sys_dev.resolve()
        for parent in (resolved, resolved.parent):
            hidraw_dir = parent / "hidraw"
            if hidraw_dir.is_dir():
                for node in sorted(hidraw_dir.iterdir()):
                    dev_node = f"/dev/{node.name}"
                    if os.path.exists(dev_node) and dev_node not in matches:
                        matches.append(dev_node)
    except OSError:
        pass

    if not matches and phys:
        for uevent in sorted(Path("/sys/class/hidraw").glob("hidraw*/device/uevent")):
            try:
                text = uevent.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if f"HID_PHYS={phys}" in text:
                dev_node = f"/dev/{uevent.parent.parent.name}"
                if os.path.exists(dev_node) and dev_node not in matches:
                    matches.append(dev_node)
    return matches


def _lock_hidraw_nodes(nodes: list[str]) -> tuple[list[int], list[str]]:
    """Best-effort exclusive open + flock on hidraw nodes to hide raw pad from SDL/Wine."""
    fds: list[int] = []
    locked: list[str] = []
    for node in nodes:
        try:
            fd = os.open(node, os.O_RDWR | os.O_NONBLOCK | os.O_EXCL)
        except OSError:
            try:
                fd = os.open(node, os.O_RDONLY | os.O_NONBLOCK)
            except OSError:
                continue
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            pass
        fds.append(fd)
        locked.append(node)
    return fds, locked


class GamepadBridgeWorker:
    """Bridges any physical wired/wireless gamepad to a virtual X360 or DS4 pad."""

    def __init__(
        self,
        dev_path: str,
        name: str,
        profile: str = "x360",
        on_status: Callable[[str, str], None] | None = None,
        on_log: Callable[[str], None] | None = None,
        blocked_inputs: list[str] | None = None,
        blocked_replacements: dict[str, str] | None = None,
        on_activity: Callable[[str, str], None] | None = None,
    ) -> None:
        if profile not in PROFILES:
            raise ValueError(f"Unknown profile: {profile}")
        self.dev_path = dev_path
        self.name = name
        self.profile = profile
        self.profile_cfg = PROFILES[profile]
        self._on_status = on_status
        self._on_log = on_log
        self._on_activity = on_activity
        self._stop_event = threading.Event()
        self.gamepad_mode = True
        self._blocked_keys: set[int] = set()
        self._blocked_axes: set[int] = set()
        for item in blocked_inputs or ():
            code = e.ecodes.get(item)
            if isinstance(code, int):
                if item.startswith("ABS_"):
                    self._blocked_axes.add(code)
                else:
                    self._blocked_keys.add(code)
        self._replacements: dict[tuple[int, int], tuple[int, int]] = {}
        for target_name, src_name in (blocked_replacements or {}).items():
            t_code = e.ecodes.get(target_name)
            s_code = e.ecodes.get(src_name)
            if isinstance(t_code, int) and isinstance(s_code, int):
                t_type = e.EV_ABS if target_name.startswith("ABS_") else e.EV_KEY
                s_type = e.EV_ABS if src_name.startswith("ABS_") else e.EV_KEY
                self._replacements[(s_type, s_code)] = (t_type, t_code)

    def _log(self, msg: str) -> None:
        if self._on_log is not None:
            self._on_log(msg)
        else:
            print(msg)

    def _status(self, state: str, detail: str = "") -> None:
        if self._on_status is not None:
            self._on_status(state, detail)

    def stop(self) -> None:
        self._stop_event.set()

    def toggle_mode(self) -> None:
        pass

    def _map_axis(self, axis: int, value: int, src_ranges: dict[int, tuple[int, int]]) -> int:
        src_min, src_max = src_ranges.get(axis, (0, 255))
        if axis in STICKS:
            dst_min, _, dst_max = self.profile_cfg["stick_range"]
            return _scale_axis(value, src_min, src_max, dst_min, dst_max)
        if axis in TRIGGERS:
            return _scale_axis(value, src_min, src_max, 0, 255)
        if axis in HAT:
            return -1 if value < 0 else (1 if value > 0 else 0)
        return value

    def _sync_state(
        self,
        dev: evdev.InputDevice,
        virtual: UInput,
        src_ranges: dict[int, tuple[int, int]],
        has_analog_triggers: bool,
        axis_remap: dict[int, int] | None = None,
        ignored_axes: set[int] | None = None,
    ) -> None:
        remap = axis_remap or {}
        ignored = ignored_axes or set()
        active = set(dev.active_keys())
        for src_code, dst_code in GAMEPAD_BUTTON_MAP.items():
            val = 0 if src_code in self._blocked_keys else int(src_code in active)
            virtual.write(e.EV_KEY, dst_code, val)

        written_axes: set[int] = set()
        for axis in STICKS + TRIGGERS + HAT:
            if axis in ignored:
                continue
            dst_axis = remap.get(axis, axis)
            if axis in self._blocked_axes:
                virtual.write(e.EV_ABS, dst_axis, self.profile_cfg["stick_range"][1] if dst_axis in STICKS else 0)
                written_axes.add(dst_axis)
                continue
            if axis in src_ranges:
                try:
                    raw = dev.absinfo(axis).value
                except OSError:
                    continue
                if dst_axis != axis:
                    raw_min, raw_max = src_ranges[axis]
                    stick_min, _, stick_max = self.profile_cfg["stick_range"]
                    mapped = _scale_axis(raw, raw_min, raw_max, stick_min, stick_max)
                else:
                    mapped = self._map_axis(axis, raw, src_ranges)
                virtual.write(e.EV_ABS, dst_axis, mapped)
                written_axes.add(dst_axis)
                if self.profile_cfg["digital_triggers"] and dst_axis in TRIGGER_BUTTONS:
                    virtual.write(e.EV_KEY, TRIGGER_BUTTONS[dst_axis], int(mapped > 10))
            elif dst_axis not in written_axes:
                virtual.write(e.EV_ABS, dst_axis, self.profile_cfg["stick_range"][1] if dst_axis in STICKS else 0)
                written_axes.add(dst_axis)

        for dst_axis in STICKS + TRIGGERS + HAT:
            if dst_axis not in written_axes:
                virtual.write(e.EV_ABS, dst_axis, self.profile_cfg["stick_range"][1] if dst_axis in STICKS else 0)

        if not has_analog_triggers:
            for btn_code, trig_axis in DIGITAL_TRIGGER_TO_AXIS.items():
                pressed = int(btn_code in active)
                virtual.write(e.EV_ABS, trig_axis, 255 if pressed else 0)
                if self.profile_cfg["digital_triggers"] and trig_axis in TRIGGER_BUTTONS:
                    virtual.write(e.EV_KEY, TRIGGER_BUTTONS[trig_axis], pressed)

        virtual.syn()

    def run(self) -> None:
        dev = None
        virtual = None
        is_grabbed = False
        had_error = False
        hidraw_fds: list[int] = []
        phys_base = make_phys(self.name)

        try:
            dev = evdev.InputDevice(self.dev_path)
            dev_keys = set(dev.capabilities(absinfo=False).get(e.EV_KEY, ()))
            abs_caps = dev.capabilities(absinfo=True).get(e.EV_ABS, ())
            src_ranges: dict[int, tuple[int, int]] = {}
            for axis, info in abs_caps:
                if axis in STICKS + TRIGGERS + HAT:
                    src_ranges[axis] = (info.min, info.max)
            has_rx_only = e.ABS_RX in src_ranges and e.ABS_RY not in src_ranges
            has_no_rx_ry = e.ABS_RX not in src_ranges and e.ABS_RY not in src_ranges
            is_generic_rs = (
                (e.ABS_Z in src_ranges and e.ABS_RZ in src_ranges)
                and (
                    has_no_rx_ry
                    or has_rx_only
                    or e.BTN_BASE in dev_keys
                    or e.BTN_BASE2 in dev_keys
                    or e.BTN_TRIGGER in dev_keys
                )
            )
            has_analog_triggers = (e.ABS_Z in src_ranges or e.ABS_RZ in src_ranges) and not is_generic_rs
            if is_generic_rs and has_rx_only:
                axis_remap = {e.ABS_RZ: e.ABS_RY}
                ignored_axes = {e.ABS_Z}
            elif is_generic_rs:
                axis_remap = {e.ABS_Z: e.ABS_RX, e.ABS_RZ: e.ABS_RY}
                ignored_axes = {e.ABS_RX}
            else:
                axis_remap = {}
                ignored_axes = set()

            virtual = UInput(
                self.profile_cfg["cap"],
                name=self.name,
                vendor=self.profile_cfg["vendor"],
                product=self.profile_cfg["product"],
                version=self.profile_cfg["version"],
                phys=phys_base,
            )

            dev.grab()
            is_grabbed = True
            hidraw_nodes = _find_matching_hidraw(self.dev_path, dev.phys or "")
            hidraw_fds, locked_nodes = _lock_hidraw_nodes(hidraw_nodes)
            self._sync_state(dev, virtual, src_ranges, has_analog_triggers, axis_remap, ignored_axes)
            self._status("bridged", self.profile)
            self._log(f"[{self.name}] BRIDGED ({dev.name} -> profile={self.profile})")
            if locked_nodes:
                self._log(f"[{self.name}] Locked hidraw: {', '.join(locked_nodes)}")

            with selectors.DefaultSelector() as selector:
                selector.register(dev, selectors.EVENT_READ)
                while not self._stop_event.is_set():
                    ready = selector.select(timeout=0.1)
                    if not ready:
                        continue
                    try:
                        events = dev.read()
                    except BlockingIOError:
                        continue

                    for event in events:
                        if event.type == e.EV_KEY:
                            if event.code in self._blocked_keys:
                                continue
                            if (e.EV_KEY, event.code) in self._replacements:
                                dst_type, dst_code = self._replacements[(e.EV_KEY, event.code)]
                                if event.value == 1 and self._on_activity is not None:
                                    self._on_activity(self.dev_path, "")
                                if dst_type == e.EV_KEY:
                                    virtual.write(e.EV_KEY, GAMEPAD_BUTTON_MAP.get(dst_code, dst_code), event.value)
                                elif dst_type == e.EV_ABS:
                                    if dst_code in TRIGGERS:
                                        virtual.write(e.EV_ABS, dst_code, 255 if event.value else 0)
                                        if self.profile_cfg["digital_triggers"] and dst_code in TRIGGER_BUTTONS:
                                            virtual.write(e.EV_KEY, TRIGGER_BUTTONS[dst_code], int(bool(event.value)))
                                    elif dst_code in STICKS:
                                        _, center, amax = self.profile_cfg["stick_range"]
                                        virtual.write(e.EV_ABS, dst_code, amax if event.value else center)
                                continue
                            if event.value == 1 and self._on_activity is not None:
                                self._on_activity(self.dev_path, "")
                            if event.code in GAMEPAD_BUTTON_MAP:
                                virtual.write(e.EV_KEY, GAMEPAD_BUTTON_MAP[event.code], event.value)
                            elif event.code in DIGITAL_TRIGGER_TO_AXIS:
                                if not has_analog_triggers:
                                    trig_axis = DIGITAL_TRIGGER_TO_AXIS[event.code]
                                    virtual.write(e.EV_ABS, trig_axis, 255 if event.value else 0)
                                if self.profile_cfg["digital_triggers"] and trig_axis in TRIGGER_BUTTONS:
                                    virtual.write(e.EV_KEY, TRIGGER_BUTTONS[trig_axis], int(bool(event.value)))
                        elif event.type == e.EV_ABS and event.code in STICKS + TRIGGERS + HAT:
                            if event.code in ignored_axes or event.code in self._blocked_axes:
                                continue
                            dst_axis = axis_remap.get(event.code, event.code)
                            if dst_axis != event.code:
                                # Generic HID right stick (ABS_Z/ABS_RZ -> ABS_RX/ABS_RY)
                                raw_min, raw_max = src_ranges.get(event.code, (0, 255))
                                stick_min, stick_center, stick_max = self.profile_cfg["stick_range"]
                                mapped = _scale_axis(event.value, raw_min, raw_max, stick_min, stick_max)
                            else:
                                mapped = self._map_axis(event.code, event.value, src_ranges)
                            if (e.EV_ABS, event.code) in self._replacements:
                                dst_type, dst_code = self._replacements[(e.EV_ABS, event.code)]
                                if dst_type == e.EV_ABS:
                                    virtual.write(e.EV_ABS, dst_code, mapped)
                                    if self.profile_cfg["digital_triggers"] and dst_code in TRIGGER_BUTTONS:
                                        virtual.write(e.EV_KEY, TRIGGER_BUTTONS[dst_code], int(mapped > 10))
                                elif dst_type == e.EV_KEY:
                                    pressed = int(mapped > 64) if event.code in TRIGGERS else int(abs(mapped) > 10000)
                                    virtual.write(e.EV_KEY, GAMEPAD_BUTTON_MAP.get(dst_code, dst_code), pressed)
                                continue
                            if self._on_activity is not None:
                                if dst_axis in HAT and event.value != 0:
                                    self._on_activity(self.dev_path, "")
                                elif dst_axis in TRIGGERS and mapped > 64:
                                    self._on_activity(self.dev_path, "")
                                elif dst_axis in STICKS:
                                    _, center, amax = self.profile_cfg["stick_range"]
                                    if abs(mapped - center) > max(1, amax - center) * 0.25:
                                        self._on_activity(self.dev_path, "")
                            virtual.write(e.EV_ABS, dst_axis, mapped)
                            if self.profile_cfg["digital_triggers"] and dst_axis in TRIGGER_BUTTONS:
                                virtual.write(e.EV_KEY, TRIGGER_BUTTONS[dst_axis], int(mapped > 10))
                        elif event.type == e.EV_SYN and event.code == e.SYN_REPORT:
                            virtual.syn()
                        elif event.type == e.EV_SYN and event.code == e.SYN_DROPPED:
                            self._sync_state(dev, virtual, src_ranges, has_analog_triggers, axis_remap, ignored_axes)
        except OSError as exc:
            if exc.errno == errno.ENODEV:
                self._log(f"[{self.name}] Controller disconnected (ENODEV).")
                self._status("stopped", "disconnected")
            else:
                had_error = True
                self._log(f"[{self.name}] Error: {exc}")
                self._status("error", str(exc))
                if self._on_status is None:
                    raise
        except KeyboardInterrupt:
            pass
        finally:
            if virtual is not None:
                try:
                    release_gamepad(virtual, self.profile_cfg)
                except OSError:
                    pass
            for fd in hidraw_fds:
                try:
                    os.close(fd)
                except OSError:
                    pass
            if dev is not None and is_grabbed:
                try:
                    dev.ungrab()
                except OSError:
                    pass
                self._log(f"[{self.name}] RELEASED")
            if virtual is not None:
                virtual.close()
            if dev is not None:
                dev.close()
            if not had_error:
                self._status("stopped", "")
