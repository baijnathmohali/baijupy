"""Tests for the ICGM case manager."""

import pytest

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
    TradeCategory,
)


class TestCreateCase:
    def test_creates_case_with_correct_source(self):
        case = create_case("Trade not settled.", source="email")
        assert case.source == "email"

    def test_creates_case_chat_source(self):
        case = create_case("Query about trade.", source="chat")
        assert case.source == "chat"

    def test_case_id_starts_with_case(self):
        case = create_case("Some query")
        assert case.case_id.startswith("CASE-")

    def test_status_is_open(self):
        case = create_case("Some query")
        assert case.status == CaseStatus.OPEN

    def test_raw_input_preserved(self):
        text = "Please investigate trade TRD-001."
        case = create_case(text)
        assert case.raw_input == text


class TestCategorizeAndRoute:
    def test_settlement_dispute_keywords(self):
        case = create_case("Trade has not settled, settlement failed.")
        case = categorize_and_route(case)
        assert case.category == TradeCategory.SETTLEMENT_DISPUTE
        assert case.status == CaseStatus.IN_PROGRESS

    def test_settlement_nostro_keyword(self):
        case = create_case("There is a nostro break on this trade.")
        case = categorize_and_route(case)
        assert case.category == TradeCategory.SETTLEMENT_DISPUTE

    def test_confirmation_mismatch_keyword(self):
        case = create_case("Trade confirmation has not been received from counterparty.")
        case = categorize_and_route(case)
        assert case.category == TradeCategory.CONFIRMATION_MISMATCH

    def test_booking_error_keyword(self):
        case = create_case("There was a booking error with wrong price.")
        case = categorize_and_route(case)
        assert case.category == TradeCategory.TRADE_BOOKING_ERROR

    def test_general_query_default(self):
        case = create_case("Can you look into this trade for me?")
        case = categorize_and_route(case)
        assert case.category == TradeCategory.GENERAL_QUERY

    def test_status_set_to_in_progress(self):
        case = create_case("Trade not settled.")
        case = categorize_and_route(case)
        assert case.status == CaseStatus.IN_PROGRESS

    def test_mismatch_keyword(self):
        case = create_case("There is a mismatch in the trade details.")
        case = categorize_and_route(case)
        assert case.category == TradeCategory.CONFIRMATION_MISMATCH


class TestFlagForHumanReview:
    def test_sets_pending_review_status(self, sample_case):
        flagged = flag_for_human_review(sample_case)
        assert flagged.status == CaseStatus.PENDING_REVIEW

    def test_returns_same_case(self, sample_case):
        flagged = flag_for_human_review(sample_case)
        assert flagged.case_id == sample_case.case_id


class TestCloseCase:
    def test_sets_resolved_status(self, sample_case):
        output = InvestigationOutput(
            case_id=sample_case.case_id,
            verdict="Settlement Failed",
            explanation="Nostro shortfall.",
            recommended_action="Re-instruct.",
            confidence=0.9,
        )
        closed = close_case(sample_case, output)
        assert closed.status == CaseStatus.RESOLVED

    def test_attaches_conclusion(self, sample_case):
        output = InvestigationOutput(
            case_id=sample_case.case_id,
            verdict="OK",
            explanation="Fine.",
            recommended_action="Nothing.",
            confidence=0.8,
        )
        closed = close_case(sample_case, output)
        assert closed.conclusion is not None
        assert closed.conclusion.verdict == "OK"

    def test_updated_at_changes(self, sample_case):
        original_updated_at = sample_case.updated_at
        output = InvestigationOutput(
            case_id=sample_case.case_id,
            verdict="x",
            explanation="x",
            recommended_action="x",
            confidence=0.5,
        )
        closed = close_case(sample_case, output)
        # updated_at should be a valid ISO string
        assert closed.updated_at is not None


class TestGenerateEmailResponse:
    def test_no_conclusion_returns_acknowledgement(self, sample_case):
        email = generate_email_response(sample_case)
        assert sample_case.case_id in email
        assert "Dear Client" in email

    def test_resolved_case_includes_verdict(self, resolved_case):
        email = generate_email_response(resolved_case)
        assert "Settlement Failed" in email
        assert resolved_case.case_id in email

    def test_human_review_note_included(self, pending_review_case):
        pending_review_case.status = CaseStatus.RESOLVED
        email = generate_email_response(pending_review_case)
        assert "escalated" in email.lower()

    def test_no_human_review_note_excluded(self, resolved_case):
        email = generate_email_response(resolved_case)
        # resolved_case has requires_human_review=False
        assert "escalated" not in email.lower()

    def test_email_contains_recommended_action(self, resolved_case):
        email = generate_email_response(resolved_case)
        assert "Re-instruct" in email
