"""Legacy demand-response processor: count events by state."""


def state_counts(event_rows):
    out = {}
    for row in event_rows:
        state = row.get("state", "invited")
        out[state] = out.get(state, 0) + 1
    return out
