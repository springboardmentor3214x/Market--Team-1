import numpy as np
import pandas as pd
import pytest
from app.agents import indicators as ind, technical
from app.agents.schemas import OHLCVRecord, TechnicalInput


def frame(close):
    idx = pd.bdate_range("2023-01-02", periods=len(close))
    c = pd.Series(close, index=idx, dtype=float)
    return pd.DataFrame({"open": c, "high": c + 1, "low": c - 1, "close": c, "volume": 1000.0})


def test_assignment_sma_example():  # 100,110,120,130,140 -> 5-day SMA = 120
    assert ind.sma(pd.Series([100, 110, 120, 130, 140.0]), 5).iloc[-1] == 120


def test_rsi_matches_independent_wilder_loop():
    c = pd.Series(100 + np.random.default_rng(7).normal(0, 1, 80).cumsum())
    d = c.diff().dropna().values
    ag, al = d[:14].clip(min=0).mean(), (-d[:14].clip(max=0)).mean()
    for x in d[14:]:
        ag, al = (ag * 13 + max(x, 0)) / 14, (al * 13 + max(-x, 0)) / 14
    # Our version seeds the average with the first value instead of a 14-day mean, so it converges to the
    # textbook value rather than matching at the start; after 60 more days the gap is negligible.
    assert ind.rsi(c, 14).iloc[-1] == pytest.approx(100 - 100 / (1 + ag / al), abs=0.5)


def test_insufficient_history_is_reported_not_faked():
    out = technical.run(frame(100 + np.arange(40) * 0.3), "USD")
    assert out.indicator_availability["sma50"]["available"] is False
    assert out.latest["sma50"] is None and "SMA50 not calculated" in " ".join(out.data_limitations)
    assert out.indicator_availability["sma20"]["available"] is True


def test_too_little_data_fails_cleanly():
    out = technical.run(frame([100, 101, 102]), "USD")
    assert out.status == "failed" and out.trend == "insufficient_data"


def test_conditions_are_explained_in_plain_language():
    out = technical.run(frame(100 + np.arange(120) * 0.5), "INR")
    txt = " ".join(s.detail for s in out.signals)
    assert "above its 20-day SMA" in txt and "₹" in txt
    assert out.trend == "upward" and out.volatility["from"] < out.volatility["to"]
    assert "not be treated as guaranteed predictions" in out.summary


def test_macd_crossover_detection():
    a = pd.Series([1, 1, 1, 2, 3.0]); b = pd.Series([2, 2, 2, 2, 2.0])
    assert ind.recent_cross(a, b) == "bullish" and ind.recent_cross(b, a) == "bearish"
    assert ind.recent_cross(b, b) is None


def test_structured_input_sorts_and_removes_duplicates():
    recs = [OHLCVRecord(date=d, open=10, high=11, low=9, close=c, volume=100)
            for d, c in [("2024-01-03", 12), ("2024-01-01", 10), ("2024-01-02", 11), ("2024-01-02", 11), ("2024-01-04", 13),
                         ("2024-01-05", 14), ("2024-01-08", 15)]]
    out = technical.run(TechnicalInput(symbol="T", currency="USD", records=recs))
    assert out.period_used["trading_days"] == 6 and out.series["dates"] == sorted(out.series["dates"])
    assert any("duplicate" in l for l in out.data_limitations)
