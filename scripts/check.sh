#!/usr/bin/env bash
# Lint and test. Creates .venv on first run.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

[[ -x .venv/bin/python ]] || python3 -m venv --system-site-packages .venv
py=.venv/bin/python
"$py" -c 'import pytest, pyflakes' 2>/dev/null || "$py" -m pip install -q pytest pyflakes
"$py" -c 'import evdev, PySide6' 2>/dev/null || "$py" -m pip install -q evdev PySide6

export PYTHONDONTWRITEBYTECODE=1 QT_QPA_PLATFORM=offscreen
status=0
echo "== pyflakes"; "$py" -m pyflakes src scripts tests || status=1
echo "== pytest";   "$py" -m pytest -q -p no:cacheprovider || status=1
exit "$status"
