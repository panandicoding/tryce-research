<div align="center">

<img src="docs/assets/tryce.svg" width="68" alt="Tryce Research compass">

# Tryce Research

**Trace a research claim back to the passage, experiment and figure behind it.**<br>
从双语稿件中的一句话，回到文献原文、实验数据和图表。

**v0.68**　·　Python 3.10+　·　Standard library only　·　[MIT](LICENSE)

[Quick start · 快速启动](#start)　·　[中文指南](docs/WORKSPACE_ZH.md)　·　[English guide](docs/WORKSPACE_EN.md)　·　[Changelog](CHANGELOG.md)

</div>

![Tryce Research project overview with synthetic accuracy by context length and evidence position · 项目概览与研究进度](docs/assets/overview.jpg)

**Where did the 50% come from?** In the built-in example, two observations at 64k are 49% and 51%. Open the experiment to check the mean, then follow the same result into the bilingual draft and the offline report.

**论文里的 50% 是怎么算出来的？** 打开实验 `[E1]`，找到 64k 条件下的两次观测，再对照图 `[F1]` 和中英文结果段。截图使用[内置合成数据](examples/context-position.csv)，只用于演示工作流程。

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

## Follow one result · 复查一条结果

### 1　Check the evidence · 核对证据

Open **文献与证据** to inspect source `[S1]`. The [paper excerpt](docs/USER_GUIDE.md#public-case) says *often*. It supports a narrower claim than *always*. The example measurements come from a separate synthetic dataset.

打开「文献与证据」查看 `[S1]`。摘要原文写的是「往往」，能否把它改成「一定」？在「检索文献 → 打开公开论文案例」中对照原文和两版结论。示例图的数值来自合成数据，与论文的实测结果分开。

### 2　Plot the observations · 从数据到图表

Go to **实验管理 → E1 → 绘图**. Choose **分组柱状图** and enable **误差线** to show one sample standard deviation. Open the underlying table to check the observation count before exporting SVG or PNG.

从「实验管理」打开 E1，点击「绘图」，选择分组柱状图并勾选误差线。展开「核对图中数据」可查看每个条件的均值、样本标准差和样本量。另存新图会保留原图编号。

![Figure editor showing grouped bars, sample standard deviations and export controls · 图表工作室](docs/assets/figures.jpg)

### 3　Review both languages · 双语精修

Choose **双语精修 → 结果**. Compare the two drafts, expand `[E1]` and `[F1]` under **本节证据**, and review suggestions before accepting them. The screenshot shows an expanded example paragraph and a local edit from *In order to* to *To*.

进入「双语精修 → 结果」，对照两种语言的数字、引用和术语。下图在演示段落上补写了两段文字，展示本地规则如何提出精简建议。可以改写建议、取消或采纳，也可以从版本记录恢复原稿。

![Chinese and English results with a local editing suggestion and citation identifiers · 中英稿件对照与修改建议](docs/assets/bilingual.jpg)

### 4　Share a review copy · 交给合作者复查

Choose **导出 → 完整复查包** and open `review.html` after extracting the ZIP. A collaborator can follow the references in a browser without installing Tryce. For a smaller handoff, share only the reviewed HTML file.

在「复查与导出」逐项检查未完成章节和无效编号。打开图文复查稿可直接打印为 PDF。完整 ZIP 还包含中英 Markdown、CSV、SVG、BibTeX、术语表和项目历史，分享前请检查原始数据与旧稿。

## Start your own project · 开始自己的研究

| Task | 工作台入口 | What you can do · 操作 |
| --- | --- | --- |
| Hypotheses | 选题与假设 | Compare competing explanations and save a test plan.<br>记录预测、竞争解释和否证条件，实验保留当时的方案。 |
| Literature | 文献与证据 | Screen abstracts and import selected passages.<br>筛选题录与摘要，保留原句、来源和评审记录。 |
| Analysis | 实验管理 | Summarize repeated measurements, score paired predictions or search classification thresholds on a fixed budget.<br>导入 CSV 做分组统计、配对评测或固定预算的分类阈值搜索。 |
| Manuscript | 论文写作 | Insert a result into a section and link it to its figure.<br>按章节写作，插入文献、实验和图号，保留修订理由。 |

**Local data · 本机数据**　Projects live in `atlas.sqlite3`. Live searches send queries to scholarly indexes. Optional cloud models may receive excerpts and drafts and incur costs. Keep the service on loopback.

项目默认保存在本机。联网检索会发送检索词。AI 构思、翻译和模型精修需要另行配置，云端服务可能收费。实验功能分析已有观测和预测，不会自动训练模型。

[English setup and examples](docs/WORKSPACE_EN.md)　·　[CSV 使用示例](docs/WORKSPACE_ZH.md#csv)　·　[文献复查](docs/USER_GUIDE.md#public-case)　·　[模型设置](docs/USER_GUIDE.md#models)　·　[Tests](docs/USER_GUIDE.md#验证)
