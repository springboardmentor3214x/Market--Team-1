"""Supervisor Agent (Module 7) built with LangGraph.

Graph:  START -> plan -> collect_data -> supervisor <-> {fundamental | technical | news | risk} -> check -> supervisor
                                              supervisor -> conflicts -> finalize -> END

* The Supervisor node only DECIDES (which agent next, retry or accept); it never does analysis itself.
* Each agent is its own node and calls its own module; nothing is merged into one big function.
* `check` validates every output. Failures are retried a bounded number of times, then reported as unavailable.
* Nothing is invented: an agent without a usable result simply has no analysis in the final output.
"""
import operator
import time
from datetime import datetime, timezone
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph

from ..agents import risk as risk_agent
from ..services import market_data as md
from ..utils import clean
from .models import AgentRun, Run, SupervisorResult
from .tools import Toolbox, default_toolbox
from .validation import validate_output

ORDER = ["fundamental", "technical", "news", "risk"]
DEPENDS = {"risk": ["fundamental", "technical", "news"]}   # the Risk agent compares the others' findings
NAMES = {"fundamental": "Fundamental", "technical": "Technical", "news": "News", "risk": "Risk"}


class State(TypedDict, total=False):
    request: dict
    plan: list
    plan_notes: list
    pkg: Any
    outputs: dict
    info: dict
    news_raw: Any
    failure: dict | None
    conflicts: list
    current: str
    next: str
    started: float
    final: Any
    trace: Annotated[list, operator.add]


def ev(node: str, message: str, **kw) -> dict:
    return {"t": datetime.now(timezone.utc).isoformat(timespec="milliseconds"), "node": node, "message": message, **kw}


