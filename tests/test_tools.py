import pytest

from tools.basic import run_tool


def test_weather_known_city():
    assert "32°C" in run_tool("get_weather", {"city": "Delhi"})


def test_weather_unknown_city():
    with pytest.raises(ValueError):
        run_tool("get_weather", {"city": "Atlantis"})


def test_calculate():
    assert run_tool("calculate", {"operation": "multiply", "a": 6, "b": 7}) == "42"


def test_divide_by_zero():
    with pytest.raises(ValueError):
        run_tool("calculate", {"operation": "divide", "a": 1, "b": 0})


def test_unknown_tool():
    with pytest.raises(ValueError):
        run_tool("fly_to_moon", {})
