"""
Entity Resolver node.

Uses MCP tools (lookup_trade, lookup_counterparty, search_trades_by_criteria)
to resolve extracted entities to canonical system records.
Sets entity_resolution_confidence and needs_human_review flag.
"""

from __future__ import annotations

from trade_investigator.nodes._mcp_client import call_mcp_tool, call_mcp_tools_batch
from trade_investigator.state import TradeInvestigationState


async def entity_resolver_node(state: TradeInvestigationState) -> dict:
    """Resolve extracted entities to canonical trade/counterparty records."""

    entities = state.get("extracted_entities", {})
    human_feedback = state.get("human_feedback", "")
    resolved: dict = {}
    confidence_scores: list[float] = []

    # --- Resolve Trade ---
    trade_id = entities.get("trade_id")
    isin = entities.get("isin")
    counterparty_name = entities.get("counterparty_name")

    if trade_id:
        trade_data = await call_mcp_tool("lookup_trade", {"trade_id": trade_id})
        if "error" not in trade_data:
            resolved["trade"] = trade_data
            confidence_scores.append(0.95)
        else:
            # Try searching by criteria
            search_args: dict = {}
            if counterparty_name:
                search_args["counterparty_name"] = counterparty_name
            if isin:
                search_args["isin"] = isin
            if entities.get("trade_date"):
                search_args["from_date"] = entities["trade_date"]
                search_args["to_date"] = entities["trade_date"]

            search_result = await call_mcp_tool("search_trades_by_criteria", search_args)
            trades = search_result.get("trades", [])
            if trades:
                resolved["trade"] = trades[0]
                resolved["trade_search_matches"] = len(trades)
                confidence_scores.append(0.65 if len(trades) > 1 else 0.80)
            else:
                resolved["trade"] = None
                confidence_scores.append(0.20)
    elif isin:
        search_result = await call_mcp_tool("search_trades_by_criteria", {"isin": isin})
        trades = search_result.get("trades", [])
        if trades:
            resolved["trade"] = trades[0]
            confidence_scores.append(0.80)
        else:
            resolved["trade"] = None
            confidence_scores.append(0.20)
    else:
        # No trade ID — search by counterparty + date
        search_args = {}
        if counterparty_name:
            search_args["counterparty_name"] = counterparty_name
        if entities.get("trade_date"):
            search_args["from_date"] = entities["trade_date"]
            search_args["to_date"] = entities["trade_date"]
        if search_args:
            search_result = await call_mcp_tool("search_trades_by_criteria", search_args)
            trades = search_result.get("trades", [])
            if trades:
                resolved["trade"] = trades[0]
                confidence_scores.append(0.55 if len(trades) > 1 else 0.75)
            else:
                resolved["trade"] = None
                confidence_scores.append(0.15)
        else:
            resolved["trade"] = None
            confidence_scores.append(0.10)

    # --- Resolve Counterparty ---
    if counterparty_name:
        cp_data = await call_mcp_tool("lookup_counterparty", {"name_or_id": counterparty_name})
        if "error" not in cp_data:
            resolved["counterparty"] = cp_data
            confidence_scores.append(0.90)
        else:
            resolved["counterparty"] = None
            confidence_scores.append(0.20)

    # --- Apply human feedback ---
    if human_feedback:
        # Human may have clarified trade ID or counterparty
        if "trade_id:" in human_feedback.lower() or "trd-" in human_feedback.lower():
            import re
            match = re.search(r"TRD-\d{4}-\d{5}", human_feedback, re.IGNORECASE)
            if match:
                corrected_trade_id = match.group(0).upper()
                trade_data = await call_mcp_tool("lookup_trade", {"trade_id": corrected_trade_id})
                if "error" not in trade_data:
                    resolved["trade"] = trade_data
                    resolved["human_corrected"] = True
                    confidence_scores.append(0.98)

    # --- Compute overall confidence ---
    overall_confidence = sum(confidence_scores) / len(confidence_scores) if confidence_scores else 0.0
    needs_review = overall_confidence < 0.70 and not human_feedback

    return {
        "resolved_entities": resolved,
        "entity_resolution_confidence": round(overall_confidence, 3),
        "needs_human_review": needs_review,
    }
