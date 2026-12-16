"""Risk Analysis Agent (Module 6). Rules, thresholds and scoring are documented in docs/RISK_AGENT.md.

All numbers come from Python (pandas/NumPy). The LLM, when configured, only rewrites the final summary.
Nothing is estimated for missing data: gaps are reported as gaps.
"""
import math
from datetime import date, datetime
import pandas as pd
from . import indicators as ind
from .llm import explain
from .schemas import (ConflictFinding, FundamentalOutput, GapItem, NewsOutput, RiskItem, RiskOutput, Scenario,
                      TechnicalOutput)

VOL_LOW, VOL_HIGH = 0.20, 0.35            # annualised volatility bands (rules of thumb, stated in the output)
DD_SIGNIFICANT, DD_SEVERE = -0.15, -0.30  # max drawdown bands
EXPECTED_DAYS = {"1mo": 21, "3mo": 63, "6mo": 126, "1y": 252, "2y": 504, "5y": 1260}
STALE_PRICE_DAYS, OLD_STATEMENT_DAYS = 5, 456   # 456 days = about 15 months
SEV = {"high": 0, "medium": 1, "low": 2, "unrated": 3}

# General themes per sector. They are NOT evidence about the company and are labelled that way.
GENERIC = [("regulation", "Regulatory change", "Changes in laws or government policy can raise costs or restrict how the business operates."),
           ("competition", "Competition", "Competitors can take customers or force lower prices."),
           ("demand", "Customer demand", "A fall in customer demand would reduce sales."),
           ("economy", "Economic conditions", "Slower growth, inflation or higher interest rates can hurt most industries."),
           ("technology", "Technology change", "New technology can make existing products or methods less competitive.")]
SECTORS = {
    "Technology": [("technology", "Rapid technology change (for example AI)", "New tools can change what customers buy and how much they pay for services."),
                   ("demand", "Client technology spending", "Customers often cut technology budgets when the economy slows."),
                   ("regulation", "Data, privacy and trade rules", "Rules on data, visas or cross-border services can raise costs."),
                   ("competition", "Competition and pricing pressure", "Many firms compete for the same contracts.")],
    "Financial Services": [("regulation", "Banking and capital rules", "Regulators can change capital, lending or fee rules."),
                           ("economy", "Interest rates and credit quality", "Rate changes and loan defaults affect profits."),
                           ("competition", "Competition from new lenders and fintech", "New players can pressure margins."),
                           ("technology", "Digital disruption", "Digital platforms can change customer behaviour.")],
    "Energy": [("economy", "Commodity price swings", "Oil and gas prices move with global supply and demand."),
               ("regulation", "Environmental and tax policy", "Climate rules or taxes can change profitability."),
               ("technology", "Shift to cleaner energy", "A move away from fossil fuels can reduce long-term demand.")],
    "Healthcare": [("regulation", "Drug approval and pricing rules", "Approvals, recalls or price controls affect revenue."),
                   ("competition", "Generic and rival products", "Patent expiry or rival products can cut sales."),
                   ("technology", "Research uncertainty", "Research projects can fail after heavy spending.")],
    "Consumer Cyclical": [("demand", "Spending on non-essentials", "People cut such spending first when budgets are tight."),
                          ("economy", "Inflation and interest rates", "They affect both costs and what customers can afford."),
                          ("competition", "Brand and price competition", "Rivals and online sellers can pressure margins.")],
    "Consumer Defensive": [("demand", "Shift to cheaper brands", "Customers may trade down when prices rise."),
                           ("economy", "Input cost inflation", "Higher raw material or transport costs can squeeze margins."),
                           ("competition", "Private labels and new entrants", "They can take shelf space and market share.")],
    "Industrials": [("economy", "Economic cycle", "Orders for equipment and projects follow the business cycle."),
                    ("demand", "Project delays and order cancellations", "Large customers can postpone spending."),
                    ("regulation", "Safety and environmental rules", "New rules can raise compliance costs.")],
    "Basic Materials": [("economy", "Commodity price swings", "Prices of metals, chemicals or minerals move with global demand."),
                        ("regulation", "Environmental rules and permits", "Stricter rules can delay or raise the cost of production."),
                        ("demand", "Demand from construction and manufacturing", "Weak construction or factory activity lowers demand.")],
    "Utilities": [("regulation", "Tariff and licence decisions", "Regulators often set the prices a utility may charge."),
                  ("economy", "Interest rates and borrowing costs", "Utilities usually carry heavy debt."),
                  ("technology", "Shift to renewable power", "It can require large investment or strand older assets.")],
    "Real Estate": [("economy", "Interest rates", "Higher rates raise borrowing costs and reduce property demand."),
                    ("demand", "Occupancy and property demand", "Weak demand lowers rents and sale prices."),
                    ("regulation", "Property and zoning rules", "Rule changes can delay projects.")],
    "Communication Services": [("regulation", "Licence, spectrum and content rules", "Regulators can change fees or restrict services."),
                               ("competition", "Price competition and new platforms", "Rivals can reduce prices or change how people consume media."),
                               ("technology", "Technology shifts", "New networks and platforms need heavy investment.")],
}


