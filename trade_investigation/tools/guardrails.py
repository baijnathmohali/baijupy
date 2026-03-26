"""Guardrails — compliance and safety controls for the investigation pipeline.

Implemented as a before_tool_callback for the ADK orchestrator agent.
Logs all tool invocations and blocks calls that violate compliance rules.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from google.adk.agents.callback_context import CallbackContext
from google.adk.tools import BaseTool
from google.adk.tools.tool_context import ToolContext

logger = logging.getLogger(__name__)

# Tool names that are always permitted
_ALLOWED_TOOLS = {
    "entity_extractor",
    "entity_resolver",
    "evidence_collector",
    "inference_engine",
    "classify_trade_event",
    "query_source_1",
    "query_source_2",
    "query_source_3",
}

# Keywords that should trigger a compliance flag
_RESTRICTED_KEYWORDS = [
    "insider",
    "sanctions",
    "pep",           # politically exposed person
    "ofac",
    "embargoed",
    "classified",
]


def guardrail_callback(
    callback_context: CallbackContext,
    tool: BaseTool,
    tool_args: dict[str, Any],
    tool_context: ToolContext,
) -> dict | None:
    """Before-tool callback that enforces compliance guardrails.

    Returns None to allow the tool call to proceed.
    Returns a dict to short-circuit the tool call with that result.
    """
    tool_name = tool.name
    timestamp = datetime.utcnow().isoformat()

    # Audit log every tool invocation
    logger.info(
        "[GUARDRAIL AUDIT] %s | tool=%s | args=%s",
        timestamp,
        tool_name,
        tool_args,
    )

    # Check for restricted keywords in any string argument
    all_values = " ".join(str(v) for v in tool_args.values()).lower()
    for keyword in _RESTRICTED_KEYWORDS:
        if keyword in all_values:
            logger.warning(
                "[GUARDRAIL BLOCKED] tool=%s | reason=restricted_keyword | keyword=%s",
                tool_name,
                keyword,
            )
            return {
                "blocked": True,
                "reason": (
                    f"Tool call blocked by compliance guardrail: "
                    f"input contains restricted keyword '{keyword}'. "
                    "Please escalate to the Compliance team."
                ),
            }

    # Allow the call
    return None
