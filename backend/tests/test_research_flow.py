"""End-to-end API test with a stubbed provider (synthetic data, test only): proves the 4 agents run, results are saved,
and the Risk agent's structured output survives JSON storage."""
import os
import uuid
os.environ["DATABASE_URL"] = "sqlite:///./test_flow.db"
import numpy as np
import pandas as pd
from fastapi.testclient import TestClient
from app.main import app
from app.services import market_data as md, news_sources


def fake_pkg(*_):
    idx = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=252, name="date")
    c = pd.Series(100 + np.random.default_rng(1).normal(0, 1, 252).cumsum() + 60, index=idx)
    df = pd.DataFrame({"open": c, "high": c + 1, "low": c - 1, "close": c, "volume": 1000.0}, index=idx)
    st = {"income_statement": {"2024-03-31": {"Total Revenue": 900.0, "Net Income": 50.0, "Operating Expense": 400.0},
                               "2023-03-31": {"Total Revenue": 1000.0, "Net Income": 120.0, "Operating Expense": 300.0}},
          "balance_sheet": {"2024-03-31": {"Total Debt": 600.0, "Stockholders Equity": 500.0},
                            "2023-03-31": {"Total Debt": 300.0, "Stockholders Equity": 480.0}},
          "cash_flow": {"2024-03-31": {"Operating Cash Flow": 10.0}, "2023-03-31": {"Operating Cash Flow": 90.0}}}
    return {"symbol": "TEST.NS", "market": "NSE", "period": "1y", "ohlcv": df, "validation": {"issues": []}, "statements": st,
            "unavailable": [], "provider_reference_ratios": {}, "source": {"provider": "stub", "retrieved_at": "2025-01-01T00:00:00+00:00", "last_trading_date": "x"},
            "profile": {"symbol": "TEST.NS", "name": "Test Ltd", "currency": "INR", "sector": "Technology", "beta": 1.3,
                        "shares_outstanding": 10.0, "website": None}}


def test_full_research_flow(monkeypatch):
    monkeypatch.setattr(md, "fetch_market_data", fake_pkg)
    monkeypatch.setattr(news_sources, "collect", lambda *a, **k: {"items": [], "official_items": [], "official_status": "stub", "providers": []})
    with TestClient(app) as c:
        e = f"{uuid.uuid4().hex[:6]}@x.com"
        c.post("/auth/register", json={"email": e, "password": "S3cretpass!"})
        h = {"Authorization": "Bearer " + c.post("/auth/login", json={"email": e, "password": "S3cretpass!"}).json()["access_token"]}
        r = c.post("/research", json={"query": "test", "market": "NSE", "period": "1y"}, headers=h)
        assert r.status_code == 200, r.text
        body = r.json()
        risk = body["results"]["risk"]
        assert risk["status"] in ("success", "partial") and risk["risk_level"] in ("low", "moderate", "high")
        assert any(f["title"] == "Debt is increasing" for f in risk["financial_risks"])
        assert any("News" == g["area"] for g in risk["missing_or_outdated"])
        assert [s["type"] for s in risk["scenarios"]] == ["positive", "negative", "uncertain"]
        saved = c.get(f"/research/{body['task']['task_id']}", headers=h).json()
        assert saved["results"]["risk"]["volatility"]["annualised"] == risk["volatility"]["annualised"]
        assert len(c.get("/research", headers=h).json()) == 1
        sup = body["supervisor"]
        assert sup["framework"] == "LangGraph" and sup["plan"] == ["fundamental", "technical", "news", "risk"]
        assert {r["agent"]: r["state"] for r in sup["agent_runs"]}["news"] == "unavailable"   # stubbed provider gave no news
        assert any("News analysis is unavailable" in w for w in sup["warnings"])
        assert saved["supervisor"]["status"] == sup["status"] and saved["profile"]["name"] == "Test Ltd"   # restored from the database
        ri = c.get(f"/research/{body['task']['task_id']}/report-input", headers=h).json()                 # Module 8 hand-off
        assert set(ri["analyses"]) == {"fundamental", "technical", "risk"} and ri["unavailable"] == ["news"] and ri["sources"]
        assert "flowchart" in c.get("/research/workflow/diagram", headers=h).json()["mermaid"] or "graph TD" in c.get("/research/workflow/diagram", headers=h).json()["mermaid"]
        other = f"{uuid.uuid4().hex[:6]}@x.com"
        c.post("/auth/register", json={"email": other, "password": "S3cretpass!"})
        h2 = {"Authorization": "Bearer " + c.post("/auth/login", json={"email": other, "password": "S3cretpass!"}).json()["access_token"]}
        assert c.get(f"/research/{body['task']['task_id']}/report-input", headers=h2).status_code == 404      # privacy kept
