# Topic 8: an agent that gets its tools from an MCP server.
# Our agent doesn't import the tools any more. It CONNECTS to a server, asks
# "what tools do you have?", and uses whatever comes back.
#
#   mcp_agent ──starts──► skynest_server (a separate process)
#             ◄─ list_tools ─ search_policies, get_weather, calculate
#             ── call_tool("get_weather", {"city": "Delhi"}) ──►
#             ◄─ "Weather in Delhi: 32°C, sunny" ─
#
# MCP clients are async (they talk to another process), so these functions are `async`.

import os
import sys
from pathlib import Path

from langchain.agents import create_agent
from langchain_mcp_adapters.client import MultiServerMCPClient

from core import config
from core.models import make_model

PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Which MCP servers to connect to. Add more here (e.g. a GitHub or database server).
SERVERS = {
    "skynest": {
        "transport": "stdio",  # start the server as a child process, talk over stdin/stdout
        "command": sys.executable,  # the same Python as this app
        "args": ["-m", "mcp_servers.skynest_server"],
        "cwd": str(PROJECT_ROOT),
        "env": {**os.environ, "PYTHONPATH": str(PROJECT_ROOT / "src")},
    },
}


def make_client():
    return MultiServerMCPClient(SERVERS)


async def list_mcp_tools():
    """Ask every server which tools it offers."""
    tools = await make_client().get_tools()
    return [{"name": t.name, "description": t.description} for t in tools]


async def run_mcp_agent(goal, model_name=config.MODEL):
    tools = await make_client().get_tools()  # LangChain tools that call the MCP server
    agent = create_agent(
        model=make_model(model_name),
        tools=tools,
        system_prompt="You are SkyNest Air's assistant. Use the tools for policies, weather "
        "and math. Answer only from tool results; name policy source files.",
    )
    result = await agent.ainvoke({"messages": [{"role": "user", "content": goal}]})
    messages = result["messages"]
    calls = [c["name"] for m in messages if m.type == "ai" for c in m.tool_calls]
    return {"model": model_name, "tools_used": calls, "answer": messages[-1].text}
