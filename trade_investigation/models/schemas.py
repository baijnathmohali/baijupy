"""Pydantic data models for the Trade Investigation System."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class TradeCategory(str, Enum):
    SETTLEMENT_DISPUTE = "settlement_dispute"
    CONFIRMATION_MISMATCH = "confirmation_mismatch"
    TRADE_BOOKING_ERROR = "trade_booking_error"
    GENERAL_QUERY = "general_query"


class CaseStatus(str, Enum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    PENDING_REVIEW = "pending_review"  # human-in-loop
    RESOLVED = "resolved"
    CLOSED = "closed"


class TradeLifecycleStage(str, Enum):
    TRADE_BOOKING = "TRADE_BOOKING"
    CONFIRMATION = "CONFIRMATION"
    SETTLEMENT = "SETTLEMENT"
    RECONCILIATION = "RECONCILIATION"
    DISPUTE = "DISPUTE"
    RESOLUTION = "RESOLUTION"


class TradeEntity(BaseModel):
    trade_id: Optional[str] = None
    counterparty: Optional[str] = None
    instrument: Optional[str] = None
    trade_date: Optional[str] = None
    settlement_date: Optional[str] = None
    amount: Optional[float] = None
    currency: Optional[str] = None
    lifecycle_stage: Optional[TradeLifecycleStage] = None


class Evidence(BaseModel):
    source: str
    data: dict[str, Any]
    retrieved_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())


class InvestigationOutput(BaseModel):
    case_id: str
    verdict: str  # e.g. "Settlement Failed", "Confirmation Mismatch Confirmed"
    explanation: str
    recommended_action: str
    confidence: float = Field(ge=0.0, le=1.0)
    requires_human_review: bool = False


class ReviewDecision(BaseModel):
    approved: bool
    reviewer_id: str = "mo_user"
    reviewer_notes: str = ""
    reviewed_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())


class InvestigationCase(BaseModel):
    case_id: str = Field(default_factory=lambda: f"CASE-{uuid.uuid4().hex[:8].upper()}")
    source: str  # "email" or "chat"
    raw_input: str
    category: Optional[TradeCategory] = None
    status: CaseStatus = CaseStatus.OPEN
    entities: Optional[TradeEntity] = None
    evidence: list[Evidence] = Field(default_factory=list)
    conclusion: Optional[InvestigationOutput] = None
    review: Optional[ReviewDecision] = None
    created_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())
