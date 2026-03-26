"""MCP Server for the Trade Investigation System.

Exposes trade investigation capabilities as MCP tools and resources
so any MCP-compatible AI client (e.g. Claude Desktop, custom agents)
can query cases, run investigations, classify events, and approve reviews.

Transport: stdio (default) — compatible with Claude Desktop.
           Also supports SSE via run_sse().

Tools exposed:
  - submit_investigation      Submit a trade query → creates and investigates a case
  - get_case                  Get full case details by case_id
  - list_cases                List all cases (optional status filter)
  - review_case               Human-in-loop: approve or reject a pending case
  - classify_trade_event      Classify a trade lifecycle stage from boolean flags
  - query_booking_system      Query mock trade booking system (Source 1)
  - query_settlement_system   Query mock settlement system (Source 2)
  - query_counterparty_data   Query mock counterparty reference data (Source 3)
  - generate_email_draft      Generate client-facing email for a case

Resources exposed:
  - trade://cases             JSON list of all cases
  - trade://cases/{case_id}   JSON detail of a specific case
  - trade://taxonomy          Trade lifecycle event taxonomy reference

Prompts exposed:
  - investigate_trade         Guided investigation prompt template
  - review_pending_cases      Prompt for reviewing the human-in-loop queue
"""

from __future__ import annotations

import json
import logging
from datetime import datetime

from mcp.server.fastmcp import FastMCP

from trade_investigation.icgm.case_manager import (
    categorize_and_route,
    close_case,
    create_case,
    flag_for_human_review,
    generate_email_response,
)
from trade_investigation.models.schemas import (
    CaseStatus,
    InvestigationOutput,
    ReviewDecision,
)
from trade_investigation.store import case_store
from trade_investigation.tools.data_sources import (
    query_source_1,
    query_source_2,
    query_source_3,
)
from trade_investigation.tools.taxonomy import LIFECYCLE_SEQUENCE, classify_trade_event
from trade_investigation.api.app import _mock_investigation

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# FastMCP server instance
# ---------------------------------------------------------------------------

mcp = FastMCP(
    name="Trade Investigation Server",
    instructions=(
        "You are connected to the Trade Investigation System. "
        "Use the available tools to investigate trade queries, "
        "retrieve case details, classify trade lifecycle events, "
        "and manage the human-in-loop review queue."
    ),
)


# ===========================================================================
# TOOLS
# ===========================================================================

@mcp.tool()
def submit_investigation(query: str, source: str = "mcp") -> str:
    """Submit a trade query for investigation.

    Creates a new case, categorises it, runs the mock investigation pipeline,
    and returns the full investigation result as JSON.

    Args:
        query: Raw trade query text (email body or chat message).
        source: Origin of the query (default: "mcp").

    Returns:
        JSON string with case_id, status, verdict, explanation,
        recommended_action, confidence, and requires_human_review.
    """
    case = create_case(query, source=source)
    categorize_and_route(case)

    output: InvestigationOutput = _mock_investigation(case.case_id, query)

    if output.requires_human_review:
        flag_for_human_review(case)
        case.conclusion = output
    else:
        close_case(case, output)

    case_store.save_sync(case)

    return json.dumps({
        "case_id": case.case_id,
        "status": case.status.value,
        "category": case.category.value if case.category else None,
        "verdict": output.verdict,
        "explanation": output.explanation,
        "recommended_action": output.recommended_action,
        "confidence": output.confidence,
        "requires_human_review": output.requires_human_review,
        "created_at": case.created_at,
    }, indent=2)


@mcp.tool()
def get_case(case_id: str) -> str:
    """Get full details of an investigation case by its ID.

    Args:
        case_id: The case identifier (e.g. CASE-A1B2C3D4).

    Returns:
        JSON string with full case details, or an error message if not found.
    """
    case = case_store.get_sync(case_id)
    if case is None:
        return json.dumps({"error": f"Case '{case_id}' not found."})

    email_draft = generate_email_response(case) if case.conclusion else None

    return json.dumps({
        "case_id": case.case_id,
        "source": case.source,
        "status": case.status.value,
        "category": case.category.value if case.category else None,
        "raw_input": case.raw_input,
        "verdict": case.conclusion.verdict if case.conclusion else None,
        "explanation": case.conclusion.explanation if case.conclusion else None,
        "recommended_action": case.conclusion.recommended_action if case.conclusion else None,
        "confidence": case.conclusion.confidence if case.conclusion else None,
        "requires_human_review": case.conclusion.requires_human_review if case.conclusion else False,
        "email_draft": email_draft,
        "review": case.review.model_dump() if case.review else None,
        "created_at": case.created_at,
        "updated_at": case.updated_at,
    }, indent=2)


