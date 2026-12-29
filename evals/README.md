# Evals (Topic 10)

- `datasets/`: test cases (one JSON object per line). Add a line to add a test.
- `results/`: reports from each run (git-ignored).

Run: `PYTHONPATH=src uv run python -m evaluation.run <suite> [model]` with suite = retrieval, rag, extraction, routing, guardrails or all.
