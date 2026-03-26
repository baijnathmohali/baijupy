"""
MCP Server for Trade Investigation System.

Provides 8 tools for querying trade data:
  - lookup_trade
  - get_trade_lifecycle_events
  - check_settlement_status
  - lookup_counterparty
  - search_trades_by_criteria
  - get_position_data
  - classify_dispute_type
  - generate_case_reference

Run standalone:
    python -m trade_investigator.mcp_server.server
"""

import json
import uuid
from datetime import datetime

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

# ---------------------------------------------------------------------------
# Mock data — realistic financial trade records
# ---------------------------------------------------------------------------

COUNTERPARTIES: dict[str, dict] = {
    "CP-001": {
        "id": "CP-001",
        "legal_name": "Barclays Bank PLC",
        "short_name": "Barclays",
        "lei": "G5GSEF7VJP5I7OUK5573",
        "bic": "BARCGB22",
        "country": "UK",
        "relationship_manager": "Alice Brown",
        "aliases": ["barclays", "barclays bank", "barclay"],
    },
    "CP-002": {
        "id": "CP-002",
        "legal_name": "JPMorgan Chase Bank N.A.",
        "short_name": "JPMorgan",
        "lei": "7H6GLXDRUGQFU57RNE97",
        "bic": "CHASUS33",
        "country": "US",
        "relationship_manager": "Bob Chen",
        "aliases": ["jpmorgan", "jp morgan", "j.p. morgan", "jpmc", "j.p. morgan securities plc"],
    },
    "CP-003": {
        "id": "CP-003",
        "legal_name": "Goldman Sachs International",
        "short_name": "Goldman Sachs",
        "lei": "W22LROWP2IHZNBB6K528",
        "bic": "GOLDSLN1",
        "country": "UK",
        "relationship_manager": "Carol Davis",
        "aliases": ["goldman", "goldman sachs", "gs"],
    },
    "CP-004": {
        "id": "CP-004",
        "legal_name": "HSBC Bank PLC",
        "short_name": "HSBC",
        "lei": "MP6I5ZYZBEU3UXPYFY54",
        "bic": "MIDLGB22",
        "country": "UK",
        "relationship_manager": "David Kim",
        "aliases": ["hsbc", "hsbc bank"],
    },
}

