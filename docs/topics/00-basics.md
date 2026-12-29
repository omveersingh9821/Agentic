# Topic 0 — Basics: tool use + the agent loop (SDK, LangChain, LangGraph)

**Code:** `src/tools/basic.py` + `src/agents/sdk_agent.py` (by hand), `src/tools/langchain_tools.py` + `src/agents/lc_agent.py` (LangChain), `src/agents/graph_agent.py` (LangGraph) · **Endpoints:** `POST /agent`, `POST /lc-agent`, `POST /graph-agent`, `GET /graph` · **Tests:** `tests/test_tools.py`, `test_langchain_tools.py`, `test_graph_agent.py`

Theory background: `NOTES.md` → Module 3 (tool use) and Module 4 (the agent loop ⭐).

## 1. What is it?

A plain model call is **text in → text out**. The model can't check today's weather, look in your database, or do reliable math. It can only *write*.

An **agent** is a model that can **use tools** and keeps going **in a loop** until the job is done:

```
goal → model → "I need get_weather(Delhi)" → OUR code runs it → result back to model
             → "I need get_weather(Mumbai)" → run it → result back
             → "I need calculate(subtract, 32, 29)" → run it → result back
             → "Delhi is 3°C warmer…"  ← no more tools: final answer
```

Two ideas make every agent in this project:
1. **Tool use**: the model can *ask* for a tool, with arguments. **The model never runs code.** It only asks; our code runs the function and sends the result back.
2. **The agent loop**: repeat *ask model → run tools → send results* until the model stops asking.

## 2. Why do we need it?

| Plain model call | Agent with tools |
|---|---|
| Guesses the weather (or refuses) | Calls `get_weather` and gets the real value |
| Does math "in its head" (sometimes wrong) | Calls `calculate`: always right |
| One step only | Many steps, each based on the last result |
| Can't act | Can search, read, write, send (with care: Topic 1) |
| Fails silently on missing data | Gets an error back and adapts ("Atlantis isn't covered…") |

Every later topic (memory, RAG, planning, multi-agent, MCP…) is built **on top of this loop**.

## 3. Visualize it

### The agent loop

```mermaid
flowchart TD
    G([goal]) --> M["model<br/>(conversation + tool list)"]
    M --> Q{stop_reason<br/>== tool_use?}
    Q -- "yes" --> T["OUR code runs each tool<br/>run_tool(name, input)"]
    T --> R["add tool results<br/>to the conversation"]
    R --> L{step limit<br/>reached?}
    L -- "no" --> M
    L -- "yes" --> S([stop safely])
    Q -- "no" --> A([final answer])
    style M fill:#e0e7ff,stroke:#4338ca
    style T fill:#d8f3dc,stroke:#2d6a4f
```

### One tool round trip (what is actually sent)

```mermaid
sequenceDiagram
    participant C as Our code
    participant M as Model
    participant F as get_weather()

    C->>M: messages=[user: "Weather in Delhi?"], tools=[get_weather, calculate]
    M-->>C: stop_reason="tool_use", content=[tool_use(id="t1", name="get_weather", input={"city":"Delhi"})]
    C->>F: get_weather("Delhi")
    F-->>C: "Weather in Delhi: 32°C, sunny"
    C->>M: + assistant: [tool_use t1], + user: [tool_result(tool_use_id="t1", content="32°C, sunny")]
    M-->>C: stop_reason="end_turn", text="It's 32°C and sunny in Delhi."
```
The `tool_use_id` links each result to the request it answers. That's why the line in `sdk_agent.py` is marked *Important*.

### Same agent, three ways

```mermaid
flowchart LR
    subgraph A["1. By hand · sdk_agent.py"]
        a1["for step in range(MAX_STEPS):<br/>create → run tools → append"]
    end
    subgraph B["2. LangChain · lc_agent.py"]
        b1["create_agent(model, tools)<br/>loop written for you"]
    end
    subgraph C["3. LangGraph · graph_agent.py"]
        c1["START → model ⇄ tools → END<br/>loop drawn as a graph"]
    end
    A -- "less code" --> B -- "more control" --> C
```

