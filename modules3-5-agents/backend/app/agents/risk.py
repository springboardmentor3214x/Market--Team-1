from datetime import date
import math
import pandas as pd
from . import indicators as ind
from .llm import explain
from .schemas import FundamentalOutput, NewsOutput, RiskOutput, TechnicalOutput


def run(ohlcv: pd.DataFrame, profile: dict | None = None, validation: dict | None = None,
        fundamental: FundamentalOutput | None = None, technical: TechnicalOutput | None = None,
        news: NewsOutput | None = None) -> RiskOutput:
    profile = profile or {}
    if len(ohlcv) < 30:
        return RiskOutput(status="failed", summary="Not enough price history for risk metrics.",
                          data_limitations=[f"Only {len(ohlcv)} valid trading days."])
    close = ohlcv["close"]
    vol = ind.historical_volatility(close)
    mdd = ind.max_drawdown(close)
    price = float(close.iloc[-1])

    fin, sector, conflicts, missing, unc = [], [], [], [], []
    if fundamental and fundamental.status != "failed":
        m = fundamental.metrics
        if m.get("debt_to_equity") is not None and m["debt_to_equity"] > 2:
            fin.append(f"High leverage: debt-to-equity {m['debt_to_equity']:.2f}.")
        if m.get("net_margin") is not None and m["net_margin"] < 0:
            fin.append("The company reported a net loss in the latest annual period.")
        if m.get("revenue_growth_yoy") is not None and m["revenue_growth_yoy"] < 0:
            fin.append(f"Revenue declined {abs(m['revenue_growth_yoy']):.1%} year over year.")
        if m.get("current_ratio") is not None and m["current_ratio"] < 1:
            fin.append(f"Current ratio {m['current_ratio']:.2f} is below 1 (short-term liabilities exceed current assets).")
        if m.get("free_cash_flow") is not None and m["free_cash_flow"] < 0:
            fin.append("Free cash flow is negative.")
        missing += [l for l in fundamental.data_limitations if "unavailable" in l.lower() or "could not" in l.lower()]
    else:
        missing.append("Fundamental analysis unavailable, so financial risks could not be assessed.")

    sec, ind_ = profile.get("sector"), profile.get("industry")
    beta = profile.get("beta")
    if sec:
        sector.append(f"Sector: {sec}" + (f" / {ind_}" if ind_ else "") + ".")
    if beta is not None:
        sector.append(f"Beta {beta:.2f}: the stock has historically moved {'more' if beta > 1 else 'less'} than its market benchmark.")
    sector.append("Sector-specific risks (regulation, commodity or demand cycles) need sector data that is not integrated yet.")

    # Conflicts between agents
    fv = fundamental.view if fundamental else None
    tr = technical.trend if technical else None
    nn = news.net_sentiment if news else None
    if tr == "upward" and fv == "weak":
        conflicts.append("Price trend is upward but fundamentals look weak: the rally may not be supported by financial performance.")
    if tr == "downward" and fv == "strong":
        conflicts.append("Price trend is downward but fundamentals look strong: the market may be pricing in risks not in the statements.")
    if tr == "upward" and nn == "negative":
        conflicts.append("Technical trend is upward but recent news sentiment is negative.")
    if tr == "downward" and nn == "positive":
        conflicts.append("Technical trend is downward but recent news sentiment is positive.")
    if news:
        conflicts += [c.summary for c in news.conflicting_reports]

    # Missing / outdated
    last = ohlcv.index.max().date()
    age = (date.today() - last).days
    if age > 5:
        missing.append(f"Latest price is from {last.isoformat()} ({age} days old).")
    if validation and validation.get("issues"):
        missing.append("Price data cleaning applied: " + "; ".join(validation["issues"]))
    if news is None or news.status == "failed":
        missing.append("No news analysis available.")
    elif news.data_limitations:
        missing += [l for l in news.data_limitations if "old" in l or "dates" in l]
    for name, out in (("fundamental", fundamental), ("technical", technical), ("news", news)):
        if out is None:
            unc.append(f"The {name} agent did not run; conclusions are based on fewer inputs.")
    unc.append("Risk metrics describe the past; volatility and drawdown can change sharply.")

    # Scenarios: purely statistical, reproducible from volatility (illustrative, not forecasts)
    sd_m = vol * math.sqrt(21 / 252)
    scenarios = [
        {"name": "Typical month (±1σ)", "low": round(price * (1 - sd_m), 2), "high": round(price * (1 + sd_m), 2),
         "note": "Range implied by historical volatility over ~21 trading days; ~68% of outcomes if returns were normal."},
        {"name": "Adverse month (-2σ)", "low": round(price * (1 - 2 * sd_m), 2), "high": None,
         "note": "A move this large happens less often but is not rare in real markets."},
        {"name": f"Repeat of worst drawdown ({mdd['max_drawdown']:.1%})", "low": round(price * (1 + mdd["max_drawdown"]), 2),
         "high": None, "note": "What the price would be if the worst historical decline in this period happened again."},
    ]
    level = "high" if vol > 0.40 or mdd["max_drawdown"] < -0.35 else "low" if vol < 0.18 and mdd["max_drawdown"] > -0.15 else "moderate"
    level = "high" if (level == "moderate" and len(fin) >= 2) else level
    fallback = (f"Annualised volatility is {vol:.1%} and the largest drawdown in the period was {mdd['max_drawdown']:.1%} "
                f"(peak {mdd['peak_date']}, trough {mdd['trough_date']}). Overall risk looks {level}. "
                f"{len(conflicts)} conflicting finding(s) and {len(missing)} data gap(s) were identified.")
    text, src = explain("risk", {"volatility": vol, "max_drawdown": mdd, "financial_risks": fin, "conflicts": conflicts,
                                 "missing": missing, "level": level}, fallback)
    return RiskOutput(status="partial" if missing else "success", summary=text, explanation_source=src,
                      volatility_annualised=round(vol, 4), max_drawdown=mdd, financial_risks=fin, sector_risks=sector,
                      conflicting_findings=conflicts, missing_or_outdated=missing, scenarios=scenarios,
                      uncertainty=unc, risk_level=level, data_limitations=missing)