def _g(new, old):
    return None if new is None or old in (None, 0) else (new - old) / abs(old)


def _p(x):
    return "n/a" if x is None else f"{x:.1%}"


def _ok(out) -> bool:
    return out is not None and getattr(out, "status", "failed") != "failed"


# ---------------------------------------------------------------- price-based risk
def volatility_block(close: pd.Series) -> dict:
    r = ind.daily_returns(close)
    if len(r) < 2:
        return {}
    daily = float(r.std(ddof=1))
    ann = daily * math.sqrt(252)
    level = "low" if ann < VOL_LOW else "high" if ann > VOL_HIGH else "moderate"
    latest21 = float(r.tail(21).std(ddof=1) * math.sqrt(252)) if len(r) >= 21 else None
    return {
        "daily_std": round(daily, 6), "annualised": round(ann, 4), "level": level, "return_observations": int(len(r)),
        "from": close.index[0].date().isoformat(), "to": close.index[-1].date().isoformat(),
        "latest_21d_annualised": None if latest21 is None else round(latest21, 4),
        "best_day": {"date": r.idxmax().date().isoformat(), "return": round(float(r.max()), 4)},
        "worst_day": {"date": r.idxmin().date().isoformat(), "return": round(float(r.min()), 4)},
        "method": "sample standard deviation of simple daily returns x sqrt(252)",
        "bands": f"low below {VOL_LOW:.0%}, moderate {VOL_LOW:.0%}-{VOL_HIGH:.0%}, high above {VOL_HIGH:.0%} (general rules of thumb)",
        "interpretation": (f"Daily returns varied by about {daily:.2%} (standard deviation), or {ann:.1%} a year. That is "
                           f"{level} historical volatility, meaning prices {'moved a lot' if level == 'high' else 'moved moderately' if level == 'moderate' else 'were relatively steady'} "
                           f"between {close.index[0].date()} and {close.index[-1].date()}. The largest one-day fall was {r.min():.1%}."),
    }


def drawdown_block(close: pd.Series) -> dict:
    d = ind.max_drawdown(close)
    pk, tr = pd.Timestamp(d["peak_date"]), pd.Timestamp(d["trough_date"])
    pct = d["max_drawdown"] * 100
    level = "severe" if d["max_drawdown"] < DD_SEVERE else "significant" if d["max_drawdown"] < DD_SIGNIFICANT else "mild"
    d.update({
        "max_drawdown_pct": round(pct, 2), "level": level, "trading_days_peak_to_trough": int(len(close.loc[pk:tr]) - 1),
        "formula": "((trough - previous peak) / previous peak) x 100",
        "interpretation": (f"The price fell {abs(pct):.1f}% from its peak of {d['peak_price']:,.2f} on {d['peak_date']} to a low of "
                           f"{d['trough_price']:,.2f} on {d['trough_date']} ({level} historical downside). "
                           + ("It later regained the peak level within the period." if d["recovered"]
                              else "It had not regained that peak by the end of the period.")
                           + f" The current price is {abs(d['current_drawdown']) * 100:.1f}% below the highest close in the period."),
    })
    return d


