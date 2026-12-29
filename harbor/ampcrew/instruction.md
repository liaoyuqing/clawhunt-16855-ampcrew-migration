# AmpCrew: migrate an energy-dispatch platform from the legacy stack to the new grid stack (synthetic benchmark task)

## Scenario

`/app` holds a frozen snapshot of **AmpCrew**, a fictional virtual power plant demand-response aggregation platform
(energy dispatch domain). The legacy side is a MySQL 5.7 style dump (`legacy/legacy_dump.json`) with Python
processors (`legacy/processors/`): `drd_proc` (demand-response events), `aggd_proc` (aggregate capacity),
`settled_proc` (settlement totals), `based_proc` (flat baseline). The target side is a FastAPI + PostgreSQL 18 /
TimescaleDB + Kafka 3.7 style model (Python package contract only).

Your job is to implement the migration and dispatch engine as the Python package `/app/ampcrew` (stdlib only,
Python 3.11+), so that the legacy asset dossiers, meter curves, baselines, events, bids, aggregate dispatch,
verification, reconciliation and settlement data are mapped entry by entry into the new stack, with per-item
reconciliation and a read-only legacy snapshot. The same engine is graded on the dispatch invariants that the
migration must preserve: frozen asset versions, 15-minute metering alignment, baseline methods, event state
machines, bid pricing, aggregate constraints, response settlement, three-way reconciliation, bulk import
idempotency and the table-by-table cutover.

Do **not** edit anything under `/app/legacy`, `/app/seed`, `/app/tools`; the legacy snapshot must stay
byte-identical. Do not use network access. Write only inside `/app/ampcrew`.

## Package layout and error contract

Implement modules `ampcrew/assets.py`, `metering.py`, `baseline.py`, `events.py`, `bids.py`,
`aggregate.py`, `verify.py`, `recon.py`, `batch.py`, `migration.py`, `common.py`.
`ampcrew/__init__.py` defines:

```python
class AmpError(Exception):
    def __init__(self, code, detail=""):
        super().__init__(code)
        self.code = code; self.detail = str(detail)
```

Every validation failure below raises `AmpError` with the listed stable `code`. `common.canonical_json(obj)`
is `json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)`; `common.canonical_hash(obj)`
is the hex SHA-256 of its UTF-8 bytes. Integer helpers must reject `bool` and non-`int` values.
`common.camel_case("asset_id") == "assetId"`.

## 1. `assets.py` - frozen asset dossiers

`RESOURCE_TYPES = ("solar", "storage", "ev_charger", "flex_load")`, `REQUIRED_FIELDS = ("asset_id",
"account_id", "meter_no", "resource_type", "rated_kw", "version")`.
`AssetBook(accounts=None)`: `append(record) -> dict` validates a record: dict; all REQUIRED_FIELDS present
(`ASSET_INVALID`); resource_type in RESOURCE_TYPES (`ASSET_UNKNOWN_TYPE`); account_id in accounts when the
book has accounts (`ASSET_UNKNOWN_ACCOUNT`); rated_kw int > 0 (`ASSET_INVALID`); version int >= 1
(`ASSET_INVALID`). Versions per asset are append-only: a duplicate version -> `ASSET_DUPLICATE`; a version
must equal the previous version + 1 (first = 1) else `ASSET_VERSION_GAP`. `append` returns a copy.
`get(asset_id, version=None)` returns a copy (latest when version is None) else `ASSET_NOT_FOUND`.
`history(asset_id) -> list`; `count() -> int`; `freeze_digest() -> str` is canonical_hash of records sorted
by (asset_id, version). Mutating a returned record must not change the book.

## 2. `metering.py` - 15-minute metering curve alignment

`SLOT_MINUTES = 15`, `SLOTS_PER_DAY = 96`, `MAX_KW = 500.0`. `slot_of(ts_min) -> int` is `ts_min // 15`;
an int outside [0, 1440) or bool -> `METER_BAD_TS`.
`align_day(readings) -> dict` takes readings `{"ts_min","kw"}`: kw None is skipped; non-numeric kw ->
`METER_BAD_VALUE`; kw < 0 or > MAX_KW is dropped to the ledger (action `drop`, reason `out_of_range`);
an identical duplicate logs `duplicate` and is skipped; a conflicting duplicate logs `conflict` and sets
that slot invalid (missing). Missing slots are filled by linear interpolation between nearest non-missing
neighbours, rounded to 1 decimal; edges take the nearest value; all-missing -> 0.0; each fill is logged
(action `fill`, reason `missing`). Return `{"aligned":[{"slot":i,"kw":...}...96], "ledger":[...],
"missing_filled": n, "bad_dropped": n, "total_kwh": round(sum(kw)*0.25,2), "ok": True}`.

