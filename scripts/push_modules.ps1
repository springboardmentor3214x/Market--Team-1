# Commits each module separately, then pushes your feature branch. Run from the project root (the folder that
# contains backend/ and frontend/), inside your clone of the team repo:
#     .\scripts\push_modules.ps1 -Branch feature/arthi
# It refuses to run on main/master, checks the files, runs the backend tests, and never adds .env or *.db.
param([string]$Branch = "feature/arthi", [switch]$SkipTests)
$ErrorActionPreference = "Continue"  # git writes warnings to stderr; failures are checked explicitly below

if (-not (Test-Path ".git")) { throw "Run this from the root of your git clone (no .git folder here)." }
if ($Branch -in @("main", "master")) { throw "Do not push to main. Use a feature branch." }

Write-Host "== 1. Checking that all files are present and compile"
python scripts/check_project.py
if ($LASTEXITCODE -ne 0) { throw "File check failed. Fix the problems above first." }

if (-not $SkipTests) {
    Write-Host "== 2. Running backend tests"
    Push-Location backend
    try { python -m pytest -q; if ($LASTEXITCODE -ne 0) { throw "Tests failed. Nothing was committed." } } finally { Pop-Location }
}

$current = git rev-parse --abbrev-ref HEAD
if ($current -ne $Branch) {
    git show-ref --verify --quiet "refs/heads/$Branch"
    if ($LASTEXITCODE -eq 0) { git checkout $Branch } else { git checkout -b $Branch }
    if ($LASTEXITCODE -ne 0) { throw "Could not switch to branch $Branch" }
}

function Commit-Module($Message, $Paths) {
    $existing = $Paths | Where-Object { Test-Path $_ }
    if (-not $existing) { return }
    git add -- $existing
    git diff --cached --quiet
    if ($LASTEXITCODE -ne 0) {
        git commit -m $Message | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "Commit failed: $Message (is git user.name / user.email set?)" }
        Write-Host "committed: $Message"
    }
    else { Write-Host "nothing new: $Message" }
}

Write-Host "== 3. Committing module by module"
Commit-Module "Project setup: README, module map, scripts, gitignore, docker-compose" @(".gitignore", "README.md", "MODULES.md", "docker-compose.yml", "scripts")
Commit-Module "Module 1: user authentication, JWT, watchlist, preferences, research history" @(
    "backend/requirements.txt", "backend/.env.example", "backend/pytest.ini", "backend/app/__init__.py", "backend/app/main.py",
    "backend/app/config.py", "backend/app/database.py", "backend/app/models.py", "backend/app/schemas.py", "backend/app/security.py",
    "backend/app/deps.py", "backend/app/routers/__init__.py", "backend/app/routers/auth.py", "backend/app/routers/user_data.py",
    "backend/tests/__init__.py", "backend/tests/conftest.py", "backend/tests/test_api.py")
Commit-Module "Module 2: stock search, market data collection, validation, source and timestamp records" @(
    "backend/app/services/__init__.py", "backend/app/services/market_data.py", "backend/app/services/sources.py",
    "backend/app/routers/market.py", "backend/tests/test_validation.py")
Commit-Module "Module 3: individual agents - structure, fundamental analysis, shared utilities, per-agent endpoints" @(
    "backend/app/analysis/__init__.py", "backend/app/analysis/utils.py", "backend/app/analysis/fundamental.py",
    "backend/app/services/research.py", "backend/app/routers/research.py", "backend/tests/test_indicators.py")
Commit-Module "Module 4: technical analysis agent (SMA, EMA, RSI, MACD, volatility)" @(
    "backend/app/analysis/indicators.py", "backend/app/analysis/technical.py")
Commit-Module "Module 5: news and sentiment analysis agent" @("backend/app/analysis/news.py")
Commit-Module "Module 6: risk analysis agent" @("backend/app/analysis/risk.py")
Commit-Module "Module 7: supervisor agent with LangGraph, retries, validation, status API" @(
    "backend/app/supervisor", "backend/app/services/supervisor_service.py", "backend/app/routers/supervisor_api.py",
    "backend/tests/test_supervisor.py", "backend/tests/test_supervisor_api.py")
Commit-Module "Module 8: research report generation (Markdown and PDF)" @("backend/app/reporting", "backend/tests/test_report.py")
Commit-Module "Dashboard (frontend): search, status, charts, results, report download, history" @("frontend")

Write-Host "== 4. Safety check: no secrets tracked"
$tracked = git ls-files | Select-String -Pattern '(^|/)\.env$|\.db$'
if ($tracked) { throw "A secret/db file is tracked: $tracked  Run: git rm --cached <file>" }

Write-Host "== 5. Pushing $Branch"
git push -u origin $Branch
if ($LASTEXITCODE -ne 0) { throw "Push failed. Check your GitHub access to the team repo (you must be a collaborator) and try again." }
Write-Host "Done. Open a Pull Request from $Branch into main on GitHub."
