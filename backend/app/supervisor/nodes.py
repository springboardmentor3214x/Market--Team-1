"""LangGraph nodes: one per step. Agent logic stays in app/analysis; nodes only call, record and route."""
from typing import Callable, Dict, Optional

from ..analysis.fundamental import run_fundamental_analysis
from ..analysis.news import run_news_analysis
from ..analysis.risk import run_risk_analysis
from ..analysis.technical import run_technical_analysis
from .validation import validate_agent_output

MAX_RETRIES = 2
AGENTS = ("fundamental", "technical", "news", "risk")
DEPENDENCIES = ("fundamental", "technical", "news")  # the risk agent reads these
NODE_NAMES = {"fundamental": "fundamental_analysis", "technical": "technical_analysis",
              "news": "news_analysis", "risk": "risk_analysis"}
WEAK_FLAGS = ("declining_profitability", "revenue_decline", "negative_earnings", "reduced_cash_flow")


class PermanentAgentError(Exception):
    """Raised for failures that retrying cannot fix (invalid input, data does not exist)."""


def is_permanent(exc: Exception) -> bool:
    return isinstance(exc, (PermanentAgentError, ValueError))


def _usable(state, name):
    """Result of an agent that ran and was not rejected."""
    if state.get("agent_status", {}).get(name) in ("executed", "completed"):
        return state.get(f"{name}_result") or None
    return None


def default_runners(provider) -> Dict[str, Callable]:
    return {
        "fundamental": lambda s: run_fundamental_analysis(provider.financials(), s["ticker"]),
        "technical": lambda s: run_technical_analysis(provider.prices(), s["ticker"]),
        "news": lambda s: run_news_analysis(provider.news(), s["ticker"]),
        "risk": lambda s: run_risk_analysis(provider.prices(), s["ticker"], _usable(s, "technical"),
                                            _usable(s, "fundamental"), _usable(s, "news")),
    }


def make_nodes(provider, on_status: Optional[Callable] = None, max_retries: int = MAX_RETRIES,
               runners: Optional[Dict[str, Callable]] = None):
    runners = runners or default_runners(provider)
    notify = on_status or (lambda agent, status, error=None: None)
    noop = {"agent_status": {}}

    def understand_request(state):
        return {"ticker": state["ticker"].strip().upper(), "passes": 0,
                "agent_status": {a: "pending" for a in AGENTS}, "errors": {a: None for a in AGENTS},
                "error_kind": {a: None for a in AGENTS}, "retry_count": {a: 0 for a in AGENTS},
                "conflicts": [], "warnings": []}

    def dispatch(state):
        return {"passes": state.get("passes", 0) + 1, "agent_status": {}}

    def agent_node(name):
        def node(state):
            status = state["agent_status"].get(name, "pending")
            if status not in ("pending", "failed"):
                return dict(noop)  # already done, unavailable or just executed: nothing to do
            retries = state["retry_count"].get(name, 0) + (1 if status == "failed" else 0)
            notify(name, "running")
            try:
                out = runners[name](state)
            except Exception as e:  # any agent failure is captured, never crashes the workflow
                kind = "permanent" if is_permanent(e) else "temporary"
                notify(name, "failed", str(e) or type(e).__name__)
                return {f"{name}_result": None, "agent_status": {name: "failed"}, "errors": {name: str(e) or type(e).__name__},
                        "error_kind": {name: kind}, "retry_count": {name: retries}}
            update = {f"{name}_result": out, "agent_status": {name: "executed"}, "errors": {name: None},
                      "error_kind": {name: None}, "retry_count": {name: retries}}
            # new dependency output => an already-completed risk analysis is stale and must be recomputed
            if name in DEPENDENCIES and state["agent_status"].get("risk") == "completed":
                update["agent_status"]["risk"] = "pending"
            return update
        return node

    def validate_results(state):
        status, errors, kind, updates = dict(state["agent_status"]), {}, {}, {}
        results = {}
        invalidated_dependency = False
        for name in AGENTS:
            if status.get(name) == "executed":
                if name == "risk" and invalidated_dependency:
                    status[name] = "pending"  # computed from data that was just rejected: run again
                    continue
                ok, reason = validate_agent_output(name, state.get(f"{name}_result"))
                if ok:
                    status[name] = "completed"
                else:
                    status[name], errors[name], kind[name] = "failed", f"Invalid output: {reason}", "temporary"
                    results[f"{name}_result"] = None
                    invalidated_dependency |= name in DEPENDENCIES
            if status.get(name) == "failed":
                retries = state["retry_count"].get(name, 0)
                k = kind.get(name) or state["error_kind"].get(name)
                if k == "permanent" or retries >= max_retries:
                    status[name] = "unavailable"
        if invalidated_dependency and status.get("risk") == "completed":
            status["risk"] = "pending"
        for name in AGENTS:
            if status[name] != state["agent_status"].get(name) and status[name] in ("completed", "failed", "unavailable"):
                notify(name, status[name], (errors.get(name) or state["errors"].get(name)))
        for name, st in status.items():  # statuses that fell back to pending were never reported as done
            if st == "pending" and state["agent_status"].get(name) in ("executed", "completed"):
                notify(name, "pending")
        updates.update(results)
        updates.update({"agent_status": status, "errors": errors, "error_kind": kind})
        return updates

    def route_after_validation(state):
        """Conditional edge: run another pass if any agent can still be retried or must be recomputed."""
        statuses = state["agent_status"].values()
        needs_pass = any(s in ("failed", "pending") for s in statuses)
        return "retry" if needs_pass and state.get("passes", 0) < max_retries + 4 else "done"

    def identify_conflicts(state):
        return {"conflicts": find_conflicts(state), "agent_status": {}}

    def consolidate(state):
        status = dict(state["agent_status"])
        for name, st in status.items():  # loop guard hit: anything unfinished is reported unavailable
            if st not in ("completed", "unavailable"):
                status[name] = "unavailable"
                notify(name, "unavailable", state["errors"].get(name) or "Not completed within the allowed passes")
        warnings = []
        for name in AGENTS:
            if status[name] == "unavailable":
                warnings.append(f"{name.capitalize()} analysis is unavailable: {state['errors'].get(name) or 'not completed'}. "
                                "Nothing was generated to fill the gap.")
        news = state.get("news_result") or {}
        if status["news"] == "completed" and news.get("status") == "unavailable":
            warnings.append("The news agent ran but retrieved no articles; there is no news analysis.")
        if status["risk"] == "completed":
            missing = [d for d in DEPENDENCIES if status[d] != "completed"]
            if missing:
                warnings.append("The risk analysis was produced without: " + ", ".join(missing) + ".")
        final = {"company": state.get("company_name"), "ticker": state["ticker"], "market": state["market"],
                 "period": state.get("period"), "fundamental": state.get("fundamental_result"),
                 "technical": state.get("technical_result"), "news": state.get("news_result"),
                 "risk": state.get("risk_result"), "conflicts": state.get("conflicts", []),
                 "warnings": warnings, "agent_status": status, "errors": state["errors"],
                 "retry_count": state["retry_count"]}
        return {"agent_status": status, "warnings": warnings, "final_data": final}

    nodes = {"understand_request": understand_request, "dispatch": dispatch,
             **{NODE_NAMES[a]: agent_node(a) for a in AGENTS},
             "validate_results": validate_results, "identify_conflicts": identify_conflicts, "consolidate": consolidate}
    return nodes, route_after_validation


