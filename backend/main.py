"""
FastAPI backend for the Trade Investigation System.

Endpoints:
  POST /api/investigate          — Start a new investigation
  GET  /api/cases/{case_id}      — Get case status and result
  POST /api/cases/{case_id}/review — Submit HITL feedback
  GET  /api/cases              — List all cases
  GET  /health                   — Health check
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from langgraph.types import Command
from pydantic import BaseModel

# Add src to path
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from trade_investigator.graph import get_graph

app = FastAPI(
    title="Trade Investigation System API",
    description="AI-powered trade dispute investigation using LangGraph + MCP + Google Vertex AI",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory case store: case_id -> case_dict
# In production, replace with Redis or a database
_cases: dict[str, dict[str, Any]] = {}
_case_lock = asyncio.Lock()


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class InvestigateRequest(BaseModel):
    email_content: str
    email_metadata: dict[str, Any] = {}


class ReviewRequest(BaseModel):
    feedback: str


class CaseResponse(BaseModel):
    case_id: str
    case_reference: str | None
    status: str  # running | awaiting_review | completed | failed
    created_at: str
    updated_at: str
    dispute_category: str | None
    entity_resolution_confidence: float | None
    hitl_payload: dict | None  # sent when status == awaiting_review
    output_report: str | None


# ---------------------------------------------------------------------------
# Background task runner
# ---------------------------------------------------------------------------

async def _run_graph(case_id: str, email_content: str, email_metadata: dict):
    """Run the LangGraph pipeline in the background."""
    graph = get_graph()
    config = {"configurable": {"thread_id": case_id}}
    initial_state = {
        "email_content": email_content,
        "email_metadata": email_metadata,
        "case_reference": "",
        "dispute_category": "",
        "routing": "investigate",
        "investigation_plan": [],
        "extracted_entities": {},
        "resolved_entities": {},
        "entity_resolution_confidence": 0.0,
        "needs_human_review": False,
        "human_feedback": "",
        "evidence": [],
        "inference_result": {},
        "output_report": "",
        "messages": [],
    }

    try:
        async for event in graph.astream(initial_state, config, stream_mode="values"):
            async with _case_lock:
                case = _cases.get(case_id, {})
                # Update case with latest state fields
                case.update({
                    "updated_at": datetime.utcnow().isoformat(),
                    "case_reference": event.get("case_reference") or case.get("case_reference"),
                    "dispute_category": event.get("dispute_category") or case.get("dispute_category"),
                    "entity_resolution_confidence": event.get("entity_resolution_confidence"),
                    "output_report": event.get("output_report") or case.get("output_report"),
                    "_state": event,
                })
                _cases[case_id] = case

        # Check if graph is waiting for human input
        state_snapshot = await asyncio.get_event_loop().run_in_executor(
            None, lambda: graph.get_state(config)
        )
        if state_snapshot.next and "human_review" in state_snapshot.next:
            async with _case_lock:
                _cases[case_id]["status"] = "awaiting_review"
                # Extract the interrupt payload
                interrupts = state_snapshot.tasks[0].interrupts if state_snapshot.tasks else []
                _cases[case_id]["hitl_payload"] = interrupts[0].value if interrupts else {}
        else:
            async with _case_lock:
                _cases[case_id]["status"] = "completed"

    except Exception as exc:
        async with _case_lock:
            _cases[case_id]["status"] = "failed"
            _cases[case_id]["error"] = str(exc)
        raise


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@app.get("/health")
async def health():
    return {"status": "ok", "service": "trade-investigator-backend"}


@app.post("/api/investigate", response_model=CaseResponse, status_code=202)
async def start_investigation(req: InvestigateRequest):
    """Start a new trade investigation from email content."""
    case_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()

    async with _case_lock:
        _cases[case_id] = {
            "case_id": case_id,
            "case_reference": None,
            "status": "running",
            "created_at": now,
            "updated_at": now,
            "dispute_category": None,
            "entity_resolution_confidence": None,
            "hitl_payload": None,
            "output_report": None,
        }

    # Launch graph execution in background
    asyncio.create_task(_run_graph(case_id, req.email_content, req.email_metadata))

    return CaseResponse(case_id=case_id, **{k: v for k, v in _cases[case_id].items() if k != "case_id" and k != "_state"})


@app.get("/api/cases/{case_id}", response_model=CaseResponse)
async def get_case(case_id: str):
    """Get the current status and result of an investigation."""
    async with _case_lock:
        case = _cases.get(case_id)
    if not case:
        raise HTTPException(status_code=404, detail=f"Case '{case_id}' not found")
    return CaseResponse(**{k: v for k, v in case.items() if k != "_state"})


@app.post("/api/cases/{case_id}/review", response_model=CaseResponse)
async def submit_review(case_id: str, req: ReviewRequest):
    """Submit Human-in-the-Loop feedback to resume a paused investigation."""
    async with _case_lock:
        case = _cases.get(case_id)
    if not case:
        raise HTTPException(status_code=404, detail=f"Case '{case_id}' not found")
    if case.get("status") != "awaiting_review":
        raise HTTPException(status_code=400, detail=f"Case is not awaiting review (status: {case.get('status')})")

    async with _case_lock:
        _cases[case_id]["status"] = "running"
        _cases[case_id]["hitl_payload"] = None

    # Resume the graph with the human feedback
    graph = get_graph()
    config = {"configurable": {"thread_id": case_id}}

    async def _resume():
        async for event in graph.astream(Command(resume=req.feedback), config, stream_mode="values"):
            async with _case_lock:
                c = _cases.get(case_id, {})
                c.update({
                    "updated_at": datetime.utcnow().isoformat(),
                    "case_reference": event.get("case_reference") or c.get("case_reference"),
                    "dispute_category": event.get("dispute_category") or c.get("dispute_category"),
                    "entity_resolution_confidence": event.get("entity_resolution_confidence"),
                    "output_report": event.get("output_report") or c.get("output_report"),
                    "_state": event,
                })
                _cases[case_id] = c
        async with _case_lock:
            _cases[case_id]["status"] = "completed"

    asyncio.create_task(_resume())

    async with _case_lock:
        case = _cases[case_id]
    return CaseResponse(**{k: v for k, v in case.items() if k != "_state"})


@app.get("/api/cases")
async def list_cases():
    """List all investigation cases."""
    async with _case_lock:
        cases = [
            {k: v for k, v in c.items() if k != "_state"}
            for c in _cases.values()
        ]
    return {"cases": cases, "total": len(cases)}