TRADES: dict[str, dict] = {
    "TRD-2026-00142": {
        "trade_id": "TRD-2026-00142",
        "instrument": "EUR/USD FX Spot",
        "asset_class": "FX_SPOT",
        "counterparty_id": "CP-001",
        "direction": "BUY",
        "notional_amount": 10_000_000,
        "notional_currency": "EUR",
        "price": 1.0850,
        "price_currency": "USD",
        "settlement_amount": 10_850_000,
        "settlement_currency": "USD",
        "trade_date": "2026-03-24",
        "settlement_date": "2026-03-26",
        "status": "settlement_failed",
        "trader": "FX Desk - Frankfurt",
        "book": "FX-PROP-01",
        "isin": None,
        "cusip": None,
        "our_account": "DB-FX-NOSTRO-EUR",
        "counterparty_account": "BARC-USD-NOSTRO",
        "ssi_reference": "SSI-BARC-USD-001",
    },
    "TRD-2026-00143": {
        "trade_id": "TRD-2026-00143",
        "instrument": "German Federal Bond 2.5% 2036",
        "asset_class": "BOND",
        "counterparty_id": "CP-002",
        "direction": "SELL",
        "notional_amount": 5_000_000,
        "notional_currency": "EUR",
        "price": 98.750,
        "price_currency": "EUR",
        "settlement_amount": 4_937_500,
        "settlement_currency": "EUR",
        "trade_date": "2026-03-25",
        "settlement_date": "2026-03-27",
        "status": "confirmed",
        "trader": "Fixed Income Desk",
        "book": "FI-CREDIT-02",
        "isin": "DE0001102580",
        "cusip": None,
        "our_account": "DB-BOND-CUSTODY-EUR",
        "counterparty_account": "JPMNY-BOND-ACCOUNT",
        "ssi_reference": "SSI-JPMNY-EUR-002",
    },
    "TRD-2026-00144": {
        "trade_id": "TRD-2026-00144",
        "instrument": "EUR/GBP FX Forward 3M",
        "asset_class": "FX_FORWARD",
        "counterparty_id": "CP-003",
        "direction": "SELL",
        "notional_amount": 20_000_000,
        "notional_currency": "EUR",
        "price": 0.8540,
        "price_currency": "GBP",
        "settlement_amount": 17_080_000,
        "settlement_currency": "GBP",
        "trade_date": "2026-03-20",
        "settlement_date": "2026-06-20",
        "status": "allocated",
        "trader": "FX Desk - London",
        "book": "FX-HEDGE-03",
        "isin": None,
        "cusip": None,
        "our_account": "DB-FX-NOSTRO-GBP",
        "counterparty_account": "GS-GBP-ACCOUNT",
        "ssi_reference": "SSI-GS-GBP-003",
    },
    "TRD-2026-00139": {
        "trade_id": "TRD-2026-00139",
        "instrument": "USD/JPY FX Spot",
        "asset_class": "FX_SPOT",
        "counterparty_id": "CP-004",
        "direction": "BUY",
        "notional_amount": 5_000_000,
        "notional_currency": "USD",
        "price": 149.50,
        "price_currency": "JPY",
        "settlement_amount": 747_500_000,
        "settlement_currency": "JPY",
        "trade_date": "2026-03-24",
        "settlement_date": "2026-03-26",
        "status": "settled",
        "trader": "FX Desk - Frankfurt",
        "book": "FX-PROP-01",
        "isin": None,
        "cusip": None,
        "our_account": "DB-FX-NOSTRO-JPY",
        "counterparty_account": "HSBC-JPY-NOSTRO",
        "ssi_reference": "SSI-HSBC-JPY-004",
    },
    "TRD-2026-00130": {
        "trade_id": "TRD-2026-00130",
        "instrument": "Apple Inc. Common Stock",
        "asset_class": "EQUITY",
        "counterparty_id": "CP-002",
        "direction": "BUY",
        "notional_amount": 10_000,
        "notional_currency": "SHARES",
        "price": 175.50,
        "price_currency": "USD",
        "settlement_amount": 1_755_000,
        "settlement_currency": "USD",
        "trade_date": "2026-03-20",
        "settlement_date": "2026-03-22",
        "status": "settled",
        "trader": "Equity Desk",
        "book": "EQ-FLOW-01",
        "isin": "US0378331005",
        "cusip": "037833100",
        "our_account": "DB-EQ-CUSTODY-USD",
        "counterparty_account": "JPMNY-EQ-ACCOUNT",
        "ssi_reference": "SSI-JPMNY-USD-005",
    },
}

