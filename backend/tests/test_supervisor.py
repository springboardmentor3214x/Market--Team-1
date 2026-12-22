"""Module 7 tests: successful and failing workflow scenarios.

Market data is replaced by TEST-ONLY synthetic data; no network is used.
Graph tests need `langgraph` (pip install -r requirements.txt) and are skipped otherwise.
"""
import numpy as np
import pandas as pd
import pytest

from app.supervisor.nodes import find_conflicts, make_nodes
from app.supervisor.provider import DataProvider
from app.supervisor.validation import validate_agent_output


def prices(n=150):
    """TEST DATA ONLY: steadily rising prices so the technical trend is 'upward'."""
    close = np.linspace(100, 160, n) + np.sin(np.arange(n)) * 0.5
    return pd.DataFrame({"Date": pd.bdate_range("2026-01-01", periods=n), "Open": close, "High": close * 1.01,
                         "Low": close * 0.99, "Close": close, "Volume": 1000})


WEAK_FIN = {"name": "Test Co", "sector": "IT", "price": 100.0, "eps": 5.0, "book_value_per_share": 20.0,
            "income": [{"period": "2026-03-31", "revenue": 1000, "net_income": 100, "operating_expense": 500},
                       {"period": "2025-03-31", "revenue": 1100, "net_income": 150, "operating_expense": 400}],
            "balance": [{"period": "2026-03-31", "total_debt": 600, "equity": 1000},
                        {"period": "2025-03-31", "total_debt": 500, "equity": 1000}],
            "cashflow": [{"period": "2026-03-31", "operating_cash_flow": 80}, {"period": "2025-03-31", "operating_cash_flow": 100}]}
ARTICLES = [{"title": "Test Co beats estimates as profit surges", "summary": "", "publisher": "Wire",
             "url": "https://example.com/1", "published_at": "2026-05-01T10:00:00Z"}]


def provider(news=None, fin=None, history=None):
    return DataProvider("INFY", "NSE", "1y",
                        fetch_history=history or (lambda s, p: prices()),
                        fetch_financials=fin or (lambda s: WEAK_FIN),
                        fetch_news=news or (lambda s: ARTICLES))


def run(prov, **kw):
    pytest.importorskip("langgraph")
    from app.supervisor.workflow import run_research
    return run_research("Infosys", "INFY", "NSE", "1y", prov, **kw)


# ---------- pure logic (no langgraph needed) ----------
def test_validation_rejects_empty_and_malformed():
    assert validate_agent_output("news", {})[0] is False
    assert validate_agent_output("news", None)[0] is False
    assert validate_agent_output("news", "text")[0] is False
    ok, reason = validate_agent_output("technical", {"ticker": "X"})
    assert not ok and "missing fields" in reason


def test_conflicts_are_recorded_with_explanation():
    state = {"agent_status": {"technical": "completed", "fundamental": "completed", "news": "completed"},
             "technical_result": {"trend": "upward"},
             "fundamental_result": {"flags": [{"flag": "declining_profitability"}], "metrics": {}},
             "news_result": {"overall_sentiment": "positive", "conflicts": []}}
    found = find_conflicts(state)
    assert {tuple(c["agents"]) for c in found} == {("technical", "fundamental"), ("news", "fundamental")}
    assert all(c["why_it_matters"] for c in found)


def test_no_conflict_when_agent_unavailable():
    state = {"agent_status": {"technical": "completed", "fundamental": "unavailable", "news": "completed"},
             "technical_result": {"trend": "upward"}, "fundamental_result": None,
             "news_result": {"overall_sentiment": "positive", "conflicts": []}}
    assert find_conflicts(state) == []


# ---------- full LangGraph workflow ----------
def test_all_four_agents_succeed():
    final = run(provider())
    d = final["final_data"]
    assert set(d["agent_status"].values()) == {"completed"}
    assert all(d[k] for k in ("fundamental", "technical", "news", "risk"))
    assert d["warnings"] == [] and d["retry_count"] == {a: 0 for a in d["retry_count"]}


def test_news_fails_once_then_retry_succeeds():
    calls = []

    def flaky(symbol):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("temporary network error")
        return ARTICLES

    final = run(provider(news=flaky))
    d = final["final_data"]
    assert d["agent_status"]["news"] == "completed" and d["retry_count"]["news"] == 1 and len(calls) == 2
    assert d["news"]["articles"][0]["url"] == "https://example.com/1"
    # risk must have been recomputed with the news that arrived on retry
    assert not any("without" in w for w in d["warnings"])


def test_news_fails_repeatedly_marked_unavailable_and_others_continue():
    calls = []

    def always_down(symbol):
        calls.append(1)
        raise RuntimeError("provider down")

    final = run(provider(news=always_down))
    d = final["final_data"]
    assert d["agent_status"]["news"] == "unavailable"
    assert len(calls) == 3 and d["retry_count"]["news"] == 2        # 1 attempt + 2 retries, then stop
    assert d["news"] is None                                           # nothing invented
    assert d["agent_status"]["technical"] == d["agent_status"]["fundamental"] == "completed"
    assert d["agent_status"]["risk"] == "completed"
    assert any("News analysis is unavailable" in w for w in d["warnings"])
    assert any("news" in m for m in d["risk"]["missing_information"])


def test_permanent_error_is_not_retried():
    calls = []

    def bad(symbol):
        calls.append(1)
        raise ValueError("No financial data for this ticker")

    d = run(provider(fin=bad))["final_data"]
    assert d["agent_status"]["fundamental"] == "unavailable" and len(calls) == 1
    assert d["retry_count"]["fundamental"] == 0


def test_empty_output_is_flagged_and_not_treated_as_success():
    pytest.importorskip("langgraph")
    from app.supervisor.nodes import default_runners
    prov = provider()
    runners = default_runners(prov)
    runners["technical"] = lambda s: {}
    d = run(prov, runners=runners)["final_data"]
    assert d["agent_status"]["technical"] == "unavailable"
    assert "Invalid output: empty output" in d["errors"]["technical"]
    assert d["technical"] is None and d["agent_status"]["news"] == "completed"


def test_invalid_structure_is_rejected():
    pytest.importorskip("langgraph")
    from app.supervisor.nodes import default_runners
    prov = provider()
    runners = default_runners(prov)
    runners["news"] = lambda s: {"unexpected": True}
    d = run(prov, runners=runners)["final_data"]
    assert d["agent_status"]["news"] == "unavailable" and "missing fields" in d["errors"]["news"]


def test_different_findings_are_recorded():
    d = run(provider())["final_data"]
    assert any(c["agents"] == ["technical", "fundamental"] for c in d["conflicts"])
    assert d["technical"]["trend"] == "upward" and d["fundamental"]["flags"]


def test_status_callback_reports_progress():
    events = []
    run(provider(), on_status=lambda a, s, e=None: events.append((a, s)))
    for agent in ("fundamental", "technical", "news", "risk"):
        assert (agent, "running") in events and (agent, "completed") in events


def test_provider_logs_failures_and_does_not_cache_them():
    calls = []

    def flaky(symbol):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("x")
        return ARTICLES

    p = provider(news=flaky)
    with pytest.raises(RuntimeError):
        p.news()
    assert p.news() == ARTICLES and [e["status"] for e in p.log] == ["error", "ok"]
