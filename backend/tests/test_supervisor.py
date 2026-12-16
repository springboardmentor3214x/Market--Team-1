"""Supervisor workflow tests. Data here is synthetic and used ONLY to drive tests; real agents run on it."""
from dataclasses import replace
import numpy as np
import pandas as pd
import pytest
from app.agents import news as news_agent
from app.agents.schemas import NewsInput, TechnicalOutput
from app.orchestration.graph import run_research
from app.orchestration.tools import default_toolbox
from app.services import market_data as md

ART = [{"title": "Acme wins major cloud contract", "summary": "Acme signed a multi-year deal.", "publisher": "Reuters",
        "url": "https://x/1", "published_at": "2099-01-01T00:00:00Z", "source_kind": "news_report"}]


def pkg_for(symbol, name, seed, market="NSE", cur="INR", growth=-0.1):
    idx = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=252, name="date")
    c = pd.Series(100 + np.random.default_rng(seed).normal(0, 1, 252).cumsum() + 80, index=idx)
    df = pd.DataFrame({"open": c, "high": c + 1, "low": c - 1, "close": c, "volume": 1000.0}, index=idx)
    st = {"income_statement": {"2024-03-31": {"Total Revenue": 1000 * (1 + growth), "Net Income": 90.0},
                               "2023-03-31": {"Total Revenue": 1000.0, "Net Income": 120.0}},
          "balance_sheet": {"2024-03-31": {"Total Debt": 500.0, "Stockholders Equity": 600.0}, "2023-03-31": {"Total Debt": 300.0, "Stockholders Equity": 580.0}},
          "cash_flow": {"2024-03-31": {"Operating Cash Flow": 40.0}, "2023-03-31": {"Operating Cash Flow": 80.0}}}
    return {"symbol": symbol, "market": market, "period": "1y", "ohlcv": df, "validation": {"issues": []}, "statements": st, "unavailable": [],
            "provider_reference_ratios": {}, "source": {"provider": "stub", "retrieved_at": "2025-01-01T00:00:00+00:00", "last_trading_date": "x"},
            "profile": {"symbol": symbol, "name": name, "currency": cur, "sector": "Technology", "beta": 1.1, "shares_outstanding": 10.0, "website": None}}


def good_news(pkg):
    got = {"items": ART, "official_items": [], "official_status": "stub", "providers": [{"name": "stub", "status": "ok", "count": 1}]}
    return news_agent.run(NewsInput(symbol=pkg["symbol"], company_name="Acme Ltd", **got)), got


def tb(pkg=None, **over):
    base = replace(default_toolbox(), fetch_data=lambda q, m, p: pkg or pkg_for("ACME.NS", "Acme Ltd", 1), news=good_news)
    return replace(base, **over)


REQ = {"query": "acme", "market": "NSE", "period": "1y", "peers": [], "agents": ["fundamental", "technical", "news", "risk"]}
go = lambda toolbox, **kw: run_research(REQ if "req" not in kw else kw["req"], toolbox, max_retries=2, retry_delay=0)


def states(run):
    return {r.agent: r for r in run.supervisor.agent_runs}


def test_happy_path_runs_all_agents_in_order_and_validates():
    run = go(tb())
    s = run.supervisor
    assert s.status == "completed" and s.plan == ["fundamental", "technical", "news", "risk"] and s.framework == "LangGraph"
    assert all(r.state in ("ok", "partial") and r.attempts == 1 for r in s.agent_runs)
    order = [e["node"] for e in s.trace if e["node"] in ("fundamental", "technical", "news", "risk")]
    assert order == ["fundamental", "technical", "news", "risk"]     # risk only after the others
    assert set(run.outputs) == {"fundamental", "technical", "news", "risk"} and len(run.sources) >= 3
    ri = run.report_input()
    assert set(ri["analyses"]) == {"fundamental", "technical", "news", "risk"} and ri["unavailable"] == []


def test_two_different_companies_get_their_own_results():
    a = go(tb(pkg_for("INFY.NS", "Infosys Limited", 1)))
    b = go(tb(pkg_for("AAPL", "Apple Inc.", 2, "NASDAQ", "USD", growth=0.1)))
    assert a.supervisor.symbol == "INFY.NS" and b.supervisor.symbol == "AAPL"
    assert a.outputs["technical"].symbol == "INFY.NS" and b.outputs["technical"].symbol == "AAPL"
    assert a.outputs["fundamental"].metrics["revenue_growth_yoy"] < 0 < b.outputs["fundamental"].metrics["revenue_growth_yoy"]
    assert a.outputs["risk"].volatility["annualised"] != b.outputs["risk"].volatility["annualised"]


def test_news_failure_is_retried_then_succeeds():
    calls = {"n": 0}

    def flaky(pkg):
        calls["n"] += 1
        if calls["n"] < 3:   # first two attempts: provider down
            return news_agent.run(NewsInput(symbol="ACME.NS", company_name="Acme Ltd", items=[],
                                            providers=[{"name": "stub", "status": "failed", "error": "timeout"}])), {}
        return good_news(pkg)
    run = go(tb(news=flaky))
    r = states(run)["news"]
    assert r.attempts == 3 and r.state in ("ok", "partial") and run.outputs["news"].items
    assert any("succeeded after 3 attempts" in w for w in run.supervisor.warnings)


