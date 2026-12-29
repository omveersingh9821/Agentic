# Topic 4 — Streaming

**Code:** `src/agents/stream_agent.py`, SSE endpoints in `src/api.py`, demo page `src/static/stream.html` · **Endpoints:** `POST /stream/ask`, `POST /stream/agent`, `GET /stream-demo` · **Tests:** `tests/test_streaming.py`

## 1. What is it?

A model writes its answer **one token at a time** (a token ≈ ¾ of a word). Without streaming we wait for the last token, then send everything. With streaming we **forward each piece the moment it exists**.

```
without:  [............ 8 s of nothing ............] "Delhi is warmer, at 32°C..."
with:     🔧 weather(Delhi) … ✅ 32°C … 🔧 weather(London) … "Delhi" " is" " warmer" …
```

The total time is the same. What changes is **how long the user stares at a blank screen**.

## 2. Why do we need it?

- **Feels fast.** First words in ~1 s instead of 8–30 s. That's why every chat app streams.
- **Agents are slow.** An agent may call 5 tools before answering. Showing "🔧 searching… ✅ found 3 results…" tells the user it's working, not stuck.
- **Avoids timeouts.** Long answers can exceed HTTP / proxy timeouts if nothing is sent for a long time. A stream keeps the connection alive (the Anthropic docs recommend streaming for long outputs for this reason).
- **Can stop early.** The user (or your code) can cancel when the answer goes the wrong way, which saves tokens.

## 3. Visualize it

### Who sends what

```mermaid
sequenceDiagram
    participant B as Browser (/stream-demo)
    participant API as FastAPI
    participant G as LangGraph agent
    participant M as Model

    B->>API: POST /stream/agent {"goal": "Weather in Delhi and London?"}
    API->>G: graph.stream(..., stream_mode=["messages","updates"])
    G->>M: what next?
    M-->>G: tool calls
    G-->>API: update: tool_call weather(Delhi), weather(London)
    API-->>B: data: {"type":"tool_call",...}
    G-->>API: update: tool results
    API-->>B: data: {"type":"tool_result",...}
    G->>M: what next?
    loop every token
        M-->>G: "Delhi" / " is" / " warmer"
        G-->>API: message chunk
        API-->>B: data: {"type":"token","text":" is"}
    end
    API-->>B: data: {"type":"done","thread_id":"..."}
```

### Four layers, each passing pieces along

```mermaid
flowchart TD
    L1["<b>1. AI Model (LLM)</b><br/>Generates tokens and tool calls"]
    L2["<b>2. Python Generator</b><br/>Receives chunks using yield"]
    L3["<b>3. HTTP SSE</b><br/>Sends events to the frontend"]
    L4["<b>4. Frontend</b><br/>Displays text and agent progress live"]
    L1 --> L2 --> L3 --> L4
    style L1 fill:#0b0f1a,stroke:#0b0f1a,color:#f2f2f2
    style L2 fill:#0a1510,stroke:#0a1510,color:#f2f2f2
    style L3 fill:#19130a,stroke:#19130a,color:#f2f2f2
    style L4 fill:#0d0d1a,stroke:#0d0d1a,color:#f2f2f2
```

The same flow, with the code at each step:

```mermaid
flowchart LR
    M[Model<br/>tokens] -->|SDK text_stream /<br/>LangGraph stream| P[Python generator<br/>yield events]
    P -->|to_sse: 'data: json'| H[HTTP stream<br/>text/event-stream]
    H -->|fetch + reader| U[Browser<br/>text grows live]
```

## 4. How the code works

### a) Python generators: `yield` instead of `return`
```python
def stream_answer(question):
    with client.messages.stream(model=..., messages=[...]) as stream:
        for text in stream.text_stream:          # each piece as it arrives
            yield {"type": "token", "text": text}  # hand it on immediately
    yield {"type": "done"}
```
A function with `yield` returns pieces one by one, so the caller can use the first piece before the last exists. That's the whole trick at every layer.

