"""Technical Analysis Agent (Module 4). Formulas and periods are documented in docs/TECHNICAL_INDICATORS.md."""
import pandas as pd
from . import indicators as ind
from .llm import explain
from .schemas import Signal, TechnicalInput, TechnicalOutput
from ..services.validation import validate_ohlcv

SMA_PERIODS = (5, 20, 50)
EMA_PERIODS = (12, 26)
RSI_PERIOD = 14
MACD_PARAMS = (12, 26, 9)
MIN_ROWS = 5
CUR = {"INR": "₹", "USD": "$", "EUR": "€", "GBP": "£"}


def _f(x, n=4):
    return None if x is None or pd.isna(x) else round(float(x), n)


def _series(s: pd.Series) -> list:
    return [_f(v) for v in s]


def run(data: pd.DataFrame | TechnicalInput, currency: str = "", symbol: str | None = None) -> TechnicalOutput:
    """Input: TechnicalInput (records) or an already validated OHLCV DataFrame indexed by date."""
    limits: list[str] = []
    if isinstance(data, TechnicalInput):
        symbol, currency = data.symbol, data.currency
        raw = pd.DataFrame([r.model_dump() for r in data.records])
        if raw.empty:
            return TechnicalOutput(status="failed", symbol=symbol, summary="No price data was supplied.",
                                   data_limitations=["Empty price history."])
        df, report = validate_ohlcv(raw)  # sorts by date, removes duplicates and invalid rows
        limits += [f"Data cleaning: {i}" for i in report["issues"]]
    else:
        df = data
    n = len(df)
    sym = CUR.get(currency, "")
    if n < MIN_ROWS:
        return TechnicalOutput(status="failed", symbol=symbol, summary="Not enough price history to calculate indicators.",
                               data_limitations=limits + [f"Only {n} valid trading days; at least {MIN_ROWS} are required."])

    close = df["close"]
    price = float(close.iloc[-1])
    smas = {p: ind.sma(close, p) for p in SMA_PERIODS}
    emas = {p: ind.ema(close, p) for p in EMA_PERIODS}
    rsi = ind.rsi(close, RSI_PERIOD)
    m = ind.macd(close, *MACD_PARAMS)
    roll_vol = ind.rolling_volatility(close, 21)

    # ---- which indicators can be trusted with this much history ----
    need = {f"sma{p}": p for p in SMA_PERIODS}
    need.update({f"ema{p}": p for p in EMA_PERIODS})
    need.update({"rsi14": RSI_PERIOD + 1, "macd": MACD_PARAMS[1] + MACD_PARAMS[2] - 1, "volatility": 21})
    avail = {}
    for k, req in need.items():
        ok = n >= req
        avail[k] = {"available": ok, "required_trading_days": req, "have": n,
                    "reason": None if ok else f"Needs {req} trading days; only {n} available in the selected period."}
        if not ok:
            limits.append(f"{k.upper()} not calculated: {avail[k]['reason']}")
    ok = lambda k: avail[k]["available"]

    # ---- predefined conditions, each explained in plain language ----
    sig: list[Signal] = []
    for p in (20, 50):
        if ok(f"sma{p}"):
            v = smas[p].iloc[-1]; up = price > v
            sig.append(Signal(name=f"Price vs {p}-day SMA", direction="bullish" if up else "bearish",
                detail=f"The closing price ({sym}{price:,.2f}) is {'above' if up else 'below'} its {p}-day SMA ({sym}{v:,.2f}), "
                       f"meaning the recent price is {'higher' if up else 'lower'} than its average over the last {p} trading days."))
    if ok("sma50"):
        up = smas[20].iloc[-1] > smas[50].iloc[-1]
        cross = ind.recent_cross(smas[20], smas[50])
        extra = (f" The 20-day SMA crossed {'above' if cross == 'bullish' else 'below'} the 50-day SMA within the last 5 sessions."
                 if cross else "")
        sig.append(Signal(name="20-day SMA vs 50-day SMA", direction="bullish" if up else "bearish",
            detail=f"The short-term average ({sym}{smas[20].iloc[-1]:,.2f}) is {'above' if up else 'below'} the longer-term average "
                   f"({sym}{smas[50].iloc[-1]:,.2f}).{extra}"))
    if ok("ema26"):
        e12, e26 = emas[12].iloc[-1], emas[26].iloc[-1]; up = e12 > e26
        sig.append(Signal(name="12-day EMA vs 26-day EMA", direction="bullish" if up else "bearish",
            detail=f"The faster EMA ({sym}{e12:,.2f}) is {'above' if up else 'below'} the slower EMA ({sym}{e26:,.2f}); "
                   f"EMAs weight recent prices more, so this shows recent momentum is {'stronger' if up else 'weaker'} than the longer view."))
    if ok("rsi14"):
        r = rsi.iloc[-1]
        d = "bearish" if r > 70 else "bullish" if r < 30 else "neutral"
        zone = ("falls in the commonly used overbought zone (above 70). This does not automatically mean the price will fall"
                if r > 70 else "falls in the commonly used oversold zone (below 30). This does not automatically mean the price will rise"
                if r < 30 else "is between 30 and 70, so neither an overbought nor an oversold condition is indicated")
        sig.append(Signal(name="RSI (14)", direction=d, detail=f"RSI is {r:.1f}, which {zone}."))
    if ok("macd"):
        ml, sl, h = m["macd"].iloc[-1], m["signal"].iloc[-1], m["hist"]
        up = ml > sl
        cross = ind.recent_cross(m["macd"], m["signal"])
        rising = h.iloc[-1] > h.iloc[-2] if len(h.dropna()) >= 2 else None
        extra = (f" The MACD line crossed {'above' if cross == 'bullish' else 'below'} the signal line within the last 5 sessions."
                 if cross else "")
        mom = "" if rising is None else f" The histogram is {'rising' if rising else 'falling'}, so momentum is {'strengthening' if rising else 'weakening'}."
        sig.append(Signal(name="MACD vs signal line", direction="bullish" if up else "bearish",
            detail=f"The MACD line ({ml:,.3f}) is {'above' if up else 'below'} the signal line ({sl:,.3f}), "
                   f"which may indicate {'positive' if up else 'negative'} momentum.{extra}{mom}"))
    if n >= 20 and df["volume"].notna().sum() >= 20 and df["volume"].tail(20).mean() > 0:
        ratio = float(df["volume"].iloc[-1] / df["volume"].tail(20).mean())
        sig.append(Signal(name="Volume vs 20-day average", direction="neutral",
            detail=f"The latest session's volume is {ratio:.1f}x its 20-day average. "
                   f"{'Higher' if ratio > 1.2 else 'Lower' if ratio < 0.8 else 'Similar'} trading activity than usual."))

    bull = sum(s.direction == "bullish" for s in sig); bear = sum(s.direction == "bearish" for s in sig)
    if len([s for s in sig if not s.name.startswith("Volume")]) < 3:
        trend = "insufficient_data"
        limits.append("Fewer than 3 indicators could be calculated, so no overall trend is stated. Select a longer period.")
    else:
        trend = "upward" if bull >= bear + 2 else "downward" if bear >= bull + 2 else "mixed"

    # ---- historical volatility (period stated explicitly) ----
    vol = ind.historical_volatility(close)
    rets = ind.log_returns(close)
    volatility = {"annualised": _f(vol), "daily_std": _f(rets.std(ddof=1)), "return_observations": int(len(rets)),
                  "from": close.index[0].date().isoformat(), "to": close.index[-1].date().isoformat(),
                  "latest_21d_annualised": _f(roll_vol.iloc[-1]),
                  "method": "sample standard deviation of daily log returns x sqrt(252)"}
    if len(rets) < 20:
        limits.append("Volatility is based on fewer than 20 daily returns and may be unreliable.")

    ret = price / float(close.iloc[0]) - 1
    latest = {"close": _f(price), **{f"sma{p}": _f(smas[p].iloc[-1]) for p in SMA_PERIODS},
              **{f"ema{p}": _f(emas[p].iloc[-1]) for p in EMA_PERIODS}, "rsi14": _f(rsi.iloc[-1]),
              "macd": _f(m["macd"].iloc[-1]), "macd_signal": _f(m["signal"].iloc[-1]), "macd_hist": _f(m["hist"].iloc[-1]),
              "period_return": _f(ret)}

    # Deterministic explanation: always produced from the calculated conditions; an LLM may rephrase it
    body = " ".join(s.detail for s in sig if not s.name.startswith("Volume"))
    fallback = (f"Between {volatility['from']} and {volatility['to']} the closing price moved {ret:+.1%}. {body} "
                f"Overall the indicators show a{'n' if trend in ('upward',) else ''} {trend.replace('_', ' ')} picture "
                f"({bull} bullish, {bear} bearish). Annualised historical volatility over this period is "
                f"{vol:.1%}. These indicators describe historical conditions and should not be treated as guaranteed predictions.")
    text, src = explain("technical", {"trend": trend, "conditions": [s.model_dump() for s in sig], "latest": latest,
                                      "volatility": volatility}, fallback)
    series = {"dates": [d.date().isoformat() for d in close.index], "close": _series(close),
              "sma5": _series(smas[5]), "sma20": _series(smas[20]), "sma50": _series(smas[50]),
              "ema12": _series(emas[12]), "ema26": _series(emas[26]), "rsi14": _series(rsi),
              "macd": _series(m["macd"]), "macd_signal": _series(m["signal"]), "macd_hist": _series(m["hist"]),
              "volatility21": _series(roll_vol), "volume": _series(df["volume"])}
    return TechnicalOutput(
        status="partial" if limits else "success", symbol=symbol, summary=text, explanation_source=src, trend=trend,
        period_used={"start": volatility["from"], "end": volatility["to"], "trading_days": n},
        parameters={"sma": list(SMA_PERIODS), "ema": list(EMA_PERIODS), "rsi": RSI_PERIOD, "macd": list(MACD_PARAMS),
                    "volatility": "21-day rolling and full-period, 252 trading days/year"},
        indicator_availability=avail, latest=latest, signals=sig, volatility=volatility, volatility_annualised=_f(vol),
        series=series, data_limitations=limits)
