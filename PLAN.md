# Agentic AI — Learning Plan (from scratch)

> **How to use this file:** At the start of every session, tell Claude: *"Read AgenticAI/PLAN.md and continue."*
> Claude reads the **Progress Tracker** and **Session Log**, picks up the next unchecked item, and updates this file at the end of the session.

**Started:** 2026-12-26
**Learner:** Beginner to agentic AI · Python 3.13 via **uv** on macOS
**Topic docs:** `docs/topics/` (start at README.md) · **Theory notes:** `NOTES.md` (one section per module + glossary)
**Code style:** beginner-simple. Plain functions, comments, no clever patterns; add complexity only when a module needs it.
**Approach:** Build first, theory second. **One production-style codebase** (`src/`) that grows module by module. No per-module folders: each module adds code, a **FastAPI endpoint** and tests.
**Pace:** ~1 module per week at 5–7 hrs/week (adjust freely).

---

## Project structure & workflow

```
AgenticAI/
├── pyproject.toml        # deps + tool config (managed by uv)
├── uv.lock               # exact pinned versions (commit this)
├── .env / .env.example   # secrets (never commit .env)
├── src/
│   ├── api.py            # FastAPI app: every endpoint
│   ├── core/             # config.py, llm.py (Anthropic SDK), models.py (any provider + fallbacks), memory.py (SQLite)
│   ├── evaluation/       # graders.py, run.py — Topic 10
│   ├── guardrails/       # pii.py, input_check.py, rate_limit.py, guard.py — Topic 11
│   ├── mcp_servers/      # skynest_server.py: our MCP server (Topic 8)
│   ├── observability/    # backends.py (local/langfuse/langsmith via .env), tracer.py, store.py, pricing.py — Topic 9
│   ├── rag/              # database.py (Qdrant), ingest.py (load, split, embed, store), retriever.py (search) — Topic 6
│   ├── schemas/          # Pydantic shapes for model outputs (Topic 3)
│   ├── tools/            # basic.py (plain functions), langchain_tools.py (@tool + risky send_email)
│   ├── agents/           # prompts.py, sdk_agent, lc_agent, graph_agent, hitl_agent, structured_agent, stream_agent, plan_agent, rag_agent, team_agent, mcp_agent (one per topic)
│   └── static/           # stream.html (Topic 4), traces.html (Topic 9)
├── knowledge/            # documents for RAG (sample SkyNest Air policies)
├── docs/topics/          # theory per topic: what, why, when, alternatives, Mermaid diagrams
├── tests/                # pytest, mirrors src/
└── evals/                # datasets/*.jsonl (test cases), results/ (git-ignored) — Topic 10
```
Folders are created only when their module starts.

**Commands**
- `uv sync`: install everything
- `uv add <pkg>` / `uv add --dev <pkg>`: add a dependency
- `uv run fastapi dev src/api.py`: start the server, then try it at http://127.0.0.1:8000/docs
- `uv run pytest`: tests · `uv run ruff check . && uv run ruff format .`: lint and format

---

## Production-ready agent checklist
Built so far: ✅ tools · ✅ loop · ✅ max-steps limit · ✅ tool errors returned to the model · ✅ step log · ✅ API endpoint · ✅ tool unit tests
- [ ] Logging of every step (tokens, time, tool calls) → M10
- [ ] Tests for the loop with a fake model (no API cost) → M4
- [ ] Real tools (real weather API, files, web search) with input checks → M4
- [ ] Conversation memory + trimming long histories → M5
- [ ] Timeouts, retries, friendly API errors (HTTP 502 when the model fails) → M11
- [ ] Guardrails: human approval for risky tools, prompt-injection care → M10
- [ ] Evals: 10+ test goals scored automatically → M10
- [ ] Auth + rate limit on the API, Dockerfile, deploy → M11
- [ ] Cost tracking per request, prompt caching → M5/M11

---

## Progress Tracker

**Current position:** First agent built early (`tools.py`, `agent.py`, `POST /agent`). Next: understand it, then harden it (production checklist below). Lessons 0.3–2 still to do for the theory.

| # | Module | Status |
|---|--------|--------|
| 0 | Setup & foundations | 🟨 In progress |
| 1 | LLM basics: calling a model via API | ⬜ |
| 2 | Prompting & structured output | ⬜ |
| 3 | Tool use (function calling) | ⬜ |
| 4 | The agent loop — build an agent from scratch | ⬜ |
| 5 | Memory & context management | ⬜ |
| 6 | RAG: giving agents knowledge | ⬜ |
| 7 | MCP (Model Context Protocol) | ⬜ |
| 8 | Agent frameworks (Claude Agent SDK, then compare others) | ⬜ |
| 9 | Multi-agent systems & workflows | ⬜ |
| 10 | Evals, reliability & safety | ⬜ |
| 11 | Deployment & cost | ⬜ |
| 12 | Capstone project | ⬜ |

