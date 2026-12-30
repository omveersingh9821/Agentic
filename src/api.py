# The web API. Start it with:  uv run fastapi dev src/api.py
# Then open http://127.0.0.1:8000/docs in your browser to try it.
# Each new module adds one more endpoint here.

import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from agents.graph_agent import draw_graph, run_graph_agent
from agents.hitl_agent import is_waiting, resume_hitl_agent, run_hitl_agent
from agents.lc_agent import run_lc_agent
from agents.mcp_agent import list_mcp_tools, run_mcp_agent
from agents.plan_agent import draw_graph as draw_plan_graph
from agents.plan_agent import run_plan_agent
from agents.rag_agent import rag_answer, run_rag_agent
from agents.sdk_agent import run_agent
from agents.stream_agent import stream_answer, stream_graph_agent
from agents.structured_agent import extract_ticket, extract_ticket_sdk, run_weather_report
from agents.team_agent import draw_graph as draw_team_graph
from agents.team_agent import run_team
from core import config
from core.auth import caller_id, require_api_key
from core.llm import ask
from core.memory import delete_thread, get_messages, list_threads
from core.models import list_models, make_model
from evaluation.run import SUITES, run_suite
from guardrails.guard import guarded
from guardrails.rate_limit import RateLimiter
from observability.backends import TraceSession, get_langfuse
from observability.store import get_trace, list_traces
from rag.ingest import build_index
from rag.retriever import search
from schemas.outputs import SupportTicket, WeatherReport


@asynccontextmanager
async def lifespan(app):
    """Code before `yield` runs at startup, code after it at shutdown."""
    yield
    # Shutdown: send any traces still waiting in memory (Topic 9).
    if "langfuse" in config.TRACING:
        get_langfuse().flush()


# Topic 12: every endpoint runs require_api_key first (it skips public paths).
app = FastAPI(title="Agentic AI", lifespan=lifespan, dependencies=[Depends(require_api_key)])

# Let the websites listed in AGENTIC_CORS_ORIGINS call this API from a browser.
if config.CORS_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.CORS_ORIGINS,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type", "X-API-Key"],
    )


# Body for POST /ask: {"question": "...", "model": "gpt-5.5"}  (model is optional)
class Question(BaseModel):
    question: str
    model: str | None = None


# Body for POST /agent: {"goal": "..."}
class Goal(BaseModel):
    goal: str


# Body for POST /lc-agent: {"goal": "...", "model": "gpt-5.5"}  (model is optional)
class LCGoal(BaseModel):
    goal: str
    model: str | None = None


# Body for POST /graph-agent. Send back the thread_id you got to continue a conversation.
class GraphGoal(BaseModel):
    goal: str
    model: str | None = None
    thread_id: str | None = None


# Body for POST /hitl-agent/resume: the human's answer to a paused conversation.
class Decision(BaseModel):
    thread_id: str
    decision: Literal["approve", "reject"]
    model: str | None = None


# Body for POST /extract. method "sdk" = Anthropic SDK (Claude only), "langchain" = any model.
class ExtractRequest(BaseModel):
    text: str
    method: Literal["langchain", "sdk"] = "langchain"
    model: str | None = None


# Bodies for the RAG endpoints (Topic 6).
class SearchRequest(BaseModel):
    query: str
    k: int = 3


class RagQuestion(BaseModel):
    question: str
    mode: Literal["agent", "classic"] = "agent"
    model: str | None = None


# Body for POST /evals/run (Topic 10).
class EvalRequest(BaseModel):
    suite: Literal["retrieval", "rag", "extraction", "routing", "guardrails"] = "retrieval"
    model: str | None = None


