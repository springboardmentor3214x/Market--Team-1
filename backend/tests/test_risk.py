from datetime import date
import numpy as np
import pandas as pd
import pytest
from app.agents import risk
from app.agents.schemas import FundamentalOutput, NewsItem, NewsOutput, TechnicalOutput

TODAY = date(2025, 6, 30)


def frame(close, end="2025-06-27"):
    idx = pd.bdate_range(end=end, periods=len(close))
    c = pd.Series(close, index=idx, dtype=float)
    return pd.DataFrame({"open": c, "high": c + 1, "low": c - 1, "close": c, "volume": 1000.0})


def rnd(n=252, seed=0):
    return frame(100 + np.random.default_rng(seed).normal(0, 1, n).cumsum() + 50)


def fund(view="weak", history=None, **m):
    base = {"revenue_growth_yoy": None, "net_income": None, "net_income_growth_yoy": None, "debt_to_equity": None, "current_ratio": None}
    return FundamentalOutput(status="partial", view=view, metrics={**base, **m}, history=history or [])


def tech(trend="upward"):
    return TechnicalOutput(status="success", trend=trend)


def newsout(net="negative", items=None):
    return NewsOutput(status="partial", net_sentiment=net, items=items or [], official_announcements={"count": 0})


def test_volatility_matches_independent_numpy_reference():
    df = rnd()
    r = np.diff(df["close"].values) / df["close"].values[:-1]
    ref = np.std(r, ddof=1) * np.sqrt(252)
    out = risk.run(df, period="1y", today=TODAY)
    assert out.volatility["annualised"] == pytest.approx(ref, abs=1e-4)
    assert out.volatility["level"] in ("low", "moderate", "high") and "a year" in out.volatility["interpretation"]


def test_max_drawdown_matches_assignment_example():
    # peak 1000 -> low 800 = -20%
    close = [900] * 10 + [1000] + [950] * 5 + [800] + [850] * 20 + [900] * 5
    out = risk.run(frame(close), today=TODAY)
    assert out.max_drawdown["max_drawdown_pct"] == pytest.approx(-20.0)
    assert out.max_drawdown["peak_price"] == 1000 and out.max_drawdown["trough_price"] == 800
    assert out.max_drawdown["recovered"] is False and out.max_drawdown["level"] == "significant"


def test_financial_risks_have_evidence_and_unavailable_checks_are_reported():
    hist = [{"period": "2024-03-31", "total_debt": 180.0, "net_margin": 0.05, "operating_cash_flow": -5.0, "operating_expense": 900.0},
            {"period": "2023-03-31", "total_debt": 100.0, "net_margin": 0.12, "operating_cash_flow": 50.0, "operating_expense": 700.0}]
    f = fund(history=hist, revenue_growth_yoy=-0.15, net_income=20.0, net_income_growth_yoy=-0.4, debt_to_equity=2.5, current_ratio=0.8)
    items, unconf = risk.financial_risks(f)
    titles = " | ".join(i.title for i in items)
    for t in ("Debt is increasing", "Revenue is declining", "Profit is declining", "Profit margin is narrowing",
              "Operating cash flow is negative", "Operating expenses are growing faster than revenue"):
        assert t in titles
    assert all(i.evidence and i.evidence_level == "data" for i in items) and items[0].severity == "high"
    items2, unconf2 = risk.financial_risks(fund())   # no data at all
    assert items2 == [] and len(unconf2) >= 5 and any("Debt trend" in u for u in unconf2)


def test_no_fundamental_means_not_assessed_rather_than_assumed_fine():
    items, unconf = risk.financial_risks(None)
    assert items == [] and "could not be assessed" in unconf[0]


def test_conflicts_between_agents_are_reported_with_reasons():
    c = risk.find_conflicts(fund("weak"), tech("upward"), newsout("negative"))
    pairs = [tuple(x.agents) for x in c]
    assert ("technical", "fundamental") in pairs and ("technical", "news") in pairs
    assert all(x.why_it_matters for x in c)
    assert risk.find_conflicts(fund("strong"), tech("upward"), newsout("positive")) == []


def test_missing_and_outdated_information_detected():
    old = fund(history=[{"period": "2022-03-31"}])
    gaps = risk.find_gaps(TODAY, frame(list(range(100, 140)), end="2025-06-10")["close"], {}, {"issues": ["1 row dropped"]}, "1y",
                          old, None, None)
    text = " | ".join(f"{g.area}: {g.issue}" for g in gaps)
    assert "days old" in text and "year ending 2022-03-31" in text and "Only 40 trading days" in text
    assert "Technical analysis is unavailable" in text and "No relevant recent news" in text and "Data cleaning" in text


def test_scenarios_are_three_hypothetical_and_data_based():
    out = risk.run(rnd(), {"sector": "Technology", "beta": 1.4}, None, fund("weak", revenue_growth_yoy=-0.1), tech("upward"),
                   newsout("negative"), period="1y", today=TODAY)
    assert [s.type for s in out.scenarios] == ["positive", "negative", "uncertain"] and all(s.hypothetical for s in out.scenarios)
    assert any("Revenue growth" in e for e in out.scenarios[1].supporting_evidence)
    assert "disagree" in out.scenarios[2].description
    assert len(out.price_range_scenarios) == 3


def test_sector_items_are_labelled_general_not_company_evidence():
    items, unconf = risk.sector_risks({"sector": "Technology", "beta": 1.3}, None)
    gen = [i for i in items if i.evidence_level == "general"]
    assert gen and all("not evidence about this company" in i.explanation for i in gen)
    assert any(i.evidence_level == "data" and "Beta" in i.evidence[0] for i in items)
    assert any("not confirmed" in u for u in unconf)


def test_news_regulatory_item_becomes_reported_risk_with_source():
    n = NewsItem(title="Firm faces SEC probe", publisher="X", url="https://x/1", published_at=None, sentiment="negative", events=["regulatory"])
    items, _ = risk.sector_risks({}, newsout("negative", [n]))
    assert items[0].evidence_level == "reported" and items[0].sources == ["https://x/1"]


def test_overall_level_is_transparent_and_reliability_reported():
    out = risk.run(rnd(), {}, None, None, None, None, period="1y", today=TODAY)
    assert out.score_breakdown[-1]["factor"] == "Total" and out.risk_level in ("low", "moderate", "high")
    assert out.agent_reliability["fundamental"]["level"] == "unavailable"
    assert out.disclaimer and out.status == "partial"


def test_too_little_price_data_fails_cleanly():
    out = risk.run(frame(list(range(100, 110))), today=TODAY)
    assert out.status == "failed" and out.volatility == {}
