# 来源与授权说明（Rights and license statement）

## 原创范围

本仓库的题面、旧能源调度系统快照与 Python 处理器、新栈迁移契约、参考解、10 组判分测试、34 个变异补丁、里程碑与依赖图、冷启/判分/变异/审计/许可工具、合成种子数据与文档，全部由 AlpineForge 为订单 16855 原创编写，并统一以 **Apache License 2.0** 发布（全文见 `LICENSE`，署名见 `NOTICE`）。

## 授权范围（AI 训练与评测）

在 Apache-2.0 条款下，AlpineForge 明确允许并为 AI 模型训练（training）、评测（evaluation）、改写（rewrite）、加工与再分发（redistribution）授予许可；允许为适配训练/评测流水线修改与重新打包本仓库内容。第三方组件（基础镜像及其中的 Python/SQLite/Debian）保持各自原许可证，不并入本仓库原创许可；其版本、来源、许可与摘要见 `THIRD_PARTY.md` 与 `licenses/sbom.json`。

## 合成数据声明

- 种子 `20261229` 由 `harbor/ampcrew/environment/app/seed/gen_seed.py` 确定性生成；全部资产（AST-001..AST-008）、事件（EV-001..EV-012）、报价（BID-001..BID-016）、结算（SET-001..SET-020）均为虚构。
- 不包含真实电力公司、调度中心、发电厂、用电客户、电量、凭证、密钥、个人姓名、证件号、电话、邮箱或地址。
- 容器运行不访问外网（`network none`），不连接任何真实电网、电厂、交易中心、银行、支付或云服务。

## 第三方组件

见 `THIRD_PARTY.md`：基础镜像 `python:3.11-slim@sha256:460ebf263e489b10d56154d7e3f4380623a3dbbb28c1c71d49a0a9766864801d`（Python-2.0 + Debian DFSG；内含 Python 3.11.18 PSF-2.0、SQLite 3.40.1 Public-Domain）。

## 可核查入口

- `amp/licenseaudit.py`：扫描组件清单、许可证字段、文件哈希、合成标记与隐私/密钥模式，输出 `LICENSE_OK synthetic=all unknown=0 train=allow` 并写 `proof/A6/rights.json`。
- `licenses/sbom.json`：逐文件 SHA-256 清单。
- `amp/licenseaudit` 包装脚本：`python3 amp/licenseaudit.py --root .`。