# ---------------------------------------------------------------- financial risks
def financial_risks(fund: FundamentalOutput | None) -> tuple[list[RiskItem], list[str]]:
    if not _ok(fund):
        return [], ["Financial risks could not be assessed because the fundamental analysis is unavailable."]
    h, m = fund.history, fund.metrics
    cur, prev = (h[0] if h else {}), (h[1] if len(h) > 1 else {})
    items, unconf = [], []

    def add(cat, title, sev, ev, why):
        items.append(RiskItem(category=cat, title=title, severity=sev, evidence_level="data", evidence=ev, explanation=why))

    d0, d1 = cur.get("total_debt"), prev.get("total_debt")
    g = _g(d0, d1)
    if g is None:
        unconf.append("Debt trend could not be checked: total debt for two periods is not available.")
    elif g > 0.10:
        add("debt", "Debt is increasing", "high" if g > 0.5 else "medium",
            [f"Total debt rose {g:.1%}, from {d1:,.0f} ({prev['period']}) to {d0:,.0f} ({cur['period']})."],
            "More borrowing raises interest costs and makes the company more exposed if profits fall.")
    de = m.get("debt_to_equity")
    if de is None:
        unconf.append("Leverage could not be checked: debt-to-equity could not be calculated.")
    elif de > 1:
        add("debt", "High debt compared with shareholder funds", "high" if de > 2 else "medium",
            [f"Debt-to-equity is {de:.2f}."], "A high ratio means the business relies heavily on borrowed money.")
    rg = m.get("revenue_growth_yoy")
    if rg is None:
        unconf.append("Revenue trend could not be checked: two periods of revenue are not available.")
    elif rg < 0:
        add("revenue", "Revenue is declining", "high" if rg < -0.10 else "medium",
            [f"Revenue changed {rg:.1%} year over year."], "Falling sales usually put pressure on profit and cash flow.")
    ni, ng = m.get("net_income"), m.get("net_income_growth_yoy")
    if ni is None:
        unconf.append("Profitability could not be checked: net income is not available.")
    else:
        if ni < 0:
            add("profitability", "The company made a net loss", "high", [f"Net income is {ni:,.0f}."],
                "Sustained losses use up cash or force borrowing.")
        elif ng is not None and ng < -0.10:
            add("profitability", "Profit is declining", "medium", [f"Net income changed {ng:.1%} year over year."],
                "Lower profit leaves less room to repay debt, invest or pay dividends.")
        nm0, nm1 = cur.get("net_margin"), prev.get("net_margin")
        if nm0 is not None and nm1 is not None and nm0 - nm1 < -0.02:
            add("profitability", "Profit margin is narrowing", "medium",
                [f"Net margin fell from {nm1:.1%} ({prev['period']}) to {nm0:.1%} ({cur['period']})."],
                "The company keeps less profit from each unit of sales.")
    o0, o1, f0 = cur.get("operating_cash_flow"), prev.get("operating_cash_flow"), cur.get("free_cash_flow")
    if o0 is None:
        unconf.append("Cash flow could not be checked: operating cash flow is not available.")
    else:
        og = _g(o0, o1)
        if o0 < 0:
            add("cash flow", "Operating cash flow is negative", "high", [f"Operating cash flow is {o0:,.0f}."],
                "The core business is using more cash than it brings in.")
        elif og is not None and og < -0.20:
            add("cash flow", "Operating cash flow is falling", "medium", [f"Operating cash flow changed {og:.1%} year over year."],
                "Less cash generated means less flexibility to fund growth or repay debt.")
        if f0 is not None and f0 < 0:
            add("cash flow", "Free cash flow is negative", "medium", [f"Free cash flow is {f0:,.0f}."],
                "After investment, the company spent more cash than it generated.")
    cr = m.get("current_ratio")
    if cr is None:
        unconf.append("Short-term stability could not be checked: current ratio is not available.")
    elif cr < 1:
        add("stability", "Short-term liabilities exceed short-term assets", "medium", [f"Current ratio is {cr:.2f}."],
            "The company may find it harder to pay bills due within a year.")
    x0, x1 = cur.get("operating_expense"), prev.get("operating_expense")
    xg = _g(x0, x1)
    if xg is None or rg is None:
        unconf.append("Operating expense trend could not be checked: expense data for two periods is not available.")
    elif xg > 0 and xg > rg + 0.05:
        add("costs", "Operating expenses are growing faster than revenue", "medium",
            [f"Operating expenses changed {xg:.1%} while revenue changed {rg:.1%}."], "Costs rising faster than sales squeeze profit.")
    return sorted(items, key=lambda i: SEV[i.severity]), unconf


