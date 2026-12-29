"""Three-way reconciliation of settlement records."""


def _index(records):
    out = {}
    if records is None:
        return out
    if isinstance(records, dict):
        records = records.values()
    for record in records:
        out[record["record_id"]] = record
    return out


def reconcile(records_a, records_b, records_c, tolerance_cents=0):
    sides = [_index(records_a), _index(records_b), _index(records_c)]
    ids = set()
    for side in sides:
        ids.update(side.keys())
    diffs = []
    for record_id in sorted(ids):
        rows = [side.get(record_id) for side in sides]
        if any(row is None for row in rows):
            diffs.append({"record_id": record_id, "kind": "amount_missing"})
            continue
        if any("amount_cents" not in row or row["amount_cents"] is None for row in rows):
            diffs.append({"record_id": record_id, "kind": "amount_missing"})
            continue
        amounts = [row["amount_cents"] for row in rows]
        if max(amounts) - min(amounts) > tolerance_cents:
            diffs.append({"record_id": record_id, "kind": "amount_mismatch"})
            continue
        if rows[0].get("rate") != rows[1].get("rate"):
            diffs.append({"record_id": record_id, "kind": "rate_mismatch"})
            continue
        if rows[0].get("unit") != rows[1].get("unit"):
            diffs.append({"record_id": record_id, "kind": "unit_mismatch"})
            continue
    return {"diffs": diffs, "checked": len(ids), "ok": len(diffs) == 0}


def trial_balance(diffs):
    out = {}
    for item in diffs or []:
        kind = item.get("kind") if isinstance(item, dict) else item
        out[kind] = out.get(kind, 0) + 1
    return out
