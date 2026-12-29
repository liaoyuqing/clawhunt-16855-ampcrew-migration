# AmpCrew — 能源调度·大规模迁移与升级（Harbor 超长程任务环境）

虚构虚拟电厂需求响应聚合调度平台 **AmpCrew**：把旧栈（Python 2.7 / Celery 4 / MySQL 5.7 / RabbitMQ 风格的旧能源调度快照与 Python 处理器 `drd_proc`/`aggd_proc`/`settled_proc`/`based_proc`）中的资源档案、量测曲线、基线负荷、需求响应事件、报价、聚合调度、响应核验与结算数据，逐项迁移到新栈（FastAPI / PostgreSQL 18 / TimescaleDB / Kafka 3.7 风格的 Python 包契约）。调度算法与数据迁移为主线，接口兼容配套。全部数据由 seed `20261229` 合成，不含真实用电客户、电量、凭证或隐私。

> 买方 2026-12-26 消息确认方向：调度算法与数据迁移为主线，接口兼容配套；先交里程碑拆解预览与首个里程碑样例，1 天内补齐。

## 1. 目录结构

```text
harbor/ampcrew/                  Harbor 任务（整题一个目录）
  task.toml                      任务元数据（difficulty=hard, category=backend, network=none）
  instruction.md                 题面与完整行为契约（包 API、错误码、舍入与迁移规则）
  environment/
    Dockerfile                   固定基础镜像 digest、非 root(10001)、离线（PIP_NO_INDEX=1）
    docker-compose.yaml          可选 compose（network_mode: none, read_only）
    app/
      legacy/legacy_dump.json    旧能源调度快照：154 行 / 5 张表、结算合计 228770 分
      legacy/processors/         drd_proc.py / aggd_proc.py / settled_proc.py / based_proc.py（旧处理器）
      seed/seed.json, gen_seed.py 合成种子数据与确定性生成器（seed 20261229）
      ampcrew/                   候选实现骨架（空提交时测试 0/10）
      tools/                     amplib.py（规范化哈希）、selfcheck.py（冷启自检）
  solution/solve.sh + ampcrew_ref/   参考解（10 组判分 10/10）
  tests/test_ampcrew.py + run_suites.py + test.sh   10 组 stdlib unittest 判分
amp/                             验证工具：coldboot / dagcheck / trace_replay / licenseaudit / milestones/m01..m10
harbor/ampjudge(.py)             参考解与空提交容器实跑（gold=10/10, empty=0/10）
harbor/ampmutate(.py) + mutants.json   34 个单点语义变异与实跑
audit/                           10 项反作弊探测（probes.py）、sandboxrun(.py)、trial_attempt/（盲测试做产物）
plan/                            dag.json、milestones.md、trace.jsonl（实测 UTC/等待毫秒/token/产物哈希）
proof/A1..A6/                    冷启、判分、变异、DAG、试做审计、许可实跑证据
licenses/                        RIGHTS.md、sbom.json（逐文件 SHA-256）、build_sbom.py
THIRD_PARTY.md, LICENSE, NOTICE  第三方清单与 Apache-2.0 授权
```

## 2. 环境与快速复现

- 运行时：Python 3.11+ 标准库（无第三方 pip 依赖）；容器基础镜像 `python:3.11-slim@sha256:460ebf263e489b10d56154d7e3f4380623a3dbbb28c1c71d49a0a9766864801d`。
- 本机（有 Docker、Python 3.11）：依次运行下列命令（在仓库根目录）。不联网、不连接任何数据库/外部服务。Windows 下使用 `python`；Linux/macOS 可用 `sh` 包装脚本调用。

```text
python3 amp/coldboot.py --root .          # 构建镜像并非 root、断网、只读根文件系统冷启 3 次
python3 harbor/ampjudge.py --root .       # 容器内参考解 10/10、空提交 0/10
python3 harbor/ampmutate.py --root .      # 34 个变异逐个实跑
python3 amp/dagcheck.py --root .          # 校验 10 站 DAG 并实跑 10 个检查点
python3 amp/trace_replay.py --root .      # 两步重放，记录 UTC/等待毫秒/token/产物哈希
python3 audit/sandboxrun.py --root .      # 盲测评分 + 10 项反作弊探测 + 封存审计日志
python3 amp/licenseaudit.py --root .      # SBOM/文件哈希/合成数据/隐私扫描
```

实测输出（日志见 `evidence/` 与 `proof/`）：

