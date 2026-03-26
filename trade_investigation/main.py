"""Trade Investigation System — Main Entry Point.

CLI chatbot interface for MO (Middle Office) Users.
Connects the ICGM case manager with the Google ADK orchestrator pipeline.

Usage:
    export GOOGLE_API_KEY=your_gemini_api_key
    python trade_investigation/main.py
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sys

from dotenv import load_dotenv
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types as genai_types

from trade_investigation.agents.orchestrator import orchestrator
from trade_investigation.icgm.case_manager import (
    categorize_and_route,
    close_case,
    create_case,
    flag_for_human_review,
    generate_email_response,
)
from trade_investigation.models.schemas import InvestigationOutput

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

APP_NAME = "trade_investigation"
USER_ID = "mo_user"

WELCOME_BANNER = """
╔══════════════════════════════════════════════════════════════════╗
║          TRADE INVESTIGATION SYSTEM  —  MO User Interface        ║
║                    Powered by Google ADK                         ║
╚══════════════════════════════════════════════════════════════════╝

Type your trade query or paste an email below.
Commands:
  /help     — Show this help
  /exit     — Exit the system
  /example  — Load an example query

"""

EXAMPLE_QUERY = (
    "Client ABC Corp reports that trade TRD-20240315-001, an EUR/USD FX Forward "
    "booked on 15 March 2024 for USD 1,000,000 with settlement date 17 March, "
    "has not been settled. Please investigate and advise."
)


async def run_investigation(user_input: str, session_id: str) -> dict:
    """Run the full investigation pipeline for a given input.

    Args:
        user_input: Raw email or chat text from the MO user.
        session_id: ADK session identifier.

    Returns:
        dict with case details and investigation output.
    """
    # --- ICGM: Create and categorize case ---
    case = create_case(user_input, source="chat")
    case = categorize_and_route(case)

    print(f"\n[ICGM] Case created: {case.case_id} | Category: {case.category.value}")
    print("[ICGM] Starting investigation pipeline...\n")

    # --- ADK: Run orchestrator ---
    session_service = InMemorySessionService()
    session = session_service.create_session(
        app_name=APP_NAME,
        user_id=USER_ID,
        session_id=session_id,
        state={"case_id": case.case_id},
    )

    runner = Runner(
        agent=orchestrator,
        app_name=APP_NAME,
        session_service=session_service,
    )

    content = genai_types.Content(
        role="user",
        parts=[genai_types.Part(text=user_input)],
    )

    final_response = ""
    print("[Orchestrator] Running investigation", end="", flush=True)

    async for event in runner.run_async(
        user_id=USER_ID,
        session_id=session_id,
        new_message=content,
    ):
        if event.is_final_response() and event.content and event.content.parts:
            final_response = event.content.parts[0].text
            print(" ✓")
        else:
            print(".", end="", flush=True)

    print()

    # --- Parse output and close case ---
    output = _parse_investigation_output(case.case_id, final_response)

    if output.requires_human_review:
        case = flag_for_human_review(case)
        print(f"[ICGM] ⚠️  Case {case.case_id} flagged for human review.\n")

    case = close_case(case, output)

    return {
        "case": case,
        "output": output,
        "raw_response": final_response,
    }


def _parse_investigation_output(case_id: str, raw_response: str) -> InvestigationOutput:
    """Parse the orchestrator response into an InvestigationOutput.

    Attempts JSON parse first; falls back to extracting key fields from text.
    """
    # Try to find JSON block in response
    try:
        start = raw_response.find("{")
        end = raw_response.rfind("}") + 1
        if start >= 0 and end > start:
            data = json.loads(raw_response[start:end])
            return InvestigationOutput(
                case_id=case_id,
                verdict=data.get("verdict", "Investigation complete"),
                explanation=data.get("explanation", raw_response),
                recommended_action=data.get("recommended_action", "Please review the details above."),
                confidence=float(data.get("confidence", 0.8)),
                requires_human_review=bool(data.get("requires_human_review", False)),
            )
    except (json.JSONDecodeError, KeyError, ValueError):
        pass

    # Fallback: treat entire response as explanation
    return InvestigationOutput(
        case_id=case_id,
        verdict="Investigation Complete",
        explanation=raw_response,
        recommended_action="Please review the investigation findings above.",
        confidence=0.75,
        requires_human_review=False,
    )


def display_results(result: dict) -> None:
    """Pretty-print investigation results to the console."""
    case = result["case"]
    output = result["output"]

    print("\n" + "═" * 66)
    print("  INVESTIGATION RESULTS")
    print("═" * 66)
    print(f"  Case ID       : {case.case_id}")
    print(f"  Status        : {case.status.value.upper()}")
    print(f"  Category      : {case.category.value.replace('_', ' ').title()}")
    print(f"  Verdict       : {output.verdict}")
    print(f"  Confidence    : {output.confidence:.0%}")
    print(f"  Human Review  : {'YES ⚠️' if output.requires_human_review else 'No'}")
    print("─" * 66)
    print("  EXPLANATION")
    print("─" * 66)
    # Wrap long explanation
    words = output.explanation.split()
    line, lines = [], []
    for word in words:
        line.append(word)
        if len(" ".join(line)) > 62:
            lines.append("  " + " ".join(line[:-1]))
            line = [word]
    if line:
        lines.append("  " + " ".join(line))
    print("\n".join(lines))
    print("─" * 66)
    print("  RECOMMENDED ACTION")
    print("─" * 66)
    print(f"  {output.recommended_action}")
    print("═" * 66)

    # Generate and show email draft
    email = generate_email_response(case)
    print("\n" + "─" * 66)
    print("  DRAFT EMAIL RESPONSE TO CLIENT")
    print("─" * 66)
    print(email)
    print("─" * 66 + "\n")


async def main() -> None:
    """Main CLI loop for the MO User chatbot interface."""
    api_key = os.getenv("GOOGLE_API_KEY")
    if not api_key:
        print("ERROR: GOOGLE_API_KEY environment variable is not set.")
        print("Please set it: export GOOGLE_API_KEY=your_gemini_api_key")
        sys.exit(1)

    print(WELCOME_BANNER)

    session_counter = 0

    while True:
        try:
            user_input = input("MO User > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n[System] Exiting. Goodbye.")
            break

        if not user_input:
            continue

        if user_input.lower() in ("/exit", "/quit", "exit", "quit"):
            print("[System] Exiting. Goodbye.")
            break

        if user_input.lower() == "/help":
            print(WELCOME_BANNER)
            continue

        if user_input.lower() == "/example":
            print(f"\n[Example query loaded]\n{EXAMPLE_QUERY}\n")
            user_input = EXAMPLE_QUERY

        session_counter += 1
        session_id = f"session_{session_counter:04d}"

        try:
            result = await run_investigation(user_input, session_id)
            display_results(result)
        except Exception as exc:
            logger.exception("Investigation failed: %s", exc)
            print(f"\n[ERROR] Investigation failed: {exc}\n")


if __name__ == "__main__":
    asyncio.run(main())