Legend: ⬜ not started · 🟨 in progress · ✅ done

---

## Module details

### Module 0 — Setup & foundations
- [x] 0.1 uv project (`uv init --package`), deps: `anthropic`, `python-dotenv`; dev: `pytest`, `ruff`
- [x] 0.2 API access via the company LiteLLM proxy: `ANTHROPIC_API_KEY` + `ANTHROPIC_BASE_URL` in `.env` (never commit it)
- [ ] 0.3 Python refreshers needed: functions, dicts/lists, JSON, `async` basics, classes
- [ ] 0.4 Mental model: what is an "agent"? (LLM + tools + loop + goal). Workflow vs agent.
- **Deliverable:** `config.py`, `llm.py`, `api.py` with `GET /hello` and `POST /ask`. ✅ Working.

### Module 1 — LLM basics
- [ ] 1.1 Tokens, context window, temperature, max_tokens
- [ ] 1.2 Messages API: `system`, `user`, `assistant` roles; multi-turn conversation
- [ ] 1.3 Streaming responses
- [ ] 1.4 Model choice & cost (Haiku vs Sonnet vs Opus — when to use which)
- **Deliverable:** `llm/` gains multi-turn + streaming; `POST /chat`, a chatbot that remembers the conversation.

### Module 2 — Prompting & structured output
- [ ] 2.1 System prompts, clear instructions, examples (few-shot)
- [ ] 2.2 Getting JSON reliably (structured outputs / schemas, Pydantic)
- [ ] 2.3 Chain-of-thought / extended thinking — when it helps
- **Deliverable:** `prompts/` + `POST /extract`: turn messy text (e.g. a job post) into validated JSON (Pydantic).

### Module 3 — Tool use
- [ ] 3.1 Defining tools (name, description, JSON input schema)
- [ ] 3.2 The tool_use → tool_result round trip
- [ ] 3.3 Multiple tools; letting the model choose; parallel tool calls
- [ ] 3.4 Error handling when a tool fails
- **Deliverable:** `tools/` registry with calculator + fake weather tool; `POST /tools-demo`.

### Module 4 — The agent loop (most important module)
- [ ] 4.1 Write the loop yourself: call model → run tools → feed results → repeat until done
- [ ] 4.2 Stop conditions, max steps, guarding against infinite loops
- [ ] 4.3 Give it real tools: read/write files, run shell commands (sandboxed folder), web search
- [ ] 4.4 Planning: ask the agent to plan, then execute; ReAct pattern
- **Deliverable:** `agent/loop.py`, a no-framework file/coding agent; `POST /agent`.

### Module 5 — Memory & context
- [ ] 5.1 Short-term memory = message history; trimming & summarizing
- [ ] 5.2 Long-term memory: saving facts to a file/DB and recalling them
- [ ] 5.3 Prompt caching to save cost on long contexts
- **Deliverable:** `memory/`, persistent memory plugged into the agent.

### Module 6 — RAG (Retrieval-Augmented Generation)
- [ ] 6.1 Embeddings & vector similarity (intuition, not math-heavy)
- [ ] 6.2 Chunking documents; a vector store (Chroma or pgvector)
- [ ] 6.3 RAG as a *tool* the agent calls ("agentic RAG")
- **Deliverable:** `rag/` + a `search_docs` tool; the agent answers questions over your own PDFs/notes.

### Module 7 — MCP (Model Context Protocol)
- [ ] 7.1 What MCP is: a standard way to plug tools/data into any agent
- [ ] 7.2 Use existing MCP servers from Claude Code / Claude Desktop
- [ ] 7.3 Build your own MCP server in Python (FastMCP)
- [ ] 7.4 Connect your agent to an MCP server as a client
- **Deliverable:** `mcp/`, your own MCP server exposing the project's tools; the agent can also act as an MCP client.

### Module 8 — Agent frameworks
- [ ] 8.1 Claude Agent SDK: rebuild your Module 4 agent with it, notice what it gives you for free
- [ ] 8.2 Survey others briefly (LangGraph, OpenAI Agents SDK, CrewAI) — know the trade-offs
- [ ] 8.3 When NOT to use a framework
- **Deliverable:** same task rebuilt with the Claude Agent SDK (kept in a separate `experiments/` folder), plus comparison notes in NOTES.md.

