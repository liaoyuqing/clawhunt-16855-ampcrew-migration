"""Grading suites for the AmpCrew energy-dispatch migration task (10 suites, stdlib unittest)."""
import copy
import json
import os
import sys
import unittest

APP = os.environ.get("AMP_APP", "/app")
if APP not in sys.path:
    sys.path.insert(0, APP)

from ampcrew import AmpError  # noqa: E402
from ampcrew.assets import AssetBook  # noqa: E402
from ampcrew.metering import align_day, slot_of  # noqa: E402
from ampcrew.baseline import BaselineBook, regression_baseline, similar_day_baseline  # noqa: E402
from ampcrew.events import EventBook  # noqa: E402
from ampcrew.bids import settle_bid, tiered_price, validate_bid  # noqa: E402
from ampcrew.aggregate import available_capacity, layered_dispatch  # noqa: E402
from ampcrew.verify import response_amount, settlement_amount, verify_event  # noqa: E402
from ampcrew.recon import reconcile, trial_balance  # noqa: E402
from ampcrew.batch import ImportEngine  # noqa: E402
from ampcrew.migration import cutover_check, dual_run_compare, map_row, map_table, plan_migration  # noqa: E402


def _asset(**kw):
    base = {"asset_id": "AST-001", "account_id": "ACC-001", "meter_no": "MTR-001",
            "resource_type": "solar", "rated_kw": 120, "version": 1}
    base.update(kw)
    return base


class Suite01Asset(unittest.TestCase):
    def test_append_first_version(self):
        book = AssetBook(accounts=["ACC-001"])
        rec = book.append(_asset())
        self.assertEqual(rec["version"], 1)
        self.assertEqual(book.count(), 1)
        self.assertEqual(book.get("AST-001")["rated_kw"], 120)

    def test_next_version_ok_and_history(self):
        book = AssetBook()
        book.append(_asset())
        book.append(_asset(version=2, rated_kw=150))
        hist = book.history("AST-001")
        self.assertEqual([h["version"] for h in hist], [1, 2])
        self.assertEqual(book.get("AST-001", 1)["rated_kw"], 120)
        self.assertEqual(book.get("AST-001")["rated_kw"], 150)

    def test_duplicate_version_rejected(self):
        book = AssetBook()
        book.append(_asset())
        with self.assertRaises(AmpError) as ctx:
            book.append(_asset())
        self.assertEqual(ctx.exception.code, "ASSET_DUPLICATE")

    def test_version_gap_rejected(self):
        book = AssetBook()
        with self.assertRaises(AmpError) as ctx:
            book.append(_asset(version=2))
        self.assertEqual(ctx.exception.code, "ASSET_VERSION_GAP")

    def test_unknown_type_and_account(self):
        book = AssetBook(accounts=["ACC-001"])
        with self.assertRaises(AmpError) as ctx:
            book.append(_asset(resource_type="wind"))
        self.assertEqual(ctx.exception.code, "ASSET_UNKNOWN_TYPE")
        with self.assertRaises(AmpError) as ctx:
            book.append(_asset(account_id="ACC-999"))
        self.assertEqual(ctx.exception.code, "ASSET_UNKNOWN_ACCOUNT")

    def test_returns_copy_is_frozen(self):
        book = AssetBook()
        book.append(_asset())
        got = book.get("AST-001")
        got["rated_kw"] = 999
        self.assertEqual(book.get("AST-001")["rated_kw"], 120)

    def test_freeze_digest_stable(self):
        book = AssetBook()
        book.append(_asset())
        book.append(_asset(version=2, rated_kw=150))
        self.assertEqual(book.freeze_digest(), book.freeze_digest())
        book2 = AssetBook()
        book2.append(_asset(asset_id="AST-002"))
        self.assertNotEqual(book.freeze_digest(), book2.freeze_digest())


