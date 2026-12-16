"""Pure, deterministic indicator functions (no LLM). All take a pandas Series of closing prices."""
import numpy as np
import pandas as pd

TRADING_DAYS = 252


def sma(close: pd.Series, window: int) -> pd.Series:
    return close.rolling(window).mean()


def ema(close: pd.Series, span: int) -> pd.Series:
    return close.ewm(span=span, adjust=False, min_periods=span).mean()


def rsi(close: pd.Series, period: int = 14) -> pd.Series:
    """Wilder's RSI (exponential smoothing with alpha=1/period)."""
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    out = 100 - 100 / (1 + avg_gain / avg_loss)
    return out.where(avg_loss != 0, 100.0)


def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    line = ema(close, fast) - ema(close, slow)
    sig = line.ewm(span=signal, adjust=False, min_periods=signal).mean()
    return pd.DataFrame({"macd": line, "signal": sig, "hist": line - sig})


def log_returns(close: pd.Series) -> pd.Series:
    return np.log(close / close.shift(1)).dropna()


def historical_volatility(close: pd.Series, window: int | None = None) -> float:
    """Annualised standard deviation of daily log returns (sample std, 252 trading days)."""
    r = log_returns(close)
    if window:
        r = r.tail(window)
    if len(r) < 2:
        return float("nan")
    return float(r.std(ddof=1) * np.sqrt(TRADING_DAYS))


def rolling_volatility(close: pd.Series, window: int = 21) -> pd.Series:
    return log_returns(close).rolling(window).std(ddof=1) * np.sqrt(TRADING_DAYS)


def max_drawdown(close: pd.Series) -> dict:
    """Largest peak-to-trough decline (negative fraction) with the dates involved."""
    running_peak = close.cummax()
    dd = close / running_peak - 1
    trough = dd.idxmin()
    peak = close.loc[:trough].idxmax()
    recovered = bool((close.loc[trough:] >= close.loc[peak]).any())
    return {
        "max_drawdown": float(dd.min()),
        "peak_date": str(getattr(peak, "date", lambda: peak)()),
        "trough_date": str(getattr(trough, "date", lambda: trough)()),
        "peak_price": float(close.loc[peak]),
        "trough_price": float(close.loc[trough]),
        "recovered": recovered,
        "current_drawdown": float(dd.iloc[-1]),
    }


def recent_cross(a: pd.Series, b: pd.Series, lookback: int = 5) -> str | None:
    """'bullish' if a crossed above b, 'bearish' if it crossed below, within the last `lookback` sessions."""
    diff = (a - b).dropna()
    if len(diff) < 2:
        return None
    tail = diff.tail(lookback + 1)
    sign = np.sign(tail.values)
    for i in range(len(sign) - 1, 0, -1):  # most recent crossing first
        if sign[i - 1] <= 0 < sign[i]:
            return "bullish"
        if sign[i - 1] >= 0 > sign[i]:
            return "bearish"
    return None


def daily_returns(close: pd.Series) -> pd.Series:
    """Simple daily returns: (Close_t - Close_(t-1)) / Close_(t-1)."""
    return close.pct_change().dropna()
