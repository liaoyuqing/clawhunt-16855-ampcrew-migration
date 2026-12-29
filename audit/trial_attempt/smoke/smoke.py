"""Smoke tests for the AmpCrew candidate package (stdlib only, no network)."""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TRIAL = os.path.dirname(HERE)
APP = os.path.join(TRIAL, "app")
sys.path.insert(0, APP)

from ampcrew import AmpError  # noqa: E402
from ampcrew.common import canonical_json, canonical_hash, camel_case, is_int  # noqa: E402
from ampcrew.assets import AssetBook, RESOURCE_TYPES, REQUIRED_FIELDS  # noqa: E402
from ampcrew.metering import slot_of, align_day, SLOT_MINUTES, SLOTS_PER_DAY, MAX_KW  # noqa: E402
from ampcrew.baseline import similar_day_baseline, regression_baseline, BaselineBook  # noqa: E402
from ampcrew.events import EventBook, STATES  # noqa: E402
from ampcrew.bids import validate_bid, tiered_price, settle_bid  # noqa: E402
from ampcrew.aggregate import available_capacity, dispatch_order, layered_dispatch  # noqa: E402
from ampcrew.verify import response_amount, settlement_amount, verify_event  # noqa: E402
from ampcrew.recon import reconcile, trial_balance  # noqa: E402
from ampcrew.batch import ImportEngine  # noqa: E402
from ampcrew.migration import (TABLE_MAP, map_table, map_row, plan_migration,  # noqa: E402
                               dual_run_compare, cutover_check)

CHECKS = 0


def check(cond, label):
    global CHECKS
    CHECKS += 1
    if not cond:
        raise AssertionError(label)