# ---------------------------------------------------------------- sector risks
def sector_risks(profile: dict, news: NewsOutput | None) -> tuple[list[RiskItem], list[str]]:
    items, unconf = [], []
    beta, sector = profile.get("beta"), profile.get("sector")
    if beta is not None:
        items.append(RiskItem(category="market", title="Sensitivity to overall market moves", severity="medium" if beta > 1.2 else "low",
            evidence_level="data", evidence=[f"Beta is {beta:.2f}."],
            explanation=f"A beta {'above' if beta > 1 else 'below'} 1 means the stock has historically moved {'more' if beta > 1 else 'less'} than its market index."))
    if _ok(news):
        reg = [i for i in news.items if "regulatory" in i.events and i.sentiment == "negative"]
        if reg:
            items.append(RiskItem(category="regulation", title="Negative regulatory or legal news reported", severity="medium",
                evidence_level="reported", evidence=[i.title for i in reg[:3]], sources=[i.url for i in reg[:3]],
                explanation="News reports mention a regulatory or legal development. This comes from news coverage and should be checked at the source."))
    if sector:
        for cat, title, why in SECTORS.get(sector, GENERIC):
            items.append(RiskItem(category=cat, title=title, severity="unrated", evidence_level="general",
                evidence=[f"Sector: {sector}"], explanation=why + " This is a general consideration for the sector, not evidence about this company."))
    else:
        unconf.append("Sector-specific risks could not be listed because the company's sector is unknown.")
    unconf.append("Sector developments (new regulations, competition, demand, economy, technology) are not confirmed: "
                  "no sector or industry data source is integrated, so only company news is checked.")
    return items, unconf


# ---------------------------------------------------------------- conflicts
def find_conflicts(fund, tech, news) -> list[ConflictFinding]:
    fv = fund.view if _ok(fund) and fund.view in ("strong", "weak") else None
    tr = tech.trend if _ok(tech) and tech.trend in ("upward", "downward") else None
    nn = news.net_sentiment if _ok(news) and news.net_sentiment in ("positive", "negative") else None
    out = []

    def add(agents, finding, why):
        out.append(ConflictFinding(agents=agents, finding=finding, why_it_matters=why))
    if tr == "upward" and fv == "weak":
        add(["technical", "fundamental"], "The price trend is upward, but the company's financial position looks weak.",
            "A rising price that the financial results do not support can reverse if investors focus on the weak numbers.")
    if tr == "downward" and fv == "strong":
        add(["technical", "fundamental"], "The price trend is downward, but the company's financial position looks strong.",
            "The market may be reacting to something the annual statements do not yet show, or may be undervaluing the company.")
    if tr == "upward" and nn == "negative":
        add(["technical", "news"], "The price trend is upward, but recent news is mostly negative.",
            "The price may not yet reflect the negative developments.")
    if tr == "downward" and nn == "positive":
        add(["technical", "news"], "The price trend is downward, but recent news is mostly positive.",
            "Positive headlines may not be changing how the market sees the company.")
    if fv == "strong" and nn == "negative":
        add(["fundamental", "news"], "Financial results look strong, but recent news is mostly negative.",
            "The news may describe a new development that is not yet visible in the annual figures.")
    if fv == "weak" and nn == "positive":
        add(["fundamental", "news"], "Financial results look weak, but recent news is mostly positive.",
            "Positive headlines may not fix the underlying financial weaknesses.")
    if _ok(news):
        for c in news.conflicting_reports:
            out.append(ConflictFinding(agents=["news"], finding=c.summary, sources=c.sources,
                       why_it_matters="Sources disagree, so the facts of this event are not settled."))
    return out


