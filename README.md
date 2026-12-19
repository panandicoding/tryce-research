<div align="center">

<img src="docs/assets/tryce.svg" width="68" alt="Tryce Research">

# Tryce Research

**Give the agent a research direction. Inspect each experiment. Finish the paper in two languages.**

**输入研究方向，让 Agent 查文献、设计并迭代实验、出图和写双语稿。你随时可以接手。**

**v0.71**　·　Local workspace　·　CPU / CUDA / SSH / Kaggle　·　[MIT](LICENSE)

[快速启动 · Get started](#start)　·　[中文指南](docs/AUTO_RESEARCH_ZH.md)　·　[English guide](docs/AUTO_RESEARCH_EN.md)　·　[Changelog](CHANGELOG.md)

</div>

![Auto Research 实机工作台 · A completed Codex and Kaggle T4 study](docs/assets/research71.jpg)

<a name="start"></a>

## 快速启动 · Get started

[下载源码 ZIP · Source ZIP](https://github.com/panandicoding/tryce-research/archive/refs/heads/main.zip)　或克隆仓库。解压后在项目目录运行。Run the commands from the extracted or cloned directory.

```sh
git clone https://github.com/panandicoding/tryce-research.git
cd tryce-research
```

| 系统 / Platform | 安装实验沙箱 / Install the CPU runtime | 启动 / Launch |
| --- | --- | --- |
| Windows | `py -3 -m pip install --target .tryce-runtime -r requirements-agent.txt` | `py -3 launch.py` |
| macOS / Linux | `python3 -m pip install --target .tryce-runtime -r requirements-agent.txt` | `python3 launch.py` |

**完整模式**　使用 Python 3.11+，准备已登录的 Codex CLI 或[配置模型](docs/AUTO_RESEARCH_ZH.md#model)。打开 [Auto Research](http://127.0.0.1:8765/#agent)，填入研究方向，点击「启动自主研究」。默认本机 CPU、三轮实验。可选上传 CSV 或[配置 GPU](docs/AUTO_RESEARCH_ZH.md#gpu)。

**Full agent**　Use Python 3.11+ with a signed-in Codex CLI or [configure a model](docs/AUTO_RESEARCH_EN.md#model). Open [Auto Research](http://127.0.0.1:8765/#agent), type a direction in English or Chinese and press **启动自主研究**. The default is three rounds on the local CPU. Optionally attach a CSV or [select a GPU](docs/AUTO_RESEARCH_EN.md#gpu). The interface uses Chinese labels.

**无需模型试用 / Try without a model**　用 Python 3.10+ 直接启动，选择「轻量模式 · 文献检索基准」。输入 `long context retrieval`，联网检索后自动比较标题与摘要的匹配方法。轻量模式仅运行内置算法，使用模板写稿。The built-in benchmark needs internet access for paper search. It uses a fixed retrieval task and report templates. The manual workspace and demo also work offline.

## 从方向到稿件 · How the agent works

| 阶段 | 自动执行 | What you can change |
| --- | --- | --- |
| 调研 · Literature | 将方向拆成检索词，检索、去重，保存摘要和来源。 | Refine queries and choose the evidence. |
| 假设 · Idea | 从摘要提出可检验的预测和竞争解释。 | Inspect the evidence and edit the hypothesis. |
| 设计 · Design | 确定数据、基线、指标方向与判定标准。 | Supply your own CSV or revise the protocol. |
| 编程 · Code | 编写 Python，首轮成功后锁定评估函数。 | Inspect the program and edit the prediction method. |
| 迭代 · Experiments | 三个固定种子重复计分，依据实测反馈继续改进，保留失败与负结果。 | Pause, run one step, change the round budget or end early. |
| 复验 · Confirmation | 模拟实验可在新种子上重新比较冻结的基线和入选方法，记录逐对结果。 | Inspect the paired scores, wins and uncertainty separately from selection. |
| 绘图 · Figures | 生成均值和标准差图，关联实验、数据与结果段。 | Edit charts and export SVG or PNG. |
| 论文 · Manuscript | 写七节中英文初稿，按节精修，检查引文和数字。 | Edit either language and restore prior versions. |
| 交付 · Review | 整理稿件、参考文献、图表和复查包。 | Verify claims and export Word, Markdown, print views or ZIP. |

## 实机案例 · Codex × Kaggle T4

**训练标签含极端离群值时，Huber 回归能否降低预测误差？** 工作台检索到 12 篇带摘要的论文，用其中 3 篇构建假设。首次运行前，人工检查发现程序只打乱了同一批样本，于是修订了种子方案。调整后，Agent 在 Kaggle Tesla T4 上运行了 3 轮开发实验和 1 次独立复验。

**Can Huber regression reduce prediction error when training labels contain extreme outliers?** The agent retrieved 12 abstracts and grounded its hypothesis in 3. Before execution, a reviewer caught a seed change that only reordered existing samples. After that correction, the agent compared 3 methods on the same 30 simulated datasets, then froze the winner and the baseline for a separate GPU run.

| 阶段 / Stage | 方法 / Method | 平均 RMSE ↓ / Mean RMSE |
| --- | --- | ---: |
| 开发 / R1 | 普通最小二乘 / Ordinary least squares | 4.7041 |
| 开发 / R2 | Huber · δ = 1.5 | 1.7028 |
| 开发 / R3 | Huber · δ = 1.0 | 1.6503 |
| 新数据复验 / 100 fresh pairs | R1 → R3 | 4.7205 → 1.6417 |

![独立配对复验、误差与设备记录 · Paired verification and device records](docs/assets/paired71.jpg)

在 100 组新模拟数据中，R3 全部胜出。逐对计算 RMSE 相对降幅，再取平均，得到 **65.16%**（95% 自助法区间 64.79% 至 65.53%）。本实验每组有 256 个特征，在 512 个训练标签中选出 26 个加入 ±20 的偏移。结论仅限该模拟设定。

R3 won all 100 fresh pairs. The **mean of the paired relative reductions** was **65.16%** (95% bootstrap interval 64.79% to 65.53%). These findings apply to this simulation with 256 features and shifts of ±20 on 26 of 512 training labels. They do not establish performance on real datasets.

## 随时介入 · Stay in control

设置阶段检查点，或在运行中点「暂停并调整」。暂停后可以修改下一步、补充指导、单步执行或接手写作。程序重启后，未完成的任务等待手动恢复。

Set checkpoints before starting, or choose **暂停并调整** while the agent is running. Resume from the task history after a restart. Requests already sent may incur charges. Submitted Kaggle jobs can continue after a local stop.

<details>
<summary>查看双语论文实机截图 · See the bilingual manuscript</summary>

![双语论文结果与引用 · Bilingual results and references](docs/assets/paper71.jpg)

</details>

## 数据、算力与边界 · Data and limits

- **材料 / Evidence**　调研基于索引题录和可用摘要。无自有数据时，实验使用摘要或明确标记的模拟数据。Read original papers, audit the code and independently validate results before making claims. Outputs are drafts.
- **本机 / Local**　项目保存在 `atlas.sqlite3`。完整复查包包含输入数据、代码、历史稿和运行记录。Review the ZIP before sharing. Launching a full task authorizes a sequence of model requests, up to 40 per job.
- **远程 / Remote**　联网检索会发送检索词。远端模型会收到研究材料。使用远端 GPU 会发送程序和实验输入并消耗额度。Configure compute independently of the research model. Each remote execution target requires explicit consent in the task form.

### 手动工作台 · Manual workspace

也可以直接新建实证研究或文献综述，带入已有草稿、训练数据或可信脚本。Start at any stage with existing notes, code or a manuscript.

[工作台中文手册](docs/WORKSPACE_ZH.md)　·　[Workspace guide](docs/WORKSPACE_EN.md)　·　[Example CSV](examples/context-position.csv)　·　[Python runner](run_study.py)　·　[Tests](docs/USER_GUIDE.md#验证)
