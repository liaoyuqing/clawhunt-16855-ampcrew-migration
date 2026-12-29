"""Suite 08 - three-way reconciliation: meter bill, event bill, payment bill."""
from . import AmpError

KINDS = ("amount_missing", "amount_mismatch", "rate_mismatch", "unit_mismatch",
         "date_shift", "duplicate", "status_mismatch", "party_mismatch")


def reconcile(records_a, records_b, records_c, tolerance_cents=0):
    """Three-way match on record_id. Any amount disagreement is a diff ledger entry."""
    def index(records):
        out = {}
        for rec in records:
            out[rec.get("record_id")] = dict(rec)
        return out
    a, b, c = index(records_a), index(records_b), index(records_c)
    keys = sorted(set(a) | set(b) | set(c))
    diffs = []
    for key in keys:
        ra, rb, rc = a.get(key), b.get(key), c.get(key)
        if ra is None or rb is None or rc is None:
            diffs.append({"record_id": key, "kind": "amount_missing", "detail": "missing side"})
            continue
        vals = (ra.get("amount_cents", 0), rb.get("amount_cents", 0), rc.get("amount_cents", 0))
        if max(vals) - min(vals) > tolerance_cents:
            diffs.append({"record_id": key, "kind": "amount_mismatch", "detail": "%s" % (vals,)})
            continue
        if ra.get("rate") != rb.get("rate"):
            diffs.append({"record_id": key, "kind": "rate_mismatch", "detail": "rate differs"})
        if ra.get("unit") != rb.get("unit"):
            diffs.append({"record_id": key, "kind": "unit_mismatch", "detail": "unit differs"})
    return {"diffs": diffs, "checked": len(keys), "ok": len(diffs) == 0}


def trial_balance(diffs):
    """Group diff ledger by kind, count each class."""
    out = {}
    for item in diffs:
        out[item["kind"]] = out.get(item["kind"], 0) + 1
    return out