def traced(name, user_input, run):
    """Topic 9: run an agent with every tracing backend from .env (AGENTIC_TRACING).
    `run` is a function that takes the callbacks list and runs the agent."""
    session = TraceSession(config.TRACING, name, user_input)
    try:
        result = run(session.callbacks)
    except Exception as error:
        session.end(error=str(error))  # failed runs are traced too: that's when you need them
        raise
    trace = session.end(output=result.get("answer"))
    if trace is None:  # local tracing is off: nothing to summarise here
        return result
    summary_keys = ["trace_id", "total_ms", "model_calls", "tool_calls", "tokens_in", "tokens_out"]
    summary = {key: trace[key] for key in summary_keys}
    summary["cost_usd"] = trace["cost_usd"]
    return {**result, "trace": summary}


def check_model(model_name):
    """Stop early with a clear message if the proxy doesn't offer this model."""
    if model_name not in list_models():
        raise HTTPException(400, f"Unknown model '{model_name}'. See GET /models for the list.")


@app.get("/")
def health():
    """Liveness: is the server process running? (Cheap: no outside calls.)"""
    return {"status": "ok"}


@app.get("/ready")
def ready():
    """Readiness: can it do real work? Checks settings and the vector database (Topic 12)."""
    checks = {"model_key_set": bool(config.API_KEY)}
    try:
        from rag.database import get_client

        get_client().get_collections()
        checks["vector_db"] = True
    except Exception:
        checks["vector_db"] = False
    if not all(checks.values()):
        raise HTTPException(503, {"ready": False, "checks": checks})
    return {"ready": True, "checks": checks}


@app.get("/models")
def models():
    """All models the proxy offers (Claude, GPT, Gemini, ...)."""
    return {"default": config.MODEL, "fallbacks": config.FALLBACK_MODELS, "models": list_models()}


@app.get("/hello")
def hello():
    """Module 0: send 'Hello' to the model."""
    return {"answer": ask("Hello")}


@app.post("/ask")
def ask_question(body: Question):
    """Send your own question to any model."""
    model_name = body.model or config.MODEL
    check_model(model_name)
    try:
        reply = make_model(model_name).invoke(body.question)
    except Exception as error:
        raise HTTPException(502, f"Model '{model_name}' failed: {error}") from error
    return {"model": model_name, "answer": reply.text}


# Hand-written agent (plain Anthropic SDK, Claude only).
@app.post("/agent")
def agent(body: Goal):
    """Give the agent a goal. It uses tools until it can answer."""
    return run_agent(body.goal)


# LangChain agent: any provider, with automatic fallback to backup models.
@app.post("/lc-agent")
def lc_agent(body: LCGoal):
    """Same agent, built with LangChain. Optionally choose a model."""
    model_name = body.model or config.MODEL
    check_model(model_name)
    try:
        return traced("lc-agent", body.goal, lambda cb: run_lc_agent(body.goal, model_name, cb))
    except Exception as error:
        # Reached only if the main model AND all backups failed.
        raise HTTPException(502, f"All models failed: {error}") from error


# LangGraph agent: the loop drawn as a graph, with memory per thread_id.
@app.post("/graph-agent")
def graph_agent(body: GraphGoal):
    """Same agent as a LangGraph graph. Remembers the conversation (thread_id)."""
    model_name = body.model or config.MODEL
    check_model(model_name)
    try:
        return traced(
            "graph-agent",
            body.goal,
            lambda cb: run_graph_agent(body.goal, model_name, body.thread_id, cb),
        )
    except Exception as error:
        raise HTTPException(502, f"All models failed: {error}") from error


@app.get("/graph")
def graph():
    """The agent's graph as a Mermaid diagram (paste into https://mermaid.live)."""
    return {"mermaid": draw_graph()}


# Topic 1 - Human-in-the-loop: risky tools (send_email) wait for your approval.
@app.post("/hitl-agent")
def hitl_agent(body: GraphGoal):
    """Like /graph-agent, but pauses before risky actions (e.g. sending an email)."""
    model_name = body.model or config.MODEL
    check_model(model_name)
    return run_hitl_agent(body.goal, model_name, body.thread_id)


