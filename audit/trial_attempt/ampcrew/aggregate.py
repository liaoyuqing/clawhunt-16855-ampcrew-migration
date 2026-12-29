"""Aggregate dispatch under feeder and transformer constraints."""
from . import AmpError
from .common import is_number


def _constraint_map(constraints, key):
    if not constraints:
        return {}
    if isinstance(constraints, dict):
        value = constraints.get(key)
    else:
        value = getattr(constraints, key, None)
    return value if isinstance(value, dict) else {}


def _normalized_units(units):
    ordered = []
    for unit in units or []:
        if not isinstance(unit, dict):
            raise AmpError("AGG_BAD_CAPACITY", "unit must be a dict")
        available = unit.get("available_kw", 0)
        if not is_number(available) or available < 0:
            raise AmpError("AGG_BAD_CAPACITY", str(available))
        ordered.append({"unit": unit, "available": available,
                        "region": unit.get("region", "R1"),
                        "feeder": unit.get("feeder"),
                        "unit_id": unit.get("unit_id"),
                        "priority": unit.get("priority", "primary")})
    return ordered


def available_capacity(units, constraints):
    region_totals = {}
    region_feeder = {}
    for item in _normalized_units(units):
        region = item["region"]
        region_totals[region] = region_totals.get(region, 0) + item["available"]
        feeder = item["feeder"]
        if feeder is not None:
            key = (region, feeder)
            region_feeder[key] = region_feeder.get(key, 0) + item["available"]
    region_caps = _constraint_map(constraints, "region_kw")
    feeder_caps = _constraint_map(constraints, "feeder_kw")
    result = {}
    for region, total in region_totals.items():
        value = total
        cap = region_caps.get(region)
        if cap is not None:
            value = min(value, cap)
        for (reg, feeder), feeder_total in region_feeder.items():
            if reg != region:
                continue
            limit = feeder_caps.get(feeder)
            if limit is None:
                continue
            excess = feeder_total - limit
            if excess > 0:
                value -= excess
        result[region] = max(0, value)
    return result


def _layer(unit):
    return 1 if unit.get("priority", "primary") == "primary" else 2


def _allocate(units, target_kw, constraints, feeder_used):
    feeder_caps = _constraint_map(constraints, "feeder_kw")
    items = _normalized_units(units)
    items.sort(key=lambda it: (-it["available"], it["unit_id"] if it["unit_id"] is not None else ""))
    allocated = []
    remaining = target_kw
    for item in items:
        if remaining <= 0:
            break
        available = item["available"]
        feeder = item["feeder"]
        take = min(available, remaining)
        limit = feeder_caps.get(feeder) if feeder is not None else None
        if limit is not None:
            used = feeder_used.get(feeder, 0)
            take = min(take, max(0, limit - used))
        if take <= 0:
            continue
        if feeder is not None and limit is not None:
            feeder_used[feeder] = feeder_used.get(feeder, 0) + take
        allocated.append({"unit_id": item["unit_id"], "kw": take, "layer": _layer(item["unit"])})
        remaining -= take
    allocated_kw = sum(entry["kw"] for entry in allocated)
    unserved = max(0, target_kw - allocated_kw)
    return allocated, allocated_kw, unserved


def dispatch_order(units, target_kw, constraints):
    allocated, allocated_kw, unserved = _allocate(units, target_kw, constraints, {})
    return {"allocated": allocated, "allocated_kw": allocated_kw, "unserved_kw": unserved}


def layered_dispatch(units, target_kw, constraints):
    units = list(units or [])
    primary = [u for u in units if u.get("priority", "primary") == "primary"]
    backup = [u for u in units if u.get("priority", "primary") != "primary"]
    feeder_used = {}
    layer1, a1, u1 = _allocate(primary, target_kw, constraints, feeder_used)
    layer2, a2, u2 = _allocate(backup, u1, constraints, feeder_used)
    for entry in layer1:
        entry["layer"] = 1
    for entry in layer2:
        entry["layer"] = 2
    return {"layers": [layer1, layer2], "allocated_kw": a1 + a2, "unserved_kw": u2}
