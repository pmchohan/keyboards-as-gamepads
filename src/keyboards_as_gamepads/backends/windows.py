"""Windows backend using ViGEmBus (vgamepad) and Interception (interception-python)."""

from __future__ import annotations

import threading
import time
from typing import Callable

from ..config import (
    DEFAULT_BINDINGS,
    DEFAULT_TOGGLE_KEYS,
    TOGGLE_COOLDOWN,
    format_key_name,
)
from .base import DeviceInfo

# PS/2 Set 1 scancodes: KEY_* -> (scancode, is_e0)
KEY_TO_SCANCODE: dict[str, tuple[int, bool]] = {
    "KEY_ESC": (0x01, False),
    "KEY_1": (0x02, False), "KEY_2": (0x03, False), "KEY_3": (0x04, False),
    "KEY_4": (0x05, False), "KEY_5": (0x06, False), "KEY_6": (0x07, False),
    "KEY_7": (0x08, False), "KEY_8": (0x09, False), "KEY_9": (0x0A, False),
    "KEY_0": (0x0B, False), "KEY_MINUS": (0x0C, False), "KEY_EQUAL": (0x0D, False),
    "KEY_BACKSPACE": (0x0E, False), "KEY_TAB": (0x0F, False),
    "KEY_Q": (0x10, False), "KEY_W": (0x11, False), "KEY_E": (0x12, False),
    "KEY_R": (0x13, False), "KEY_T": (0x14, False), "KEY_Y": (0x15, False),
    "KEY_U": (0x16, False), "KEY_I": (0x17, False), "KEY_O": (0x18, False),
    "KEY_P": (0x19, False), "KEY_LEFTBRACE": (0x1A, False), "KEY_RIGHTBRACE": (0x1B, False),
    "KEY_ENTER": (0x1C, False), "KEY_KPENTER": (0x1C, True),
    "KEY_LEFTCTRL": (0x1D, False), "KEY_RIGHTCTRL": (0x1D, True),
    "KEY_A": (0x1E, False), "KEY_S": (0x1F, False), "KEY_D": (0x20, False),
    "KEY_F": (0x21, False), "KEY_G": (0x22, False), "KEY_H": (0x23, False),
    "KEY_J": (0x24, False), "KEY_K": (0x25, False), "KEY_L": (0x26, False),
    "KEY_SEMICOLON": (0x27, False), "KEY_APOSTROPHE": (0x28, False), "KEY_GRAVE": (0x29, False),
    "KEY_LEFTSHIFT": (0x2A, False), "KEY_BACKSLASH": (0x2B, False),
    "KEY_Z": (0x2C, False), "KEY_X": (0x2D, False), "KEY_C": (0x2E, False),
    "KEY_V": (0x2F, False), "KEY_B": (0x30, False), "KEY_N": (0x31, False),
    "KEY_M": (0x32, False), "KEY_COMMA": (0x33, False), "KEY_DOT": (0x34, False),
    "KEY_SLASH": (0x35, False), "KEY_RIGHTSHIFT": (0x36, False),
    "KEY_LEFTALT": (0x38, False), "KEY_RIGHTALT": (0x38, True),
    "KEY_SPACE": (0x39, False), "KEY_CAPSLOCK": (0x3A, False),
    "KEY_F1": (0x3B, False), "KEY_F2": (0x3C, False), "KEY_F3": (0x3D, False),
    "KEY_F4": (0x3E, False), "KEY_F5": (0x3F, False), "KEY_F6": (0x40, False),
    "KEY_F7": (0x41, False), "KEY_F8": (0x42, False), "KEY_F9": (0x43, False),
    "KEY_F10": (0x44, False), "KEY_NUMLOCK": (0x45, False), "KEY_SCROLLLOCK": (0x46, False),
    "KEY_F11": (0x57, False), "KEY_F12": (0x58, False),
    "KEY_HOME": (0x47, True), "KEY_UP": (0x48, True), "KEY_PAGEUP": (0x49, True),
    "KEY_LEFT": (0x4B, True), "KEY_RIGHT": (0x4D, True),
    "KEY_END": (0x4F, True), "KEY_DOWN": (0x50, True), "KEY_PAGEDOWN": (0x51, True),
    "KEY_INSERT": (0x52, True), "KEY_DELETE": (0x53, True),
}

SCANCODE_TO_KEY: dict[tuple[int, bool], str] = {v: k for k, v in KEY_TO_SCANCODE.items()}