## 3. `baseline.py` - baseline load, two methods with confidence bands

`similar_day_baseline(days, target, top_k=3)`: days have `day_id, weekday, temp_c, load_kw` (len 96,
else `BASELINE_BAD_DAY`). Candidates exclude target day_id and require same weekend flag (weekday >= 5);
ranked by (abs(temp_c - target temp_c), day_id), take top_k (none -> `BASELINE_NO_CANDIDATES`). Per slot:
mean, population std; spread = max(0.05*mean, std); lower = max(0, mean-spread) rounded 1; upper =
mean+spread rounded 1. Response dict: method `similar_day`, day_ids, values, lower, upper, confidence
= round(1 - len(chosen)/(len(candidates)+1), 2).
`regression_baseline(days, target)`: per-slot OLS of load on temp_c (needs >=2 days, else
`BASELINE_TOO_FEW_DAYS`), values/lower/upper plus method `regression`.
`BaselineBook()`: `publish(result) -> int` (version numbers start at 1; unknown method -> `BASELINE_BAD_METHOD`;
values / lower / upper length != 96 -> `BASELINE_BAD_LENGTH`) stores a copy with `version` and
`digest` = canonical_hash of the stored dict; `get(version)` -> copy or `BASELINE_NOT_FOUND`;
`latest(method=None)`; `versions()`.

## 4. `events.py` - demand-response event lifecycle

`STATES = ("invited", "accepted", "dispatched", "evaluated", "void")`; LEGAL transitions: invited ->
accepted | void; accepted -> dispatched | void; dispatched -> evaluated; evaluated -> (); void -> ().
`EventBook()`: `create(event_id, deadline_min, offered_kw=0)` -> state `invited` (duplicate ->
`EVENT_DUPLICATE`); `get(event_id)` -> copy (`EVENT_NOT_FOUND`); `advance(event_id, to_state, at_min=None)`
validates state name (`EVENT_BAD_STATE`), legality (`EVENT_ILLEGAL_TRANSITION`), and for void requires
at_min > deadline_min when at_min is not None (`EVENT_NOT_OVERDUE`); appends history entries
{"event_id","from","to","at_min"}. `expire_due(now_min) -> list` voids `invited` events with
now_min > deadline_min and returns sorted ids (history reason "EXPIRED"). `history(event_id=None)`,
`counts() -> dict`.

## 5. `bids.py` - response bids: tiered price, minimum response rate, penalty

`validate_bid(bid) -> True`: required keys bid_id, event_id, participant_id, offered_kw, tiers,
min_response_rate, penalty_cents_per_kwh (`BID_INVALID`); offered_kw int > 0; min_response_rate in (0,1]
(`BID_MIN_RATE`); penalty >= 0 (`BID_PENALTY`); tiers a non-empty list of tier dicts
`{"from_kw","to_kw","price_cents_per_kwh"}` with int from/to, numeric price; tiers must tile [0, offered_kw]
contiguously starting at 0 (`BID_TIER_GAP` when from != cursor or final cursor != offered_kw; `BID_TIER_INVALID`
for hi <= lo or price < 0).
`tiered_price(bid, kw) -> float`: marginal sum, take = min(max(kw,lo),hi) - lo for each tier, rounded 2;
negative kw -> `BID_BAD_KW`.
`settle_bid(bid, response_kw) -> dict`: response clamped to [0, offered_kw]; meets = response_kw >=
min_response_rate * offered_kw; payment = tiered_price; if not meets penalty = round_half_up(short*100)/100
* penalty_cents_per_kwh with short = required - response_kw; return {"response_kw","meets_min",
"payment_cents","penalty_cents","net_cents"}.

## 6. `aggregate.py` - aggregate dispatch under feeder / transformer constraints

