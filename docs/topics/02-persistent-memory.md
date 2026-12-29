# Topic 2 — Persistent memory

**Code:** `src/core/memory.py` · **Endpoints:** `GET /threads`, `GET /threads/{id}`, `DELETE /threads/{id}` · **Tests:** `tests/test_memory.py`

## 1. What is it?

A model has **no memory of its own**. Every request starts blank. An agent "remembers" only because we send the earlier messages again with each new question.

So *memory* = **where we keep those messages between requests**:

| Kind | Where | Survives restart? | Used in |
|---|---|---|---|
| None | nowhere | — | `/agent`, `/lc-agent` |
| In RAM | Python dict (`InMemorySaver`) | ❌ | Topics 0–1 |
| **Persistent** | **a database (`SqliteSaver`)** | ✅ | **Topic 2 (now)** |

## 2. Why do we need it?

With RAM memory, restarting the server (a deploy, a crash, `fastapi dev` reloading after you save a file) loses:
- every ongoing conversation ("And Mumbai?" no longer knows about Delhi), and
- every **paused approval** from Topic 1. The human clicks "approve" and gets "nothing is waiting".

Real apps also need memory that is **shared** (2 server copies must see the same chats) and **inspectable** (support, debugging, "delete my data").

## 3. Visualize it

### Where the state goes

```mermaid
flowchart LR
    subgraph Request["each request"]
        A[POST /graph-agent<br/>thread_id = abc] --> G[LangGraph runs<br/>model → tools → model]
    end
    G -- "after every step:<br/>save checkpoint" --> DB[(data/memory.sqlite)]
    DB -- "before running:<br/>load thread abc" --> G
    style DB fill:#d8f3dc,stroke:#2d6a4f
```

### Surviving a restart (what we tested)

```mermaid
sequenceDiagram
    actor You
    participant API as Server
    participant DB as memory.sqlite

    You->>API: "Weather in Delhi?" (new thread)
    API->>DB: save [human, ai, tool, ai]
    API-->>You: "32°C, sunny" + thread_id
    Note over API: 💥 server restarts (RAM is wiped)
    You->>API: "And Mumbai? Which is hotter?" + same thread_id
    API->>DB: load thread → Delhi messages are back
    API-->>You: "Delhi is hotter, 32°C vs 29°C"
```

### What a checkpoint is

LangGraph saves a **checkpoint after every node**: a snapshot of the whole state (all messages) plus "which node runs next". That's why it can:
- continue a conversation (load the last snapshot, add the new message), and
- resume a paused graph (the snapshot says "next: approval").

## 4. How the code works

Everything is in **one small file**, `src/core/memory.py`:

```python
connection = sqlite3.connect("data/memory.sqlite", check_same_thread=False)
memory = SqliteSaver(connection)   # the checkpointer
memory.setup()                     # create tables the first time
```

The agents changed by **one import**. Before:
```python
memory = InMemorySaver()
```
After:
```python
from core.memory import memory
```
`graph.compile(checkpointer=memory)` is unchanged. That's the nice part of the checkpointer design: **storage is swappable** without touching agent logic.

Helpers for the API:
- `list_threads()`: a SQL query on the `checkpoints` table.
- `get_messages(thread_id)`: the latest checkpoint's messages, simplified.
- `delete_thread(thread_id)`: forget a conversation.

Details worth knowing:
- `check_same_thread=False`: FastAPI serves requests on several threads, all sharing one connection. SqliteSaver locks it for us.
- **Tests use `:memory:`** (`tests/conftest.py` sets `AGENTIC_MEMORY_DB`) so they never touch your real file.
- `data/` is in `.gitignore`: conversations are user data, never commit them.
- You'll see `memory.sqlite-wal` / `-shm` files next to it. That's SQLite's normal write log, not junk.

## 5. Try it

```
uv run fastapi dev src/api.py
```
1. `POST /graph-agent` → `{"goal": "Weather in Delhi?"}` → copy `thread_id`.
2. Stop the server (Ctrl+C) and start it again.
3. `POST /graph-agent` → `{"goal": "And Mumbai? Which is hotter?", "thread_id": "<paste>"}` → it still knows about Delhi.
4. `GET /threads/<id>` → see every saved message. `DELETE /threads/<id>` → gone (then GET returns 404).

Same for approvals: start a `/hitl-agent` email, restart, then `/hitl-agent/resume` still works.

Live results when built: after a restart, the Delhi thread answered "Delhi is hotter, at 32°C, which is 3°C warmer", and a paused email approved after the restart completed ✅.

## 6. When to use / when not

✅ Use persistent memory when:
- Conversations last longer than one request (chat, assistants, support bots).
- You have **pauses** (human approval, waiting for a webhook, long jobs).
- You need history for debugging, audits or "show my past chats".

❌ Skip it when:
- Each request is independent (classify this, summarize this): no history needed.
- Privacy rules say "don't store". Then store nothing, or only for a short time with auto-delete.

## 7. Alternatives

| Option | Good for | Notes |
|---|---|---|
| `InMemorySaver` | Learning, tests | Lost on restart, one server only |
| **`SqliteSaver`** (ours) | Local apps, one server | A single file, zero setup |
| `PostgresSaver` | **Production**, many servers | Same interface; swap one line (`langgraph-checkpoint-postgres`) |
| Redis checkpointer | Very fast, short-lived chats | Usually with an expiry time |
| DIY (plain SDK) | No LangGraph | Save the `messages` list as JSON in your DB per conversation |
| LangGraph Platform | Hosted | Persistence is managed for you |

## 8. Short-term vs long-term memory

What we built is **short-term memory**: one conversation's messages, per `thread_id`.

**Long-term memory** is different: facts that last *across* conversations ("the user's name is Sam", "prefers Celsius"). It's usually a separate store (LangGraph's `Store`, a database table, or a vector DB) that the agent reads and writes with tools. A good later topic.

## 9. Limits of our version

- **History grows forever.** Every message is sent to the model on every turn, so long chats get slow, expensive, and can exceed the context window. Fixes: trim old messages, summarize them, or (on Claude) server-side compaction. A good follow-up.
- **SQLite = one server.** With two copies of the API, use Postgres.
- **Anyone with a thread_id can read it** via `/threads/{id}`. Needs auth (Topic 12).
- Both `/graph-agent` and `/hitl-agent` share one database. Don't send one agent's `thread_id` to the other.

## 10. Check yourself

1. The model has no memory. So how does "And Mumbai?" work?
2. Why did Topic 1's approvals break on restart, and which line fixed it?
3. What would you change to move from SQLite to Postgres? What stays the same?
4. Short-term vs long-term memory: give one example of each.

**My notes:**
