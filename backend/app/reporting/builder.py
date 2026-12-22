"""Build a structured report document from the Supervisor's consolidated output.

Every value comes from agent outputs (retrieved data or Python calculations). Explanations are the
agents' rule-based text. Sections say which kind of statement they contain:
  [Retrieved data]  numbers/links fetched from a provider
  [Calculated]      computed in Python from retrieved data
  [Interpretation]  rule-based explanation of the calculated values
Missing sections are stated as unavailable; nothing is filled in.
"""
from datetime import datetime, timezone
from typing import List, Optional

DISCLAIMER = ("This report describes historical data and rule-based analysis. It is not investment advice and "
              "does not predict future prices.")


def _pct(v):
    return "n/a" if v is None else f"{v * 100:.1f}%"


def _num(v, d=2):
    return "n/a" if v is None else f"{v:,.{d}f}"


def _section(title, *blocks):
    return {"title": title, "blocks": [b for b in blocks if b]}


def p(text):
    return ("p", text) if text else None


def bullets(items):
    return ("bullets", list(items)) if items else None


def table(header, rows):
    return ("table", [list(header)] + [[str(c) for c in r] for r in rows]) if rows else None


def build_report(data: dict, sources: Optional[List[dict]] = None, generated_at: Optional[datetime] = None) -> dict:
    """data = final_data from the supervisor. sources = source_documents rows as dicts."""
    generated_at = generated_at or datetime.now(timezone.utc)
    fund, tech, news, risk = (data.get(k) for k in ("fundamental", "technical", "news", "risk"))
    status = data.get("agent_status", {})
    sections = []

    # ---- 1. overview
    overview = [("Company", (fund or {}).get("company") or data.get("company") or data.get("ticker")),
                ("Ticker", data.get("ticker")), ("Market", data.get("market")),
                ("Sector", (fund or {}).get("sector") or "unavailable"),
                ("Analysis period", data.get("period")), ("Report generated", generated_at.strftime("%Y-%m-%d %H:%M UTC"))]
    sections.append(_section("1. Company overview", table(["Item", "Value"], overview),
                             p("Company description is not collected by this application; only the fields above are shown.")))

    # ---- agent status (so a partial report is never mistaken for a complete one)
    st_rows = [(a.capitalize(), status.get(a, "not run")) for a in ("fundamental", "technical", "news", "risk")]
    status_blocks = [table(["Analysis", "Status"], st_rows), bullets(data.get("warnings"))]
    sections.append(_section("Analysis status", *status_blocks))

    # ---- 2. fundamental
    if fund:
        m = fund["metrics"]
        rows = [("P/E ratio", _num(m.get("pe_ratio"), 1)), ("P/B ratio", _num(m.get("pb_ratio"))), ("ROE", _pct(m.get("roe"))),
                ("Net margin", _pct(m.get("net_margin"))), ("Debt-to-equity", _num(m.get("debt_to_equity"))),
                ("Revenue growth (YoY)", _pct(m.get("revenue_growth_yoy"))),
                ("Net income growth (YoY)", _pct(m.get("net_income_growth_yoy"))),
                ("Debt growth (YoY)", _pct(m.get("debt_growth_yoy"))),
                ("Operating cash flow change", _pct(m.get("operating_cash_flow_change")))]
        hist = [(h["period"], _num(h.get("revenue"), 0), _num(h.get("net_income"), 0), _pct(h.get("net_margin")))
                for h in fund.get("history", [])]
        peers = fund.get("peer_comparison")
        sections.append(_section(
            "3. Fundamental analysis",
            p("[Calculated] Ratios computed in Python from the company's reported figures:"), table(["Metric", "Value"], rows),
            p("[Retrieved data] Reported figures by period:") if hist else None,
            table(["Period", "Revenue", "Net income", "Net margin"], hist),
            p("[Interpretation] " + fund["explanation"]),
            bullets(["Flag: " + f["flag"].replace("_", " ") for f in fund.get("flags", [])]),
            p("Data gaps:") if fund.get("data_issues") else None, bullets(fund.get("data_issues")),
            p("Peer comparison: " + ("see table below." if peers else "not available (no comparable peer data).")),
            table(["Peer", "P/E", "P/B", "ROE"], [(x["ticker"], _num(x["pe_ratio"], 1), _num(x["pb_ratio"]), _pct(x["roe"])) for x in peers or []])))
    else:
        sections.append(_section("3. Fundamental analysis", p("Unavailable. " + _why(data, "fundamental"))))

    # ---- 3. technical
    if tech:
        l = tech["latest"]
        rows = [("Close", _num(l.get("close"))), ("SMA 20", _num(l.get("sma_20"))), ("SMA 50", _num(l.get("sma_50"))),
                ("EMA 12", _num(l.get("ema_12"))), ("EMA 26", _num(l.get("ema_26"))), ("RSI 14", _num(l.get("rsi_14"), 1)),
                ("MACD / signal", f"{_num(l.get('macd'))} / {_num(l.get('macd_signal'))}"),
                ("Annualised volatility", _pct(tech["volatility"].get("annualised")))]
        sections.append(_section(
            "4. Technical analysis",
            p(f"[Calculated] Indicators as of {tech.get('as_of')} using {tech['data_points']} trading days "
              "(charts are available in the dashboard):"), table(["Indicator", "Value"], rows),
            p("[Interpretation] " + tech["explanation"]),
            bullets([f"{c['name']}: {c['detail']}" for c in tech["conditions"]]), bullets(tech.get("notes"))))
    else:
        sections.append(_section("4. Technical analysis", p("Unavailable. " + _why(data, "technical"))))

    # ---- 4. news
    if news and news.get("articles"):
        items = []
        for a in news["articles"]:
            date = (a.get("published_at") or "date unavailable")[:10]
            items.append(f"[{a['sentiment']}] {a['title']} - {a.get('publisher') or 'unknown publisher'}, {date}. "
                         f"Source: {a.get('url') or 'link unavailable'}. {a.get('event_summary') or ''}".strip())
        sections.append(_section(
            "5. News and sentiment", p("[Retrieved data] Articles with their original sources:"), bullets(items),
            p("[Interpretation] " + news["explanation"]), bullets(news.get("conflicts")),
            bullets(news.get("uncertain_items")), bullets(news.get("notes"))))
    else:
        sections.append(_section("5. News and sentiment", p("Unavailable. " + (news["explanation"] if news else _why(data, "news")))))

    # ---- 5. risk
    if risk:
        m = risk["metrics"]
        rows = [("Annualised volatility", _pct(m.get("annualised_volatility"))), ("Maximum drawdown", _pct(m.get("max_drawdown"))),
                ("Drawdown peak / trough", f"{m.get('drawdown_peak_date')} / {m.get('drawdown_trough_date')}"),
                ("Overall historical risk level", risk["overall_risk_level"])]
        sections.append(_section(
            "6. Risk assessment", table(["Metric", "Value"], rows),
            p("[Interpretation] " + risk["volatility_assessment"]), p(risk["drawdown_assessment"]), p(risk["explanation"]),
            p("Financial risks:") if risk["financial_risks"] else p("No financial risk flags were found in the available data."),
            bullets(risk["financial_risks"]), p("Sector risks:"), bullets(risk["sector_risks"]),
            p("Scenarios (hypothetical):"), bullets(risk["scenarios"])))
    else:
        sections.append(_section("6. Risk assessment", p("Unavailable. " + _why(data, "risk"))))

    # ---- 6. conflicting findings
    conf = data.get("conflicts") or []
    lines = []
    for c in conf:
        finds = "; ".join(v for k, v in c.items() if k.endswith("_finding"))
        lines.append(f"{' vs '.join(c['agents'])}: {finds}. Why it matters: {c['why_it_matters']}")
    sections.append(_section("7. Conflicting findings",
                             bullets(lines) if lines else p("No differing signals between the completed analyses were identified."),
                             p("Different analyses look at different aspects of a company; both signals are shown rather than reconciled.") if lines else None))

    # ---- 7. sources and limitations
    src_rows = []
    for s in sources or []:
        meta = s.get("meta") or {}
        src_rows.append((s.get("source_type"), (s.get("title") or "")[:70], s.get("source_url") or "n/a",
                         (s.get("published_at") or "n/a")[:10], (s.get("retrieved_at") or "n/a")[:19].replace("T", " "),
                         meta.get("status", "ok")))
    limits = [DISCLAIMER]
    if risk:
        limits += risk.get("limitations", [])
        limits += ["Unconfirmed: " + u for u in risk.get("uncertain", [])]
        limits += ["Missing: " + m for m in risk.get("missing_information", [])]
        limits += ["Data quality: " + d for d in risk.get("data_quality", [])]
    seen, uniq = set(), []
    for x in limits:
        if x not in seen:
            seen.add(x)
            uniq.append(x)
    sections.append(_section("8. Sources and timestamps",
                             table(["Type", "Title", "URL", "Published", "Retrieved (UTC)", "Status"], src_rows)
                             if src_rows else p("No source records were stored for this report.")))
    sections.append(_section("9. Limitations and uncertainty", bullets(uniq)))

    title = f"Stock research report: {(fund or {}).get('company') or data.get('ticker')} ({data.get('ticker')}, {data.get('market')})"
    return {"title": title, "generated_at": generated_at.isoformat(), "sections": sections,
            "summary": _summary(data, fund, tech, news, risk)}


def _why(data, agent):
    err = (data.get("errors") or {}).get(agent)
    return f"The {agent} analysis could not be completed ({err or 'not run'}). No values were generated in its place."


def _summary(data, fund, tech, news, risk):
    parts = [f"{data.get('ticker')} ({data.get('market')}), period {data.get('period')}."]
    if tech:
        parts.append(f"Historical price trend: {tech['trend']}.")
    if fund:
        parts.append(fund["explanation"].split(" Data gaps:")[0])
    if news:
        parts.append(f"News tone: {news['overall_sentiment']}.")
    if risk:
        parts.append(f"Overall historical risk level: {risk['overall_risk_level']}.")
    n = len(data.get("conflicts") or [])
    parts.append(f"{n} differing signal(s) between analyses." if n else "No differing signals identified.")
    unavailable = [a for a, s in (data.get("agent_status") or {}).items() if s != "completed"]
    if unavailable:
        parts.append("Unavailable: " + ", ".join(unavailable) + ".")
    return " ".join(parts)
