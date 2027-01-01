import pytest

from keyboards_as_gamepads import config


def test_bindings_round_trip():
    config.save_player_bindings("pad", {"up": "KEY_I"}, ["KEY_F9"])
    bindings, toggles = config.load_player_bindings("pad")
    assert bindings["up"] == "KEY_I"
    assert bindings["down"] == "KEY_S"
    assert toggles == ["KEY_F9", ""]


def test_blocked_inputs_keep_bindings():
    config.save_player_bindings("pad", {"up": "KEY_I"}, [])
    config.save_blocked_inputs("pad", ["ABS_Z", "ABS_Z"])
    assert config.load_blocked_inputs("pad") == ["ABS_Z"]
    assert config.load_player_bindings("pad")[0]["up"] == "KEY_I"


@pytest.mark.xfail(strict=True, reason="plan 3.1: corrupt config is overwritten")
def test_corrupt_config_is_not_lost():
    config.CONFIG_PATH.write_text("{broken", encoding="utf-8")
    config.save_blocked_inputs("pad", ["ABS_Z"])
    saved = [p.read_text(encoding="utf-8") for p in config.CONFIG_PATH.parent.iterdir()]
    assert "{broken" in saved
