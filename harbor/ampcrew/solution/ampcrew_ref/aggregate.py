"""Suite 06 - aggregate dispatch: feeder/transformer constraints, layered dispatch orders."""
from . import AmpError


def available_capacity(units, constraints):
    """Compute deliverable capacity per region under transformer and feeder limits."""
    by_region = {}
    for unit in units:
        region = unit["region"]
        cap = unit.get("available_kw", 0)
        if cap < 0:
            raise AmpError("AGG_BAD_CAPACITY", unit.get("unit_id"))
        by_region.setdefault(region, []).append(unit)
    result = {}
    for region, items in by_region.items():
        total = sum(u.get("available_kw", 0) for u in items)
        limit = constraints.get("region_kw", {}).get(region)
        if limit is not None:
            total = min(total, limit)
        feeders = {}
        for u in items:
            feeders.setdefault(u.get("feeder"), []).append(u.get("available_kw", 0))
        for feeder, caps in feeders.items():
            fl = constraints.get("feeder_kw", {}).get(feeder)
            if fl is not None and sum(caps) > fl:
                total -= sum(caps) - fl
        result[region] = max(0, total)
    return result


def dispatch_order(units, target_kw, constraints):
    """Allocate target_kw across units, respecting per-feeder limits, largest capacity first."""
    if target_kw <= 0:
        return {"allocated": [], "allocated_kw": 0, "unserved_kw": target_kw}
    ranked = sorted(units, key=lambda u: (-u.get("available_kw", 0), u.get("unit_id", "")))
    feeder_used = {}
    allocated = []
    remaining = target_kw
    for unit in ranked:
        if remaining <= 0:
            break
        feeder = unit.get("feeder")
        limit = constraints.get("feeder_kw", {}).get(feeder)
        used = feeder_used.get(feeder, 0)
        can = unit.get("available_kw", 0)
        if limit is not None:
            can = min(can, max(0, limit - used))
        take = min(can, remaining)
        if take <= 0:
            continue
        allocated.append({"unit_id": unit["unit_id"], "kw": take, "layer": 1 if tier_is_primary(unit) else 2})
        feeder_used[feeder] = used + take
        remaining -= take
    return {"allocated": allocated, "allocated_kw": target_kw - remaining, "unserved_kw": remaining}


def tier_is_primary(unit):
    return unit.get("priority", "primary") == "primary"


def layered_dispatch(units, target_kw, constraints):
    """Layer 1 = primary units, then layer 2 = backup units for the remainder."""
    primary = [u for u in units if tier_is_primary(u)]
    backup = [u for u in units if not tier_is_primary(u)]
    first = dispatch_order(primary, target_kw, constraints)
    left = first["unserved_kw"]
    second = dispatch_order(backup, left, constraints) if left else {"allocated": [], "allocated_kw": 0, "unserved_kw": 0}
    for item in second["allocated"]:
        item["layer"] = 2
    return {"layers": [first["allocated"], second["allocated"]],
            "allocated_kw": first["allocated_kw"] + second["allocated_kw"],
            "unserved_kw": second["unserved_kw"]}