LIFECYCLE_EVENTS: dict[str, list[dict]] = {
    "TRD-2026-00142": [
        {"event": "booked", "timestamp": "2026-03-24T10:15:00Z", "details": "Trade booked by FX Desk", "status": "completed"},
        {"event": "confirmed", "timestamp": "2026-03-24T14:30:00Z", "details": "Confirmed via SWIFT MT300 with Barclays", "status": "completed"},
        {"event": "allocated", "timestamp": "2026-03-24T16:00:00Z", "details": "Allocated to FX-PROP-01 book", "status": "completed"},
        {"event": "settlement_instructed", "timestamp": "2026-03-25T08:00:00Z", "details": "SWIFT MT202 sent to JP Morgan for USD delivery", "status": "completed"},
        {"event": "settlement_failed", "timestamp": "2026-03-26T11:30:00Z", "details": "SWIFT NACK received — BIC mismatch in SSI. Expected CHASUS33, received BARCGB22", "status": "active"},
    ],
    "TRD-2026-00143": [
        {"event": "booked", "timestamp": "2026-03-25T09:00:00Z", "details": "Bond trade booked by Fixed Income Desk", "status": "completed"},
        {"event": "confirmed", "timestamp": "2026-03-25T13:00:00Z", "details": "Confirmation matched with JPMorgan via Euroclear", "status": "completed"},
    ],
    "TRD-2026-00144": [
        {"event": "booked", "timestamp": "2026-03-20T11:00:00Z", "details": "FX Forward booked", "status": "completed"},
        {"event": "confirmed", "timestamp": "2026-03-20T15:00:00Z", "details": "Confirmed with Goldman Sachs", "status": "completed"},
        {"event": "allocated", "timestamp": "2026-03-20T16:30:00Z", "details": "Allocated to hedge book", "status": "completed"},
    ],
    "TRD-2026-00139": [
        {"event": "booked", "timestamp": "2026-03-24T09:30:00Z", "details": "Trade booked", "status": "completed"},
        {"event": "confirmed", "timestamp": "2026-03-24T12:00:00Z", "details": "Confirmed", "status": "completed"},
        {"event": "allocated", "timestamp": "2026-03-24T14:00:00Z", "details": "Allocated", "status": "completed"},
        {"event": "settlement_instructed", "timestamp": "2026-03-25T08:00:00Z", "details": "Instructions sent", "status": "completed"},
        {"event": "settled", "timestamp": "2026-03-26T10:00:00Z", "details": "Successfully settled. JPY received via BoJ RTGS", "status": "completed"},
    ],
}

POSITIONS: dict[str, dict] = {
    "DB-FX-NOSTRO-EUR": {"account": "DB-FX-NOSTRO-EUR", "currency": "EUR", "balance": 45_000_000, "as_of": "2026-03-26"},
    "DB-FX-NOSTRO-USD": {"account": "DB-FX-NOSTRO-USD", "currency": "USD", "balance": 12_500_000, "as_of": "2026-03-26"},
    "DB-FX-NOSTRO-GBP": {"account": "DB-FX-NOSTRO-GBP", "currency": "GBP", "balance": 8_000_000, "as_of": "2026-03-26"},
    "DB-BOND-CUSTODY-EUR": {"account": "DB-BOND-CUSTODY-EUR", "currency": "EUR", "balance": 250_000_000, "as_of": "2026-03-26"},
}

SSI_DATABASE: dict[str, dict] = {
    "SSI-BARC-USD-001": {
        "reference": "SSI-BARC-USD-001",
        "counterparty": "Barclays Bank PLC",
        "currency": "USD",
        "correspondent_bank": "JP Morgan New York",
        "correspondent_bic": "CHASUS33",
        "account_number": "400123456789",
        "account_name": "Barclays Bank PLC USD Nostro",
        "last_updated": "2026-01-15",
        "status": "active",
    },
}

_case_counter = 123


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def _find_trade_by_partial_id(partial_id: str) -> dict | None:
    """Try to match a partial or approximate trade ID."""
    partial_id = partial_id.upper().strip()
    for tid, trade in TRADES.items():
        if partial_id in tid or tid in partial_id:
            return trade
    return None


def _find_counterparty_by_name(name: str) -> dict | None:
    """Fuzzy match counterparty by name or alias."""
    name_lower = name.lower().strip()
    for cp in COUNTERPARTIES.values():
        for alias in cp["aliases"]:
            if alias in name_lower or name_lower in alias:
                return cp
    return None


# ---------------------------------------------------------------------------
# MCP Server
# ---------------------------------------------------------------------------

app = Server("trade-investigator-mcp")


