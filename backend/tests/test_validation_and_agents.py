import numpy as np
import pandas as pd
import pytest
from app.agents import fundamental, news, risk, technical
from app.agents.schemas import FundamentalInput, NewsInput
from app.services.validation import validate_ohlcv


def raw(n=5):
    idx = pd.bdate_range("2024-01-01", periods=n, name="Date")
    return pd.DataFrame({"Open": 100.0, "High": 105.0, "Low": 95.0, "Close": 100.0, "Volume": 1000}, index=idx)


def test_clean_data_untouched():
    df, rep = validate_ohlcv(raw())
    assert len(df) == 5 and rep["issues"] == [] and rep["is_usable"]


def test_missing_duplicate_and_inconsistent():
    r = raw(6)
    r.iloc[1, r.columns.get_loc("Close")] = np.nan          # missing close
    r.iloc[2, r.columns.get_loc("High")] = 90.0             # high < low
    dup = r.iloc[[3]].copy()
    r = pd.concat([r, dup])                                  # duplicate date
    r.iloc[4, r.columns.get_loc("Open")] = 200.0            # open outside range -> flagged only
    df, rep = validate_ohlcv(r)
    c = rep["counts"]
    assert c["rows_missing_price"] == 1 and c["high_below_low"] == 1
    assert c["duplicate_dates_removed"] == 1 and c["open_close_outside_range_flagged"] == 1
    assert len(df) == 4 and df.index.is_unique and df.index.is_monotonic_increasing


def test_fundamental_ratios_against_hand_calculation():
    inp = FundamentalInput(
        symbol="TEST", currency="USD", latest_price=100.0, shares_outstanding=10.0,
        income_statement={"2024-03-31": {"Total Revenue": 1100.0, "Net Income": 200.0, "Diluted EPS": 20.0},
                          "2023-03-31": {"Total Revenue": 1000.0, "Net Income": 150.0}},
        balance_sheet={"2024-03-31": {"Stockholders Equity": 1000.0, "Total Debt": 500.0}})
    m = fundamental.run(inp).metrics
    assert m["revenue_growth_yoy"] == pytest.approx(0.10)
    assert m["net_margin"] == pytest.approx(200 / 1100, abs=1e-4)
    assert m["pe"] == pytest.approx(5.0) and m["pb"] == pytest.approx(1.0)
    assert m["roe"] == pytest.approx(0.2) and m["debt_to_equity"] == pytest.approx(0.5)


def test_fundamental_missing_data_is_reported_not_invented():
    out = fundamental.run(FundamentalInput(symbol="X", currency="USD", latest_price=10.0))
    assert out.status == "failed" and out.metrics == {}


def test_technical_and_risk_on_synthetic_uptrend():
    idx = pd.bdate_range("2023-01-01", periods=260)
    close = pd.Series(100 + np.arange(260) * 0.5 + np.random.default_rng(0).normal(0, 0.5, 260), index=idx)
    df = pd.DataFrame({"open": close, "high": close + 1, "low": close - 1, "close": close, "volume": 1000.0})
    t = technical.run(df)
    assert t.trend == "upward" and "not predictions" in t.disclaimer
    r = risk.run(df, {}, {}, None, t, None)
    assert r.volatility_annualised > 0 and r.max_drawdown["max_drawdown"] <= 0
    assert any("Fundamental analysis is unavailable" in g.issue for g in r.missing_or_outdated)


def test_news_without_items_is_unavailable_and_conflicts_flagged():
    assert news.run(NewsInput(symbol="X", items=[])).net_sentiment == "unavailable"
    items = [{"title": "Company beats earnings, profit surges", "url": "https://a", "published_at": None},
             {"title": "Company misses earnings as profit falls", "url": "https://b", "published_at": None}]
    out = news.run(NewsInput(symbol="X", items=items))
    assert out.conflicting_reports and all(i.url for i in out.items)