`available_capacity(units, constraints) -> {region: kw}`: sum available_kw per region; cap by
constraints.region_kw[region] when set; then subtract each feeder's excess over constraints.feeder_kw[feeder];
never negative; negative available -> `AGG_BAD_CAPACITY`.
`dispatch_order(units, target_kw, constraints)` ranks by (-available_kw, unit_id), allocates up to per-feeder
limits (feeder_used), returns {"allocated":[{"unit_id","kw","layer"}], "allocated_kw", "unserved_kw"}.
`layered_dispatch(units, target_kw, constraints) -> {"layers": [layer1, layer2], "allocated_kw", "unserved_kw"}`:
layer 1 = primary units (priority == "primary", default), layer 2 = backup for the remainder.

## 7. `verify.py` - response verification and subsidy

`response_amount(baseline_kw, actual_kw)` = max(0.0, round(baseline - actual, 2)); non-numeric ->
`VERIFY_BAD_INPUT`. `settlement_amount(response_kwh, price_cents_per_kwh, assessment_cents=0)` ->
{"gross_cents","assessment_cents","subsidy_cents"} with subsidy = max(0, gross - assessment) rounded 2.
`verify_event(base_curve, actual_curve, price_cents_per_kwh, assessment_cents=0)`: length mismatch ->
`VERIFY_LENGTH`; per-slot response; total_kwh = sum(response_kw) * 0.25 rounded 2; settlement; "meets"
(total > 0); "ok" True.

## 8. `recon.py` - three-way reconciliation

`reconcile(records_a, records_b, records_c, tolerance_cents=0) -> {"diffs", "checked", "ok"}` keyed by
`record_id`: any missing side -> `amount_missing`; spread max(vals)-min(vals) > tolerance -> `amount_mismatch`
(tolerated differences then proceed); `rate` differs between record A and record B -> `rate_mismatch`; `unit` differs between record A and record B -> `unit_mismatch` (record C may carry only `record_id` and `amount_cents`).
checked = number of record ids; ok = no diffs. `trial_balance(diffs) -> {kind: count}`.

## 9. `batch.py` - bulk import: idempotency and rollback

`ImportEngine()`: the sequence cursor starts at 1 (the first accepted `seq` is 1). `stage(batch_id, seq, rows) -> dict`: rows a list of dicts each with "id" (else
`BATCH_BAD_ROWS`), seq int (else `SEQ_INVALID`). Repeating a staged batch with same seq and rows returns
{"batch_id","replayed": True,"version"}; other reuse -> `BATCH_CONFLICT`; seq < self._seq -> `SEQ_STALE`;
seq != self._seq -> `SEQ_GAP`; success increments version from 1 and returns {"batch_id","replayed": False,
"version"}. `confirm(batch_id)` -> `BATCH_NOT_STAGED`; moves to confirmed, seq += 1. `rollback(batch_id)`
before confirm removes the staged batch; else `BATCH_NOT_STAGED`. `snapshot()`, `confirmed_count()`.

## 10. `migration.py` - legacy MySQL 5.7 -> PostgreSQL 18 / TimescaleDB cutover

`TABLE_MAP` maps t_asset->asset, t_meter->meter_reading, t_event->dr_event, t_bid->dr_bid,
t_settle->settlement. `map_table(name)` -> target or `MIG_UNKNOWN_TABLE`. `map_row(table_name, row)` ->
dict with keys camelCased (common.camel_case) plus `_table` target. `plan_migration(legacy_tables)` ->
{"tables":[{"from","to","rows","sha256"(canonical_hash of rows)}...] sorted by table, "total_rows"}.
`dual_run_compare(legacy_tables, new_tables)` -> {"matched","total","issues","ok"} comparing row counts
per mapped table. `cutover_check(old_readonly, new_count)`: old_readonly must be true else
`MIG_OLD_NOT_READONLY`; returns {"ok": True,"new_count"}.

## Acceptance

The hidden grading tests import the functions/classes above from `/app/ampcrew` and check the seeded snapshot
(`legacy/legacy_dump.json`, 154 rows / 5 tables / settlement total 228770; `seed/seed.json` seed 20261229,
8 assets, 12 events, 16 bids, 20 settles) plus small boundary fixtures. Run `seed/gen_seed.py` only to
inspect the seed; it must remain deterministic. Full grading runs: `tests/run_suites.py` (10 suites,
Suite01Asset .. Suite10Migration) against `AMP_APP`.
