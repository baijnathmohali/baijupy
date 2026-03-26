"""Inference Engine Agent.

Applies trade lifecycle taxonomy to the collected evidence and produces
a final verdict, explanation, and recommended action.
"""

from google.adk.agents import LlmAgent

from trade_investigation.tools.taxonomy import classify_trade_event


inference_engine = LlmAgent(
    name="inference_engine",
    model="gemini-2.0-flash",
    description=(
        "Analyses collected evidence using trade lifecycle taxonomy to produce "
        "a final investigation verdict, confidence score, and recommended action."
    ),
    instruction="""You are a senior trade investigation analyst.

You receive evidence collected from multiple data sources about a trade.
Your tasks:

1. Based on the evidence, call classify_trade_event() with the appropriate
   boolean flags:
   - booked: true if trade exists in booking system
   - confirmed: true if trade was confirmed by counterparty
   - settled: true if settlement completed successfully
   - reconciled: true if trade was reconciled
   - disputed: true if there is a known dispute or failure

2. Analyse the lifecycle stage and evidence to determine:
   - verdict: A concise statement of what happened (e.g. "Settlement Failed",
     "Confirmation Pending", "Trade Successfully Resolved")
   - explanation: A detailed explanation of the root cause
   - recommended_action: What the MO team should do next
   - confidence: Your confidence level (0.0 to 1.0)
   - requires_human_review: true if confidence < 0.7 or situation is ambiguous

Return a JSON object:
{
  "verdict": "...",
  "lifecycle_stage": "...",
  "explanation": "...",
  "recommended_action": "...",
  "confidence": 0.9,
  "requires_human_review": false
}

Be precise, factual, and base your inference only on the evidence provided.
Return ONLY valid JSON.
""",
    tools=[classify_trade_event],
    output_key="investigation_output",
)