# ---------------------------------------------------------------- missing / outdated
def find_gaps(today, close, profile, validation, period, fund, tech, news) -> list[GapItem]:
    gaps = []

    def add(area, issue, impact):
        gaps.append(GapItem(area=area, issue=issue, impact=impact))
    last = close.index.max().date()
    age = (today - last).days
    if age > STALE_PRICE_DAYS:
        add("Price data", f"The latest price is from {last} ({age} days old).", "Recent price moves are not reflected.")
    exp = EXPECTED_DAYS.get(period or "")
    if exp and len(close) < 0.85 * exp:
        add("Price data", f"Only {len(close)} trading days were available; about {exp} are expected for {period}.",
            "Volatility and drawdown may not represent the full period.")
    if validation and validation.get("issues"):
        add("Price data", "Data cleaning changed the dataset: " + "; ".join(validation["issues"]) + ".",
            "Removed or flagged days are not part of the calculations.")
    if not _ok(fund):
        add("Fundamental analysis", "Fundamental analysis is unavailable.", "Financial risks cannot be assessed.")
    else:
        for l in fund.data_limitations:
            if any(k in l.lower() for k in ("unavailable", "could not", "not meaningful")):
                add("Financial data", l, "The related ratios or checks are not available.")
        if fund.history:
            try:
                end = date.fromisoformat(fund.history[0]["period"])
                if (today - end).days > OLD_STATEMENT_DAYS:
                    add("Financial data", f"The latest annual statements are for the year ending {end} ({(today - end).days // 30} months ago).",
                        "The financial assessment is based on older information.")
            except ValueError:
                add("Financial data", "The date of the latest financial statement is unclear.", "Its age cannot be checked.")
    if not _ok(tech):
        add("Technical analysis", "Technical analysis is unavailable.", "Trend and momentum cannot be compared with other findings.")
    else:
        for l in tech.data_limitations:
            if "not calculated" in l:
                add("Technical analysis", l, "That indicator is not part of the trend reading.")
    if not _ok(news):
        add("News", "No relevant recent news or announcements were available.", "Recent events that may change the risk picture could be missing.")
    else:
        for l in news.data_limitations:
            if "days old" in l or "dates were missing" in l:
                add("News", l, "News may be outdated or cannot be placed in time.")
        undated = sum(1 for i in news.items if not i.published_at)
        if undated:
            add("News", f"{undated} item(s) have no publication date.", "They cannot be checked for recency.")
        if news.uncertain_information:
            add("News", f"{len(news.uncertain_information)} item(s) use uncertain wording (for example reportedly, expected to).",
                "They cannot be independently verified here.")
        if not news.official_announcements.get("count"):
            add("News", "No official company announcements were available.", "News reports could not be checked against official sources.")
        unver = [e["event"] for e in news.important_events if e["confirmation"].startswith("news reports only")]
        if unver:
            add("News", f"Events reported only in the news, without an official source: {', '.join(unver)}.", "These could not be verified.")
    return gaps


def agent_reliability(fund, tech, news) -> dict:
    out = {}
    for name, a in (("fundamental", fund), ("technical", tech), ("news", news)):
        if not _ok(a):
            out[name] = {"level": "unavailable", "notes": ["The agent did not run or failed, so its findings cannot be used."]}
            continue
        lim = a.data_limitations
        weak = ((name == "fundamental" and a.view == "insufficient_data") or (name == "technical" and a.trend == "insufficient_data")
                or (name == "news" and len(a.items) < 3))
        level = "low" if weak or len(lim) >= 5 else "high" if a.status == "success" and not lim else "medium"
        notes = list(lim[:3]) + (["Too little data for a firm conclusion."] if weak else [])
        out[name] = {"level": level, "notes": notes or ["No data limitations reported."]}
    return out


