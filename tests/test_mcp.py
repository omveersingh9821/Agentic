import asyncio

from agents.mcp_agent import list_mcp_tools
from mcp_servers.skynest_server import mcp


# 1. Talk to the server object directly (same process, fast).
def test_server_offers_three_tools():
    tools = asyncio.run(mcp.list_tools())
    assert {t.name for t in tools} == {"search_policies", "get_weather", "calculate"}


def test_server_tool_call():
    result = asyncio.run(mcp.call_tool("get_weather", {"city": "Delhi"}))
    assert "32°C" in str(result)


# 2. The real thing: start the server as a separate process and ask over MCP (stdio).
def test_client_lists_tools_over_stdio():
    names = [t["name"] for t in asyncio.run(list_mcp_tools())]
    assert "get_weather" in names
