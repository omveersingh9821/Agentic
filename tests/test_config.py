from core import config


def test_settings_have_values():
    assert config.MODEL != ""
    assert config.MAX_TOKENS > 0
