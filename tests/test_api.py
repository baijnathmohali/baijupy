"""Tests for the FastAPI endpoints.

Uses TestClient (sync) so background tasks run synchronously in test mode.
The investigation pipeline uses the mock path (no GOOGLE_API_KEY set).
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from trade_investigation.api.app import app
from trade_investigation.models.schemas import CaseStatus, InvestigationOutput
from trade_investigation.store import case_store
from trade_investigation.icgm.case_manager import (
    categorize_and_route,
    close_case,
    create_case,
    flag_for_human_review,
)


# ---------------------------------------------------------------------------
# Helper: seed a case into the store directly
# ---------------------------------------------------------------------------

def _seed_case(status: CaseStatus = CaseStatus.IN_PROGRESS, **kwargs):
    case = create_case("Trade TRD-20240315-001 has not settled.", source="api")
    categorize_and_route(case)
    case.status = status
    for k, v in kwargs.items():
        setattr(case, k, v)
    case_store.save_sync(case)
    return case


def _seed_resolved_case():
    case = _seed_case()
    output = InvestigationOutput(
        case_id=case.case_id,
        verdict="Settlement Failed",
        explanation="Nostro shortfall.",
        recommended_action="Re-instruct settlement.",
        confidence=0.9,
        requires_human_review=False,
    )
    close_case(case, output)
    case_store.save_sync(case)
    return case


def _seed_pending_review_case():
    case = _seed_case()
    output = InvestigationOutput(
        case_id=case.case_id,
        verdict="Confirmation Mismatch",
        explanation="No counterparty confirmation.",
        recommended_action="Contact counterparty.",
        confidence=0.60,
        requires_human_review=True,
    )
    case.conclusion = output
    flag_for_human_review(case)
    case_store.save_sync(case)
    return case


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------

class TestHealthCheck:
    def test_health_ok(self, client):
        response = client.get("/api/v1/health")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"


# ---------------------------------------------------------------------------
# POST /api/v1/cases
# ---------------------------------------------------------------------------

class TestSubmitQuery:
    def test_submit_returns_202(self, client):
        response = client.post(
            "/api/v1/cases",
            json={"query": "Trade TRD-20240315-001 has not settled."},
        )
        assert response.status_code == 202

    def test_submit_returns_case_id(self, client):
        response = client.post(
            "/api/v1/cases",
            json={"query": "Trade not settled."},
        )
        data = response.json()
        assert "case_id" in data
        assert data["case_id"].startswith("CASE-")

    def test_submit_settlement_query_categorized(self, client):
        response = client.post(
            "/api/v1/cases",
            json={"query": "Our trade has not settled on the settlement date."},
        )
        data = response.json()
        assert data["category"] == "settlement_dispute"

    def test_submit_confirmation_query_categorized(self, client):
        response = client.post(
            "/api/v1/cases",
            json={"query": "We have not received confirmation from the counterparty."},
        )
        data = response.json()
        assert data["category"] == "confirmation_mismatch"

    def test_submit_general_query_categorized(self, client):
        response = client.post(
            "/api/v1/cases",
            json={"query": "Please look into this trade for us."},
        )
        data = response.json()
        assert data["category"] == "general_query"

    def test_submit_missing_query_returns_422(self, client):
        response = client.post("/api/v1/cases", json={})
        assert response.status_code == 422

    def test_submit_includes_poll_message(self, client):
        response = client.post(
            "/api/v1/cases",
            json={"query": "Trade query."},
        )
        assert "Poll" in response.json()["message"] or "poll" in response.json()["message"].lower()


# ---------------------------------------------------------------------------
# GET /api/v1/cases
# ---------------------------------------------------------------------------

class TestListCases:
    def test_empty_list(self, client):
        response = client.get("/api/v1/cases")
        assert response.status_code == 200
        assert response.json() == []

    def test_lists_submitted_cases(self, client):
        client.post("/api/v1/cases", json={"query": "Settlement issue."})
        client.post("/api/v1/cases", json={"query": "Confirmation problem."})
        response = client.get("/api/v1/cases")
        assert len(response.json()) >= 2

    def test_filter_by_status_in_progress(self, client):
        _seed_case(status=CaseStatus.IN_PROGRESS)
        _seed_resolved_case()
        response = client.get("/api/v1/cases?status=in_progress")
        assert response.status_code == 200
        results = response.json()
        assert all(c["status"] == "in_progress" for c in results)

    def test_filter_by_invalid_status_returns_400(self, client):
        response = client.get("/api/v1/cases?status=invalid_status")
        assert response.status_code == 400

    def test_filter_by_pending_review(self, client):
        _seed_pending_review_case()
        response = client.get("/api/v1/cases?status=pending_review")
        assert response.status_code == 200
        assert len(response.json()) >= 1


# ---------------------------------------------------------------------------
# GET /api/v1/cases/{case_id}
# ---------------------------------------------------------------------------

class TestGetCase:
    def test_get_existing_case(self, client):
        case = _seed_resolved_case()
        response = client.get(f"/api/v1/cases/{case.case_id}")
        assert response.status_code == 200
        data = response.json()
        assert data["case_id"] == case.case_id

    def test_get_nonexistent_case_returns_404(self, client):
        response = client.get("/api/v1/cases/CASE-NOTEXIST")
        assert response.status_code == 404

    def test_resolved_case_has_verdict(self, client):
        case = _seed_resolved_case()
        response = client.get(f"/api/v1/cases/{case.case_id}")
        assert response.json()["verdict"] == "Settlement Failed"

    def test_resolved_case_has_email_draft(self, client):
        case = _seed_resolved_case()
        response = client.get(f"/api/v1/cases/{case.case_id}")
        assert response.json()["email_draft"] is not None
        assert "Dear Client" in response.json()["email_draft"]

    def test_unresolved_case_has_no_verdict(self, client):
        case = _seed_case(status=CaseStatus.IN_PROGRESS)
        response = client.get(f"/api/v1/cases/{case.case_id}")
        assert response.json()["verdict"] is None


# ---------------------------------------------------------------------------
# POST /api/v1/cases/{case_id}/review  (Human-in-the-loop)
# ---------------------------------------------------------------------------

class TestReviewCase:
    def test_approve_pending_case(self, client):
        case = _seed_pending_review_case()
        response = client.post(
            f"/api/v1/cases/{case.case_id}/review",
            json={"approved": True, "reviewer_id": "john.doe", "reviewer_notes": "Looks correct."},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["approved"] is True
        assert data["new_status"] == "resolved"

    def test_reject_pending_case(self, client):
        case = _seed_pending_review_case()
        response = client.post(
            f"/api/v1/cases/{case.case_id}/review",
            json={"approved": False, "reviewer_notes": "Need more evidence."},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["approved"] is False
        assert data["new_status"] == "in_progress"

    def test_review_non_pending_case_returns_409(self, client):
        case = _seed_resolved_case()
        response = client.post(
            f"/api/v1/cases/{case.case_id}/review",
            json={"approved": True},
        )
        assert response.status_code == 409

    def test_review_nonexistent_case_returns_404(self, client):
        response = client.post(
            "/api/v1/cases/CASE-NOTEXIST/review",
            json={"approved": True},
        )
        assert response.status_code == 404

    def test_approve_stores_review_decision(self, client):
        case = _seed_pending_review_case()
        client.post(
            f"/api/v1/cases/{case.case_id}/review",
            json={"approved": True, "reviewer_id": "alice"},
        )
        get_resp = client.get(f"/api/v1/cases/{case.case_id}")
        review = get_resp.json()["review"]
        assert review is not None
        assert review["reviewer_id"] == "alice"

    def test_reject_clears_conclusion(self, client):
        case = _seed_pending_review_case()
        client.post(
            f"/api/v1/cases/{case.case_id}/review",
            json={"approved": False, "reviewer_notes": "Needs rework."},
        )
        get_resp = client.get(f"/api/v1/cases/{case.case_id}")
        assert get_resp.json()["verdict"] is None


# ---------------------------------------------------------------------------
# DELETE /api/v1/cases/{case_id}
# ---------------------------------------------------------------------------

class TestDeleteCase:
    def test_delete_existing_case(self, client):
        case = _seed_resolved_case()
        response = client.delete(f"/api/v1/cases/{case.case_id}")
        assert response.status_code == 204

    def test_deleted_case_not_found(self, client):
        case = _seed_resolved_case()
        client.delete(f"/api/v1/cases/{case.case_id}")
        response = client.get(f"/api/v1/cases/{case.case_id}")
        assert response.status_code == 404

    def test_delete_nonexistent_returns_404(self, client):
        response = client.delete("/api/v1/cases/CASE-GHOST")
        assert response.status_code == 404
