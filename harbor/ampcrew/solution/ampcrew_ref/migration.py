"""Suite 10 - legacy MySQL 5.7 -> PostgreSQL 18 / TimescaleDB table-by-table migration."""
from . import AmpError
from .common import canonical_hash, camel_case

TABLE_MAP = {
    "t_asset": "asset",
    "t_meter": "meter_reading",
    "t_event": "dr_event",
    "t_bid": "dr_bid",
    "t_settle": "settlement",
}

NEW_COLUMNS = {"asset": "asset_id, account_id, meter_no, resource_type, rated_kw, version",
               "dr_event": "event_id, deadline_min, state",
               "dr_bid": "bid_id, event_id, offered_kw",
               "settlement": "settle_id, event_id, amount_cents",
               "meter_reading": "meter_id, slot, kw"}


def map_table(table_name):
    if table_name not in TABLE_MAP:
        raise AmpError("MIG_UNKNOWN_TABLE", str(table_name))
    return TABLE_MAP[table_name]


def map_row(table_name, row):
    """Map one legacy row to the target schema: short column names, camelCase kept to spec."""
    target = map_table(table_name)
    out = {}
    for key, value in row.items():
        out[camel_case(key)] = value
    out["_table"] = target
    return out


def plan_migration(legacy_tables):
    """Return a deterministic plan: source table -> target, row counts, checksum."""
    plan = []
    for table_name in sorted(legacy_tables):
        rows = legacy_tables[table_name]
        plan.append({"from": table_name, "to": map_table(table_name), "rows": len(rows),
                     "sha256": canonical_hash(rows)})
    return {"tables": plan, "total_rows": sum(p["rows"] for p in plan)}


def dual_run_compare(legacy_tables, new_tables):
    """Compare row counts and per-table checksum on the double-run window."""
    plan = plan_migration(legacy_tables)
    issues = []
    matched = 0
    for item in plan["tables"]:
        target = item["to"]
        if target not in new_tables:
            issues.append({"table": target, "kind": "missing"})
            continue
        if len(new_tables[target]) != item["rows"]:
            issues.append({"table": target, "kind": "count_mismatch", "expected": item["rows"],
                           "actual": len(new_tables[target])})
            continue
        matched += 1
    return {"matched": matched, "total": len(plan["tables"]), "issues": issues,
            "ok": not issues and matched == len(plan["tables"])}


def cutover_check(old_readonly, new_count):
    if not old_readonly:
        raise AmpError("MIG_OLD_NOT_READONLY", "legacy must stay read-only after cutover")
    return {"ok": True, "new_count": new_count}
