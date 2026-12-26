# Tryce Research 使用指南

[首页](../README.md) · [English](AUTO_RESEARCH_EN.md) · [算力配置](#compute) · [门禁排查](#checks) · [手动工作台](WORKSPACE_ZH.md)

## 第一次运行

用 Python 3.12、Git 和单独的虚拟环境。从仓库根目录启动。S4 和完整测试还需安装带 `pdflatex`、`bibtex` 的 TeX 发行版，并把两个程序加入 PATH。`pypdf` 由依赖文件安装。

| 系统 | 创建环境 | 激活环境 |
|---|---|---|
| Windows PowerShell | `py -3.12 -m venv .venv` | `.\.venv\Scripts\Activate.ps1` |
| macOS / Linux | `python3.12 -m venv .venv` | `source .venv/bin/activate` |

```sh
python -m pip install -r requirements-agent.txt
python launch.py
```

1. 进入 [Auto Research](http://127.0.0.1:8765/?new=study#agent)，填写研究问题，选择目标会议、实际使用的主模型和另一家族的红队模型。创建只在本机写入文件。
2. 在项目页展开 **本机目录与阶段任务**。以下命令中的 `PROJECT_DIR` 都换成该目录，保留引号。终端修改后点 **刷新证据**。同一项目的 Web 操作和 CLI 写入互斥。
3. 在 **填写立题契约** 中录入锚点和标准。随时用 `status` 查首个阻断项，用 `advance` 更新 `CURRENT_TASK.md`。把当前任务交给外部编码代理时，只提供该阶段可见材料和必要写权限。
4. 正式研究需要研究者或外部代理准备评测代码、数据和文稿。若想体验连续调研、写代码、画图与双语初稿，选择 [教学沙箱](SANDBOX_ZH.md)，其结果标为 `NON_PUBLISHABLE`。

![新建研究项目](assets/new-study.png)

**只用 CLI** 也可在空目录创建独立研究。CLI 初始化的项目不会自动出现在网页任务列表中。需要 Web 联动时先在网页创建，随后用其目录继续，避免再次初始化。

```sh
python -m harness_core.cli init studies/cache --track mainstream_app --venue ACL2027
python -m harness_core.cli status studies/cache
python -m harness_core.cli advance studies/cache
```

新项目还缺锚点，`status` 返回 1 符合预期。仅证明的 `pure_theory` 项目留在 S0 人审；如需进入数值评测，先登记验证计划。

<a id="stages"></a>

## S0–S6 分阶段操作

### S0 · 先确定什么结果值得继续

以长上下文问答为例，先固定两种对照方法、缓存容量和成本单位，再确定最小有效增益。每个锚点要能追溯到论文原文。示例界面使用 [SCOPE](https://aclanthology.org/2025.acl-long.529/)、[ClusterAttn](https://aclanthology.org/2025.acl-long.703/) 和 [Lookahead Q-Cache](https://aclanthology.org/2025.emnlp-main.1732/)，不代表实验已运行。

- 近期锚点至少三篇，来自当前或上一公历年认可的会议或期刊。填写标题、venue、年份、DOI 或 arXiv ID、模型、基准和基线。手动编辑时，`S0_topic.json` 的 `anchor_papers` 必须与 `literature/anchors.json` 一致。
- 应用研究需要至少两个现代模型家族、两个真实基准和两个不同论文来源的外部基线。基线须对应 `baselines_used` 或 `proposed_method`。应用赛道拒绝玩具模型和伪代理任务。审计型贡献还须登记两个外部仓库与完整提交哈希。
- 预先填写主指标、方向、最低增益、成本倍率与 3–12 轮预算。三段通俗说明每段 20–600 字，列出三项可能的拒稿原因和具体改进。详见[契约模板](../templates/project_skeleton/S0_topic.json)。
- 由本人核对原文和可比性，点击 **人工签字** 或在终端执行 `approve`，输入当前文件对应的确认文字。代理不得代签。改动已签文件会使签字失效。

```sh
python -m harness_core.cli approve "PROJECT_DIR" --stage S0 --note "已核对原文、基线与预注册阈值"
python -m harness_core.cli transition "PROJECT_DIR"
```

### S1 · 复现外部基线并锁定评估

在 `eval_harness/config.json` 登记开发集与留出集的独立 ID、文件摘要、聚类单位和消融列表。准备 `runner.py` 和两份互斥数据。用 `inspect-eval` 查看指纹。按下文算力步骤逐个运行外部基线，或把符合[回执契约](../harness_core/gates.py)的本地实测记录写入 `results/verified/s1_baselines.json` 的 `runs` 数组。

核对模型、基准、样本量、硬件与精度可比后，执行以下命令。

```sh
python -m harness_core.cli inspect-eval "PROJECT_DIR"
python -m harness_core.cli lock-eval "PROJECT_DIR"
python -m harness_core.cli transition "PROJECT_DIR"
```

### S2 · 开发集迭代与止损

只修改 `method/`。`run-trial` 会自动记账。手动导入时将本轮正式回执写入 `results/verified/run_receipt.json`，再执行一次 `submit`。不要对同一运行重复提交。

`experiments.tsv` 逐轮记录相对最强基线的增益、成本和方法摘要。在成本上限内优于当前最优值时 `KEEP` 并提交本机 Git 快照，否则 `DISCARD` 并恢复方法。保留一轮并不意味着 G2 达标。`IN_PROGRESS` 表示可以继续。耗尽预算仍未满足条件会写入 `kill_report.json` 并进入不可逆的 `KILLED_ARCHIVED`。

达标后本人审查回执和方法，在 S2 签字并冻结。

```sh
python -m harness_core.cli approve "PROJECT_DIR" --stage S2 --note "已核对收益、成本和获胜实现"
python -m harness_core.cli transition "PROJECT_DIR"
```

### S3 · 一次性配对留出验证

在 `trial.json` 增加 `target`，每次运行一个模型、基准和方法组合。先完成 `full` 的赢家与全部基线，再完成 `ablation`，最后运行 `heldout`。默认 `judge_scope=winner`，也可事先设为 `full`。每个留出单元的赢家和全部外部基线各评一次。首个获批留出任务会冻结开发矩阵。

确认三份 `s3_*.json` 完整后才执行 `python -m harness_core.cli submit "PROJECT_DIR"`。提交会绑定留出证据，即使失败也不能换一批结果重提。

### S4 · 文献、图表与 LaTeX

S0 至 S4 可使用文献检索。查询词会发往所选外部目录。重复 `--query` 合并多组关键词，`--append` 合并既有核验记录。单一来源失败会给出警告。按标题、DOI 和 arXiv ID 去重，少于 35 条有效结果不写入。手工核对引用和原文是否相符。

```sh
python -m harness_core.cli literature "PROJECT_DIR" --query "KV cache compression" --query "long context retrieval" --limit 50
python -m harness_core.cli init-paper "PROJECT_DIR"
python -m harness_core.cli render-tables "PROJECT_DIR"
```

编辑 `paper/main.tex`，放置真实图表，替换占位内容。表格与数值宏由正式结果生成。至少实际引用 35 篇，其中当前及前两个公历年的正式顶会或期刊文献占比至少 40%。体检检查匿名性、编译、未解析引用、前三页的图 1 和表 1、正文与附录页限。21 个目标使用四种工作模板，最终排版请核对当届官方要求。

```sh
python -m harness_core.cli audit-paper "PROJECT_DIR"
python -m harness_core.cli transition "PROJECT_DIR"
```

### S5 · 异构模型审查

网页项目创建时已写入 `reviews/providers.json`。CLI 项目按下文填写。先执行 `python -m harness_core.cli redteam "PROJECT_DIR"`，检查 `reviews/preview.json` 中的稿件、文献、立题和五份正式结果。确认允许外发后才追加 `--dispatch`，发送可能产生费用，失败也占用本轮。

红队必须与主模型不同族，禁止评分，最多两轮。首轮 `BLOCK` 后点 **填写逐条答复**，或在 `reviews/response_r1.md` 按顺序每条一行写 `[1] …`，每项正文至少 10 个字符。修稿后重新 `audit-paper`、预览、确认发送。第二轮仍阻断则停止并由人决定。通过后本人签字。

```sh
python -m harness_core.cli approve "PROJECT_DIR" --stage S5 --note "已复核最终稿、审查意见和匿名性"
python -m harness_core.cli transition "PROJECT_DIR"
```

### S6 · 核对交付内容

在项目的 `exports/` 找到 `<项目名>_submission.zip`。包内包括匿名 PDF、LaTeX、复查代码、五类公开测量结果和 `manifest.json`。原始数据、运行编号、私有切分和审批记录留在本机。作者还需检查文件名和图片，亲自提交。

<a id="compute"></a>

## 算力与授权

正式项目运行前准备好 `eval_harness/dev.jsonl`、`heldout.jsonl` 和各自的实际 SHA-256。每条样本提供唯一 `id` 和独立单位 `cluster_id`，至少五个独立集群。GPU 评估器的 `evaluate(row, context)` 返回预测、得分、用量、截断标志和实际精度。详见[数据、程序与 trial.json 示例](../templates/project_skeleton/README.md)。

| 后端 | 本机准备与限制 |
|---|---|
| `kaggle_t4x2` | 登录 Kaggle CLI。设置 `owner`、模型和精度，T4 不支持 BF16。7–9B 模型使用 T4 时要求双卡 FP16。网络默认关闭，远程权重须固定版本。 |
| `colab_pro` | 在仓库上一级提供可用的 `colab.cmd`。设置 `gpu`，或用 `colab_l4`、`colab_a100`、`colab_t4`。结束后核实会话释放和余额。 |
| `kaggle_benchmarks_proxy` | 使用 Kaggle CLI 可用的模型，`dtype=api`。设置正数 `estimated_usd`、`max_usd` 和 `max_request_usd`，任务上限 10 美元，单题上界乘样本量不能超过任务上限。`concurrency` 为 1–4，`batch_size` 控制每个任务题数。 |
| 自管算力 | 在受控环境执行实现，导入真实回执。教学沙箱另有 [WASI、CUDA Docker 和 SSH 配置](SANDBOX_ZH.md#gpu)。 |

Proxy 选择题使用 `mode=choice`，开放回答使用 `mode=open_ended`。如需自定义打分，使用 `scorer=runner` 在 WASI 中调用冻结的 `eval_harness/runner.py` 里的 `score(row, answer, context)`。多轮任务须把全部轮次计入单题预算。

每轮更新项目内的 `trial.json`，使用唯一 `run_id`。下列命令会请求真实上传和计算授权，先核对来源代码、数据权限、接收方、费用和剩余额度。

```sh
python -m harness_core.cli run-trial "PROJECT_DIR" --backend kaggle_t4x2 --preflight-n 8 --note "本轮授权说明"
```

预计超过 1200 秒或 1 美元，或 Proxy 总额上限超过 1 美元时，先用 5–10 条真实样本预检，默认 8 条。预检也消耗额度。运行中断后先核对远端任务 ID 和 `results/_pending/`，避免重复提交。停止本地进程不保证远端停止。

<a id="model"></a>

## 模型配置

在仓库根目录按 [models.example.json](../models.example.json) 创建 `local-models.json`，或设置 `ATLAS_MODELS`。使用 `key_env` 引用环境变量，重启服务后生效。红队可通过 `atlas:配置ID` 复用本机兼容接口或 Ollama，模型 ID 须与配置一致。原生接口使用 `OPENAI_API_KEY`、`ANTHROPIC_API_KEY` 或 `GEMINI_API_KEY`。以下为配置结构示例，换成你实际使用的模型。

```json
{
  "main_provider": "codex",
  "main_model": "codex",
  "redteam_provider": "google",
  "redteam_model": "gemini-3-pro"
}
```

<a id="checks"></a>

## 排查门禁

- **门禁关闭** · `status` 查看首个问题。退出码 0 表示命令成功，1 表示阻断或止损，2 表示参数错误。`advance` 只写任务包，`transition` 才请求相邻跃迁。
- **健康度异常** · 检查预检、解析失败率和截断率（均不得超过 5%）、收敛告警（必须为零）、样本独立性、成本和 95% 聚类置信区间。冒烟结果不能作为正式证据。
- **版本冲突** · HTTP 409 时先保存未提交的文字，刷新证据并重新核对。签字、付费发送、归档和评估重置须在本机同源页面操作。
- **评估器有误** · 确认确有错误后使用 `unlock-eval "PROJECT_DIR" --reason "具体问题"`，回退到 S1，旧结果与 S2 审批作废。已使用的留出集必须更换。切勿手改状态文件。
- **本地存储** · 备份数据库及其旁边的 `.agent-work/`。凭据、本机配置、原始数据和项目目录留在本地。启动器可能复用旧服务，更新后请先停止原进程。