@app.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="lookup_trade",
            description="Look up trade details by trade ID. Returns instrument, counterparty, notional, price, dates, and status.",
            inputSchema={
                "type": "object",
                "properties": {
                    "trade_id": {"type": "string", "description": "The trade reference ID (e.g. TRD-2026-00142)"}
                },
                "required": ["trade_id"],
            },
        ),
        Tool(
            name="get_trade_lifecycle_events",
            description="Get all lifecycle events for a trade (booked, confirmed, allocated, settlement_instructed, settled, settlement_failed).",
            inputSchema={
                "type": "object",
                "properties": {
                    "trade_id": {"type": "string", "description": "The trade reference ID"}
                },
                "required": ["trade_id"],
            },
        ),
        Tool(
            name="check_settlement_status",
            description="Check the settlement status of a trade including fail reason, SSI details, and SWIFT messages.",
            inputSchema={
                "type": "object",
                "properties": {
                    "trade_id": {"type": "string", "description": "The trade reference ID"}
                },
                "required": ["trade_id"],
            },
        ),
        Tool(
            name="lookup_counterparty",
            description="Look up counterparty details by name or ID. Returns LEI, BIC, legal name, and relationship manager.",
            inputSchema={
                "type": "object",
                "properties": {
                    "name_or_id": {"type": "string", "description": "Counterparty name (e.g. 'Barclays') or internal ID (e.g. 'CP-001')"}
                },
                "required": ["name_or_id"],
            },
        ),
        Tool(
            name="search_trades_by_criteria",
            description="Search trades by counterparty, instrument, date range, or status.",
            inputSchema={
                "type": "object",
                "properties": {
                    "counterparty_name": {"type": "string", "description": "Counterparty name to filter by (optional)"},
                    "instrument_keyword": {"type": "string", "description": "Keyword to match in instrument name (optional)"},
                    "status": {"type": "string", "description": "Trade status to filter by (optional): booked, confirmed, allocated, settled, settlement_failed"},
                    "from_date": {"type": "string", "description": "Start date YYYY-MM-DD (optional)"},
                    "to_date": {"type": "string", "description": "End date YYYY-MM-DD (optional)"},
                    "isin": {"type": "string", "description": "ISIN to filter by (optional)"},
                },
                "required": [],
            },
        ),
        Tool(
            name="get_position_data",
            description="Get current account position/balance for a given account or currency.",
            inputSchema={
                "type": "object",
                "properties": {
                    "account_or_currency": {"type": "string", "description": "Account ID (e.g. DB-FX-NOSTRO-USD) or currency (e.g. USD)"}
                },
                "required": ["account_or_currency"],
            },
        ),
        Tool(
            name="classify_dispute_type",
            description="Classify the type of dispute based on the description. Returns one of: price_mismatch, quantity_dispute, settlement_failure, counterparty_mismatch, settlement_date_dispute.",
            inputSchema={
                "type": "object",
                "properties": {
                    "description": {"type": "string", "description": "Description of the dispute or email content"}
                },
                "required": ["description"],
            },
        ),
        Tool(
            name="generate_case_reference",
            description="Generate a new unique case reference number for an investigation.",
            inputSchema={
                "type": "object",
                "properties": {
                    "prefix": {"type": "string", "description": "Optional prefix (default: CASE)", "default": "CASE"}
                },
                "required": [],
            },
        ),
    ]