# Interception KeyState flags
_KEY_DOWN = 0x00
_KEY_UP = 0x01
_KEY_E0 = 0x02
_FILTER_KEY_ALL = 0xFFFF


def _stroke_key_id(stroke) -> tuple[int, bool]:
    return (int(stroke.code), bool(stroke.state & _KEY_E0))


def _is_key_up(stroke) -> bool:
    return bool(stroke.state & _KEY_UP)


def check_permissions(_denied_paths: list[str]) -> str | None:
    missing: list[str] = []
    try:
        import importlib.util
        if importlib.util.find_spec("vgamepad") is None:
            raise ImportError("vgamepad not found")
    except Exception:
        missing.append("vgamepad / ViGEmBus 1.22.0 driver")
    try:
        import importlib.util
        if importlib.util.find_spec("interception") is None:
            raise ImportError("interception not found")
    except Exception:
        missing.append("interception-python / Interception driver")

    if missing:
        return (
            "Windows backend missing: "
            + ", ".join(missing)
            + "\nInstall ViGEmBus 1.22.0 + Interception driver (reboot required) and: pip install keyboards-as-gamepads[windows]"
        )

    # Probe Interception context to see if kernel driver is active.
    try:
        from interception import Interception

        ctx = Interception()
        ctx.destroy()
    except Exception as exc:
        return (
            f"Interception driver not active ({exc}). "
            "Install the Interception driver as Administrator and reboot Windows."
        )
    return None


def list_input_devices() -> tuple[list[DeviceInfo], list[str]]:
    try:
        from interception import Interception, MAX_DEVICES
    except ImportError:
        return [], []

    devices: list[DeviceInfo] = []
    try:
        ctx = Interception()
    except Exception:
        return [], []

    try:
        # Interception keyboard devices are indices 0..9 (MAX_DEVICES // 2).
        max_kbd = min(10, MAX_DEVICES, len(getattr(ctx, "devices", ())))
        for idx in range(max_kbd):
            try:
                hw_id = ctx.devices[idx].get_HWID()
            except Exception:
                hw_id = ""
            if not hw_id:
                continue
            label = f"Keyboard #{idx + 1}"
            devices.append(
                DeviceInfo(
                    path=str(idx),
                    name=label,
                    phys=hw_id,
                    by_id=hw_id,
                    kind="keyboard",
                )
            )
    finally:
        try:
            ctx.destroy()
        except Exception:
            pass

    # Detect physical gamepads via pygame.joystick
    try:
        import pygame

        if not pygame.get_init():
            pygame.init()
        if not pygame.joystick.get_init():
            pygame.joystick.init()
        for idx in range(pygame.joystick.get_count()):
            joy = pygame.joystick.Joystick(idx)
            joy.init()
            jname = joy.get_name() or f"Controller #{idx}"
            devices.append(
                DeviceInfo(
                    path=f"joy:{idx}",
                    name=jname,
                    phys=f"pygame:{idx}",
                    by_id=jname,
                    kind="gamepad",
                )
            )
    except Exception:
        pass

    return devices, []