@app.post("/hitl-agent/resume")
def hitl_resume(body: Decision):
    """Approve or reject the paused action, using the thread_id you got."""
    if not is_waiting(body.thread_id):
        raise HTTPException(404, "Nothing is waiting for approval on this thread_id.")
    return resume_hitl_agent(body.thread_id, body.decision, body.model or config.MODEL)


# Topic 2 - Persistent memory: conversations are saved in data/memory.sqlite.
@app.get("/threads")
def threads():
    """All saved conversations (from /graph-agent and /hitl-agent)."""
    return {"threads": list_threads()}


@app.get("/threads/{thread_id}")
def thread_messages(thread_id: str):
    """Every saved message of one conversation."""
    messages = get_messages(thread_id)
    if not messages:
        raise HTTPException(404, "No conversation with this thread_id.")
    return {"thread_id": thread_id, "messages": messages}


@app.delete("/threads/{thread_id}")
def forget_thread(thread_id: str):
    """Delete one conversation for good."""
    delete_thread(thread_id)
    return {"deleted": thread_id}


# Topic 3 - Structured output: answers come back as typed JSON, not free text.
# response_model=... also shows the exact output shape on the /docs page.
@app.post("/extract", response_model=SupportTicket)
def extract(body: ExtractRequest):
    """Turn a messy customer message into a clean support ticket."""
    if body.method == "sdk":
        return extract_ticket_sdk(body.text)
    model_name = body.model or config.MODEL
    check_model(model_name)
    return extract_ticket(body.text, model_name)


@app.post("/weather-report", response_model=WeatherReport)
def weather_report(body: LCGoal):
    """An agent that uses tools, then answers as a WeatherReport object."""
    model_name = body.model or config.MODEL
    check_model(model_name)
    return run_weather_report(body.goal, model_name)


# Topic 4 - Streaming: send events as they happen, using Server-Sent Events (SSE).
# SSE format = lines of "data: <json>" separated by a blank line. Browsers understand it.
def to_sse(events):
    for event in events:
        yield f"data: {json.dumps(event)}\n\n"


@app.post("/stream/ask")
def stream_ask(body: Question):
    """Stream one answer token by token (Claude, Anthropic SDK). Try it with curl -N."""
    return StreamingResponse(to_sse(stream_answer(body.question)), media_type="text/event-stream")


@app.post("/stream/agent")
def stream_agent(body: GraphGoal):
    """Stream a whole agent run: tool calls, tool results, then the answer's tokens."""
    model_name = body.model or config.MODEL
    check_model(model_name)
    events = stream_graph_agent(body.goal, model_name, body.thread_id)
    return StreamingResponse(to_sse(events), media_type="text/event-stream")


@app.get("/stream-demo")
def stream_demo():
    """A small web page that shows /stream/agent live. Open it in your browser."""
    return FileResponse(Path(__file__).parent / "static" / "stream.html")


# Topic 5 - Planning: write a plan first, then do it step by step, then answer.
@app.post("/plan-agent")
def plan_agent(body: LCGoal):
    """Plan-and-execute agent. Returns the plan, each step's result, and the answer."""
    model_name = body.model or config.MODEL
    check_model(model_name)
    try:
        return traced("plan-agent", body.goal, lambda cb: run_plan_agent(body.goal, model_name, cb))
    except Exception as error:
        raise HTTPException(502, f"Plan agent failed: {error}") from error


@app.get("/plan-graph")
def plan_graph():
    """The plan-and-execute graph as a Mermaid diagram."""
    return {"mermaid": draw_plan_graph()}


# Topic 6 - RAG: answer questions from our own documents (knowledge/ folder).
@app.post("/rag/ingest")
def rag_ingest():
    """Read knowledge/, split, embed and store in Qdrant. Run again after changing the files."""
    return build_index()


