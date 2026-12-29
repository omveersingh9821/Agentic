# Topic 5 — Planning (plan-and-execute)

**Code:** `src/agents/plan_agent.py`, `Plan` in `src/schemas/outputs.py` · **Endpoints:** `POST /plan-agent`, `GET /plan-graph` · **Tests:** `tests/test_plan_agent.py`

## 1. What is it?

So far our agents use the **ReAct** style: *think → one tool → look → think → one tool…* They decide **one step at a time** and never write the whole plan down.

A **plan-and-execute** agent works like a person with a to-do list:
1. **Plan:** write all the steps first.
2. **Execute:** do them one by one, keeping each result.
3. **Answer:** combine the results.

```
Goal: "Weather in Delhi, Mumbai, London → average → recommend the city closest to 25°C"

Plan:  1. Get Delhi weather   2. Get Mumbai weather   3. Get London weather
       4. Add the temperatures   5. Divide by 3   6. Recommend the closest to 25°C
Do:    32°C ✔  29°C ✔  8°C ✔  69 ✔  23 ✔  Mumbai ✔
Answer: "Mumbai: 29°C is only 4°C away from 25°C."
```

## 2. Why do we need it?

ReAct is great for short tasks. On long ones it tends to:
- **lose track**: forgets part of the goal after many tool calls,
- **wander**: does extra calls nobody asked for, or stops early,
- **hide its intent**: you can't see what it *plans* to do until it does it.

A written plan helps:

| Benefit | Why |
|---|---|
| **Transparency** | You (or a user) can read the plan, even approve it before anything runs (Topic 1) |
| **Focus** | Each executor call gets *one* small step, not the whole messy history |
| **Cheaper models for work** | A strong model plans; a cheaper model can do the simple steps |
| **Progress** | "Step 3 of 6" is easy to show (Topic 4) |
| **Debuggable** | When it fails, you see *which step* failed |

## 3. Visualize it

### The graph

```mermaid
flowchart TD
    START([start]) --> planner
    planner["<b>planner</b><br/>structured output → Plan(steps)"] --> check{more steps?}
    check -- yes --> executor["<b>executor</b><br/>small tool agent does ONE step"]
    executor --> check
    check -- no --> finalizer["<b>finalizer</b><br/>writes the answer from all results"]
    finalizer --> END([end])
    style planner fill:#e0e7ff,stroke:#4338ca
    style executor fill:#d8f3dc,stroke:#2d6a4f
    style finalizer fill:#ffe9a8,stroke:#c99a00
```

(`GET /plan-graph` returns LangGraph's own drawing of it.)

### ReAct vs plan-and-execute

```mermaid
flowchart LR
    subgraph ReAct["ReAct (graph_agent)"]
        direction TB
        r1[think] --> r2[tool] --> r3[think] --> r4[tool] --> r5[...] --> r6[answer]
    end
    subgraph PE["Plan-and-execute (plan_agent)"]
        direction TB
        p1[plan ALL steps] --> p2[do step 1] --> p3[do step 2] --> p4[...] --> p5[answer]
    end
```

## 4. How the code works

### a) The state has more than messages
```python
class PlanState(TypedDict):
    goal: str
    plan: list[str]
    results: Annotated[list[dict], operator.add]   # ← each node ADDS to this list
    answer: str
```
Until now we used `MessagesState` (just a chat history). Here we design **our own state**. `Annotated[..., operator.add]` is a *reducer*: when the executor returns `{"results": [one_new_result]}`, LangGraph appends it instead of replacing the list.

### b) Planner = structured output (Topic 3)
```python
planner_model = make_model(name).with_structured_output(Plan, method="json_schema")
plan = planner_model.invoke(PLANNER_PROMPT + goal)   # → Plan(steps=[...])
```
The prompt tells it which tools exist, so it plans steps the executor can actually do.

### c) Executor = a small ReAct agent (Topic 0) for ONE step
```python
worker = create_agent(model=make_model(name), tools=[weather, calculator])
task = f"Overall goal: ...\nResults so far: ...\nDo ONLY this step now: {step}"
```
It gets the goal, the results so far (so step 5 can use step 4's number), and one step.

### d) The loop = a conditional edge
```python
def next_step(state):
    if len(state["results"]) < len(state["plan"]):
        return "executor"     # more to do
    return "finalizer"        # all done
```
Number of results = number of finished steps, so no extra counter is needed.

## 5. Try it

```
uv run fastapi dev src/api.py
```
`POST /plan-agent`:
```json
{"goal": "I'm choosing between Delhi, Mumbai and London for a trip. Get the weather in each, work out the average temperature of the three, and recommend the city closest to 25°C."}
```
You get `plan`, `results` (one per step) and `answer`. Try `"model": "gpt-5.5"`.

## 6. Live results (same goal)

| Agent | Time | Model calls | Answer |
|---|---|---|---|
| **Plan-and-execute**, Claude | 36 s | 1 plan + 6 steps + 1 answer | Mumbai ✅ (avg 23°C) |
| **Plan-and-execute**, GPT | 26 s | same | Mumbai ✅ |
| **ReAct** (`/graph-agent`), Claude | **12 s** | 1 loop, 9 tool calls | Mumbai ✅ |

**Lesson:** for this short task, planning was **3× slower** and not more correct. Each step is a separate agent run with its own model calls. Planning pays off when tasks are **long, multi-part, or need review**, not for a 6-step weather question. Measure before you choose.

## 7. When to use / when not

✅ Use planning when:
- Tasks have **many steps** (research reports, data pipelines, multi-file code changes).
- A human should **see or approve the plan** before work starts.
- You want a **strong model to plan** and a **cheap one to execute**.
- Steps are fairly **predictable** up front.

❌ Don't use it when:
- The task is **short**: ReAct is faster and simpler (see the numbers above).
- **Each step depends on surprises** from the last one (debugging, exploring): a fixed plan goes stale. Use ReAct, or add replanning.
- **Latency matters** (live chat).

## 8. Alternatives and variations

| Pattern | Idea | Trade-off |
|---|---|---|
| **ReAct** (Topic 0) | Decide one step at a time | Simple, adaptive; can wander on long tasks |
| **Plan-and-execute** (this) | Plan once, then execute | Clear, focused; plan can't adapt |
| **+ Replanning** | After each step, a node may revise the remaining plan | Adapts to surprises; one more model call per step |
| **ReWOO** | Plan with placeholders (`#E1`, `#E2`), run all tools, answer once | Fewest model calls; no adapting |
| **LLMCompiler** | Plan as a graph; run independent steps **in parallel** | Fastest for parallel work; complex |
| **To-do list tool** | The ReAct agent keeps its own to-do list via a tool | Planning *inside* ReAct; flexible |
| **Strong model + thinking** | Let one capable model plan in its own reasoning | No extra code; less visible |

Good next improvement: **replanning**. Add a node after `executor` that either says "done, here's the answer" or returns an updated plan. That's the classic LangGraph "plan-and-execute" tutorial.

## 9. Limits of our version

- **No replanning**: if step 2 fails, the plan carries on anyway.
- **Steps run one by one**: the 3 weather lookups could run in parallel.
- **No memory/thread_id**: each request is a fresh plan.
- `MAX_PLAN_STEPS = 6` cuts longer plans (a safety limit, like `MAX_STEPS`).

## 10. Check yourself

1. What does `Annotated[list[dict], operator.add]` do, and what would break without it?
2. Why does the executor get "results so far" and not just the step?
3. Our numbers showed ReAct was faster. Describe a task where planning would win.
4. Step 2 returns "city not found". What happens in our version, and how would replanning help?

**My notes:**
