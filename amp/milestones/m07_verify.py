#!/usr/bin/env python3
"""Milestone check m07_verify (deterministic; writes proof/A4/checks/m07_verify.json)."""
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
    with open(os.path.join(EVID, "m07_verify.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, indent=1, sort_keys=True)
        handle.write("\n")


def load(rel):
    with open(os.path.join(APP, rel), encoding="utf-8") as handle:
        return json.load(handle)

from ampcrew.verify import response_amount, settlement_amount, verify_event

out = verify_event([100.0] * 4, [60.0, 70.0, 80.0, 90.0], 100)
ok = (response_amount(100.0, 60.0) == 40.0 and settlement_amount(10.0, 100, 50)["subsidy_cents"] == 950.0
      and out["total_kwh"] == round((40 + 30 + 20 + 10) * 0.25, 2)
      and out["settlement"]["subsidy_cents"] == round(out["total_kwh"] * 100, 2))
save({"ok": ok, "total_kwh": out["total_kwh"], "subsidy_cents": out["settlement"]["subsidy_cents"]})
print("M07_OK total_kwh=%s subsidy_cents=%s" % (out["total_kwh"], out["settlement"]["subsidy_cents"]))
raise SystemExit(0 if ok else 1)