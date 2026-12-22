# Multi-Agent Stock Research Analyst (Modules 1-8)

Modules 1-8 plus the dashboard. See **MODULES.md** for which files belong to which module and the known limits.

Calculations are done in Python (pandas/numpy). Explanations and sentiment are rule-based. Nothing is invented:
missing data is reported as unavailable. The Supervisor (LangGraph) runs the four agents, retries temporary
failures (max 2), validates outputs, records differing signals, and feeds the report generator (Markdown and PDF).

## Run backend (VS Code terminal)
```bash
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows   (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env          # macOS/Linux: cp .env.example .env  (then edit JWT_SECRET)
uvicorn app.main:app --reload
```
API docs: http://localhost:8000/docs (Authorize with the token from `/auth/login`).
SQLite is the default; for PostgreSQL run `docker compose up -d` and set `DATABASE_URL` in `.env`.

## Run frontend
```bash
cd frontend
npm install
copy .env.example .env          # macOS/Linux: cp
npm run dev                     # http://localhost:5173
```

## Tests
```bash
cd backend
pytest
```

## Check, then push to the team repo (never to main)
From the project root (the folder containing `backend` and `frontend`), inside your clone of the team repo:
```powershell
python scripts/check_project.py                      # all files present and compile
.\scripts\push_modules.ps1 -Branch feature/arthi      # checks, runs tests, one commit per module, pushes
```
Then open a Pull Request from your branch into `main`. The script refuses to run on `main` and stops if `.env` or a `.db` file is tracked.

## Main endpoints
`POST /auth/register`, `POST /auth/login`, `GET /auth/me`, `GET|PUT /preferences`, `GET|POST|DELETE /watchlist`,
`GET /market/search`, `GET /market/history`, `GET /market/sources`,
`POST /analysis/run` (all or chosen agents), `POST /analysis/{technical|fundamental|news|risk}`,
`GET /research/history`, `GET /research/{task_id}`, `GET /research/{task_id}/sources`,
`POST /api/research` (supervisor run, returns task_id), `GET /api/research/{id}/status`, `GET /api/research/{id}`,
`GET /api/research/{id}/report`, `GET /api/research/{id}/report/download?format=md|pdf`.
