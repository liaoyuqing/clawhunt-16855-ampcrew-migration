# 16855 盲测试做自述日志（trial-16855b）

- 角色：delivery-16855/trial-16855b，隔离模型试做者（blind trial solver）。
- 模型：deepseek-v4.1-flash。
- 开始时间（UTC）：2026-12-29T13:07:59Z。
- 结束时间（UTC）：2026-12-29T13:28:27Z。
- 工具调用步数：26 轮（run_code 调用轮次）。
- 是否有等待阻塞：是。正式任务书到达前等待父代理准备任务约 300 秒（wait_ms 约 300000）；进入实现与 smoke 测试后无等待阻塞，命令均及时返回。
- token 用量：not exposed。

## 只读与隔离边界

- 只读取了 `trial_attempt/instruction.md` 与 `trial_attempt/app/` 下的骨架、`legacy/`、`seed/`、`tools/`；未读取 `delivery/work/16855/repo` 及任何 solution/tests 文件。
- 未改动 `app/legacy`、`app/seed`、`app/tools` 下任何文件。
- 实现仅使用 Python 3.11 标准库，未使用网络。

## 写过文件清单

实现代码（均在 `app/ampcrew/` 下）：

- `ampcrew/__init__.py`（AmpError + 子模块导出）
- `ampcrew/common.py`
- `ampcrew/assets.py`
- `ampcrew/metering.py`
- `ampcrew/baseline.py`
- `ampcrew/events.py`
- `ampcrew/bids.py`
- `ampcrew/aggregate.py`
- `ampcrew/verify.py`
- `ampcrew/recon.py`
- `ampcrew/batch.py`
- `ampcrew/migration.py`

自测与元数据：

- `smoke/smoke.py`（自写 smoke 测试）
- `solver_log.md`（本文件）
- `trial_meta.json`

说明：`python -m compileall ampcrew` 与 import 在 `app/ampcrew/__pycache__/` 生成了 .pyc 缓存（位于允许写入的 ampcrew 目录内）。

## 实现要点

- assets：ResourceType/必填字段/账号校验，按 (asset_id, version) 只增不改，重复/跳号分别报 ASSET_DUPLICATE/ASSET_VERSION_GAP，返回副本，freeze_digest 为按 (asset_id, version) 排序记录的 canonical_hash。
- metering：slot_of 严格校验 int（拒绝 bool）与 [0,1440)；align_day 处理 None 跳过、非数值报 METER_BAD_VALUE、越界 drop、重复 duplicate、冲突 conflict 置缺失，缺失槽用相邻已知值线性插值（1 位小数，边缘取最近值，全缺省 0.0），统计 total_kwh 与 ledger。
- baseline：相似日（排除 target day_id、同周末标记、按温度差/day_id 排序取 top_k、总体标准差带、confidence）与逐槽 OLS 回归；BaselineBook 发布带 version 与 digest 的副本。
- events：五状态状态机与合法迁移，advance 校验状态名/合法性/void 超时；expire_due 仅作废 invited 且 now_min > deadline_min 的事件并写 reason=EXPIRED。
- bids：validate_bid 全量校验（含阶梯无缝平铺 [0, offered_kw]），tiered_price 边际累加保留 2 位，settle_bid 钳制响应、判达标、按 round_half_up(short*100)/100 计算罚金。
- aggregate：available_capacity 按区域汇总→区域上限→扣减各 feeder 超额且不为负；dispatch_order 按 (-available_kw, unit_id) 排序并在 feeder 限额内分配；layered_dispatch 先 primary 层后 backup 层（跨层共享 feeder 用量）。
- verify：response_amount 下限 0 保留 2 位；settlement_amount 计算 gross/assessment/subsidy；verify_event 校验曲线等长并返回逐槽响应、total_kwh、settlement、meets、ok。
- recon：三方按 record_id 对齐，依次判 amount_missing / amount_mismatch（容差内继续）/ rate_mismatch / unit_mismatch；trial_balance 按 kind 计数。
- batch：ImportEngine 的 stage（rows/seq 校验、同 seq+rows 重放、BATCH_CONFLICT、SEQ_STALE/SEQ_GAP、全局 version 自 1 递增）、confirm（seq += 1）、rollback（仅未确认可回滚）、snapshot、confirmed_count。
- migration：TABLE_MAP 五表映射、map_row camelCase 加 `_table`、plan_migration 生成按源表排序的 rows/sha256/total_rows、dual_run_compare 行数比对、cutover_check 断言旧表只读。

