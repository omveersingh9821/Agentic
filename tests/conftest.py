# Runs before any test file is imported.
import os

# Tests keep conversations in RAM, so they never touch data/memory.sqlite.
os.environ["AGENTIC_MEMORY_DB"] = ":memory:"
