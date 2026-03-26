"""Tests for the trade lifecycle taxonomy tool."""

import pytest

from trade_investigation.tools.taxonomy import LIFECYCLE_SEQUENCE, classify_trade_event
from trade_investigation.models.schemas import TradeLifecycleStage


class TestClassifyTradeEvent:
    def test_no_flags_returns_trade_booking(self):
        result = classify_trade_event()
        assert result["stage"] == TradeLifecycleStage.TRADE_BOOKING.value

    def test_booked_only_returns_confirmation(self):
        result = classify_trade_event(booked=True)
        assert result["stage"] == TradeLifecycleStage.CONFIRMATION.value

    def test_booked_and_confirmed_returns_settlement(self):
        result = classify_trade_event(booked=True, confirmed=True)
        assert result["stage"] == TradeLifecycleStage.SETTLEMENT.value

    def test_settled_returns_reconciliation(self):
        result = classify_trade_event(booked=True, confirmed=True, settled=True)
        assert result["stage"] == TradeLifecycleStage.RECONCILIATION.value

    def test_fully_reconciled_returns_resolution(self):
        result = classify_trade_event(
            booked=True, confirmed=True, settled=True, reconciled=True
        )
        assert result["stage"] == TradeLifecycleStage.RESOLUTION.value

    def test_dispute_flag_returns_dispute(self):
        result = classify_trade_event(booked=True, confirmed=True, disputed=True)
        assert result["stage"] == TradeLifecycleStage.DISPUTE.value

    def test_dispute_after_settlement(self):
        result = classify_trade_event(
            booked=True, confirmed=True, settled=True, disputed=True
        )
        assert result["stage"] == TradeLifecycleStage.DISPUTE.value

    def test_result_has_description(self):
        result = classify_trade_event(booked=True)
        assert "description" in result
        assert len(result["description"]) > 0

    def test_all_stages_have_descriptions(self):
        scenarios = [
            {},
            {"booked": True},
            {"booked": True, "confirmed": True},
            {"booked": True, "confirmed": True, "settled": True},
            {"booked": True, "confirmed": True, "settled": True, "reconciled": True},
            {"booked": True, "disputed": True},
        ]
        for kwargs in scenarios:
            result = classify_trade_event(**kwargs)
            assert result["description"]

    def test_return_type_is_dict(self):
        result = classify_trade_event()
        assert isinstance(result, dict)

    def test_stage_key_present(self):
        result = classify_trade_event()
        assert "stage" in result


class TestLifecycleSequence:
    def test_sequence_starts_with_booking(self):
        assert LIFECYCLE_SEQUENCE[0] == TradeLifecycleStage.TRADE_BOOKING

    def test_sequence_ends_with_resolution(self):
        assert LIFECYCLE_SEQUENCE[-1] == TradeLifecycleStage.RESOLUTION

    def test_sequence_has_six_stages(self):
        assert len(LIFECYCLE_SEQUENCE) == 6

    def test_dispute_before_resolution(self):
        dispute_idx = LIFECYCLE_SEQUENCE.index(TradeLifecycleStage.DISPUTE)
        resolution_idx = LIFECYCLE_SEQUENCE.index(TradeLifecycleStage.RESOLUTION)
        assert dispute_idx < resolution_idx
