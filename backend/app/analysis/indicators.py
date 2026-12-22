"""Pure calculation functions (no network, no database) so they can be verified independently.

Conventions
-----------
* All indicators use the Close price.
* EMA uses pandas ewm(span=N, adjust=False): alpha = 2/(N+1), seeded with the first close.
* RSI uses Wilder's smoothing: alpha = 1/period.
* Historical volatility = sample std-dev of daily log returns, annualised by sqrt(252).
"""
import numpy as np
import pandas as pd

TRADING_DAYS = 252


def sma(close: pd.Series, window: int) -> pd.Series:
    return close.rolling(window=window, min_periods=window).mean()


def ema(close: pd.Series, span: int) -> pd.Series:
    return close.ewm(span=span, adjust=False, min_periods=span).mean()


def rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1 / period, adjust=False, min_periods=period).mean()
    rs = avg_gain / avg_loss
    out = 100 - 100 / (1 + rs)
    out = out.mask((avg_loss == 0) & (avg_gain > 0), 100.0)  # only gains
    out = out.mask((avg_loss == 0) & (avg_gain == 0), 50.0)  # flat prices
    return out


def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    line = ema(close, fast) - ema(close, slow)
    sig = line.ewm(span=signal, adjust=False, min_periods=signal).mean()
    return pd.DataFrame({"macd": line, "signal": sig, "hist": line - sig})


def log_returns(close: pd.Series) -> pd.Series:
    return np.log(close / close.shift(1))


def rolling_volatility(close: pd.Series, window: int = 30) -> pd.Series:
    """Annualised rolling historical volatility (as a fraction, 0.25 = 25%)."""
    return log_returns(close).rolling(window=window, min_periods=window).std(ddof=1) * np.sqrt(TRADING_DAYS)


def annualised_volatility(close: pd.Series):
    """Volatility over the whole supplied period, or None if fewer than 2 returns."""
    r = log_returns(close).dropna()
    if len(r) < 2:
        return None
    return float(r.std(ddof=1) * np.sqrt(TRADING_DAYS))


def max_drawdown(close: pd.Series, dates: pd.Series = None):
    """Largest peak-to-trough decline. Returns dict with drawdown (negative fraction) and dates."""
    close = close.reset_index(drop=True)
    running_peak = close.cummax()
    dd = close / running_peak - 1.0
    trough_idx = int(dd.idxmin())
    peak_idx = int(close.iloc[: trough_idx + 1].idxmax())
    result = {"max_drawdown": float(dd.iloc[trough_idx]), "peak_value": float(close.iloc[peak_idx]),
              "trough_value": float(close.iloc[trough_idx])}
    if dates is not None:
        dates = dates.reset_index(drop=True)
        result["peak_date"] = str(pd.Timestamp(dates.iloc[peak_idx]).date())
        result["trough_date"] = str(pd.Timestamp(dates.iloc[trough_idx]).date())
    return result