class DeviceMonitor:
    """Passively monitors unassigned Windows keyboards via Interception."""

    def __init__(self) -> None:
        self._stop_event = threading.Event()
        self._paths_lock = threading.Lock()
        self._ids: set[int] = set()
        self._joy_indices: set[int] = set()

    def set_paths(self, paths: list[str]) -> None:
        with self._paths_lock:
            self._ids = {int(p) for p in paths if p.isdigit()}
            self._joy_indices = {int(p[4:]) for p in paths if p.startswith("joy:") and p[4:].isdigit()}

    def stop(self) -> None:
        self._stop_event.set()

    def run(self, on_activity: Callable[[str, str], None]) -> None:
        try:
            from interception import Interception
        except ImportError:
            self._stop_event.wait()
            return

        try:
            ctx = Interception()
        except Exception:
            self._stop_event.wait()
            return

        try:
            ctx.set_filter(ctx.is_keyboard, _FILTER_KEY_ALL)
            while not self._stop_event.is_set():
                # Poll pygame joystick events for controller glow even when no key is pressed
                with self._paths_lock:
                    joy_watched = bool(self._joy_indices)
                    joy_set = set(self._joy_indices)
                if joy_watched:
                    try:
                        import pygame
                        btn_names = GamepadBridgeWorker._BTN_NAMES
                        axis_names = GamepadBridgeWorker._AXIS_NAMES
                        for ev in pygame.event.get():
                            if ev.type == pygame.JOYBUTTONDOWN and ev.joy in joy_set:
                                label = btn_names[ev.button] if ev.button < len(btn_names) else f"BTN_{ev.button}"
                                on_activity(f"joy:{ev.joy}", label)
                            elif ev.type == pygame.JOYAXISMOTION and ev.joy in joy_set and abs(ev.value) > 0.35:
                                label = axis_names[ev.axis] if ev.axis < len(axis_names) else f"ABS_{ev.axis}"
                                on_activity(f"joy:{ev.joy}", label)
                            elif ev.type == pygame.JOYHATMOTION and ev.joy in joy_set and ev.value != (0, 0):
                                on_activity(f"joy:{ev.joy}", "ABS_HAT0X")
                    except Exception:
                        pass

                device = ctx.wait(100)
                if not device:
                    continue
                stroke = ctx.receive(device)
                if stroke is None:
                    continue
                # Always pass through immediately in passive monitor mode.
                ctx.send(device, stroke)
                with self._paths_lock:
                    watched = device in self._ids
                if watched and not _is_key_up(stroke):
                    key_name = SCANCODE_TO_KEY.get(_stroke_key_id(stroke))
                    on_activity(str(device), format_key_name(key_name) if key_name else f"SC_{stroke.code:#x}")
        finally:
            try:
                ctx.destroy()
            except Exception:
                pass


