"""Tests for the MCP server tools and resources.

Tests call the tool/resource functions directly (not via MCP transport)
so they run fast without a subprocess or network connection.
"""

from __future__ import annotations

import json

import pytest

from trade_investigation.icgm.case_manager import (
    categorize_and_route,
    close_case,
    create_case,
    flag_for_human_review,
)
from trade_investigation.models.schemas import (
    CaseStatus,
    InvestigationOutput,
)
from trade_investigation.mcp.server import (
    classify_trade_event_tool,
    generate_email_draft,
    get_case,
    list_cases,
    query_booking_system,
    query_counterparty_data,
    query_settlement_system,
    resource_get_case,
    resource_list_cases,
    resource_pending_reviews,
    resource_taxonomy,
    review_case,
    submit_investigation,
)
from trade_investigation.store import case_store


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _seed_resolved():
    case = create_case("Trade TRD-20240315-001 has not settled.", source="test")
    categorize_and_route(case)
    output = InvestigationOutput(
        case_id=case.case_id,
        verdict="Settlement Failed",
        explanation="Nostro shortfall.",
        recommended_action="Re-instruct.",
        confidence=0.9,
        requires_human_review=False,
    )
    close_case(case, output)
    case_store.save_sync(case)
    return case


def _seed_pending_review():
    case = create_case("Confirmation not received from counterparty.", source="test")
    categorize_and_route(case)
    output = InvestigationOutput(
        case_id=case.case_id,
        verdict="Confirmation Mismatch",
        explanation="No confirmation.",
        recommended_action="Contact counterparty.",
        confidence=0.60,
        requires_human_review=True,
    )
    case.conclusion = output
    flag_for_human_review(case)
    case_store.save_sync(case)
    return case


# ===========================================================================
# submit_investigation tool
# ===========================================================================

class TestSubmitInvestigation:
    def test_returns_json_string(self):
        result = submit_investigation("Trade TRD-20240315-001 not settled.")
        data = json.loads(result)
        assert "case_id" in data

    def test_settlement_query_produces_verdict(self):
        result = json.loads(
            submit_investigation("Trade has not settled on settlement date.")
        )
        assert result["verdict"] == "Settlement Failed"

    def test_confirmation_query_requires_review(self):
        result = json.loads(
            submit_investigation("Trade not confirmed by counterparty.")
        )
        assert result["requires_human_review"] is True

    def test_case_saved_to_store(self):
        result = json.loads(submit_investigation("Trade query."))
        case_id = result["case_id"]
        assert case_store.get_sync(case_id) is not None

    def test_source_parameter(self):
        result = json.loads(
            submit_investigation("Some query.", source="test_source")
        )
        case = case_store.get_sync(result["case_id"])
        assert case.source == "test_source"

    def test_has_confidence_score(self):
        result = json.loads(submit_investigation("Trade not settled."))
        assert 0.0 <= result["confidence"] <= 1.0


# ===========================================================================
# get_case tool
# ===========================================================================

class TestGetCase:
    def test_returns_full_case_details(self):
        case = _seed_resolved()
        result = json.loads(get_case(case.case_id))
        assert result["case_id"] == case.case_id
        assert result["verdict"] == "Settlement Failed"

    def test_not_found_returns_error(self):
        result = json.loads(get_case("CASE-NOTEXIST"))
        assert "error" in result

    def test_has_email_draft_for_resolved_case(self):
        case = _seed_resolved()
        result = json.loads(get_case(case.case_id))
        assert result["email_draft"] is not None
        assert "Dear Client" in result["email_draft"]

    def test_unresolved_case_no_verdict(self):
        case = create_case("Some query", source="test")
        case_store.save_sync(case)
        result = json.loads(get_case(case.case_id))
        assert result["verdict"] is None


# ===========================================================================
# list_cases tool
# ===========================================================================

class TestListCases:
    def test_empty_store_returns_empty_list(self):
        result = json.loads(list_cases())
        assert result == []

    def test_returns_all_cases(self):
        _seed_resolved()
        _seed_pending_review()
        result = json.loads(list_cases())
        assert len(result) == 2

    def test_filter_by_status(self):
        _seed_resolved()
        _seed_pending_review()
        result = json.loads(list_cases(status="pending_review"))
        assert all(c["status"] == "pending_review" for c in result)

    def test_filter_resolved(self):
        _seed_resolved()
        _seed_pending_review()
        result = json.loads(list_cases(status="resolved"))
        assert len(result) == 1

    def test_invalid_status_returns_error(self):
        result = json.loads(list_cases(status="bad_status"))
        assert "error" in result


# ===========================================================================
# review_case tool
# ===========================================================================

