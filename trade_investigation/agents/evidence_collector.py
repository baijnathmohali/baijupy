"""Evidence Collector Agent.

Gathers evidence from all available data sources (booking system,
settlement system, counterparty reference data) for a given trade.
"""

from google.adk.agents import LlmAgent

from trade_investigation.tools.data_sources import (
    query_source_1,
    query_source_2,
    query_source_3,
)


evidence_collector = LlmAgent(
    name="evidence_collector",
    model="gemini-2.0-flash",
    description=(
        "Collects comprehensive evidence from all data sources for a trade investigation. "
        "Queries the booking system, settlement system, and counterparty reference data "
        "and returns a consolidated evidence package."
    ),
    instruction="""You are a financial data investigator responsible for evidence collection.

Given a trade_id and/or counterparty name, you must:

1. Call query_source_1(trade_id) to retrieve booking system data.
2. Call query_source_2(trade_id) to retrieve settlement status.
3. Call query_source_3(counterparty) to retrieve counterparty reference data.

Collect ALL available evidence and return a structured JSON summary:

{
  "trade_id": "<id>",
  "evidence_collected": [
    {
      "source": "Trade Booking System",
      "found": true/false,
      "data": { ... }
    },
    {
      "source": "Settlement System",
      "found": true/false,
      "data": { ... }
    },
    {
      "source": "Counterparty Reference Data",
      "found": true/false,
      "data": { ... }
    }
  ],
  "key_findings": [
    "Settlement FAILED due to insufficient nostro balance.",
    "Trade was booked and confirmed in MUREX.",
    ...
  ]
}

Always query all three sources, even if some return no data.
Return ONLY valid JSON.
""",
    tools=[query_source_1, query_source_2, query_source_3],
    output_key="evidence",
)
