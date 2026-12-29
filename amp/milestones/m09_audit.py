#!/usr/bin/env python3
"""Milestone check m09_audit (deterministic; writes proof/A4/checks/m09_audit.json)."""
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
    with open(os.path.join(EVID, "m09_audit.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, indent=1, sort_keys=True)
        handle.write("\n")


def load(rel):
    with open(os.path.join(APP, rel), encoding="utf-8") as handle:
        return json.load(handle)

from ampcrew.batch import ImportEngine
from ampcrew import AmpError

eng = ImportEngine()
first = eng.stage("B-1", 1, [{"id": "x"}])
again = eng.stage("B-1", 1, [{"id": "x"}])
try:
    eng.stage("B-1", 1, [{"id": "z"}])
    conflict = False
except AmpError as exc:
    conflict = exc.code == "BATCH_CONFLICT"
eng.confirm("B-1")
eng.stage("B-2", 2, [{"id": "y"}])
eng.rollback("B-2")
ok = again["replayed"] is True and first["version"] == again["version"] and eng.confirmed_count() == 1 and conflict
save({"ok": ok, "replayed": again["replayed"], "confirmed": eng.confirmed_count(), "conflict": conflict})
print("M09_OK replayed=%s confirmed=%d conflict=%s" % (again["replayed"], eng.confirmed_count(), conflict))
raise SystemExit(0 if ok else 1)