## 4. How the code works

### Step 1: Tools — the agent's hands (`tools/basic.py`)

A tool = **a description for the model** + **a normal Python function for us**:
```python
TOOLS = [{
    "name": "get_weather",
    "description": "Get the current weather for a city.",   # the model reads this to decide
    "input_schema": {"type": "object",
                     "properties": {"city": {"type": "string"}},
                     "required": ["city"]},
}, ...]

def get_weather(city): ...        # our code; raises ValueError for unknown cities
def calculate(operation, a, b): ...
def run_tool(name, tool_input):   # picks the right function by name
```
Good tool descriptions matter as much as good prompts: say **what** it does and **when** to use it.

### Step 2: The loop by hand (`agents/sdk_agent.py`)
```python
messages = [{"role": "user", "content": goal}]
for _ in range(MAX_STEPS):                                   # safety limit
    response = client.messages.create(model=..., system=SYSTEM_PROMPT,
                                      tools=TOOLS, messages=messages)
    messages.append({"role": "assistant", "content": response.content})   # keep full reply

    if response.stop_reason != "tool_use":                   # no tool requested → done
        return {"answer": get_text(response), "steps": steps}

    tool_results = []
    for block in response.content:
        if block.type == "tool_use":
            try:
                result, is_error = run_tool(block.name, block.input), False
            except Exception as error:
                result, is_error = f"Error: {error}", True   # tell the model, don't crash
            tool_results.append({"type": "tool_result", "tool_use_id": block.id,
                                 "content": result, "is_error": is_error})
    messages.append({"role": "user", "content": tool_results})  # all results in ONE message
```
Five rules this code follows (every agent needs them):
1. **Keep the full assistant reply** in the history (tool requests included).
2. **Answer every tool request** with a `tool_result` carrying the same `tool_use_id`.
3. **Send all results of one turn together**, in one user message.
4. **Errors go back to the model** (`is_error: True`), so it can retry or explain.
5. **`MAX_STEPS`**: a confused agent must never loop forever.

### Step 3: The same agent with LangChain (`tools/langchain_tools.py`, `agents/lc_agent.py`)
```python
@tool
def weather(city: str) -> str:
    """Get the current weather for a city."""        # docstring → description
    ...                                              # type hints → input schema

agent = create_agent(model=make_model(model_name), tools=[weather, calculator],
                     system_prompt=SYSTEM_PROMPT, middleware=[ModelFallbackMiddleware(...)])
result = agent.invoke({"messages": [...]}, config={"recursion_limit": MAX_STEPS * 2 + 1})
```
- `@tool` replaces the hand-written JSON schema.
- `create_agent` replaces the whole `for` loop.
- `make_model(name)` works for **any provider** through the LiteLLM proxy (Claude, GPT, Gemini…), and `ModelFallbackMiddleware` switches to a backup model if the main one fails.
- `recursion_limit` plays the role of `MAX_STEPS`.

### Step 4: The same agent as a LangGraph graph (`agents/graph_agent.py`)
```python
graph = StateGraph(MessagesState)                     # state = the message list
graph.add_node("model", call_model)                   # node: ask the model
graph.add_node("tools", run_tools)                    # node: run requested tools
graph.add_edge(START, "model")
graph.add_conditional_edges("model", needs_tool, ["tools", END])   # tool needed?
graph.add_edge("tools", "model")                      # always back to the model
graph.compile(checkpointer=memory)                    # memory per thread_id (Topic 2)
```
It's the **exact same loop**, but now you can **see** it (`GET /graph`), add steps to it (approval in Topic 1, planning in Topic 5), and save its state (Topic 2). `create_agent` from LangChain is itself a prebuilt LangGraph graph.

## 5. Try it

