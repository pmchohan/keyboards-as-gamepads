import argparse
from dataclasses import dataclass
import errno
import json
from pathlib import Path
import re
import selectors
import threading
import time
from typing import Callable

import evdev
from evdev import AbsInfo, UInput, ecodes as e

TOGGLE_KEYS = {e.KEY_F10, e.KEY_NUMLOCK}
TOGGLE_COOLDOWN = 0.35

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

DIRECTION_ACTIONS = ("up", "down", "left", "right")
RIGHT_STICK_ACTIONS = ("rs_up", "rs_down", "rs_left", "rs_right")

DEFAULT_BINDINGS: dict[str, str] = {
    "up": "KEY_W",
    "down": "KEY_S",
    "left": "KEY_A",
    "right": "KEY_D",
    "rs_up": "KEY_UP",
    "rs_down": "KEY_DOWN",
    "rs_left": "KEY_LEFT",
    "rs_right": "KEY_RIGHT",
    "north": "KEY_U",
    "east": "KEY_I",
    "west": "KEY_J",
    "south": "KEY_K",
    "lb": "KEY_L",
    "rb": "KEY_O",
    "lt": "KEY_Q",
    "rt": "KEY_E",
    "start": "KEY_ENTER",
    "select": "KEY_BACKSPACE",
}

DEFAULT_TOGGLE_KEYS: list[str] = ["KEY_F10", "KEY_NUMLOCK"]

CONFIG_PATH = Path.home() / ".config" / "keyboards-as-gamepads" / "bindings.json"

KEYMAP = {
    e.KEY_W: (e.EV_ABS, e.ABS_HAT0Y, -1),
    e.KEY_S: (e.EV_ABS, e.ABS_HAT0Y, 1),
    e.KEY_A: (e.EV_ABS, e.ABS_HAT0X, -1),
    e.KEY_D: (e.EV_ABS, e.ABS_HAT0X, 1),
    e.KEY_U: (e.EV_KEY, e.BTN_NORTH, 1),
    e.KEY_I: (e.EV_KEY, e.BTN_EAST, 1),
    e.KEY_J: (e.EV_KEY, e.BTN_WEST, 1),
    e.KEY_K: (e.EV_KEY, e.BTN_SOUTH, 1),
    e.KEY_O: (e.EV_KEY, e.BTN_TR, 1),
    e.KEY_L: (e.EV_KEY, e.BTN_TL, 1),
    e.KEY_Q: (e.EV_ABS, e.ABS_Z, 255),
    e.KEY_E: (e.EV_ABS, e.ABS_RZ, 255),
    e.KEY_ENTER: (e.EV_KEY, e.BTN_START, 1),
    e.KEY_BACKSPACE: (e.EV_KEY, e.BTN_SELECT, 1),
}

DIRECTION_KEYS = {e.KEY_W, e.KEY_S, e.KEY_A, e.KEY_D}


def key_code_from_name(key_name: str | None) -> int | None:
    if not key_name:
        return None
    code = e.ecodes.get(key_name)
    if isinstance(code, int):
        return code
    return None


def format_key_name(key_name: str | None) -> str:
    if not key_name:
        return "—"
    pretty = {
        "KEY_ENTER": "Enter",
        "KEY_BACKSPACE": "Bksp",
        "KEY_SPACE": "Space",
        "KEY_TAB": "Tab",
        "KEY_ESC": "Esc",
        "KEY_NUMLOCK": "NumLock",
        "KEY_CAPSLOCK": "Caps",
        "KEY_SCROLLLOCK": "ScrLk",
        "KEY_LEFTSHIFT": "LShift",
        "KEY_RIGHTSHIFT": "RShift",
        "KEY_LEFTCTRL": "LCtrl",
        "KEY_RIGHTCTRL": "RCtrl",
        "KEY_LEFTALT": "LAlt",
        "KEY_RIGHTALT": "RAlt",
        "KEY_UP": "↑",
        "KEY_DOWN": "↓",
        "KEY_LEFT": "←",
        "KEY_RIGHT": "→",
    }
    if key_name in pretty:
        return pretty[key_name]
    if key_name.startswith("KEY_"):
        return key_name[4:]
    return key_name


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


def load_all_bindings() -> dict[str, dict]:
    if not CONFIG_PATH.exists():
        return {}
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def load_player_bindings(config_key: str) -> tuple[dict[str, str], list[str]]:
    data = load_all_bindings().get(config_key, {})
    bindings = dict(DEFAULT_BINDINGS)
    saved_bindings = data.get("bindings")
    if isinstance(saved_bindings, dict):
        for action, key_name in saved_bindings.items():
            if action in ACTION_SPECS and isinstance(key_name, str):
                bindings[action] = key_name
    saved_toggles = data.get("toggle_keys")
    if isinstance(saved_toggles, list) and len(saved_toggles) <= 2:
        toggles = [k if isinstance(k, str) else "" for k in saved_toggles]
        while len(toggles) < 2:
            toggles.append("")
    else:
        toggles = list(DEFAULT_TOGGLE_KEYS)
    return bindings, toggles