class Suite02Metering(unittest.TestCase):
    def _full(self):
        return [{"ts_min": i * 15, "kw": 100.0} for i in range(96)]

    def test_slot_of(self):
        self.assertEqual(slot_of(0), 0)
        self.assertEqual(slot_of(15), 1)
        self.assertEqual(slot_of(1425), 95)
        with self.assertRaises(AmpError):
            slot_of(1440)

    def test_align_full_day(self):
        out = align_day(self._full())
        self.assertEqual(len(out["aligned"]), 96)
        self.assertEqual(out["missing_filled"], 0)
        self.assertEqual(out["total_kwh"], round(100.0 * 96 * 0.25, 2))

    def test_missing_slot_linear_fill(self):
        rows = self._full()
        rows[49]["kw"] = None
        out = align_day(rows)
        self.assertEqual(out["missing_filled"], 1)
        self.assertEqual(out["aligned"][49]["kw"], 100.0)
        self.assertTrue(any(e["action"] == "fill" for e in out["ledger"]))

    def test_interpolate_between_values(self):
        rows = [{"ts_min": 0, "kw": 10.0}, {"ts_min": 30, "kw": 30.0}]
        out = align_day(rows)
        self.assertEqual(out["aligned"][1]["kw"], 20.0)
        self.assertEqual(out["aligned"][2]["kw"], 30.0)

    def test_out_of_range_dropped(self):
        rows = self._full()
        rows.append({"ts_min": 0, "kw": 999.0})
        out = align_day(rows)
        self.assertGreaterEqual(out["bad_dropped"], 1)
        self.assertTrue(any(e["reason"] == "out_of_range" for e in out["ledger"]))

    def test_conflict_marks_slot_missing(self):
        rows = self._full()
        rows.append({"ts_min": 0, "kw": 55.0})
        out = align_day(rows)
        self.assertEqual(out["aligned"][0]["kw"], 100.0)
        self.assertTrue(any(e["reason"] == "conflict" for e in out["ledger"]))


class Suite03Baseline(unittest.TestCase):
    def _days(self):
        days = []
        for i in range(6):
            load = [100.0 + i + j * 0.1 for j in range(96)]
            days.append({"day_id": "D-%02d" % i, "weekday": (i % 7), "temp_c": 20.0 + i, "load_kw": load})
        return days

    def test_similar_day_picks_nearest(self):
        days = self._days()
        res = similar_day_baseline(days, {"day_id": "D-99", "weekday": 3, "temp_c": 22.2}, top_k=2)
        self.assertEqual(len(res["values"]), 96)
        self.assertEqual(res["method"], "similar_day")
        self.assertEqual(len(res["lower"]), 96)
        self.assertEqual(len(res["upper"]), 96)

    def test_regression_shape(self):
        days = self._days()
        res = regression_baseline(days, {"day_id": "D-99", "temp_c": 23.0})
        self.assertEqual(len(res["values"]), 96)
        self.assertEqual(res["method"], "regression")
        self.assertTrue(all(l <= v <= u for l, v, u in zip(res["lower"], res["values"], res["upper"])))

    def test_baseline_book_versions(self):
        book = BaselineBook()
        res = similar_day_baseline(self._days(), {"day_id": "D-99", "weekday": 1, "temp_c": 21.0})
        v1 = book.publish(res)
        self.assertEqual(v1, 1)
        self.assertEqual(book.get(1)["version"], 1)
        self.assertIn("digest", book.get(1))
        self.assertEqual(book.latest("similar_day")["version"], 1)

    def test_bad_method_rejected(self):
        book = BaselineBook()
        with self.assertRaises(AmpError):
            book.publish({"method": "nope", "values": [0.0] * 96, "lower": [0.0] * 96, "upper": [0.0] * 96})


class Suite04Events(unittest.TestCase):
    def test_lifecycle(self):
        book = EventBook()
        book.create("EV-1", 100)
        self.assertEqual(book.get("EV-1")["state"], "invited")
        book.advance("EV-1", "accepted")
        book.advance("EV-1", "dispatched")
        book.advance("EV-1", "evaluated")
        self.assertEqual(book.get("EV-1")["state"], "evaluated")

    def test_illegal_backwards(self):
        book = EventBook()
        book.create("EV-1", 100)
        book.advance("EV-1", "accepted")
        with self.assertRaises(AmpError) as ctx:
            book.advance("EV-1", "invited")
        self.assertEqual(ctx.exception.code, "EVENT_ILLEGAL_TRANSITION")

    def test_duplicate_event(self):
        book = EventBook()
        book.create("EV-1", 100)
        with self.assertRaises(AmpError) as ctx:
            book.create("EV-1", 100)
        self.assertEqual(ctx.exception.code, "EVENT_DUPLICATE")

    def test_expire_due_void(self):
        book = EventBook()
        book.create("EV-1", 50)
        self.assertEqual(book.expire_due(60), ["EV-1"])
        self.assertEqual(book.get("EV-1")["state"], "void")
        self.assertIn("EXPIRED", [h.get("reason") for h in book.history("EV-1")])

    def test_void_requires_overdue(self):
        book = EventBook()
        book.create("EV-1", 100)
        with self.assertRaises(AmpError) as ctx:
            book.advance("EV-1", "void", at_min=50)
        self.assertEqual(ctx.exception.code, "EVENT_NOT_OVERDUE")