@app.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    global _case_counter

    if name == "lookup_trade":
        trade_id = arguments.get("trade_id", "").strip()
        trade = TRADES.get(trade_id.upper()) or _find_trade_by_partial_id(trade_id)
        if not trade:
            result = {"error": f"Trade '{trade_id}' not found", "searched_id": trade_id}
        else:
            cp = COUNTERPARTIES.get(trade["counterparty_id"], {})
            result = {**trade, "counterparty_name": cp.get("legal_name", "Unknown")}

    elif name == "get_trade_lifecycle_events":
        trade_id = arguments.get("trade_id", "").strip().upper()
        if trade_id not in LIFECYCLE_EVENTS:
            # try partial match
            matched = _find_trade_by_partial_id(trade_id)
            trade_id = matched["trade_id"] if matched else trade_id
        events = LIFECYCLE_EVENTS.get(trade_id)
        if not events:
            result = {"error": f"No lifecycle events found for trade '{trade_id}'"}
        else:
            result = {"trade_id": trade_id, "events": events, "total_events": len(events)}

    elif name == "check_settlement_status":
        trade_id = arguments.get("trade_id", "").strip().upper()
        trade = TRADES.get(trade_id) or _find_trade_by_partial_id(trade_id)
        if not trade:
            result = {"error": f"Trade '{trade_id}' not found"}
        else:
            ssi = SSI_DATABASE.get(trade.get("ssi_reference", ""), {})
            events = LIFECYCLE_EVENTS.get(trade["trade_id"], [])
            fail_event = next((e for e in events if e["event"] == "settlement_failed"), None)
            result = {
                "trade_id": trade["trade_id"],
                "status": trade["status"],
                "settlement_date": trade["settlement_date"],
                "settlement_amount": trade["settlement_amount"],
                "settlement_currency": trade["settlement_currency"],
                "ssi_details": ssi,
                "fail_reason": fail_event["details"] if fail_event else None,
                "is_failed": trade["status"] == "settlement_failed",
            }

    elif name == "lookup_counterparty":
        name_or_id = arguments.get("name_or_id", "").strip()
        cp = COUNTERPARTIES.get(name_or_id.upper()) or _find_counterparty_by_name(name_or_id)
        if not cp:
            result = {"error": f"Counterparty '{name_or_id}' not found"}
        else:
            result = cp

    elif name == "search_trades_by_criteria":
        results = list(TRADES.values())

        counterparty_name = arguments.get("counterparty_name", "")
        if counterparty_name:
            cp = _find_counterparty_by_name(counterparty_name)
            if cp:
                results = [t for t in results if t["counterparty_id"] == cp["id"]]
            else:
                results = []

        instrument_keyword = arguments.get("instrument_keyword", "")
        if instrument_keyword:
            kw = instrument_keyword.lower()
            results = [t for t in results if kw in t["instrument"].lower()]

        isin = arguments.get("isin", "")
        if isin:
            results = [t for t in results if t.get("isin") == isin]

        status = arguments.get("status", "")
        if status:
            results = [t for t in results if t["status"] == status]

        from_date = arguments.get("from_date", "")
        if from_date:
            results = [t for t in results if t["trade_date"] >= from_date]

        to_date = arguments.get("to_date", "")
        if to_date:
            results = [t for t in results if t["trade_date"] <= to_date]

        result = {"trades": results, "count": len(results)}

    elif name == "get_position_data":
        key = arguments.get("account_or_currency", "").strip()
        pos = POSITIONS.get(key)
        if not pos:
            # search by currency
            key_upper = key.upper()
            matches = [p for p in POSITIONS.values() if p["currency"] == key_upper]
            if matches:
                result = {"positions": matches}
            else:
                result = {"error": f"No position data found for '{key}'"}
        else:
            result = pos

    elif name == "classify_dispute_type":
        desc = arguments.get("description", "").lower()
        if any(w in desc for w in ["settlement", "fail", "swift", "nostro", "payment not received", "did not receive"]):
            dispute_type = "settlement_failure"
        elif any(w in desc for w in ["price", "rate", "cost", "clean", "dirty", "yield"]):
            dispute_type = "price_mismatch"
        elif any(w in desc for w in ["quantity", "notional", "amount", "shares", "units", "volume"]):
            dispute_type = "quantity_dispute"
        elif any(w in desc for w in ["counterparty", "entity", "lei", "bic", "wrong party", "who"]):
            dispute_type = "counterparty_mismatch"
        elif any(w in desc for w in ["date", "when", "settlement date", "value date", "t+"]):
            dispute_type = "settlement_date_dispute"
        else:
            dispute_type = "unknown"
        result = {
            "dispute_type": dispute_type,
            "confidence": 0.85 if dispute_type != "unknown" else 0.3,
        }

    elif name == "generate_case_reference":
        prefix = arguments.get("prefix", "CASE")
        year = datetime.now().year
        _case_counter += 1
        ref = f"{prefix}-{year}-{_case_counter:05d}"
        result = {
            "case_reference": ref,
            "generated_at": datetime.utcnow().isoformat() + "Z",
            "unique_id": str(uuid.uuid4()),
        }

    else:
        result = {"error": f"Unknown tool: {name}"}

    return [TextContent(type="text", text=json.dumps(result, indent=2))]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