def save_player_bindings(config_key: str, bindings: dict[str, str], toggle_keys: list[str]) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    all_data = load_all_bindings()
    toggles = [k for k in toggle_keys[:2]]
    while len(toggles) < 2:
        toggles.append("")
    all_data[config_key] = {
        "bindings": {a: bindings.get(a, DEFAULT_BINDINGS[a]) for a in ACTION_SPECS},
        "toggle_keys": toggles,
    }
    CONFIG_PATH.write_text(json.dumps(all_data, indent=2) + "\n", encoding="utf-8")

# Full Xbox 360 layout so Wine/Proton/SDL/XInput games (e.g. Blur) recognize
# each virtual device as a complete controller.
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

# DualShock 4 v2 layout (054c:09cc) matching Linux hid-sony axis ranges.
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

TRIGGER_BUTTONS = {
    e.ABS_Z: e.BTN_TL2,
    e.ABS_RZ: e.BTN_TR2,
}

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


def make_phys(name: str) -> str:
    slug = re.sub(r"[^a-z0-9_-]+", "-", name.lower()).strip("-") or "pad"
    return f"multi-kbd/{slug}"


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
}

DIGITAL_TRIGGER_TO_AXIS = {
    e.BTN_TL2: e.ABS_Z,
    e.BTN_TR2: e.ABS_RZ,
}


@dataclass(frozen=True)
class KeyboardInfo:
    path: str
    name: str
    phys: str
    by_id: str | None = None
    kind: str = "keyboard"  # "keyboard" | "gamepad"
    vendor: int = 0
    product: int = 0


DeviceInfo = KeyboardInfo


def list_input_devices() -> tuple[list[DeviceInfo], list[str]]:
    """Return (detected keyboards and wired/wireless gamepads, permission-denied paths)."""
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


def list_keyboards() -> tuple[list[KeyboardInfo], list[str]]:
    """Return (detected keyboards only, permission-denied event paths)."""
    devices, denied = list_input_devices()
    return [d for d in devices if d.kind == "keyboard"], denied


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
    ) -> None:
        if profile not in PROFILES:
            raise ValueError(f"Unknown profile: {profile}")
        self.kbd_path = kbd_path
        self.name = name
        self.profile = profile
        self.profile_cfg = PROFILES[profile]
        self._on_status = on_status
        self._on_log = on_log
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

    def set_mode(self, gamepad_mode: bool) -> None:
        with self._mode_lock:
            self._pending_mode = gamepad_mode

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

            # Keep the physical device grabbed for the whole session so toggle keys
            # never leak (e.g., ^[[21~ for F10) to the terminal or other apps.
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
                        self._apply_mode(
                            pending,
                            gamepad_ui,
                            passthrough_ui,
                            gamepad_pressed,
                            passthrough_pressed,
                        )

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
                            elif event.value == 0:
                                passthrough_pressed.discard(event.code)
                            passthrough_ui.write(e.EV_KEY, event.code, event.value)
                            passthrough_ui.syn()
        except OSError as exc:
            if exc.errno == errno.ENODEV:
                self._log(f"[{self.name}] Device disconnected (ENODEV).")
                self._status("stopped", "disconnected")
            else:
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
            self._status("stopped", "")


def _scale_axis(value: int, src_min: int, src_max: int, dst_min: int, dst_max: int) -> int:
    if src_max == src_min:
        return (dst_min + dst_max) // 2
    # Preserve exact center for 0..255 unsigned axes mapped to -32768..32767.
    if src_min == 0 and src_max == 255 and dst_min == -32768 and dst_max == 32767:
        return (value - 128) * 256 if value < 128 else (value - 128) * 32767 // 127
    if src_min == -32768 and src_max == 32767 and dst_min == 0 and dst_max == 255:
        return 128 if value == 0 else max(0, min(255, int(round((value + 32768) * 255 / 65535))))
    ratio = (value - src_min) / (src_max - src_min)
    ratio = max(0.0, min(1.0, ratio))
    return int(round(dst_min + ratio * (dst_max - dst_min)))


