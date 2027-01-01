import re
from pathlib import Path

from keyboards_as_gamepads import __version__

ROOT = Path(__file__).resolve().parents[1]


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def test_version_is_semver():
    assert re.fullmatch(r"\d+\.\d+\.\d+", __version__)


def test_version_is_not_duplicated():
    assert 'dynamic = ["version"]' in read("pyproject.toml")
    assert not re.search(r'#define MyAppVersion "', read("scripts/windows_installer.iss"))


def test_changelog_top_entry_matches():
    heading = next(line for line in read("CHANGELOG.md").splitlines() if line.startswith("## "))
    assert __version__ in heading


def test_bump():
    import importlib.util
    spec = importlib.util.spec_from_file_location("bump_version", ROOT / "scripts" / "bump_version.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.bump("0.4.9", "patch") == "0.4.10"
    assert module.bump("0.4.9", "minor") == "0.5.0"
    assert module.bump("0.4.9", "major") == "1.0.0"