# ---------------------------------------------------------------- scenarios
def build_scenarios(fund, tech, news, fin, conflicts, gaps, dd) -> list[Scenario]:
    pos, neg = [], []
    if _ok(fund):
        m = fund.metrics
        for key, label, good in (("revenue_growth_yoy", "Revenue growth", lambda v: v > 0), ("net_margin", "Net margin", lambda v: v > 0.10),
                                 ("debt_to_equity", "Debt-to-equity", lambda v: v < 1), ("roe", "Return on equity", lambda v: v > 0.15)):
            v = m.get(key)
            if v is not None:
                txt = f"{label} is {v:.2f}" if key == "debt_to_equity" else f"{label} is {v:.1%}"
                (pos if good(v) else neg).append(txt)
    if _ok(tech) and tech.trend in ("upward", "downward"):
        (pos if tech.trend == "upward" else neg).append(f"The technical trend is {tech.trend}")
    if _ok(news) and news.net_sentiment in ("positive", "negative"):
        (pos if news.net_sentiment == "positive" else neg).append(f"Recent news is mostly {news.net_sentiment}")
    neg += [f.title + ": " + f.evidence[0] for f in fin if f.severity in ("high", "medium") and f.evidence][:3]
    if dd:
        neg.append(f"The price already fell {abs(dd['max_drawdown_pct']):.1f}% from a peak during this period")
    scen = [
        Scenario(name="Positive scenario", type="positive",
                 description="The company keeps or improves its revenue, holds profitability and reduces debt, and conditions in its industry stay supportive.",
                 supporting_evidence=pos or ["No positive evidence could be calculated from the available data."],
                 drivers=["Revenue keeps growing", "Profit margins hold or improve", "Debt falls relative to equity", "Industry conditions stay stable"],
                 would_weaken=neg[:3] or ["Nothing specific identified in the available data."]),
        Scenario(name="Negative scenario", type="negative",
                 description="Revenue declines, debt rises and industry developments turn unfavourable, putting pressure on profit and the share price.",
                 supporting_evidence=neg or ["No negative evidence could be calculated from the available data."],
                 drivers=["Falling sales", "Rising borrowing or costs", "Adverse regulation, competition or demand", "A weaker economy"],
                 would_weaken=pos[:3] or ["Nothing specific identified in the available data."]),
    ]
    if conflicts:
        desc = "The agents disagree, so the direction is unclear: " + " ".join(c.finding for c in conflicts[:3])
        ev = [c.finding for c in conflicts[:3]]
    else:
        desc = "The evidence available is limited, so the outcome is uncertain: " + "; ".join(g.issue for g in gaps[:3]) if gaps \
            else "No major disagreements or data gaps were found, but outside conditions can still change unexpectedly."
        ev = [g.issue for g in gaps[:3]] or ["Agents broadly agree, which does not remove market risk."]
    scen.append(Scenario(name="Uncertain scenario", type="uncertain", description=desc, supporting_evidence=ev,
                         drivers=["Which signal the market follows (price trend, financials or news)", "New information that resolves the gaps"],
                         would_weaken=["Clearer evidence pointing in one direction"]))
    return scen


def price_ranges(price: float, ann_vol: float, dd: float) -> list[dict]:
    sd = ann_vol * math.sqrt(21 / 252)
    return [{"name": "Typical month (±1 standard deviation)", "low": round(price * (1 - sd), 2), "high": round(price * (1 + sd), 2),
             "note": "Range implied by historical volatility over about 21 trading days. Illustrative, not a forecast."},
            {"name": "Adverse month (-2 standard deviations)", "low": round(price * (1 - 2 * sd), 2), "high": None,
             "note": "A larger fall is possible; real markets have sharper moves than a normal curve suggests."},
            {"name": f"Repeat of the worst past fall ({dd:.1%})", "low": round(price * (1 + dd), 2), "high": None,
             "note": "The price if the largest decline in this period happened again."}]