### Module 9 — Multi-agent systems & workflows
- [ ] 9.1 Patterns: prompt chaining, routing, parallelization, orchestrator-workers, evaluator-optimizer
- [ ] 9.2 Subagents: delegating tasks, passing context, merging results
- [ ] 9.3 When multi-agent is worth it (and when it just burns tokens)
- **Deliverable:** `workflows/research_team.py`: orchestrator + 2 workers + reviewer.

### Module 10 — Evals, reliability & safety
- [ ] 10.1 Build a small eval set; measure success rate; LLM-as-judge
- [ ] 10.2 Logging & tracing every step of an agent
- [ ] 10.3 Guardrails: permissions, human-in-the-loop approval, prompt injection risks
- **Deliverable:** `evals/` + `observability/`, scoring the system on 10+ cases with full traces.

### Module 11 — Deployment & cost
- [ ] 11.1 Production-ready API: auth, errors, async; optional simple UI (Streamlit)
- [ ] 11.2 Cost tracking, rate limits, retries, timeouts
- [ ] 11.3 Background jobs / scheduled agents
- **Deliverable:** harden `api.py` (auth, rate limits) + Dockerfile, deployed with a shareable link.

### Module 12 — Capstone
- [ ] 12.1 Pick a real problem (ideas: job-hunting agent, content creator agent, personal research assistant)
- [ ] 12.2 Design doc → build → eval → deploy
- [ ] 12.3 Write-up / demo video for your portfolio
- **Deliverable:** one polished, end-to-end agent project.

---

## Key resources
- Anthropic docs — Messages API, Tool use, Agent SDK: https://docs.anthropic.com
- Anthropic: "Building effective agents" (essay on workflows vs agents)
- MCP docs: https://modelcontextprotocol.io
- Anthropic Cookbook (GitHub: anthropics/anthropic-cookbook)

---

## Session Log
_Append one entry per session: date · what was covered · what's next · open questions._

