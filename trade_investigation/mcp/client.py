"""MCP Client for the Trade Investigation System.

Connects to the MCP server (via stdio or SSE) and provides:
  - A programmatic Python client (TradeInvestigationClient)
  - An interactive CLI demo

Usage (interactive CLI):
    python -m trade_investigation.mcp.client

Usage (programmatic):
    from trade_investigation.mcp.client import TradeInvestigationClient
    import asyncio

    async def main():
        async with TradeInvestigationClient.connect_stdio() as client:
            result = await client.submit_investigation(
                "Trade TRD-20240315-001 has not settled."
            )
            print(result)

    asyncio.run(main())
"""

from __future__ import annotations

import asyncio
import json
import sys
from contextlib import asynccontextmanager
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.sse import sse_client


class TradeInvestigationClient:
    """High-level async client wrapping the MCP session."""

    def __init__(self, session: ClientSession) -> None:
        self._session = session

    # ── Factory constructors ─────────────────────────────────────────────────

    @classmethod
    @asynccontextmanager
    async def connect_stdio(cls, server_script: str = "run_mcp_server.py"):
        """Connect to the MCP server via stdio (spawns server as subprocess).

        Args:
            server_script: Path to the server entry-point script.
        """
        params = StdioServerParameters(
            command=sys.executable,
            args=[server_script],
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                yield cls(session)

    @classmethod
    @asynccontextmanager
    async def connect_sse(cls, url: str = "http://localhost:8080/sse"):
        """Connect to the MCP server via SSE (connects to running HTTP server).

        Args:
            url: SSE endpoint URL of the running MCP server.
        """
        async with sse_client(url) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                yield cls(session)

    # ── Tool calls ────────────────────────────────────────────────────────────

    async def submit_investigation(self, query: str, source: str = "mcp") -> dict:
        """Submit a trade query and return investigation results."""
        result = await self._session.call_tool(
            "submit_investigation",
            arguments={"query": query, "source": source},
        )
        return json.loads(result.content[0].text)

    async def get_case(self, case_id: str) -> dict:
        """Get full case details."""
        result = await self._session.call_tool(
            "get_case",
            arguments={"case_id": case_id},
        )
        return json.loads(result.content[0].text)

    async def list_cases(self, status: str = "") -> list[dict]:
        """List all cases, optionally filtered by status."""
        result = await self._session.call_tool(
            "list_cases",
            arguments={"status": status},
        )
        return json.loads(result.content[0].text)

    async def review_case(
        self,
        case_id: str,
        approved: bool,
        reviewer_id: str = "mcp_reviewer",
        reviewer_notes: str = "",
    ) -> dict:
        """Approve or reject a pending review case."""
        result = await self._session.call_tool(
            "review_case",
            arguments={
                "case_id": case_id,
                "approved": approved,
                "reviewer_id": reviewer_id,
                "reviewer_notes": reviewer_notes,
            },
        )
        return json.loads(result.content[0].text)

    async def classify_trade_event(
        self,
        booked: bool = False,
        confirmed: bool = False,
        settled: bool = False,
        reconciled: bool = False,
        disputed: bool = False,
    ) -> dict:
        """Classify trade lifecycle stage."""
        result = await self._session.call_tool(
            "classify_trade_event_tool",
            arguments={
                "booked": booked,
                "confirmed": confirmed,
                "settled": settled,
                "reconciled": reconciled,
                "disputed": disputed,
            },
        )
        return json.loads(result.content[0].text)

    async def query_booking_system(self, trade_id: str) -> dict:
        """Query trade booking system (Source 1)."""
        result = await self._session.call_tool(
            "query_booking_system",
            arguments={"trade_id": trade_id},
        )
        return json.loads(result.content[0].text)

    async def query_settlement_system(self, trade_id: str) -> dict:
        """Query settlement system (Source 2)."""
        result = await self._session.call_tool(
            "query_settlement_system",
            arguments={"trade_id": trade_id},
        )
        return json.loads(result.content[0].text)

    async def query_counterparty_data(self, counterparty: str) -> dict:
        """Query counterparty reference data (Source 3)."""
        result = await self._session.call_tool(
            "query_counterparty_data",
            arguments={"counterparty": counterparty},
        )
        return json.loads(result.content[0].text)

    async def generate_email_draft(self, case_id: str) -> str:
        """Generate client-facing email draft for a case."""
        result = await self._session.call_tool(
            "generate_email_draft",
            arguments={"case_id": case_id},
        )
        return result.content[0].text

    # ── Resource reads ────────────────────────────────────────────────────────

    async def read_all_cases(self) -> list[dict]:
        """Read trade://cases resource."""
        result = await self._session.read_resource("trade://cases")
        return json.loads(result.contents[0].text)

    async def read_case_resource(self, case_id: str) -> dict:
        """Read trade://cases/{case_id} resource."""
        result = await self._session.read_resource(f"trade://cases/{case_id}")
        return json.loads(result.contents[0].text)

    async def read_taxonomy(self) -> dict:
        """Read trade://taxonomy resource."""
        result = await self._session.read_resource("trade://taxonomy")
        return json.loads(result.contents[0].text)

    async def read_pending_reviews(self) -> list[dict]:
        """Read trade://pending-reviews resource."""
        result = await self._session.read_resource("trade://pending-reviews")
        return json.loads(result.contents[0].text)

    # ── Server introspection ─────────────────────────────────────────────────

    async def list_tools(self) -> list[str]:
        """Return names of all tools available on the server."""
        tools = await self._session.list_tools()
        return [t.name for t in tools.tools]

    async def list_resources(self) -> list[str]:
        """Return URIs of all resources available on the server."""
        resources = await self._session.list_resources()
        return [str(r.uri) for r in resources.resources]

    async def list_prompts(self) -> list[str]:
        """Return names of all prompts available on the server."""
        prompts = await self._session.list_prompts()
        return [p.name for p in prompts.prompts]

    async def get_prompt(self, name: str, **kwargs) -> str:
        """Render a server-side prompt template."""
        result = await self._session.get_prompt(name, arguments=kwargs)
        return result.messages[0].content.text


# ===========================================================================
# Interactive CLI demo
# ===========================================================================

def _print_section(title: str) -> None:
    print(f"\n{'═' * 60}")
    print(f"  {title}")
    print('═' * 60)


def _print_json(data: Any) -> None:
    if isinstance(data, (dict, list)):
        print(json.dumps(data, indent=2))
    else:
        print(data)


async def run_demo(server_script: str = "run_mcp_server.py") -> None:
    """Run an interactive demonstration of the MCP client."""
    print("\n🔌 Trade Investigation MCP Client — Demo")
    print("Connecting to MCP server via stdio...")

    async with TradeInvestigationClient.connect_stdio(server_script) as client:

        # 1 ── Server capabilities
        _print_section("Server Capabilities")
        tools = await client.list_tools()
        resources = await client.list_resources()
        prompts = await client.list_prompts()
        print(f"Tools ({len(tools)}):     {', '.join(tools)}")
        print(f"Resources ({len(resources)}): {', '.join(resources)}")
        print(f"Prompts ({len(prompts)}):   {', '.join(prompts)}")

        # 2 ── Taxonomy resource
        _print_section("Trade Lifecycle Taxonomy (resource)")
        taxonomy = await client.read_taxonomy()
        for stage in taxonomy["stages"]:
            print(f"  {stage['order']}. {stage['stage']:18s} — {stage['description']}")

        # 3 ── Classify a trade event
        _print_section("Classify Trade Event (tool)")
        classification = await client.classify_trade_event(
            booked=True, confirmed=True, settled=False, disputed=True
        )
        _print_json(classification)

        # 4 ── Query data sources
        _print_section("Query Booking System — TRD-20240315-001")
        booking = await client.query_booking_system("TRD-20240315-001")
        _print_json(booking)

        _print_section("Query Settlement System — TRD-20240315-001")
        settlement = await client.query_settlement_system("TRD-20240315-001")
        _print_json(settlement)

        _print_section("Query Counterparty Data — ABC Corp")
        counterparty = await client.query_counterparty_data("ABC Corp")
        _print_json(counterparty)

        # 5 ── Submit an investigation
        _print_section("Submit Investigation (tool)")
        query = (
            "Client ABC Corp reports trade TRD-20240315-001 (EUR/USD FX Forward, "
            "USD 1,000,000, booked 15 March 2024) has not settled. Please investigate."
        )
        print(f"Query: {query}\n")
        result = await client.submit_investigation(query)
        _print_json(result)
        case_id = result["case_id"]

        # 6 ── Get full case details
        _print_section(f"Get Case Details — {case_id}")
        case = await client.get_case(case_id)
        _print_json({k: v for k, v in case.items() if k != "email_draft"})

        # 7 ── Email draft
        _print_section(f"Email Draft — {case_id}")
        email = await client.generate_email_draft(case_id)
        print(email)

        # 8 ── Submit a confirmation mismatch (will trigger human review)
        _print_section("Submit Confirmation Mismatch (triggers human review)")
        review_result = await client.submit_investigation(
            "Trade TRD-20240320-002 with XYZ Bank has not been confirmed. "
            "Counterparty confirmation is missing. Please investigate."
        )
        _print_json(review_result)
        review_case_id = review_result["case_id"]

        # 9 ── Review the pending case
        if review_result.get("requires_human_review"):
            _print_section(f"Pending Review Queue")
            pending = await client.read_pending_reviews()
            _print_json(pending)

            _print_section(f"Approve Case — {review_case_id}")
            decision = await client.review_case(
                case_id=review_case_id,
                approved=True,
                reviewer_id="alice.smith",
                reviewer_notes="Verified with counterparty — confirmation was delayed in SWIFT.",
            )
            _print_json(decision)

        # 10 ── List all cases
        _print_section("All Cases (resource)")
        all_cases = await client.read_all_cases()
        _print_json(all_cases)

        # 11 ── Render investigation prompt
        _print_section("Rendered Prompt — investigate_trade")
        prompt_text = await client.get_prompt(
            "investigate_trade",
            trade_id="TRD-20240301-003",
            query="Client DEF Capital reports a GBP IRS trade needs clarification.",
        )
        print(prompt_text)

    print("\n✅ MCP demo complete.")


if __name__ == "__main__":
    server_script = sys.argv[1] if len(sys.argv) > 1 else "run_mcp_server.py"
    asyncio.run(run_demo(server_script))