class Suite05Bids(unittest.TestCase):
    def _bid(self):
        return {"bid_id": "B-1", "event_id": "EV-1", "participant_id": "P-1", "offered_kw": 100,
                "tiers": [{"from_kw": 0, "to_kw": 50, "price_cents_per_kwh": 10},
                          {"from_kw": 50, "to_kw": 100, "price_cents_per_kwh": 20}],
                "min_response_rate": 0.5, "penalty_cents_per_kwh": 5}

    def test_validate_ok(self):
        self.assertTrue(validate_bid(self._bid()))

    def test_tier_gap_detected(self):
        bad = self._bid()
        bad["tiers"][1]["from_kw"] = 60
        with self.assertRaises(AmpError) as ctx:
            validate_bid(bad)
        self.assertEqual(ctx.exception.code, "BID_TIER_GAP")

    def test_tiered_price(self):
        self.assertEqual(tiered_price(self._bid(), 25), 250.0)
        self.assertEqual(tiered_price(self._bid(), 75), 50 * 10 + 25 * 20)

    def test_min_response_rate_penalty(self):
        out = settle_bid(self._bid(), 30)
        self.assertFalse(out["meets_min"])
        self.assertGreater(out["penalty_cents"], 0)
        self.assertEqual(out["net_cents"], round(out["payment_cents"] - out["penalty_cents"], 2))

    def test_meets_min_no_penalty(self):
        out = settle_bid(self._bid(), 60)
        self.assertTrue(out["meets_min"])
        self.assertEqual(out["penalty_cents"], 0)


class Suite06Aggregate(unittest.TestCase):
    def _units(self):
        return [{"unit_id": "U-1", "region": "R1", "feeder": "F1", "available_kw": 100, "priority": "primary"},
                {"unit_id": "U-2", "region": "R1", "feeder": "F1", "available_kw": 80, "priority": "primary"},
                {"unit_id": "U-3", "region": "R1", "feeder": "F2", "available_kw": 60, "priority": "backup"}]

    def test_available_capacity_region_limit(self):
        caps = available_capacity(self._units(), {"region_kw": {"R1": 150}, "feeder_kw": {}})
        self.assertEqual(caps["R1"], 150)

    def test_feeder_limit_reduces(self):
        caps = available_capacity(self._units(), {"region_kw": {}, "feeder_kw": {"F1": 120}})
        self.assertEqual(caps["R1"], 120 + 60)

    def test_layered_dispatch(self):
        out = layered_dispatch(self._units(), 150, {"feeder_kw": {"F1": 120}})
        self.assertEqual(out["allocated_kw"], 150)
        self.assertEqual(out["unserved_kw"], 0)
        self.assertEqual(len(out["layers"]), 2)

    def test_unserved_when_short(self):
        out = layered_dispatch(self._units(), 999, {"feeder_kw": {}})
        self.assertEqual(out["allocated_kw"], 240)
        self.assertEqual(out["unserved_kw"], 759)


class Suite07Verify(unittest.TestCase):
    def test_response_amount(self):
        self.assertEqual(response_amount(100.0, 60.0), 40.0)
        self.assertEqual(response_amount(60.0, 100.0), 0.0)

    def test_settlement_amount(self):
        out = settlement_amount(10.0, 100, 50)
        self.assertEqual(out["gross_cents"], 1000.0)
        self.assertEqual(out["subsidy_cents"], 950.0)
        self.assertEqual(settlement_amount(1.0, 10, 1000)["subsidy_cents"], 0.0)

    def test_verify_event_totals(self):
        out = verify_event([100, 100, 100, 100], [60, 70, 80, 90], 100)
        self.assertEqual(out["total_kwh"], round((40 + 30 + 20 + 10) * 0.25, 2))
        self.assertEqual(out["settlement"]["subsidy_cents"], out["total_kwh"] * 100)

    def test_length_mismatch(self):
        with self.assertRaises(AmpError):
            verify_event([1, 2], [1], 10)


