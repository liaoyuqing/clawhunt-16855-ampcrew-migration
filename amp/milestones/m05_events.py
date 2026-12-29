#!/usr/bin/env python3
"""Milestone check m05_events (deterministic; writes proof/A4/checks/m05_events.json)."""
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
    with open(os.path.join(EVID, "m05_events.json"), "w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, indent=1, sort_keys=True)
        handle.write("\n")


def load(rel):
    with open(os.path.join(APP, rel), encoding="utf-8") as handle:
        return json.load(handle)

from ampcrew import AmpError
from ampcrew.events import EventBook

book = EventBook()
book.create("EV-A", 60, 100)
book.advance("EV-A", "accepted")
book.advance("EV-A", "dispatched")
book.advance("EV-A", "evaluated")
book.create("EV-B", 30, 50)
voided = book.expire_due(90)
try:
    book.advance("EV-A", "accepted")
    illegal = False
except AmpError as exc:
    illegal = exc.code == "EVENT_ILLEGAL_TRANSITION"
ok = book.get("EV-A")["state"] == "evaluated" and voided == ["EV-B"] and book.get("EV-B")["state"] == "void" and illegal
save({"ok": ok, "voided": voided, "state_a": book.get("EV-A")["state"], "illegal_blocked": illegal})
print("M05_OK voided=%d illegal_blocked=%s" % (len(voided), illegal))
raise SystemExit(0 if ok else 1)