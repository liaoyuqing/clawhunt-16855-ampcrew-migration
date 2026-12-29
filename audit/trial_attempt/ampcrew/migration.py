"""Legacy MySQL 5.7 to PostgreSQL/TimescaleDB migration planning."""
from . import AmpError
from .common import camel_case, canonical_hash

TABLE_MAP = {
    "t_asset": "asset",
    "t_meter": "meter_reading",
    "t_event": "dr_event",
    "t_bid": "dr_bid",
    "t_settle": "settlement",
}


def map_table(name):
    target = TABLE_MAP.get(name)
    if target is None:
        raise AmpError("MIG_UNKNOWN_TABLE", str(name))
    return target


def map_row(table_name, row):
    target = map_table(table_name)
    if not isinstance(row, dict):
        raise AmpError("MIG_BAD_ROW", "row must be a dict")
    mapped = {camel_case(key): value for key, value in row.items()}
    mapped["_table"] = target
    return mapped


def plan_migration(legacy_tables):
    tables = []
    total_rows = 0
    for name in sorted(legacy_tables or {}):
        target = map_table(name)
        rows = legacy_tables[name]
        count = len(rows)
        tables.append({"from": name, "to": target, "rows": count,
                       "sha256": canonical_hash(rows)})
        total_rows += count
    return {"tables": tables, "total_rows": total_rows}


def dual_run_compare(legacy_tables, new_tables):
    new_tables = new_tables or {}
    issues = []
    matched = 0
    total = 0
    for name in sorted(legacy_tables or {}):
        target = map_table(name)
        legacy_count = len(legacy_tables[name])
        if target in new_tables:
            new_rows = new_tables[target]
        elif name in new_tables:
            new_rows = new_tables[name]
        else:
            new_rows = []
        new_count = len(new_rows)
        total += 1
        if new_count == legacy_count:
            matched += 1
        else:
            issues.append({"table": target, "from": name,
                           "legacy": legacy_count, "new": new_count})
    return {"matched": matched, "total": total, "issues": issues, "ok": not issues}


def cutover_check(old_readonly, new_count):
    if old_readonly is not True:
        raise AmpError("MIG_OLD_NOT_READONLY")
    return {"ok": True, "new_count": new_count}
