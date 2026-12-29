# Runs before any test file is imported.
import os

# Tests keep conversations in RAM, so they never touch data/memory.sqlite.
os.environ["AGENTIC_MEMORY_DB"] = ":memory:"

# Tests use a temporary in-RAM Qdrant, never the real cloud database.
os.environ["QDRANT_URL"] = ":memory:"
