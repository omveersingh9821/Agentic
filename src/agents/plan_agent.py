# Topic 5: Planning (plan-and-execute).
# Instead of deciding one tool call at a time, the agent first writes a PLAN,
# then carries it out step by step, then writes the final answer.
#
#   START → planner → executor ─┐ (one step per visit)
#                        ▲      │ more steps? yes → back to executor
#                        └──────┘
#                               │ no
#                               ▼
#                          finalizer → END
#
#   planner    one model call with structured output (Topic 3) → Plan(steps=[...])
#   executor   a small tool-using agent (Topic 0) does ONE step, result is saved
#   finalizer  reads every step's result and writes the answer

import operator
from typing import Annotated, TypedDict

from langchain.agents import create_agent
from langgraph.graph import END, START, StateGraph

from core import config
from core.models import make_model
from schemas.outputs import Plan
from tools.langchain_tools import calculator, weather

MAX_PLAN_STEPS = 6  # safety limit: a plan longer than this is cut


# --- The state: what the graph remembers while it runs ---
class PlanState(TypedDict):
    goal: str
    plan: list[str]
    # Annotated[..., operator.add] = each node's results are ADDED to the list, not replacing it.
    results: Annotated[list[dict], operator.add]
    answer: str


PLANNER_PROMPT = (
    "Make a short step-by-step plan for this goal. "
    "Available tools: weather(city) and calculator(add/subtract/multiply/divide). "
    f"Use at most {MAX_PLAN_STEPS} steps. Don't do the steps, only list them.\n\nGoal: "
)


def next_step(state: PlanState):
    """After each executor visit: more steps left → executor again, else → finalizer."""
    if len(state["results"]) < len(state["plan"]):
        return "executor"
    return "finalizer"


def build_graph(model_name):
    planner_model = make_model(model_name).with_structured_output(Plan, method="json_schema")
    worker = create_agent(model=make_model(model_name), tools=[weather, calculator])
    writer = make_model(model_name)

    # --- Node 1: write the plan (no tools, just thinking ahead) ---
    def planner(state: PlanState):
        plan = planner_model.invoke(PLANNER_PROMPT + state["goal"])
        return {"plan": plan.steps[:MAX_PLAN_STEPS]}

    # --- Node 2: do the NEXT step, with tools ---
    def executor(state: PlanState):
        step_number = len(state["results"])  # how many are done = index of the next one
        step = state["plan"][step_number]
        done_so_far = "\n".join(f"- {r['step']}: {r['result']}" for r in state["results"])

        task = (
            f"Overall goal: {state['goal']}\n"
            f"Results so far:\n{done_so_far or '- (none yet)'}\n\n"
            f"Do ONLY this step now and reply with its result in one short line: {step}"
        )
        reply = worker.invoke({"messages": [{"role": "user", "content": task}]})
        result = reply["messages"][-1].text
        return {"results": [{"step": step, "result": result}]}  # added to the list

    # --- Node 3: write the final answer from all the results ---
    def finalizer(state: PlanState):
        notes = "\n".join(f"- {r['step']}: {r['result']}" for r in state["results"])
        reply = writer.invoke(
            f"Goal: {state['goal']}\n\nResults of each step:\n{notes}\n\n"
            "Write the final answer for the user. Be short and clear."
        )
        return {"answer": reply.text}

    graph = StateGraph(PlanState)
    graph.add_node("planner", planner)
    graph.add_node("executor", executor)
    graph.add_node("finalizer", finalizer)
    graph.add_edge(START, "planner")
    graph.add_conditional_edges("planner", next_step, ["executor", "finalizer"])
    graph.add_conditional_edges("executor", next_step, ["executor", "finalizer"])
    graph.add_edge("finalizer", END)
    return graph.compile()


def run_plan_agent(goal, model_name=config.MODEL, callbacks=None):
    graph = build_graph(model_name)
    # Each plan step is one graph step, so allow a few more than MAX_PLAN_STEPS.
    run_config = {"recursion_limit": MAX_PLAN_STEPS + 5, "callbacks": callbacks}
    result = graph.invoke({"goal": goal, "results": []}, run_config)
    return {
        "model": model_name,
        "plan": result["plan"],
        "results": result["results"],
        "answer": result["answer"],
    }


def draw_graph():
    return build_graph(config.MODEL).get_graph().draw_mermaid()
