#!/usr/bin/env python3
"""Bump the single project version and open a changelog entry."""

from __future__ import annotations

from datetime import date
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
INIT = ROOT / "src" / "keyboards_as_gamepads" / "__init__.py"
CHANGELOG = ROOT / "CHANGELOG.md"


def bump(version: str, part: str) -> str:
    major, minor, patch = map(int, version.split("."))
    if part == "major":
        return f"{major + 1}.0.0"
    if part == "minor":
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"


def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] not in ("patch", "minor", "major"):
        sys.exit("usage: bump_version.py patch|minor|major")
    text = INIT.read_text(encoding="utf-8")
    old = re.search(r'__version__ = "([^"]+)"', text).group(1)
    new = bump(old, sys.argv[1])
    log = CHANGELOG.read_text(encoding="utf-8")
    entry = f"## [{new}] - {date.today().isoformat()}\n\n### Changed\n- \n\n"
    head, sep, tail = log.partition("## [")
    CHANGELOG.write_text(head + entry + sep + tail, encoding="utf-8")
    INIT.write_text(text.replace(f'"{old}"', f'"{new}"'), encoding="utf-8")
    print(f"{old} -> {new}. Now fill in CHANGELOG.md.")


if __name__ == "__main__":
    main()
