# Agentic AI — topic by topic

One topic at a time. Each topic has:
- a doc here (`docs/topics/NN-name.md`): what, why, when, alternatives, diagrams
- code in `src/` (one new file, short comments)
- an endpoint you can try at http://127.0.0.1:8000/docs
- tests in `tests/`

Diagrams are Mermaid: they render in VS Code's Markdown preview (Cmd+Shift+V) and on GitHub.

| # | Topic | Code | Endpoint | Status |
|---|---|---|---|---|
| 0 | [Basics: tool use + agent loop (SDK, LangChain, LangGraph)](00-basics.md) | `agents/sdk_agent.py`, `lc_agent.py`, `graph_agent.py` | `/agent`, `/lc-agent`, `/graph-agent` | ✅ |
| 1 | [Human-in-the-loop](01-human-in-the-loop.md) | `agents/hitl_agent.py` | `/hitl-agent` | ✅ |
| 2 | [Persistent memory](02-persistent-memory.md) | `core/memory.py` | `/threads` | ✅ |
| 3 | [Structured output](03-structured-output.md) | `schemas/outputs.py`, `agents/structured_agent.py` | `/extract`, `/weather-report` | ✅ |
| 4 | [Streaming](04-streaming.md) | `agents/stream_agent.py`, `static/stream.html` | `/stream/ask`, `/stream/agent`, `/stream-demo` | ✅ |
| 5 | [Planning (plan → execute)](05-planning.md) | `agents/plan_agent.py` | `/plan-agent`, `/plan-graph` | ✅ |
| 6 | [RAG with Qdrant](06-rag.md) | `rag/`, `agents/rag_agent.py`, `knowledge/` | `/rag/ingest`, `/rag/search`, `/rag/ask` | ✅ |
| 7 | [Multi-agent (supervisor + specialists)](07-multi-agent.md) | `agents/team_agent.py` | `/team`, `/team-graph` | ✅ |
| 8 | [MCP (plug in external tools)](08-mcp.md) | `mcp_servers/skynest_server.py`, `agents/mcp_agent.py` | `/mcp/tools`, `/mcp-agent` | ✅ |
| 9 | [Observability (tracing, cost)](09-observability.md) | `observability/`, `static/traces.html` | `/traces`, `/traces/{id}`, `/traces-ui` | ✅ |
| 10 | [Evals](10-evals.md) | `evaluation/`, `evals/datasets/` | `/evals/suites`, `/evals/run` | ✅ |
| 11 | [Guardrails (prompt injection, PII, limits)](11-guardrails.md) | `guardrails/` | `/safe-agent` | ✅ |
| 12 | [Deployment (auth, Docker, health checks)](12-deployment.md) | `core/auth.py`, `Dockerfile`, `docker-compose.yml` | `/ready` (+ API key on all) | ✅ |

## Folder structure

```
src/
├── api.py                  # FastAPI app: every endpoint
├── static/                 # demo pages: stream.html (Topic 4), traces.html (Topic 9)
├── core/                   # shared by everything
│   ├── auth.py             # Topic 12: API-key login
│   ├── config.py           #   settings from .env
│   ├── llm.py              #   plain Anthropic SDK client
│   ├── memory.py           #   SQLite checkpointer: saved conversations
│   └── models.py           #   any provider + fallbacks, embeddings (LangChain)
├── evaluation/             # Topic 10: graders.py (code checks + LLM judge), run.py (runner)
├── guardrails/             # Topic 11: pii.py, input_check.py, rate_limit.py, guard.py
├── mcp_servers/            # Topic 8: our MCP server (tools for any MCP app)
│   └── skynest_server.py   #   search_policies, get_weather, calculate
├── observability/          # Topic 9: traces, timing, tokens, cost
│   ├── backends.py         #   local / langfuse / langsmith, chosen in .env
│   ├── tracer.py           #   LangChain callback that records every step
│   ├── store.py            #   saves traces in SQLite
│   └── pricing.py          #   $ per model
├── rag/                    # Topic 6: search our own documents
│   ├── database.py         #   Qdrant connection
│   ├── ingest.py           #   load → split → embed → store in Qdrant
│   └── retriever.py        #   find the closest chunks
├── schemas/                # shapes of model outputs (Pydantic)
│   └── outputs.py          #   SupportTicket, WeatherReport, Plan, Route
├── tools/                  # what agents can DO
│   ├── basic.py            #   plain functions + JSON schemas (for the SDK agent)
│   └── langchain_tools.py  #   @tool versions + send_email (risky) + search_docs (RAG)
└── agents/                 # one file per agent / topic
    ├── prompts.py          #   system prompts
    ├── sdk_agent.py        #   Topic 0: hand-written loop
    ├── lc_agent.py         #   Topic 0: LangChain create_agent
    ├── graph_agent.py      #   Topic 0: LangGraph + memory
    ├── hitl_agent.py       #   Topic 1: human approval
    ├── structured_agent.py #   Topic 3: typed outputs (SDK, LangChain, agent)
    ├── stream_agent.py     #   Topic 4: streaming tokens and steps
    ├── plan_agent.py       #   Topic 5: plan-and-execute
    ├── rag_agent.py        #   Topic 6: classic + agentic RAG
    ├── team_agent.py       #   Topic 7: supervisor + specialist agents
    └── mcp_agent.py        #   Topic 8: agent with tools from an MCP server
knowledge/                  # documents for RAG (sample: SkyNest Air policies)
evals/datasets/             # eval test cases (.jsonl); evals/results/ = reports (git-ignored)
docs/topics/                # theory per topic (this folder)
tests/                      # one test file per code file
```

Rule of thumb: **core** = how we talk to models, **tools** = actions, **agents** = decision logic, **api** = how the outside world calls it.
