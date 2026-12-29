"""Suite 03 - baseline load: similar-day and regression methods, versioned with confidence bands."""
import math

from . import AmpError
from .common import canonical_hash

SLOTS = 96


def _is_weekend(weekday):
    return weekday >= 5


def _validate_days(days):
    for day in days:
        if len(day.get("load_kw", [])) != SLOTS:
            raise AmpError("BASELINE_BAD_DAY", str(day.get("day_id")))


def _band(values, spread):
    lower = [round(max(0.0, v - w), 1) for v, w in zip(values, spread)]
    upper = [round(v + w, 1) for v, w in zip(values, spread)]
    return lower, upper


def similar_day_baseline(days, target, top_k=3):
    """Average the top_k most similar same-type days (temperature distance, then day_id)."""
    _validate_days(days)
    candidates = [d for d in days if d["day_id"] != target["day_id"]
                  and _is_weekend(d["weekday"]) == _is_weekend(target["weekday"])]
    ranked = sorted(candidates, key=lambda d: (abs(d["temp_c"] - target["temp_c"]), d["day_id"]))
    chosen = ranked[:top_k]
    if not chosen:
        raise AmpError("BASELINE_NO_CANDIDATES", target["day_id"])
    values = []
    spread = []
    for i in range(SLOTS):
        pts = [d["load_kw"][i] for d in chosen]
        mean = sum(pts) / float(len(pts))
        var = sum((p - mean) ** 2 for p in pts) / float(len(pts))
        std = math.sqrt(var)
        values.append(round(mean, 1))
        spread.append(round(max(0.05 * mean, std), 1))
    lower, upper = _band(values, spread)
    return {"method": "similar_day", "day_ids": [d["day_id"] for d in chosen], "values": values,
            "lower": lower, "upper": upper, "confidence": round(1.0 - len(chosen) / (len(candidates) + 1.0), 2)}


def regression_baseline(days, target):
    """Per-slot ordinary least squares on temperature; band from residual standard deviation."""
    _validate_days(days)
    n = float(len(days))
    if len(days) < 2:
        raise AmpError("BASELINE_TOO_FEW_DAYS", str(len(days)))
    xs = [float(d["temp_c"]) for d in days]
    sx = sum(xs)
    sxx = sum(x * x for x in xs)
    denom = n * sxx - sx * sx
    values = []
    spread = []
    for i in range(SLOTS):
        ys = [float(d["load_kw"][i]) for d in days]
        sy = sum(ys)
        sxy = sum(x * y for x, y in zip(xs, ys))
        if denom == 0:
            slope = 0.0
            intercept = sy / n
        else:
            slope = (n * sxy - sx * sy) / denom
            intercept = (sy - slope * sx) / n
        pred = intercept + slope * float(target["temp_c"])
        resid = [y - (intercept + slope * x) for x, y in zip(xs, ys)]
        rstd = math.sqrt(sum(r * r for r in resid) / n)
        values.append(round(pred, 1))
        spread.append(round(max(0.05 * max(pred, 0.0), rstd), 1))
    lower, upper = _band(values, spread)
    return {"method": "regression", "values": values, "lower": lower, "upper": upper,
            "slope_mean": round(sum(values) / SLOTS - sum(d["load_kw"][0] for d in days) / n, 1)}


class BaselineBook:
    """Append-only baseline publication ledger: each method is a separate numbered version."""

    def __init__(self):
        self._versions = []

    def publish(self, result):
        if result.get("method") not in ("similar_day", "regression"):
            raise AmpError("BASELINE_BAD_METHOD", str(result.get("method")))
        if len(result.get("values", [])) != SLOTS:
            raise AmpError("BASELINE_BAD_LENGTH", "values")
        for key in ("lower", "upper"):
            if len(result.get(key, [])) != SLOTS:
                raise AmpError("BASELINE_BAD_LENGTH", key)
        stored = {k: (list(v) if isinstance(v, list) else v) for k, v in result.items()}
        stored["version"] = len(self._versions) + 1
        stored["digest"] = canonical_hash(stored)
        self._versions.append(stored)
        return stored["version"]

    def get(self, version):
        for item in self._versions:
            if item["version"] == version:
                return dict(item)
        raise AmpError("BASELINE_NOT_FOUND", str(version))

    def latest(self, method=None):
        for item in reversed(self._versions):
            if method is None or item["method"] == method:
                return dict(item)
        raise AmpError("BASELINE_NOT_FOUND", str(method))

    def versions(self):
        return [v["version"] for v in self._versions]
