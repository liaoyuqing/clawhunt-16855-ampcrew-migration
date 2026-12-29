"""Demand-response event lifecycle state machine."""
import copy

from . import AmpError

STATES = ("invited", "accepted", "dispatched", "evaluated", "void")
LEGAL_TRANSITIONS = {
    "invited": ("accepted", "void"),
    "accepted": ("dispatched", "void"),
    "dispatched": ("evaluated",),
    "evaluated": (),
    "void": (),
}
LEGAL = LEGAL_TRANSITIONS
TRANSITIONS = LEGAL_TRANSITIONS


class EventBook:
    def __init__(self):
        self._events = {}
        self._history = []

    def create(self, event_id, deadline_min, offered_kw=0):
        if event_id in self._events:
            raise AmpError("EVENT_DUPLICATE", str(event_id))
        event = {"event_id": event_id, "deadline_min": deadline_min,
                 "offered_kw": offered_kw, "state": "invited"}
        self._events[event_id] = event
        return copy.deepcopy(event)

    def get(self, event_id):
        event = self._events.get(event_id)
        if event is None:
            raise AmpError("EVENT_NOT_FOUND", str(event_id))
        return copy.deepcopy(event)

    def advance(self, event_id, to_state, at_min=None):
        event = self._events.get(event_id)
        if event is None:
            raise AmpError("EVENT_NOT_FOUND", str(event_id))
        if to_state not in STATES:
            raise AmpError("EVENT_BAD_STATE", str(to_state))
        from_state = event["state"]
        if to_state not in LEGAL_TRANSITIONS[from_state]:
            raise AmpError("EVENT_ILLEGAL_TRANSITION", "%s -> %s" % (from_state, to_state))
        if to_state == "void" and at_min is not None and not (at_min > event["deadline_min"]):
            raise AmpError("EVENT_NOT_OVERDUE", str(at_min))
        event["state"] = to_state
        self._history.append({"event_id": event_id, "from": from_state,
                              "to": to_state, "at_min": at_min})
        return copy.deepcopy(event)

    def expire_due(self, now_min):
        expired = sorted(eid for eid, ev in self._events.items()
                         if ev["state"] == "invited" and now_min > ev["deadline_min"])
        for eid in expired:
            ev = self._events[eid]
            ev["state"] = "void"
            self._history.append({"event_id": eid, "from": "invited", "to": "void",
                                  "at_min": now_min, "reason": "EXPIRED"})
        return expired

    def history(self, event_id=None):
        if event_id is None:
            return copy.deepcopy(self._history)
        return copy.deepcopy([h for h in self._history if h["event_id"] == event_id])

    def counts(self):
        out = {state: 0 for state in STATES}
        for event in self._events.values():
            out[event["state"]] += 1
        return out
