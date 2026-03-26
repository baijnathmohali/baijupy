"""ICGM — Integrated Case and Grievance Management.

Handles:
- Case creation and unique ID assignment
- Categorization and routing
- Email response generation
- Human-in-loop flagging
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime

from trade_investigation.models.schemas import (
    CaseStatus,
    InvestigationCase,
    InvestigationOutput,
    TradeCategory,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Routing rules: keyword → category
# ---------------------------------------------------------------------------

_ROUTING_KEYWORDS: dict[TradeCategory, list[str]] = {
    TradeCategory.SETTLEMENT_DISPUTE: [
        "not settled", "settlement failed", "settlement issue",
        "failed to settle", "settlement date", "nostro", "dvp",
    ],
    TradeCategory.CONFIRMATION_MISMATCH: [
        "not confirmed", "confirmation", "unconfirmed", "mismatch",
        "counterparty confirmation", "swift confirm",
    ],
    TradeCategory.TRADE_BOOKING_ERROR: [
        "not booked", "booking error", "wrong price", "wrong quantity",
        "incorrect trade", "booking mistake", "misbooked",
    ],
}


def create_case(raw_input: str, source: str = "email") -> InvestigationCase:
    """Create a new investigation case.

    Args:
        raw_input: The raw email or chat message text.
        source: Input source — "email" or "chat".

    Returns:
        A new InvestigationCase with OPEN status.
    """
    case = InvestigationCase(
        case_id=f"CASE-{uuid.uuid4().hex[:8].upper()}",
        source=source,
        raw_input=raw_input,
        status=CaseStatus.OPEN,
    )
    logger.info("[ICGM] Case created: %s (source=%s)", case.case_id, source)
    return case


def categorize_and_route(case: InvestigationCase) -> InvestigationCase:
    """Categorize the case and set routing priority.

    Args:
        case: The investigation case to categorize.

    Returns:
        Updated case with category assigned.
    """
    text = case.raw_input.lower()

    for category, keywords in _ROUTING_KEYWORDS.items():
        if any(kw in text for kw in keywords):
            case.category = category
            case.status = CaseStatus.IN_PROGRESS
            logger.info(
                "[ICGM] Case %s categorized as %s", case.case_id, category.value
            )
            return case

    # Default to general query
    case.category = TradeCategory.GENERAL_QUERY
    case.status = CaseStatus.IN_PROGRESS
    logger.info("[ICGM] Case %s categorized as general_query", case.case_id)
    return case


def flag_for_human_review(case: InvestigationCase) -> InvestigationCase:
    """Mark case as requiring human review (MO User).

    Args:
        case: The investigation case.

    Returns:
        Updated case with PENDING_REVIEW status.
    """
    case.status = CaseStatus.PENDING_REVIEW
    logger.warning("[ICGM] Case %s flagged for human review.", case.case_id)
    return case


def close_case(
    case: InvestigationCase, output: InvestigationOutput
) -> InvestigationCase:
    """Attach investigation output and close the case.

    Args:
        case: The investigation case.
        output: The final investigation output.

    Returns:
        Updated case with RESOLVED status and conclusion attached.
    """
    case.conclusion = output
    case.status = CaseStatus.RESOLVED
    case.updated_at = datetime.utcnow().isoformat()
    logger.info("[ICGM] Case %s resolved. Verdict: %s", case.case_id, output.verdict)
    return case


def generate_email_response(case: InvestigationCase) -> str:
    """Generate a professional client-facing email response.

    Args:
        case: A resolved investigation case.

    Returns:
        Formatted email string ready to send.
    """
    if case.conclusion is None:
        return (
            f"Dear Client,\n\n"
            f"We have received your query (Case Ref: {case.case_id}) and our team "
            f"is currently investigating. We will respond shortly.\n\n"
            f"Kind regards,\nMiddle Office Operations"
        )

    output = case.conclusion
    review_note = (
        "\n\nPlease note: This case has been escalated to our senior operations team "
        "for further review due to its complexity."
        if output.requires_human_review
        else ""
    )

    category_label = case.category.value.replace("_", " ").title() if case.category else "Trade Query"

    email = f"""Dear Client,

Thank you for contacting us regarding your trade query.

CASE REFERENCE: {case.case_id}
QUERY TYPE: {category_label}

INVESTIGATION SUMMARY
─────────────────────
Verdict:            {output.verdict}
Lifecycle Stage:    {output.explanation[:80]}...

FINDINGS
{output.explanation}

RECOMMENDED NEXT STEPS
{output.recommended_action}
{review_note}

If you have any further questions, please do not hesitate to contact your
Relationship Manager or reply to this email quoting Case Ref: {case.case_id}.

Kind regards,
Middle Office Operations
Trade Investigation Team"""

    return email
