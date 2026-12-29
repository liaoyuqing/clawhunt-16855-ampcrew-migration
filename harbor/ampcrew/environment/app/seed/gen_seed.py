#!/usr/bin/env python3
"""Deterministic synthetic seed generator for the AmpCrew energy-dispatch migration task.
All parties, meters, assets and quantities are fictional.
Run: python3 seed/gen_seed.py   (writes seed/seed.json and legacy/legacy_dump.json)"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(APP, "tools"))
from amplib import canonical_hash  # noqa: E402

SEED = 20261229

ACCOUNTS = ["ACC-01", "ACC-02", "ACC-03", "ACC-04"]

ASSETS = [
    ("AST-001", "ACC-01", "MTR-001", "solar", 120),
    ("AST-002", "ACC-01", "MTR-002", "storage", 80),
    ("AST-003", "ACC-02", "MTR-003", "ev_charger", 60),
    ("AST-004", "ACC-02", "MTR-004", "flex_load", 45),
    ("AST-005", "ACC-03", "MTR-005", "solar", 200),
    ("AST-006", "ACC-03", "MTR-006", "storage", 150),
    ("AST-007", "ACC-04", "MTR-007", "ev_charger", 90),
    ("AST-008", "ACC-04", "MTR-008", "flex_load", 30),
]


def _curve(seed, base):
    out = []
    for i in range(96):
        val = base + ((seed * (i + 3)) % 17) - 8 + (i % 24) * 0.5
        out.append(round(max(0.0, val), 1))
    return out


def build():
    seed = {"seed": SEED, "synthetic": True, "accounts": ACCOUNTS, "assets": [], "events": [], "bids": [], "settles": []}
    for idx, (aid, acc, meter, rtype, rated) in enumerate(ASSETS, start=1):
        seed["assets"].append({"asset_id": aid, "account_id": acc, "meter_no": meter,
                               "resource_type": rtype, "rated_kw": rated, "version": 1})
        if idx % 3 == 0:
            seed["assets"].append({"asset_id": aid, "account_id": acc, "meter_no": meter,
                                   "resource_type": rtype, "rated_kw": rated + 20, "version": 2})
    for i in range(1, 13):
        seed["events"].append({"event_id": "EV-%03d" % i, "deadline_min": 60 * i,
                               "state": ["invited", "accepted", "dispatched", "evaluated"][i % 4],
                               "offered_kw": 100 + i * 10})
    for i in range(1, 17):
        seed["bids"].append({"bid_id": "BID-%03d" % i, "event_id": "EV-%03d" % (((i - 1) % 12) + 1),
                             "participant_id": "PART-%02d" % (((i - 1) % 6) + 1), "offered_kw": 50 + i * 5,
                             "tiers": [{"from_kw": 0, "to_kw": 50, "price_cents_per_kwh": 10 + i},
                                       {"from_kw": 50, "to_kw": 50 + i * 5, "price_cents_per_kwh": 20 + i}],
                             "min_response_rate": 0.5, "penalty_cents_per_kwh": 4})
    for i in range(1, 21):
        seed["settles"].append({"settle_id": "SET-%03d" % i, "event_id": "EV-%03d" % (((i - 1) % 12) + 1),
                                "amount_cents": 10000 + i * 137})
    seed["meter_day"] = {"meter_id": "MTR-001", "load_kw": _curve(SEED, 100.0)}
    legacy = {"meta": {"seed": SEED, "total_rows": 0, "settlement_total": 0}, "tables": {}}
    legacy["tables"]["t_asset"] = [dict(a) for a in seed["assets"]]
    legacy["tables"]["t_event"] = [{"event_id": e["event_id"], "deadline_min": e["deadline_min"], "state": e["state"]} for e in seed["events"]]
    legacy["tables"]["t_bid"] = [{"bid_id": b["bid_id"], "event_id": b["event_id"], "offered_kw": b["offered_kw"]} for b in seed["bids"]]
    legacy["tables"]["t_settle"] = [dict(s) for s in seed["settles"]]
    legacy["tables"]["t_meter"] = [{"meter_id": "MTR-001", "slot": i, "kw": seed["meter_day"]["load_kw"][i]} for i in range(96)]
    legacy["meta"]["total_rows"] = sum(len(v) for v in legacy["tables"].values())
    legacy["meta"]["settlement_total"] = sum(int(s["amount_cents"]) for s in seed["settles"])
    return seed, legacy


def main():
    seed, legacy = build()
    with open(os.path.join(HERE, "seed.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(seed, f, indent=1, sort_keys=True)
        f.write("\n")
    legacy_dir = os.path.join(APP, "legacy")
    os.makedirs(legacy_dir, exist_ok=True)
    with open(os.path.join(legacy_dir, "legacy_dump.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(legacy, f, indent=1, sort_keys=True)
        f.write("\n")
    print("SEED_OK seed=%d rows=%d settlement_total=%d" % (SEED, legacy["meta"]["total_rows"], legacy["meta"]["settlement_total"]))


if __name__ == "__main__":
    main()
