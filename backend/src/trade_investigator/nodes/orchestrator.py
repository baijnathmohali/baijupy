"""
Orchestrator node — ENTRY POINT of the investigation pipeline.

Responsibilities:
- Receive raw email content
- Generate a case reference via MCP
- Classify the dispute type via MCP
- Create a step-by-step investigation plan
- Decide routing (investigate vs general inquiry)
"""

from __future__ import annotations

import json
import os
import sys

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_vertexai import ChatVertexAI

from trade_investigator.state import TradeInvestigationState

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from trade_investigator.nodes._mcp_client import call_mcp_tool

_SYSTEM_PROMPT = """You are the Orchestrator agent for a financial institution's Middle Office Trade Investigation System.

Your job is to:
1. Analyse the incoming email/text about a trade dispute
2. Extract high-level intent and key facts
3. Create a structured investigation plan

Return a JSON object with the following fields:
{
  "routing": "investigate" or "general_inquiry",
  "investigation_plan": ["step 1", "step 2", ...],
  "initial_notes": "brief summary of what the email is about"
}

Only return valid JSON, no extra text.
"""


async def orchestrator_node(state: TradeInvestigationState) -> dict:
    """Entry point — analyses email, creates case, decides routing."""

    # 1. Generate case reference via MCP
    case_ref_result = await call_mcp_tool("generate_case_reference", {})
    case_reference = case_ref_result.get("case_reference", "CASE-UNKNOWN")

    # 2. Classify dispute type via MCP
    classify_result = await call_mcp_tool(
        "classify_dispute_type",
        {"description": state["email_content"]},
    )
    dispute_category = classify_result.get("dispute_type", "unknown")

    # 3. Use LLM to create investigation plan
    llm = ChatVertexAI(
        model_name=os.environ.get("VERTEX_MODEL", "gemini-1.5-pro"),
        project=os.environ.get("GOOGLE_CLOUD_PROJECT", ""),
        location=os.environ.get("VERTEX_LOCATION", "us-central1"),
        temperature=0,
    )

    messages = [
        SystemMessage(content=_SYSTEM_PROMPT),
        HumanMessage(
            content=f"Email content:\n\n{state['email_content']}\n\n"
                    f"Detected dispute type: {dispute_category}\n\n"
                    "Create an investigation plan."
        ),
    ]

    response = await llm.ainvoke(messages)
    raw = response.content.strip()

    # Parse JSON from LLM
    try:
        plan_data = json.loads(raw)
    except json.JSONDecodeError:
        # Fallback
        plan_data = {
            "routing": "investigate",
            "investigation_plan": [
                "Extract trade entities from the email",
                "Resolve entities to canonical trade records",
                "Gather evidence from trade data sources",
                "Analyse evidence against dispute taxonomy",
                "Generate investigation report",
            ],
            "initial_notes": "Could not parse LLM response, using default plan.",
        }

    return {
        "case_reference": case_reference,
        "dispute_category": dispute_category,
        "routing": plan_data.get("routing", "investigate"),
        "investigation_plan": plan_data.get("investigation_plan", []),
        "messages": [HumanMessage(content=state["email_content"])],
    }
