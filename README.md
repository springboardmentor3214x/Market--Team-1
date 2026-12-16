# Multi-Agent Stock Research Analyst (Modules 1-7)

React + FastAPI + PostgreSQL/SQLite. Four specialist agents (fundamental, technical, news and sentiment, risk) are coordinated by a LangGraph Supervisor.

| Module | What | Where |
|---|---|---|
| 1 | Registration, login (bcrypt + JWT), watchlist, preferences, private history | `routers/auth.py`, `security.py` |
| 2 | Search, OHLCV, profile, statements, sources and timestamps, data validation | `services/market_data.py`, `validation.py` |
| 3 | The four agents with Pydantic inputs and outputs | `agents/` |
| 4 | Technical agent: SMA, EMA, RSI, MACD, volatility, explained conditions, charts | `agents/technical.py`, `docs/TECHNICAL_INDICATORS.md` |
| 5 | News agent: official vs news, relevance, duplicates, sentiment, conflicts | `agents/news.py`, `services/news_sources.py`, `docs/NEWS_AGENT.md` |
| 6 | Risk agent: volatility, drawdown, financial and sector risks, conflicts, gaps, scenarios | `agents/risk.py`, `docs/RISK_AGENT.md` |
| 7 | Supervisor (LangGraph): plan, assign, validate, bounded retries, conflicts, hand-off | `orchestration/`, `docs/SUPERVISOR.md` |

## Run
```bash
cd backend
python -m venv .venv && .venv\Scripts\activate        # Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env                                 # Mac/Linux: cp
# edit .env: set JWT_SECRET; delete the DATABASE_URL line to use SQLite; set SEC_USER_AGENT to your name and email
python -m uvicorn app.main:app --reload                # http://localhost:8000/docs
pytest                                                 # 53 tests

cd ../frontend
copy .env.example .env && npm install && npm run dev   # http://localhost:5173
```
PostgreSQL (optional): `cd backend && docker compose up -d`, keep `DATABASE_URL` in `.env`.

## Keys and credentials (all optional)
| Setting | Needed? | Effect |
|---|---|---|
| `JWT_SECRET` | yes (any long random text) | signs login tokens |
| `SEC_USER_AGENT` | set your name and email | required by the US SEC for official filings |
| `ANTHROPIC_API_KEY` | optional | LLM-written explanations and context-aware news sentiment. Without it the agents use templates and a rule-based scorer |
| `NEWS_API_KEY` | optional | extra news source (newsapi.org) |

Yahoo Finance needs no key. Never commit `.env`.

## Main API
`POST /auth/register`, `POST /auth/login`, `GET /stocks/search`, `POST /research` (runs the Supervisor), `GET /research`, `GET /research/{id}`,
`GET /research/{id}/report-input` (hand-off to Module 8), `GET /research/workflow/diagram`, `POST /agents/technical|news|risk` (run one agent alone), watchlist and preferences endpoints.

## Known limitations
Yahoo Finance data is unofficial and can be slow or rate-limited. Ratios use annual statements. Without an LLM key news sentiment is rule-based.
NSE/BSE official announcements are not integrated (no open API); SEC filings are read as metadata only. No sector data feed, so sector risks are general themes.
Module 8 (report generation and PDF export) is not included.
