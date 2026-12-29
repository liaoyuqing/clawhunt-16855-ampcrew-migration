"""15-minute metering curve alignment."""
import math

from . import AmpError
from .common import is_int, is_number

SLOT_MINUTES = 15
SLOTS_PER_DAY = 96
MAX_KW = 500.0


def slot_of(ts_min):
    if not is_int(ts_min) or ts_min < 0 or ts_min >= SLOT_MINUTES * SLOTS_PER_DAY:
        raise AmpError("METER_BAD_TS", str(ts_min))
    return ts_min // SLOT_MINUTES


def align_day(readings):
    if readings is None:
        readings = []
    values = [None] * SLOTS_PER_DAY
    invalid = set()
    ledger = []
    bad_dropped = 0
    for reading in readings:
        if not isinstance(reading, dict):
            raise AmpError("METER_BAD_VALUE", "reading must be a dict")
        slot = slot_of(reading.get("ts_min"))
        kw = reading.get("kw")
        if kw is None:
            continue
        if not is_number(kw):
            raise AmpError("METER_BAD_VALUE", str(kw))
        if kw < 0 or kw > MAX_KW:
            bad_dropped += 1
            ledger.append({"slot": slot, "kw": kw, "action": "drop", "reason": "out_of_range"})
            continue
        if slot in invalid:
            ledger.append({"slot": slot, "kw": kw, "action": "conflict", "reason": "conflict"})
            continue
        if values[slot] is None:
            values[slot] = kw
        elif values[slot] == kw:
            ledger.append({"slot": slot, "kw": kw, "action": "duplicate", "reason": "duplicate"})
        else:
            ledger.append({"slot": slot, "kw": kw, "action": "conflict", "reason": "conflict"})
            values[slot] = None
            invalid.add(slot)
    known = [i for i in range(SLOTS_PER_DAY) if values[i] is not None]
    if not known:
        for i in range(SLOTS_PER_DAY):
            values[i] = 0.0
            ledger.append({"slot": i, "kw": 0.0, "action": "fill", "reason": "missing"})
        missing_filled = SLOTS_PER_DAY
    else:
        missing_filled = 0
        first = known[0]
        last = known[-1]
        for i in range(0, first):
            values[i] = float(values[first])
            missing_filled += 1
            ledger.append({"slot": i, "kw": values[i], "action": "fill", "reason": "missing"})
        for i in range(last + 1, SLOTS_PER_DAY):
            values[i] = float(values[last])
            missing_filled += 1
            ledger.append({"slot": i, "kw": values[i], "action": "fill", "reason": "missing"})
        for left, right in zip(known, known[1:]):
            if right - left <= 1:
                continue
            v0 = float(values[left])
            v1 = float(values[right])
            for i in range(left + 1, right):
                values[i] = round(v0 + (v1 - v0) * (i - left) / (right - left), 1)
                missing_filled += 1
                ledger.append({"slot": i, "kw": values[i], "action": "fill", "reason": "missing"})
    aligned = [{"slot": i, "kw": float(values[i])} for i in range(SLOTS_PER_DAY)]
    total_kwh = round(sum(item["kw"] for item in aligned) * 0.25, 2)
    return {"aligned": aligned, "ledger": ledger, "missing_filled": missing_filled,
            "bad_dropped": bad_dropped, "total_kwh": total_kwh, "ok": True}