### b) Streaming an agent: `graph.stream(stream_mode=[...])`
```python
for mode, data in graph.stream(input, config, stream_mode=["messages", "updates"]):
    if mode == "messages":   # tiny pieces of the model's reply
        chunk, info = data
        if info["langgraph_node"] == "model" and chunk.text:
            yield {"type": "token", "text": chunk.text}
    elif mode == "updates":  # a node finished: its output (tool calls, tool results)
        ...
```

| `stream_mode` | You get | Use for |
|---|---|---|
| `"messages"` | Tokens as the model writes them | Live answer text |
| `"updates"` | What each node returned | Steps: tool calls, tool results |
| `"values"` | The whole state after each step | Debugging |
| `"custom"` | Anything you send from inside a node | Progress bars, "50% done" |

We use the same `build_graph()` as `/graph-agent`, so streaming also has **memory** (send the `thread_id` back to continue).

### c) Over HTTP: Server-Sent Events (SSE)
```python
def to_sse(events):
    for event in events:
        yield f"data: {json.dumps(event)}\n\n"   # SSE = "data: ..." + blank line

return StreamingResponse(to_sse(events), media_type="text/event-stream")
```
SSE is just a text format: each event is a `data:` line followed by an empty line. FastAPI's `StreamingResponse` sends each piece as the generator yields it.

### d) In the browser (`static/stream.html`)
`fetch()` + `response.body.getReader()` reads the body piece by piece, splits on the blank line, `JSON.parse`s each event, and appends tokens to the page.

## 5. Try it

```
uv run fastapi dev src/api.py
```
- **Browser:** open http://127.0.0.1:8000/stream-demo and click **Ask**. Watch 🔧 tool calls, ✅ results, then the answer growing.
- **Terminal** (`-N` = don't buffer):
  ```
  curl -N -X POST localhost:8000/stream/ask -H 'content-type: application/json' -d '{"question":"Write 3 short lines about rain."}'
  ```
- `/docs` works too, but Swagger shows the result only at the end. Use the demo page or curl to *see* the streaming.

Live results when built: `/stream/ask` sent its first piece after ~1.4 s, then a new piece every ~20–30 ms. `/stream/agent` streamed tool calls and results on Claude and GPT, then the answer tokens.

## 6. When to use / when not

✅ Use when:
- A **person is waiting**: chat UIs, assistants, anything interactive.
- **Agents with several steps**: show progress, not a spinner.
- **Long outputs** (reports, code): avoids timeouts.

❌ Don't use when:
- **Code consumes the result** (structured output, Topic 3): you need the complete JSON anyway. Waiting for it is simpler.
- **Background / batch jobs**: nobody is watching.
- You must **check the answer before showing it** (guardrails, Topic 11). Streaming shows text before you could check it. Then buffer, check, and send.

## 7. Alternatives

| Option | Notes |
|---|---|
| **SSE** (ours) | One-way server → browser, plain HTTP, simple. The standard for LLM streaming (Anthropic and OpenAI APIs use it themselves) |
| WebSockets | Two-way (user can send while receiving). Needed for voice, live collaboration. More complex |
| Polling | Client asks "done yet?" every second. Simple but laggy and wasteful |
| Background job + webhook | For very long tasks (minutes): return a job id, notify when finished |
| `astream` / async | Same idea with `async for`. Better when serving many users at once |

## 8. Things to know

- **Tokens arrive unevenly.** Through our proxy, Claude sends bigger pieces than GPT. Never assume one event = one word.
- **Errors mid-stream.** The HTTP status (200) is already sent when an error happens halfway. Send an `{"type": "error"}` event instead. A good improvement to add.
- **Thinking models** may "think" first: a pause before the first visible token is normal.
- **Proxies can buffer.** Some servers (e.g. nginx) collect the stream and send it at once. They need buffering turned off for SSE.

## 9. Check yourself

1. Streaming doesn't make the model faster. So what does it improve?
2. What's the difference between `stream_mode="messages"` and `"updates"`?
3. Why is SSE a better fit than WebSockets for a chat answer?
4. Topic 3 returns a `SupportTicket`. Should `/extract` stream? Why or why not?

**My notes:**
