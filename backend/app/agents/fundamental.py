from .llm import explain
from .schemas import FundamentalInput, FundamentalOutput


def _pick(period: dict, *names):
    for n in names:
        v = period.get(n)
        if v is not None:
            return v
    return None


def _div(a, b):
    return None if a is None or b in (None, 0) else a / b


def _r(x, n=4):
    return None if x is None else round(float(x), n)


def run(inp: FundamentalInput) -> FundamentalOutput:
    inc = dict(sorted(inp.income_statement.items(), reverse=True))
    bal = dict(sorted(inp.balance_sheet.items(), reverse=True))
    cf = dict(sorted(inp.cash_flow.items(), reverse=True))
    limits: list[str] = []
    if not inc:
        limits.append("Income statement unavailable: revenue, earnings and margins cannot be analysed.")
    if not bal:
        limits.append("Balance sheet unavailable: debt, ROE and P/B cannot be calculated.")
    if not cf:
        limits.append("Cash flow statement unavailable.")
    if not inc and not bal:
        return FundamentalOutput(status="failed", summary="No financial statements were available for this company.",
                                 data_limitations=limits)

    # Per-period history (historical comparison)
    history = []
    for period, row in inc.items():
        rev = _pick(row, "Total Revenue", "Operating Revenue")
        ni = _pick(row, "Net Income", "Net Income Common Stockholders")
        history.append({"period": period, "revenue": rev, "net_income": ni,
                        "gross_margin": _r(_div(_pick(row, "Gross Profit"), rev)),
                        "operating_margin": _r(_div(_pick(row, "Operating Income"), rev)),
                        "net_margin": _r(_div(ni, rev)),
                        "total_debt": _pick(bal.get(period, {}), "Total Debt"),
                        "operating_cash_flow": _pick(cf.get(period, {}), "Operating Cash Flow"),
                        "free_cash_flow": _pick(cf.get(period, {}), "Free Cash Flow"),
                        "operating_expense": _pick(row, "Operating Expense", "Total Expenses")})
    for i, h in enumerate(history):  # YoY growth vs the next-older period
        if i + 1 < len(history):
            for k in ("revenue", "net_income"):
                prev = history[i + 1][k]
                h[f"{k}_growth"] = _r(_div(h[k] - prev, abs(prev))) if h[k] is not None and prev else None
    latest_inc = inc[next(iter(inc))] if inc else {}
    latest_bal = bal[next(iter(bal))] if bal else {}
    latest_cf = cf[next(iter(cf))] if cf else {}
    h0 = history[0] if history else {}

    equity = _pick(latest_bal, "Stockholders Equity", "Common Stock Equity", "Total Equity Gross Minority Interest")
    debt = _pick(latest_bal, "Total Debt")
    shares = inp.shares_outstanding or _pick(latest_bal, "Ordinary Shares Number", "Share Issued")
    eps = _pick(latest_inc, "Diluted EPS", "Basic EPS")
    ni = h0.get("net_income")
    price = inp.latest_price
    bvps = _div(equity, shares) if equity and equity > 0 else None

    metrics = {
        "revenue": h0.get("revenue"), "net_income": ni,
        "revenue_growth_yoy": h0.get("revenue_growth"), "net_income_growth_yoy": h0.get("net_income_growth"),
        "gross_margin": h0.get("gross_margin"), "operating_margin": h0.get("operating_margin"),
        "net_margin": h0.get("net_margin"),
        "debt_to_equity": _r(_div(debt, equity)) if equity and equity > 0 else None,
        "current_ratio": _r(_div(_pick(latest_bal, "Current Assets"), _pick(latest_bal, "Current Liabilities"))),
        "roe": _r(_div(ni, equity)) if equity and equity > 0 else None,
        "eps": _r(eps),
        "pe": _r(_div(price, eps)) if eps and eps > 0 and price else None,
        "pb": _r(_div(price, bvps)) if bvps and price else None,
        "free_cash_flow": _pick(latest_cf, "Free Cash Flow"),
        "operating_cash_flow": _pick(latest_cf, "Operating Cash Flow"),
    }
    # Explain why a ratio is missing instead of silently omitting it
    eps_neg = eps is not None and eps <= 0
    eq_neg = equity is not None and equity <= 0
    if eps_neg:
        limits.append("P/E not meaningful: EPS is zero or negative.")
    if eq_neg:
        limits.append("ROE, P/B and debt-to-equity not meaningful: shareholder equity is zero or negative.")
    for k, why, skip in [("pe", "EPS or price", eps_neg), ("pb", "equity, share count or price", eq_neg),
                         ("roe", "net income or equity", eq_neg), ("debt_to_equity", "debt or equity", eq_neg)]:
        if metrics[k] is None and not skip:
            limits.append(f"{k} could not be calculated: missing {why}.")
    if len(history) < 2:
        limits.append("Fewer than two annual periods available: growth comparison is limited.")
    limits.append("Ratios use the latest ANNUAL statements (not trailing-twelve-month figures).")

    # Cross-check with the provider's own ratios (independent reference)
    ref = inp.provider_reference
    ref_map = {"pe": ref.get("trailingPE"), "pb": ref.get("priceToBook"), "roe": ref.get("returnOnEquity")}
    reference_check = {}
    for k, rv in ref_map.items():
        mine = metrics.get(k)
        if mine is not None and rv:
            reference_check[k] = {"calculated": mine, "provider": _r(rv), "difference_pct": _r((mine - rv) / abs(rv) * 100, 2)}

    # Peer comparison (only when peers were supplied and have data)
    peers = []
    for p in inp.peers:
        peers.append({k: _r(p.get(k)) if k != "symbol" and k != "name" else p.get(k)
                      for k in ("symbol", "name", "pe", "pb", "roe", "debt_to_equity")})
    if not peers:
        limits.append("Peer comparison unavailable: no peer tickers were supplied.")

    # Rule-based assessment (thresholds are simple, documented heuristics - not investment advice)
    notes, score, counted = [], 0, 0
    g = metrics["revenue_growth_yoy"]
    if g is not None:
        counted += 1; score += 1 if g > 0 else -1
        notes.append(f"Revenue {'grew' if g > 0 else 'fell'} {abs(g):.1%} year over year.")
    nm = metrics["net_margin"]
    if nm is not None:
        counted += 1; score += 1 if nm > 0.10 else -1 if nm < 0.03 else 0
        notes.append(f"Net margin is {nm:.1%}.")
    de = metrics["debt_to_equity"]
    if de is not None:
        counted += 1; score += 1 if de < 1 else -1 if de > 2 else 0
        notes.append(f"Debt-to-equity is {de:.2f}.")
    roe = metrics["roe"]
    if roe is not None:
        counted += 1; score += 1 if roe > 0.15 else -1 if roe < 0.05 else 0
        notes.append(f"Return on equity is {roe:.1%}.")
    view = "insufficient_data" if counted < 2 else "strong" if score >= 2 else "weak" if score <= -2 else "mixed"

    fallback = " ".join(notes) + f" Overall the available data points to a {view.replace('_', ' ')} financial position." \
        if notes else "Too little financial data was available to assess this company."
    text, src = explain("fundamental", {"metrics": metrics, "history": history, "view": view,
                                        "limitations": limits}, fallback)
    return FundamentalOutput(status="partial" if len(limits) > 1 else "success", summary=text, explanation_source=src,
                             metrics=metrics, history=history, peer_comparison=peers, reference_check=reference_check,
                             assessment=notes, view=view, data_limitations=limits)
