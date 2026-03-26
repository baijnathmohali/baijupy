"""MCP Server entry point.

Runs the Trade Investigation MCP server over stdio transport.
This script is used by:
  - Claude Desktop (configured in claude_desktop_config.json)
  - The MCP client demo (TradeInvestigationClient.connect_stdio)
  - Direct CLI use

Usage:
    python run_mcp_server.py            # stdio (default)
    python run_mcp_server.py --sse      # SSE on port 8080
    python run_mcp_server.py --sse --port 9090
"""

import argparse
import sys

from trade_investigation.mcp.server import run_sse, run_stdio

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Trade Investigation MCP Server")
    parser.add_argument("--sse", action="store_true", help="Use SSE transport instead of stdio")
    parser.add_argument("--host", default="0.0.0.0", help="SSE host (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8080, help="SSE port (default: 8080)")
    args = parser.parse_args()

    if args.sse:
        print(f"Starting MCP server (SSE) on {args.host}:{args.port}", file=sys.stderr)
        run_sse(host=args.host, port=args.port)
    else:
        run_stdio()
