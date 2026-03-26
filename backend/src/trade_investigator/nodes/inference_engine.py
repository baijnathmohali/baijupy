"""
Inference Engine node.

Uses Vertex AI (Gemini) to reason over collected evidence and the trade taxonomy
to produce: root cause, recommended action, urgency, and confidence.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_vertexai import ChatVertexAI

from trade_investigator.state import TradeInvestigationState

_TAXONOMY_PATH = Path(__file__).parent.parent.parent.parent.parent.parent / "data" / "trade_taxonomy.json"

_SYSTEM_PROMPT = """You are a senior Middle Office trade investigation analyst with deep expertise in trade settlements,
FX, fixed income, and equity operations at a major financial institution.

You will be given:
1. A trade dispute description
2. Collected evidence (trade details, lifecycle events, settlement status, positions)
3. Trade taxonomy (dispute types and resolution steps)

Your task is to analyse the evidence and produce a structured inference. Return JSON:
{
  "root_cause": "Clear, specific description of what caused the dispute",
  "contributing_factors": ["factor 1", "factor 2"],
  "recommended_actions": ["action 1", "action 2", "action 3"],
  "urgency": "critical" | "high" | "medium" | "low",
  "confidence": 0.0-1.0,
  "regulatory_implications": "Any CSDR, T2S, MiFID II implications if relevant, else null",
  "estimated_resolution_time": "e.g. 2-4 hours, same day, 1-2 business days"
}

Only return valid JSON, no extra text.
"""


async def inference_engine_node(state: TradeInvestigationState) -> dict:
    """Reason over evidence to produce root cause and recommendations."""

    # Load trade taxonomy for context
    taxonomy = {}
    try:
        if _TAXONOMY_PATH.exists():
            taxonomy = json.loads(_TAXONOMY_PATH.read_text())
    except Exception:
        pass

    llm = ChatVertexAI(
        model_name=os.environ.get("VERTEX_MODEL", "gemini-1.5-pro"),
        project=os.environ.get("GOOGLE_CLOUD_PROJECT", ""),
        location=os.environ.get("VERTEX_LOCATION", "us-central1"),
        temperature=0,
    )

    evidence_summary = json.dumps(state.get("evidence", []), indent=2)
    dispute_info = json.dumps(
        taxonomy.get("dispute_types", {}).get(state.get("dispute_category", ""), {}),
        indent=2,
    )

    messages = [
        SystemMessage(content=_SYSTEM_PROMPT),
        HumanMessage(
            content=(
                f"Case Reference: {state.get('case_reference')}\n"
                f"Dispute Category: {state.get('dispute_category')}\n"
                f"Original Email:\n{state.get('email_content')}\n\n"
                f"Collected Evidence:\n{evidence_summary}\n\n"
                f"Relevant Taxonomy Entry:\n{dispute_info}\n\n"
                "Produce your inference."
            )
        ),
    ]

    response = await llm.ainvoke(messages)
    raw = response.content.strip()

    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.strip()

    try:
        inference_result = json.loads(raw)
    except json.JSONDecodeError:
        inference_result = {
            "root_cause": "Unable to determine root cause from available evidence.",
            "contributing_factors": [],
            "recommended_actions": ["Manual review required"],
            "urgency": "high",
            "confidence": 0.3,
            "regulatory_implications": None,
            "estimated_resolution_time": "Unknown",
        }

    return {"inference_result": inference_result}
