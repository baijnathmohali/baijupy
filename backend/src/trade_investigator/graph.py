"""
LangGraph StateGraph definition for the Trade Investigation System.

Graph flow:
  START → orchestrator → entity_extractor → entity_resolver
       → [confidence_check] → evidence_collector OR human_review
  human_review → entity_resolver (retry)
  evidence_collector → inference_engine → output_generator → END
"""

from __future__ import annotations

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from trade_investigator.nodes.entity_extractor import entity_extractor_node
from trade_investigator.nodes.entity_resolver import entity_resolver_node
from trade_investigator.nodes.evidence_collector import evidence_collector_node
from trade_investigator.nodes.human_review import human_review_node
from trade_investigator.nodes.inference_engine import inference_engine_node
from trade_investigator.nodes.orchestrator import orchestrator_node
from trade_investigator.nodes.output_generator import output_generator_node
from trade_investigator.state import TradeInvestigationState


def _route_after_orchestrator(state: TradeInvestigationState) -> str:
    """Route based on orchestrator decision."""
    if state.get("routing") == "general_inquiry":
        return "output_generator"
    return "entity_extractor"


def _route_after_resolver(state: TradeInvestigationState) -> str:
    """Route based on entity resolution confidence."""
    if state.get("needs_human_review", False):
        return "human_review"
    return "evidence_collector"


def build_graph(checkpointer=None) -> StateGraph:
    """Build and compile the trade investigation LangGraph."""

    builder = StateGraph(TradeInvestigationState)

    # Register nodes
    builder.add_node("orchestrator", orchestrator_node)
    builder.add_node("entity_extractor", entity_extractor_node)
    builder.add_node("entity_resolver", entity_resolver_node)
    builder.add_node("human_review", human_review_node)
    builder.add_node("evidence_collector", evidence_collector_node)
    builder.add_node("inference_engine", inference_engine_node)
    builder.add_node("output_generator", output_generator_node)

    # Entry edge
    builder.add_edge(START, "orchestrator")

    # Orchestrator routes to entity_extractor or output_generator (general inquiry)
    builder.add_conditional_edges(
        "orchestrator",
        _route_after_orchestrator,
        {"entity_extractor": "entity_extractor", "output_generator": "output_generator"},
    )

    # Entity extractor always goes to resolver
    builder.add_edge("entity_extractor", "entity_resolver")

    # Resolver routes to HITL or evidence collection
    builder.add_conditional_edges(
        "entity_resolver",
        _route_after_resolver,
        {"human_review": "human_review", "evidence_collector": "evidence_collector"},
    )

    # After human review, retry entity resolution with feedback
    builder.add_edge("human_review", "entity_resolver")

    # Linear remainder of the pipeline
    builder.add_edge("evidence_collector", "inference_engine")
    builder.add_edge("inference_engine", "output_generator")
    builder.add_edge("output_generator", END)

    # Compile with optional checkpointer (required for HITL)
    if checkpointer is None:
        checkpointer = MemorySaver()

    return builder.compile(checkpointer=checkpointer)


# Singleton graph instance for the FastAPI app
_graph = None


def get_graph():
    global _graph
    if _graph is None:
        _graph = build_graph()
    return _graph
