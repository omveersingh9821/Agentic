# Topic 7: Multi-agent (supervisor + specialists).
# Instead of ONE agent with every tool, a small team:
#   - a SUPERVISOR that only decides who works next (no tools)
#   - SPECIALISTS, each with its own prompt and a few tools
#
#            ┌──────────────► policy_expert  (search_docs: SkyNest rules)
#   START → supervisor ◄─────┘
#            │  ▲
#            │  └─────────── weather_expert (weather + calculator)
#            │
#            └── FINISH ──► writer → END     (combines everyone's notes into the answer)
#
# The supervisor uses structured output (Topic 3) to pick the next step, and
# Command (Topic 1) to jump there. Each specialist reports back to the supervisor.

import operator
from typing import Annotated, Literal, TypedDict

from langchain.agents import create_agent
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from core import config
from core.models import make_model
from schemas.outputs import Route
from tools.langchain_tools import calculator, search_docs, weather

MAX_TURNS = 5  # safety limit: after this many specialist turns, the writer answers anyway

# Each specialist: a focused prompt + only the tools it needs.
SPECIALISTS = {
    "policy_expert": {
        "prompt": "You are SkyNest Air's policy expert. Use search_docs to answer from the "
        "official documents only, and name the source file. If they don't say, reply 'not in "
        "the documents'.",
        "tools": [search_docs, calculator],
    },
    "weather_expert": {
        "prompt": "You are a weather expert. Use the weather tool for current conditions and "
        "the calculator for any math. Reply with short facts.",
        "tools": [weather, calculator],
    },
}

SUPERVISOR_PROMPT = """You lead a small team that helps SkyNest Air travellers.
Specialists:
- policy_expert: SkyNest Air rules (refunds, baggage, pets, NestPoints loyalty)
- weather_expert: current weather in cities, and math

Look at the question and the notes so far. Choose ONE specialist and give them a clear task,
or choose FINISH when the notes are enough to answer. Never ask for the same thing twice.

Question: {question}

Notes so far:
{notes}"""


# --- The shared state: what every node can read ---
class TeamState(TypedDict):
    question: str
    task: str  # the supervisor's current job for a specialist
    notes: Annotated[list[dict], operator.add]  # each specialist ADDS its report here
    answer: str  # the final answer (written by the writer)


def format_notes(notes):
    if not notes:
        return "(none yet)"
    return "\n".join(f"- {n['agent']} ({n['task']}): {n['result']}" for n in notes)


def choose_next(route_next, turns_done):
    """Follow the supervisor, unless we've hit the turn limit."""
    if route_next == "FINISH" or turns_done >= MAX_TURNS:
        return "writer"
    return route_next


def build_graph(model_name):
    supervisor_model = make_model(model_name).with_structured_output(Route, method="json_schema")
    writer_model = make_model(model_name)
    agents = {
        name: create_agent(
            model=make_model(model_name), tools=s["tools"], system_prompt=s["prompt"]
        )
        for name, s in SPECIALISTS.items()
    }

    # --- The supervisor: decides who works next ---
    def supervisor(
        state: TeamState,
    ) -> Command[Literal["policy_expert", "weather_expert", "writer"]]:
        prompt = SUPERVISOR_PROMPT.format(
            question=state["question"], notes=format_notes(state["notes"])
        )
        route = supervisor_model.invoke(prompt)
        target = choose_next(route.next, len(state["notes"]))
        # Jump to the chosen node, and hand over the task.
        return Command(goto=target, update={"task": route.task})

    # --- One function builds every specialist node ---
    def make_specialist(name):
        def specialist(state: TeamState):
            task = state["task"]  # the job the supervisor just gave us
            reply = agents[name].invoke({"messages": [{"role": "user", "content": task}]})
            report = {"agent": name, "task": task, "result": reply["messages"][-1].text}
            return {"notes": [report]}  # added to the shared notes

        return specialist

    # --- The writer: turns all the notes into one answer for the user ---
    def writer(state: TeamState):
        reply = writer_model.invoke(
            f"Question: {state['question']}\n\nNotes from the team:\n"
            f"{format_notes(state['notes'])}\n\n"
            "Write the final answer for the traveller. Be short and clear. "
            "If the notes cite document files (like refunds.md), name them as sources. "
            "Don't add facts that aren't in the notes."
        )
        return {"answer": reply.text}

    graph = StateGraph(TeamState)
    graph.add_node("supervisor", supervisor)
    for name in SPECIALISTS:
        graph.add_node(name, make_specialist(name))
        graph.add_edge(name, "supervisor")  # specialists always report back
    graph.add_node("writer", writer)
    graph.add_edge(START, "supervisor")
    graph.add_edge("writer", END)
    return graph.compile()


def run_team(question, model_name=config.MODEL, callbacks=None):
    graph = build_graph(model_name)
    result = graph.invoke(
        {"question": question, "task": "", "notes": [], "answer": ""},
        {"recursion_limit": MAX_TURNS * 2 + 5, "callbacks": callbacks},
    )
    return {
        "model": model_name,
        "team_work": result["notes"],  # who did what, in order
        "answer": result["answer"],
    }


def draw_graph():
    return build_graph(config.MODEL).get_graph().draw_mermaid()


def first_route(question, model_name=config.MODEL):
    """Only the supervisor's FIRST decision (used by evals: cheap to test routing)."""
    supervisor_model = make_model(model_name).with_structured_output(Route, method="json_schema")
    return supervisor_model.invoke(SUPERVISOR_PROMPT.format(question=question, notes="(none yet)"))
