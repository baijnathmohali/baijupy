"""
Evidence Collector node.

Gathers evidence from MCP data sources based on the investigation plan and resolved entities.
Calls multiple MCP tools: lifecycle events, settlement status, positions, trade search.
"""

from __future__ import annotations

from trade_investigator.nodes._mcp_client import call_mcp_tool, call_mcp_tools_batch
from trade_investigator.state import TradeInvestigationState


async def evidence_collector_node(state: TradeInvestigationState) -> dict:
    """Collect evidence from MCP tools based on resolved entities."""

    resolved = state.get("resolved_entities", {})
    trade = resolved.get("trade") or {}
    trade_id = trade.get("trade_id")
    dispute_category = state.get("dispute_category", "")
    evidence: list[dict] = []

    if not trade_id:
        evidence.append({
            "source": "system",
            "note": "No trade ID could be resolved. Evidence collection limited.",
        })
        return {"evidence": evidence}

    # Always collect: lifecycle events + settlement status
    batch_calls: list[tuple[str, dict]] = [
        ("get_trade_lifecycle_events", {"trade_id": trade_id}),
        ("check_settlement_status", {"trade_id": trade_id}),
    ]

    # Dispute-specific extra calls
    if dispute_category in ("settlement_failure", "price_mismatch", "quantity_dispute"):
        # Get counterparty's other recent trades for comparison
        cp_name = trade.get("counterparty_name", "")
        if cp_name:
            batch_calls.append(
                ("search_trades_by_criteria", {"counterparty_name": cp_name, "from_date": trade.get("trade_date", "")})
            )

    if dispute_category in ("settlement_failure",):
        # Check our nostro account position
        our_account = trade.get("our_account", "")
        if our_account:
            batch_calls.append(("get_position_data", {"account_or_currency": our_account}))

        # Also check currency position
        settlement_currency = trade.get("settlement_currency", "")
        if settlement_currency:
            batch_calls.append(("get_position_data", {"account_or_currency": settlement_currency}))

    # Execute all calls in one MCP session
    results = await call_mcp_tools_batch(batch_calls)

    for item in results:
        evidence.append({
            "tool": item["tool"],
            "data": item["result"],
        })

    # Add trade details as evidence
    evidence.append({
        "tool": "lookup_trade",
        "data": trade,
    })

    return {"evidence": evidence}