@mcp.tool()
def list_cases(status: str = "") -> str:
    """List all investigation cases, optionally filtered by status.

    Args:
        status: Optional filter. One of: open, in_progress,
                pending_review, resolved, closed. Leave empty for all.

    Returns:
        JSON array of case summaries.
    """
    all_cases = case_store.list_all_sync()

    if status:
        try:
            status_enum = CaseStatus(status)
            all_cases = [c for c in all_cases if c.status == status_enum]
        except ValueError:
            return json.dumps({
                "error": f"Invalid status '{status}'. "
                         f"Valid values: {[s.value for s in CaseStatus]}"
            })

    cases_sorted = sorted(all_cases, key=lambda c: c.created_at, reverse=True)

    return json.dumps([
        {
            "case_id": c.case_id,
            "status": c.status.value,
            "category": c.category.value if c.category else None,
            "source": c.source,
            "verdict": c.conclusion.verdict if c.conclusion else None,
            "requires_human_review": c.conclusion.requires_human_review if c.conclusion else False,
            "created_at": c.created_at,
        }
        for c in cases_sorted
    ], indent=2)


@mcp.tool()
def review_case(
    case_id: str,
    approved: bool,
    reviewer_id: str = "mcp_reviewer",
    reviewer_notes: str = "",
) -> str:
    """Human-in-the-loop review: approve or reject a pending investigation.

    Only works on cases with status 'pending_review'.
    - approved=True  → case moves to RESOLVED
    - approved=False → case moves back to IN_PROGRESS, conclusion cleared

    Args:
        case_id:        Case identifier.
        approved:       True to approve and resolve, False to reject.
        reviewer_id:    ID of the human reviewer.
        reviewer_notes: Optional notes from the reviewer.

    Returns:
        JSON with new status and confirmation message.
    """
    case = case_store.get_sync(case_id)
    if case is None:
        return json.dumps({"error": f"Case '{case_id}' not found."})

    if case.status != CaseStatus.PENDING_REVIEW:
        return json.dumps({
            "error": (
                f"Case '{case_id}' is not pending review "
                f"(current status: {case.status.value})."
            )
        })

    case.review = ReviewDecision(
        approved=approved,
        reviewer_id=reviewer_id,
        reviewer_notes=reviewer_notes,
    )

    if approved:
        case.status = CaseStatus.RESOLVED
        message = f"Case {case_id} approved and resolved by {reviewer_id}."
    else:
        case.status = CaseStatus.IN_PROGRESS
        case.conclusion = None
        message = (
            f"Case {case_id} rejected by {reviewer_id}. "
            f"Reason: {reviewer_notes or 'none provided'}. "
            "Returned to IN_PROGRESS."
        )

    case_store.save_sync(case)

    return json.dumps({
        "case_id": case_id,
        "approved": approved,
        "new_status": case.status.value,
        "message": message,
    }, indent=2)


@mcp.tool()
def classify_trade_event_tool(
    booked: bool = False,
    confirmed: bool = False,
    settled: bool = False,
    reconciled: bool = False,
    disputed: bool = False,
) -> str:
    """Classify the current stage in a trade's lifecycle.

    Args:
        booked:     True if trade exists in the booking system.
        confirmed:  True if trade has been confirmed by counterparty.
        settled:    True if settlement has completed.
        reconciled: True if trade has been reconciled.
        disputed:   True if there is an active dispute.

    Returns:
        JSON with 'stage' (lifecycle stage name) and 'description'.
    """
    result = classify_trade_event(
        booked=booked,
        confirmed=confirmed,
        settled=settled,
        reconciled=reconciled,
        disputed=disputed,
    )
    return json.dumps(result, indent=2)


@mcp.tool()
def query_booking_system(trade_id: str) -> str:
    """Query the Trade Booking System (Source 1) for a trade record.

    Args:
        trade_id: Trade identifier (e.g. TRD-20240315-001).

    Returns:
        JSON with booking details or not-found message.
    """
    return json.dumps(query_source_1(trade_id), indent=2)


@mcp.tool()
def query_settlement_system(trade_id: str) -> str:
    """Query the Settlement System (Source 2) for settlement status.

    Args:
        trade_id: Trade identifier (e.g. TRD-20240315-001).

    Returns:
        JSON with settlement status or not-found message.
    """
    return json.dumps(query_source_2(trade_id), indent=2)


@mcp.tool()
def query_counterparty_data(counterparty: str) -> str:
    """Query Counterparty Reference Data (Source 3).

    Args:
        counterparty: Counterparty name (e.g. 'ABC Corp').

    Returns:
        JSON with counterparty reference data or not-found message.
    """
    return json.dumps(query_source_3(counterparty), indent=2)


