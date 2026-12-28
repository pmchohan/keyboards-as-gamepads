"""CLI entry point for keyboards-as-gamepads."""

from __future__ import annotations

import argparse

from .backends import get_backend
from .config import PROFILE_NAMES


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Expose a keyboard as a virtual gamepad with passthrough toggle."
    )
    parser.add_argument("kbd_path", help="Path to keyboard device (e.g. /dev/input/event24)")
    parser.add_argument("name", help='Virtual controller name (e.g. "Virtual X360 P1")')
    parser.add_argument(
        "--profile",
        choices=PROFILE_NAMES,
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
    backend = get_backend()
    worker = backend.ControllerWorker(args.kbd_path, args.name, profile=args.profile)
    worker.run()


if __name__ == "__main__":
    main()
