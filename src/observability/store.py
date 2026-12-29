# Topic 9: keep traces in a small SQLite database, so we can look at them later.
# One row per run (summary columns + the full timeline as JSON).

import json
import sqlite3
from pathlib import Path

from core import config

if config.TRACES_DB != ":memory:":
    Path(config.TRACES_DB).parent.mkdir(parents=True, exist_ok=True)

connection = sqlite3.connect(config.TRACES_DB, check_same_thread=False)
connection.execute(
    """CREATE TABLE IF NOT EXISTS traces (
        trace_id TEXT PRIMARY KEY, created TEXT DEFAULT CURRENT_TIMESTAMP,
        name TEXT, input TEXT, total_ms INTEGER, model_calls INTEGER, tool_calls INTEGER,
        tokens_in INTEGER, tokens_out INTEGER, cost_usd REAL, error TEXT, events TEXT)"""
)

SUMMARY_COLUMNS = [
    "trace_id", "created", "name", "input", "total_ms", "model_calls",
    "tool_calls", "tokens_in", "tokens_out", "cost_usd", "error",
]  # fmt: skip


def save_trace(trace):
    connection.execute(
        "INSERT INTO traces (trace_id, name, input, total_ms, model_calls, tool_calls, "
        "tokens_in, tokens_out, cost_usd, error, events) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (
            trace["trace_id"],
            trace["name"],
            trace["input"],
            trace["total_ms"],
            trace["model_calls"],
            trace["tool_calls"],
            trace["tokens_in"],
            trace["tokens_out"],
            trace["cost_usd"],
            trace["error"],
            json.dumps(trace["events"]),
        ),  # fmt: skip
    )
    connection.commit()


def list_traces(limit=20):
    """The most recent runs, newest first (summary only)."""
    rows = connection.execute(
        f"SELECT {', '.join(SUMMARY_COLUMNS)} FROM traces ORDER BY created DESC, rowid DESC "
        "LIMIT ?",
        (limit,),
    ).fetchall()
    return [dict(zip(SUMMARY_COLUMNS, row, strict=True)) for row in rows]


def get_trace(trace_id):
    """One run with its full timeline, or None."""
    row = connection.execute(
        f"SELECT {', '.join(SUMMARY_COLUMNS)}, events FROM traces WHERE trace_id = ?",
        (trace_id,),
    ).fetchone()
    if row is None:
        return None
    trace = dict(zip(SUMMARY_COLUMNS, row[:-1], strict=True))
    trace["events"] = json.loads(row[-1])
    return trace
