"""Legacy settlement processor: sums settlement amounts from the legacy MySQL 5.7 dump."""


def run_legacy(tables):
    total = 0
    rows = tables.get("t_settle", [])
    for row in rows:
        total += int(row.get("amount_cents", 0))
    return {"settlement_total": total, "rows": len(rows),
            "event_ids": sorted(set(r.get("event_id") for r in rows))}


def legacy_dispatch_cost(bid_rows, kw_map):
    """Old tiered cost loop kept for parity checks: returns total cents."""
    total = 0
    for row in bid_rows:
        kw = kw_map.get(row["bid_id"], 0)
        tiers = row.get("tiers", [])
        for tier in tiers:
            lo, hi = tier["from_kw"], tier["to_kw"]
            take = min(max(kw, lo), hi) - lo
            if take > 0:
                total += take * tier["price_cents_per_kwh"]
    return total
