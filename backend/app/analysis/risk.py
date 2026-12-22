"""Module 6 - Risk Analysis Agent: reproducible risk metrics + cross-agent conflict detection.

All numbers are computed in Python. Interpretations use documented thresholds (heuristics, not rules of finance).
"""
import math
from datetime import date
from typing import Optional

import pandas as pd

from . import indicators as ind

VOL_LOW, VOL_HIGH = 0.20, 0.35          # annualised volatility bands
DD_MODERATE, DD_SEVERE = -0.10, -0.25   # max drawdown bands
OLD_STATEMENT_DAYS = 450                # ~15 months
OLD_NEWS_DAYS = 30
OLD_PRICE_DAYS = 7

FIN_LABELS = {
    "negative_earnings": "The company reports negative or zero earnings.",
    "declining_profitability": "Net income declined versus the prior period.",
    "revenue_decline": "Revenue declined versus the prior period.",
    "high_leverage": "Debt-to-equity is above 2.0.",
    "increasing_debt": "Total debt increased versus the prior period.",
    "rising_expenses": "Operating expenses grew faster than revenue.",
    "reduced_cash_flow": "Operating cash flow fell versus the prior period.",
}
SECTOR_CATEGORIES = ["changes in government regulation", "increased competition", "changes in customer demand",
                     "economic conditions affecting the industry", "technology changes affecting the business"]


def _level(value, low, high, reverse=False):
    if value is None:
        return "unknown"
    if reverse:  # drawdown: more negative is worse
        return "limited" if value > low else "moderate" if value > high else "severe"
    return "low" if value < low else "moderate" if value < high else "high"


