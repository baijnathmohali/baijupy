"""Tests for Pydantic data models."""

import pytest
from pydantic import ValidationError

from trade_investigation.models.schemas import (
    CaseStatus,
    InvestigationCase,
    InvestigationOutput,
    ReviewDecision,
    TradeCategory,
    TradeEntity,
    TradeLifecycleStage,
)


class TestTradeEntity:
    def test_all_fields_optional(self):
        entity = TradeEntity()
        assert entity.trade_id is None
        assert entity.counterparty is None

    def test_full_entity(self):
        entity = TradeEntity(
            trade_id="TRD-001",
            counterparty="ABC Corp",
            instrument="FX Forward",
            trade_date="2024-03-15",
            settlement_date="2024-03-17",
            amount=1_000_000.0,
            currency="USD",
            lifecycle_stage=TradeLifecycleStage.SETTLEMENT,
        )
        assert entity.trade_id == "TRD-001"
        assert entity.lifecycle_stage == TradeLifecycleStage.SETTLEMENT

    def test_lifecycle_stage_enum_values(self):
        stages = [s.value for s in TradeLifecycleStage]
        assert "SETTLEMENT" in stages
        assert "DISPUTE" in stages
        assert "RESOLUTION" in stages


class TestInvestigationOutput:
    def test_valid_output(self):
        out = InvestigationOutput(
            case_id="CASE-001",
            verdict="Settlement Failed",
            explanation="Nostro shortfall.",
            recommended_action="Re-instruct.",
            confidence=0.9,
        )
        assert out.requires_human_review is False

    def test_confidence_bounds_upper(self):
        with pytest.raises(ValidationError):
            InvestigationOutput(
                case_id="CASE-001",
                verdict="x",
                explanation="x",
                recommended_action="x",
                confidence=1.5,
            )

    def test_confidence_bounds_lower(self):
        with pytest.raises(ValidationError):
            InvestigationOutput(
                case_id="CASE-001",
                verdict="x",
                explanation="x",
                recommended_action="x",
                confidence=-0.1,
            )

    def test_confidence_boundary_zero(self):
        out = InvestigationOutput(
            case_id="CASE-001",
            verdict="x",
            explanation="x",
            recommended_action="x",
            confidence=0.0,
        )
        assert out.confidence == 0.0

    def test_confidence_boundary_one(self):
        out = InvestigationOutput(
            case_id="CASE-001",
            verdict="x",
            explanation="x",
            recommended_action="x",
            confidence=1.0,
        )
        assert out.confidence == 1.0


class TestInvestigationCase:
    def test_default_status_is_open(self):
        case = InvestigationCase(source="email", raw_input="test")
        assert case.status == CaseStatus.OPEN

    def test_case_id_auto_generated(self):
        case = InvestigationCase(source="email", raw_input="test")
        assert case.case_id.startswith("CASE-")

    def test_two_cases_have_different_ids(self):
        c1 = InvestigationCase(source="email", raw_input="test")
        c2 = InvestigationCase(source="email", raw_input="test")
        assert c1.case_id != c2.case_id

    def test_case_with_conclusion(self, resolved_case):
        assert resolved_case.conclusion is not None
        assert resolved_case.status == CaseStatus.RESOLVED

    def test_review_field_defaults_none(self):
        case = InvestigationCase(source="chat", raw_input="test")
        assert case.review is None


class TestReviewDecision:
    def test_defaults(self):
        r = ReviewDecision(approved=True)
        assert r.reviewer_id == "mo_user"
        assert r.reviewer_notes == ""

    def test_rejection(self):
        r = ReviewDecision(approved=False, reviewer_notes="Incomplete evidence.")
        assert r.approved is False
        assert "Incomplete" in r.reviewer_notes


class TestEnums:
    def test_case_status_values(self):
        assert CaseStatus.PENDING_REVIEW.value == "pending_review"
        assert CaseStatus.RESOLVED.value == "resolved"

    def test_trade_category_values(self):
        assert TradeCategory.SETTLEMENT_DISPUTE.value == "settlement_dispute"
        assert TradeCategory.GENERAL_QUERY.value == "general_query"
