# Tryce Research 研究约定

- 从仓库根目录运行 `python -m harness_core.cli init <新目录> --venue ACL2027`。默认 `mainstream_app`。纯理论走 `pure_theory`。仅证明留在 S0 人审，含预注册数值验证则按 S1–S3 同等门禁推进，可用合成数据。旧工作台仅作 `legacy_sandbox / NON_PUBLISHABLE` 教学演示。
- 用 `status <目录>` 查缺项，`advance <目录>` 生成当前阶段任务包，`submit <目录>` 提交阶段证据，`transition <目录>` 请求相邻跃迁。任何缺件、异常、篡改、质量不合格均停止。禁止绕过门禁、改写状态或降低阈值。
- S0 锁定近期正式论文、可检验贡献、强外部基线和事前成本与止损线。S0、S2、S5 只能由人类在交互终端执行 `approve <目录> --stage S0 --note "理由"`，或在本机工作台核对材料后手动输入签字挑战与依据。代理不得签字、代答挑战、伪造回执或修改签字。改契约要重签。
- S1 核对开发与留出分离，运行 `lock-eval`。S2 只在 `method/` 改动，在开发集上迭代。S2、S3 用 method_sha256 核验方法。S3 冻结后同批留出评估获胜方法和全部外部基线，每个组合恰好一次。裁判有错须 `unlock-eval <目录> --reason "原因"` 回到 S1，旧结果作废。超预算未达标归档。`kill <目录> --reason "原因"` 是不可逆终态。
- 未经明确授权不得调用云端。S1 至 S3 的 `run-trial` 读取 `trial.json`，每次由人审查上传材料和额度并在终端确认。先核对上级 GPU_RESOURCES.md 和科研评估中的硬性约束，预估时长和费用。长任务先用真实小样本预检，分批落盘。Kaggle 7–9B 用双 T4、FP16，统计用 FP32。禁止静默量化、降级和失败填零。测试仅用 Mock，不得输出密钥。
- 只接受可复查的正式结果，冒烟产物隔离。按独立集群算区间，检查失败率、收敛、量纲、样本量和成本。单源生成表格，保留反例。`literature` 后依次用 `init-paper`、`render-tables`、`audit-paper`。跨家族无分红队最多两轮，`redteam` 默认仅生成预览，禁止代用户确认付费调用。双盲、引文、编译、页限未核实不得交付。
- 工作台在数据库旁的 `.agent-work/<数据库名>/<项目 ID>/` 保存正式项目。项目页显示目录，外部 CLI 改动后须刷新证据。`literature` 支持重复 `--query` 及 `--append`，不足 35 条不写入。额外会议的页限与映射模板用于草稿，投稿前请核对当届要求。`reviews/providers.json` 仅存模型 ID 与提供方，可用 `atlas:<配置 ID>` 复用本机模型配置。不要把密钥写进项目。红队发送必须由人类核对预览与确认文字。
- 每阶段运行 `python -m unittest discover -s tests -v` 及 `python build_preview.py preview.html`。Node.js 是可选环境检查，可用时运行 `node tests/test_preview.cjs preview.html`，缺失时如实记录。原有断言不得削弱，未实现的门禁禁止放行。
