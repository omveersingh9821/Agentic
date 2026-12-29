# Topic 3 — Structured output

**Code:** `src/schemas/outputs.py` (shapes), `src/agents/structured_agent.py` (3 ways) · **Endpoints:** `POST /extract`, `POST /weather-report` · **Tests:** `tests/test_structured.py`

## 1. What is it?

Normally a model answers in **free text**: nice for people, useless for code. Structured output makes the model answer in an **exact JSON shape you define**, and you get a Python object back:

```
"Hi, I'm Priya. Order #A123 arrived broken and I was charged twice!! Money back NOW."
                                   │
                    model + SupportTicket schema
                                   ▼
SupportTicket(customer_name="Priya", order_id="A123", category="refund",
              priority="high", sentiment="negative", ...)
```

Now code can do `if ticket.priority == "high": alert_team()`.

## 2. Why do we need it?

Agents are **parts of programs**. Their output goes into databases, `if` statements, other APIs and UIs. Free text breaks that:

| Without structure | With structure |
|---|---|
| "The priority seems quite high, I'd say" | `priority="high"` |
| Parse with regex, breaks when wording changes | Field access, always the same |
| Sometimes "High", "HIGH", "urgent" | Only `"low"`, `"medium"`, `"high"` allowed |
| Missing fields go unnoticed | Validation error, or `null` you asked for |

## 3. Visualize it

### The three ways in this project

```mermaid
flowchart TD
    S[Pydantic model<br/>schemas/outputs.py] --> A & B & C
    A["1. Anthropic SDK<br/>client.messages.parse(output_format=...)"] --> CL[Claude only]
    B["2. LangChain<br/>model.with_structured_output(...)"] --> ANY[Claude, GPT, Gemini ...]
    C["3. Agent<br/>create_agent(response_format=...)"] --> T[tools first,<br/>typed answer last]
    style S fill:#e0e7ff,stroke:#4338ca
```

### How the agent version runs

```mermaid
sequenceDiagram
    actor You
    participant Agent
    participant LLM as Model
    participant Tools

    You->>Agent: "Compare Delhi, London, Bangalore"
    Agent->>LLM: goal + tools + WeatherReport schema
    LLM->>Tools: weather(Delhi), weather(London), weather(Bangalore)
    Tools-->>LLM: 32°C sunny, 8°C rainy, 24°C cloudy
    LLM-->>Agent: JSON matching WeatherReport
    Agent-->>You: WeatherReport(cities=[...], warmest_city="Delhi", summary=...)
```

## 4. How the code works

**Step 1: describe the shape** (`schemas/outputs.py`):
```python
class SupportTicket(BaseModel):
    customer_name: str | None = Field(description="The customer's name, or null if not given")
    category: Literal["delivery", "payment", "refund", "product", "other"]
    priority: Literal["low", "medium", "high"] = Field(description="high = angry customer or money lost")
```
- **Types** (`str`, `float`, `list[...]`) become the JSON schema.
- **`Literal[...]`** = only these values are allowed. That's the biggest win.
- **`str | None`** = "may be missing". Without it the model may *invent* a value to fill the field.
- **`Field(description=...)`** is sent to the model. It's a mini-prompt per field.

**Step 2: ask for that shape**, three ways (`agents/structured_agent.py`):
```python
# 1. Anthropic SDK (Claude only)
client.messages.parse(model=..., messages=[...], output_format=SupportTicket).parsed_output

# 2. LangChain (any provider)
make_model(name).with_structured_output(SupportTicket, method="json_schema").invoke(text)

# 3. Agent: tools, then typed final answer
create_agent(model, tools=[weather, calculator], response_format=WeatherReport)
    .invoke(...)["structured_response"]
```

**Step 3: FastAPI uses the same model** for the response: `@app.post("/extract", response_model=SupportTicket)`. The `/docs` page shows the exact output shape, and FastAPI validates it again.

One Pydantic class = the prompt's shape, the validation, and the API docs. Define it once.

### Under the hood: how is the shape enforced?

| Method | How | Reliability |
|---|---|---|
| **JSON schema / constrained decoding** (`method="json_schema"`, SDK `parse`) | The provider only lets the model produce tokens that fit the schema | Highest. Always valid JSON |
| **Tool calling trick** | The schema is a fake "tool"; the model "calls" it | Good, but on Claude Opus 5.5 forced tool calls aren't allowed (we got a warning, so we use `json_schema`) |
| **Prompt only** ("reply in JSON like ...") | Hope + parse | Lowest. Breaks sometimes |

## 5. Try it

```
uv run fastapi dev src/api.py
```
- `POST /extract` → `{"text": "Your app charged me twice for order 998. Fix it. - Amit, amit@x.com"}`
  Try `"method": "sdk"`, or `"model": "gpt-5.5"`.
- `POST /weather-report` → `{"goal": "Compare Delhi, London and Bangalore"}`

Live results when built: Claude, GPT and Gemini all returned the same ticket fields for the same message (`refund`, `high`, `negative`); a polite question → `delivery`, `low`, with `email: null` (not invented). The agent returned a full `WeatherReport` with `warmest_city: "Delhi"`.

## 6. When to use / when not

✅ Use when:
- Output goes to **code**: database rows, `if` decisions, another API, a UI table.
- **Extraction / classification**: tickets, invoices, resumes, intents.
- An agent's **final answer** must have a fixed shape (reports, plans, decisions).
- **Routing** in multi-agent systems: `{"next": "billing_agent"}` (Topic 7).

❌ Don't use when:
- The answer is for a **person to read**: chat replies, explanations, emails.
- The shape is unknown or open-ended. Forcing a schema makes the model squeeze or invent.
- You need creative, long writing. Put it in one `str` field at most.

## 7. Alternatives

| Option | Notes |
|---|---|
| Anthropic SDK `messages.parse` | Claude only; also `output_config` with a raw JSON schema (no Pydantic) |
| LangChain `with_structured_output` | Any provider; pick `method="json_schema"` when supported |
| `create_agent(response_format=...)` | Agent + typed answer; `ToolStrategy` / `ProviderStrategy` to choose how |
| `strict: true` on tools | Makes **tool inputs** match their schema exactly (same idea, for tool calls) |
| Libraries: Instructor, Outlines, PydanticAI | Popular alternatives built around Pydantic outputs |
| Prompt + `json.loads` | Avoid: no guarantee |

## 8. Tips for good schemas

1. **Use `Literal` for categories**, never a free `str`.
2. **Allow `None`** for anything that may be missing, and say "null if not given".
3. **Keep it flat and small.** Deep nesting = more mistakes.
4. **Name fields clearly**: `temperature_c` beats `temp`.
5. **Valid ≠ correct.** The schema guarantees the *shape*, not the *truth*. The model can still pick the wrong category. That's what evals are for (Topic 10).

## 9. Check yourself

1. Why is `priority: Literal["low", "medium", "high"]` better than `priority: str`?
2. What happens if `email` is `str` instead of `str | None` and the message has no email?
3. Which of the 3 ways would you use with Gemini? Why not the other one?
4. The JSON is valid but the category is wrong. Which part failed, and how would you catch it?

**My notes:**
