"""
Human Review (HITL) node.

Uses LangGraph's interrupt() to pause execution and wait for MO User input.
The FastAPI endpoint POST /api/cases/{case_id}/review resumes the graph
by calling graph.astream(Command(resume=feedback), config).
"""

from __future__ import annotations

from langgraph.types import interrupt

from trade_investigator.state import TradeInvestigationState


async def human_review_node(state: TradeInvestigationState) -> dict:
    """Pause and wait for human review of low-confidence entity resolution."""

    resolved = state.get("resolved_entities", {})
    confidence = state.get("entity_resolution_confidence", 0.0)
    extracted = state.get("extracted_entities", {})

    # interrupt() suspends the graph and sends this payload to the API caller
    feedback = interrupt(
        {
            "message": (
                f"Entity resolution confidence is {confidence:.0%} — below the 70% threshold. "
                "Please review the extracted entities and provide corrections or confirmation."
            ),
            "extracted_entities": extracted,
            "resolved_entities": resolved,
            "confidence": confidence,
            "instructions": (
                "Provide feedback as plain text. Examples:\n"
                "  - 'Confirmed, entities look correct'\n"
                "  - 'Trade ID should be TRD-2026-00143'\n"
                "  - 'Counterparty is JPMorgan Chase Bank N.A., not J.P. Morgan Securities'\n"
            ),
        }
    )

    # feedback is whatever the user typed / submitted via the API
    return {
        "human_feedback": str(feedback),
        "needs_human_review": False,
    }
