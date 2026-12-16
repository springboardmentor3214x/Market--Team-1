
from app.services.market_data_client import fetch_stock_history

from app.services.indicators import (
    calculate_sma,
    calculate_ema,
    calculate_rsi,
    calculate_macd,
    calculate_historical_volatility,
)

from app.services.signals import generate_signals
from app.services.conditions import detect_technical_conditions


def run_technical_analysis(
    symbol: str,
    market: str = "NSE",
    period: str = "1Y"
) -> dict:
    """
    Run the complete technical analysis workflow.

    1. Fetch real historical data from Module 2.
    2. Preserve data validation and source metadata.
    3. Calculate SMA, EMA, RSI, MACD and volatility.
    4. Generate technical signals.
    5. Detect technical conditions.
    6. Return a structured analysis result.
    """

    # Step 1: Fetch real historical data
    df = fetch_stock_history(symbol, market, period)

    # Step 2: Validate minimum records
    if len(df) < 30:
        raise ValueError(
            "Insufficient historical data for technical analysis."
        )

    close = df["close"]

    # Step 3: Calculate Simple Moving Averages
    df["SMA_5"] = calculate_sma(close, 5)
    df["SMA_20"] = calculate_sma(close, 20)
    df["SMA_50"] = calculate_sma(close, 50)

    # Step 4: Calculate Exponential Moving Averages
    df["EMA_12"] = calculate_ema(close, 12)
    df["EMA_20"] = calculate_ema(close, 20)
    df["EMA_26"] = calculate_ema(close, 26)

    # Step 5: Calculate RSI
    df["RSI_14"] = calculate_rsi(close, 14)

    # Step 6: Calculate MACD
    macd = calculate_macd(close)

    saved_attrs = df.attrs.copy()
    df = df.join(macd)
    df.attrs.update(saved_attrs)

    # Step 7: Calculate historical volatility
    df["Volatility"] = calculate_historical_volatility(
        close, 20
    )

    # Step 8: Generate technical signals
    signals = generate_signals(df)

    # Step 9: Detect technical conditions
    conditions = detect_technical_conditions(df)

    # Step 10: Prepare latest indicator values
    latest = df.iloc[-1]

    def safe_round(value, digits=2):
        if value is None or not __import__("math").isfinite(float(value)):
            return None
        return round(float(value), digits)

    indicators = {
        "close": safe_round(latest["close"]),
        "sma_5": safe_round(latest["SMA_5"]),
        "sma_20": safe_round(latest["SMA_20"]),
        "sma_50": safe_round(latest["SMA_50"]),
        "ema_12": safe_round(latest["EMA_12"]),
        "ema_20": safe_round(latest["EMA_20"]),
        "ema_26": safe_round(latest["EMA_26"]),
        "rsi_14": safe_round(latest["RSI_14"]),
        "macd": safe_round(latest["macd"], 4),
        "macd_signal": safe_round(latest["signal"], 4),
        "macd_histogram": safe_round(latest["histogram"], 4),
        "historical_volatility": safe_round(
            latest["Volatility"], 4
        )
    }

    # Step 11: Extract Module 2 validation information
    validation = df.attrs.get("validation", {})
    metadata = df.attrs.get("metadata", {})

    data_quality = {
        "validation_status": validation.get("status", "unknown"),
        "rows_received": validation.get("rows_received", len(df)),
        "rows_valid": validation.get("rows_valid", len(df)),
        "rows_removed": validation.get("rows_removed", 0),
        "issue_count": validation.get("issue_count", 0),
        "issues": validation.get("issues", []),
        "data_source": metadata.get("source", "unknown"),
        "source_url": metadata.get("source_url"),
        "retrieved_at": metadata.get("retrieved_at"),
    }

    # Step 12: Return complete analysis
    return {
        "symbol": str(df.attrs.get("symbol", symbol)),
        "market": df.attrs.get("market", market),
        "period": df.attrs.get("period", period),
        "latest_date": str(latest["date"].date()),
        "records_analyzed": len(df),
        "indicators": indicators,
        "signals": signals,
        "technical_conditions": conditions,
        "data_quality": data_quality,
        "analysis_status": "completed"
    }
