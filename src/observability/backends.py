# Topic 9: tracing backends you can switch on/off from .env (AGENTIC_TRACING).
#
#   AGENTIC_TRACING=local              → only our own tracer
#   AGENTIC_TRACING=local,langfuse     → ours + Langfuse cloud
#   AGENTIC_TRACING=langsmith          → only LangSmith
#
# Every backend does the same 2 things:
#   start(name, user_input) → a LangChain callback handler (it listens to every step)
#   end(output, error)      → close the run (and return a summary, if it has one)
#
# Adding a new provider tomorrow = one new class + one line in BACKENDS. Agents never change.

import logging
import os

from observability.tracer import Tracer

log = logging.getLogger("agentic.tracing")


class LocalBackend:
    """Our own tracer: SQLite + /traces-ui. Returns the summary shown in API replies."""

    def start(self, name, user_input):
        self.tracer = Tracer(name, user_input)
        return self.tracer

    def end(self, output=None, error=None):
        return self.tracer.finish(error=error)


_langfuse = None  # one Langfuse client for the whole app


def get_langfuse():
    """Create the Langfuse client once. Reads LANGFUSE_PUBLIC_KEY / SECRET_KEY / BASE_URL."""
    global _langfuse
    if _langfuse is None:
        from langfuse import Langfuse
        from langfuse.span_filter import is_default_export_span

        def should_export(span):
            # The Anthropic SDK also reports each API call on its own. LangChain's callback
            # already records the same call, so skip the SDK's copy (no duplicates).
            scope = span.instrumentation_scope.name if span.instrumentation_scope else ""
            return is_default_export_span(span) and not scope.startswith("com.anthropic.sdk")

        _langfuse = Langfuse(should_export_span=should_export)
    return _langfuse


class LangfuseBackend:
    """Langfuse cloud. Every model and tool step is nested under one named run."""

    def start(self, name, user_input):
        from langfuse.langchain import CallbackHandler

        self.client = get_langfuse()
        # One named "agent" observation per run; every model/tool step is nested inside it.
        self.context = self.client.start_as_current_observation(
            name=name, as_type="agent", input=user_input
        )
        self.observation = self.context.__enter__()
        return CallbackHandler()

    def end(self, output=None, error=None):
        if error:
            self.observation.update(level="ERROR", status_message=error)
        else:
            self.observation.update(output=output)
        self.context.__exit__(None, None, None)
        return None  # summaries come from the local backend; Langfuse shows its own UI


class LangSmithBackend:
    """LangSmith. Reads LANGSMITH_API_KEY (and optional LANGSMITH_PROJECT)."""

    def start(self, name, user_input):
        from langchain_core.tracers import LangChainTracer

        return LangChainTracer(project_name=os.getenv("LANGSMITH_PROJECT", "agentic"))

    def end(self, output=None, error=None):
        return None


BACKENDS = {"local": LocalBackend, "langfuse": LangfuseBackend, "langsmith": LangSmithBackend}


class TraceSession:
    """Runs every backend listed in AGENTIC_TRACING for one agent run.

    session = TraceSession(["local", "langfuse"], "team", question)
    agent.invoke(..., config={"callbacks": session.callbacks})
    summary = session.end(output=answer)
    """

    def __init__(self, backend_names, name, user_input):
        self.active = []
        self.callbacks = []
        for backend_name in backend_names:
            if backend_name not in BACKENDS:
                log.warning("Unknown tracing backend %r (known: %s)", backend_name, list(BACKENDS))
                continue
            backend = BACKENDS[backend_name]()
            try:
                self.callbacks.append(backend.start(name, user_input))
                self.active.append(backend)
            except Exception as error:  # tracing must NEVER break the agent
                log.warning("Tracing backend %r failed to start: %s", backend_name, error)

    def end(self, output=None, error=None):
        """Close every backend. Returns the local summary (or None if local is off)."""
        summary = None
        for backend in self.active:
            try:
                result = backend.end(output=output, error=error)
                summary = summary or result
            except Exception as failure:
                log.warning("Tracing backend failed to finish: %s", failure)
        return summary
