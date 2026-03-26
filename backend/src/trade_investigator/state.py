"""LangGraph state definition for the Trade Investigation System."""

from __future__ import annotations

from typing import Annotated, Any

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages
from typing_extensions import TypedDict


class TradeInvestigationState(TypedDict):
    """State shared across all nodes in the trade investigation graph."""

    # Input
    email_content: str
    email_metadata: dict[str, Any]  # sender, subject, timestamp

    # Case management (set by orchestrator)
    case_reference: str             # e.g. CASE-2026-00123
    dispute_category: str           # settlement_failure | price_mismatch | quantity_dispute | ...
    investigation_plan: list[str]   # ordered steps the orchestrator decides to take
    routing: str                    # "investigate" | "general_inquiry"

    # Entity extraction (entity_extractor node)
    extracted_entities: dict[str, Any]  # trade_id, counterparty, instrument, amount, currency, date

    # Entity resolution (entity_resolver node)
    resolved_entities: dict[str, Any]   # canonical forms matched to system records
    entity_resolution_confidence: float  # 0.0–1.0

    # Human-in-the-loop (human_review node)
    needs_human_review: bool
    human_feedback: str             # text typed by MO user

    # Evidence (evidence_collector node)
    evidence: list[dict[str, Any]]  # one dict per MCP tool call result

    # Inference (inference_engine node)
    inference_result: dict[str, Any]  # root_cause, recommended_action, confidence, urgency

    # Output (output_generator node)
    output_report: str              # final markdown investigation report

    # LangGraph message bus
    messages: Annotated[list[BaseMessage], add_messages]
