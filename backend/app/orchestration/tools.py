"""The actions the Supervisor can take. Kept separate from the graph so tests can swap any of them."""
from dataclasses import dataclass
from typing import Callable
from ..agents import fundamental, news, risk, technical
from ..agents.schemas import FundamentalInput, NewsInput
from ..services import market_data as md, news_sources


@dataclass
class Toolbox:
    fetch_data: Callable      # (query, market, period) -> package dict
    fundamental: Callable     # (pkg, peers) -> FundamentalOutput
    technical: Callable       # (pkg) -> TechnicalOutput
    news: Callable            # (pkg) -> (NewsOutput, raw collection dict)
    risk: Callable            # (pkg, outputs_so_far) -> RiskOutput


def default_toolbox() -> Toolbox:
    # Functions are looked up at call time so patched/stubbed providers are respected.
    def fetch(q, m, p):
        return md.fetch_market_data(q, m, p)

    def fund(pkg, peers):
        prof, st = pkg["profile"], pkg["statements"]
        return fundamental.run(FundamentalInput(
            symbol=pkg["symbol"], currency=prof["currency"], latest_price=float(pkg["ohlcv"]["close"].iloc[-1]),
            shares_outstanding=prof.get("shares_outstanding"), income_statement=st["income_statement"],
            balance_sheet=st["balance_sheet"], cash_flow=st["cash_flow"], provider_reference=pkg["provider_reference_ratios"],
            peers=md.fetch_peer_reference(peers) if peers else []))

    def tech(pkg):
        return technical.run(pkg["ohlcv"], pkg["profile"]["currency"], pkg["symbol"])

    def news_(pkg):
        prof = pkg["profile"]
        got = news_sources.collect(pkg["symbol"], prof.get("name"), pkg["market"], prof.get("website"))
        return news.run(NewsInput(symbol=pkg["symbol"], company_name=prof.get("name"), **got)), got

    def risk_(pkg, outs):
        return risk.run(pkg["ohlcv"], pkg["profile"], pkg["validation"], outs.get("fundamental"), outs.get("technical"),
                        outs.get("news"), period=pkg["period"], symbol=pkg["symbol"])
    return Toolbox(fetch, fund, tech, news_, risk_)
