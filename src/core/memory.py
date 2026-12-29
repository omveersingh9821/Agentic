# Topic 2: Persistent memory.
# One shared "checkpointer" that saves every conversation to a SQLite file,
# so conversations (and paused approvals) survive a server restart.
#
#   graph step runs → checkpointer saves the state → data/memory.sqlite
#   next request with the same thread_id → state is loaded back
#
# Before (Topic 0/1) we used InMemorySaver: same idea, but stored in RAM.

import sqlite3
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver

from core import config

# Make sure the folder exists (e.g. data/), unless we're using RAM only.
if config.MEMORY_DB != ":memory:":
    Path(config.MEMORY_DB).parent.mkdir(parents=True, exist_ok=True)

# check_same_thread=False: FastAPI handles requests on several threads,
# and they all share this one connection (SqliteSaver locks it for us).
connection = sqlite3.connect(config.MEMORY_DB, check_same_thread=False)

# Every agent with memory uses this same object.
memory = SqliteSaver(connection)
memory.setup()  # creates the tables the first time


def list_threads():
    """All saved conversation ids."""
    rows = connection.execute("SELECT DISTINCT thread_id FROM checkpoints").fetchall()
    return [row[0] for row in rows]


def get_messages(thread_id):
    """The saved messages of one conversation, as simple dicts. [] if unknown."""
    saved = memory.get_tuple({"configurable": {"thread_id": thread_id}})
    if saved is None:
        return []
    messages = saved.checkpoint["channel_values"].get("messages", [])

    result = []
    for m in messages:
        content = m.text
        # A model message with no text is the model asking for tools: show which ones.
        if m.type == "ai" and not content and m.tool_calls:
            content = "[asks for tools: " + ", ".join(c["name"] for c in m.tool_calls) + "]"
        result.append({"role": m.type, "content": content})
    return result


def delete_thread(thread_id):
    """Forget one conversation completely."""
    memory.delete_thread(thread_id)
