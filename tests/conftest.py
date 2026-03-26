"""Shared pytest fixtures for the Trade Investigation test suite."""

from __future__ import annotations

import asyncio

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient

from trade_investigation.api.app import app
from trade_investigation.models.schemas import (
    CaseStatus,
    InvestigationCase,
    InvestigationOutput,
    ReviewDecision,
    TradeCategory,
)
from trade_investigation.store import CaseStore, case_store


# ---------------------------------------------------------------------------
# Reset the global store between tests
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def reset_store():
    """Clear the global case store before every test."""
    case_store._cases.clear()
    yield
    case_store._cases.clear()


# ---------------------------------------------------------------------------
# Sync test client
# ---------------------------------------------------------------------------

@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


# ---------------------------------------------------------------------------
# Async test client
# ---------------------------------------------------------------------------

@pytest_asyncio.fixture
async def async_client():
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        yield ac


# ---------------------------------------------------------------------------
# Pre-built model fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def sample_case() -> InvestigationCase:
    return InvestigationCase(
        case_id="CASE-TESTABCD",
        source="api",
        raw_input="Trade TRD-20240315-001 has not settled. Please investigate.",
        category=TradeCategory.SETTLEMENT_DISPUTE,
        status=CaseStatus.IN_PROGRESS,
    )


@pytest.fixture
def resolved_case(sample_case) -> InvestigationCase:
    output = InvestigationOutput(
        case_id=sample_case.case_id,
        verdict="Settlement Failed",
        explanation="Settlement failed due to insufficient nostro balance.",
        recommended_action="Re-instruct settlement and notify custodian.",
        confidence=0.9,
        requires_human_review=False,
    )
    sample_case.conclusion = output
    sample_case.status = CaseStatus.RESOLVED
    return sample_case


@pytest.fixture
def pending_review_case(sample_case) -> InvestigationCase:
    output = InvestigationOutput(
        case_id=sample_case.case_id,
        verdict="Confirmation Mismatch",
        explanation="Counterparty confirmation not received.",
        recommended_action="Contact counterparty operations.",
        confidence=0.65,
        requires_human_review=True,
    )
    sample_case.conclusion = output
    sample_case.status = CaseStatus.PENDING_REVIEW
    return sample_case
