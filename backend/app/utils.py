import math
from datetime import date, datetime
import numpy as np


def clean(obj):
    """Recursively make a structure JSON-safe: NaN/inf -> None, numpy -> python, dates -> ISO strings."""
    if isinstance(obj, dict):
        return {str(k): clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [clean(v) for v in obj]
    if isinstance(obj, (np.floating, float)):
        f = float(obj)
        return None if math.isnan(f) or math.isinf(f) else f
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    return obj