## Smoke 运行命令与结果

命令：

```powershell
python "E:\AI接单\Clawhunt-3\delivery\work\16855\trial_attempt\smoke\smoke.py"
```

结果（exit code 0）：

```text
SMOKE_OK checks=218 seed=20261229 assets=10 events=12 bids=16 settles=20 legacy_rows=154
```

该输出同时核对：seed=20261229、asset 记录 10 条（8 个唯一 asset_id，其中 AST-003/AST-006 有 version=2）、events 12、bids 16、settles 20、legacy rows=154、settlement_total=228770。

另：`python -m compileall -q ampcrew` 与 `python -c "import ampcrew"` 均成功，11 个子模块均可导入。

## 未覆盖/不确定点（如实说明）

- 评测方隐藏测试未挂载（tests_not_mounted_for_solver=true），无法运行 `tests/run_suites.py`。
- instruction.md 对下列细节未给出逐字精度：similar_day/regression 的 `values` 取整位数（本次保留未取整均值/预测值，lower/upper 按契约保留 1 位）、回归置信带公式（本次用逐槽残差总体标准差与 5% 预测值的较大者）、verify_event 的逐槽响应键名（本次同时给出 `response`/`response_kw`/`responses` 别名）、batch 初始 seq（本次从 0 开始）与 snapshot 结构（本次为 seq/version/staged id 列表/confirmed id 列表）、dual_run_compare 的 issues 结构（本次为含 table/from/legacy/new 的字典列表）。
---

## 第二轮：instruction 澄清后修订

- 修订依据：父代理通知隐藏判分首轮 8/10（Suite08Recon、Suite09Batch 失败），复核确认是 instruction 两处边界未写清，已同步澄清到 `trial_attempt/instruction.md`；本试做者重读了第 8、9 节。
- 修订 1（`app/ampcrew/recon.py`）：rate/unit 仅比较 record A 与 record B；record C 允许只带 `record_id` 与 `amount_cents`，不再参与 rate/unit 比较（仍参与 amount 缺失/偏差判断）。
- 修订 2（`app/ampcrew/batch.py`）：`ImportEngine()._seq` 初始值由 0 改为 1，首个接受的 seq 为 1（seq<1 如 0 报 SEQ_STALE，首个直接用 seq=2 报 SEQ_GAP）；其余 stage/replay/confirm/rollback/version 语义不变。
- smoke 同步更新：recon 用例改为 B 侧 R4 unit="mwh"、C 侧只保留 record_id+amount_cents；batch 用例改为 seq 从 1 开始，并新增 fresh engine 对 seq=0 报 SEQ_STALE 的断言。
- 重跑命令：`python "E:\AI接单\Clawhunt-3\delivery\work\16855\trial_attempt\smoke\smoke.py"`
- 结果（exit 0）：`SMOKE_OK checks=220 seed=20261229 assets=10 events=12 bids=16 settles=20 legacy_rows=154`
- 修订时间（UTC）：2026-12-29T13:36:52Z；`trial_meta.json` 的 ended_utc 保持首轮值 2026-12-29T13:28:27Z 不变。
- 本节修订覆盖首轮日志中「batch 初始 seq（本次从 0 开始）」及 recon「rate/unit 三方比较」的不确定点说明。

