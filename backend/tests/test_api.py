"""API tests (Modules 1-2). Market data is replaced with test-only synthetic frames - no network."""
import numpy as np
import pandas as pd
import pytest

from tests.conftest import register_and_login


def fake_history(symbol, period="1y"):
    """TEST DATA ONLY."""
    n = 120
    close = 100 * np.exp(np.cumsum(np.random.default_rng(3).normal(0.0004, 0.01, n)))
    return pd.DataFrame({"Date": pd.bdate_range("2026-01-01", periods=n), "Open": close, "High": close * 1.01,
                         "Low": close * 0.99, "Close": close, "Volume": 1000})


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    import app.services.research as research
    monkeypatch.setattr(research, "fetch_history", fake_history)
    monkeypatch.setattr(research, "fetch_financials", lambda s: {
        "name": "Test Co", "price": 100.0, "eps": 5.0, "book_value_per_share": 20.0, "sector": "IT",
        "income": [{"period": "2025", "revenue": 1100, "net_income": 110}, {"period": "2024", "revenue": 1000, "net_income": 120}],
        "balance": [{"period": "2025", "total_debt": 500, "equity": 1000}]})
    monkeypatch.setattr(research, "fetch_news", lambda s: [
        {"title": "Test Co beats estimates", "summary": "", "publisher": "Wire", "url": "https://example.com/1",
         "published_at": "2026-05-01T10:00:00Z"}])


# ----- Module 1 -----
def test_register_login_and_protected_route(client):
    assert client.get("/auth/me").status_code == 401
    r = client.post("/auth/register", json={"email": "A@Example.com", "password": "password123"})
    assert r.status_code == 201 and "password" not in r.text
    assert client.post("/auth/register", json={"email": "a@example.com", "password": "password123"}).status_code == 409
    assert client.post("/auth/login", json={"email": "a@example.com", "password": "wrongpass1"}).status_code == 401
    h = register_and_login(client)
    assert client.get("/auth/me", headers=h).json()["email"] == "a@example.com"


def test_weak_password_rejected(client):
    assert client.post("/auth/register", json={"email": "b@example.com", "password": "short"}).status_code == 422


def test_invalid_token_rejected(client):
    assert client.get("/auth/me", headers={"Authorization": "Bearer not.a.token"}).status_code == 401


def test_password_is_hashed(client):
    from app.database import SessionLocal
    from app.models import User
    client.post("/auth/register", json={"email": "c@example.com", "password": "password123"})
    db = SessionLocal()
    assert db.query(User).first().password_hash != "password123"
    db.close()


def test_watchlist_and_preferences(client):
    h = register_and_login(client)
    assert client.post("/watchlist", json={"ticker": "infy", "market": "NSE"}, headers=h).status_code == 201
    assert client.post("/watchlist", json={"ticker": "INFY", "market": "NSE"}, headers=h).status_code == 409
    assert client.get("/watchlist", headers=h).json()[0]["ticker"] == "INFY"
    assert client.put("/preferences", json={"preferred_market": "US", "preferred_period": "2y"}, headers=h).status_code == 200
    assert client.get("/preferences", headers=h).json() == {"preferred_market": "US", "preferred_period": "2y"}


def test_users_cannot_see_each_others_data(client):
    ha = register_and_login(client, "a@example.com")
    hb = register_and_login(client, "b@example.com")
    task_id = client.post("/analysis/run", json={"ticker": "INFY", "agents": ["technical"]}, headers=ha).json()["task_id"]
    assert client.get(f"/research/{task_id}", headers=ha).status_code == 200
    assert client.get(f"/research/{task_id}", headers=hb).status_code == 404
    assert client.get(f"/research/{task_id}/sources", headers=hb).status_code == 404
    assert client.get("/research/history", headers=hb).json() == []
    assert len(client.get("/research/history", headers=ha).json()) == 1
    item = client.post("/watchlist", json={"ticker": "TCS"}, headers=ha).json()
    assert client.delete(f"/watchlist/{item['saved_stock_id']}", headers=hb).status_code == 404
    assert client.get("/market/sources", headers=hb).json() == []


# ----- Module 2: provenance -----
def test_history_records_source_with_timestamp(client):
    import app.routers.market  # noqa: F401
    h = register_and_login(client)
    body = client.get("/market/history", params={"ticker": "INFY", "market": "NSE", "period": "1y"}, headers=h).json()
    src = body["source"]
    assert body["row_count"] == 120 and src["source_type"] == "price_data"
    assert src["retrieved_at"] and src["content_hash"] and len(src["content_hash"]) == 64
    assert src["meta"]["row_count"] == 120 and src["meta"]["date_from"] < src["meta"]["date_to"]
    assert len(client.get("/market/sources", params={"ticker": "INFY"}, headers=h).json()) == 1


def test_failed_fetch_is_recorded(client, monkeypatch):
    import app.services.research as research
    def boom(symbol, period="1y"):
        raise ValueError("No price data returned")
    monkeypatch.setattr(research, "fetch_history", boom)
    h = register_and_login(client)
    assert client.get("/market/history", params={"ticker": "ZZZZ"}, headers=h).status_code == 404
    rows = client.get("/market/sources", headers=h).json()
    assert rows[0]["meta"]["status"] == "error"


# ----- Modules 3-4 through the API -----
def test_all_agents_run_and_persist(client):
    h = register_and_login(client)
    out = client.post("/analysis/run", json={"ticker": "INFY"}, headers=h).json()
    assert out["status"] == "completed"
    assert set(out["results"]) == {"technical", "fundamental", "news", "risk"}
    assert out["results"]["technical"]["output"]["latest"]["sma_50"] is not None
    stored = client.get(f"/research/{out['task_id']}", headers=h).json()
    assert stored["results"]["news"]["output"]["articles"][0]["url"] == "https://example.com/1"
    types = {s["source_type"] for s in client.get(f"/research/{out['task_id']}/sources", headers=h).json()}
    assert types == {"price_data", "financials", "news"}


def test_one_agent_failure_does_not_stop_others(client, monkeypatch):
    import app.services.research as research
    monkeypatch.setattr(research, "fetch_financials", lambda s: (_ for _ in ()).throw(RuntimeError("provider down")))
    h = register_and_login(client)
    out = client.post("/analysis/run", json={"ticker": "INFY"}, headers=h).json()
    assert out["status"] == "partial"
    assert out["results"]["fundamental"]["status"] == "failed"
    assert out["results"]["technical"]["status"] == "completed"
    assert any("fundamental" in m for m in out["results"]["risk"]["output"]["missing_information"])
