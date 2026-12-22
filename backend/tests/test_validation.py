import pandas as pd

from app.services.market_data import to_symbol, validate_prices


def test_validate_prices_cleans_and_reports():
    df = pd.DataFrame({
        "Date": ["2026-01-02", "2026-01-01", "2026-01-02", "2026-01-05", "2026-01-06"],
        "Open": [10, 10, 10, None, 10], "High": [11, 11, 11, 11, 9], "Low": [9, 9, 9, 9, 10],
        "Close": [10, 10, 10.5, 10, 10], "Volume": [1, 1, 1, 1, 1]})
    clean, issues = validate_prices(df)
    assert list(clean["Date"].dt.strftime("%Y-%m-%d")) == ["2026-01-01", "2026-01-02"]
    assert any("duplicate" in i for i in issues) and any("missing" in i for i in issues)
    assert any("inconsistent" in i for i in issues)


def test_symbol_mapping():
    assert to_symbol("infy", "NSE") == "INFY.NS" and to_symbol("INFY", "BSE") == "INFY.BO"
    assert to_symbol("AAPL", "US") == "AAPL" and to_symbol("INFY.NS", "NSE") == "INFY.NS"
