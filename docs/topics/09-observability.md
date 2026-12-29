# Topic 9 — Observability (tracing, timing, tokens, cost)

**Code:** `src/observability/backends.py` (switchable providers), `tracer.py` (our recorder), `store.py` (saves), `pricing.py` (costs), page `src/static/traces.html` · **Endpoints:** `GET /traces`, `GET /traces/{id}`, `GET /traces-ui` (+ a `trace` summary in the replies of `/lc-agent`, `/graph-agent`, `/plan-agent`, `/team`, `/rag/ask`) · **Tests:** `tests/test_observability.py`

## 1. What is it?

An agent is a **black box** by default: a question goes in, an answer comes out. You can't see the 9 model calls, the 4 tool calls, the failed tool call it quietly retried, or the 6-second step that made it slow.

**Observability** = recording every step so you can answer:
- **What happened?** Which model and tool calls, in what order, with what inputs and outputs.
- **How long?** Which step is slow.
- **How much?** Tokens and dollars per step and per run.
- **What went wrong?** Errors, retries, bad tool inputs.

Each run's recording is a **trace**. Each step inside it is a **span** (we call them *events*).

## 2. Why do we need it?

| Without it | With it |
|---|---|
| "The agent is slow" | "Step 5 (a 638-token model reply) takes 6.6 s of the 29 s" |
| "The bill went up" | "The team endpoint costs $0.07 per question, 9 model calls each" |
| "It gave a wrong answer" | "search_docs returned loyalty.md for a pet question, so the problem is retrieval, not the model" |
| "It works on my machine" | Every production run is saved and can be replayed |

You can't improve what you can't see. Observability comes **before** evals (Topic 10) and optimisation.

## 3. Visualize it

### How the tracer plugs in

```mermaid
flowchart LR
    API["api.py<br/>traced(...)"] -- "creates" --> T[Tracer]
    API -- "run(callbacks=[tracer])" --> A[agent / graph]
    A -- "on_chat_model_start / on_llm_end" --> T
    A -- "on_tool_start / on_tool_end / on_tool_error" --> T
    T -- "finish(): totals" --> DB[(data/traces.sqlite)]
    DB --> E["GET /traces<br/>GET /traces/{id}"] --> UI["/traces-ui<br/>timeline page"]
    style T fill:#e0e7ff,stroke:#4338ca
    style DB fill:#d8f3dc,stroke:#2d6a4f
```

### A real trace (the team from Topic 7)

```
trace 94b11a34  team  "London with my 7 kg dog…"     29.4 s · 9 model calls · 4 tool calls · $0.071
  @    0.5 s  🧠 claude-opus-5-5   2.2 s   in 574 / out 127   $0.0048   ← supervisor decides
  @    2.7 s  🧠 claude-opus-5-5   1.9 s   in 678 / out 115   $0.0050   ← policy_expert plans searches
  @    4.6 s  🔧 search_docs       2.5 s   "pet policy dog cabin…" → baggage.md      ┐ ran in
  @    4.6 s  🔧 search_docs       2.6 s   "pet fee Saver fare"    → loyalty.md      ┘ parallel
  @    7.2 s  🧠 claude-opus-5-5   6.6 s   in 1843 / out 638  $0.0201   ← slowest + priciest step
  ...
  @   16.5 s  🔧 weather           0 ms    "London, UK" → Error: No weather data      ← a hidden failure!
  @   18.0 s  🔧 weather           1 ms    "london" → 8°C, rainy                      ← agent retried
  @   23.2 s  🧠 claude-opus-5-5   6.2 s   in 910 / out 539   $0.0144   ← writer
```

Things this trace showed that the answer alone never would:
1. **The weather tool failed** on "London, UK" and the agent silently retried. Fix idea: make the tool accept "City, Country".
2. **Retrieval takes 2.5 s** (embedding call + Qdrant), much slower than the weather tool.
3. **Output tokens drive cost and time**: the two long replies (638 and 539 tokens) are ~50% of cost and ~40% of time.
4. One search returned **loyalty.md** for a pet-fee question: a retrieval-quality signal.

