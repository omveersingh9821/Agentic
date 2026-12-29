# Topic 7 — Multi-agent (supervisor + specialists)

**Code:** `src/agents/team_agent.py`, `Route` in `src/schemas/outputs.py` · **Endpoints:** `POST /team`, `GET /team-graph` · **Tests:** `tests/test_team_agent.py`

## 1. What is it?

Until now each request had **one agent** holding all the tools. A **multi-agent system** splits the work across a small team, like a company:

| Role | Job | Tools |
|---|---|---|
| **Supervisor** (manager) | Reads the question, decides *who* works next and on *what*, decides when to stop | none |
| **policy_expert** | SkyNest Air rules | `search_docs` (RAG, Topic 6), `calculator` |
| **weather_expert** | Current weather and math | `weather`, `calculator` |
| **writer** | Turns everyone's notes into one clear answer | none |

Each specialist is a normal agent (Topic 0) with its **own prompt and only a few tools**.

## 2. Why do we need it?

One agent with everything works for small apps. As apps grow, it breaks down:

| Problem with one big agent | How a team helps |
|---|---|
| 30 tools → the model picks the wrong one | Each specialist sees 2–3 tools |
| One giant prompt full of rules for everything | Each prompt is short and focused |
| Hard to test or improve one area without breaking another | Test and change one specialist at a time |
| One model for everything | Cheap model for simple specialists, strong model to supervise |
| Different teams own different parts | Each team owns its agent |

It's **separation of concerns**, the same idea as splitting code into modules.

## 3. Visualize it

### The graph

```mermaid
flowchart TD
    START([start]) --> S{{"<b>supervisor</b><br/>structured output → Route(next, task)"}}
    S -- "next = policy_expert" --> P["<b>policy_expert</b><br/>search_docs, calculator"]
    S -- "next = weather_expert" --> W["<b>weather_expert</b><br/>weather, calculator"]
    P -- "report → notes" --> S
    W -- "report → notes" --> S
    S -- "next = FINISH<br/>(or turn limit)" --> WR["<b>writer</b><br/>notes → answer"]
    WR --> END([end])
    style S fill:#e0e7ff,stroke:#4338ca
    style P fill:#d8f3dc,stroke:#2d6a4f
    style W fill:#d8f3dc,stroke:#2d6a4f
    style WR fill:#ffe9a8,stroke:#c99a00
```

### One real run (mixed question)

```mermaid
sequenceDiagram
    actor U as Traveller
    participant S as Supervisor
    participant P as policy_expert
    participant W as weather_expert
    participant WR as writer

    U->>S: "London with my 7 kg dog, Saver fare. Weather? Cost of dog + 5 kg extra bag online?"
    S->>P: task: "Can a 7 kg dog fly in cabin, fee? Extra baggage price online?"
    P-->>S: note: "Yes if dog+carrier ≤ 8 kg, ₹2,500. Extra ₹300/kg online (baggage.md)"
    S->>W: task: "London weather. Also ₹2,500 + 5 × ₹300"
    W-->>S: note: "8°C, rainy. Total ₹4,000"
    S->>WR: FINISH
    WR-->>U: "8°C and rainy. Total ₹4,000 (dog ₹2,500 + bags ₹1,500)…"
```

## 4. How the code works

### a) The supervisor decides with structured output (Topic 3)
```python
class Route(BaseModel):
    next: Literal["policy_expert", "weather_expert", "FINISH"]
    task: str      # the exact job for that specialist
    reason: str    # why (great for debugging)
```
`Literal` means the supervisor **can't** pick an agent that doesn't exist.

### b) It jumps with `Command` (Topic 1)
```python
def supervisor(state) -> Command[Literal["policy_expert", "weather_expert", "writer"]]:
    route = supervisor_model.invoke(prompt_with_question_and_notes)
    target = choose_next(route.next, len(state["notes"]))   # follows it, unless the limit is hit
    return Command(goto=target, update={"task": route.task})
```

