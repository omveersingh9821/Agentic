# Topic 3: Structured output.
# Instead of free text, the model returns data that matches a Pydantic model,
# so our code can use it directly: ticket.priority, report.warmest_city, ...
#
#   text ──► model + schema ──► {"category": "refund", "priority": "high", ...} ──► Python object
#
# Three ways, from lowest to highest level:
#   1. Anthropic SDK: client.messages.parse(output_format=Model)     Claude only
#   2. LangChain:     model.with_structured_output(Model)            any provider
#   3. Agent:         create_agent(..., response_format=Model)        tools first, typed answer last

from langchain.agents import create_agent

from agents.prompts import SYSTEM_PROMPT
from core import config
from core.llm import client
from core.models import make_model
from schemas.outputs import SupportTicket, WeatherReport
from tools.langchain_tools import calculator, weather

EXTRACT_PROMPT = "Extract the support ticket details from this customer message:\n\n"


# --- 1. Anthropic SDK (Claude only) ---
def extract_ticket_sdk(text):
    response = client.messages.parse(
        model=config.MODEL,
        max_tokens=config.MAX_TOKENS,
        messages=[{"role": "user", "content": EXTRACT_PROMPT + text}],
        output_format=SupportTicket,  # the API is constrained to this JSON shape
    )
    return response.parsed_output  # already a validated SupportTicket


# --- 2. LangChain (any provider: Claude, GPT, Gemini, ...) ---
def extract_ticket(text, model_name=config.MODEL):
    # method="json_schema": the provider itself enforces the shape (safest; needed on Opus 5.5).
    model = make_model(model_name).with_structured_output(SupportTicket, method="json_schema")
    return model.invoke(EXTRACT_PROMPT + text)  # returns a SupportTicket


# --- 3. Agent: use tools, then answer in a fixed shape ---
def run_weather_report(goal, model_name=config.MODEL):
    agent = create_agent(
        model=make_model(model_name),
        tools=[weather, calculator],
        system_prompt=SYSTEM_PROMPT,
        response_format=WeatherReport,  # the final answer must be a WeatherReport
    )
    result = agent.invoke({"messages": [{"role": "user", "content": goal}]})
    return result["structured_response"]  # a WeatherReport object
