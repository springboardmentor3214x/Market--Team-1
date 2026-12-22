# Module map

Every module has its own files. Shared foundation files (models, schemas, main) belong to Module 1.

| Module | Requirement | Files |
|---|---|---|
| 1 Auth and workspace | Register/login, hashed passwords, JWT, protected endpoints, per-user history, watchlist, preferences | `app/security.py` `deps.py` `config.py` `database.py` `models.py` `schemas.py` `main.py` `routers/auth.py` `routers/user_data.py` `tests/test_api.py` |
| 2 Market data | Search, OHLCV, validation, NSE/BSE/US, **source + retrieval timestamp records** | `services/market_data.py` `services/sources.py` `routers/market.py` `tests/test_validation.py` |
| 3 Individual agents | Separate agents, Pydantic outputs, fundamental agent (P/E, P/B, ROE, growth, debt, cash flow), per-agent API | `analysis/fundamental.py` `analysis/utils.py` `schemas.py` `services/research.py` `routers/research.py` |
| 4 Technical agent | SMA, EMA, RSI, MACD, volatility, conditions, charts | `analysis/indicators.py` `analysis/technical.py` `frontend/src/Charts.jsx` `tests/test_indicators.py` |
| 5 News and sentiment | Sources + dates, sentiment, events, conflicts, event summaries, staleness, never invents news | `analysis/news.py` |
| 6 Risk | Volatility, max drawdown, financial and sector risks, conflicts, missing/outdated data, 3 scenarios, limitations, overall level | `analysis/risk.py` |
| 7 Supervisor | LangGraph state/nodes/edges, parallel agents, validation, bounded retries, conflicts, consolidated output, status API | `supervisor/state.py` `nodes.py` `workflow.py` `validation.py` `provider.py` `services/supervisor_service.py` `routers/supervisor_api.py` `tests/test_supervisor*.py` |
| 8 Report | Company overview, all analyses, conflicts, sources + timestamps, limitations, PDF and Markdown | `reporting/builder.py` `reporting/render.py` `tests/test_report.py` |
| Dashboard | Search, live status, charts, results, report, history, watchlist | `frontend/` |

## Known limits (stated, not hidden)
- **Official company announcements** are not fetched (no permitted source configured); only the Yahoo Finance news feed is used.
- **Explanations and sentiment are rule-based**, not LLM-written. A tool-calling LLM could be added for summaries; calculations must stay in Python.
- **Peer comparison** runs only if peer data is supplied; none is fetched yet.
- **Sector risks** list categories to review; they are not confirmed risks because no industry data is collected.
- The risk agent runs after the other three (it compares their outputs); fundamental, technical and news run in parallel.
- The older `/analysis/*` endpoints (simple sequential run) are kept; the dashboard uses `/api/research`.
- `Base.metadata.create_all` creates tables; if you change models after creating `market_analyst.db`, delete that file (or use Alembic).