class TestReviewCase:
    def test_approve_pending_case(self):
        case = _seed_pending_review()
        result = json.loads(review_case(case.case_id, approved=True))
        assert result["approved"] is True
        assert result["new_status"] == "resolved"

    def test_reject_pending_case(self):
        case = _seed_pending_review()
        result = json.loads(
            review_case(case.case_id, approved=False, reviewer_notes="Needs more data.")
        )
        assert result["approved"] is False
        assert result["new_status"] == "in_progress"

    def test_reject_clears_conclusion(self):
        case = _seed_pending_review()
        review_case(case.case_id, approved=False)
        updated = case_store.get_sync(case.case_id)
        assert updated.conclusion is None

    def test_review_non_pending_returns_error(self):
        case = _seed_resolved()
        result = json.loads(review_case(case.case_id, approved=True))
        assert "error" in result

    def test_review_nonexistent_returns_error(self):
        result = json.loads(review_case("CASE-GHOST", approved=True))
        assert "error" in result

    def test_reviewer_id_stored(self):
        case = _seed_pending_review()
        review_case(case.case_id, approved=True, reviewer_id="alice")
        updated = case_store.get_sync(case.case_id)
        assert updated.review.reviewer_id == "alice"


# ===========================================================================
# classify_trade_event_tool
# ===========================================================================

class TestClassifyTradeEventTool:
    def test_no_flags_returns_booking(self):
        result = json.loads(classify_trade_event_tool())
        assert result["stage"] == "TRADE_BOOKING"

    def test_booked_returns_confirmation(self):
        result = json.loads(classify_trade_event_tool(booked=True))
        assert result["stage"] == "CONFIRMATION"

    def test_disputed_returns_dispute(self):
        result = json.loads(classify_trade_event_tool(booked=True, confirmed=True, disputed=True))
        assert result["stage"] == "DISPUTE"

    def test_result_has_description(self):
        result = json.loads(classify_trade_event_tool(booked=True))
        assert "description" in result


# ===========================================================================
# Data source tools
# ===========================================================================

class TestDataSourceTools:
    def test_booking_system_known_trade(self):
        result = json.loads(query_booking_system("TRD-20240315-001"))
        assert result["found"] is True

    def test_booking_system_unknown_trade(self):
        result = json.loads(query_booking_system("TRD-UNKNOWN"))
        assert result["found"] is False

    def test_settlement_system_failed(self):
        result = json.loads(query_settlement_system("TRD-20240315-001"))
        assert result["data"]["settlement_status"] == "FAILED"

    def test_settlement_system_unknown(self):
        result = json.loads(query_settlement_system("TRD-UNKNOWN"))
        assert result["found"] is False

    def test_counterparty_data_found(self):
        result = json.loads(query_counterparty_data("ABC Corp"))
        assert result["found"] is True

    def test_counterparty_data_not_found(self):
        result = json.loads(query_counterparty_data("No Such Bank"))
        assert result["found"] is False


# ===========================================================================
# generate_email_draft tool
# ===========================================================================

class TestGenerateEmailDraft:
    def test_resolved_case_has_email(self):
        case = _seed_resolved()
        result = generate_email_draft(case.case_id)
        assert "Dear Client" in result
        assert case.case_id in result

    def test_not_found_returns_error_string(self):
        result = generate_email_draft("CASE-NOTEXIST")
        assert "Error" in result or "not found" in result.lower()


# ===========================================================================
# Resources
# ===========================================================================

class TestResources:
    def test_list_cases_resource_empty(self):
        result = json.loads(resource_list_cases())
        assert result == []

    def test_list_cases_resource_with_data(self):
        _seed_resolved()
        result = json.loads(resource_list_cases())
        assert len(result) == 1

    def test_get_case_resource(self):
        case = _seed_resolved()
        result = json.loads(resource_get_case(case.case_id))
        assert result["case_id"] == case.case_id

    def test_get_case_resource_not_found(self):
        result = json.loads(resource_get_case("CASE-NOTEXIST"))
        assert "error" in result

    def test_taxonomy_resource_has_stages(self):
        result = json.loads(resource_taxonomy())
        assert "stages" in result
        assert len(result["stages"]) == 6

    def test_taxonomy_stages_ordered(self):
        result = json.loads(resource_taxonomy())
        orders = [s["order"] for s in result["stages"]]
        assert orders == sorted(orders)

    def test_pending_reviews_empty(self):
        result = json.loads(resource_pending_reviews())
        assert result == []

    def test_pending_reviews_shows_pending_cases(self):
        _seed_pending_review()
        result = json.loads(resource_pending_reviews())
        assert len(result) == 1
        assert result[0]["verdict"] == "Confirmation Mismatch"