def find_conflicts(state) -> list:
    """Record meaningful signal differences between completed agents. These are different aspects of a
    company, so they are reported side by side with an explanation, not declared contradictions."""
    done = state["agent_status"]
    tech = state.get("technical_result") if done.get("technical") == "completed" else None
    fund = state.get("fundamental_result") if done.get("fundamental") == "completed" else None
    news = state.get("news_result") if done.get("news") == "completed" else None
    out = []
    trend = tech.get("trend") if tech else None
    weak = [f["flag"] for f in (fund or {}).get("flags", []) if f["flag"] in WEAK_FLAGS]
    tone = (news or {}).get("overall_sentiment")
    weak_txt = ", ".join(w.replace("_", " ") for w in weak)

    if trend == "upward" and weak:
        out.append({"agents": ["technical", "fundamental"], "technical_finding": "Historical price trend is upward",
                    "fundamental_finding": "Weakness flagged: " + weak_txt,
                    "why_it_matters": "Price movement may not be supported by the company's reported financial trend; "
                                      "the two analyses look at different things and should be read together."})
    if trend == "downward" and fund and not weak and (fund.get("metrics") or {}).get("net_income_growth_yoy") is not None \
            and fund["metrics"]["net_income_growth_yoy"] > 0:
        out.append({"agents": ["technical", "fundamental"], "technical_finding": "Historical price trend is downward",
                    "fundamental_finding": "Net income grew versus the prior period",
                    "why_it_matters": "The market may be reacting to factors not visible in the latest statements."})
    if tone == "negative" and trend == "upward":
        out.append({"agents": ["news", "technical"], "news_finding": "Recent news tone is negative",
                    "technical_finding": "Historical price trend is upward",
                    "why_it_matters": "Recent negative events may not yet be reflected in the price history."})
    if tone == "positive" and trend == "downward":
        out.append({"agents": ["news", "technical"], "news_finding": "Recent news tone is positive",
                    "technical_finding": "Historical price trend is downward",
                    "why_it_matters": "Positive news has not been matched by price performance over the period."})
    if tone == "positive" and weak:
        out.append({"agents": ["news", "fundamental"], "news_finding": "Recent news tone is positive",
                    "fundamental_finding": "Weakness flagged: " + weak_txt,
                    "why_it_matters": "News coverage may emphasise events that do not offset the financial weaknesses."})
    for c in (news or {}).get("conflicts", []):
        out.append({"agents": ["news"], "news_finding": c,
                    "why_it_matters": "Sources disagree; individual articles should be checked."})
    return out