# ---------------------------------------------------------------- main
def run(ohlcv: pd.DataFrame, profile: dict | None = None, validation: dict | None = None,
        fundamental: FundamentalOutput | None = None, technical: TechnicalOutput | None = None,
        news: NewsOutput | None = None, period: str | None = None, symbol: str | None = None,
        today: date | None = None) -> RiskOutput:
    profile, today = profile or {}, today or date.today()
    if len(ohlcv) < 30:
        return RiskOutput(status="failed", symbol=symbol, summary="Not enough price history for risk metrics.",
                          data_limitations=[f"Only {len(ohlcv)} valid trading days; at least 30 are needed."])
    close = ohlcv["close"]
    vol, dd = volatility_block(close), drawdown_block(close)
    fin, fin_unconf = financial_risks(fundamental)
    sec, sec_unconf = sector_risks(profile, news)
    conflicts = find_conflicts(fundamental, technical, news)
    gaps = find_gaps(today, close, profile, validation, period, fundamental, technical, news)
    rel = agent_reliability(fundamental, technical, news)
    scen = build_scenarios(fundamental, technical, news, fin, conflicts, gaps, dd)
    ranges = price_ranges(float(close.iloc[-1]), vol["annualised"], dd["max_drawdown"])

    # Transparent score: every point is listed in score_breakdown
    parts = [("Volatility", {"low": 0, "moderate": 1, "high": 2}[vol["level"]], f"{vol['annualised']:.1%} annualised ({vol['level']})"),
             ("Maximum drawdown", {"mild": 0, "significant": 1, "severe": 2}[dd["level"]], f"{dd['max_drawdown_pct']:.1f}% ({dd['level']})")]
    fs = min(4, sum(2 if f.severity == "high" else 1 for f in fin if f.severity in ("high", "medium")))
    parts.append(("Financial risks", fs, f"{sum(f.severity == 'high' for f in fin)} high and {sum(f.severity == 'medium' for f in fin)} medium"))
    parts.append(("Conflicting findings", min(2, len(conflicts)), f"{len(conflicts)} found"))
    big = sum(1 for g in gaps if g.area in ("Fundamental analysis", "Price data", "News"))
    parts.append(("Major data gaps", min(2, big), f"{big} found"))
    score = sum(p[1] for p in parts)
    level = "low" if score <= 2 else "moderate" if score <= 5 else "high"
    breakdown = [{"factor": a, "points": b, "detail": c} for a, b, c in parts] + [{"factor": "Total", "points": score,
                 "detail": "0-2 low, 3-5 moderate, 6 or more high"}]

    unc = ["Past prices cannot guarantee future performance.", "News sentiment may not reflect how the market actually reacted.",
           "External conditions (economy, policy, global events) can change unexpectedly."] + fin_unconf + sec_unconf
    if conflicts:
        unc.append("The agents disagree with each other; the disagreement is reported, not resolved.")
    elif all(_ok(a) for a in (fundamental, technical, news)):
        unc.append("The agents broadly agree, but agreement does not remove risk.")
    for name, a in (("fundamental", fundamental), ("technical", technical), ("news", news)):
        if not _ok(a):
            unc.append(f"The {name} agent produced no usable result, so conclusions rest on fewer inputs.")

    hi = [f.title for f in fin if f.severity == "high"]
    fallback = (f"Overall historical risk looks {level} (score {score}). {vol['interpretation']} {dd['interpretation']} "
                + (f"Main financial concerns: {', '.join(hi)}. " if hi else ("No high-severity financial risks were found in the available data. " if _ok(fundamental) else "Financial risks could not be assessed. "))
                + (f"{len(conflicts)} conflicting finding(s) were identified. " if conflicts else "")
                + f"{len(gaps)} data gap(s) or outdated item(s) limit confidence. This is a description of risk, not a prediction.")
    text, src = explain("risk", {"level": level, "score": breakdown, "volatility": vol, "drawdown": dd,
                                 "financial_risks": [f.model_dump() for f in fin], "conflicts": [c.finding for c in conflicts],
                                 "gaps": [g.issue for g in gaps], "reliability": rel}, fallback)
    return RiskOutput(status="partial" if gaps else "success", summary=text, explanation_source=src, symbol=symbol, period=period,
                      volatility=vol, volatility_annualised=vol["annualised"], max_drawdown=dd, financial_risks=fin, sector_risks=sec,
                      unconfirmed_checks=fin_unconf + sec_unconf, conflicting_findings=conflicts, missing_or_outdated=gaps,
                      scenarios=scen, price_range_scenarios=ranges, agent_reliability=rel, uncertainty=unc,
                      score_breakdown=breakdown, risk_level=level, data_limitations=[g.issue for g in gaps])
