#!/usr/bin/env python3
"""Milestone check m08_settle (deterministic; writes proof/A4/checks/m08_settle.json)."""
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
    with open(os.path.join(EVID, "m08_settle.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, indent=1, sort_keys=True)
        handle.write("\n")


def load(rel):
    with open(os.path.join(APP, rel), encoding="utf-8") as handle:
        return json.load(handle)

from ampcrew.recon import reconcile, trial_balance

a = [{"record_id": "R1", "amount_cents": 100, "rate": 5, "unit": "kwh"},
     {"record_id": "R2", "amount_cents": 200, "rate": 5, "unit": "kwh"}]
b = [dict(x) for x in a]
c = [{"record_id": "R1", "amount_cents": 100}, {"record_id": "R2", "amount_cents": 200}]
clean = reconcile(a, b, c)
c[1]["amount_cents"] = 999
dirty = reconcile(a, b, c)
kinds = trial_balance(dirty["diffs"])
ok = clean["ok"] and not dirty["ok"] and kinds.get("amount_mismatch") == 1
save({"ok": ok, "clean_checked": clean["checked"], "dirty_diffs": len(dirty["diffs"]), "kinds": kinds})
print("M08_OK clean_checked=%d dirty_diffs=%d" % (clean["checked"], len(dirty["diffs"])))
raise SystemExit(0 if ok else 1)