class ControllerWorker:
    """Runs one Windows Interception keyboard -> ViGEmBus virtual gamepad loop."""

    def __init__(
        self,
        kbd_path: str,
        name: str,
        profile: str = "x360",
        on_status: Callable[[str, str], None] | None = None,
        on_log: Callable[[str], None] | None = None,
        bindings: dict[str, str] | None = None,
        toggle_keys: list[str] | None = None,
        blocked_inputs: list[str] | None = None,
        blocked_replacements: dict[str, str] | None = None,
        on_activity: Callable[[str, str], None] | None = None,
    ) -> None:
        self.kbd_path = kbd_path
        self.kbd_id = int(kbd_path) if kbd_path.isdigit() else -1
        self.name = name
        self.profile = profile
        self._on_status = on_status
        self._on_log = on_log
        self._blocked_inputs = blocked_inputs
        self._blocked_replacements = blocked_replacements
        self._on_activity = on_activity
        self._stop_event = threading.Event()
        self._mode_lock = threading.Lock()
        self._pending_mode: bool | None = None
        self.gamepad_mode = True

        merged = dict(DEFAULT_BINDINGS)
        if bindings:
            merged.update(bindings)
        self._action_by_sc: dict[tuple[int, bool], str] = {}
        self._sc_by_action: dict[str, tuple[int, bool]] = {}
        for action, key_name in merged.items():
            sc = KEY_TO_SCANCODE.get(key_name)
            if sc is not None:
                self._action_by_sc[sc] = action
                self._sc_by_action[action] = sc

        t_names = list(DEFAULT_TOGGLE_KEYS if toggle_keys is None else toggle_keys)
        self._toggle_names = t_names
        self._toggle_scs = {KEY_TO_SCANCODE[k] for k in t_names if k in KEY_TO_SCANCODE}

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

    def run(self) -> None:
        had_error = False
        try:
            import vgamepad as vg
            from interception import Interception
        except ImportError as exc:
            msg = f"Missing Windows dependencies ({exc}). Install vgamepad & interception-python."
            self._log(msg)
            self._status("error", msg)
            return

        is_sony = self.profile == "sony"
        pad = vg.VDS4Gamepad() if is_sony else vg.VX360Gamepad()
        ctx = Interception()
        pressed_actions: set[str] = set()
        last_toggle = 0.0

        def release_all() -> None:
            pad.reset()
            pad.update()
            pressed_actions.clear()

        def sync_gamepad() -> None:
            pad.reset()
            if is_sony:
                btn_map = {
                    "south": vg.DS4_BUTTONS.DS4_BUTTON_CROSS,
                    "east": vg.DS4_BUTTONS.DS4_BUTTON_CIRCLE,
                    "west": vg.DS4_BUTTONS.DS4_BUTTON_SQUARE,
                    "north": vg.DS4_BUTTONS.DS4_BUTTON_TRIANGLE,
                    "lb": vg.DS4_BUTTONS.DS4_BUTTON_SHOULDER_LEFT,
                    "rb": vg.DS4_BUTTONS.DS4_BUTTON_SHOULDER_RIGHT,
                    "start": vg.DS4_BUTTONS.DS4_BUTTON_OPTIONS,
                    "select": vg.DS4_BUTTONS.DS4_BUTTON_SHARE,
                }
                for act, btn in btn_map.items():
                    if act in pressed_actions:
                        pad.press_button(btn)
                if "lt" in pressed_actions:
                    pad.left_trigger(255)
                if "rt" in pressed_actions:
                    pad.right_trigger(255)
                # D-pad
                up, down = "up" in pressed_actions, "down" in pressed_actions
                left, right = "left" in pressed_actions, "right" in pressed_actions
                dpad_val = vg.DS4_DPAD_DIRECTIONS.DS4_BUTTON_DPAD_NONE
                if up and right:
                    dpad_val = vg.DS4_DPAD_DIRECTIONS.DS4_BUTTON_DPAD_NORTHEAST
                elif up and left:
                    dpad_val = vg.DS4_DPAD_DIRECTIONS.DS4_BUTTON_DPAD_NORTHWEST
                elif down and right:
                    dpad_val = vg.DS4_DPAD_DIRECTIONS.DS4_BUTTON_DPAD_SOUTHEAST
                elif down and left:
                    dpad_val = vg.DS4_DPAD_DIRECTIONS.DS4_BUTTON_DPAD_SOUTHWEST
                elif up:
                    dpad_val = vg.DS4_DPAD_DIRECTIONS.DS4_BUTTON_DPAD_NORTH
                elif down:
                    dpad_val = vg.DS4_DPAD_DIRECTIONS.DS4_BUTTON_DPAD_SOUTH
                elif left:
                    dpad_val = vg.DS4_DPAD_DIRECTIONS.DS4_BUTTON_DPAD_WEST
                elif right:
                    dpad_val = vg.DS4_DPAD_DIRECTIONS.DS4_BUTTON_DPAD_EAST
                pad.directional_pad(dpad_val)
            else:
                btn_map = {
                    "south": vg.XUSB_BUTTON.XUSB_GAMEPAD_A,
                    "east": vg.XUSB_BUTTON.XUSB_GAMEPAD_B,
                    "west": vg.XUSB_BUTTON.XUSB_GAMEPAD_X,
                    "north": vg.XUSB_BUTTON.XUSB_GAMEPAD_Y,
                    "lb": vg.XUSB_BUTTON.XUSB_GAMEPAD_LEFT_SHOULDER,
                    "rb": vg.XUSB_BUTTON.XUSB_GAMEPAD_RIGHT_SHOULDER,
                    "start": vg.XUSB_BUTTON.XUSB_GAMEPAD_START,
                    "select": vg.XUSB_BUTTON.XUSB_GAMEPAD_BACK,
                    "up": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_UP,
                    "down": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_DOWN,
                    "left": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_LEFT,
                    "right": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_RIGHT,
                }
                for act, btn in btn_map.items():
                    if act in pressed_actions:
                        pad.press_button(btn)
                if "lt" in pressed_actions:
                    pad.left_trigger(255)
                if "rt" in pressed_actions:
                    pad.right_trigger(255)

            # Sticks (Left Stick mirrored in x360/sony; Right Stick always active)
            if self.profile != "tekken":
                lx = (int("right" in pressed_actions) - int("left" in pressed_actions)) * 1.0
                ly = (int("up" in pressed_actions) - int("down" in pressed_actions)) * 1.0
                pad.left_joystick_float(lx, ly)
            rx = (int("rs_right" in pressed_actions) - int("rs_left" in pressed_actions)) * 1.0
            ry = (int("rs_up" in pressed_actions) - int("rs_down" in pressed_actions)) * 1.0
            pad.right_joystick_float(rx, ry)
            pad.update()

        try:
            ctx.set_filter(lambda d: d == self.kbd_id, _FILTER_KEY_ALL)
            self.gamepad_mode = True
            release_all()
            self._status("gamepad", self.profile)
            toggle_labels = " / ".join(format_key_name(k) for k in self._toggle_names if k) or "none"
            self._log(f"[{self.name}] CONNECTED (gamepad, profile={self.profile})")
            self._log(f"Press {toggle_labels} on Keyboard #{self.kbd_id} to toggle gamepad/passthrough.")

            while not self._stop_event.is_set():
                with self._mode_lock:
                    pending = self._pending_mode
                    self._pending_mode = None
                if pending is not None and pending != self.gamepad_mode:
                    self.gamepad_mode = pending
                    if not self.gamepad_mode:
                        release_all()
                        self._status("passthrough", self.profile)
                        self._log(f"[{self.name}] DISCONNECTED (passthrough)")
                    else:
                        self._status("gamepad", self.profile)
                        self._log(f"[{self.name}] CONNECTED (gamepad, profile={self.profile})")

                device = ctx.wait(100)
                if not device:
                    continue
                stroke = ctx.receive(device)
                if stroke is None:
                    continue

                if device != self.kbd_id:
                    ctx.send(device, stroke)
                    continue

                sc = _stroke_key_id(stroke)
                key_up = _is_key_up(stroke)

                if sc in self._toggle_scs:
                    if not key_up:
                        now = time.monotonic()
                        if now - last_toggle >= TOGGLE_COOLDOWN:
                            last_toggle = now
                            self.gamepad_mode = not self.gamepad_mode
                            if not self.gamepad_mode:
                                release_all()
                                self._status("passthrough", self.profile)
                                self._log(f"[{self.name}] DISCONNECTED (passthrough)")
                            else:
                                self._status("gamepad", self.profile)
                                self._log(f"[{self.name}] CONNECTED (gamepad, profile={self.profile})")
                    continue

                if not self.gamepad_mode:
                    ctx.send(device, stroke)
                    continue

                action = self._action_by_sc.get(sc)
                if action is not None:
                    if key_up:
                        pressed_actions.discard(action)
                    else:
                        pressed_actions.add(action)
                    sync_gamepad()
        except Exception as exc:
            had_error = True
            self._log(f"[{self.name}] Error: {exc}")
            self._status("error", str(exc))
        finally:
            try:
                release_all()
            except Exception:
                pass
            try:
                ctx.destroy()
            except Exception:
                pass
            if not had_error:
                self._status("stopped", "")


