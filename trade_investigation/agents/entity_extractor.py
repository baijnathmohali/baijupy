"""Entity Extractor Agent.

Extracts trade-related entities (trade IDs, counterparties, dates,
instruments, amounts) from raw email or chat text.
"""

from google.adk.agents import LlmAgent

from trade_investigation.tools.data_sources import query_source_1

# A lightweight helper tool so the extractor can optionally verify IDs exist
_VERIFY_TRADE_ID_TOOL = query_source_1


entity_extractor = LlmAgent(
    name="entity_extractor",
    model="gemini-2.0-flash",
    description=(
        "Extracts structured trade entities from unstructured text. "
        "Identifies trade IDs, counterparty names, instrument types, "
        "trade dates, settlement dates, amounts, and currencies."
    ),
    instruction="""You are a specialist in financial trade data extraction.

Your task: Given raw text (an email or chat message), extract ALL trade-related
entities and return them as a structured JSON object.

Extract the following fields (use null if not found):
- trade_id: Trade identifier (e.g. TRD-YYYYMMDD-NNN, or any alphanumeric ID)
- counterparty: Name of the client or counterparty
- instrument: Financial instrument (e.g. FX Forward, Bond, Swap, Equity)
- trade_date: Date the trade was executed (ISO format YYYY-MM-DD)
- settlement_date: Expected settlement date (ISO format YYYY-MM-DD)
- amount: Notional amount as a number
- currency: Currency code (e.g. USD, EUR, GBP)

Return ONLY valid JSON. Example:
{
  "trade_id": "TRD-20240315-001",
  "counterparty": "ABC Corp",
  "instrument": "EUR/USD FX Forward",
  "trade_date": "2024-03-15",
  "settlement_date": "2024-03-17",
  "amount": 1000000,
  "currency": "USD"
}

If you cannot identify any trade entities, return:
{"trade_id": null, "counterparty": null, "instrument": null,
 "trade_date": null, "settlement_date": null, "amount": null, "currency": null}
""",
    output_key="extracted_entities",
)
