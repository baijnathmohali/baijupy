"""
Shared MCP client helper used by all nodes.

Starts the MCP server as a subprocess (stdio transport) and calls a single tool,
returning the parsed JSON result.
"""

from __future__ import annotations

import json
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def _get_server_params() -> StdioServerParameters:
    """Return parameters to launch the MCP server subprocess."""
    return StdioServerParameters(
        command=sys.executable,
        args=["-m", "trade_investigator.mcp_server.server"],
        env={**os.environ},
    )


async def call_mcp_tool(tool_name: str, arguments: dict) -> dict:
    """Call a single MCP tool and return the parsed result dict."""
    params = _get_server_params()
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(tool_name, arguments)
            # result.content is a list of TextContent
            if result.content:
                text = result.content[0].text
                try:
                    return json.loads(text)
                except json.JSONDecodeError:
                    return {"raw": text}
            return {}


async def call_mcp_tools_batch(calls: list[tuple[str, dict]]) -> list[dict]:
    """Call multiple MCP tools sequentially within a single session."""
    params = _get_server_params()
    results = []
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            for tool_name, arguments in calls:
                result = await session.call_tool(tool_name, arguments)
                if result.content:
                    text = result.content[0].text
                    try:
                        results.append({"tool": tool_name, "result": json.loads(text)})
                    except json.JSONDecodeError:
                        results.append({"tool": tool_name, "result": {"raw": text}})
                else:
                    results.append({"tool": tool_name, "result": {}})
    return results
