"""Checks that every expected project file is present and every Python file compiles. Run from the project root:
    python scripts/check_project.py
"""
import py_compile
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REQUIRED = """
README.md MODULES.md .gitignore docker-compose.yml
backend/requirements.txt backend/.env.example backend/pytest.ini
backend/app/__init__.py backend/app/main.py backend/app/config.py backend/app/database.py backend/app/models.py
backend/app/schemas.py backend/app/security.py backend/app/deps.py
backend/app/routers/auth.py backend/app/routers/user_data.py backend/app/routers/market.py
backend/app/routers/research.py backend/app/routers/supervisor_api.py
backend/app/services/market_data.py backend/app/services/sources.py backend/app/services/research.py
backend/app/services/supervisor_service.py
backend/app/analysis/utils.py backend/app/analysis/indicators.py backend/app/analysis/technical.py
backend/app/analysis/fundamental.py backend/app/analysis/news.py backend/app/analysis/risk.py
backend/app/supervisor/state.py backend/app/supervisor/nodes.py backend/app/supervisor/workflow.py
backend/app/supervisor/validation.py backend/app/supervisor/provider.py
backend/app/reporting/builder.py backend/app/reporting/render.py
backend/tests/conftest.py backend/tests/test_api.py backend/tests/test_validation.py backend/tests/test_indicators.py
backend/tests/test_supervisor.py backend/tests/test_supervisor_api.py backend/tests/test_report.py
frontend/package.json frontend/index.html frontend/vite.config.js frontend/.env.example
frontend/src/main.jsx frontend/src/App.jsx frontend/src/Charts.jsx frontend/src/api.js frontend/src/styles.css
""".split()

missing = [f for f in REQUIRED if not (ROOT / f).is_file()]
bad = []
for f in ROOT.rglob("*.py"):
    if ".venv" in f.parts or "node_modules" in f.parts:
        continue
    try:
        py_compile.compile(str(f), doraise=True, cfile=str(f) + "c.tmp")
        Path(str(f) + "c.tmp").unlink(missing_ok=True)
    except py_compile.PyCompileError as e:
        bad.append(str(e))
print(f"Required files present: {len(REQUIRED) - len(missing)}/{len(REQUIRED)}")
for m in missing:
    print("  MISSING:", m)
for b in bad:
    print("  SYNTAX ERROR:", b)
sys.exit(1 if missing or bad else 0)