@app.post("/rag/search")
def rag_search(body: SearchRequest):
    """Only the retrieval step: the chunks closest in meaning to your query."""
    return {"query": body.query, "results": search(body.query, body.k)}


@app.post("/rag/ask")
def rag_ask(body: RagQuestion):
    """Ask about SkyNest Air. mode "classic" = search then answer; "agent" = agent decides."""
    model_name = body.model or config.MODEL
    check_model(model_name)
    if body.mode == "classic":
        return traced(
            "rag-classic",
            body.question,
            lambda cb: rag_answer(body.question, model_name, callbacks=cb),
        )
    return traced(
        "rag-agent", body.question, lambda cb: run_rag_agent(body.question, model_name, cb)
    )


# Topic 7 - Multi-agent: a supervisor sends work to specialist agents.
@app.post("/team")
def team(body: LCGoal):
    """A supervisor delegates to a policy expert and a weather expert, then a writer answers."""
    model_name = body.model or config.MODEL
    check_model(model_name)
    try:
        return traced("team", body.goal, lambda cb: run_team(body.goal, model_name, cb))
    except Exception as error:
        raise HTTPException(502, f"Team failed: {error}") from error


@app.get("/team-graph")
def team_graph():
    """The team's graph as a Mermaid diagram."""
    return {"mermaid": draw_team_graph()}


# Topic 8 - MCP: the agent gets its tools from an MCP server (mcp_servers/skynest_server.py).
# These are `async def` because talking to the MCP server is async.
@app.get("/mcp/tools")
async def mcp_tools():
    """The tools our MCP server offers (asked over the MCP protocol)."""
    return {"tools": await list_mcp_tools()}


@app.post("/mcp-agent")
async def mcp_agent(body: LCGoal):
    """An agent whose tools all come from the MCP server."""
    model_name = body.model or config.MODEL
    check_model(model_name)
    try:
        return await run_mcp_agent(body.goal, model_name)
    except Exception as error:
        raise HTTPException(502, f"MCP agent failed: {error}") from error


# Topic 9 - Observability: every traced run is saved (data/traces.sqlite).
@app.get("/traces")
def traces(limit: int = 20):
    """Recent runs: time, model calls, tool calls, tokens, cost."""
    return {"traces": list_traces(limit)}


@app.get("/traces/{trace_id}")
def trace_detail(trace_id: str):
    """One run's full timeline: every model call and tool call, in order."""
    trace = get_trace(trace_id)
    if trace is None:
        raise HTTPException(404, "No trace with this id.")
    return trace


@app.get("/traces-ui")
def traces_ui():
    """A small web page to browse traces as timelines."""
    return FileResponse(Path(__file__).parent / "static" / "traces.html")


# Topic 10 - Evals: score the agents on fixed test cases (evals/datasets/).
@app.get("/evals/suites")
def eval_suites():
    """The eval suites you can run."""
    return {"suites": list(SUITES)}


@app.post("/evals/run")
def eval_run(body: EvalRequest):
    """Run one suite and return the score plus every case. Costs a little (except retrieval)."""
    model_name = body.model or config.MODEL
    check_model(model_name)
    return run_suite(body.suite, model_name)


# Topic 11 - Guardrails: rate limit → hide PII → check input → agent → hide PII in output.
limiter = RateLimiter(config.RATE_LIMIT_PER_MINUTE)


@app.post("/safe-agent")
def safe_agent(body: LCGoal, request: Request):
    """The RAG support agent, wrapped in guardrails. Try a prompt injection!"""
    if not limiter.allow(caller_id(request)):
        raise HTTPException(429, f"Too many requests: max {config.RATE_LIMIT_PER_MINUTE} a minute.")
    model_name = body.model or config.MODEL
    check_model(model_name)

    def run(clean_goal):
        return traced(
            "safe-agent", clean_goal, lambda cb: run_rag_agent(clean_goal, model_name, cb)
        )

    return guarded(body.goal, run, model_name)
