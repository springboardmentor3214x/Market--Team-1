"""Module 2 - OHLCV data validation.

Policy (documented so results are reproducible):
  * invalid dates / non-numeric values -> coerced to NaN, then handled as missing
  * rows with any missing Open/High/Low/Close -> dropped (we never impute prices; that would fabricate data)
  * missing Volume -> row kept, volume left empty, issue reported
  * duplicate dates -> keep the last record for that date
  * High < Low, non-positive prices, negative volume -> row dropped
  * Open/Close outside the High-Low range -> row kept but flagged (can happen on adjusted-price bases)
"""
import pandas as pd

PRICE_COLS = ["open", "high", "low", "close"]


def validate_ohlcv(raw: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    report = {"rows_received": int(len(raw)), "issues": [], "counts": {}}
    counts = report["counts"]
    df = raw.copy()
    if "Date" not in df.columns and "date" not in df.columns:
        df = df.reset_index()
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]
    if "datetime" in df.columns:
        df = df.rename(columns={"datetime": "date"})
    missing_cols = [c for c in PRICE_COLS + ["volume", "date"] if c not in df.columns]
    if missing_cols:
        raise ValueError(f"Dataset is missing required columns: {missing_cols}")
    df = df[["date"] + PRICE_COLS + ["volume"]]

    # 1. dates
    dates = pd.to_datetime(df["date"], errors="coerce")
    if getattr(dates.dt, "tz", None) is not None:
        dates = dates.dt.tz_localize(None)  # keep exchange-local calendar date
    df["date"] = dates.dt.normalize()
    bad_dates = int(df["date"].isna().sum())
    counts["invalid_dates"] = bad_dates
    df = df.dropna(subset=["date"])

    # 2. numeric coercion
    non_numeric = 0
    for c in PRICE_COLS + ["volume"]:
        coerced = pd.to_numeric(df[c], errors="coerce")
        non_numeric += int((coerced.isna() & df[c].notna()).sum())
        df[c] = coerced
    counts["non_numeric_values"] = non_numeric

    # 3. missing values
    miss = df[PRICE_COLS].isna().any(axis=1)
    counts["rows_missing_price"] = int(miss.sum())
    counts["missing_by_column"] = {c: int(df[c].isna().sum()) for c in PRICE_COLS + ["volume"]}
    df = df[~miss]
    counts["rows_missing_volume"] = int(df["volume"].isna().sum())

    # 4. duplicate dates
    dup = df.duplicated("date", keep="last")
    counts["duplicate_dates_removed"] = int(dup.sum())
    df = df[~dup]

    # 5. logical consistency
    bad_range = df["high"] < df["low"]
    non_positive = (df[PRICE_COLS] <= 0).any(axis=1)
    neg_vol = df["volume"] < 0
    drop = bad_range | non_positive | neg_vol
    counts["high_below_low"] = int(bad_range.sum())
    counts["non_positive_prices"] = int(non_positive.sum())
    counts["negative_volume"] = int(neg_vol.sum())
    df = df[~drop]
    tol = df["high"] * 1e-6
    outside = (
        (df["open"] > df["high"] + tol) | (df["open"] < df["low"] - tol)
        | (df["close"] > df["high"] + tol) | (df["close"] < df["low"] - tol)
    )
    counts["open_close_outside_range_flagged"] = int(outside.sum())
    report["flagged_dates"] = [d.date().isoformat() for d in df.loc[outside, "date"]][:20]

    df = df.sort_values("date").set_index("date")
    report["rows_after_validation"] = int(len(df))
    messages = {
        "invalid_dates": "rows with unreadable dates were dropped",
        "non_numeric_values": "non-numeric values were treated as missing",
        "rows_missing_price": "rows with missing O/H/L/C were dropped (no imputation)",
        "rows_missing_volume": "rows kept with missing volume",
        "duplicate_dates_removed": "duplicate trading dates removed (last record kept)",
        "high_below_low": "rows with High < Low dropped",
        "non_positive_prices": "rows with non-positive prices dropped",
        "negative_volume": "rows with negative volume dropped",
        "open_close_outside_range_flagged": "rows where Open/Close fall outside High-Low were flagged but kept",
    }
    for k, msg in messages.items():
        if counts.get(k):
            report["issues"].append(f"{counts[k]} {msg}")
    report["is_usable"] = len(df) >= 2
    if not report["is_usable"]:
        report["issues"].append("Fewer than 2 valid rows remain; analysis is not possible")
    return df, report
