"""
Output Generator node.

Formats the final investigation report in Markdown and also produces
a structured JSON summary for the API response.
"""

from __future__ import annotations

from datetime import datetime

from trade_investigator.state import TradeInvestigationState


def _badge(urgency: str) -> str:
    mapping = {
        "critical": "🔴 CRITICAL",
        "high": "🟠 HIGH",
        "medium": "🟡 MEDIUM",
        "low": "🟢 LOW",
    }
    return mapping.get(urgency.lower(), urgency.upper())


async def output_generator_node(state: TradeInvestigationState) -> dict:
    """Generate the final markdown investigation report."""

    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    case_ref = state.get("case_reference", "CASE-UNKNOWN")
    dispute_category = state.get("dispute_category", "unknown")
    inference = state.get("inference_result", {})
    resolved = state.get("resolved_entities", {})
    trade = resolved.get("trade") or {}
    cp = resolved.get("counterparty") or {}
    evidence = state.get("evidence", [])
    extracted = state.get("extracted_entities", {})
    confidence = state.get("entity_resolution_confidence", 0.0)
    human_feedback = state.get("human_feedback", "")

    urgency = inference.get("urgency", "medium")
    root_cause = inference.get("root_cause", "Not determined")
    recommended_actions = inference.get("recommended_actions", [])
    contributing_factors = inference.get("contributing_factors", [])
    regulatory = inference.get("regulatory_implications")
    resolution_time = inference.get("estimated_resolution_time", "TBD")
    inf_confidence = inference.get("confidence", 0.0)

    # Format evidence summary
    evidence_lines = []
    for ev in evidence:
        tool = ev.get("tool", "unknown")
        data = ev.get("data", {})
        if tool == "get_trade_lifecycle_events":
            events = data.get("events", [])
            evidence_lines.append(f"**Lifecycle Events** ({len(events)} events):")
            for e in events:
                status_icon = "✅" if e.get("status") == "completed" else "❌"
                evidence_lines.append(f"  {status_icon} `{e['event']}` — {e['details']} _{e['timestamp']}_")
        elif tool == "check_settlement_status":
            fail_reason = data.get("fail_reason")
            evidence_lines.append(f"**Settlement Status**: `{data.get('status', 'N/A')}`")
            if fail_reason:
                evidence_lines.append(f"  - Fail Reason: _{fail_reason}_")
            ssi = data.get("ssi_details", {})
            if ssi:
                evidence_lines.append(f"  - SSI: {ssi.get('correspondent_bank')} / BIC: `{ssi.get('correspondent_bic')}`")
        elif tool == "get_position_data":
            if "positions" in data:
                for pos in data["positions"]:
                    evidence_lines.append(f"**Position** ({pos.get('account')}): {pos.get('currency')} {pos.get('balance'):,.0f}")
            elif "balance" in data:
                evidence_lines.append(f"**Position** ({data.get('account')}): {data.get('currency')} {data.get('balance'):,.0f}")

    evidence_section = "\n".join(evidence_lines) if evidence_lines else "_No evidence collected._"

    # Format recommended actions
    actions_md = "\n".join(f"{i+1}. {a}" for i, a in enumerate(recommended_actions))
    factors_md = "\n".join(f"- {f}" for f in contributing_factors)

    # HITL note
    hitl_section = ""
    if human_feedback:
        hitl_section = f"\n---\n### 👤 Human Review Note\n_{human_feedback}_\n"

    report = f"""# Trade Investigation Report

**Case Reference:** `{case_ref}`
**Generated:** {now}
**Urgency:** {_badge(urgency)}
**Dispute Category:** `{dispute_category.replace('_', ' ').title()}`
**Investigation Confidence:** {inf_confidence:.0%}

---

## 📧 Original Complaint Summary

> {extracted.get('key_facts', ['See original email'])[0] if extracted.get('key_facts') else 'See original email'}

**Counterparty:** {cp.get('legal_name') or extracted.get('counterparty_name', 'Unknown')}
**Instrument:** {trade.get('instrument') or extracted.get('instrument', 'Unknown')}
**Trade Reference:** {trade.get('trade_id') or extracted.get('trade_id', 'Not resolved')} _(Entity resolution confidence: {confidence:.0%})_

---

## 🔍 Resolved Trade Details

| Field | Value |
|-------|-------|
| Trade ID | `{trade.get('trade_id', 'N/A')}` |
| Instrument | {trade.get('instrument', 'N/A')} |
| Asset Class | {trade.get('asset_class', 'N/A')} |
| Direction | {trade.get('direction', 'N/A')} |
| Notional | {trade.get('notional_currency', '')} {trade.get('notional_amount', 0):,.0f} |
| Price | {trade.get('price', 'N/A')} {trade.get('price_currency', '')} |
| Trade Date | {trade.get('trade_date', 'N/A')} |
| Settlement Date | {trade.get('settlement_date', 'N/A')} |
| Status | **{trade.get('status', 'N/A')}** |
| Counterparty | {cp.get('legal_name', trade.get('counterparty_name', 'N/A'))} |
| Counterparty BIC | {cp.get('bic', 'N/A')} |

---

## 📊 Evidence Summary

{evidence_section}

---

## 🧠 Root Cause Analysis

**Root Cause:**
> {root_cause}

**Contributing Factors:**
{factors_md if factors_md else '_None identified_'}

{'**Regulatory Implications:** ' + regulatory if regulatory else ''}

---

## ✅ Recommended Actions

{actions_md if actions_md else '_No specific actions recommended._'}

**Estimated Resolution Time:** {resolution_time}

{hitl_section}
---

## 📋 Investigation Plan Executed

{chr(10).join(f'- {step}' for step in state.get('investigation_plan', []))}

---
_Report generated by Trade Investigation System v0.1.0 | {now}_
"""

    return {"output_report": report.strip()}
