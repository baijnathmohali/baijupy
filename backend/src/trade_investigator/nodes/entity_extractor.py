"""
Entity Extractor node.

Uses Vertex AI (Gemini) to extract structured trade entities from the email:
  - trade_id, counterparty, instrument, amount, currency, dates, isin, direction
"""

from __future__ import annotations

import json
import os

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_vertexai import ChatVertexAI

from trade_investigator.state import TradeInvestigationState

_SYSTEM_PROMPT = """You are a financial trade entity extraction specialist.

Extract the following entities from the email and return a JSON object:
{
  "trade_id": "internal trade reference if mentioned, else null",
  "counterparty_name": "name of the counterparty bank/entity",
  "instrument": "instrument description (e.g. EUR/USD FX Spot, German Federal Bond)",
  "isin": "ISIN if mentioned, else null",
  "direction": "BUY or SELL if mentioned, else null",
  "notional_amount": "numeric value (no commas), else null",
  "notional_currency": "currency code (USD, EUR, GBP...), else null",
  "price": "trade price if mentioned, else null",
  "trade_date": "YYYY-MM-DD format, else null",
  "settlement_date": "YYYY-MM-DD format, else null",
  "counterparty_reference": "counterparty's own trade reference if mentioned, else null",
  "key_facts": ["bullet point list of key facts from the email"]
}

Only return valid JSON, no extra text or markdown.
"""


async def entity_extractor_node(state: TradeInvestigationState) -> dict:
    """Extract trade entities from the email content using Gemini."""

    llm = ChatVertexAI(
        model_name=os.environ.get("VERTEX_MODEL", "gemini-1.5-pro"),
        project=os.environ.get("GOOGLE_CLOUD_PROJECT", ""),
        location=os.environ.get("VERTEX_LOCATION", "us-central1"),
        temperature=0,
    )

    messages = [
        SystemMessage(content=_SYSTEM_PROMPT),
        HumanMessage(
            content=f"Extract entities from this trade dispute email:\n\n{state['email_content']}"
        ),
    ]

    response = await llm.ainvoke(messages)
    raw = response.content.strip()

    # Strip markdown code blocks if present
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.strip()

    try:
        entities = json.loads(raw)
    except json.JSONDecodeError:
        entities = {
            "trade_id": None,
            "counterparty_name": None,
            "instrument": None,
            "isin": None,
            "direction": None,
            "notional_amount": None,
            "notional_currency": None,
            "price": None,
            "trade_date": None,
            "settlement_date": None,
            "counterparty_reference": None,
            "key_facts": ["Could not parse entities from LLM response"],
        }

    return {
        "extracted_entities": entities,
        "messages": [HumanMessage(content=f"Extracted entities: {json.dumps(entities, indent=2)}")],
    }
