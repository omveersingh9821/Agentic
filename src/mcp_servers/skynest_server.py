# Topic 8: our own MCP server.
# MCP (Model Context Protocol) = a standard way to offer tools to ANY AI app.
# We write the tools once here; then our agent, Claude Code, Claude Desktop, Cursor, ...
# can all use them without any extra code.
#
#   AI app (MCP client) ◄── MCP protocol (JSON messages over stdio or HTTP) ──► this server
#
# A server can offer three kinds of things:
#   @mcp.tool()      actions the model can call            (search, weather, calculate)
#   @mcp.resource()  read-only data the app can load        (list of policy files)
#   @mcp.prompt()    ready-made prompt templates            (a support reply template)
#
# Run it (it waits for a client on stdin/stdout):
#   PYTHONPATH=src uv run python -m mcp_servers.skynest_server

import logging

from mcp.server.fastmcp import FastMCP

from rag.ingest import load_documents
from rag.retriever import search
from tools.basic import calculate as basic_calculate
from tools.basic import get_weather as basic_get_weather

mcp = FastMCP("skynest", log_level="WARNING")  # name shown to clients; only log problems

# Keep logs quiet: by default every HTTP call (embeddings, Qdrant) would be printed.
logging.getLogger("httpx").setLevel(logging.WARNING)


# --- Tools: the docstring and type hints become the tool's description and schema ---
@mcp.tool()
def search_policies(query: str) -> str:
    """Search SkyNest Air's policy documents (refunds, baggage, pets, NestPoints loyalty)."""
    results = search(query, k=3)
    return "\n\n".join(f"[source: {r['source']}]\n{r['text']}" for r in results)


@mcp.tool()
def get_weather(city: str) -> str:
    """Get the current weather for a city."""
    return basic_get_weather(city)  # an error here is sent back to the client as a tool error


@mcp.tool()
def calculate(operation: str, a: float, b: float) -> str:
    """Do basic math on two numbers. operation: add, subtract, multiply or divide."""
    return basic_calculate(operation, a, b)


# --- Resource: data an app can read (by its URI), not an action ---
@mcp.resource("skynest://policies")
def list_policies() -> str:
    """The names of all SkyNest Air policy documents."""
    return "\n".join(d.metadata["source"] for d in load_documents())


# --- Prompt: a reusable template the user can pick in an app ---
@mcp.prompt()
def support_reply(customer_message: str) -> str:
    """Draft a polite support reply to a customer message."""
    return (
        "You are SkyNest Air support. Use search_policies to check the rules, then write a "
        f"short, polite reply to this customer:\n\n{customer_message}"
    )


if __name__ == "__main__":
    mcp.run()  # default transport = stdio (the client starts us and talks via stdin/stdout)
