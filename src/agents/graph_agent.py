# The same agent, built as a LangGraph graph — so you can SEE the loop.
#
#   START → model ──(tool needed?)── yes → tools → back to model
#                         └──────── no  → END
#
# Memory: each conversation has a thread_id; the checkpointer (core/memory.py)
# saves its messages to SQLite, so follow-ups remember earlier ones, even after a restart.

import uuid

from langchain_core.messages import SystemMessage, ToolMessage
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, MessagesState, StateGraph

from agents.prompts import SYSTEM_PROMPT
from core import config
from core.memory import memory  # saved to SQLite (Topic 2)
from core.models import get_backup_models, make_model
from tools.langchain_tools import calculator, weather

MAX_STEPS = 10
TOOLS = [weather, calculator]
TOOLS_BY_NAME = {t.name: t for t in TOOLS}


def build_graph(model_name):
    # The model, told about our tools. If it fails, try backup models (other providers).
    model = make_model(model_name).bind_tools(TOOLS)
    backups = [make_model(name).bind_tools(TOOLS) for name in get_backup_models(model_name)]
    model = model.with_fallbacks(backups)

    # --- Node 1: ask the model what to do next ---
    def call_model(state: MessagesState):
        reply = model.invoke([SystemMessage(SYSTEM_PROMPT)] + state["messages"])
        return {"messages": [reply]}  # added to the state's message list

    # --- Node 2: run every tool the model asked for ---
    def run_tools(state: MessagesState):
        results = []
        for call in state["messages"][-1].tool_calls:
            output = TOOLS_BY_NAME[call["name"]].invoke(call["args"])
            results.append(ToolMessage(content=output, tool_call_id=call["id"], name=call["name"]))
        return {"messages": results}

    # --- Edge rule: after the model, go to tools or finish? ---
    def needs_tool(state: MessagesState):
        if state["messages"][-1].tool_calls:
            return "tools"
        return END

    # --- Draw the graph ---
    graph = StateGraph(MessagesState)
    graph.add_node("model", call_model)
    graph.add_node("tools", run_tools)
    graph.add_edge(START, "model")
    graph.add_conditional_edges("model", needs_tool, ["tools", END])
    graph.add_edge("tools", "model")  # after tools, always back to the model

    return graph.compile(checkpointer=memory)


def run_graph_agent(goal, model_name=config.MODEL, thread_id=None, callbacks=None):
    # New conversation if no thread_id was given.
    thread_id = thread_id or str(uuid.uuid4())
    run_config = {"configurable": {"thread_id": thread_id}, "recursion_limit": MAX_STEPS * 2 + 1}

    graph = build_graph(model_name)

    # Remember how long the conversation was, so we only report this turn's steps.
    previous = len(graph.get_state(run_config).values.get("messages", []))

    try:
        result = graph.invoke(
            {"messages": [{"role": "user", "content": goal}]},
            {**run_config, "callbacks": callbacks},
        )
    except GraphRecursionError:
        return {"thread_id": thread_id, "answer": "Stopped: reached the step limit.", "steps": []}

    new_messages = result["messages"][previous:]
    final = new_messages[-1]
    steps = [{"tool": m.name, "result": m.content} for m in new_messages if m.type == "tool"]

    return {
        "thread_id": thread_id,  # send this back to continue the conversation
        "model": model_name,
        "answered_by": final.response_metadata.get("model_name"),
        "answer": final.text,
        "steps": steps,
    }


def draw_graph():
    """The graph as a Mermaid diagram (paste into mermaid.live to see it)."""
    return build_graph(config.MODEL).get_graph().draw_mermaid()
