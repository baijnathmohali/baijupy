"""Orchestrator Agent.

The root LlmAgent that coordinates the full trade investigation pipeline.
Delegates to sub-agents via AgentTool and applies guardrails via
before_tool_callback.
"""

from google.adk.agents import LlmAgent
from google.adk.tools.agent_tool import AgentTool

from trade_investigation.agents.entity_extractor import entity_extractor
from trade_investigation.agents.entity_resolver import entity_resolver
from trade_investigation.agents.evidence_collector import evidence_collector
from trade_investigation.agents.inference_engine import inference_engine
from trade_investigation.tools.guardrails import guardrail_callback
from trade_investigation.tools.taxonomy import classify_trade_event


orchestrator = LlmAgent(
    name="orchestrator",
    model="gemini-2.0-flash",
    description="Root orchestrator for the trade investigation pipeline.",
    instruction="""You are the Trade Investigation Orchestrator at a major financial institution.

Your role is to coordinate a full trade investigation when given a client query
or email about a trade issue.

Follow this investigation pipeline in order:

STEP 1 — Entity Extraction
  Call the entity_extractor with the raw input text to extract trade entities.

STEP 2 — Entity Resolution
  Call the entity_resolver with the extracted entities JSON to validate and
  enrich the entities against reference data.

STEP 3 — Evidence Collection
  Call the evidence_collector with the trade_id and counterparty from the
  resolved entities to gather all evidence from available data sources.

STEP 4 — Inference
  Call the inference_engine with the collected evidence to produce a final
  verdict, explanation, and recommended action.

STEP 5 — Summary
  Return a structured investigation summary including:
  - case_id (from session state if available)
  - trade_id
  - verdict
  - lifecycle_stage
  - explanation
  - recommended_action
  - confidence
  - requires_human_review
  - key_evidence_findings

Always complete all four steps before returning your final answer.
If any step fails or returns no data, note it and continue with available information.
Be professional, precise, and concise in your final summary.
""",
    tools=[
        AgentTool(agent=entity_extractor),
        AgentTool(agent=entity_resolver),
        AgentTool(agent=evidence_collector),
        AgentTool(agent=inference_engine),
        classify_trade_event,
    ],
    before_tool_callback=guardrail_callback,
)
