"""Tests for mock data sources."""

import pytest

from trade_investigation.tools.data_sources import (
    query_source_1,
    query_source_2,
    query_source_3,
)


class TestQuerySource1:
    def test_known_trade_found(self):
        result = query_source_1("TRD-20240315-001")
        assert result["found"] is True

    def test_known_trade_has_booking_data(self):
        result = query_source_1("TRD-20240315-001")
        assert "data" in result
        assert result["data"]["trade_id"] == "TRD-20240315-001"

    def test_known_trade_source_name(self):
        result = query_source_1("TRD-20240315-001")
        assert "Trade Booking" in result["source"]

    def test_unknown_trade_not_found(self):
        result = query_source_1("TRD-NOTEXIST-999")
        assert result["found"] is False

    def test_unknown_trade_has_message(self):
        result = query_source_1("TRD-NOTEXIST-999")
        assert "message" in result

    def test_second_known_trade(self):
        result = query_source_1("TRD-20240320-002")
        assert result["found"] is True
        assert result["data"]["counterparty"] == "XYZ Bank"

    def test_third_known_trade(self):
        result = query_source_1("TRD-20240301-003")
        assert result["found"] is True
        assert result["data"]["instrument"] == "GBP Interest Rate Swap"


class TestQuerySource2:
    def test_failed_settlement(self):
        result = query_source_2("TRD-20240315-001")
        assert result["found"] is True
        assert result["data"]["settlement_status"] == "FAILED"

    def test_pending_settlement(self):
        result = query_source_2("TRD-20240320-002")
        assert result["found"] is True
        assert result["data"]["settlement_status"] == "PENDING"

    def test_completed_settlement(self):
        result = query_source_2("TRD-20240301-003")
        assert result["found"] is True
        assert result["data"]["settled"] is True

    def test_unknown_trade(self):
        result = query_source_2("TRD-UNKNOWN")
        assert result["found"] is False

    def test_failure_reason_present_for_failed(self):
        result = query_source_2("TRD-20240315-001")
        assert result["data"]["failure_reason"] is not None

    def test_source_name_correct(self):
        result = query_source_2("TRD-20240315-001")
        assert "Settlement" in result["source"]


class TestQuerySource3:
    def test_known_counterparty_found(self):
        result = query_source_3("ABC Corp")
        assert result["found"] is True

    def test_counterparty_has_lei(self):
        result = query_source_3("ABC Corp")
        assert "lei" in result["data"]

    def test_case_insensitive_lookup(self):
        result = query_source_3("abc corp")
        assert result["found"] is True

    def test_xyz_bank_found(self):
        result = query_source_3("XYZ Bank")
        assert result["found"] is True
        assert result["data"]["country"] == "UK"

    def test_def_capital_found(self):
        result = query_source_3("DEF Capital")
        assert result["found"] is True
        assert result["data"]["credit_rating"] == "BBB+"

    def test_unknown_counterparty_not_found(self):
        result = query_source_3("Unknown Entity")
        assert result["found"] is False

    def test_unknown_counterparty_has_message(self):
        result = query_source_3("No Such Bank")
        assert "message" in result

    def test_active_status(self):
        result = query_source_3("ABC Corp")
        assert result["data"]["status"] == "ACTIVE"
