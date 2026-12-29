# The same agent as agent.py, built with LangChain.
# LangChain writes the loop for us. Provider details live in models.py.

from langchain.agents import create_agent
from langchain.agents.middleware import ModelFallbackMiddleware
from langgraph.errors import GraphRecursionError

from agents.prompts import SYSTEM_PROMPT
from core import config
from core.models import get_backup_models, make_model
from tools.langchain_tools import calculator, weather

MAX_STEPS = 10


# --- Agent ---
def run_lc_agent(goal, model_name=config.MODEL, callbacks=None):
    # If the main model fails (provider down, rate limit, timeout),
    # LangChain retries the same step with the next backup model.
    middleware = []
    backups = get_backup_models(model_name)
    if backups:
        middleware.append(ModelFallbackMiddleware(*[make_model(name) for name in backups]))

    agent = create_agent(
        model=make_model(model_name),
        tools=[weather, calculator],
        system_prompt=SYSTEM_PROMPT,
        middleware=middleware,
    )

    try:
        # Each step = 1 model call + 1 tool call, so the graph limit is about 2 x MAX_STEPS.
        result = agent.invoke(
            {"messages": [{"role": "user", "content": goal}]},
            config={"recursion_limit": MAX_STEPS * 2 + 1, "callbacks": callbacks},
        )
    except GraphRecursionError:
        return {"model": model_name, "answer": "Stopped: reached the step limit.", "steps": []}

    messages = result["messages"]
    final = messages[-1]

    # Tool results show up as "tool" messages in the history.
    steps = [{"tool": m.name, "result": m.content} for m in messages if m.type == "tool"]

    return {
        "model": model_name,  # the model you asked for
        "answered_by": final.response_metadata.get("model_name"),  # the model that answered
        "answer": final.text,
        "steps": steps,
    }
