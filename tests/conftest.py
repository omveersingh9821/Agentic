# Runs before any test file is imported.
import os

# Tests keep conversations in RAM, so they never touch data/memory.sqlite.
os.environ["AGENTIC_MEMORY_DB"] = ":memory:"

# Tests use a temporary in-RAM Qdrant, never the real cloud database.
os.environ["QDRANT_URL"] = ":memory:"
os.environ["AGENTIC_TRACES_DB"] = ":memory:"
# Tests only use our local tracer; nothing is sent to Langfuse or LangSmith.
os.environ["AGENTIC_TRACING"] = "local"
