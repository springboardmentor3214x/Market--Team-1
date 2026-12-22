"""Module 8 tests: report content, conflicts, sources, limitations, Markdown and PDF export (no network)."""
import pytest

from app.analysis.fundamental import run_fundamental_analysis
from app.analysis.news import run_news_analysis
from app.analysis.risk import run_risk_analysis
from app.analysis.technical import run_technical_analysis
from app.reporting.builder import build_report
from app.reporting.render import to_markdown, to_pdf
from tests.test_supervisor import ARTICLES, WEAK_FIN, prices

SOURCES = [{"source_type": "price_data", "title": "Yahoo Finance price_data for INFY", "source_url": "https://finance.yahoo.com/quote/INFY.NS",
            "published_at": None, "retrieved_at": "2026-12-01T10:00:00+00:00", "meta": {"status": "ok"}},
           {"source_type": "news", "title": ARTICLES[0]["title"], "source_url": ARTICLES[0]["url"],
            "published_at": "2026-05-01T10:00:00+00:00", "retrieved_at": "2026-12-01T10:00:01+00:00", "meta": {"status": "ok"}}]


def data(drop=()):
    df = prices()
    tech = run_technical_analysis(df, "INFY")
    fund = run_fundamental_analysis(WEAK_FIN, "INFY")
    news = run_news_analysis(ARTICLES, "INFY")
    risk = run_risk_analysis(df, "INFY", tech, fund, news)
    d = {"company": "Infosys", "ticker": "INFY", "market": "NSE", "period": "1y", "fundamental": fund, "technical": tech,
         "news": news, "risk": risk, "agent_status": {a: "completed" for a in ("fundamental", "technical", "news", "risk")},
         "errors": {}, "warnings": [],
         "conflicts": [{"agents": ["technical", "fundamental"], "technical_finding": "Historical price trend is upward",
                        "fundamental_finding": "Weakness flagged: declining profitability",
                        "why_it_matters": "Price may not be supported by the financial trend."}]}
    for k in drop:
        d[k] = None
        d["agent_status"][k] = "unavailable"
        d["errors"][k] = "provider down"
    return d


def test_report_has_all_required_sections():
    md = to_markdown(build_report(data(), SOURCES))
    for heading in ("Company overview", "Fundamental analysis", "Technical analysis", "News and sentiment", "Risk assessment",
                    "Conflicting findings", "Sources and timestamps", "Limitations and uncertainty"):
        assert heading in md
    assert "https://example.com/1" in md and "2026-05-01" in md           # source link + publication date
    assert "Retrieved (UTC)" in md and "2026-12-01 10:00:00" in md        # retrieval timestamp
    assert "Why it matters" in md and "not investment advice" in md
    assert "[Calculated]" in md and "[Interpretation]" in md and "[Retrieved data]" in md


def test_report_uses_calculated_values_not_invented_ones():
    d = data()
    md = to_markdown(build_report(d, SOURCES))
    pe = d["fundamental"]["metrics"]["pe_ratio"]
    assert f"{pe:,.1f}" in md


def test_unavailable_agent_is_stated_not_filled():
    rep = build_report(data(drop=("news",)), SOURCES)
    md = to_markdown(rep)
    assert "Unavailable. The news analysis could not be completed (provider down)" in md
    assert "Unavailable: news." in rep["summary"]


def test_markdown_table_is_well_formed():
    md = to_markdown(build_report(data(), SOURCES))
    lines = [l for l in md.splitlines() if l.startswith("|")]
    assert lines and all(l.count("|") >= 3 for l in lines)


def test_pdf_export():
    pytest.importorskip("reportlab")
    pdf = to_pdf(build_report(data(), SOURCES))
    assert pdf[:5] == b"%PDF-" and len(pdf) > 2000
