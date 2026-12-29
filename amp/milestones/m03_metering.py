#!/usr/bin/env python3
"""Milestone check m03_metering (deterministic; writes proof/A4/checks/m03_metering.json)."""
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
    with open(os.path.join(EVID, "m03_metering.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, indent=1, sort_keys=True)
        handle.write("\n")


def load(rel):
    with open(os.path.join(APP, rel), encoding="utf-8") as handle:
        return json.load(handle)

from ampcrew.metering import align_day

seed = load(os.path.join("seed", "seed.json"))
load_kw = seed["meter_day"]["load_kw"]
readings = [{"ts_min": i * 15, "kw": load_kw[i]} for i in range(96)]
out = align_day(readings)
ok = (len(out["aligned"]) == 96 and out["missing_filled"] == 0 and out["bad_dropped"] == 0
      and abs(out["total_kwh"] - round(sum(load_kw) * 0.25, 2)) < 0.01)
bad = list(readings)
bad[10] = {"ts_min": 150, "kw": 9999.0}
out2 = align_day(bad)
ok = ok and out2["bad_dropped"] >= 1 and out2["missing_filled"] >= 1
save({"ok": ok, "slots": 96, "total_kwh": out["total_kwh"], "bad_dropped": out2["bad_dropped"],
      "missing_filled": out2["missing_filled"], "ledger_rows": len(out2["ledger"])})
print("M03_OK slots=96 total_kwh=%s bad_dropped=%d missing_filled=%d" % (out["total_kwh"], out2["bad_dropped"], out2["missing_filled"]))
raise SystemExit(0 if ok else 1)