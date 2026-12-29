# AmpCrew 里程碑拆解与检查点

主线：**调度算法与数据迁移**——把旧能源调度平台（MySQL 5.7 风格快照 `legacy/legacy_dump.json`，154 行 / 5 张表）中的资源档案、量测时标、基线负荷、需求响应事件、报价、聚合调度、响应核验与结算数据逐项迁移到新栈（FastAPI / PostgreSQL 18 / TimescaleDB / Kafka 3.7 风格契约），逐表行数对账、双跑一致、旧库只读；接口兼容为配套。依赖图定义在 [`plan/dag.json`](dag.json)，由 `amp/dagcheck.py` 校验无环并实跑 10 个检查。

## 依赖图（10 节点 / 16 边，最长链 9 站）

最长链：`legacy-freeze → asset → baseline → events → aggregate → verify → settle → audit → cutover`（9 站）。

边列表（from → to）：
`legacy-freeze→asset`、`legacy-freeze→metering`、`asset→baseline`、`metering→baseline`、`baseline→events`、`events→aggregate`、`aggregate→verify`、`verify→settle`、`settle→audit`、`audit→cutover`、`asset→aggregate`、`metering→verify`、`baseline→settle`、`events→cutover`、`aggregate→cutover`、`settle→cutover`。

## 各站检查点

每个检查点都是一条可执行命令（`dagcheck` 实际执行），通过线为 stdout 中的 `Mxx_OK` 且退出码 0，证据落在 `proof/A4/checks/`。`AMP_APP` 由 `dagcheck` 指向装有参考解的工作区副本。

| 站 | 里程碑 | 验证命令 | 合格线（实测通过线） | 证据路径 |
| --- | --- | --- | --- | --- |
| 1 | 旧平台冻结 | `python3 amp/milestones/m01_legacy_freeze.py` | `M01_OK rows=154 tables=5 settlement_total=228770` | `proof/A4/checks/m01_legacy_freeze.json` |
| 2 | 资源档案 | `python3 amp/milestones/m02_asset.py` | `M02_OK count=10 dup_ok=True` | `proof/A4/checks/m02_asset.json` |
| 3 | 量测时标 | `python3 amp/milestones/m03_metering.py` | `M03_OK slots=96 total_kwh=2346.0 bad_dropped=1 missing_filled=1` | `proof/A4/checks/m03_metering.json` |
| 4 | 基线负荷 | `python3 amp/milestones/m04_baseline.py` | `M04_OK version=1 values=96 confidence=0.67` | `proof/A4/checks/m04_baseline.json` |
| 5 | 需求响应事件 | `python3 amp/milestones/m05_events.py` | `M05_OK voided=1 illegal_blocked=True` | `proof/A4/checks/m05_events.json` |
| 6 | 聚合调度 | `python3 amp/milestones/m06_aggregate.py` | `M06_OK capacity=90 allocated_kw=150 unserved_kw=0` | `proof/A4/checks/m06_aggregate.json` |
| 7 | 响应核验 | `python3 amp/milestones/m07_verify.py` | `M07_OK total_kwh=25.0 subsidy_cents=2500.0` | `proof/A4/checks/m07_verify.json` |
| 8 | 结算对账 | `python3 amp/milestones/m08_settle.py` | `M08_OK clean_checked=2 dirty_diffs=1` | `proof/A4/checks/m08_settle.json` |
| 9 | 审计与幂等 | `python3 amp/milestones/m09_audit.py` | `M09_OK replayed=True confirmed=1 conflict=True` | `proof/A4/checks/m09_audit.json` |
| 10 | 割接迁移 | `python3 amp/milestones/m10_cutover.py` | `M10_OK total_rows=154 matched=5` | `proof/A4/checks/m10_cutover.json` |

## 每步轨迹记录

`amp/trace_replay.py` 按拓扑顺序执行 10 个检查点两遍，逐步记录 `ts_utc`（UTC 时刻）、`wait_ms`（等待子进程返回的实测毫秒）、`tokens`（确定性脚本为 0）、`artifact_sha256`（证据文件哈希）到 `plan/trace.jsonl`，并比较两遍产物哈希完全一致，证明按原种子可重放。汇总写 `proof/A4/trace_replay.json`。

## 一键验证

```text
python3 amp/dagcheck.py --root .
python3 amp/trace_replay.py --root .
```

期望输出：`MAP_OK nodes=10 checks=10/10 cycles=0` 与 `TRACE_OK steps=10 replay_equals=1 tokens=0`。
