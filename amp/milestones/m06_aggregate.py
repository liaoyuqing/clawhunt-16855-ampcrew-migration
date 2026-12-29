#!/usr/bin/env python3
"""Milestone check m06_aggregate (deterministic; writes proof/A4/checks/m06_aggregate.json)."""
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
    with open(os.path.join(EVID, "m06_aggregate.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, indent=1, sort_keys=True)
        handle.write("\n")


def load(rel):
    with open(os.path.join(APP, rel), encoding="utf-8") as handle:
        return json.load(handle)

from ampcrew.aggregate import available_capacity, layered_dispatch

units = [{"unit_id": "U-1", "region": "R1", "feeder": "F1", "available_kw": 100, "priority": "primary"},
         {"unit_id": "U-2", "region": "R1", "feeder": "F1", "available_kw": 80, "priority": "primary"},
         {"unit_id": "U-3", "region": "R1", "feeder": "F2", "available_kw": 60, "priority": "backup"}]
caps = available_capacity(units, {"region_kw": {"R1": 150}, "feeder_kw": {"F1": 120}})
out = layered_dispatch(units, 150, {"feeder_kw": {"F1": 120}})
ok = caps["R1"] == 90 and out["allocated_kw"] == 150 and out["unserved_kw"] == 0 and len(out["layers"]) == 2
save({"ok": ok, "capacity": caps["R1"], "allocated_kw": out["allocated_kw"], "unserved_kw": out["unserved_kw"],
      "layer1": len(out["layers"][0]), "layer2": len(out["layers"][1])})
print("M06_OK capacity=%d allocated_kw=%d unserved_kw=%d" % (caps["R1"], out["allocated_kw"], out["unserved_kw"]))
raise SystemExit(0 if ok else 1)