```
uv run fastapi dev src/api.py
```
In http://127.0.0.1:8000/docs:
- `POST /agent` → `{"goal": "What is the weather in Delhi and Mumbai? What's the temperature difference times 3?"}` — look at `steps`.
- `POST /agent` → `{"goal": "Weather in Atlantis?"}` — a tool error the agent handles.
- `POST /lc-agent` → same goal with `"model": "gpt-5.5"` or `"gemini/gemini-3.1-flash-lite-preview"`.
- `POST /graph-agent` → `{"goal": "Weather in Delhi?"}`, then again with the returned `thread_id`: `{"goal": "And London? What's the difference?", "thread_id": "..."}`.
- `GET /graph` → paste the Mermaid text into https://mermaid.live.

## 6. Live results when built

| Agent | Goal | Result |
|---|---|---|
| `/agent` (by hand, Claude) | Delhi vs Mumbai, difference × 3 | 4 tool calls on its own: weather ×2, subtract(32, 29), multiply(3, 3) → **9** ✅ |
| `/agent` | Weather in Atlantis? | Tool error → "I only have data for Delhi, Mumbai, Bangalore and London" ✅ |
| `/lc-agent` | Same goal on **Claude, GPT and Gemini** | All three: same 4 tool calls → **9** ✅ |
| `/lc-agent` | Main model `claude-does-not-exist` | Fell back automatically, `answered_by: gpt-5.5` ✅ |
| `/graph-agent` | Turn 1 "Delhi?", turn 2 "And London? difference?" (same thread) | Remembered Delhi → "Delhi is 24°C warmer" ✅ |

## 7. Which one to use?

| | By hand (SDK) | LangChain `create_agent` | LangGraph graph |
|---|---|---|---|
| Code | ~40 lines | ~5 lines | ~30 lines |
| Providers | Claude only | Any (one string) | Any |
| Control | Full | Less (middleware hooks) | Full, visible |
| Custom steps (approval, planning) | Write it yourself | Middleware | Add nodes and edges |
| Memory / pause / resume | Write it yourself | Via checkpointer | Built in (checkpointer) |
| Best for | **Learning**, tiny agents, no dependencies | Standard tool agents, quickly | Agents with **custom flows** (Topics 1, 5, 7) |

Advice: write the loop **by hand once** (you did), so frameworks are never magic. Then use the simplest option that does the job.

## 8. When to use an agent / when not

✅ Use an agent when:
- The steps **aren't known in advance** (the model decides which tools, in which order).
- The task needs **live data or actions** (APIs, databases, search).
- It may need to **recover** from errors or missing data.

❌ Don't use one when:
- **One model call** is enough (summarize, classify, extract → Topic 3).
- The steps are **always the same**: write a normal program (a "workflow") that calls the model at fixed points. Cheaper, faster, easier to test.
- Mistakes are costly and can't be caught (add approval first: Topic 1).

## 9. Alternatives

| Option | Notes |
|---|---|
| Manual loop (ours) | Full control, no dependencies |
| Anthropic SDK **Tool Runner** | The SDK runs the loop for tools you define (`client.beta.messages.tool_runner`) |
| **Claude Agent SDK** | Claude Code as a library: built-in file, shell and web tools |
| LangChain / LangGraph (ours) | Multi-provider, graphs, memory, huge ecosystem |
| OpenAI Agents SDK, PydanticAI, CrewAI, AutoGen | Other frameworks with the same core loop |
| Managed / hosted agents | The provider runs the loop and the tools' sandbox for you |

Underneath, **all of them run this same loop**.

## 10. Common mistakes

1. Forgetting to append the **assistant's tool request** before the tool results → API error.
2. A `tool_result` **without the matching `tool_use_id`**.
3. Letting a tool **exception crash** the request instead of returning it as an error.
4. **No step limit** → an expensive infinite loop.
5. **Vague tool descriptions** → the model picks the wrong tool, or none.
6. Too many tools in one agent → worse choices (see multi-agent, Topic 7).

## 11. Check yourself

1. Who actually runs the tool code: the model or your program?
2. What does `stop_reason == "tool_use"` mean, and what happens when it's something else?
3. Why does each `tool_result` need a `tool_use_id`?
4. Why do we return tool errors to the model instead of raising them?
5. LangChain's `create_agent` and our `graph_agent.py`: what's the same underneath?

**My notes:**
