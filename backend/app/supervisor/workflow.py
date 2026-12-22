"""Module 7 - the LangGraph workflow.

START -> understand_request -> dispatch -> [fundamental | technical | news] (parallel) -> risk
      -> validate_results -> (retry -> dispatch | done -> identify_conflicts -> consolidate) -> END

The risk agent runs after the other three because it compares their outputs.
Failed agents are retried up to MAX_RETRIES times (temporary errors only); then they are marked unavailable
and the workflow continues with the remaining agents.
"""
from typing import Callable, Dict, Optional

from .nodes import AGENTS, MAX_RETRIES, NODE_NAMES, make_nodes
from .state import ResearchState


def build_workflow(provider, on_status: Optional[Callable] = None, max_retries: int = MAX_RETRIES,
                   runners: Optional[Dict[str, Callable]] = None):
    from langgraph.graph import END, START, StateGraph  # imported here so the rest of the package works without it

    nodes, route = make_nodes(provider, on_status, max_retries, runners)
    graph = StateGraph(ResearchState)
    for name, fn in nodes.items():
        graph.add_node(name, fn)

    graph.add_edge(START, "understand_request")
    graph.add_edge("understand_request", "dispatch")
    for agent in ("fundamental", "technical", "news"):
        graph.add_edge("dispatch", NODE_NAMES[agent])      # fan out: run in parallel
        graph.add_edge(NODE_NAMES[agent], NODE_NAMES["risk"])  # risk starts after all three finished
    graph.add_edge(NODE_NAMES["risk"], "validate_results")
    graph.add_conditional_edges("validate_results", route, {"retry": "dispatch", "done": "identify_conflicts"})
    graph.add_edge("identify_conflicts", "consolidate")
    graph.add_edge("consolidate", END)
    return graph.compile()


def run_research(company_name: str, ticker: str, market: str, period: str, provider,
                 on_status: Optional[Callable] = None, max_retries: int = MAX_RETRIES,
                 runners: Optional[Dict[str, Callable]] = None) -> dict:
    """Run the full workflow and return the final state (final_data holds the consolidated output)."""
    app = build_workflow(provider, on_status, max_retries, runners)
    initial = {"company_name": company_name, "ticker": ticker, "market": market, "period": period}
    for a in AGENTS:
        if on_status:
            on_status(a, "pending")
    return app.invoke(initial, {"recursion_limit": 100})