### c) Specialists are ordinary agents with their own prompt and tools
```python
SPECIALISTS = {
    "policy_expert":  {"prompt": "You are SkyNest Air's policy expert...", "tools": [search_docs, calculator]},
    "weather_expert": {"prompt": "You are a weather expert...",            "tools": [weather, calculator]},
}
agents = {name: create_agent(model, tools=s["tools"], system_prompt=s["prompt"]) for ...}
```
Each specialist reads `state["task"]`, does it, and **adds** a report to `notes`, then always goes back to the supervisor (`add_edge(name, "supervisor")`).

### d) Shared state = the team's whiteboard
```python
class TeamState(TypedDict):
    question: str
    task: str                                   # current job from the supervisor
    notes: Annotated[list[dict], operator.add]  # every specialist's report, in order
    answer: str
```
Specialists only see **their task**, not the whole conversation. That keeps their context small and focused.

### e) Safety: `MAX_TURNS`
If the supervisor keeps delegating, after 5 specialist turns the writer answers anyway. Same idea as `MAX_STEPS` in every agent so far: **never let agents loop forever.**

## 5. Try it

```
uv run fastapi dev src/api.py
```
`POST /team`:
```json
{"goal": "I'm flying to London with my 7 kg dog on a Saver fare. What's the weather there, and what will the dog and 5 kg of extra baggage bought online cost me in total?"}
```
`team_work` shows who did what in order. Then try a simple one (`"What's the weather in Mumbai?"`) and see the supervisor call only one specialist.

## 6. Live results when built

| Question | Team work | Answer | Time |
|---|---|---|---|
| Dog + baggage + London weather (Claude) | policy_expert → weather_expert | 8°C rainy, ₹4,000 total, with conditions ✅ | 27 s |
| Weather in Mumbai? (GPT) | weather_expert only | 29°C, humid ✅ | 10 s |
| Saver refund 3 days after booking? (Claude) | policy_expert only | No refund, 50% travel credit, explains the 24-hour rule ✅ | 20 s |

The supervisor sent each question only to the specialists it needed.

## 7. When to use / when not

✅ Use multi-agent when:
- There are **clearly different areas** (billing, tech support, sales) with different tools and rules.
- **Too many tools** for one agent to choose well (roughly 10–15+).
- Different parts need **different models**, permissions or owners.
- You want to **test and improve** each area separately.

❌ Don't use it when:
- **One agent with a few tools** does the job. Every hand-off adds model calls: more **cost, latency, and places to fail**. Our Mumbai question needed 3 model calls (supervisor, specialist, writer) where one agent needs 2.
- Information gets **lost between agents**: each hand-off is a summary, like the "telephone game".
- You're adding agents because it *sounds* advanced. Start with one agent; split only when it struggles.

## 8. Alternatives and patterns

| Pattern | How it works | Good for |
|---|---|---|
| **Supervisor** (ours) | A manager routes every step; workers report back | Clear control, easy to debug |
| **Agents as tools** | The main agent calls specialists like tools (`ask_policy_expert(question)`) | Simplest multi-agent; easy to add to an existing agent |
| **Handoffs / swarm** | Agents pass control directly to each other ("transfer to billing") | Customer-service flows; no central manager |
| **Hierarchical** | Supervisors of supervisors (teams of teams) | Large systems |
| **Network** | Any agent can talk to any other | Rarely a good idea: hard to control |
| **Parallel fan-out** | Several agents work at the same time, results merged | Research, comparing options |

Libraries: LangGraph (ours, full control), `langgraph-supervisor` / `langgraph-swarm` (prebuilt), CrewAI and AutoGen (role-based teams), OpenAI Agents SDK (handoffs), Claude Agent SDK (subagents).

## 9. Limits of our version

- Specialists run **one at a time**. Policy and weather could run in parallel.
- **No memory** across requests (could add a checkpointer + `thread_id` like Topic 2).
- The supervisor sees only short notes, not the specialists' full reasoning.
- No evaluation of **routing** yet: "did the supervisor pick the right specialist?" is a great eval (Topic 10).

## 10. Check yourself

1. Why does the supervisor have **no tools**?
2. Why do specialists get only their `task`, not the whole conversation? What's the risk?
3. "What's the weather in Mumbai?" costs 3 model calls with the team. How many with one agent? When is the extra cost worth it?
4. How would you turn `policy_expert` into a tool for a single agent ("agents as tools")?
5. What stops the supervisor from looping forever?

**My notes:**
