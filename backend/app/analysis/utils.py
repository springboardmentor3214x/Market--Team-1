import math
from datetime import date, datetime

import numpy as np
import pandas as pd


def series_to_list(s, ndigits=4):
    """pandas Series -> JSON-safe list (NaN becomes None)."""
    return [None if pd.isna(v) else round(float(v), ndigits) for v in s]


def last_valid(s, ndigits=4):
    s = s.dropna()
    return None if s.empty else round(float(s.iloc[-1]), ndigits)


def jsonable(obj):
    """Recursively convert numpy / pandas / datetime values so they can be stored as JSON."""
    if isinstance(obj, dict):
        return {str(k): jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [jsonable(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        f = float(obj)
        return None if math.isnan(f) or math.isinf(f) else f
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, (datetime, date, pd.Timestamp)):
        return obj.isoformat()
    return obj
