
"""Connect Module 7 LangGraph orchestration to the existing MarketAI agents."""

import importlib
import importlib.util
import os
import sys
from pathlib import Path

from app.services.agent_executor import AgentRunners


def _load_backend():
    """Load the existing backend under a unique package name."""

    backend_dir = Path(
        os.getenv(
            "MARKETAI_BACKEND_PATH",
            str(
                Path(__file__).resolve().parents[4]
                / "MarketAI-Frontend-Preview"
                / "modules3-5-agents"
                / "backend"
                / "app"
            ),
        )
    ).resolve()

    init_file = backend_dir / "__init__.py"

    if not init_file.exists():
        raise FileNotFoundError(
            f"Could not find the existing MarketAI backend at: {backend_dir}"
        )

    package_name = "marketai_backend"

    if package_name not in sys.modules:
        spec = importlib.util.spec_from_file_location(
            package_name,
            init_file,
            submodule_search_locations=[str(backend_dir)],
        )

        if spec is None or spec.loader is None:
            raise ImportError("Could not load the MarketAI backend package.")

        package = importlib.util.module_from_spec(spec)
        sys.modules[package_name] = package
        spec.loader.exec_module(package)

    return package_name


def create_marketai_runners(request) -> AgentRunners:
    """Create real Fundamental, Technical, News and Risk runners."""

    package = _load_backend()

    market_data = importlib.import_module(
        f"{package}.services.market_data"
    )
    news_sources = importlib.import_module(
        f"{package}.services.news_sources"
    )

    # Import individual agent modules explicitly.
    fundamental_agent = importlib.import_module(
        f"{package}.agents.fundamental"
    )
    technical_agent = importlib.import_module(
        f"{package}.agents.technical"
    )
    news_agent = importlib.import_module(
        f"{package}.agents.news"
    )
    risk_agent = importlib.import_module(
        f"{package}.agents.risk"
    )

    schemas = importlib.import_module(
        f"{package}.agents.schemas"
    )

    FundamentalInput = schemas.FundamentalInput
    FundamentalOutput = schemas.FundamentalOutput
    TechnicalOutput = schemas.TechnicalOutput
    NewsInput = schemas.NewsInput
    NewsOutput = schemas.NewsOutput

    query = request.ticker or request.company_name

    if not query:
        raise ValueError("A company name or ticker is required.")

    # Fetch market data once and share it across agents.
    pkg = market_data.fetch_market_data(
        query,
        request.market,
        request.period,
    )

    ohlcv = pkg["ohlcv"]
    profile = pkg.get("profile") or {}
    validation = pkg.get("validation") or {}

    if ohlcv is None or ohlcv.empty:
        raise ValueError(
            "Market data provider returned no usable price history."
        )

    currency = profile.get("currency") or ""

    # Collect news once.
    collected_news = news_sources.collect(
        pkg["symbol"],
        profile.get("name"),
        request.market,
        profile.get("website"),
    )

    # Fetch peer data only when peer tickers are supplied.
    peers = getattr(request, "peers", None) or []

    if peers:
        peer_data = market_data.fetch_peer_reference(peers)
    else:
        peer_data = []

    statements = pkg.get("statements") or {}

    fundamental_input = FundamentalInput(
        symbol=pkg["symbol"],
        currency=currency,
        latest_price=float(ohlcv["close"].iloc[-1]),
        shares_outstanding=profile.get("shares_outstanding"),
        income_statement=statements.get("income_statement") or {},
        balance_sheet=statements.get("balance_sheet") or {},
        cash_flow=statements.get("cash_flow") or {},
        provider_reference=pkg.get("provider_reference_ratios") or {},
        peers=peer_data,
    )

    news_input = NewsInput(
        symbol=pkg["symbol"],
        company_name=profile.get("name"),
        **collected_news,
    )

    # Individual agent runners.
    def run_fundamental(_inputs: dict):
        return fundamental_agent.run(fundamental_input)

    def run_technical(_inputs: dict):
        return technical_agent.run(ohlcv, currency)

    def run_news(_inputs: dict):
        return news_agent.run(news_input)

    def run_risk(inputs: dict):
        # Convert LangGraph dictionaries back into Pydantic models.
        fundamental_data = inputs.get("fundamental_result")
        technical_data = inputs.get("technical_result")
        news_data = inputs.get("news_result")

        fundamental_result = (
            FundamentalOutput.model_validate(fundamental_data)
            if fundamental_data
            else None
        )

        technical_result = (
            TechnicalOutput.model_validate(technical_data)
            if technical_data
            else None
        )

        news_result = (
            NewsOutput.model_validate(news_data)
            if news_data
            else None
        )

        return risk_agent.run(
            ohlcv,
            profile,
            validation,
            fundamental_result,
            technical_result,
            news_result,
        )

    return AgentRunners(
        fundamental=run_fundamental,
        technical=run_technical,
        news=run_news,
        risk=run_risk,
    )
