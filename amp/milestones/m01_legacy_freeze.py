#!/usr/bin/env python3
"""Milestone check m01_legacy_freeze (deterministic; writes proof/A4/checks/m01_legacy_freeze.json)."""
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
    with open(os.path.join(EVID, "m01_legacy_freeze.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, indent=1, sort_keys=True)
        handle.write("\n")


def load(rel):
    with open(os.path.join(APP, rel), encoding="utf-8") as handle:
        return json.load(handle)

from amplib import canonical_hash

legacy = load(os.path.join("legacy", "legacy_dump.json"))
seed = load(os.path.join("seed", "seed.json"))
tables = legacy["tables"]
total = sum(len(v) for v in tables.values())
st = sum(int(s["amount_cents"]) for s in tables.get("t_settle", []))
ok = (total == legacy["meta"]["total_rows"] == 154 and st == legacy["meta"]["settlement_total"] == 228770
      and seed["seed"] == 20261229 and seed.get("synthetic") is True and len(tables) == 5)
save({"ok": ok, "rows": total, "tables": len(tables), "settlement_total": st, "seed": seed["seed"],
      "legacy_hash": canonical_hash(legacy), "seed_hash": canonical_hash(seed)})
print("M01_OK rows=%d tables=%d settlement_total=%d" % (total, len(tables), st))
raise SystemExit(0 if ok else 1)