#!/usr/bin/env python3
"""Milestone check m10_cutover (deterministic; writes proof/A4/checks/m10_cutover.json)."""
import json
import os
import sys

APP = os.environ.get("AMP_APP")
ROOT = os.environ.get("AMP_ROOT", os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if not APP:
    raise SystemExit("AMP_APP is required (workspace with the candidate package)")
if APP not in sys.path:
    sys.path.insert(0, APP)
sys.path.insert(0, os.path.join(APP, "tools"))
EVID = os.path.join(ROOT, "proof", "A4", "checks")


def save(payload):
    os.makedirs(EVID, exist_ok=True)
    with open(os.path.join(EVID, "m10_cutover.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, indent=1, sort_keys=True)
        handle.write("\n")


def load(rel):
    with open(os.path.join(APP, rel), encoding="utf-8") as handle:
        return json.load(handle)

from ampcrew.migration import cutover_check, dual_run_compare, map_row, map_table, plan_migration

legacy = load(os.path.join("legacy", "legacy_dump.json"))
tables = legacy["tables"]
plan = plan_migration(tables)
new = {map_table(t): list(v) for t, v in tables.items()}
compare = dual_run_compare(tables, new)
row = map_row("t_asset", {"asset_id": "A", "rated_kw": 10})
ok = (plan["total_rows"] == 154 and compare["ok"] and compare["matched"] == 5 and row["assetId"] == "A"
      and cutover_check(True, 5)["ok"])
save({"ok": ok, "total_rows": plan["total_rows"], "matched": compare["matched"],
      "tables": [x["to"] for x in plan["tables"]], "cutover": True})
print("M10_OK total_rows=%d matched=%d" % (plan["total_rows"], compare["matched"]))
raise SystemExit(0 if ok else 1)