class GamepadBridgeWorker(ControllerWorker):
    """Bridges a physical Windows gamepad (pygame.joystick) to a virtual X360 or DS4 pad via ViGEmBus."""

    _BTN_NAMES = (
        "BTN_SOUTH", "BTN_EAST", "BTN_WEST", "BTN_NORTH",
        "BTN_TL", "BTN_TR", "BTN_SELECT", "BTN_START",
        "BTN_MODE", "BTN_THUMBL", "BTN_THUMBR",
    )
    _AXIS_NAMES = ("ABS_X", "ABS_Y", "ABS_Z", "ABS_RX", "ABS_RY", "ABS_RZ")

    def run(self) -> None:
        try:
            import pygame
            import vgamepad as vg
        except ImportError as exc:
            self._log(f"[{self.name}] Missing dependency: {exc}")
            self._status("error", str(exc))
            return

        if not self.kbd_path.startswith("joy:"):
            self._log(f"[{self.name}] Invalid controller path: {self.kbd_path}")
            self._status("error", "invalid path")
            return
        joy_idx = int(self.kbd_path[4:])

        blocked = set(getattr(self, "_blocked_inputs", None) or ())
        replacements = dict(getattr(self, "_blocked_replacements", None) or {})
        on_activity = getattr(self, "_on_activity", None)

        pad = None
        joy = None
        try:
            if not pygame.get_init():
                pygame.init()
            if not pygame.joystick.get_init():
                pygame.joystick.init()
            joy = pygame.joystick.Joystick(joy_idx)
            joy.init()

            is_sony = self.profile == "sony"
            pad = vg.VDS4Gamepad() if is_sony else vg.VX360Gamepad()
            x360_btn_map = {
                "BTN_SOUTH": vg.XUSB_BUTTON.XUSB_GAMEPAD_A,
                "BTN_EAST": vg.XUSB_BUTTON.XUSB_GAMEPAD_B,
                "BTN_WEST": vg.XUSB_BUTTON.XUSB_GAMEPAD_X,
                "BTN_NORTH": vg.XUSB_BUTTON.XUSB_GAMEPAD_Y,
                "BTN_TL": vg.XUSB_BUTTON.XUSB_GAMEPAD_LEFT_SHOULDER,
                "BTN_TR": vg.XUSB_BUTTON.XUSB_GAMEPAD_RIGHT_SHOULDER,
                "BTN_SELECT": vg.XUSB_BUTTON.XUSB_GAMEPAD_BACK,
                "BTN_START": vg.XUSB_BUTTON.XUSB_GAMEPAD_START,
                "BTN_MODE": vg.XUSB_BUTTON.XUSB_GAMEPAD_GUIDE,
                "BTN_THUMBL": vg.XUSB_BUTTON.XUSB_GAMEPAD_LEFT_THUMB,
                "BTN_THUMBR": vg.XUSB_BUTTON.XUSB_GAMEPAD_RIGHT_THUMB,
            }
            ds4_btn_map = {
                "BTN_SOUTH": vg.DS4_BUTTONS.DS4_BUTTON_CROSS,
                "BTN_EAST": vg.DS4_BUTTONS.DS4_BUTTON_CIRCLE,
                "BTN_WEST": vg.DS4_BUTTONS.DS4_BUTTON_SQUARE,
                "BTN_NORTH": vg.DS4_BUTTONS.DS4_BUTTON_TRIANGLE,
                "BTN_TL": vg.DS4_BUTTONS.DS4_BUTTON_SHOULDER_LEFT,
                "BTN_TR": vg.DS4_BUTTONS.DS4_BUTTON_SHOULDER_RIGHT,
                "BTN_SELECT": vg.DS4_BUTTONS.DS4_BUTTON_SHARE,
                "BTN_START": vg.DS4_BUTTONS.DS4_BUTTON_OPTIONS,
                "BTN_THUMBL": vg.DS4_BUTTONS.DS4_BUTTON_THUMB_LEFT,
                "BTN_THUMBR": vg.DS4_BUTTONS.DS4_BUTTON_THUMB_RIGHT,
            }
            self._status("bridged", self.profile)
            self._log(f"[{self.name}] BRIDGED ({joy.get_name()} -> profile={self.profile})")

            while not self._stop_event.is_set():
                pygame.event.pump()
                # Buttons
                for b_idx in range(min(joy.get_numbuttons(), len(self._BTN_NAMES))):
                    b_name = self._BTN_NAMES[b_idx]
                    if b_name in blocked:
                        continue
                    pressed = bool(joy.get_button(b_idx))
                    if pressed and on_activity is not None:
                        on_activity(self.kbd_path, "")
                    target = replacements.get(b_name, b_name)
                    if target in x360_btn_map:
                        btn = ds4_btn_map.get(target) if is_sony else x360_btn_map[target]
                        if btn is None:
                            continue
                        if pressed:
                            pad.press_button(button=btn)
                        else:
                            pad.release_button(button=btn)

                # Axes
                axes: dict[str, float] = {}
                for a_idx in range(min(joy.get_numaxes(), len(self._AXIS_NAMES))):
                    a_name = self._AXIS_NAMES[a_idx]
                    if a_name in blocked:
                        val = 0.0
                    else:
                        val = float(joy.get_axis(a_idx))
                        if abs(val) > 0.35 and on_activity is not None:
                            on_activity(self.kbd_path, "")
                    axes[replacements.get(a_name, a_name)] = val

                pad.left_joystick_float(
                    x_value_float=max(-1.0, min(1.0, axes.get("ABS_X", 0.0))),
                    y_value_float=max(-1.0, min(1.0, -axes.get("ABS_Y", 0.0))),
                )
                pad.right_joystick_float(
                    x_value_float=max(-1.0, min(1.0, axes.get("ABS_RX", 0.0))),
                    y_value_float=max(-1.0, min(1.0, -axes.get("ABS_RY", 0.0))),
                )
                lt = max(0.0, min(1.0, (axes.get("ABS_Z", -1.0) + 1.0) / 2.0)) if "ABS_Z" in axes else 0.0
                rt = max(0.0, min(1.0, (axes.get("ABS_RZ", -1.0) + 1.0) / 2.0)) if "ABS_RZ" in axes else 0.0
                pad.left_trigger_float(value_float=lt)
                pad.right_trigger_float(value_float=rt)
                pad.update()
                self._stop_event.wait(0.008)
        except Exception as exc:
            self._log(f"[{self.name}] Error: {exc}")
            self._status("error", str(exc))
        finally:
            if pad is not None:
                try:
                    pad.reset()
                    pad.update()
                except Exception:
                    pass
