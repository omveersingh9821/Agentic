# Topic 3: the SHAPES we want back from the model.
# A Pydantic model is a contract: field names, types, allowed values.
# The Field(description=...) text is sent to the model, so write it for the model.

from typing import Literal

from pydantic import BaseModel, Field


# --- Example 1: extraction (messy text in, clean fields out) ---
class SupportTicket(BaseModel):
    customer_name: str | None = Field(description="The customer's name, or null if not given")
    email: str | None = Field(description="The customer's email, or null if not given")
    order_id: str | None = Field(description="Order number mentioned, or null")
    issue: str = Field(description="One short sentence describing the problem")
    category: Literal["delivery", "payment", "refund", "product", "other"]
    priority: Literal["low", "medium", "high"] = Field(
        description="high = angry customer or money lost; low = simple question"
    )
    sentiment: Literal["positive", "neutral", "negative"]


# --- Example 2: an agent's final answer (tools first, then a typed report) ---
class CityWeather(BaseModel):
    city: str
    temperature_c: float
    condition: str = Field(description="e.g. sunny, rainy, humid")
    advice: str = Field(description="One short tip, e.g. 'carry an umbrella'")


class WeatherReport(BaseModel):
    cities: list[CityWeather]
    warmest_city: str
    summary: str = Field(description="One sentence comparing the cities")


# --- Topic 5: a plan the agent writes BEFORE doing anything ---
class Plan(BaseModel):
    steps: list[str] = Field(
        description="Short, ordered steps. Each step is one clear action, e.g. 'Get Delhi weather'"
    )


# --- Topic 7: the supervisor's decision: who works next, on what ---
class Route(BaseModel):
    next: Literal["policy_expert", "weather_expert", "FINISH"] = Field(
        description="Which specialist should work next, or FINISH if we can answer now"
    )
    task: str = Field(description="The exact job for that specialist (empty if FINISH)")
    reason: str = Field(description="One short sentence: why this choice")
