"""Fundamental Analysis Agent. All numbers are calculated in Python from collected data."""
from typing import List, Optional


def _div(a, b):
    try:
        if a is None or b is None or b == 0:
            return None
        return a / b
    except TypeError:
        return None


def _pct(x):
    return None if x is None else f"{x * 100:.1f}%"


def compute_ratios(fin: dict) -> dict:
    """P/E, P/B, ROE, debt/equity, margins, growth. Returns None for anything not computable."""
    inc, bal = fin.get("income") or [], fin.get("balance") or []
    price, eps, bvps = fin.get("price"), fin.get("eps"), fin.get("book_value_per_share")
    cur_i = inc[0] if inc else {}
    prev_i = inc[1] if len(inc) > 1 else {}
    cur_b = bal[0] if bal else {}
    prev_b = bal[1] if len(bal) > 1 else {}
    cf = fin.get("cashflow") or []

    def change(a, b):
        return _div(None if a is None or b is None else a - b, None if b is None else abs(b))

    def growth(key):
        return change(cur_i.get(key), prev_i.get(key))

    return {
        "pe_ratio": _div(price, eps) if (eps is not None and eps > 0) else None,
        "pb_ratio": _div(price, bvps) if (bvps is not None and bvps > 0) else None,
        "roe": _div(cur_i.get("net_income"), cur_b.get("equity")) if (cur_b.get("equity") or 0) > 0 else None,
        "net_margin": _div(cur_i.get("net_income"), cur_i.get("revenue")),
        "debt_to_equity": _div(cur_b.get("total_debt"), cur_b.get("equity")) if (cur_b.get("equity") or 0) > 0 else None,
        "revenue_growth_yoy": growth("revenue"),
        "net_income_growth_yoy": growth("net_income"),
        "operating_expense_growth_yoy": growth("operating_expense"),
        "debt_growth_yoy": change(cur_b.get("total_debt"), prev_b.get("total_debt")),
        "operating_cash_flow_change": change(cf[0].get("operating_cash_flow") if cf else None,
                                             cf[1].get("operating_cash_flow") if len(cf) > 1 else None),
    }


def run_fundamental_analysis(fin: dict, ticker: str, peers: Optional[List[dict]] = None) -> dict:
    if not fin:
        raise ValueError("No financial data available for this company.")
    metrics = compute_ratios(fin)
    inc, bal = fin.get("income") or [], fin.get("balance") or []

    issues, flags, notes = [], [], []
    for key, label in (("price", "current price"), ("eps", "trailing EPS"), ("book_value_per_share", "book value per share")):
        if fin.get(key) is None:
            issues.append(f"Missing {label}.")
    if not inc:
        issues.append("Income statement data unavailable.")
    if not bal:
        issues.append("Balance sheet data unavailable.")
    if fin.get("eps") is not None and fin["eps"] <= 0:
        notes.append("Trailing EPS is zero or negative, so P/E is not meaningful.")
        flags.append({"flag": "negative_earnings", "severity": "high"})
    if fin.get("book_value_per_share") is not None and fin["book_value_per_share"] <= 0:
        notes.append("Book value is zero or negative, so P/B is not meaningful.")
    for row in inc:
        if row.get("revenue") is not None and row["revenue"] <= 0:
            issues.append(f"Non-positive revenue reported for {row.get('period')}.")
        if None not in (row.get("revenue"), row.get("net_income")) and row["net_income"] > row["revenue"] > 0:
            issues.append(f"Net income exceeds revenue for {row.get('period')} (possible data inconsistency).")
    for row in bal:
        if row.get("equity") is not None and row["equity"] <= 0:
            issues.append(f"Non-positive shareholder equity for {row.get('period')}; ROE and debt/equity not computed.")

    if metrics["net_income_growth_yoy"] is not None and metrics["net_income_growth_yoy"] < 0:
        flags.append({"flag": "declining_profitability", "severity": "medium"})
    if metrics["revenue_growth_yoy"] is not None and metrics["revenue_growth_yoy"] < 0:
        flags.append({"flag": "revenue_decline", "severity": "medium"})
    if metrics["debt_to_equity"] is not None and metrics["debt_to_equity"] > 2:
        flags.append({"flag": "high_leverage", "severity": "medium"})
    if metrics["debt_growth_yoy"] is not None and metrics["debt_growth_yoy"] > 0:
        flags.append({"flag": "increasing_debt", "severity": "medium"})
    if (metrics["operating_expense_growth_yoy"] is not None and metrics["operating_expense_growth_yoy"] > 0
            and (metrics["revenue_growth_yoy"] is None or metrics["operating_expense_growth_yoy"] > metrics["revenue_growth_yoy"])):
        flags.append({"flag": "rising_expenses", "severity": "low"})
    if metrics["operating_cash_flow_change"] is not None and metrics["operating_cash_flow_change"] < 0:
        flags.append({"flag": "reduced_cash_flow", "severity": "medium"})
    if not (fin.get("cashflow") or []):
        issues.append("Cash flow statement unavailable; cash-flow risk cannot be assessed.")

    history = []
    for row in inc:
        history.append({"period": row.get("period"), "revenue": row.get("revenue"), "net_income": row.get("net_income"),
                        "net_margin": _div(row.get("net_income"), row.get("revenue"))})

    peer_comparison = None
    if peers:
        peer_comparison = [{"ticker": p.get("ticker"), "pe_ratio": compute_ratios(p).get("pe_ratio"),
                            "pb_ratio": compute_ratios(p).get("pb_ratio"), "roe": compute_ratios(p).get("roe")}
                           for p in peers]
    else:
        notes.append("Peer comparison not performed: no comparable peer data supplied.")

    parts = []
    if metrics["revenue_growth_yoy"] is not None:
        parts.append(f"Revenue changed {_pct(metrics['revenue_growth_yoy'])} year over year.")
    if metrics["net_income_growth_yoy"] is not None:
        parts.append(f"Net income changed {_pct(metrics['net_income_growth_yoy'])}.")
    if metrics["net_margin"] is not None:
        parts.append(f"Net margin is {_pct(metrics['net_margin'])}.")
    if metrics["debt_to_equity"] is not None:
        parts.append(f"Debt-to-equity is {metrics['debt_to_equity']:.2f}.")
    if metrics["pe_ratio"] is not None:
        parts.append(f"P/E is {metrics['pe_ratio']:.1f}.")
    if metrics["pb_ratio"] is not None:
        parts.append(f"P/B is {metrics['pb_ratio']:.2f}.")
    if metrics["roe"] is not None:
        parts.append(f"ROE is {_pct(metrics['roe'])}.")
    explanation = " ".join(parts) if parts else "Insufficient financial data to summarise performance."
    if issues:
        explanation += " Data gaps: " + "; ".join(issues[:3]) + ("..." if len(issues) > 3 else "")

    return {
        "ticker": ticker, "company": fin.get("name"), "sector": fin.get("sector"), "currency": fin.get("currency"),
        "latest_period": inc[0].get("period") if inc else None,
        "metrics": metrics, "history": history, "flags": flags, "data_issues": issues,
        "peer_comparison": peer_comparison, "explanation": explanation, "notes": notes,
    }
