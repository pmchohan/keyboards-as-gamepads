"""Platform backend selector."""

from __future__ import annotations

import sys


def get_backend():
    if sys.platform.startswith("linux"):
        from . import linux
        return linux
    if sys.platform == "win32":
        from . import windows
        return windows
    raise RuntimeError(f"Unsupported platform: {sys.platform}")