class Suite08Recon(unittest.TestCase):
    def _rows(self):
        a = [{"record_id": "R1", "amount_cents": 100, "rate": 5, "unit": "kwh"},
             {"record_id": "R2", "amount_cents": 200, "rate": 5, "unit": "kwh"}]
        b = copy.deepcopy(a)
        c = [{"record_id": "R1", "amount_cents": 100}, {"record_id": "R2", "amount_cents": 200}]
        return a, b, c

    def test_clean_reconcile(self):
        a, b, c = self._rows()
        out = reconcile(a, b, c)
        self.assertTrue(out["ok"])
        self.assertEqual(out["checked"], 2)

    def test_amount_mismatch(self):
        a, b, c = self._rows()
        c[1]["amount_cents"] = 999
        out = reconcile(a, b, c)
        self.assertFalse(out["ok"])
        self.assertTrue(any(d["kind"] == "amount_mismatch" for d in out["diffs"]))

    def test_trial_balance_counts(self):
        diffs = [{"kind": "amount_mismatch"}, {"kind": "amount_mismatch"}, {"kind": "rate_mismatch"}]
        self.assertEqual(trial_balance(diffs), {"amount_mismatch": 2, "rate_mismatch": 1})


class Suite09Batch(unittest.TestCase):
    def test_stage_confirm_flow(self):
        eng = ImportEngine()
        out = eng.stage("B-1", 1, [{"id": "x"}])
        self.assertFalse(out["replayed"])
        eng.confirm("B-1")
        self.assertEqual(eng.confirmed_count(), 1)

    def test_replay_idempotent(self):
        eng = ImportEngine()
        first = eng.stage("B-1", 1, [{"id": "x"}])
        again = eng.stage("B-1", 1, [{"id": "x"}])
        self.assertTrue(again["replayed"])
        self.assertEqual(first["version"], again["version"])

    def test_conflict_and_gap(self):
        eng = ImportEngine()
        eng.stage("B-1", 1, [{"id": "x"}])
        with self.assertRaises(AmpError) as ctx:
            eng.stage("B-1", 1, [{"id": "y"}])
        self.assertEqual(ctx.exception.code, "BATCH_CONFLICT")
        with self.assertRaises(AmpError) as ctx:
            eng.stage("B-2", 5, [{"id": "z"}])
        self.assertEqual(ctx.exception.code, "SEQ_GAP")

    def test_rollback_before_confirm(self):
        eng = ImportEngine()
        eng.stage("B-1", 1, [{"id": "x"}])
        eng.rollback("B-1")
        self.assertEqual(eng.confirmed_count(), 0)
        out = eng.stage("B-1", 1, [{"id": "x"}])
        self.assertFalse(out["replayed"])


class Suite10Migration(unittest.TestCase):
    def test_map_table(self):
        self.assertEqual(map_table("t_asset"), "asset")
        with self.assertRaises(AmpError):
            map_table("t_nope")

    def test_map_row_camel(self):
        out = map_row("t_asset", {"asset_id": "A", "rated_kw": 10})
        self.assertEqual(out["assetId"], "A")
        self.assertEqual(out["ratedKw"], 10)
        self.assertEqual(out["_table"], "asset")

    def test_plan_migration_deterministic(self):
        tables = {"t_asset": [{"a": 1}], "t_event": [{"b": 2}, {"c": 3}]}
        p1 = plan_migration(tables)
        p2 = plan_migration(tables)
        self.assertEqual(p1, p2)
        self.assertEqual(p1["total_rows"], 3)

    def test_dual_run_compare(self):
        legacy = {"t_asset": [{"a": 1}]}
        good = {"asset": [{"a": 1}]}
        self.assertTrue(dual_run_compare(legacy, good)["ok"])
        bad = {"asset": []}
        self.assertFalse(dual_run_compare(legacy, bad)["ok"])

    def test_cutover_requires_readonly(self):
        self.assertTrue(cutover_check(True, 1)["ok"])
        with self.assertRaises(AmpError):
            cutover_check(False, 1)


SUITES = ["Suite01Asset", "Suite02Metering", "Suite03Baseline", "Suite04Events", "Suite05Bids",
          "Suite06Aggregate", "Suite07Verify", "Suite08Recon", "Suite09Batch", "Suite10Migration"]


if __name__ == "__main__":
    unittest.main()
