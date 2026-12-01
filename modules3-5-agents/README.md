# Multi-Agent Stock Research Analyst — Modules 1–5

Module 1: auth, JWT, watchlist, preferences, per-user history. Module 2: search + OHLCV + statements + validation + source/timestamp tracking. Module 3: Fundamental, Technical, News/Sentiment and Risk agents with Pydantic I/O.

## Run
```bash
# database (or skip: SQLite is the default)
cd backend && docker compose up -d && cp .env.example .env     # set JWT_SECRET
python -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
uvicorn app.main:app --reload                                  # http://localhost:8000/docs
pytest                                                         # 27 tests

cd ../frontend && cp .env.example .env && npm install && npm run dev   # http://localhost:5173
```
Optional `ANTHROPIC_API_KEY` in `backend/.env` makes the agents' explanations LLM-written; numbers are always computed in Python.

## Modules 4 and 5
- Module 4 Technical agent: `agents/technical.py`, formulas in `docs/TECHNICAL_INDICATORS.md`, endpoint `POST /agents/technical`.
- Module 5 News agent: `agents/news.py` + `services/news_sources.py`, method in `docs/NEWS_AGENT.md`, endpoint `POST /agents/news`.
- Optional keys in `backend/.env`: `ANTHROPIC_API_KEY` (LLM sentiment and summaries), `NEWS_API_KEY`, `SEC_USER_AGENT` (your name and email, required by SEC).

## Layout
- `backend/app/routers` auth/watchlist/preferences · `stocks` search + data · `research` runs agents, persists tasks/results/sources
- `backend/app/services` `market_data.py` (provider isolated here) · `validation.py`
- `backend/app/agents` `indicators.py` (pure maths) · `fundamental|technical|news|risk.py` · `schemas.py` (agent contracts) · `llm.py`

## Known limitations
Yahoo Finance via yfinance is unofficial and can rate-limit; free statements cover ~4 annual periods; ratios use annual (not TTM) data; without an LLM key news sentiment is a rule-based baseline; NSE/BSE official announcements are not integrated (no open API) and SEC filings are read as metadata only; `research_reports` table and the LangGraph Supervisor arrive in Modules 4–5.
