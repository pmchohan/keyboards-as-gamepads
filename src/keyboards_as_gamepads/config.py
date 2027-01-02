"""Shared profiles, action definitions, key formatting, and JSON binding persistence."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile

TOGGLE_COOLDOWN = 0.35

DIRECTION_ACTIONS = ("up", "down", "left", "right")
RIGHT_STICK_ACTIONS = ("rs_up", "rs_down", "rs_left", "rs_right")

ALL_ACTIONS = (
    "up", "down", "left", "right",
    "rs_up", "rs_down", "rs_left", "rs_right",
    "north", "east", "west", "south",
    "lb", "rb", "lt", "rt",
    "start", "select",
)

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

PROFILE_NAMES = ("x360", "tekken", "sony")

CONFIG_PATH = Path.home() / ".config" / "keyboards-as-gamepads" / "bindings.json"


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


def _write_all_bindings(all_data: dict[str, dict]) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(all_data, indent=2) + "\n"
    fd, tmp_path = tempfile.mkstemp(dir=CONFIG_PATH.parent, prefix=".bindings-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp_path, CONFIG_PATH)
    except BaseException:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def load_all_bindings() -> dict[str, dict]:
    if not CONFIG_PATH.exists():
        return {}
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        backup = CONFIG_PATH.with_name(f"{CONFIG_PATH.name}.bak")
        try:
            backup.write_bytes(CONFIG_PATH.read_bytes())
            print(f"Warning: corrupt config {CONFIG_PATH} backed up to {backup}", file=sys.stderr)
        except OSError:
            pass
        return {}
    except OSError:
        return {}


def load_player_bindings(config_key: str) -> tuple[dict[str, str], list[str]]:
    data = load_all_bindings().get(config_key, {})
    bindings = dict(DEFAULT_BINDINGS)
    saved_bindings = data.get("bindings")
    if isinstance(saved_bindings, dict):
        for action, key_name in saved_bindings.items():
            if action in ALL_ACTIONS and isinstance(key_name, str):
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
        "bindings": {a: bindings.get(a, DEFAULT_BINDINGS[a]) for a in ALL_ACTIONS},
        "toggle_keys": toggles,
    }
    _write_all_bindings(all_data)


def load_blocked_inputs(config_key: str) -> list[str]:
    data = load_all_bindings().get(config_key, {})
    blocked = data.get("blocked_inputs")
    if isinstance(blocked, list):
        return [x for x in blocked if isinstance(x, str)]
    return []


def save_blocked_inputs(config_key: str, blocked_inputs: list[str]) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    all_data = load_all_bindings()
    entry = all_data.get(config_key, {})
    if not isinstance(entry, dict):
        entry = {}
    entry["blocked_inputs"] = sorted(set(blocked_inputs))
    all_data[config_key] = entry
    _write_all_bindings(all_data)


def load_blocked_replacements(config_key: str) -> dict[str, str]:
    data = load_all_bindings().get(config_key, {})
    raw = data.get("blocked_replacements")
    if isinstance(raw, dict):
        return {str(k): str(v) for k, v in raw.items() if isinstance(k, str) and isinstance(v, str)}
    return {}


def save_blocked_replacements(config_key: str, replacements: dict[str, str]) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    all_data = load_all_bindings()
    entry = all_data.get(config_key, {})
    if not isinstance(entry, dict):
        entry = {}
    entry["blocked_replacements"] = dict(replacements)
    all_data[config_key] = entry
    _write_all_bindings(all_data)
