#!/usr/bin/env python3
"""Milestone check m04_baseline (deterministic; writes proof/A4/checks/m04_baseline.json)."""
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
    with open(os.path.join(EVID, "m04_baseline.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, indent=1, sort_keys=True)
        handle.write("\n")


def load(rel):
    with open(os.path.join(APP, rel), encoding="utf-8") as handle:
        return json.load(handle)

from ampcrew.baseline import BaselineBook, regression_baseline, similar_day_baseline

seed = load(os.path.join("seed", "seed.json"))
load_kw = seed["meter_day"]["load_kw"]
days = []
for i in range(6):
    days.append({"day_id": "D-%02d" % i, "weekday": i % 7, "temp_c": 20.0 + i,
                 "load_kw": [round(v + i, 1) for v in load_kw]})
res = similar_day_baseline(days, {"day_id": "D-99", "weekday": 3, "temp_c": 22.2}, top_k=2)
reg = regression_baseline(days, {"day_id": "D-99", "temp_c": 23.0})
book = BaselineBook()
v = book.publish(res)
ok = (len(res["values"]) == 96 and len(reg["values"]) == 96 and v == 1
      and all(l <= x <= u for l, x, u in zip(res["lower"], res["values"], res["upper"])))
save({"ok": ok, "similar_day_days": res["day_ids"], "version": v, "values": len(res["values"]),
      "confidence": res.get("confidence"), "regression_slope_mean": reg.get("slope_mean")})
print("M04_OK version=%d values=96 confidence=%s" % (v, res.get("confidence")))
raise SystemExit(0 if ok else 1)