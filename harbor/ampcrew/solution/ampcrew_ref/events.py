"""Suite 04 - demand-response event lifecycle: one-way state machine, overdue void ledger."""
from . import AmpError

STATES = ("invited", "accepted", "dispatched", "evaluated", "void")
LEGAL = {"invited": ("accepted", "void"), "accepted": ("dispatched", "void"),
         "dispatched": ("evaluated",), "evaluated": (), "void": ()}


class EventBook:
    """Demand-response event registry. States move forward only; overdue events become void."""

    def __init__(self):
        self._events = {}
        self._history = []

    def create(self, event_id, deadline_min, offered_kw=0):
        if event_id in self._events:
            raise AmpError("EVENT_DUPLICATE", event_id)
        self._events[event_id] = {"event_id": event_id, "state": "invited",
                                  "deadline_min": deadline_min, "offered_kw": offered_kw}
        self._history.append({"event_id": event_id, "from": None, "to": "invited", "at_min": None})
        return dict(self._events[event_id])

    def get(self, event_id):
        if event_id not in self._events:
            raise AmpError("EVENT_NOT_FOUND", str(event_id))
        return dict(self._events[event_id])

    def advance(self, event_id, to_state, at_min=None):
        ev = self._events.get(event_id)
        if ev is None:
            raise AmpError("EVENT_NOT_FOUND", str(event_id))
        if to_state not in STATES:
            raise AmpError("EVENT_BAD_STATE", str(to_state))
        if to_state not in LEGAL[ev["state"]]:
            raise AmpError("EVENT_ILLEGAL_TRANSITION", "%s:%s->%s" % (event_id, ev["state"], to_state))
        if to_state == "void" and at_min is not None and at_min <= ev["deadline_min"]:
            raise AmpError("EVENT_NOT_OVERDUE", "%s:%s" % (event_id, at_min))
        old = ev["state"]
        ev["state"] = to_state
        self._history.append({"event_id": event_id, "from": old, "to": to_state, "at_min": at_min})
        return dict(ev)

    def expire_due(self, now_min):
        voided = []
        for event_id, ev in self._events.items():
            if ev["state"] == "invited" and now_min > ev["deadline_min"]:
                ev["state"] = "void"
                self._history.append({"event_id": event_id, "from": "invited", "to": "void",
                                      "at_min": now_min, "reason": "EXPIRED"})
                voided.append(event_id)
        return sorted(voided)

    def history(self, event_id=None):
        if event_id is None:
            return list(self._history)
        return [h for h in self._history if h["event_id"] == event_id]

    def counts(self):
        out = {}
        for ev in self._events.values():
            out[ev["state"]] = out.get(ev["state"], 0) + 1
        return out