class GamepadBridgeWorker:
    """Bridges any physical wired/wireless gamepad to a virtual X360 or DS4 pad."""

    def __init__(
        self,
        dev_path: str,
        name: str,
        profile: str = "x360",
        on_status: Callable[[str, str], None] | None = None,
        on_log: Callable[[str], None] | None = None,
    ) -> None:
        if profile not in PROFILES:
            raise ValueError(f"Unknown profile: {profile}")
        self.dev_path = dev_path
        self.name = name
        self.profile = profile
        self.profile_cfg = PROFILES[profile]
        self._on_status = on_status
        self._on_log = on_log
        self._stop_event = threading.Event()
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
        # Real gamepads are stopped to ungrab cleanly instead of double-emitting.
        pass

    def _map_axis(self, axis: int, value: int, src_ranges: dict[int, tuple[int, int]]) -> int:
        src_min, src_max = src_ranges.get(axis, (0, 255))
        if axis in STICKS:
            dst_min, _, dst_max = self.profile_cfg["stick_range"]
            return _scale_axis(value, src_min, src_max, dst_min, dst_max)
        if axis in TRIGGERS:
            return _scale_axis(value, src_min, src_max, 0, 255)
        if axis in HAT:
            if value < 0:
                return -1
            if value > 0:
                return 1
            return 0
        return value

    def _sync_state(
        self,
        dev: evdev.InputDevice,
        virtual: UInput,
        src_ranges: dict[int, tuple[int, int]],
        has_analog_triggers: bool,
    ) -> None:
        active = set(dev.active_keys())
        for src_code, dst_code in GAMEPAD_BUTTON_MAP.items():
            virtual.write(e.EV_KEY, dst_code, int(src_code in active))

        for axis in STICKS + TRIGGERS + HAT:
            if axis in src_ranges:
                try:
                    raw = dev.absinfo(axis).value
                except OSError:
                    continue
                mapped = self._map_axis(axis, raw, src_ranges)
                virtual.write(e.EV_ABS, axis, mapped)
                if self.profile_cfg["digital_triggers"] and axis in TRIGGER_BUTTONS:
                    virtual.write(e.EV_KEY, TRIGGER_BUTTONS[axis], int(mapped > 10))
            elif axis in STICKS:
                virtual.write(e.EV_ABS, axis, self.profile_cfg["stick_range"][1])
            else:
                virtual.write(e.EV_ABS, axis, 0)

        if not has_analog_triggers:
            for btn_code, trig_axis in DIGITAL_TRIGGER_TO_AXIS.items():
                pressed = int(btn_code in active)
                virtual.write(e.EV_ABS, trig_axis, 255 if pressed else 0)
                if self.profile_cfg["digital_triggers"]:
                    virtual.write(e.EV_KEY, btn_code, pressed)

        virtual.syn()

    def run(self) -> None:
        dev = None
        virtual = None
        is_grabbed = False
        phys_base = make_phys(self.name)

        try:
            dev = evdev.InputDevice(self.dev_path)
            abs_caps = dev.capabilities(absinfo=True).get(e.EV_ABS, ())
            src_ranges: dict[int, tuple[int, int]] = {}
            for axis, info in abs_caps:
                if axis in STICKS + TRIGGERS + HAT:
                    src_ranges[axis] = (info.min, info.max)
            has_analog_triggers = e.ABS_Z in src_ranges or e.ABS_RZ in src_ranges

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
            self._sync_state(dev, virtual, src_ranges, has_analog_triggers)
            self._status("bridged", self.profile)
            self._log(f"[{self.name}] BRIDGED ({dev.name} -> profile={self.profile})")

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
                            if event.code in GAMEPAD_BUTTON_MAP:
                                virtual.write(e.EV_KEY, GAMEPAD_BUTTON_MAP[event.code], event.value)
                            elif event.code in DIGITAL_TRIGGER_TO_AXIS:
                                if not has_analog_triggers:
                                    trig_axis = DIGITAL_TRIGGER_TO_AXIS[event.code]
                                    virtual.write(e.EV_ABS, trig_axis, 255 if event.value else 0)
                                if self.profile_cfg["digital_triggers"]:
                                    virtual.write(e.EV_KEY, event.code, int(bool(event.value)))
                        elif event.type == e.EV_ABS and event.code in STICKS + TRIGGERS + HAT:
                            mapped = self._map_axis(event.code, event.value, src_ranges)
                            virtual.write(e.EV_ABS, event.code, mapped)
                            if self.profile_cfg["digital_triggers"] and event.code in TRIGGER_BUTTONS:
                                virtual.write(e.EV_KEY, TRIGGER_BUTTONS[event.code], int(mapped > 10))
                        elif event.type == e.EV_SYN and event.code == e.SYN_REPORT:
                            virtual.syn()
                        elif event.type == e.EV_SYN and event.code == e.SYN_DROPPED:
                            self._sync_state(dev, virtual, src_ranges, has_analog_triggers)
        except OSError as exc:
            if exc.errno == errno.ENODEV:
                self._log(f"[{self.name}] Controller disconnected (ENODEV).")
                self._status("stopped", "disconnected")
            else:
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
            self._status("stopped", "")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Expose a keyboard as a virtual gamepad with passthrough toggle."
    )
    parser.add_argument("kbd_path", help="Path to keyboard evdev node (e.g. /dev/input/event24)")
    parser.add_argument("name", help='Virtual controller name (e.g. "Virtual X360 P1")')
    parser.add_argument(
        "--profile",
        choices=tuple(PROFILES.keys()),
        default="x360",
        help=(
            "x360: Xbox 360, D-pad + Left Stick (default, best for Blur); "
            "tekken: Xbox 360, D-pad only; "
            "sony: DualShock 4 v2 (054c:09cc), D-pad + Left Stick + L2/R2 buttons"
        ),
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    worker = ControllerWorker(args.kbd_path, args.name, profile=args.profile)
    worker.run()


if __name__ == "__main__":
    main()
