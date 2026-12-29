# Our tools wrapped for LangChain / LangGraph agents.
# The real logic lives in basic.py; these are thin wrappers.

from typing import Literal

from langchain_core.tools import tool

from tools.basic import calculate, get_weather

# --- Tools ---
# @tool turns a function into a LangChain tool.
# The docstring becomes the description; type hints become the input schema.
# We catch errors and return them as text so the model can recover.


@tool
def weather(city: str) -> str:
    """Get the current weather for a city."""
    try:
        return get_weather(city)
    except ValueError as error:
        return f"Error: {error}"


@tool
def calculator(
    operation: Literal["add", "subtract", "multiply", "divide"], a: float, b: float
) -> str:
    """Do basic math on two numbers. Use this for any arithmetic."""
    try:
        return calculate(operation, a, b)
    except ValueError as error:
        return f"Error: {error}"


# --- A "risky" tool (Topic 1: human-in-the-loop) ---
# Sending an email can't be undone, so the agent must ask a human first.
# It's fake: nothing is really sent. A real one would call an email API here.


@tool
def send_email(to: str, subject: str, body: str) -> str:
    """Send an email. Only use this when the user asks you to send one."""
    return f"Email sent to {to} with subject '{subject}'. (Pretend: nothing was really sent.)"


# Tools a human must approve before they run.
RISKY_TOOLS = {"send_email"}
