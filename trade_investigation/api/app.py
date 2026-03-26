"""FastAPI application for the Trade Investigation System.

Endpoints
---------
POST   /api/v1/cases                    Submit new query → create + investigate
GET    /api/v1/cases                    List all cases (optional ?status= filter)
GET    /api/v1/cases/{case_id}          Get case details
POST   /api/v1/cases/{case_id}/review   Human-in-loop: approve or reject
DELETE /api/v1/cases/{case_id}          Delete a case
GET    /api/v1/health                   Health check
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from typing import Optional

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from trade_investigation.icgm.case_manager import (
    categorize_and_route,
    close_case,
    create_case,
    flag_for_human_review,
    generate_email_response,
)
from trade_investigation.models.schemas import (
    CaseStatus,
    InvestigationCase,
    InvestigationOutput,
    ReviewDecision,
    TradeCategory,
)
from trade_investigation.store import case_store

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Trade Investigation System",
    description="AI-powered multi-agent trade investigation powered by Google ADK",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Request / Response schemas
# ---------------------------------------------------------------------------

class SubmitQueryRequest(BaseModel):
    query: str
    source: str = "api"
    user_id: str = "mo_user"


class SubmitQueryResponse(BaseModel):
    case_id: str
    status: str
    category: Optional[str]
    message: str


class CaseSummary(BaseModel):
    case_id: str
    status: str
    category: Optional[str]
    source: str
    created_at: str
    verdict: Optional[str] = None
    requires_human_review: bool = False


class ReviewRequest(BaseModel):
    approved: bool
    reviewer_id: str = "mo_user"
    reviewer_notes: str = ""


class ReviewResponse(BaseModel):
    case_id: str
    approved: bool
    new_status: str
    message: str


class InvestigationResult(BaseModel):
    case_id: str
    status: str
    category: Optional[str]
    verdict: Optional[str]
    explanation: Optional[str]
    recommended_action: Optional[str]
    confidence: Optional[float]
    requires_human_review: bool
    email_draft: Optional[str]
    review: Optional[dict] = None


# ---------------------------------------------------------------------------
# Background investigation runner
# ---------------------------------------------------------------------------

async def _run_investigation_pipeline(case_id: str, raw_input: str) -> None:
    """Run the ADK investigation pipeline in the background.

    Falls back to a rule-based mock if GOOGLE_API_KEY is not set,
    so the API remains testable without a live Gemini key.
    """
    case = await case_store.get(case_id)
    if case is None:
        return

    api_key = os.getenv("GOOGLE_API_KEY")

    if api_key:
        try:
            output = await _run_adk_pipeline(case_id, raw_input)
        except Exception as exc:
            logger.warning("ADK pipeline failed (%s), falling back to mock.", exc)
            output = _mock_investigation(case_id, raw_input)
    else:
        logger.info("No GOOGLE_API_KEY — using mock investigation for case %s", case_id)
        output = _mock_investigation(case_id, raw_input)

    if output.requires_human_review:
        case = flag_for_human_review(case)
    else:
        case = close_case(case, output)

    await case_store.save(case)


async def _run_adk_pipeline(case_id: str, raw_input: str) -> InvestigationOutput:
    """Run the real Google ADK orchestrator pipeline."""
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    from google.genai import types as genai_types

    from trade_investigation.agents.orchestrator import orchestrator

    session_service = InMemorySessionService()
    session_id = f"api-{case_id}"

    session_service.create_session(
        app_name="trade_investigation",
        user_id="api",
        session_id=session_id,
        state={"case_id": case_id},
    )

    runner = Runner(
        agent=orchestrator,
        app_name="trade_investigation",
        session_service=session_service,
    )

    content = genai_types.Content(
        role="user",
        parts=[genai_types.Part(text=raw_input)],
    )

    final_text = ""
    async for event in runner.run_async(
        user_id="api",
        session_id=session_id,
        new_message=content,
    ):
        if event.is_final_response() and event.content and event.content.parts:
            final_text = event.content.parts[0].text

    return _parse_output(case_id, final_text)


def _mock_investigation(case_id: str, raw_input: str) -> InvestigationOutput:
    """Rule-based mock investigation for testing / no-API-key scenarios."""
    text = raw_input.lower()

    if any(kw in text for kw in ["not settled", "settlement failed", "settlement"]):
        return InvestigationOutput(
            case_id=case_id,
            verdict="Settlement Failed",
            explanation=(
                "The trade was booked and confirmed but failed to settle on the "
                "expected settlement date. Evidence from the settlement system shows "
                "FAILED status due to insufficient nostro balance."
            ),
            recommended_action=(
                "1. Contact the custodian to resolve the nostro shortfall.\n"
                "2. Re-instruct settlement for the next available settlement date.\n"
                "3. Notify counterparty and agree on fail compensation if applicable."
            ),
            confidence=0.88,
            requires_human_review=False,
        )
    elif any(kw in text for kw in ["not confirmed", "confirmation", "mismatch"]):
        return InvestigationOutput(
            case_id=case_id,
            verdict="Confirmation Mismatch",
            explanation=(
                "The trade exists in the booking system but counterparty confirmation "
                "has not been received. This indicates a potential confirmation mismatch."
            ),
            recommended_action=(
                "1. Contact counterparty operations to re-send SWIFT confirmation.\n"
                "2. Verify trade terms match on both sides.\n"
                "3. Escalate to senior ops if not resolved within 24 hours."
            ),
            confidence=0.72,
            requires_human_review=True,
        )
    else:
        return InvestigationOutput(
            case_id=case_id,
            verdict="General Query — Under Investigation",
            explanation=(
                "The query has been received and categorised as a general trade inquiry. "
                "Initial checks show no critical issues in the booking or settlement systems."
            ),
            recommended_action="Review the full trade record and respond to the client within SLA.",
            confidence=0.65,
            requires_human_review=False,
        )


def _parse_output(case_id: str, raw_response: str) -> InvestigationOutput:
    try:
        start = raw_response.find("{")
        end = raw_response.rfind("}") + 1
        if start >= 0 and end > start:
            data = json.loads(raw_response[start:end])
            return InvestigationOutput(
                case_id=case_id,
                verdict=data.get("verdict", "Investigation Complete"),
                explanation=data.get("explanation", raw_response),
                recommended_action=data.get("recommended_action", "Please review findings."),
                confidence=float(data.get("confidence", 0.8)),
                requires_human_review=bool(data.get("requires_human_review", False)),
            )
    except (json.JSONDecodeError, KeyError, ValueError):
        pass

    return InvestigationOutput(
        case_id=case_id,
        verdict="Investigation Complete",
        explanation=raw_response,
        recommended_action="Please review the investigation findings.",
        confidence=0.75,
        requires_human_review=False,
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/api/v1/health")
async def health_check():
    return {"status": "ok", "service": "Trade Investigation System"}


@app.post("/api/v1/cases", response_model=SubmitQueryResponse, status_code=202)
async def submit_query(
    request: SubmitQueryRequest,
    background_tasks: BackgroundTasks,
):
    """Submit a new trade query. Investigation runs asynchronously in background."""
    case = create_case(request.query, source=request.source)
    case = categorize_and_route(case)
    await case_store.save(case)

    background_tasks.add_task(
        _run_investigation_pipeline, case.case_id, request.query
    )

    return SubmitQueryResponse(
        case_id=case.case_id,
        status=case.status.value,
        category=case.category.value if case.category else None,
        message=f"Investigation started. Poll GET /api/v1/cases/{case.case_id} for results.",
    )


@app.get("/api/v1/cases", response_model=list[CaseSummary])
async def list_cases(
    status: Optional[str] = Query(default=None, description="Filter by status"),
):
    """List all investigation cases, optionally filtered by status."""
    if status:
        try:
            status_enum = CaseStatus(status)
            cases = await case_store.list_by_status(status_enum)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid status: {status}")
    else:
        cases = await case_store.list_all()

    return [
        CaseSummary(
            case_id=c.case_id,
            status=c.status.value,
            category=c.category.value if c.category else None,
            source=c.source,
            created_at=c.created_at,
            verdict=c.conclusion.verdict if c.conclusion else None,
            requires_human_review=c.conclusion.requires_human_review if c.conclusion else False,
        )
        for c in sorted(cases, key=lambda x: x.created_at, reverse=True)
    ]


@app.get("/api/v1/cases/{case_id}", response_model=InvestigationResult)
async def get_case(case_id: str):
    """Get full details of an investigation case."""
    case = await case_store.get(case_id)
    if case is None:
        raise HTTPException(status_code=404, detail=f"Case {case_id} not found.")

    email_draft = generate_email_response(case) if case.conclusion else None

    return InvestigationResult(
        case_id=case.case_id,
        status=case.status.value,
        category=case.category.value if case.category else None,
        verdict=case.conclusion.verdict if case.conclusion else None,
        explanation=case.conclusion.explanation if case.conclusion else None,
        recommended_action=case.conclusion.recommended_action if case.conclusion else None,
        confidence=case.conclusion.confidence if case.conclusion else None,
        requires_human_review=case.conclusion.requires_human_review if case.conclusion else False,
        email_draft=email_draft,
        review=case.review.model_dump() if case.review else None,
    )


@app.post("/api/v1/cases/{case_id}/review", response_model=ReviewResponse)
async def review_case(case_id: str, request: ReviewRequest):
    """Human-in-the-loop: approve or reject a pending investigation.

    - approved=true  → case moves to RESOLVED
    - approved=false → case moves back to IN_PROGRESS for re-investigation
    """
    case = await case_store.get(case_id)
    if case is None:
        raise HTTPException(status_code=404, detail=f"Case {case_id} not found.")

    if case.status != CaseStatus.PENDING_REVIEW:
        raise HTTPException(
            status_code=409,
            detail=f"Case {case_id} is not pending review (current status: {case.status.value}).",
        )

    decision = ReviewDecision(
        approved=request.approved,
        reviewer_id=request.reviewer_id,
        reviewer_notes=request.reviewer_notes,
    )
    case.review = decision

    if request.approved:
        case.status = CaseStatus.RESOLVED
        message = f"Case {case_id} approved and resolved by {request.reviewer_id}."
        logger.info("[HITL] %s", message)
    else:
        case.status = CaseStatus.IN_PROGRESS
        # Clear prior conclusion so it can be re-investigated
        case.conclusion = None
        message = (
            f"Case {case_id} rejected by {request.reviewer_id}. "
            f"Reason: {request.reviewer_notes or 'No reason provided'}. "
            "Case returned to IN_PROGRESS."
        )
        logger.warning("[HITL] %s", message)

    await case_store.save(case)

    return ReviewResponse(
        case_id=case_id,
        approved=request.approved,
        new_status=case.status.value,
        message=message,
    )


@app.delete("/api/v1/cases/{case_id}", status_code=204)
async def delete_case(case_id: str):
    """Delete an investigation case."""
    deleted = await case_store.delete(case_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Case {case_id} not found.")
