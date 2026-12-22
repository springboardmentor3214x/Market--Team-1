"""Modules 7-8 through the HTTP API (background task, status polling, report download). No network."""
import pytest

from tests.conftest import register_and_login
from tests.test_supervisor import ARTICLES, WEAK_FIN, prices

pytest.importorskip("langgraph")


@pytest.fixture(autouse=True)
def fake_provider(monkeypatch):
    import app.services.supervisor_service as svc
    from app.supervisor.provider import DataProvider
    state = {"news": lambda s: ARTICLES}

    def make(ticker, market, period):
        return DataProvider(ticker, market, period, fetch_history=lambda s, p: prices(),
                            fetch_financials=lambda s: WEAK_FIN, fetch_news=lambda s: state["news"](s))
    monkeypatch.setattr(svc, "make_provider", make)
    return state


def start(client, h, ticker="INFY"):
    r = client.post("/api/research", json={"company_name": "Infosys", "ticker": ticker, "market": "NSE", "period": "1y"}, headers=h)
    assert r.status_code == 202
    return r.json()["task_id"]


def test_full_flow_status_result_report(client):
    h = register_and_login(client)
    tid = start(client, h)
    st = client.get(f"/api/research/{tid}/status", headers=h).json()
    assert st["status"] == "completed" and [a["agent"] for a in st["agents"]] == ["fundamental", "technical", "news", "risk"]
    assert {a["status"] for a in st["agents"]} == {"completed"}
    res = client.get(f"/api/research/{tid}", headers=h).json()
    assert res["results"]["technical"]["output"]["trend"] == "upward" and res["conflicts"]
    rep = client.get(f"/api/research/{tid}/report", headers=h).json()
    assert "Risk assessment" in rep["markdown"] and "https://example.com/1" in rep["markdown"]
    md = client.get(f"/api/research/{tid}/report/download?format=md", headers=h)
    assert md.status_code == 200 and "attachment" in md.headers["content-disposition"]
    pdf = client.get(f"/api/research/{tid}/report/download?format=pdf", headers=h)
    assert pdf.content[:5] == b"%PDF-"
    assert any(t["task_id"] == tid for t in client.get("/research/history", headers=h).json())


def test_failed_news_is_partial_and_reported(client, fake_provider):
    def down(symbol):
        raise RuntimeError("provider down")
    fake_provider["news"] = down
    h = register_and_login(client)
    tid = start(client, h)
    res = client.get(f"/api/research/{tid}", headers=h).json()
    assert res["status"] == "partial" and res["agent_status"]["news"] == "unavailable"
    assert res["results"]["news"]["output"] is None and any("unavailable" in w for w in res["warnings"])
    assert "Unavailable." in client.get(f"/api/research/{tid}/report", headers=h).json()["markdown"]
    assert any(s["meta"]["status"] == "error" for s in client.get(f"/research/{tid}/sources", headers=h).json())


def test_other_users_cannot_read_task_or_report(client):
    ha, hb = register_and_login(client, "a@example.com"), register_and_login(client, "b@example.com")
    tid = start(client, ha)
    for path in ("", "/status", "/report", "/report/download"):
        assert client.get(f"/api/research/{tid}{path}", headers=hb).status_code == 404
    assert client.get(f"/api/research/{tid}").status_code == 401


def test_validation_of_request(client):
    h = register_and_login(client)
    assert client.post("/api/research", json={"ticker": "INFY", "market": "XYZ"}, headers=h).status_code == 422
