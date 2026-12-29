from tools.langchain_tools import calculator, weather


# LangChain tools are called with .invoke({...}); no model needed.
def test_weather_tool():
    assert "32°C" in weather.invoke({"city": "Delhi"})


def test_weather_tool_error_is_text():
    assert weather.invoke({"city": "Atlantis"}).startswith("Error:")


def test_calculator_tool():
    assert calculator.invoke({"operation": "add", "a": 2, "b": 3}) == "5.0"