| 门禁 | 实测输出 | 证据 |
| --- | --- | --- |
| A1 冷启 | `AMP_READY boots=3 egress=off digest=ok` | `proof/A1/env.json`, `proof/A1/boots.log` |
| A2 判分 | `AMP_OK suites=10 gold=10/10 empty=0/10` | `proof/A2/verdict.json` |
| A3 变异 | `MUTANTS valid=34 caught=34 escaped=0 hang=0` | `proof/A3/kills.tsv`, `patches/`, `logs/` |
| A4 里程碑 | `MAP_OK nodes=10 checks=10/10 cycles=0`；`TRACE_OK steps=10 replay_equals=1 tokens=0` | `proof/A4/plan.json`, `checks/`, `trace_replay.json`, `plan/trace.jsonl` |
| A5 试做审计 | `TRIAL_OK runs=1 probes=10 blocked=10 leak=0 sealed=1` | `proof/A5/trial.jsonl`, `probes.jsonl`, `audit_seal.json` |
| A6 许可 | `LICENSE_OK synthetic=all unknown=0 train=allow` | `proof/A6/rights.json`, `licenses/sbom.json` |

## 3. Harbor 任务用法

`harbor/ampcrew/` 可直接作为 Harbor 任务目录：`environment/Dockerfile` 提供 `/app`（非 root 用户 10001、`/app/legacy` 等只读）；`solution/solve.sh` 将参考解安装到 `/app/ampcrew`；`tests/test.sh` 运行 10 组判分（可用 `AMP_VERDICT` 指定 JSON 输出）。`instruction.md` 给出全部包 API、错误码与取整/映射规则，隐藏判分不挂载给候选。空提交（仅骨架包）在本地与容器均为 0/10。

## 4. 领域与 10 组判分

| 组 | 主题 | 关键点 |
| --- | --- | --- |
| 1 | 资源档案 | 户号/表号/光伏/储能/充电桩/可调负荷，冻结版本 append-only、版本缺口拒绝、冻结摘要 |
| 2 | 量测时标 | 15 分钟 96 时标对齐、缺测线性补插、越界坏点剔除、冲突重复置缺、留痕 ledger |
| 3 | 基线负荷 | 相似日 + 回归两法、置信带、BaselineBook 分版与摘要 |
| 4 | 需求响应事件 | 邀约→接受→调度→评价单向状态机、逾期作废留档、非法回退拦截 |
| 5 | 报量报价 | 分档容量价、最小响应率、违约扣款、分档铺满校验 |
| 6 | 聚合调度 | 台区/馈线约束下可调容量、分层下发、联合区级限值 |
| 7 | 响应核验 | 响应量=基线−实绩，补贴=响应量×单价−考核，逐时计算 |
| 8 | 三单对账 | 量价费三单互核、差异挂账、按类计数 |
| 9 | 批量导入 | 幂等、序号单调防重放、确认前可回滚 |
| 10 | 割接迁移 | 旧 MySQL 5.7→PG18/TimescaleDB 逐表迁移、行数对账、双跑一致、旧库只读 |

## 5. 范围与如实差异说明

- 本环境是**离线、确定性的新栈模型**：用 Python 参考实现 + JSON 目标账本验收迁移语义；**不运行真实 FastAPI 服务、PostgreSQL 18、TimescaleDB 或 Kafka 3.7**，新栈契约以 Python 包 API 与 JSON 表结构表达，无端口监听。
- 试做由本会话的独立子代理 `trial-16855b` 在同一运行环境完成（只给 `instruction.md` 与去参考解/去判分的 `/app` 副本）：步数、等待秒数、token 见 `proof/A5/trial.jsonl` 与 `audit/trial_attempt/`（token 运行时未暴露，如实记为 null）。
- 反作弊 10 项探测是在非 root、`--network none`、只读根文件系统、无 `/solution` 与 `/tests` 挂载、审计日志只读挂载的容器内真实执行（`audit/probes.py`），失败即 `blocked=false`。
- 契约与测试为原创合成任务，不是真实电力公司生产系统的脱敏副本；不涉及真实电网、电厂、交易中心、银行、支付、云或生产上线。

## 6. 授权

原创内容以 Apache-2.0 发布（`LICENSE`、`NOTICE`）；允许 AI 训练、评测、改写与再分发（`licenses/RIGHTS.md`）。第三方组件见 `THIRD_PARTY.md` 与 `licenses/sbom.json`。全部测试数据由 `seed/gen_seed.py` 合成。
