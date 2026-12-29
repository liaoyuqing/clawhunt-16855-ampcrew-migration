"""Shared helpers for the AmpCrew migration engine (stdlib only)."""
import hashlib
import json
import math

from . import AmpError


def canonical_json(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def canonical_hash(obj):
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


def camel_case(name):
    parts = str(name).split("_")
    return parts[0] + "".join(p[:1].upper() + p[1:] for p in parts[1:])


def is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def require_int(value, code, detail=""):
    if not is_int(value):
        raise AmpError(code, detail or "expected int")
    return value


def is_number(value):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value))


def require_number(value, code, detail=""):
    if not is_number(value):
        raise AmpError(code, detail or "expected number")
    return value


def round_half_up(value):
    """Round a number half-up to the nearest integer (non-negative inputs)."""
    return int(math.floor(value + 0.5))