- **2026-12-26** · Created this plan. **Next:** Module 0, Lesson 0.1 (set up venv + API key).
- **2026-12-26** · Module 0 started. venv created with Python 3.13 (`.venv/`, system `python3` is 3.9 — always use `.venv/bin/python`). Installed `anthropic` 2.25.0 + `python-dotenv`. Added `.gitignore` (.env, .venv). Wrote `00-setup/hello.py`. Run failed: 401 invalid x-api-key — key in `.env` isn't a valid Anthropic key. **Next:** fix key (0.2), run hello.py, then 0.3 refreshers and 0.4 "what is an agent".
- **2026-12-26** · Switched to **uv** and one production-style package (`src/`) instead of per-module folders. Removed `00-setup/` and the pip venv. Added `config.py` (pydantic-settings), `llm/client.py`, `cli.py`, tests (2 passing), ruff config, `.env.example`. `uv run agentic hello` still fails with a 401 until the key is fixed. **Next:** fix key → 0.3 / 0.4.
- **2026-12-26** · The key belongs to the company LiteLLM proxy. Added the `ANTHROPIC_BASE_URL` setting. `uv run agentic hello` works ✅. CLI prints a friendly message on auth or connection errors. **Next:** 0.3 Python refreshers, 0.4 what is an agent.
- **2026-12-26** · Simplified the code at the learner's request: plain `os.getenv` + `python-dotenv` config, a single `llm.py` with `ask()`, and a simple `sys.argv` CLI. Removed pydantic-settings, caching and the refusal-fallback beta. Still works ✅.
- **2026-12-26** · Switched from a CLI to **FastAPI** (`api.py`: `GET /`, `GET /hello`, `POST /ask`). Removed `cli.py`. Tests (2) pass and all endpoints were checked live ✅.
- **2026-12-26** · Built the first agent ahead of schedule: `tools.py` (fake weather + calculator), `agent.py` (loop, MAX_STEPS=10, errors sent back to the model, step log), `POST /agent`. 7 tests pass. Checked live: a multi-step goal (4 tool calls) and an error case both handled correctly ✅. Added the production checklist.
- **2026-12-27** · Added LangChain (1.7, with langchain-anthropic and langchain-openai): `lc_agent.py` uses `create_agent` with the same tools, and `POST /lc-agent` takes an optional `model`. Claude goes through the proxy in Anthropic format; every other model in OpenAI format. Checked live on claude-opus-5-5, gpt-5.5 and gemini-3.1-flash-lite: all answered 9 using 4 tool calls ✅. 10 tests pass. (Module 8 started early.)
- **2026-12-28** · Multi-provider handling: new `models.py` (`get_format`, `make_model` with a 60s timeout, `list_models`, `get_backup_models`). `AGENTIC_FALLBACK_MODELS` in config (default gpt-5.5, then gemini flash-lite). `lc_agent` uses `ModelFallbackMiddleware` and reports `answered_by`. API: `GET /models`; `/ask` takes a model; unknown model → 400; all models failed → 502. Checked live: a broken main model fell back to gpt-5.5 ✅. 13 tests pass.
- **2026-12-28** · LangGraph: `graph_agent.py` (StateGraph with `model` and `tools` nodes and a `needs_tool` edge rule; fallbacks via `with_fallbacks`; `InMemorySaver` memory per `thread_id`). `POST /graph-agent` and `GET /graph` (Mermaid diagram). Checked live: a follow-up ("And London?") remembered Delhi from turn 1 ✅; GPT works too. 14 tests pass. **Next ideas:** human approval (`interrupt`), saving memory to SQLite, or a planner node.
- **2026-12-29** · Reorganised `src/` into `core/`, `tools/`, `agents/` (imports and tests updated). Started topic-by-topic learning in `docs/topics/`. **Topic 1: Human-in-the-loop**: `agents/hitl_agent.py` (interrupt + Command), `send_email` risky tool, `POST /hitl-agent` + `/hitl-agent/resume`. Checked live: approve, reject and no-pause cases ✅. 18 tests pass. **Next:** Topic 2, persistent memory (SQLite).
- **2026-12-29** · Flattened the layout: removed the `src/agentic/` package level, so `core/`, `tools/`, `agents/` and `api.py` sit directly in `src/`. Imports are now `from core import config`. `pyproject.toml`: `[tool.uv] package = false`, pytest `pythonpath = ["src"]`. Start with `uv run fastapi dev src/api.py`. 18 tests pass; server checked live ✅.
- **2026-12-29** · **Topic 2: Persistent memory**: `core/memory.py` (SqliteSaver → `data/memory.sqlite`, git-ignored), used by graph and HITL agents. `GET /threads`, `GET/DELETE /threads/{id}`. Tests use `:memory:` (conftest). Checked live across a server restart: conversation remembered and paused approval resumed ✅. 20 tests pass. **Next:** Topic 3, structured output.
- **2026-12-29** · **Topic 3: Structured output**: `schemas/outputs.py` (SupportTicket, WeatherReport), `agents/structured_agent.py` with 3 ways (SDK `messages.parse`, LangChain `with_structured_output(method="json_schema")`, `create_agent(response_format=...)`). `POST /extract`, `POST /weather-report`. Checked live on Claude, GPT and Gemini ✅. Learned: Opus 5.5 rejects forced tool calls, so use `json_schema`. 23 tests pass. **Next:** Topic 4, streaming.
- **2026-12-30** · **Topic 4: Streaming**: `agents/stream_agent.py` (SDK `messages.stream` + LangGraph `stream_mode=["messages","updates"]`), SSE via `StreamingResponse`: `POST /stream/ask`, `POST /stream/agent`, demo page `GET /stream-demo`. Checked live: first token ~1.4 s; tool events + tokens on Claude and GPT ✅. 26 tests pass. **Next:** Topic 5, planning.
- **2026-12-30** · **Topic 5: Planning**: `agents/plan_agent.py` (planner with structured `Plan` → executor loop with a small tool agent per step → finalizer; custom `PlanState` with an `operator.add` reducer). `POST /plan-agent`, `GET /plan-graph`. Checked live on Claude and GPT: correct 6-step plans, answer Mumbai ✅. ReAct did the same task 3× faster (12 s vs 36 s): planning pays off only on long tasks. 30 tests pass. **Next:** Topic 6, RAG.
- **2026-12-30** · **Topic 6: RAG**: `knowledge/` (3 sample policy files for a made-up airline), `rag/ingest.py` (load → split 500/80 → embed with text-embedding-3-small via proxy → store), `rag/retriever.py`, `search_docs` tool, `agents/rag_agent.py` (classic + agentic). `POST /rag/ingest`, `/rag/search`, `/rag/ask`. Added numpy + langchain-text-splitters. Checked live: grounded answers with sources, "I don't know" for missing info, agent search + calculator ✅. 33 tests pass. **Next:** Topic 7, multi-agent.
- **2026-12-30** · RAG storage moved to **Qdrant Cloud**: `rag/database.py` (official `qdrant-client` 1.21; `langchain-qdrant` was dropped because it pins an older client than our 1.20 server). Collection `skynest_policies` (other collections untouched). Credentials from `.env` (`CLUSTER_END_POINT`, `VECTOR_DB`). Tests use in-RAM Qdrant. Checked live: 6 points stored, same search scores, grounded answers ✅. 33 tests pass.
- **2026-12-30** · **Topic 7: Multi-agent**: `agents/team_agent.py`: supervisor (structured `Route` + `Command`) → policy_expert (search_docs) / weather_expert (weather, calculator) → writer; shared `TeamState` with `notes` reducer; `MAX_TURNS=5`. `POST /team`, `GET /team-graph`. Checked live: mixed question used both specialists (₹4,000 total, London 8°C); simple questions used one ✅. 39 tests pass. **Next:** Topic 8, MCP.
- **2026-12-30** · **Topic 8: MCP**: `mcp_servers/skynest_server.py` (FastMCP: 3 tools, 1 resource, 1 prompt; stdio; quiet logs), `agents/mcp_agent.py` (langchain-mcp-adapters `MultiServerMCPClient` → `create_agent`, async). `GET /mcp/tools`, `POST /mcp-agent` (async). Checked live on Claude and GPT ✅. Doc includes Claude Code / MCP Inspector commands. 42 tests pass. **Next:** Topic 9, observability.
- **2026-12-30** · **Topic 9: Observability**: `observability/tracer.py` (BaseCallbackHandler: model + tool spans, tokens, timing, errors), `pricing.py` (Claude prices; unknown = null), `store.py` (`data/traces.sqlite`). `callbacks` arg added to lc/graph/plan/team/rag agents; `traced()` helper in api adds a `trace` summary to replies. `GET /traces`, `/traces/{id}`, `/traces-ui` (timeline page). Live: team run 29.4 s, 9 model + 4 tool calls, $0.071, revealed a hidden weather-tool failure + retry ✅. 45 tests pass. **Next:** Topic 10, evals.
- **2026-12-30** · Tracing providers made **switchable by config**: `observability/backends.py` (adapter pattern: Local, Langfuse, LangSmith; `TraceSession`), `AGENTIC_TRACING` in `.env` (now `local,langfuse`). Langfuse v5 verified live: runs appear by name with nested model/tool steps; filtered the Anthropic SDK's duplicate OTel spans. Tracing failures never break requests. FastAPI `lifespan` flushes on shutdown. LangSmith backend included but untested (no key). 49 tests pass.
- **2026-12-30** · **Topic 10: Evals**: `evals/datasets/` (rag 11, extraction 5, routing 5 cases), `evaluation/graders.py` (code checks + LLM judge with `Verdict`), `evaluation/run.py` (parallel runner, JSON reports, CLI), `first_route()` for routing evals. `GET /evals/suites`, `POST /evals/run`. Results: Claude and GPT 100% on all suites. Lessons: found a grader bug (8/11 was the grader's fault); a "bad prompt" regression dropped rag 11/11 → 1/11 (sources missing). 54 tests pass. **Next:** Topic 11, guardrails.
- **2026-12-30** · **Topic 11: Guardrails**: `guardrails/pii.py` (email/card+Luhn/Aadhaar/phone redaction, in and out), `input_check.py` (length → attack phrases → structured AI classifier; model refusal = blocked), `rate_limit.py` (sliding window), `guard.py` (pipeline around any agent). `POST /safe-agent` (rate-limited, wraps the RAG agent). New `guardrails` eval suite (14 cases): Claude and GPT 14/14. Live: PII hidden from model and traces, injection/off-topic blocked, HTTP 429 ✅. 63 tests pass. **Next:** Topic 12, deployment.
- **2026-12-30** · Added the missing **Topic 0 doc** (`docs/topics/00-basics.md`): tool use, the agent loop, the 5 loop rules, by-hand vs LangChain vs LangGraph, live results from the earlier sessions.
- **2026-12-30** · **Topic 12: Deployment**: `core/auth.py` (X-API-Key on every endpoint via app-level dependency, multiple keys, compare_digest, Authorize button in /docs; rate limit per key), `/ready` readiness check (model key + Qdrant, 503 if not), CORS setting, demo pages send the key. `Dockerfile` (uv, frozen deps, non-root, HEALTHCHECK, `fastapi run`), `.dockerignore`, `docker-compose.yml`. Container tested live: no .env in image, user `app`, 401/200, safe-agent + MCP work, health `healthy`, data volume written. 68 tests pass. **All 13 topics (0–12) done.**
