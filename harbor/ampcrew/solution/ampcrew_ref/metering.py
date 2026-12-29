"""Suite 02 - 15-minute metering curve alignment: gap fill, outlier drop, audit ledger."""
from . import AmpError

SLOT_MINUTES = 15
SLOTS_PER_DAY = 96
MAX_KW = 500.0


def slot_of(ts_min):
    if not isinstance(ts_min, int) or isinstance(ts_min, bool) or ts_min < 0 or ts_min >= 1440:
        raise AmpError("METER_BAD_TS", str(ts_min))
    return ts_min // SLOT_MINUTES


def align_day(readings):
    """Align raw 15-minute readings to a 96-slot day grid.

    Out-of-range values are dropped to the ledger; duplicate conflicts invalidate the slot;
    missing slots are linearly interpolated (nearest value at the edges, 0.0 if no data).
    """
    if not isinstance(readings, list):
        raise AmpError("METER_BAD_INPUT", "readings must be a list")
    slots = {}
    ledger = []
    for item in readings:
        if not isinstance(item, dict):
            raise AmpError("METER_BAD_INPUT", "reading must be a dict")
        slot = slot_of(item.get("ts_min"))
        kw = item.get("kw")
        if kw is None:
            continue
        if not isinstance(kw, (int, float)) or isinstance(kw, bool):
            raise AmpError("METER_BAD_VALUE", str(kw))
        if kw < 0 or kw > MAX_KW:
            ledger.append({"slot": slot, "action": "drop", "reason": "out_of_range", "value": kw})
            continue
        if slot in slots:
            if slots[slot] == kw:
                ledger.append({"slot": slot, "action": "dedupe", "reason": "duplicate", "value": kw})
            else:
                ledger.append({"slot": slot, "action": "drop", "reason": "conflict", "value": kw})
                slots[slot] = None
            continue
        slots[slot] = kw
    for i in range(SLOTS_PER_DAY):
        if i not in slots:
            slots[i] = None
    filled = 0
    dropped = sum(1 for e in ledger if e["action"] == "drop")
    for i in range(SLOTS_PER_DAY):
        if slots[i] is not None:
            continue
        left = next((j for j in range(i - 1, -1, -1) if slots[j] is not None), None)
        right = next((j for j in range(i + 1, SLOTS_PER_DAY) if slots[j] is not None), None)
        if left is None and right is None:
            slots[i] = 0.0
        elif left is None:
            slots[i] = float(slots[right])
        elif right is None:
            slots[i] = float(slots[left])
        else:
            frac = (i - left) / float(right - left)
            slots[i] = round(slots[left] + (slots[right] - slots[left]) * frac, 1)
        filled += 1
        ledger.append({"slot": i, "action": "fill", "reason": "missing", "value": slots[i]})
    aligned = [{"slot": i, "kw": round(float(slots[i]), 1)} for i in range(SLOTS_PER_DAY)]
    return {"aligned": aligned, "ledger": ledger, "missing_filled": filled,
            "bad_dropped": dropped, "total_kwh": round(sum(v["kw"] for v in aligned) * 0.25, 2),
            "ok": True}
