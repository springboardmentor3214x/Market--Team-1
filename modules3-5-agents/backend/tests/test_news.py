from app.agents import news
from app.agents.schemas import NewsInput

A = lambda t, s="", p="Reuters", u=None, d="2099-01-01T00:00:00Z", **k: {
    "title": t, "summary": s, "publisher": p, "url": u or f"https://x/{abs(hash(t))}", "published_at": d, "source_kind": "news_report", **k}


def test_negation_changes_sentiment():
    assert news.classify_rules("Infosys fails to meet targets, not a strong quarter", "")[0] != "positive"
    assert news.classify_rules("Infosys profit surges, beats estimates", "")[0] == "positive"
    assert news.classify_rules("Infosys misses estimates, shares slump", "")[0] == "negative"
    assert news.classify_rules("Infosys to hold board meeting on Friday", "")[0] == "neutral"


def test_duplicates_removed_and_sources_kept():
    items = [A("Infosys wins major cloud contract - Reuters"), A("Infosys wins major cloud contract - Mint", p="Mint"),
             A("Infosys announces new CFO")]
    out = news.run(NewsInput(symbol="INFY.NS", company_name="Infosys Limited", items=items))
    assert out.processing["duplicates_removed"] == 1 and len(out.items) == 2
    assert "Mint" in out.items[0].also_reported_by or "Mint" in out.items[1].also_reported_by


def test_irrelevant_articles_filtered():
    items = [A("Infosys opens new campus"), A("Tata Motors launches new SUV")]
    out = news.run(NewsInput(symbol="INFY.NS", company_name="Infosys Limited", items=items))
    assert [i.title for i in out.items] == ["Infosys opens new campus"] and out.processing["irrelevant_removed"] == 1


def test_official_vs_news_distinguished_and_official_ranked_first():
    off = {**A("Apple filed Form 8-K: Results of operations", p="SEC EDGAR", u="https://www.sec.gov/a"),
           "source_kind": "official_announcement", "events": ["earnings"], "filing_metadata_only": True}
    pr = A("Apple reports earnings", p="Business Wire", source_kind="press_release")
    nw = A("Apple earnings reportedly beat estimates, sources said")
    out = news.run(NewsInput(symbol="AAPL", company_name="Apple Inc.", items=[nw, pr], official_items=[off]))
    kinds = [i.source_kind for i in out.items]
    assert "official_announcement" in kinds and "press_release" in kinds and "news_report" in kinds
    by = {i.source_kind: i for i in out.items}
    assert by["official_announcement"].verification == "official" and by["news_report"].verification == "unverified_language"
    assert out.important_events[0]["confirmation"] == "official filing"


def test_conflicting_figures_flagged_with_both_sources():
    items = [A("Infosys to acquire Firm X for $2 billion", "Deal valued at $2 billion."),
             A("Infosys acquire Firm X in $3 billion deal", "Deal valued at $3 billion.", p="Mint")]
    out = news.run(NewsInput(symbol="INFY", company_name="Infosys Limited", items=items))
    c = out.conflicting_reports
    assert c and c[0].kind == "different_figures" and len(c[0].sources) == 2 and all(s["url"] for s in c[0].sources)


def test_no_news_is_unavailable_never_invented():
    out = news.run(NewsInput(symbol="X", company_name="Nobody Ltd", items=[], official_status="none"))
    assert out.status == "failed" and out.items == [] and out.net_sentiment == "unavailable"


def test_headline_only_gets_no_summary_and_works_for_multiple_companies():
    for co, sym, title in [("Reliance Industries Limited", "RELIANCE.NS", "Reliance Industries posts record profit"),
                           ("Microsoft Corporation", "MSFT", "Microsoft faces antitrust probe, shares fall")]:
        out = news.run(NewsInput(symbol=sym, company_name=co, items=[A(title)]))
        assert out.items[0].summary == "" and out.items[0].summary_basis == "headline_only"
    assert out.items[0].sentiment == "negative" and "regulatory" in out.items[0].events
