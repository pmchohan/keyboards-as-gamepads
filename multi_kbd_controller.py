import argparse
from dataclasses import dataclass
import errno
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


@dataclass(frozen=True)
class KeyboardInfo:
    path: str
    name: str
    phys: str
    by_id: str | None = None


def list_keyboards() -> tuple[list[KeyboardInfo], list[str]]:
    """Return (detected keyboards, permission-denied event paths)."""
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
                if target not in by_id_map or "kbd" in link.name:
                    by_id_map[target] = link.name
        except PermissionError:
            pass

    keyboards: list[KeyboardInfo] = []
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
            caps = dev.capabilities(absinfo=False)
            keys = set(caps.get(e.EV_KEY, ()))
            if not REQUIRED_KBD_KEYS.issubset(keys):
                continue
            keyboards.append(
                KeyboardInfo(
                    path=path,
                    name=dev.name or path_obj.name,
                    phys=phys,
                    by_id=by_id_map.get(path),
                )
            )
        finally:
            dev.close()

    return keyboards, denied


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


def update_directions(ui: UInput, pressed_keys: set[int], profile_cfg: dict) -> None:
    hat_x = int(e.KEY_D in pressed_keys) - int(e.KEY_A in pressed_keys)
    hat_y = int(e.KEY_S in pressed_keys) - int(e.KEY_W in pressed_keys)
    ui.write(e.EV_ABS, e.ABS_HAT0X, hat_x)
    ui.write(e.EV_ABS, e.ABS_HAT0Y, hat_y)
    if profile_cfg["mirror_stick"]:
        stick_min, stick_center, stick_max = profile_cfg["stick_range"]
        stick_x = stick_min if hat_x < 0 else (stick_max if hat_x > 0 else stick_center)
        stick_y = stick_min if hat_y < 0 else (stick_max if hat_y > 0 else stick_center)
        ui.write(e.EV_ABS, e.ABS_X, stick_x)
        ui.write(e.EV_ABS, e.ABS_Y, stick_y)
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
    ) -> None:
        if profile not in PROFILES:
            raise ValueError(f"Unknown profile: {profile}")
        self.kbd_path = kbd_path
        self.name = name
        self.profile = profile
        self.profile_cfg = PROFILES[profile]
        self._on_status = on_status
        self._on_log = on_log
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
            self._log(f"[{self.name}] CONNECTED (gamepad, profile={self.profile})")
            self._log("Press F10 or NumLock on this keyboard to toggle gamepad/passthrough.")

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

                        if event.code in TOGGLE_KEYS:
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
                            if event.code not in KEYMAP or event.value == 2:
                                continue

                            if event.value == 1:
                                gamepad_pressed.add(event.code)
                            elif event.value == 0:
                                gamepad_pressed.discard(event.code)

                            if event.code in DIRECTION_KEYS:
                                update_directions(gamepad_ui, gamepad_pressed, self.profile_cfg)
                            else:
                                ev_type, ev_code, val = KEYMAP[event.code]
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
