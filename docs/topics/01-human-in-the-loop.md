# Topic 1 — Human-in-the-loop (HITL)

**Code:** `src/agents/hitl_agent.py` · **Endpoints:** `POST /hitl-agent`, `POST /hitl-agent/resume` · **Tests:** `tests/test_hitl_agent.py`

## 1. What is it?

The agent works on its own, but **before a risky action it pauses and asks a human**. The human says *approve* or *reject*, and the agent continues.

Think of a junior employee: they can look things up freely, but must ask the manager before sending an email to a customer or spending money.

## 2. Why do we need it?

Agents make mistakes: they misread the goal, get tricked by text in a web page (prompt injection), or pick the wrong recipient. For **reading** that's fine — a wrong answer can be fixed. For **actions** it's not:

| Action | Can it be undone? | Needs approval? |
|---|---|---|
| Get weather, search, calculate | Nothing to undo | ❌ |
| Send email / message | No | ✅ |
| Pay, refund, place order | Hard | ✅ |
| Delete data, deploy code | Hard | ✅ |

The rule: **approval for actions that are irreversible, expensive, or visible to other people.**

## 3. Visualize it

### The graph (what `GET /graph` would draw for this agent)

```mermaid
flowchart TD
    START([start]) --> model
    model -- "no tool needed" --> END([end])
    model -- "safe tool<br/>(weather, calculator)" --> tools
    model -- "risky tool<br/>(send_email)" --> approval
    approval -- "approve" --> tools
    approval -- "reject<br/>(model is told 'rejected')" --> model
    tools --> model
    style approval fill:#ffe9a8,stroke:#c99a00
```

### What happens over time (two HTTP requests, one conversation)

```mermaid
sequenceDiagram
    actor You
    participant API as FastAPI
    participant Graph as LangGraph
    participant Mem as Checkpointer (memory)
    participant LLM as Model

    You->>API: POST /hitl-agent {"goal": "Email bob the Delhi weather"}
    API->>Graph: invoke(goal)
    Graph->>LLM: what next?
    LLM-->>Graph: call weather("Delhi")
    Graph->>Graph: tools node runs weather (safe)
    Graph->>LLM: what next?
    LLM-->>Graph: call send_email(...)
    Graph->>Graph: approval node → interrupt() ⏸
    Graph->>Mem: save the whole state
    API-->>You: {"status": "waiting_for_approval", "thread_id": "...", "pending": {...}}

    Note over You: You read the email draft.<br/>Minutes or days can pass.

    You->>API: POST /hitl-agent/resume {"thread_id": "...", "decision": "approve"}
    API->>Graph: invoke(Command(resume="approve"))
    Graph->>Mem: load the saved state
    Graph->>Graph: interrupt() returns "approve" → tools runs send_email
    Graph->>LLM: what next?
    LLM-->>Graph: final answer
    API-->>You: {"status": "done", "answer": "I emailed Bob..."}
```

## 4. How the code works

Only **three new ideas** compared with `graph_agent.py`:

**a) A list of risky tools** (`tools/langchain_tools.py`)
```python
RISKY_TOOLS = {"send_email"}
```

**b) A new edge rule** — three ways out of the model instead of two:
```python
def next_step(state):
    calls = state["messages"][-1].tool_calls
    if not calls:                                   return END
    if any(c["name"] in RISKY_TOOLS for c in calls): return "approval"
    return "tools"
```

**c) The approval node** — `interrupt()` pauses, `Command` picks the next node:
```python
def approval(state) -> Command[Literal["tools", "model"]]:
    decision = interrupt({"question": "Allow these actions?", "actions": risky})  # ⏸ stops here
    if decision == "approve":
        return Command(goto="tools")
    return Command(goto="model", update={"messages": rejected})  # tell the model "no"
```

Key facts:
- `interrupt(data)` **stops the graph** and hands `data` to the caller (it appears in the result under `__interrupt__`).
- `graph.invoke(Command(resume="approve"), config)` **continues** it. The node runs again from the top, and this time `interrupt()` returns `"approve"`.
- This only works with a **checkpointer** + **thread_id**: that's where the paused state is stored between the two requests.
- On reject we still send a `ToolMessage` for every tool call. The API requires each tool call to get a result; "rejected by the user" is that result, and the model explains it to you.

⚠️ Because the node **re-runs from the top** on resume, never put side effects (sending, saving) *before* `interrupt()` in the same node. That's why approval and tools are separate nodes.

## 5. Try it

```
uv run fastapi dev src/api.py
```
In http://127.0.0.1:8000/docs:
1. `POST /hitl-agent` → `{"goal": "Email bob@example.com today's Delhi weather"}` → you get `waiting_for_approval`, the draft email, and a `thread_id`.
2. `POST /hitl-agent/resume` → `{"thread_id": "<paste>", "decision": "approve"}` (or `"reject"`).
3. `POST /hitl-agent` → `{"goal": "What is 6 times 7?"}` → answers directly, no pause (no risky tool).

Live results when this was built: approve → "I emailed bob@example.com..."; reject on "email my boss I quit" → "I didn't send it..."; math → "42" with no pause.

## 6. When to use / when not

✅ Use when:
- The agent can take **irreversible or costly** actions (email, payments, deletes, deploys).
- You're **new to trusting** an agent: start with approval on everything, remove it per tool as confidence grows.
- Rules or regulation require a human sign-off.

❌ Don't use when:
- The agent only **reads** (search, Q&A): approvals just slow people down.
- Nobody is there to answer (batch jobs at night) — use strict limits instead.
- Approvals happen so often that people click "approve" without reading ("approval fatigue"). Then it's theatre, not safety.

## 7. Alternatives and variations

| Approach | How | Good for |
|---|---|---|
| **Approve / reject** (this topic) | `interrupt()` before risky tools | Simple yes/no decisions |
| **Edit before approve** | Resume with changed args, e.g. `{"action": "edit", "args": {...}}` | Fixing a draft email instead of rejecting it |
| **Review the final answer** | Interrupt after the model, before replying | Customer-facing replies |
| **Rules instead of humans** | Allow-lists, limits ("max ₹500 refund"), dry-run mode | High volume, clear rules |
| **LangChain middleware** | `HumanInTheLoopMiddleware` in `create_agent` | Same idea without drawing your own graph |
| **Plain SDK** | Stop your own loop, save `messages` to a DB, continue later | When you don't use LangGraph |

In real products these are combined: rules block the obviously bad, humans approve the risky-but-normal, and everything is logged.

## 8. Limits of our version (fix in later topics)

- State lives in RAM (`InMemorySaver`): restart the server and paused conversations are lost → **Topic 2: persistent memory**.
- Anyone with the `thread_id` can approve → needs auth (**Topic 12: deployment**).
- `send_email` is fake.

## 9. Check yourself

1. Why must `approval` and `tools` be separate nodes?
2. What would break if we compiled the graph **without** a checkpointer?
3. On reject, why do we still add a `ToolMessage` for each tool call?
4. Name one tool in a real app you'd mark risky and one you wouldn't.

**My notes:**