def test_news_permanent_failure_is_bounded_reported_and_never_invented():
    calls = {"n": 0}

    def down(pkg):
        calls["n"] += 1
        return news_agent.run(NewsInput(symbol="ACME.NS", company_name="Acme Ltd", items=[],
                                        providers=[{"name": "stub", "status": "failed", "error": "timeout"}])), {}
    run = go(tb(news=down))
    r = states(run)["news"]
    assert calls["n"] == 3 and r.attempts == 3 and r.state == "unavailable"          # 1 try + 2 retries, then stop
    assert run.outputs["news"].items == [] and run.outputs["news"].net_sentiment == "unavailable"
    assert run.supervisor.status == "partial" and "news" not in run.report_input()["analyses"]
    assert any("News analysis is unavailable" in w for w in run.supervisor.warnings)
    assert states(run)["risk"].state in ("ok", "partial")                             # others still completed


def test_agent_exception_is_retried_then_marked_error_and_others_continue():
    def boom(pkg, peers):
        raise RuntimeError("statement parser crashed")
    run = go(tb(fundamental=boom))
    r = states(run)["fundamental"]
    assert r.state == "error" and r.attempts == 3 and "statement parser crashed" in r.errors[-1]
    assert "fundamental" not in run.outputs and run.supervisor.status == "partial"
    assert states(run)["technical"].state in ("ok", "partial") and states(run)["risk"].state in ("ok", "partial")


def test_invalid_output_is_rejected_not_passed_on():
    bad = lambda pkg: TechnicalOutput(status="success", summary="looks fine", trend="upward")  # no series / signals
    run = go(tb(technical=bad))
    r = states(run)["technical"]
    assert r.state == "invalid" and r.validation_issues and "technical" not in run.outputs
    assert any("rejected by validation" in w for w in run.supervisor.warnings)


def test_wrong_output_type_is_rejected():
    run = go(tb(technical=lambda pkg: {"trend": "upward"}))
    assert states(run)["technical"].state == "invalid"


def test_company_not_found_stops_early_without_running_agents():
    def nf(*a):
        raise md.SymbolNotFound("No NSE-listed company found for 'zzz'.")
    run = go(tb(fetch_data=nf))
    s = run.supervisor
    assert s.status == "failed" and s.failure["type"] == "symbol_not_found" and run.outputs == {}
    assert not [e for e in s.trace if e["node"] in ("fundamental", "technical", "news", "risk")]


def test_data_provider_outage_is_retried_then_reported():
    n = {"c": 0}

    def down(*a):
        n["c"] += 1
        raise md.ProviderError("Yahoo timeout")
    run = go(tb(fetch_data=down))
    assert n["c"] == 3 and run.supervisor.failure["type"] == "provider_error"


def test_risk_request_pulls_in_the_agents_it_depends_on():
    run = go(tb(), req={**REQ, "agents": ["risk"]})
    s = run.supervisor
    assert s.plan == ["fundamental", "technical", "news", "risk"] and len(s.plan_notes) == 3
    assert all(r.added_by_dependency for r in s.agent_runs if r.agent != "risk")


def test_only_requested_agents_run():
    run = go(tb(), req={**REQ, "agents": ["technical"]})
    assert run.supervisor.plan == ["technical"] and set(run.outputs) == {"technical"}


def rising_but_loss_making():
    p = pkg_for("ACME.NS", "Acme Ltd", 3, growth=-0.3)
    ups = pd.Series(np.linspace(100, 200, 252), index=p["ohlcv"].index)
    p["ohlcv"] = pd.DataFrame({"open": ups, "high": ups + 1, "low": ups - 1, "close": ups, "volume": 1000.0})
    p["statements"]["income_statement"]["2024-03-31"]["Net Income"] = -50.0   # net loss -> weak fundamentals
    return p


def test_conflicts_are_found_and_preserved():
    run = go(tb(rising_but_loss_making()))
    assert run.outputs["technical"].trend == "upward" and run.outputs["fundamental"].view == "weak"
    c = run.supervisor.conflicts
    assert c and c[0]["detected_by"] == "risk agent" and {"technical", "fundamental"} == set(c[0]["agents"])
    assert any("conflicting finding" in w for w in run.supervisor.warnings)
    assert run.report_input()["conflicts"] == c          # carried to the Module 8 hand-off


def test_conflicts_still_checked_when_risk_agent_is_down():
    def boom(pkg, outs):
        raise RuntimeError("risk crashed")
    run = go(tb(rising_but_loss_making(), risk=boom))
    assert states(run)["risk"].state == "error"
    c = run.supervisor.conflicts
    assert c and "supervisor" in c[0]["detected_by"]


def test_empty_request_is_rejected():
    run = go(tb(), req={**REQ, "query": "  "})
    assert run.supervisor.failure["type"] == "bad_request" and run.outputs == {}
