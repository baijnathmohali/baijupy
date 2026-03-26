"""Mock data sources for the Evidence Collector.

Source 1 — Trade Booking System
Source 2 — Settlement System
Source 3 — Counterparty Reference Data
"""

from datetime import datetime, timedelta
import random

# ---------------------------------------------------------------------------
# Mock trade database
# ---------------------------------------------------------------------------

_TRADE_BOOKING_DB: dict[str, dict] = {
    "TRD-20240315-001": {
        "trade_id": "TRD-20240315-001",
        "instrument": "EUR/USD FX Forward",
        "counterparty": "ABC Corp",
        "trade_date": "2024-03-15",
        "settlement_date": "2024-03-17",
        "amount": 1_000_000,
        "currency": "USD",
        "booked": True,
        "confirmed": True,
        "booking_system": "MUREX",
        "trader": "J. Smith",
    },
    "TRD-20240320-002": {
        "trade_id": "TRD-20240320-002",
        "instrument": "US Treasury Bond 10Y",
        "counterparty": "XYZ Bank",
        "trade_date": "2024-03-20",
        "settlement_date": "2024-03-22",
        "amount": 5_000_000,
        "currency": "USD",
        "booked": True,
        "confirmed": False,
        "booking_system": "MUREX",
        "trader": "A. Johnson",
    },
    "TRD-20240301-003": {
        "trade_id": "TRD-20240301-003",
        "instrument": "GBP Interest Rate Swap",
        "counterparty": "DEF Capital",
        "trade_date": "2024-03-01",
        "settlement_date": "2024-03-05",
        "amount": 10_000_000,
        "currency": "GBP",
        "booked": True,
        "confirmed": True,
        "booking_system": "CALYPSO",
        "trader": "R. Williams",
    },
}

_SETTLEMENT_DB: dict[str, dict] = {
    "TRD-20240315-001": {
        "trade_id": "TRD-20240315-001",
        "settled": False,
        "settlement_date": "2024-03-17",
        "actual_settlement_date": None,
        "settlement_status": "FAILED",
        "failure_reason": "Insufficient nostro balance at settlement time.",
        "custodian": "BNY Mellon",
        "swift_ref": "SWFT20240317001",
    },
    "TRD-20240320-002": {
        "trade_id": "TRD-20240320-002",
        "settled": False,
        "settlement_date": "2024-03-22",
        "actual_settlement_date": None,
        "settlement_status": "PENDING",
        "failure_reason": None,
        "custodian": "State Street",
        "swift_ref": None,
    },
    "TRD-20240301-003": {
        "trade_id": "TRD-20240301-003",
        "settled": True,
        "settlement_date": "2024-03-05",
        "actual_settlement_date": "2024-03-05",
        "settlement_status": "SETTLED",
        "failure_reason": None,
        "custodian": "Euroclear",
        "swift_ref": "SWFT20240305003",
    },
}

_COUNTERPARTY_DB: dict[str, dict] = {
    "ABC Corp": {
        "name": "ABC Corp",
        "lei": "549300ABCDEF123456",
        "country": "US",
        "credit_rating": "AA",
        "relationship_manager": "S. Davis",
        "status": "ACTIVE",
        "netting_agreement": True,
    },
    "XYZ Bank": {
        "name": "XYZ Bank",
        "lei": "549300XYZBANK78901",
        "country": "UK",
        "credit_rating": "A+",
        "relationship_manager": "M. Brown",
        "status": "ACTIVE",
        "netting_agreement": True,
    },
    "DEF Capital": {
        "name": "DEF Capital",
        "lei": "549300DEFCAP234567",
        "country": "DE",
        "credit_rating": "BBB+",
        "relationship_manager": "L. Mueller",
        "status": "ACTIVE",
        "netting_agreement": False,
    },
}


# ---------------------------------------------------------------------------
# Tool functions
# ---------------------------------------------------------------------------

def query_source_1(trade_id: str) -> dict:
    """Query the Trade Booking System (Source 1) for a trade record.

    Args:
        trade_id: The unique trade identifier (e.g. TRD-20240315-001).

    Returns:
        dict with booking details or a not-found message.
    """
    record = _TRADE_BOOKING_DB.get(trade_id)
    if record:
        return {"found": True, "source": "Trade Booking System (MUREX/CALYPSO)", "data": record}
    return {
        "found": False,
        "source": "Trade Booking System",
        "message": f"No booking record found for trade_id='{trade_id}'.",
    }


def query_source_2(trade_id: str) -> dict:
    """Query the Settlement System (Source 2) for settlement status.

    Args:
        trade_id: The unique trade identifier.

    Returns:
        dict with settlement status or a not-found message.
    """
    record = _SETTLEMENT_DB.get(trade_id)
    if record:
        return {"found": True, "source": "Settlement System", "data": record}
    return {
        "found": False,
        "source": "Settlement System",
        "message": f"No settlement record found for trade_id='{trade_id}'.",
    }


def query_source_3(counterparty: str) -> dict:
    """Query Counterparty Reference Data (Source 3).

    Args:
        counterparty: Counterparty name to look up.

    Returns:
        dict with counterparty reference data or a not-found message.
    """
    # Case-insensitive match
    for key, record in _COUNTERPARTY_DB.items():
        if key.lower() == counterparty.lower():
            return {"found": True, "source": "Counterparty Reference Data", "data": record}
    return {
        "found": False,
        "source": "Counterparty Reference Data",
        "message": f"No reference data found for counterparty='{counterparty}'.",
    }
