# STEP 1: Tools — the agent's "hands".
#
# A tool has two parts:
#   1. A description (TOOLS list below) that we send to the model, so it knows the tool exists.
#   2. A normal Python function that OUR code runs when the model asks for it.
# The model never runs code itself. It only asks; we run it and send back the result.

TOOLS = [
    {
        "name": "get_weather",
        "description": "Get the current weather for a city.",
        "input_schema": {
            "type": "object",
            "properties": {
                "city": {"type": "string", "description": "City name, e.g. Delhi"},
            },
            "required": ["city"],
        },
    },
    {
        "name": "calculate",
        "description": "Do basic math on two numbers. Use this for any arithmetic.",
        "input_schema": {
            "type": "object",
            "properties": {
                "operation": {
                    "type": "string",
                    "enum": ["add", "subtract", "multiply", "divide"],
                },
                "a": {"type": "number"},
                "b": {"type": "number"},
            },
            "required": ["operation", "a", "b"],
        },
    },
]


# Fake data for now. In a real agent this would call a weather API.
FAKE_WEATHER = {
    "delhi": "32°C, sunny",
    "mumbai": "29°C, humid",
    "bangalore": "24°C, cloudy",
    "london": "8°C, rainy",
}


def get_weather(city):
    weather = FAKE_WEATHER.get(city.lower())
    if weather is None:
        raise ValueError(f"No weather data for '{city}'. Known cities: {', '.join(FAKE_WEATHER)}")
    return f"Weather in {city}: {weather}"


def calculate(operation, a, b):
    if operation == "add":
        return str(a + b)
    if operation == "subtract":
        return str(a - b)
    if operation == "multiply":
        return str(a * b)
    if operation == "divide":
        if b == 0:
            raise ValueError("Cannot divide by zero")
        return str(a / b)
    raise ValueError(f"Unknown operation: {operation}")


def run_tool(name, tool_input):
    """Run the tool the model asked for and return its result as text."""
    if name == "get_weather":
        return get_weather(tool_input["city"])
    if name == "calculate":
        return calculate(tool_input["operation"], tool_input["a"], tool_input["b"])
    raise ValueError(f"Unknown tool: {name}")
