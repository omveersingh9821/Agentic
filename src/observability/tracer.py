# Topic 9: a tracer that records everything an agent does.
# LangChain calls "callback" methods at every step: model starts/ends, tool starts/ends,
# errors. We listen to those and write down a timeline:
#
#   trace 3f2a…  "London with my dog…"                        total 27.1 s, $0.031
#     ├─ model  claude-opus-5-5   2.1 s   in 812 / out 95 tokens   $0.0051
#     ├─ tool   search_docs       0.9 s   "dogs and cats up to 8 kg…"
#     ├─ model  claude-opus-5-5   3.4 s   in 1630 / out 210 tokens $0.0107
#     └─ ...
#
# Usage:  tracer = Tracer("team", question)
#         agent.invoke(..., config={"callbacks": [tracer]})   # every nested step is recorded
#         tracer.finish()                                       # saves it, returns the summary

import logging
import time
import uuid

from langchain_core.callbacks import BaseCallbackHandler

from observability.pricing import estimate_cost
from observability.store import save_trace

log = logging.getLogger("agentic.trace")


class Tracer(BaseCallbackHandler):
    def __init__(self, name, user_input):
        self.trace_id = str(uuid.uuid4())[:8]
        self.name = name  # which agent / endpoint
        self.user_input = user_input
        self.started = time.time()
        self.events = []  # the timeline: one dict per model call or tool call
        self._open = {}  # run_id → (start time, partial event), for steps still running

    # --- helpers ---
    def _start(self, run_id, event):
        self._open[run_id] = (time.time(), event)

    def _end(self, run_id, **extra):
        started, event = self._open.pop(run_id, (time.time(), {"type": "unknown"}))
        event.update(extra)
        event["ms"] = round((time.time() - started) * 1000)
        event["at_ms"] = round((started - self.started) * 1000)  # when it began, in the run
        self.events.append(event)
        log.info("[trace %s] %s", self.trace_id, event)

    # --- model calls ---
    def on_chat_model_start(self, serialized, messages, *, run_id, metadata=None, **kwargs):
        model = (metadata or {}).get("ls_model_name", "unknown")
        self._start(run_id, {"type": "model", "name": model})

    def on_llm_end(self, response, *, run_id, **kwargs):
        message = response.generations[0][0].message
        usage = getattr(message, "usage_metadata", None) or {}
        tokens_in = usage.get("input_tokens", 0)
        tokens_out = usage.get("output_tokens", 0)
        model = self._open.get(run_id, (0, {}))[1].get("name")
        self._end(
            run_id,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cost=estimate_cost(model, tokens_in, tokens_out),
        )

    def on_llm_error(self, error, *, run_id, **kwargs):
        self._end(run_id, error=str(error)[:300])

    # --- tool calls ---
    def on_tool_start(self, serialized, input_str, *, run_id, **kwargs):
        self._start(run_id, {"type": "tool", "name": serialized.get("name"), "input": input_str})

    def on_tool_end(self, output, *, run_id, **kwargs):
        text = getattr(output, "content", output)  # tools may return a message or a string
        self._end(run_id, output=str(text)[:300])

    def on_tool_error(self, error, *, run_id, **kwargs):
        self._end(run_id, error=str(error)[:300])

    # --- the end of the run ---
    def finish(self, error=None):
        """Add up totals, save the trace, and return the summary."""
        models = [e for e in self.events if e["type"] == "model"]
        costs = [e["cost"] for e in models if e.get("cost") is not None]
        trace = {
            "trace_id": self.trace_id,
            "name": self.name,
            "input": self.user_input,
            "total_ms": round((time.time() - self.started) * 1000),
            "model_calls": len(models),
            "tool_calls": sum(1 for e in self.events if e["type"] == "tool"),
            "tokens_in": sum(e.get("tokens_in", 0) for e in models),
            "tokens_out": sum(e.get("tokens_out", 0) for e in models),
            # Only a total if every model's price is known; otherwise None (not a guess).
            "cost_usd": round(sum(costs), 5) if costs and len(costs) == len(models) else None,
            "error": error,
            "events": sorted(self.events, key=lambda e: e["at_ms"]),
        }
        save_trace(trace)
        return trace