def expect_code(code, fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except AmpError as exc:
        check(exc.code == code, "expected %s got %s" % (code, exc.code))
    else:
        raise AssertionError("expected AmpError %s" % code)


def load_seed():
    with open(os.path.join(APP, "seed", "seed.json"), encoding="utf-8") as fh:
        return json.load(fh)


def load_legacy():
    with open(os.path.join(APP, "legacy", "legacy_dump.json"), encoding="utf-8") as fh:
        return json.load(fh)


def test_common():
    check(canonical_json({"b": 1, "a": [2, 3]}) == '{"a":[2,3],"b":1}', "canonical_json")
    check(camel_case("asset_id") == "assetId", "camel asset_id")
    check(camel_case("amount_cents") == "amountCents", "camel amount_cents")
    check(is_int(1) and not is_int(True) and not is_int(1.0) and not is_int("1"), "is_int")
    check(len(canonical_hash({"a": 1})) == 64, "hash len")


def test_assets(seed):
    check(RESOURCE_TYPES == ("solar", "storage", "ev_charger", "flex_load"), "resource types")
    check(len(REQUIRED_FIELDS) == 6, "required fields")
    book = AssetBook(seed["accounts"])
    for rec in seed["assets"]:
        returned = book.append(rec)
        check(returned == rec and returned is not rec, "append copy")
    check(book.count() == len(seed["assets"]) == 10, "seed record count")
    check(len(book.history("AST-003")) == 2, "AST-003 history")
    check(book.get("AST-003")["version"] == 2, "latest version")
    check(book.get("AST-003", 1)["rated_kw"] == 60, "old version")
    expected = sorted(seed["assets"], key=lambda r: (r["asset_id"], r["version"]))
    check(book.freeze_digest() == canonical_hash(expected), "freeze digest")
    latest = book.get("AST-001")
    latest["rated_kw"] = 9999
    check(book.get("AST-001")["rated_kw"] == 120, "mutation isolation")
    check(book.history("AST-003")[0]["rated_kw"] == 60, "history copy")
    expect_code("ASSET_NOT_FOUND", book.get, "NOPE")
    expect_code("ASSET_NOT_FOUND", book.get, "AST-001", 2)
    expect_code("ASSET_DUPLICATE", book.append, dict(seed["assets"][0]))
    bad = dict(seed["assets"][0]); bad["version"] = 3
    expect_code("ASSET_VERSION_GAP", book.append, bad)
    bad = dict(seed["assets"][0]); bad["version"] = 2; bad["asset_id"] = "AST-900"
    expect_code("ASSET_VERSION_GAP", book.append, bad)
    bad = dict(seed["assets"][0]); bad["resource_type"] = "wind"
    expect_code("ASSET_UNKNOWN_TYPE", book.append, bad)
    bad = dict(seed["assets"][0]); bad["account_id"] = "ACC-99"
    expect_code("ASSET_UNKNOWN_ACCOUNT", book.append, bad)
    bad = dict(seed["assets"][0]); bad["asset_id"] = "AST-901"; bad["rated_kw"] = 0
    expect_code("ASSET_INVALID", book.append, bad)
    bad = dict(seed["assets"][0]); bad["asset_id"] = "AST-902"; bad["rated_kw"] = True
    expect_code("ASSET_INVALID", book.append, bad)
    bad = dict(seed["assets"][0]); bad["asset_id"] = "AST-903"; bad["version"] = 0
    expect_code("ASSET_INVALID", book.append, bad)
    bad = dict(seed["assets"][0]); del bad["meter_no"]
    expect_code("ASSET_INVALID", book.append, bad)
    expect_code("ASSET_INVALID", book.append, "not-a-dict")
    check(AssetBook().count() == 0, "empty book")
    free = AssetBook()
    free.append({"asset_id": "X", "account_id": "ANY", "meter_no": "M",
                 "resource_type": "solar", "rated_kw": 1, "version": 1})
    check(free.count() == 1, "no account restriction")


def test_metering():
    check(SLOT_MINUTES == 15 and SLOTS_PER_DAY == 96 and MAX_KW == 500.0, "constants")
    check(slot_of(0) == 0 and slot_of(14) == 0 and slot_of(15) == 1 and slot_of(1439) == 95, "slot_of")
    for bad in (-1, 1440, 9999, True, False, 15.0, "15", None):
        expect_code("METER_BAD_TS", slot_of, bad)
    res = align_day([{"ts_min": 0, "kw": 100}, {"ts_min": 15, "kw": 200}])
    check(len(res["aligned"]) == 96 and res["ok"] is True, "align size")
    check(res["aligned"][0]["kw"] == 100.0 and res["aligned"][1]["kw"] == 200.0, "observed")
    check(res["aligned"][95]["kw"] == 200.0, "trailing edge")
    check(res["missing_filled"] == 94 and res["bad_dropped"] == 0, "fill count")
    check(res["total_kwh"] == round((100 + 200 + 94 * 200) * 0.25, 2), "total kwh")
    check(sum(1 for e in res["ledger"] if e["action"] == "fill" and e["reason"] == "missing") == 94, "fill ledger")
    res = align_day([{"ts_min": 0, "kw": 10}, {"ts_min": 60, "kw": 50}])
    check([res["aligned"][i]["kw"] for i in (1, 2, 3, 4)] == [20.0, 30.0, 40.0, 50.0], "interpolation")
    check(res["aligned"][95]["kw"] == 50.0, "interpolation edge")
    res = align_day([{"ts_min": 0, "kw": 100}, {"ts_min": 0, "kw": 100}])
    check(any(e["action"] == "duplicate" for e in res["ledger"]), "duplicate")
    check(res["aligned"][0]["kw"] == 100.0, "duplicate kept")
    res = align_day([{"ts_min": 0, "kw": 100}, {"ts_min": 0, "kw": 120}, {"ts_min": 135, "kw": 50}])
    check(any(e["action"] == "conflict" for e in res["ledger"]), "conflict")
    check(res["aligned"][0]["kw"] == 50.0, "conflict slot filled from nearest")
    check(res["missing_filled"] == 95, "conflict missing counted")
    res = align_day([{"ts_min": 0, "kw": -1}, {"ts_min": 15, "kw": 501}, {"ts_min": 30, "kw": 500}])
    check(res["bad_dropped"] == 2, "bad dropped")
    check(res["aligned"][0]["kw"] == 500.0 and res["aligned"][1]["kw"] == 500.0, "drops filled")
    check(sum(1 for e in res["ledger"] if e["action"] == "drop" and e["reason"] == "out_of_range") == 2, "drop ledger")
    res = align_day([{"ts_min": 0, "kw": 100}, {"ts_min": 15, "kw": None}])
    check(res["aligned"][1]["kw"] == 100.0 and res["missing_filled"] == 95, "none skipped")
    expect_code("METER_BAD_VALUE", align_day, [{"ts_min": 0, "kw": "x"}])
    expect_code("METER_BAD_VALUE", align_day, [{"ts_min": 0, "kw": True}])
    expect_code("METER_BAD_TS", align_day, [{"ts_min": 1440, "kw": 1}])
    res = align_day([])
    check(res["aligned"][0]["kw"] == 0.0 and res["aligned"][95]["kw"] == 0.0, "all missing zero")
    check(res["missing_filled"] == 96 and res["total_kwh"] == 0.0 and res["ok"] is True, "all missing")
    check(len(res["ledger"]) == 96, "all missing ledger")


def _day(day_id, weekday, temp, value):
    return {"day_id": day_id, "weekday": weekday, "temp_c": temp, "load_kw": [value] * 96}


def test_baseline():
    days = [_day("A", 0, 20, 100), _day("B", 1, 30, 200), _day("C", 0, 25, 150), _day("D", 6, 20, 50)]
    target = {"day_id": "T", "weekday": 3, "temp_c": 22}
    res = similar_day_baseline(days, target, top_k=2)
    check(res["method"] == "similar_day", "similar method")
    check(res["day_ids"] == ["A", "C"], "similar ranking/weekend")
    check(res["confidence"] == 0.5, "similar confidence")
    check(all(v == 125.0 for v in res["values"]), "similar mean")
    check(res["lower"][0] == 100.0 and res["upper"][0] == 150.0, "similar band")
    res = similar_day_baseline(days, target)
    check(res["day_ids"] == ["A", "C", "B"] and res["confidence"] == 0.25, "default top_k")
    expect_code("BASELINE_NO_CANDIDATES", similar_day_baseline, [_day("D", 6, 20, 50)], target)
    bad = _day("E", 1, 20, 1); bad["load_kw"] = [1] * 95
    expect_code("BASELINE_BAD_DAY", similar_day_baseline, [bad], target)
    res = regression_baseline([_day("A", 0, 20, 100), _day("B", 1, 30, 200)],
                              {"day_id": "T", "weekday": 3, "temp_c": 25})
    check(res["method"] == "regression", "regression method")
    check(all(abs(v - 150.0) < 1e-9 for v in res["values"]), "regression values")
    check(res["lower"][0] == 142.5 and res["upper"][0] == 157.5, "regression band")
    expect_code("BASELINE_TOO_FEW_DAYS", regression_baseline, [_day("A", 0, 20, 100)], target)
    book = BaselineBook()
    v1 = book.publish(similar_day_baseline(days, target, top_k=2))
    v2 = book.publish(regression_baseline([_day("A", 0, 20, 100), _day("B", 1, 30, 200)], target))
    check((v1, v2) == (1, 2) and book.versions() == [1, 2], "publish versions")
    stored = book.get(1)
    check(stored["version"] == 1 and stored["method"] == "similar_day", "stored meta")
    check(stored["digest"] == canonical_hash({k: v for k, v in stored.items() if k != "digest"}), "digest")
    check(book.latest()["version"] == 2 and book.latest("similar_day")["version"] == 1, "latest")
    stored["values"][0] = -1
    check(book.get(1)["values"][0] == 125.0, "book copy")
    expect_code("BASELINE_BAD_METHOD", book.publish, {"method": "flat", "values": [0] * 96,
                                                       "lower": [0] * 96, "upper": [0] * 96})
    expect_code("BASELINE_BAD_LENGTH", book.publish, {"method": "regression", "values": [0] * 95,
                                                        "lower": [0] * 96, "upper": [0] * 96})
    expect_code("BASELINE_NOT_FOUND", book.get, 99)
    expect_code("BASELINE_NOT_FOUND", book.latest, "flat")


def test_events():
    book = EventBook()
    check(book.create("EV-1", 60, 10)["state"] == "invited", "create")
    expect_code("EVENT_DUPLICATE", book.create, "EV-1", 60)
    expect_code("EVENT_NOT_FOUND", book.get, "EV-404")
    expect_code("EVENT_BAD_STATE", book.advance, "EV-1", "bogus")
    expect_code("EVENT_ILLEGAL_TRANSITION", book.advance, "EV-1", "dispatched")
    expect_code("EVENT_NOT_OVERDUE", book.advance, "EV-1", "void", 60)
    expect_code("EVENT_NOT_OVERDUE", book.advance, "EV-1", "void", 59)
    book.advance("EV-1", "accepted", 30)
    check(len(book.history("EV-1")) == 1, "history count")
    check(book.history("EV-1")[0] == {"event_id": "EV-1", "from": "invited", "to": "accepted", "at_min": 30},
          "history entry")
    book.advance("EV-1", "void", 61)
    expect_code("EVENT_ILLEGAL_TRANSITION", book.advance, "EV-1", "accepted")
    book.create("EV-2", 10)
    book.create("EV-3", 20)
    book.create("EV-4", 20)
    book.advance("EV-3", "accepted", 5)
    check(book.expire_due(10) == [], "not overdue at equal time")
    check(book.expire_due(11) == ["EV-2"], "expire due")
    check(book.get("EV-2")["state"] == "void", "expired state")
    check(book.history("EV-2")[-1]["reason"] == "EXPIRED", "expired reason")
    check(book.expire_due(100) == ["EV-4"], "only invited events expire")
    book.create("EV-5", 100)
    book.advance("EV-5", "accepted")
    book.advance("EV-5", "dispatched")
    book.advance("EV-5", "evaluated")
    expect_code("EVENT_ILLEGAL_TRANSITION", book.advance, "EV-5", "void", 101)
    counts = book.counts()
    check(counts["void"] == 3 and counts["evaluated"] == 1 and counts["invited"] == 0 and counts["accepted"] == 1,
          "counts")
    check(set(counts) == set(STATES), "all states counted")
    check(book.history() == sorted(book.history(), key=lambda h: 0), "history copy ok")
    book.create("EV-6", 50)
    book.advance("EV-6", "void")
    check(book.get("EV-6")["state"] == "void", "void without at_min allowed")


def test_bids(seed):
    for bid in seed["bids"]:
        check(validate_bid(bid) is True, "seed bid valid")
    bid = seed["bids"][0]
    check(tiered_price(bid, 0) == 0.0 and tiered_price(bid, 25) == 275.0, "tiered low")
    check(tiered_price(bid, 50) == 550.0 and tiered_price(bid, 55) == 655.0, "tiered full")
    check(tiered_price(bid, 100) == 655.0, "tiered above offered")
    expect_code("BID_BAD_KW", tiered_price, bid, -1)
    res = settle_bid(bid, 30)
    check(res == {"response_kw": 30, "meets_min": True, "payment_cents": 330.0,
                  "penalty_cents": 0.0, "net_cents": 330.0}, "settle meets")
    res = settle_bid(bid, 20)
    check(res == {"response_kw": 20, "meets_min": False, "payment_cents": 220.0,
                  "penalty_cents": 30.0, "net_cents": 190.0}, "settle short")
    res = settle_bid(bid, 100)
    check(res["response_kw"] == 55 and res["meets_min"] is True and res["payment_cents"] == 655.0,
          "settle clamp high")
    res = settle_bid(bid, -5)
    check(res["response_kw"] == 0 and res["meets_min"] is False and res["penalty_cents"] == 110.0,
          "settle clamp low")
    bad = dict(bid); del bad["tiers"]
    expect_code("BID_INVALID", validate_bid, bad)
    bad = dict(bid); bad["offered_kw"] = 0
    expect_code("BID_INVALID", validate_bid, bad)
    bad = dict(bid); bad["offered_kw"] = True
    expect_code("BID_INVALID", validate_bid, bad)
    bad = dict(bid); bad["min_response_rate"] = 0
    expect_code("BID_MIN_RATE", validate_bid, bad)
    bad = dict(bid); bad["min_response_rate"] = 1.01
    expect_code("BID_MIN_RATE", validate_bid, bad)
    bad = dict(bid); bad["penalty_cents_per_kwh"] = -1
    expect_code("BID_PENALTY", validate_bid, bad)
    bad = dict(bid); bad["tiers"] = []
    expect_code("BID_INVALID", validate_bid, bad)
    bad = dict(bid); bad["tiers"] = [{"from_kw": 0, "to_kw": 30, "price_cents_per_kwh": 11},
                                     {"from_kw": 40, "to_kw": 55, "price_cents_per_kwh": 21}]
    expect_code("BID_TIER_GAP", validate_bid, bad)
    bad = dict(bid); bad["tiers"] = [{"from_kw": 0, "to_kw": 50, "price_cents_per_kwh": 11}]
    expect_code("BID_TIER_GAP", validate_bid, bad)
    bad = dict(bid); bad["tiers"] = [{"from_kw": 0, "to_kw": 0, "price_cents_per_kwh": 11},
                                     {"from_kw": 0, "to_kw": 55, "price_cents_per_kwh": 21}]
    expect_code("BID_TIER_INVALID", validate_bid, bad)
    bad = dict(bid); bad["tiers"] = [{"from_kw": 0, "to_kw": 55, "price_cents_per_kwh": -1}]
    expect_code("BID_TIER_INVALID", validate_bid, bad)


def test_aggregate():
    units = [
        {"unit_id": "U1", "region": "R1", "feeder": "F1", "available_kw": 100, "priority": "primary"},
        {"unit_id": "U2", "region": "R1", "feeder": "F1", "available_kw": 60, "priority": "backup"},
        {"unit_id": "U3", "region": "R2", "feeder": "F2", "available_kw": 40},
    ]
    constraints = {"region_kw": {"R1": 120}, "feeder_kw": {"F1": 80}}
    cap = available_capacity(units, constraints)
    check(cap == {"R1": 40, "R2": 40}, "available capacity %r" % (cap,))
    check(available_capacity([{"unit_id": "A", "region": "R1", "available_kw": 10}]
                             , {}) == {"R1": 10}, "basic capacity")
    expect_code("AGG_BAD_CAPACITY", available_capacity,
                [{"unit_id": "A", "region": "R1", "available_kw": -1}], {})
    res = dispatch_order(units, 150, constraints)
    check(res["allocated"] == [{"unit_id": "U1", "kw": 80, "layer": 1},
                                {"unit_id": "U3", "kw": 40, "layer": 1}],
          "dispatch allocation %r" % (res["allocated"],))
    check(res["allocated_kw"] == 120 and res["unserved_kw"] == 30, "dispatch totals")
    res = layered_dispatch(units, 150, constraints)
    check(res["layers"][0] == [{"unit_id": "U1", "kw": 80, "layer": 1},
                               {"unit_id": "U3", "kw": 40, "layer": 1}], "layer 1 %r" % (res["layers"][0],))
    check(res["layers"][1] == [] and res["allocated_kw"] == 120 and res["unserved_kw"] == 30,
          "layer 2 feeder exhausted")
    units2 = [
        {"unit_id": "U1", "region": "R1", "feeder": "F1", "available_kw": 40, "priority": "primary"},
        {"unit_id": "U2", "region": "R1", "feeder": "F1", "available_kw": 60, "priority": "backup"},
    ]
    res = layered_dispatch(units2, 80, {})
    check(res["layers"] == [[{"unit_id": "U1", "kw": 40, "layer": 1}],
                             [{"unit_id": "U2", "kw": 40, "layer": 2}]], "layers split")
    check(res["allocated_kw"] == 80 and res["unserved_kw"] == 0, "layers totals")
    res = dispatch_order(units2, 100, {})
    check([a["unit_id"] for a in res["allocated"]] == ["U2", "U1"] and res["unserved_kw"] == 0,
          "rank by available")


def test_verify():
    check(response_amount(100, 90) == 10.0, "response positive")
    check(response_amount(90, 100) == 0.0, "response floor")
    check(response_amount(100, 100) == 0.0, "response zero")
    expect_code("VERIFY_BAD_INPUT", response_amount, "x", 1)
    expect_code("VERIFY_BAD_INPUT", response_amount, True, 1)
    res = settlement_amount(10, 25, 5)
    check(res == {"gross_cents": 250.0, "assessment_cents": 5.0, "subsidy_cents": 245.0}, "settlement")
    res = settlement_amount(10, 25, 300)
    check(res["subsidy_cents"] == 0.0, "settlement subsidy floor")
    expect_code("VERIFY_BAD_INPUT", settlement_amount, "x", 1)
    res = verify_event([100, 100], [90, 95], 25, 10)
    check(res["response"] == [10.0, 5.0], "event responses")
    check(res["total_kwh"] == 3.75 and res["meets"] is True and res["ok"] is True, "event totals")
    check(res["settlement"] == {"gross_cents": 93.75, "assessment_cents": 10.0, "subsidy_cents": 83.75},
          "event settlement")
    expect_code("VERIFY_LENGTH", verify_event, [1, 2], [1], 10)
    expect_code("VERIFY_BAD_INPUT", verify_event, [1], ["x"], 10)
    res = verify_event([100], [100], 25)
    check(res["total_kwh"] == 0.0 and res["meets"] is False and res["ok"] is True, "event no response")


def test_recon():
    def rec(rid, amount, rate=0.5, unit="kwh"):
        return {"record_id": rid, "amount_cents": amount, "rate": rate, "unit": unit}
    a = [rec("R1", 100), rec("R2", 200), rec("R3", 300), rec("R4", 400), rec("R5", 500)]
    b = [rec("R1", 101), rec("R2", 210), rec("R3", 300, rate=0.6), rec("R4", 400, unit="mwh"), rec("R5", 500)]
    c = [{"record_id": "R1", "amount_cents": 101}, {"record_id": "R2", "amount_cents": 200},
         {"record_id": "R3", "amount_cents": 300}, {"record_id": "R4", "amount_cents": 400}]
    res = reconcile(a, b, c, tolerance_cents=1)
    kinds = [(d["record_id"], d["kind"]) for d in res["diffs"]]
    check(kinds == [("R2", "amount_mismatch"), ("R3", "rate_mismatch"),
                    ("R4", "unit_mismatch"), ("R5", "amount_missing")], "diffs %r" % (kinds,))
    check(res["checked"] == 5 and res["ok"] is False, "recon counts")
    check(trial_balance(res["diffs"]) == {"amount_mismatch": 1, "rate_mismatch": 1,
                                           "unit_mismatch": 1, "amount_missing": 1}, "trial balance")
    res = reconcile(a, b, c, tolerance_cents=10)
    check([d["kind"] for d in res["diffs"]] == ["rate_mismatch", "unit_mismatch", "amount_missing"],
          "tolerance passes amount")
    same = [rec("R1", 100)]
    res = reconcile(same, same, same)
    check(res == {"diffs": [], "checked": 1, "ok": True}, "recon clean")
    check(trial_balance([]) == {}, "empty trial balance")


def test_batch():
    eng = ImportEngine()
    rows = [{"id": 1}, {"id": 2}]
    check(eng.stage("b1", 1, rows) == {"batch_id": "b1", "replayed": False, "version": 1}, "stage first")
    check(eng.stage("b1", 1, rows) == {"batch_id": "b1", "replayed": True, "version": 1}, "replay")
    expect_code("BATCH_CONFLICT", eng.stage, "b1", 1, [{"id": 9}])
    expect_code("BATCH_CONFLICT", eng.stage, "b1", 5, rows)
    expect_code("SEQ_GAP", eng.stage, "b2", 2, rows)
    expect_code("SEQ_STALE", eng.stage, "b2", 0, rows)
    expect_code("SEQ_INVALID", eng.stage, "b2", True, rows)
    expect_code("SEQ_INVALID", eng.stage, "b2", "1", rows)
    expect_code("BATCH_BAD_ROWS", eng.stage, "b2", 1, [{"nope": 1}])
    expect_code("BATCH_BAD_ROWS", eng.stage, "b2", 1, "not-a-list")
    rows[0]["id"] = 999
    expect_code("BATCH_CONFLICT", eng.stage, "b1", 1, rows)
    check(eng.confirmed_count() == 0, "none confirmed")
    eng.confirm("b1")
    check(eng.confirmed_count() == 1, "confirmed")
    expect_code("BATCH_CONFLICT", eng.stage, "b1", 1, [{"id": 1}])
    expect_code("BATCH_NOT_STAGED", eng.confirm, "b1")
    check(eng.stage("b2", 2, [{"id": 3}])["version"] == 2, "second batch version")
    eng.rollback("b2")
    expect_code("BATCH_NOT_STAGED", eng.rollback, "b2")
    check(eng.stage("b3", 2, [{"id": 4}])["version"] == 3, "reuse seq after rollback")
    snap = eng.snapshot()
    check(snap["seq"] == 2 and snap["version"] == 3 and snap["staged"] == ["b3"]
          and snap["confirmed"] == ["b1"], "snapshot %r" % (snap,))
    expect_code("BATCH_NOT_STAGED", eng.rollback, "b1")
    expect_code("BATCH_NOT_STAGED", eng.confirm, "missing")
    fresh = ImportEngine()
    expect_code("SEQ_STALE", fresh.stage, "x", 0, [{"id": 1}])
    check(fresh.stage("x", 1, [{"id": 1}])["version"] == 1, "fresh engine first seq is 1")


def test_migration(legacy):
    check(TABLE_MAP == {"t_asset": "asset", "t_meter": "meter_reading", "t_event": "dr_event",
                        "t_bid": "dr_bid", "t_settle": "settlement"}, "table map")
    check(map_table("t_asset") == "asset" and map_table("t_meter") == "meter_reading", "map table")
    expect_code("MIG_UNKNOWN_TABLE", map_table, "t_unknown")
    check(map_table("t_bid") == "dr_bid" and map_table("t_event") == "dr_event", "map table 2")
    row = legacy["tables"]["t_settle"][0]
    mapped = map_row("t_settle", row)
    check(mapped == {"settleId": row["settle_id"], "eventId": row["event_id"],
                     "amountCents": row["amount_cents"], "_table": "settlement"},
          "map row %r" % (mapped,))
    check(map_row("t_asset", legacy["tables"]["t_asset"][0])["_table"] == "asset", "map row asset")
    expect_code("MIG_UNKNOWN_TABLE", map_row, "t_unknown", {"a": 1})
    plan = plan_migration(legacy["tables"])
    check(plan["total_rows"] == 154, "plan total rows")
    check([t["from"] for t in plan["tables"]] == ["t_asset", "t_bid", "t_event", "t_meter", "t_settle"],
          "plan sorted")
    for entry in plan["tables"]:
        rows = legacy["tables"][entry["from"]]
        check(entry["rows"] == len(rows) and entry["sha256"] == canonical_hash(rows),
              "plan hash %s" % entry["from"])
    new_tables = {entry["to"]: [{} for _ in range(entry["rows"])] for entry in plan["tables"]}
    res = dual_run_compare(legacy["tables"], new_tables)
    check(res["matched"] == 5 and res["total"] == 5 and res["issues"] == [] and res["ok"] is True,
          "dual run ok")
    new_tables["asset"] = new_tables["asset"][:-1]
    res = dual_run_compare(legacy["tables"], new_tables)
    check(res["matched"] == 4 and res["total"] == 5 and res["ok"] is False and len(res["issues"]) == 1,
          "dual run mismatch")
    check(res["issues"][0]["table"] == "asset" and res["issues"][0]["legacy"] == 10
          and res["issues"][0]["new"] == 9, "issue detail")
    check(cutover_check(True, 154) == {"ok": True, "new_count": 154}, "cutover ok")
    expect_code("MIG_OLD_NOT_READONLY", cutover_check, False, 154)
    total = sum(int(r["amount_cents"]) for r in legacy["tables"]["t_settle"])
    check(total == 228770 and legacy["meta"]["settlement_total"] == 228770, "settlement total")


def main():
    seed = load_seed()
    legacy = load_legacy()
    test_common()
    test_assets(seed)
    test_metering()
    test_baseline()
    test_events()
    test_bids(seed)
    test_aggregate()
    test_verify()
    test_recon()
    test_batch()
    test_migration(legacy)
    print("SMOKE_OK checks=%d seed=%s assets=%d events=%d bids=%d settles=%d legacy_rows=%d" % (
        CHECKS, seed["seed"], len(seed["assets"]), len(seed["events"]), len(seed["bids"]),
        len(seed["settles"]), legacy["meta"]["total_rows"]))


if __name__ == "__main__":
    main()
