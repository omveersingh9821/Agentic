# Topic 1: Human-in-the-loop (HITL)
# The graph agent, plus one new step: before a risky tool runs, the graph
# PAUSES and waits for a human to say "approve" or "reject".
#
#   START → model ──(no tool)──────────────→ END
#             │
#             ├──(safe tool)──→ tools → model
#             │
#             └──(risky tool)─→ approval ──(approve)──→ tools → model
#                                  ⏸        └(reject)──→ model (told "rejected")
#
# Two LangGraph features make this work:
#   interrupt(data)          pauses the graph and sends `data` to the caller
#   Command(resume=answer)   continues the paused graph; interrupt() returns `answer`
# The pause survives between HTTP requests because the checkpointer saved the state.

import uuid
from typing import Literal

from langchain_core.messages import SystemMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.types import Command, interrupt

from agents.prompts import SYSTEM_PROMPT
from core import config
from core.models import get_backup_models, make_model
from tools.langchain_tools import RISKY_TOOLS, calculator, send_email, weather

MAX_STEPS = 10
TOOLS = [weather, calculator, send_email]
TOOLS_BY_NAME = {t.name: t for t in TOOLS}

# Needed for pausing: the paused state is saved here until the human answers.
memory = InMemorySaver()


def build_graph(model_name):
    model = make_model(model_name).bind_tools(TOOLS)
    backups = [make_model(name).bind_tools(TOOLS) for name in get_backup_models(model_name)]
    model = model.with_fallbacks(backups)

    # --- Node 1: ask the model what to do next (same as graph_agent) ---
    def call_model(state: MessagesState):
        reply = model.invoke([SystemMessage(SYSTEM_PROMPT)] + state["messages"])
        return {"messages": [reply]}

    # --- Node 2 (NEW): ask a human before risky tools run ---
    # Command[...] tells LangGraph (and the diagram) where this node can go next.
    def approval(state: MessagesState) -> Command[Literal["tools", "model"]]:
        calls = state["messages"][-1].tool_calls
        risky = [{"tool": c["name"], "args": c["args"]} for c in calls if c["name"] in RISKY_TOOLS]

        # ⏸ The graph stops here. `risky` is shown to the caller.
        # When resumed, `decision` is whatever the human sent ("approve" or "reject").
        decision = interrupt({"question": "Allow these actions?", "actions": risky})

        if decision == "approve":
            return Command(goto="tools")

        # Rejected: every tool call still needs an answer, so tell the model "no".
        rejected = [
            ToolMessage(
                content="The user rejected this action. Do not try it again.",
                tool_call_id=c["id"],
                name=c["name"],
            )
            for c in calls
        ]
        return Command(goto="model", update={"messages": rejected})

    # --- Node 3: run the tools (same as graph_agent) ---
    def run_tools(state: MessagesState):
        results = []
        for call in state["messages"][-1].tool_calls:
            output = TOOLS_BY_NAME[call["name"]].invoke(call["args"])
            results.append(ToolMessage(content=output, tool_call_id=call["id"], name=call["name"]))
        return {"messages": results}

    # --- Edge rule: finish, run tools, or ask a human first? ---
    def next_step(state: MessagesState):
        calls = state["messages"][-1].tool_calls
        if not calls:
            return END
        if any(c["name"] in RISKY_TOOLS for c in calls):
            return "approval"
        return "tools"

    graph = StateGraph(MessagesState)
    graph.add_node("model", call_model)
    graph.add_node("approval", approval)
    graph.add_node("tools", run_tools)
    graph.add_edge(START, "model")
    graph.add_conditional_edges("model", next_step, ["approval", "tools", END])
    graph.add_edge("tools", "model")
    # No edges out of "approval": its Command decides where to go.

    return graph.compile(checkpointer=memory)


def _report(result, thread_id, model_name):
    """Turn the graph's result into a simple reply: either 'waiting' or 'done'."""
    # If the graph paused, LangGraph puts the interrupt data under "__interrupt__".
    if result.get("__interrupt__"):
        return {
            "status": "waiting_for_approval",
            "thread_id": thread_id,  # send this to /hitl-agent/resume
            "pending": result["__interrupt__"][0].value,
        }

    final = result["messages"][-1]
    return {
        "status": "done",
        "thread_id": thread_id,
        "model": model_name,
        "answer": final.text,
    }


def run_hitl_agent(goal, model_name=config.MODEL, thread_id=None):
    """Start (or continue) a conversation. May stop and wait for approval."""
    thread_id = thread_id or str(uuid.uuid4())
    run_config = {"configurable": {"thread_id": thread_id}, "recursion_limit": MAX_STEPS * 2 + 1}
    graph = build_graph(model_name)
    result = graph.invoke({"messages": [{"role": "user", "content": goal}]}, run_config)
    return _report(result, thread_id, model_name)


def resume_hitl_agent(thread_id, decision, model_name=config.MODEL):
    """Give the human's answer ("approve" or "reject") to a paused conversation."""
    run_config = {"configurable": {"thread_id": thread_id}, "recursion_limit": MAX_STEPS * 2 + 1}
    graph = build_graph(model_name)
    result = graph.invoke(Command(resume=decision), run_config)
    return _report(result, thread_id, model_name)


def is_waiting(thread_id):
    """True if this conversation is paused, waiting for a human."""
    graph = build_graph(config.MODEL)
    state = graph.get_state({"configurable": {"thread_id": thread_id}})
    return bool(state.next)  # .next lists the nodes left to run; empty = not paused


def draw_graph():
    return build_graph(config.MODEL).get_graph().draw_mermaid()