@mcp.tool()
def generate_email_draft(case_id: str) -> str:
    """Generate a professional client-facing email draft for a case.

    Args:
        case_id: Case identifier.

    Returns:
        Formatted email string ready to send to the client.
    """
    case = case_store.get_sync(case_id)
    if case is None:
        return f"Error: Case '{case_id}' not found."
    return generate_email_response(case)


# ===========================================================================
# RESOURCES
# ===========================================================================

@mcp.resource("trade://cases")
def resource_list_cases() -> str:
    """All investigation cases as a JSON list."""
    cases = case_store.list_all_sync()
    return json.dumps([
        {
            "case_id": c.case_id,
            "status": c.status.value,
            "category": c.category.value if c.category else None,
            "verdict": c.conclusion.verdict if c.conclusion else None,
            "created_at": c.created_at,
        }
        for c in sorted(cases, key=lambda x: x.created_at, reverse=True)
    ], indent=2)


@mcp.resource("trade://cases/{case_id}")
def resource_get_case(case_id: str) -> str:
    """Full detail of a specific investigation case."""
    case = case_store.get_sync(case_id)
    if case is None:
        return json.dumps({"error": f"Case '{case_id}' not found."})
    return json.dumps(case.model_dump(), indent=2, default=str)


@mcp.resource("trade://taxonomy")
def resource_taxonomy() -> str:
    """Trade lifecycle event taxonomy reference."""
    stages = []
    for stage in LIFECYCLE_SEQUENCE:
        result = classify_trade_event(
            booked=stage.value != "TRADE_BOOKING",
            confirmed=stage.value not in ("TRADE_BOOKING", "CONFIRMATION"),
            settled=stage.value in ("RECONCILIATION", "DISPUTE", "RESOLUTION"),
            reconciled=stage.value in ("DISPUTE", "RESOLUTION"),
            disputed=stage.value == "DISPUTE",
        )
        stages.append({
            "stage": stage.value,
            "description": result["description"],
            "order": LIFECYCLE_SEQUENCE.index(stage) + 1,
        })
    return json.dumps({
        "title": "Trade Lifecycle Event Taxonomy",
        "stages": stages,
        "total_stages": len(stages),
    }, indent=2)


@mcp.resource("trade://pending-reviews")
def resource_pending_reviews() -> str:
    """All cases currently awaiting human review."""
    cases = case_store.list_by_status_sync(CaseStatus.PENDING_REVIEW)
    return json.dumps([
        {
            "case_id": c.case_id,
            "category": c.category.value if c.category else None,
            "verdict": c.conclusion.verdict if c.conclusion else None,
            "confidence": c.conclusion.confidence if c.conclusion else None,
            "raw_input_preview": c.raw_input[:120] + "..." if len(c.raw_input) > 120 else c.raw_input,
            "created_at": c.created_at,
        }
        for c in cases
    ], indent=2)


# ===========================================================================
# PROMPTS
# ===========================================================================

@mcp.prompt()
def investigate_trade(trade_id: str = "", query: str = "") -> str:
    """Guided prompt template for investigating a trade issue.

    Args:
        trade_id: Optional trade identifier to investigate.
        query:    Optional free-text query describing the issue.
    """
    trade_ref = f" for trade {trade_id}" if trade_id else ""
    query_text = query or f"Please investigate trade{trade_ref}."

    return f"""You are a senior trade operations analyst using the Trade Investigation System.

A new trade query has been received{trade_ref}:

"{query_text}"

Please follow these steps using the available tools:

1. Call submit_investigation("{query_text}") to create and investigate the case.
2. Review the verdict and confidence score.
3. If requires_human_review is true, use review_case() to approve or reject.
4. Call generate_email_draft(case_id) to produce the client response.
5. Summarise the findings and recommended next steps.

Use query_booking_system(), query_settlement_system(), and query_counterparty_data()
for additional evidence if needed.
"""


@mcp.prompt()
def review_pending_cases() -> str:
    """Prompt for reviewing the human-in-loop queue."""
    return """You are an MO (Middle Office) supervisor reviewing cases that require human approval.

Please:
1. Read the resource trade://pending-reviews to see all cases awaiting review.
2. For each case, call get_case(case_id) to read the full investigation details.
3. Decide to approve or reject each case using review_case().
   - Approve if the AI verdict is accurate and the recommended action is correct.
   - Reject if the evidence is insufficient or the verdict appears incorrect.
4. Provide a summary of all decisions made.
"""


# ===========================================================================
# Entry points
# ===========================================================================

def run_stdio():
    """Run MCP server over stdio transport (for Claude Desktop / CLI clients)."""
    mcp.run(transport="stdio")


def run_sse(host: str = "0.0.0.0", port: int = 8080):
    """Run MCP server over SSE transport (for web-based clients)."""
    mcp.run(transport="sse")
