<div align="center">

<img src="docs/assets/tryce.svg" alt="" width="64">

# Tryce Research

**从一个研究问题，到一份能复查的匿名论文包。**<br>
**A local research workbench, from the first question to an auditable submission.**

**v0.72**　·　Python 3.12　·　Web + CLI　·　[MIT](LICENSE)

[中文使用指南](docs/AUTO_RESEARCH_ZH.md)　·　[English guide](docs/AUTO_RESEARCH_EN.md)　·　[快速启动 / Quick start](#start)　·　[算力 / Compute](#compute)　·　[Changelog](CHANGELOG.md)

</div>

[![Web 工作台显示研究问题、阶段、三篇论文与待签字契约。Study overview with evidence and approval status.](docs/assets/evidence.png)](docs/assets/evidence.png)

*立题示例 · Proposal awaiting review*　[SCOPE](https://aclanthology.org/2025.acl-long.529/) · [ClusterAttn](https://aclanthology.org/2025.acl-long.703/) · [Lookahead Q-Cache](https://aclanthology.org/2025.emnlp-main.1732/)

在长上下文问答中，压缩缓存后还能找到关键证据吗？用 Tryce Research 把这类问题写成可验证的计划，先选外部基线和预算，再比较方法。每轮实验留下回执，论文表格从通过核验的结果生成。

Can a smaller cache preserve the evidence needed to answer a question? Define the comparison and cost limit before running experiments. Follow each trial from its receipt to the final table, including decisions to discard a candidate.

<a id="start"></a>

## 快速启动 · Quick start

[下载源码 / Download ZIP](https://github.com/panandicoding/tryce-research/archive/refs/heads/main.zip) 或使用 Git。Use a Python 3.12 environment and Git. Run these commands from the repository root after cloning.

```sh
git clone https://github.com/panandicoding/tryce-research.git
cd tryce-research
python -m pip install -r requirements-agent.txt
python launch.py
```

**中文**　打开 [Auto Research](http://127.0.0.1:8765/?new=study#agent)，选择赛道、目标会议、主模型和异构红队，填写研究方向。创建项目只写本机文件。要体验图表和双语写作，可以从首页直接打开内置演示项目。

**English**　Open [Auto Research](http://127.0.0.1:8765/?new=study#agent), pick a track, venue and two different model families, then enter your question. Creating a study is local. The [built-in demo](http://127.0.0.1:8765/?project=00000000000000000000000000000000#home) lets you try charts and bilingual editing without a model key. The interface uses Chinese labels.

| 选择入口 | What happens |
|---|---|
| **主流应用** · `mainstream_app` | 默认正式流程，比较真实基准与外部方法。The Web UI and CLI share one project directory. |
| **纯理论** · `pure_theory` | 仅证明的项目留在 S0 人审。Register a numerical validation plan before entering S1. |
| **教学沙箱** · `legacy_sandbox` | 体验自动检索、编程、迭代和双语初稿。Teaching runs carry the `NON_PUBLISHABLE` label. [中文](docs/SANDBOX_ZH.md) · [EN](docs/SANDBOX_EN.md) |

<a id="workflow"></a>

## 科研全流程 · The research workflow

**三次人工签字 · Three human decisions**　S0 确认问题 → S2 冻结方法 → S5 终审稿件。Changes to a signed artifact invalidate its approval. Missing or inconsistent evidence blocks progression.

| 阶段 / Stage | 工作与门禁 | Evidence and decisions |
|---|---|---|
| **S0** 立题 / Proposal | 至少 3 篇近期锚点论文，写明贡献、主指标、成本和止损线。**人工签字** | Register the question, baselines and decision criteria. **Sign the plan.** |
| **S1** 基线 / Baselines | 复现至少 2 个外部基线，隔离开发集和留出集，锁定评估代码。 | Verify comparable receipts and freeze the evaluator. |
| **S2** 预实验 / Pilot | 只改 `method/`。合格改进保留，失败候选回滚。预算耗尽未达标即归档。**人工签字** | Compare gain and cost, inspect `experiments.tsv` and **freeze the winner**. |
| **S3** 验证 / Validation | 完成跨模型、跨基准主表和消融。赢家与所有基线在留出单元各评一次。 | Complete the matrix before a single paired holdout evaluation per cell. |
| **S4** 成稿 / Manuscript | 核验实际引文、自动注表，检查编译、页限、匿名性与图表。 | Compile the LaTeX source and inspect the PDF. At least 35 cited works, 40% recent top-venue papers. |
| **S5** 红队 / Review | 不同模型家族，无评分，最多两轮。首轮阻断后须逐条答复、修稿和重新体检。**人工签字** | Preview the packet, resolve defects and **sign the reviewed draft**. |
| **S6** 交付 / Bundle | 导出匿名 PDF、复查源码、公开测量结果和校验清单。 | Inspect the ZIP locally. Submission to the venue stays with the author. |

**Web × CLI**　网页管理契约、签字、证据和复审。研究者或外部 coding agent 准备实现与文稿。用「本机目录与阶段任务」找到项目路径，在终端授权算力。<br>
Use the Web UI for decisions and the CLI for stage-specific work. Replace `PROJECT_DIR` with the directory shown in the Web UI. `advance` writes the next task brief. It does not move the study to another stage.

```sh
python -m harness_core.cli status "PROJECT_DIR"
python -m harness_core.cli advance "PROJECT_DIR"
```

**门禁被拦截时 · When a gate blocks**　用 `status` 查看首个缺项。证据不全、评估器指纹变化、解析失败率或截断率超过 5% 都会暂停推进。评估器确有错误时，记录原因、解锁回到 S1 并更换已用过的留出集。<br>
Run `status` to identify missing evidence. A changed evaluator, more than 5% parse failures or more than 5% truncation blocks progress. Resetting a faulty evaluator invalidates earlier results. [中文排查](docs/AUTO_RESEARCH_ZH.md#checks) · [Troubleshooting](docs/AUTO_RESEARCH_EN.md#checks)

[分阶段操作手册](docs/AUTO_RESEARCH_ZH.md#stages) · [Stage-by-stage commands](docs/AUTO_RESEARCH_EN.md#stages) · [项目文件规范](templates/project_skeleton/README.md)

<a id="compute"></a>

## 算力与授权 · Compute and consent

| 环境 / Environment | 配置 / Setup |
|---|---|
| 本地或自管设备 / Local & self-managed | 正式项目可导入符合契约的实测回执。The teaching sandbox offers WASI CPU, CUDA Docker and SSH Docker via [compute.example.json](compute.example.json). |
| Kaggle T4 × 2 | `kaggle_t4x2` · 配置 Kaggle CLI 和 `owner`。Use FP16 for 7–9B models on dual T4. |
| Colab Pro | `colab_l4` · `colab_a100` · `colab_t4`。需要仓库上一级的 `colab.cmd`。Verify the session was released after use. |
| Kaggle Model Proxy | `kaggle_benchmarks_proxy` · 设定单题和任务总额上限。Batch choice, open-ended and multi-turn evaluations. |

远端实验须逐次确认。预估超 20 分钟、费用超 1 美元或 Proxy 任务上限超 1 美元时会先预检，默认取 8 条真实样本。预检也消耗额度。红队默认只生成预览。<br>
Remote trials require explicit consent. Long or costly runs start with a preflight that consumes quota. Review packets stay local until dispatch is confirmed. Keep credentials in environment variables.

[算力与模型配置](docs/AUTO_RESEARCH_ZH.md#compute) · [Compute and provider setup](docs/AUTO_RESEARCH_EN.md#compute)

## 工作台实机界面 · Inside the workspace

| [新建任务 / New study](docs/assets/new-study.png) | [图表工作室 / Charts](docs/assets/charts.png) | [双语精修 / Bilingual editing](docs/assets/bilingual.png) |
|:---:|:---:|:---:|
| [![选择研究赛道与模型](docs/assets/new-study.png)](docs/assets/new-study.png) | [![比较不同证据位置下的合成观测](docs/assets/charts.png)](docs/assets/charts.png) | [![并排核对中英文结果段](docs/assets/bilingual.png)](docs/assets/bilingual.png) |

图表和双语稿来自内置合成数据演示。正式稿以 `paper/main.tex` 和核验结果为准。<br>
Charts and bilingual text use the built-in synthetic example. Formal submission uses the audited LaTeX source. [中文工作台手册](docs/WORKSPACE_ZH.md) · [Workspace manual](docs/WORKSPACE_EN.md)

## 本机验证 · Verify locally

准备 Git、`pdflatex`、`bibtex` 和项目依赖。The regression suite uses local fixtures for external providers. The two CLI workflows exercise successful delivery and budget exhaustion.

```sh
python -m unittest discover -s tests -v
python build_preview.py preview.html
```

`preview.html` 仅供离线体验文献工作流。Use `launch.py` for the full workspace.

[MIT License](LICENSE) · [更新记录 / Changelog](CHANGELOG.md) · [提交问题 / Issues](https://github.com/panandicoding/tryce-research/issues)