`/traces-ui` draws this as a timeline: one bar per step, purple = model, green = tool, red = error.

## 4. How the code works

### a) Callbacks: LangChain tells us about every step
```python
class Tracer(BaseCallbackHandler):
    def on_chat_model_start(self, serialized, messages, *, run_id, metadata=None, **kw): ...
    def on_llm_end(self, response, *, run_id, **kw):      # tokens from usage_metadata
    def on_tool_start(self, serialized, input_str, *, run_id, **kw): ...
    def on_tool_end(self, output, *, run_id, **kw): ...
    def on_tool_error / on_llm_error(...)                  # failures are recorded too
```
Each step has a `run_id`. We note the start time in `_start(run_id)`, and on the matching end we compute the duration.

### b) Pass it once, it reaches every nested step
```python
agent.invoke(input, config={"callbacks": [tracer]})
```
LangChain passes the callbacks down automatically: into graph nodes, into the specialists' own agents, into tools. We added one optional `callbacks` argument to each `run_...` function; nothing else in the agents changed.

### c) One helper in the API
```python
def traced(name, user_input, run):
    tracer = Tracer(name, user_input)
    try:
        result = run([tracer])
    except Exception as error:
        tracer.finish(error=str(error))   # failed runs are traced too
        raise
    return {**result, "trace": summary_of(tracer.finish())}
```

### d) Cost (`pricing.py`)
```python
PRICES = {"claude-opus-5-5": (4.00, 20.00), ...}   # $ per 1M tokens (input, output)
cost = (tokens_in * 4.00 + tokens_out * 20.00) / 1_000_000
```
Models without a known price (GPT, Gemini here) show **`cost: null`**, never a guess. Add their prices to the table if you need them. Your company's proxy may bill differently, so treat these as estimates.

### e) Storage (`store.py`)
One SQLite row per run: summary columns (time, calls, tokens, cost, error) + the timeline as JSON. `data/` is git-ignored; tests use `:memory:`.

### f) Switchable providers: change `.env`, not code (`backends.py`)

One setting decides where traces go:
```
AGENTIC_TRACING=local,langfuse     # today: our tracer + Langfuse cloud
AGENTIC_TRACING=langsmith          # tomorrow: only LangSmith. No code change.
AGENTIC_TRACING=                   # tracing off
```

```mermaid
flowchart LR
    ENV[".env<br/>AGENTIC_TRACING=local,langfuse"] --> TS[TraceSession]
    TS --> L[LocalBackend<br/>SQLite + /traces-ui]
    TS --> F[LangfuseBackend<br/>Langfuse cloud]
    TS -. "not listed = off" .-> S[LangSmithBackend]
    L & F --> CB["callbacks=[...]<br/>passed to the agent"]
    style ENV fill:#ffe9a8,stroke:#c99a00
```

Every backend has the same two methods, so the agents never know which providers are on:
```python
class LangfuseBackend:
    def start(self, name, user_input):   # → a LangChain callback handler
        ...
        return CallbackHandler()
    def end(self, output=None, error=None):
        ...

BACKENDS = {"local": LocalBackend, "langfuse": LangfuseBackend, "langsmith": LangSmithBackend}
```
This is the **adapter pattern**: one common shape, many implementations. Adding a new provider = one small class + one line in `BACKENDS`.

Safety rules built in:
- **Tracing never breaks the agent.** If a provider is down or misconfigured, it's skipped with a warning and the request still works (tested in `tests/test_tracing_backends.py`).
- **Unknown names** in `AGENTIC_TRACING` are skipped with a warning.
- **Tests** force `AGENTIC_TRACING=local`, so they never send data to the cloud.
- **Shutdown flush**: Langfuse sends traces in the background; FastAPI's `lifespan` flushes any left when the server stops.

**Each provider's credentials** (all in `.env`, never in git):

| Backend | Needs |
|---|---|
| `local` | nothing |
| `langfuse` | `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL` |
| `langsmith` | `LANGSMITH_API_KEY` (optional `LANGSMITH_PROJECT`) |

