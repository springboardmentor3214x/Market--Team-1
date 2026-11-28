import os
os.environ["DATABASE_URL"] = "sqlite:///./test.db"
from fastapi.testclient import TestClient
from app.main import app

with TestClient(app) as _c:
    pass
client = TestClient(app)
PW = {"email": "a@example.com", "password": "S3cretpass!"}


def test_register_login_protected_and_isolation():
    import uuid
    e1, e2 = f"{uuid.uuid4().hex[:6]}@x.com", f"{uuid.uuid4().hex[:6]}@x.com"
    with TestClient(app) as c:
        assert c.post("/auth/register", json={"email": e1, "password": "S3cretpass!"}).status_code == 201
        assert c.post("/auth/register", json={"email": e1, "password": "S3cretpass!"}).status_code == 409
        assert c.post("/auth/login", json={"email": e1, "password": "wrongpass1"}).status_code == 401
        t1 = c.post("/auth/login", json={"email": e1, "password": "S3cretpass!"}).json()["access_token"]
        c.post("/auth/register", json={"email": e2, "password": "S3cretpass!"})
        t2 = c.post("/auth/login", json={"email": e2, "password": "S3cretpass!"}).json()["access_token"]
        h1, h2 = {"Authorization": f"Bearer {t1}"}, {"Authorization": f"Bearer {t2}"}
        assert c.get("/watchlist").status_code == 401
        assert c.post("/watchlist", json={"ticker": "infy", "market": "NSE"}, headers=h1).status_code == 201
        assert c.get("/watchlist", headers=h1).json()[0]["ticker"] == "INFY"
        assert c.get("/watchlist", headers=h2).json() == []          # users cannot see each other's data
        assert c.put("/users/preferences", json={"preferred_market": "NASDAQ", "preferred_period": "6mo"},
                     headers=h1).json()["preferred_market"] == "NASDAQ"
        assert c.get("/research/999", headers=h1).status_code == 404
