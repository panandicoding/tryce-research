<div align="center">

<img src="docs/assets/tryce.svg" width="68" alt="Tryce Research compass">

# Tryce Research

**An end-to-end research workspace, from the first idea to a finished manuscript.**<br>
从选题、文献调研和实验，到绘图、论文写作、双语精修与交付。

**v0.69**　·　Python 3.10+　·　Standard library only　·　[MIT](LICENSE)

[Quick start · 快速启动](#start)　·　[中文指南](docs/WORKSPACE_ZH.md)　·　[English guide](docs/WORKSPACE_EN.md)　·　[Changelog](CHANGELOG.md)

</div>

![Research plan, experiments, figures and paper progress · 研究计划与稿件进度](docs/assets/workspace.jpg)

Start with a question, a dataset or a draft. **Empirical studies** include experimental design, local training and analysis. **Literature reviews** have their own study matrix, inclusion criteria and synthesis sections.

输入一个问题就能开题，也可以直接带着数据或初稿开始。**实证研究**支持制定方案、运行实验和自动出图。**文献综述**按主题比较论文，单独组织纳入标准和研究综合。工作台根据项目已有材料提示下一步。

<a name="start"></a>

## Quick start · 快速启动

[Download ZIP · 下载源码](https://github.com/panandicoding/tryce-research/archive/refs/heads/main.zip) or clone the repository. 下载后先解压，或运行以下命令。

```sh
git clone https://github.com/panandicoding/tryce-research.git
cd tryce-research
```

| Platform · 系统 | Run from the project directory · 在项目目录启动 |
| --- | --- |
| Windows | `py -3 launch.py` 或双击 `启动 Tryce Research.bat` |
| macOS / Linux | `python3 launch.py` |

Open [127.0.0.1:8765](http://127.0.0.1:8765/) if the browser does not open automatically. Keep the terminal running. The interface is in Chinese. The demo works offline without an API key.

启动后保持终端运行，浏览器会自动打开[本机工作台](http://127.0.0.1:8765/)。无需安装第三方依赖。首次打开即可离线体验，自己的数据请放入「新建项目」。

## From idea to paper · 开始一项研究

| Stage | 操作 | What happens next |
| --- | --- | --- |
| 01　Idea | 在对照设计向导中设置基线、比较条件、指标与控制变量。 | Compare hypotheses and choose one for your protocol. |
| 02　Literature | 检索并勾选论文，按主题、方法、发现和局限整理。 | Group findings by theme and bring them into your draft. |
| 03　Design | 保存数据来源、实验步骤、条件和停止标准。 | Keep the original hypothesis with each design. |
| 04　Experiments | 训练文本分类器、批量运行自己的 Python 脚本，或导入 CSV。 | Compare trials, paired predictions or grouped measurements. |
| 05　Figures | 自动出图，调整图形与误差线，导出 SVG 或 PNG。 | Link each figure to its data and insert it into the paper. |
| 06　Writing | 从材料组装初稿或导入 Markdown，按节编辑和恢复历史版本。 | Draft empty sections while retaining existing text. |
| 07　Bilingual editing | 对照中英稿件，检查数字、术语与引用，按节采纳建议。 | Translate missing sections and review edits side by side. |
| 08　Review & delivery | 把审稿意见变成返修任务，导出 Word、打印稿或项目包。 | Share the manuscript separately from raw data and revision history. |

## Run an experiment · 跑通一次实验

Choose **新建项目** and enter a research question. Open **运行与分析 → 新建实验 → 文本分类训练 → 填入合成示例**. Keep both output options selected, then click **运行并保存**. The local trainer compares six classifiers with a majority baseline by default, selects on the development set, and reports held-out accuracy separately.

新建实证研究，打开「运行与分析 → 新建实验 → 文本分类训练 → 填入合成示例」，保留自动出图和追加双语结果，点击「运行并保存」。图中是开发集表现，留出集表现单独写入结果段。下图使用 14 条合成短句演示操作，不能用来判断模型的实际能力。

![Local training and development accuracy · 训练与开发集选优](docs/assets/training.jpg)

**Bring your own code**　Use [the Python runner](run_study.py) with a trusted local script and the condition grid from your protocol. Try the [working example](examples/trial_example.py) or [grouped CSV](examples/context-position.csv).

**接入自己的实验**　在「实验设计」选择 Python 批量实验，保存后复制本项目的命令在终端运行。支持按条件和种子重复，完成后自动回传结果。[中文操作说明](docs/WORKSPACE_ZH.md#runner) · [Runner guide](docs/WORKSPACE_EN.md#runner)

## Write and deliver · 写作与交付

Click **查看结果段** to see the bilingual result. Open **全文起草** to preview the remaining sections. In **双语精修**, review edits before accepting them. The screenshot shows a manually edited English draft alongside the generated Chinese result.

点击「查看结果段」打开中英文结果，在「全文起草」中检查其他章节。已有初稿可从「论文写作 → 导入稿件」继续。下图在自动生成的结果上手动修改了英文，便于试用精简建议。

![Bilingual editing with linked experimental results · 双语精修](docs/assets/author.jpg)

**Export · 导出**　Choose Chinese, English or both for an editable Word manuscript with cited figures and references. Use the complete ZIP for a research handoff. Word files retain the internal experiment and figure labels.

可编辑 Word 稿包含所选语言的正文、引用图表和参考文献，保留项目内编号。打印预览可另存 PDF。完整 ZIP 包含历史版本、原始 CSV 和笔记，分享前请检查。

**Local by default · 本机优先**　Data live in `atlas.sqlite3`. Live searches send queries to scholarly indexes. AI ideation, translation, drafting, polishing and review require a configured model. Review the content and possible charges before sending.

本地建项、训练、绘图、组稿、规则精简与导出无需密钥。联网检索会发送检索词。模型辅助功能需要[配置模型](docs/USER_GUIDE.md#models)，外部服务可能计费。自有脚本以当前用户权限运行，仅使用可信代码。

[English setup and examples](docs/WORKSPACE_EN.md)　·　[CSV 使用示例](docs/WORKSPACE_ZH.md#csv)　·　[文献复查](docs/USER_GUIDE.md#public-case)　·　[模型设置](docs/USER_GUIDE.md#models)　·　[Tests](docs/USER_GUIDE.md#验证)
