import numpy as np
import pandas as pd
import pytest
from app.agents import indicators as ind

IDX = pd.bdate_range("2024-01-01", periods=60)


def test_sma_matches_manual():
    s = pd.Series(np.arange(1, 61, dtype=float), index=IDX)
    assert ind.sma(s, 5).iloc[-1] == pytest.approx((56 + 57 + 58 + 59 + 60) / 5)


def test_ema_matches_recursive_definition():
    s = pd.Series([10, 11, 12, 11, 13, 14], dtype=float)
    a, e = 2 / (3 + 1), [10.0]
    for v in s.iloc[1:]:
        e.append(a * v + (1 - a) * e[-1])
    assert ind.ema(s, 3).iloc[-1] == pytest.approx(e[-1])


def test_rsi_bounds_and_extremes():
    up = pd.Series(np.arange(1, 61, dtype=float))
    assert ind.rsi(up).iloc[-1] == 100
    down = pd.Series(np.arange(60, 0, -1, dtype=float))
    assert ind.rsi(down).iloc[-1] == pytest.approx(0, abs=1e-9)
    rnd = pd.Series(100 + np.random.default_rng(1).normal(0, 1, 200).cumsum())
    r = ind.rsi(rnd).dropna()
    assert ((r >= 0) & (r <= 100)).all()


def test_macd_hist_identity():
    s = pd.Series(100 + np.random.default_rng(2).normal(0, 1, 100).cumsum())
    m = ind.macd(s)
    assert (m["hist"] - (m["macd"] - m["signal"])).abs().max() < 1e-12


def test_volatility_matches_numpy_reference():
    s = pd.Series(100 + np.random.default_rng(3).normal(0, 1, 120).cumsum())
    ref = np.std(np.diff(np.log(s.values)), ddof=1) * np.sqrt(252)
    assert ind.historical_volatility(s) == pytest.approx(ref)


def test_max_drawdown_known_series():
    s = pd.Series([100, 120, 90, 110, 80, 130], index=pd.bdate_range("2024-01-01", periods=6))
    d = ind.max_drawdown(s)
    assert d["max_drawdown"] == pytest.approx(80 / 120 - 1)
    assert d["peak_price"] == 120 and d["trough_price"] == 80 and d["recovered"] is True
