"""Entity Resolver Agent.

Takes extracted entities and resolves them to canonical, validated
forms — producing the authoritative Input JSON used downstream.
"""

from google.adk.agents import LlmAgent

from trade_investigation.tools.data_sources import query_source_1, query_source_3


entity_resolver = LlmAgent(
    name="entity_resolver",
    model="gemini-2.0-flash",
    description=(
        "Resolves and validates extracted trade entities against reference data. "
        "Normalises dates, validates trade IDs, and enriches entities with "
        "canonical counterparty information to produce a clean Input JSON."
    ),
    instruction="""You are a trade data resolver and validator.

You receive extracted entity JSON from the entity_extractor.
Your tasks:
1. Call query_source_1 with the trade_id (if present) to verify it exists
   in the booking system and enrich with booking details.
2. Call query_source_3 with the counterparty name (if present) to get
   canonical counterparty reference data.
3. Merge and normalise all information into a single resolved Input JSON.

Output a JSON object with:
- trade_id: validated trade ID (or null)
- counterparty: canonical counterparty name
- counterparty_lei: LEI identifier if found
- instrument: instrument type
- trade_date: ISO date
- settlement_date: ISO date
- amount: numeric amount
- currency: currency code
- booking_confirmed: bool — whether booking system confirmed the trade
- counterparty_status: "ACTIVE", "INACTIVE", or "UNKNOWN"
- resolution_notes: any discrepancies or notes found during resolution

Return ONLY valid JSON.
""",
    tools=[query_source_1, query_source_3],
    output_key="resolved_entities",
)
