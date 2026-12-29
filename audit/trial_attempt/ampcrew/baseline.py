"""Baseline load estimation: similar-day and regression methods."""
import copy
import math

from . import AmpError
from .common import canonical_hash

VALID_METHODS = ("similar_day", "regression")


def _validate_day(day):
    if not isinstance(day, dict):
        raise AmpError("BASELINE_BAD_DAY", "day must be a dict")
    for key in ("day_id", "weekday", "temp_c", "load_kw"):
        if key not in day:
            raise AmpError("BASELINE_BAD_DAY", "missing %s" % key)
    load = day["load_kw"]
    if not isinstance(load, (list, tuple)) or len(load) != 96:
        raise AmpError("BASELINE_BAD_DAY", "load_kw must have 96 slots")


def _validate_target(target, keys=("day_id", "weekday", "temp_c")):
    if not isinstance(target, dict):
        raise AmpError("BASELINE_BAD_DAY", "target must be a dict")
    for key in keys:
        if key not in target:
            raise AmpError("BASELINE_BAD_DAY", "missing target %s" % key)


def similar_day_baseline(days, target, top_k=3):
    days = list(days or [])
    for day in days:
        _validate_day(day)
    _validate_target(target)
    target_weekend = target["weekday"] >= 5
    candidates = [d for d in days
                  if d["day_id"] != target["day_id"]
                  and (d["weekday"] >= 5) == target_weekend]
    if not candidates:
        raise AmpError("BASELINE_NO_CANDIDATES")
    ranked = sorted(candidates, key=lambda d: (abs(d["temp_c"] - target["temp_c"]), d["day_id"]))
    if isinstance(top_k, int) and not isinstance(top_k, bool) and top_k > 0:
        chosen = ranked[:top_k]
    else:
        chosen = []
    if not chosen:
        raise AmpError("BASELINE_NO_CANDIDATES")
    values, lower, upper = [], [], []
    for slot in range(96):
        column = [float(d["load_kw"][slot]) for d in chosen]
        mean = sum(column) / len(column)
        variance = sum((x - mean) ** 2 for x in column) / len(column)
        std = math.sqrt(variance)
        spread = max(0.05 * mean, std)
        values.append(mean)
        lower.append(round(max(0.0, mean - spread), 1))
        upper.append(round(mean + spread, 1))
    confidence = round(1 - len(chosen) / (len(candidates) + 1), 2)
    return {"method": "similar_day", "day_ids": [d["day_id"] for d in chosen],
            "values": values, "lower": lower, "upper": upper, "confidence": confidence}


def _ols(xs, ys):
    n = len(xs)
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    var_x = sum((x - mean_x) ** 2 for x in xs)
    if var_x == 0:
        return 0.0, mean_y
    cov = sum((xs[i] - mean_x) * (ys[i] - mean_y) for i in range(n))
    slope = cov / var_x
    intercept = mean_y - slope * mean_x
    return slope, intercept


def regression_baseline(days, target):
    days = list(days or [])
    if len(days) < 2:
        raise AmpError("BASELINE_TOO_FEW_DAYS")
    for day in days:
        _validate_day(day)
    _validate_target(target, keys=("temp_c",))
    xs = [float(d["temp_c"]) for d in days]
    target_x = float(target["temp_c"])
    values, lower, upper = [], [], []
    for slot in range(96):
        ys = [float(d["load_kw"][slot]) for d in days]
        slope, intercept = _ols(xs, ys)
        pred = intercept + slope * target_x
        residuals = [ys[i] - (intercept + slope * xs[i]) for i in range(len(xs))]
        resid_std = math.sqrt(sum(r * r for r in residuals) / len(residuals))
        spread = max(0.05 * abs(pred), resid_std)
        values.append(pred)
        lower.append(round(max(0.0, pred - spread), 1))
        upper.append(round(pred + spread, 1))
    return {"method": "regression", "values": values, "lower": lower, "upper": upper}


class BaselineBook:
    def __init__(self):
        self._published = {}

    def publish(self, result):
        if not isinstance(result, dict):
            raise AmpError("BASELINE_BAD_METHOD")
        method = result.get("method")
        if method not in VALID_METHODS:
            raise AmpError("BASELINE_BAD_METHOD", str(method))
        for key in ("values", "lower", "upper"):
            seq = result.get(key)
            if not isinstance(seq, (list, tuple)) or len(seq) != 96:
                raise AmpError("BASELINE_BAD_LENGTH", key)
        version = len(self._published) + 1
        stored = copy.deepcopy(result)
        stored["version"] = version
        stored["digest"] = canonical_hash(stored)
        self._published[version] = stored
        return version

    def get(self, version):
        if version not in self._published:
            raise AmpError("BASELINE_NOT_FOUND", str(version))
        return copy.deepcopy(self._published[version])

    def latest(self, method=None):
        candidates = [v for v, rec in self._published.items()
                      if method is None or rec.get("method") == method]
        if not candidates:
            raise AmpError("BASELINE_NOT_FOUND", str(method))
        return copy.deepcopy(self._published[max(candidates)])

    def versions(self):
        return sorted(self._published)