def build_graph(tb: Toolbox, max_retries: int = 2, retry_delay: float = 1.0):
    max_attempts = 1 + max_retries

    # ------------------------------------------------------------------ plan
    def plan_node(state: State):
        req = state["request"]
        if not (req.get("query") or "").strip():
            return {"plan": [], "failure": {"type": "bad_request", "message": "Enter a company name or ticker."},
                    "trace": [ev("plan", "Rejected: empty request")]}
        wanted = {a for a in (req.get("agents") or ORDER) if a in ORDER}
        notes, added = [], set()
        for a in list(wanted):
            for d in DEPENDS.get(a, []):
                if d not in wanted:
                    wanted.add(d); added.add(d)
                    notes.append(f"{NAMES[d]} agent added because the {NAMES[a]} agent compares its findings.")
        plan = [a for a in ORDER if a in wanted]
        info = {a: {"attempts": 0, "state": "pending", "errors": [], "issues": [], "duration": 0.0, "added": a in added}
                for a in plan}
        return {"plan": plan, "plan_notes": notes, "info": info, "outputs": {}, "conflicts": [], "news_raw": None,
                "trace": [ev("plan", f"Plan: {' -> '.join(plan)}", notes=notes)]}

    # ------------------------------------------------------------------ data collection (with bounded retries)
    def collect_node(state: State):
        req, log = state["request"], []
        for attempt in range(1, max_attempts + 1):
            try:
                pkg = tb.fetch_data(req["query"], req["market"], req["period"])
                log.append(ev("collect_data", f"Market data collected for {pkg['symbol']} (attempt {attempt})"))
                return {"pkg": pkg, "trace": log}
            except md.SymbolNotFound as e:
                log.append(ev("collect_data", f"Company not found: {e}"))
                return {"failure": {"type": "symbol_not_found", "message": str(e)}, "trace": log}
            except Exception as e:
                log.append(ev("collect_data", f"Attempt {attempt}/{max_attempts} failed: {e}"))
                if attempt < max_attempts:
                    time.sleep(retry_delay * attempt)
        return {"failure": {"type": "provider_error", "message": f"Market data could not be retrieved after {max_attempts} attempts."},
                "trace": log}

    # ------------------------------------------------------------------ supervisor: decides, never analyses
    def supervisor_node(state: State):
        info, plan = state["info"], state["plan"]
        for group in ([a for a in plan if a != "risk"], [a for a in plan if a == "risk"]):
            for a in group:
                if info[a]["state"] in ("pending", "retry"):
                    verb = "Retrying" if info[a]["state"] == "retry" else "Assigning"
                    return {"next": a, "trace": [ev("supervisor", f"{verb} {a} agent")]}
            # the Risk agent only starts once every other planned agent has a final state
        return {"next": "conflicts", "trace": [ev("supervisor", "All planned agents have a final state; checking for conflicts")]}

    # ------------------------------------------------------------------ agent nodes
    def make_agent_node(name: str):
        def node(state: State):
            info = {k: dict(v) for k, v in state["info"].items()}
            i, outs, pkg = info[name], dict(state["outputs"]), state["pkg"]
            i["attempts"] += 1
            if i["attempts"] > 1:
                time.sleep(retry_delay * (i["attempts"] - 1))
            t0, extra, i["last_error"] = time.perf_counter(), {}, None
            try:
                if name == "fundamental":
                    out = tb.fundamental(pkg, state["request"].get("peers") or [])
                elif name == "technical":
                    out = tb.technical(pkg)
                elif name == "news":
                    out, extra["news_raw"] = tb.news(pkg)
                else:
                    out = tb.risk(pkg, outs)
                outs[name] = out
                msg = f"{name} agent returned status '{getattr(out, 'status', '?')}'"
            except Exception as e:
                outs.pop(name, None)
                i["last_error"] = f"{type(e).__name__}: {e}"
                i["errors"].append(f"Attempt {i['attempts']}: {i['last_error']}")
                msg = f"{name} agent raised an error: {i['last_error']}"
            i["duration"] += time.perf_counter() - t0
            return {"info": info, "outputs": outs, "current": name, **extra, "trace": [ev(name, msg, attempt=i["attempts"])]}
        return node

    # ------------------------------------------------------------------ check: validate before accepting
    def check_node(state: State):
        name = state["current"]
        info = {k: dict(v) for k, v in state["info"].items()}
        i, outs = info[name], dict(state["outputs"])
        retryable, log = False, []
        if i.get("last_error"):
            retryable, i["state"] = True, "error"
        else:
            out = outs.get(name)
            issues = validate_output(name, out) if out is not None else ["No output was returned."]
            if issues:
                i["issues"] = issues
                i["state"] = "invalid"
                outs.pop(name, None)              # a rejected output is never passed on
                log.append(ev("check", f"{name} output rejected: {'; '.join(issues)}"))
            elif out.status == "failed":
                i["state"] = "unavailable"
                # Only data-retrieval failures are worth retrying (analysis on the same data would give the same result)
                retryable = name == "news" and any(p.get("status") == "failed" for p in getattr(out, "providers", []))
            else:
                i["state"] = "ok" if out.status == "success" else "partial"
        if retryable and i["attempts"] < max_attempts:
            log.append(ev("check", f"{name} not usable yet; retry {i['attempts']}/{max_retries} scheduled"))
            i["state"] = "retry"
        elif i["state"] not in ("ok", "partial"):
            log.append(ev("check", f"{name} marked {i['state']} after {i['attempts']} attempt(s)"))
        else:
            log.append(ev("check", f"{name} accepted ({i['state']})"))
        return {"info": info, "outputs": outs, "trace": log}

    # ------------------------------------------------------------------ conflicts
    def conflicts_node(state: State):
        o = state["outputs"]
        rk = o.get("risk")
        if rk is not None and rk.status != "failed":
            found, by = [c.model_dump() for c in rk.conflicting_findings], "risk agent"
        else:
            found, by = [c.model_dump() for c in risk_agent.find_conflicts(o.get("fundamental"), o.get("technical"), o.get("news"))], \
                "supervisor (risk agent unavailable)"
        for c in found:
            c["detected_by"] = by
        return {"conflicts": found, "trace": [ev("conflicts", f"{len(found)} conflicting finding(s) preserved", detected_by=by)]}

    # ------------------------------------------------------------------ finalize
    def finalize_node(state: State):
        req, pkg, outs = state["request"], state.get("pkg"), state.get("outputs", {})
        info, plan, fail = state.get("info", {}), state.get("plan", []), state.get("failure")
        runs, warnings, limits = [], [], {}
        for a in plan:
            i = info[a]
            runs.append(AgentRun(agent=a, state=i["state"], attempts=i["attempts"], max_attempts=max_attempts, errors=i["errors"],
                                 validation_issues=i["issues"], duration_s=round(i["duration"], 3), added_by_dependency=i["added"]))
            n, out = NAMES[a], outs.get(a)
            if i["state"] == "error":
                warnings.append(f"{n} analysis is unavailable: the agent failed after {i['attempts']} attempt(s) ({i['errors'][-1]}).")
            elif i["state"] == "invalid":
                warnings.append(f"{n} analysis was rejected by validation ({'; '.join(i['issues'])}) and is not used.")
            elif i["state"] == "unavailable":
                reason = out.data_limitations[0] if out is not None and out.data_limitations else "no usable data"
                warnings.append(f"{n} analysis is unavailable: {reason}")
            elif i["attempts"] > 1:
                warnings.append(f"{n} analysis succeeded after {i['attempts']} attempts.")
            if out is not None and i["state"] in ("ok", "partial"):
                limits[a] = list(out.data_limitations)
        if state.get("conflicts"):
            warnings.append(f"{len(state['conflicts'])} conflicting finding(s) between agents were found and are kept in the results.")
        usable = [r for r in runs if r.state in ("ok", "partial")]
        status = "failed" if fail or not usable else "completed" if len(usable) == len(runs) else "partial"
        sources = []
        if pkg and not fail:
            ra = pkg["source"]["retrieved_at"]
            sources.append({"type": "market_data", "title": f"{pkg['symbol']} daily OHLCV ({req['period']}) - {md.PROVIDER}",
                            "url": f"https://finance.yahoo.com/quote/{pkg['symbol']}", "published_at": None, "retrieved_at": ra,
                            "content_hash": md.content_hash(md.ohlcv_records(pkg["ohlcv"]))})
            if len(pkg.get("unavailable", [])) < 3:
                sources.append({"type": "financials", "title": f"{pkg['symbol']} financial statements - {md.PROVIDER}",
                                "url": f"https://finance.yahoo.com/quote/{pkg['symbol']}/financials", "published_at": None,
                                "retrieved_at": ra, "content_hash": md.content_hash(pkg["statements"])})
        nw = outs.get("news")
        if nw is not None and info.get("news", {}).get("state") in ("ok", "partial"):
            for it in nw.items:
                sources.append({"type": "official_filing" if it.source_kind == "official_announcement" else "news",
                                "title": it.title[:500], "url": it.url[:1000], "published_at": it.published_at,
                                "retrieved_at": nw.processing.get("retrieved_at"), "content_hash": md.content_hash(it.model_dump())})
        end = time.perf_counter()
        trace = state.get("trace", []) + [ev("finalize", f"Run {status}")]
        sup = SupervisorResult(
            status=status, query=req["query"], market=req["market"], period=req["period"], symbol=(pkg or {}).get("symbol"),
            plan=plan, plan_notes=state.get("plan_notes", []), agent_runs=runs, conflicts=state.get("conflicts", []),
            warnings=warnings, limitations=limits, trace=trace, failure=fail, max_retries=max_retries,
            started_at=trace[0]["t"] if trace else "", finished_at=trace[-1]["t"], duration_s=round(end - state["started"], 3))
        return {"final": Run(supervisor=sup, pkg=pkg if not fail else None, outputs=outs, sources=sources), "trace": []}

    # ------------------------------------------------------------------ wiring
    g = StateGraph(State)
    g.add_node("plan", plan_node)
    g.add_node("collect_data", collect_node)
    g.add_node("supervisor", supervisor_node)
    for a in ORDER:
        g.add_node(a, make_agent_node(a))
    g.add_node("check", check_node)
    g.add_node("conflicts", conflicts_node)
    g.add_node("finalize", finalize_node)
    g.add_edge(START, "plan")
    g.add_conditional_edges("plan", lambda s: "finalize" if s.get("failure") else "collect_data", ["collect_data", "finalize"])
    g.add_conditional_edges("collect_data", lambda s: "finalize" if s.get("failure") else "supervisor", ["supervisor", "finalize"])
    g.add_conditional_edges("supervisor", lambda s: s["next"], [*ORDER, "conflicts"])
    for a in ORDER:
        g.add_edge(a, "check")
    g.add_edge("check", "supervisor")
    g.add_edge("conflicts", "finalize")
    g.add_edge("finalize", END)
    return g.compile()


def run_research(request: dict, toolbox: Toolbox | None = None, max_retries: int = 2, retry_delay: float = 1.0) -> Run:
    """request = {query, market, period, peers, agents}. Returns a Run with the SupervisorResult and validated outputs."""
    graph = build_graph(toolbox or default_toolbox(), max_retries, retry_delay)
    state = graph.invoke({"request": request, "started": time.perf_counter(), "trace": []}, config={"recursion_limit": 80})
    return state["final"]


def mermaid() -> str:
    return build_graph(default_toolbox()).get_graph().draw_mermaid()