def run_risk_analysis(df: pd.DataFrame, ticker: str, technical: Optional[dict] = None,
                      fundamental: Optional[dict] = None, news: Optional[dict] = None,
                      today: Optional[date] = None) -> dict:
    if df is None or len(df) < 2:
        raise ValueError("Not enough price data for risk analysis.")
    today = today or date.today()
    close = df["Close"].astype(float).reset_index(drop=True)
    dates = pd.to_datetime(df["Date"]).reset_index(drop=True)
    vol = ind.annualised_volatility(close)
    dd = ind.max_drawdown(close, dates)
    last_close = float(close.iloc[-1])
    vol_level = _level(vol, VOL_LOW, VOL_HIGH)
    dd_level = _level(dd["max_drawdown"], DD_MODERATE, DD_SEVERE, reverse=True)

    metrics = {"annualised_volatility": vol, "daily_return_std": None if vol is None else vol / math.sqrt(252),
               "max_drawdown": dd["max_drawdown"], "drawdown_peak_date": dd.get("peak_date"),
               "drawdown_trough_date": dd.get("trough_date"), "period_days": int(len(close))}
    volatility_assessment = (
        "Volatility could not be calculated." if vol is None else
        f"Annualised historical volatility is {vol * 100:.1f}% over {len(close)} trading days, which is {vol_level} "
        f"(bands used: below {VOL_LOW:.0%} low, above {VOL_HIGH:.0%} high).")
    drawdown_assessment = (
        f"The largest peak-to-trough fall was {dd['max_drawdown'] * 100:.1f}% (peak {dd.get('peak_date')}, trough "
        f"{dd.get('trough_date')}), a {dd_level} historical downside (bands: milder than {DD_MODERATE:.0%} limited, "
        f"worse than {DD_SEVERE:.0%} severe).")

    known, uncertain, missing, limitations, conflicts, data_quality = [], [], [], [], [], []
    known += [volatility_assessment, drawdown_assessment]

    # ---- which agents were available
    for name, res in (("technical", technical), ("fundamental", fundamental), ("news", news)):
        if res is None:
            missing.append(f"The {name} analysis is unavailable, so the risks it would cover are not assessed.")

    # ---- financial risks (only from evidence; unconfirmable ones are listed as unconfirmed)
    flags = [f["flag"] for f in (fundamental or {}).get("flags", [])]
    financial_risks = [FIN_LABELS[f] for f in flags if f in FIN_LABELS]
    if fundamental:
        m = fundamental.get("metrics", {})
        if m.get("operating_cash_flow_change") is None:
            uncertain.append("Cash-flow risk cannot be confirmed: operating cash flow data is incomplete.")
        if m.get("operating_expense_growth_yoy") is None:
            uncertain.append("Expense risk cannot be confirmed: operating expense data is incomplete.")
        if m.get("debt_growth_yoy") is None:
            uncertain.append("Debt trend cannot be confirmed: multi-period debt data is unavailable.")
        if fundamental.get("data_issues"):
            data_quality.append("Financial data gaps: " + "; ".join(fundamental["data_issues"][:4]))
        latest = fundamental.get("latest_period")
        if latest:
            try:
                age = (today - date.fromisoformat(latest[:10])).days
                if age > OLD_STATEMENT_DAYS:
                    data_quality.append(f"Latest financial statement is for {latest} ({age} days old); the financial "
                                        "assessment is based on older information.")
            except ValueError:
                data_quality.append(f"Latest financial period '{latest}' could not be read as a date.")
        else:
            data_quality.append("No financial statement period available; the age of the financial data is unknown.")
        known.append("Financial risk flags found: " + (", ".join(f.replace("_", " ") for f in flags) or "none"))

    # ---- sector risks: categories to consider + evidence from news only
    sector = (fundamental or {}).get("sector")
    sector_risks = []
    if news and "regulatory" in (news.get("events") or []):
        titles = [a["title"] for a in news.get("articles", []) if "regulatory" in a.get("events", [])][:2]
        sector_risks.append("Regulatory developments appear in recent news (evidence: " + "; ".join(titles) + ").")
    sector_risks.append(
        f"{'Sector: ' + sector + '. ' if sector else 'Sector unknown. '}Possible sector risks to review: "
        + ", ".join(SECTOR_CATEGORIES) + ". These are categories to check, not confirmed risks: the collected data "
        "does not contain industry evidence.")
    uncertain.append("Sector-related risks cannot be confirmed from the collected data.")

    # ---- conflicts across agents
    tech_trend = technical.get("trend") if technical else None
    weak = [f for f in flags if f in ("declining_profitability", "revenue_decline", "negative_earnings", "reduced_cash_flow")]
    if tech_trend == "upward" and weak:
        conflicts.append("Technical trend is upward, but fundamentals show weakness (" + ", ".join(w.replace("_", " ") for w in weak) + ").")
    if tech_trend == "downward" and fundamental and not weak and (fundamental.get("metrics") or {}).get("net_income_growth_yoy") is not None:
        conflicts.append("Technical trend is downward, but reported fundamentals show no profitability decline.")
    tone = news.get("overall_sentiment") if news else None
    if tone == "negative" and tech_trend == "upward":
        conflicts.append("Recent news tone is negative while the price trend is upward.")
    if tone == "positive" and tech_trend == "downward":
        conflicts.append("Recent news tone is positive while the price trend is downward.")
    if tone == "positive" and weak:
        conflicts.append("Recent news tone is positive while fundamentals show weakness (" + ", ".join(w.replace("_", " ") for w in weak) + ").")
    if news and news.get("conflicts"):
        conflicts.extend(news["conflicts"])

    # ---- missing / outdated / unverifiable information
    age = (today - dates.iloc[-1].date()).days
    if age > OLD_PRICE_DAYS:
        data_quality.append(f"Latest price data is {age} days old (last date {dates.iloc[-1].date()}).")
    if len(close) < 60:
        limitations.append(f"Only {len(close)} trading days analysed; volatility and drawdown may not represent longer-term behaviour.")
    if news:
        if news.get("status") == "unavailable":
            missing.append("No news data was available.")
        arts = news.get("articles", [])
        if news.get("stale_count"):
            data_quality.append(f"{news['stale_count']} news article(s) are older than {OLD_NEWS_DAYS} days.")
        if any(not a.get("url") for a in arts):
            data_quality.append("Some news items have no source link.")
        if any(not a.get("published_at") for a in arts):
            data_quality.append("Some news items have no publication date.")
        for u in news.get("uncertain_items", [])[:3]:
            uncertain.append(u + " (cannot be independently verified).")

    # ---- scenarios (hypothetical, built from the evidence above)
    good = [f for f in ("revenue_decline", "declining_profitability", "increasing_debt") if f not in flags]
    scenarios = [
        "Positive scenario (hypothetical): revenue and profit hold up, debt stays contained"
        + (f" (currently no sign of: {', '.join(g.replace('_', ' ') for g in good)})" if good else "")
        + f", and price swings stay near the historical {vol_level} volatility.",
        "Negative scenario (hypothetical): "
        + ("the existing weaknesses (" + ", ".join(f.replace("_", " ") for f in flags if f in FIN_LABELS) + ") persist"
           if financial_risks else "profitability or revenue weakens, or debt rises")
        + f", and a fall like the historical maximum drawdown ({dd['max_drawdown'] * 100:.1f}%) repeats, taking the "
        f"price from {last_close:.2f} to about {last_close * (1 + dd['max_drawdown']):.2f}.",
        "Uncertain scenario (hypothetical): "
        + ("signals disagree (" + conflicts[0] + ")" if conflicts else "evidence is incomplete, so the direction of risks stays unclear")
        + "; external market conditions could change this either way.",
    ]
    if vol is not None:
        monthly = vol * math.sqrt(21 / 252)
        scenarios.append(f"Illustrative arithmetic, not a forecast: at {vol * 100:.1f}% annual volatility a one-standard-deviation "
                         f"monthly move is about ±{monthly * 100:.1f}% ({last_close * (1 - monthly):.2f} to {last_close * (1 + monthly):.2f}).")

    limitations += ["Historical price data cannot guarantee future performance.",
                    "News sentiment may not fully represent the market's reaction.",
                    "Scenarios are hypothetical illustrations from past data, not predictions.",
                    "External market conditions may change unexpectedly."]
    if conflicts:
        limitations.append("Different agents produced different signals; they are reported, not reconciled.")

    # ---- overall risk level (transparent point score)
    points = {"low": 0, "moderate": 1, "high": 2, "unknown": 0}[vol_level] + {"limited": 0, "moderate": 1, "severe": 2, "unknown": 0}[dd_level]
    points += min(len(financial_risks), 3) + min(len(conflicts), 2) + (1 if data_quality or missing else 0)
    overall = "low" if points <= 2 else "moderate" if points <= 5 else "high"
    explanation = (f"Overall historical risk level: {overall} (score {points}: volatility {vol_level}, drawdown {dd_level}, "
                   f"{len(financial_risks)} financial risk flag(s), {len(conflicts)} conflicting finding(s), "
                   f"{len(data_quality) + len(missing)} data concern(s)). This describes risk indicators in past data, not a "
                   "prediction or investment recommendation.")

    return {"ticker": ticker, "metrics": metrics, "volatility_assessment": volatility_assessment,
            "drawdown_assessment": drawdown_assessment, "overall_risk_level": overall, "risk_score": points,
            "financial_risks": financial_risks, "sector_risks": sector_risks, "conflicts": conflicts,
            "data_quality": data_quality, "missing_information": missing, "scenarios": scenarios,
            "known": known, "uncertain": uncertain, "limitations": limitations, "explanation": explanation}