One detail we fixed: the Anthropic SDK also reports every API call through OpenTelemetry, so Langfuse showed **each model call twice** (`ChatAnthropic` and `anthropic.messages.create`). `get_langfuse()` filters out the SDK's copy.

## 5. Try it

```
uv run fastapi dev src/api.py
```
1. Call any of `/team`, `/plan-agent`, `/rag/ask`, `/lc-agent`, `/graph-agent`. The reply now ends with `"trace": {"trace_id": ..., "total_ms": ..., "cost_usd": ...}`.
2. `GET /traces` → recent runs. `GET /traces/<id>` → the full timeline.
3. Open **http://127.0.0.1:8000/traces-ui**, click a run, hover a bar to see its details.
4. Open your **Langfuse** project → Tracing. The same run appears by name (`team`, `rag-agent`, …) with every model and tool step nested inside.

## 6. Live results when built

| Run | Time | Model calls | Tool calls | Tokens (in/out) | Cost |
|---|---|---|---|---|---|
| `/team` dog + London (Claude) | 29.4 s | 9 | 4 | 8,490 / 1,840 | $0.071 |
| `/rag/ask` classic, Gold tier (Claude) | 4.5 s | 1 | 0 | 561 / 168 | $0.0056 |
| `/lc-agent` Delhi weather (GPT) | 4.2 s | 2 | 1 | 322 / 32 | unknown |

**Compare:** the team answer cost **~13×** the single classic-RAG call. That's the hidden price of multi-agent (Topic 7), now visible.

## 7. When to use / when not

✅ Always, from the first day an agent has real users. Especially:
- **Debugging** wrong answers (was it retrieval, a tool, or the model?).
- **Cost control** and budgets per user/feature.
- **Latency work**: find the slow step before optimising.
- Collecting **real examples** for evals (Topic 10).

⚠️ Be careful with:
- **Privacy**: traces contain user questions and tool outputs (possibly personal data). Limit who can see them, delete old ones, mask sensitive fields.
- **Volume**: storing every token of every run gets big. In production, sample, or keep full detail only for errors.
- Our `/traces` endpoints have **no login**. Fine locally, never in production (Topic 12).

## 8. Alternatives (production tools)

| Tool | What | How to switch on |
|---|---|---|
| **Our tracer** | ~150 lines, local SQLite, learn how it works | Already on |
| **LangSmith** | LangChain's hosted tracing: timelines, datasets, evals | `AGENTIC_TRACING=langsmith` + `LANGSMITH_API_KEY` (backend included, not yet tested here: no key) |
| **Langfuse** | Open source, self-host or cloud; traces, costs, prompt management | **On in this project**: `AGENTIC_TRACING=local,langfuse` + the 3 `LANGFUSE_*` keys |
| **OpenTelemetry (OTel)** | The industry standard for tracing any software | Export spans to Grafana, Datadog, Honeycomb, Jaeger… (the Anthropic SDK and LangChain have OTel integrations) |
| **LiteLLM proxy logs** | Your company proxy already logs every model call with cost | Ask the admins: cost per key/team is already there |
| Plain logs | `logging` lines per step (our tracer also logs to `agentic.trace`) | Fine to start; hard to search later |

The callback idea is the same in all of them: something listens to every step. Learn it once, and any tool makes sense.

## 9. What to watch in production

1. **Cost per request** and per user (alert on spikes).
2. **Latency**: p50 and p95 per endpoint, time to first token (Topic 4).
3. **Error rate**: model errors, tool errors, step-limit hits.
4. **Tool usage**: which tools, how often, how often they fail.
5. **Quality signals**: thumbs up/down, "I don't know" rate, eval scores (Topic 10).

## 10. Check yourself

1. What's the difference between a trace and a span?
2. We pass the tracer only to the top-level `invoke`. How do the specialists' inner model calls get recorded?
3. Why is GPT's cost `null` instead of an estimate?
4. Our team trace showed a failed weather call that the user never saw. Why is that worth knowing?
5. Name two privacy risks of storing traces, and one way to reduce each.

**My notes:**
