"""Technical Analysis Agent: indicators, predefined conditions, plain-language explanation."""
import pandas as pd

from . import indicators as ind
from .utils import last_valid, series_to_list

DISCLAIMER = ("Technical indicators describe historical market conditions. "
              "They are not guaranteed predictions of future prices.")


def run_technical_analysis(df: pd.DataFrame, ticker: str) -> dict:
    """df must have Date, Close columns sorted by date with unique dates (see market_data.validate_prices)."""
    if df is None or len(df) < 2:
        raise ValueError("Not enough price data for technical analysis (need at least 2 trading days).")

    close = df["Close"].astype(float).reset_index(drop=True)
    dates = pd.to_datetime(df["Date"]).reset_index(drop=True)
    n = len(close)
    notes = []

    def need(window, label):
        if n < window:
            notes.append(f"{label} unavailable: needs {window} trading days, only {n} available.")
            return False
        return True

    nan = pd.Series([float("nan")] * n)
    sma20 = ind.sma(close, 20) if need(20, "20-day SMA") else nan
    sma50 = ind.sma(close, 50) if need(50, "50-day SMA") else nan
    ema12 = ind.ema(close, 12) if need(12, "12-day EMA") else nan
    ema26 = ind.ema(close, 26) if need(26, "26-day EMA") else nan
    rsi14 = ind.rsi(close, 14) if need(15, "14-day RSI") else nan
    if need(34, "MACD (26-day EMA + 9-day signal)"):
        m = ind.macd(close)
    else:
        m = pd.DataFrame({"macd": nan, "signal": nan, "hist": nan})
    vol_window = 30 if n >= 31 else None
    vol_series = ind.rolling_volatility(close, 30) if vol_window else nan
    if not vol_window:
        notes.append("30-day rolling volatility unavailable: needs 31 trading days.")
    vol_total = ind.annualised_volatility(close)

    latest = {
        "close": last_valid(close), "sma_20": last_valid(sma20), "sma_50": last_valid(sma50),
        "ema_12": last_valid(ema12), "ema_26": last_valid(ema26), "rsi_14": last_valid(rsi14),
        "macd": last_valid(m["macd"]), "macd_signal": last_valid(m["signal"]),
        "macd_hist": last_valid(m["hist"]),
    }

    conditions, sentences = [], []
    c = latest["close"]

    if latest["rsi_14"] is not None:
        r = latest["rsi_14"]
        status = "overbought" if r > 70 else "oversold" if r < 30 else "neutral"
        detail = (f"RSI(14) is {r:.1f}, "
                  + {"overbought": "above 70, the commonly used overbought zone.",
                     "oversold": "below 30, the commonly used oversold zone.",
                     "neutral": "between 30 and 70, so neither threshold is triggered."}[status])
        conditions.append({"name": "RSI zone", "status": status, "detail": detail})
        sentences.append(detail)

    if latest["macd"] is not None and latest["macd_signal"] is not None:
        above = latest["macd"] > latest["macd_signal"]
        detail = (f"The MACD line ({latest['macd']:.2f}) is {'above' if above else 'below'} "
                  f"its signal line ({latest['macd_signal']:.2f}), a "
                  f"{'positive' if above else 'negative'} momentum reading.")
        conditions.append({"name": "MACD vs signal", "status": "bullish" if above else "bearish", "detail": detail})
        sentences.append(detail)

    for key, label in (("sma_20", "20-day SMA"), ("sma_50", "50-day SMA")):
        if latest[key] is not None:
            above = c > latest[key]
            detail = (f"The closing price ({c:.2f}) is {'above' if above else 'below'} the {label} "
                      f"({latest[key]:.2f}).")
            conditions.append({"name": f"Close vs {label}", "status": "above" if above else "below", "detail": detail})
            sentences.append(detail)

    # Trend: only uses averages that could actually be computed.
    if latest["sma_20"] is not None and latest["sma_50"] is not None:
        if c > latest["sma_20"] > latest["sma_50"]:
            trend = "upward"
        elif c < latest["sma_20"] < latest["sma_50"]:
            trend = "downward"
        else:
            trend = "mixed"
        basis = "close, 20-day SMA and 50-day SMA ordering"
    elif latest["sma_20"] is not None:
        trend = "upward" if c > latest["sma_20"] else "downward"
        basis = "close versus 20-day SMA only (50-day SMA unavailable)"
    else:
        trend = "insufficient_data"
        basis = "not enough history for moving averages"
    conditions.append({"name": "Historical trend", "status": trend, "detail": f"Trend is {trend} (basis: {basis})."})

    if vol_total is not None:
        sentences.append(f"Annualised historical volatility over the {n} trading days analysed is {vol_total * 100:.1f}%.")

    explanation = " ".join(sentences) if sentences else "Not enough history to evaluate technical conditions."
    explanation += f" Overall historical trend: {trend}. {DISCLAIMER}"

    return {
        "ticker": ticker,
        "as_of": str(dates.iloc[-1].date()),
        "data_points": n,
        "trend": trend,
        "latest": latest,
        "volatility": {"annualised": None if vol_total is None else round(vol_total, 4),
                       "window": f"full period ({n} trading days)", "method": "std of daily log returns x sqrt(252)"},
        "conditions": conditions,
        "explanation": explanation,
        "notes": notes,
        "disclaimer": DISCLAIMER,
        "series": {
            "dates": [str(d.date()) for d in dates],
            "close": series_to_list(close, 2),
            "sma_20": series_to_list(sma20, 2), "sma_50": series_to_list(sma50, 2),
            "ema_12": series_to_list(ema12, 2), "ema_26": series_to_list(ema26, 2),
            "rsi_14": series_to_list(rsi14, 2),
            "macd": series_to_list(m["macd"]), "macd_signal": series_to_list(m["signal"]),
            "macd_hist": series_to_list(m["hist"]),
            "volatility_30d": series_to_list(vol_series),
        },
    }
