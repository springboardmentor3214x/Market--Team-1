"""Numerical validation against independently computed reference values (no network needed)."""
import math

import numpy as np
import pandas as pd

from app.analysis import indicators as ind
from app.analysis.fundamental import run_fundamental_analysis
from app.analysis.news import run_news_analysis
from app.analysis.risk import run_risk_analysis
from app.analysis.technical import run_technical_analysis


def synthetic_prices(n=120, seed=1):
    """TEST DATA ONLY - generated for unit tests, never used by the application."""
    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(rng.normal(0.0005, 0.01, n)))
    dates = pd.bdate_range("2025-01-01", periods=n)
    return pd.DataFrame({"Date": dates, "Open": close, "High": close * 1.01, "Low": close * 0.99,
                         "Close": close, "Volume": 1000})


def test_sma_matches_module_example():
    close = pd.Series([100, 110, 120, 130, 140], dtype=float)
    assert ind.sma(close, 5).iloc[-1] == 120.0
    assert math.isnan(ind.sma(close, 5).iloc[3])


def test_ema_matches_manual_recursion():
    close = pd.Series(synthetic_prices(60)["Close"].values)
    span, alpha = 12, 2 / 13
    manual = [close.iloc[0]]
    for p in close.iloc[1:]:
        manual.append(alpha * p + (1 - alpha) * manual[-1])
    assert np.allclose(ind.ema(close, span).iloc[span - 1:].values, manual[span - 1:])


def test_rsi_bounds_and_extremes():
    up = pd.Series(np.arange(1, 40, dtype=float))
    down = pd.Series(np.arange(40, 1, -1, dtype=float))
    assert ind.rsi(up).iloc[-1] == 100.0
    assert ind.rsi(down).iloc[-1] < 1e-9
    r = ind.rsi(pd.Series(synthetic_prices(100)["Close"].values)).dropna()
    assert ((r >= 0) & (r <= 100)).all()


def test_rsi_matches_manual_wilder():
    close = pd.Series(synthetic_prices(80)["Close"].values)
    d = close.diff().fillna(0)
    g, l = d.clip(lower=0).values, (-d.clip(upper=0)).values
    ag, al = g[1], l[1]
    for i in range(2, len(close)):
        ag = (ag * 13 + g[i]) / 14
        al = (al * 13 + l[i]) / 14
    expected = 100 - 100 / (1 + ag / al)
    assert abs(ind.rsi(close).iloc[-1] - expected) < 1e-6


def test_macd_is_ema_difference():
    close = pd.Series(synthetic_prices(100)["Close"].values)
    m = ind.macd(close)
    assert np.allclose(m["macd"].dropna(), (ind.ema(close, 12) - ind.ema(close, 26)).dropna())
    assert np.allclose(m["hist"].dropna(), (m["macd"] - m["signal"]).dropna())


def test_volatility_and_drawdown():
    close = pd.Series([100.0, 110.0, 99.0, 120.0, 90.0])
    r = np.log(close / close.shift(1)).dropna()
    assert abs(ind.annualised_volatility(close) - r.std(ddof=1) * math.sqrt(252)) < 1e-12
    dd = ind.max_drawdown(close)
    assert abs(dd["max_drawdown"] - (90 / 120 - 1)) < 1e-12


def test_technical_agent_handles_short_history():
    out = run_technical_analysis(synthetic_prices(25), "TEST")
    assert out["latest"]["sma_50"] is None
    assert any("50-day SMA unavailable" in n for n in out["notes"])
    assert out["trend"] in ("upward", "downward", "mixed", "insufficient_data")


def test_technical_agent_full():
    out = run_technical_analysis(synthetic_prices(150), "TEST")
    assert out["latest"]["sma_50"] is not None and out["latest"]["rsi_14"] is not None
    assert len(out["series"]["close"]) == 150 == len(out["series"]["macd"])
    assert "not guaranteed predictions" in out["explanation"]


def test_fundamental_agent_calculations_and_missing_data():
    fin = {"name": "X", "price": 100.0, "eps": 5.0, "book_value_per_share": 20.0,
           "income": [{"period": "2025", "revenue": 1100, "net_income": 110}, {"period": "2024", "revenue": 1000, "net_income": 120}],
           "balance": [{"period": "2025", "total_debt": 500, "equity": 1000}]}
    out = run_fundamental_analysis(fin, "X")
    m = out["metrics"]
    assert m["pe_ratio"] == 20.0 and m["pb_ratio"] == 5.0
    assert abs(m["roe"] - 0.11) < 1e-12 and abs(m["revenue_growth_yoy"] - 0.1) < 1e-12
    assert any(f["flag"] == "declining_profitability" for f in out["flags"])
    sparse = run_fundamental_analysis({"name": "Y"}, "Y")
    assert sparse["metrics"]["pe_ratio"] is None and sparse["data_issues"]


def test_news_agent_never_invents():
    assert run_news_analysis([], "X")["status"] == "unavailable"
    arts = [{"title": "Company beats estimates, profit surges", "url": "https://a", "published_at": "2026-01-01"},
            {"title": "Regulator opens probe into company", "url": "https://b", "published_at": "2026-01-02"}]
    out = run_news_analysis(arts, "X")
    assert out["overall_sentiment"] == "mixed" and out["conflicts"]
    assert all(a["url"] for a in out["articles"])


def test_risk_agent_flags_conflict():
    df = synthetic_prices(120)
    tech = {"trend": "upward"}
    fund = {"flags": [{"flag": "declining_profitability", "severity": "medium"}], "metrics": {}, "data_issues": []}
    out = run_risk_analysis(df, "X", tech, fund, None)
    assert out["conflicts"] and out["metrics"]["max_drawdown"] <= 0
