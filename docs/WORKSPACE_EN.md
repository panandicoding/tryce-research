# Tryce Research user guide

[Home](../README.md) · [中文指南](WORKSPACE_ZH.md) · [Example CSV](../examples/context-position.csv) · [Model setup](#models)

Tryce keeps a research question, the passages you select, measurements, charts and bilingual manuscript sections in one local project. The interface uses Chinese labels. This guide pairs them with English instructions so you can follow the workflow without translating the interface.

To start from one research direction, see the [Auto Research guide](AUTO_RESEARCH_EN.md). The steps below cover manual workflows.

## Run locally

Install Python 3.10 or newer. Download and extract the [source ZIP](https://github.com/panandicoding/tryce-research/archive/refs/heads/main.zip) or use Git.

```sh
git clone https://github.com/panandicoding/tryce-research.git
cd tryce-research
```

| System | Start with a browser | Start without opening a browser |
| --- | --- | --- |
| Windows | `py -3 launch.py` | `py -3 atlas.py` |
| macOS or Linux | `python3 launch.py` | `python3 atlas.py` |

Open [the local workspace](http://127.0.0.1:8765/). Keep the terminal open. Stop the service with **Ctrl+C**. To use another port, run `python3 atlas.py --port 8766` and open the printed URL. Use `py -3` in place of `python3` on Windows.

## Choose a starting point

Select **新建项目** and enter a research question. Leave the name empty to derive one from the question. The venue and deadline are optional. Choose **创建研究计划** to open the project.

- **实证研究 · Empirical study**. Use **从一个 Idea 出发** to specify your baseline, comparison, metric, direction and controls. Adopt the prediction after editing it. In **实验设计**, save a protocol with its data source, conditions, method and stopping rule. Each protocol keeps the hypothesis as it was when you saved it.
- **文献综述 · Literature review**. Enter keywords in **文献调研**, run **联网检索**, select papers and choose **导入所选文献**. Use **整理** to capture theme, method, finding and limitation. If only metadata were available, enter the verified excerpt and location manually. Choose **写入研究比较** to group notes by theme. This track includes eligibility criteria, study comparison and synthesis without requiring experiments.
- **Existing drafts**. In **论文写作 → 导入稿件**, select the language and paste or load a UTF-8 Markdown file. Use level-two headings matching project sections, such as `## Introduction` or `## Results`. Import one language at a time. Existing sections default to unchecked. The editor treats the section contents as plain text.

<a name="runner"></a>

## Run a study

**Text classification**. Select **运行与分析 → 新建实验 → 文本分类训练** and use **填入合成示例** or load `id,split,text,label`. Supply unique IDs and normalized texts, with train, dev and test splits. All 2–12 classes must occur in train. Text length is capped at 160,000 characters in total. The multinomial naive Bayes trainer learns its vocabulary on train and ignores unseen n-grams. It compares character lengths 1, 2 and 3 at each smoothing value in order (1, 0.1, 10), for a budget of 3, 6 or 9 classifiers plus a majority baseline. Only a strict gain on dev accuracy replaces the incumbent. Test accuracy is reported after selection.

**Custom Python experiments**. Select **Python 批量实验** under **运行与分析** to try the [mean and median example](../examples/trial_example.py), or create a Python protocol under **实验设计**. Enter one condition per line and a repeat count. Save, click **运行脚本说明**, and run the displayed command in the repository root. Replace the placeholder with your own trusted Python script. The script runs with your user permissions. Keep the server running and avoid editing the project during the run.

Each trial receives JSON such as `{"condition":"mean","seed":0}` on standard input. Apply the seed in the script, write one JSON object such as `{"score":0.83}` to stdout and send logs to stderr. Seeds start at zero. The limits are 20 repeats per condition and 200 trials overall. Set `--timeout` for seconds per trial (default 300), `--synthetic` for simulated data and `--write` to append bilingual results. A failed trial prevents partial submission. After success click **完成后刷新结果**. The script runner saves a chart with the experiment.

**Write and deliver**. Keep the two output boxes checked for web experiments to generate a figure and append bilingual results. Choose **全文起草** to assemble empty sections and **全文精修** for local edits or model-assisted translation and polishing. Batch model actions send up to seven separate requests. Esc stops subsequent requests. Review and accept selected sections. In **审稿与交付**, use **AI 审稿** to propose changes or create revision tasks manually. Reopen or complete a task using its circle.

Under **导出**, choose Word for an editable manuscript with cited figures and references. Figure labels and the project title retain their original language. Requests including figures are limited to approximately 16 MB. Use **预览 / 打印** for PDF. Check numbering, terminology and venue formatting before submission.

## Check the example

The project selector in the upper left opens **长上下文中的证据位置效应**, the built-in demonstration. It combines a real abstract excerpt with a separately constructed dataset for practicing the workflow. The figures do not reproduce the paper.

1. Open **文献调研** (Evidence). Find `[S1]` and read the qualifier *often*. For a worked example, choose **高级检索 → 打开公开论文案例** and confirm the source to see the scripted draft and review. The [source paper](https://aclanthology.org/2024.tacl-1.9/) is by Liu et al., TACL 2024, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
2. Open **运行与分析** (Experiments). In `E1`, find the row **64k** and column **中间** (middle). The [source CSV](../examples/context-position.csv) has two measurements, 49 and 51. The mean is 50 and the sample standard deviation is approximately 1.414.
3. Open **图表工作室** (Figures). Pick **折线图** (line), **分组柱状图** (grouped bars) or **点图** (dots). **误差线** draws one sample standard deviation on either side of the mean for cells with at least two observations. Export SVG or PNG. Saving a new figure preserves the previous ID.
4. Open **双语精修 → 结果** (Bilingual editing → Results). Expand **本节证据** (Section evidence) entries for the experiment and figure. To test the local checks, change one percentage in the English draft. Restore the original value before saving the final copy. **版本记录** opens earlier versions.
5. Choose **导出 → 完整复查包** (Export → Full review package). Extract the ZIP and open `review.html`. Click a bracketed ID to jump to its record. The reader is self-contained and printable.

## Build a project

Choose **新建项目** (New project), enter a question, then click **创建研究计划**. Keep your own measurements in a separate project. The demonstration marks its experiments as synthetic.

| Workspace | Action |
| --- | --- |
| 选题与假设 · Hypotheses | Select **添加 Idea**. Record a testable prediction, competing explanation, controls, stopping criteria and metric. **保存并采用** makes this the active idea. Experiments capture a copy of that plan when you run them. |
| 文献调研 · Evidence | Use **手动摘录** to enter a passage or **高级检索** to open the search page with your question filled in. Review the query before starting a live search. Select abstracts and confirm. Use **导入项目** on a completed record or **从历史导入** in the project. Metadata alone cannot substantiate a claim. |
| 运行与分析 · Experiments | Select **新建实验**. Record the data source, model, seed, splits and protocol. Paste CSV text or choose a UTF-8 file. Click **运行并保存**. Use **绘图** to visualize a record or **写入结果** to review a proposed results paragraph. |
| 论文写作 · Writing | Choose one of seven sections. **从记录起草** builds a local outline from saved records. **引用证据** inserts source, experiment or figure identifiers. Edits autosave after a brief pause. Use **Ctrl/⌘ + S** to save immediately. |
| 双语精修 · Editing | Use **术语表** to add one term pair per line, such as `准确率 = accuracy`. **本地检查** flags mismatched numbers, identifiers, qualifiers and terminology. Open **对照修改** to inspect changes. **采纳并保存** applies them. Check meaning and statistical interpretation yourself. |
| 审稿与交付 · Review | Click a warning to return to the relevant section. Record comments, open the printable reader, or download a manuscript or ZIP. If a browser blocks the download, **另存到本机 exports 文件夹** writes the ZIP under the application directory. |

### CSV formats

**Grouped statistics · CSV 分组统计** uses the first column for conditions and each remaining column for a numeric series. Repeated rows contribute to the same cell. Long input with headers `x,series,value` also works. Conditions retain first-seen order and are spaced equally. Missing cells are rejected. The generated paragraph illustrates the final condition. Check the full table before interpreting the trend.

```csv
length,baseline,candidate
2k,73,74
2k,71,76
8k,60,65
8k,66,69
```

**Paired scoring · 配对评测** compares two predictions against one label per row. For the example below, enter `classification,answer,before,after` in the mapping box. Each line maps one task. Comparisons use case-sensitive text after trimming surrounding whitespace.

```csv
id,answer,before,after
1,A,A,A
2,B,A,B
3,C,C,D
```

Both systems score 2/3, but one item improved and another regressed. The four transition counts preserve that distinction. The tool makes no assumption that rows are independent.

**Threshold search · 自动阈值搜索** uses existing binary predictions. Provide unique IDs, a split of `dev` or `test`, scores from 0 to 1 and labels of 0 or 1.

```csv
id,split,score,label
a,dev,0.30,0
b,dev,0.40,1
c,test,0.45,1
d,test,0.37,0
```

Choose a budget of 5, 9, 19 or 39 thresholds, including 0.5. The baseline runs first. The remaining grid points are tested in ascending order. A score at or above the threshold predicts 1. Only strictly higher development accuracy replaces the incumbent. The selected threshold and baseline are then compared on the held-out set. With budget 9, this example selects 0.4. Reusing the same test set for tuning compromises the evaluation. The duplicate check only detects identical CSV text in the same project.

Files are limited to 1.5 MB and 20,000 data rows. Grouped figures support up to 80 conditions and 12 series. Use plain numbers without percent signs. These three analyses operate on uploaded observations or predictions. The separate [synthetic lab](http://127.0.0.1:8765/lab) runs a built-in task. Neither mode runs arbitrary scripts or trains a remote model.

<a name="models"></a>

## Optional models

The demo, CSV analysis, plots, writing, local checks and exports work without a model. AI ideation, chapter drafting, translation and model polishing require a provider.

1. Copy [models.example.json](../models.example.json) to `local-models.json` in the project root. Keep only the profiles you need. Replace model tags and service addresses with the values for your installation. The `key_env` field holds an environment variable name. Keep the key itself out of the file.
2. Set any required credentials in the server environment. Start the app with `launch.py`. An existing `ATLAS_MODELS` environment variable takes precedence. When starting with `atlas.py`, provide the JSON array in `ATLAS_MODELS` directly.
3. Open **模型与设置** (Model settings), select a profile, and inspect each request before confirming. The literature page lets you select separate planning, writing and review profiles. If you change the configuration, restart the server and reload the page.

For a local Ollama installation, the file can contain just this entry. Replace the placeholder with an installed model tag.

```json
[
  {"id":"local","name":"Local","provider":"ollama","model":"YOUR_INSTALLED_TAG"}
]
```

Live searches send queries to external scholarly indexes. Cloud providers may receive drafts, passages or result summaries and may charge for requests. Model suggestions and literal quote matches still need human review.

## Storage and sharing

Tryce binds to loopback and has no user authentication. Keep it on your own computer. Project data are held in `atlas.sqlite3` by default. To migrate, shut down the server and copy the database. Avoid running multiple writers on one database. Each project is limited to 24 MB including history.

The full ZIP contains raw CSV, figures, Chinese and English Markdown, the bilingual draft, BibTeX, a glossary, review notes, project JSON and any linked literature reports. Check raw data, previous drafts, license terms and notes before sharing. The ZIP is a review copy. Use the database for a full backup.

## Verify a checkout

Run the Python tests from the repository root. Node.js is optional and only needed for the JavaScript tests below.

```sh
python3 -m unittest discover -s tests
python3 build_preview.py preview.html
node tests/test_preview.cjs preview.html
```

The standalone `preview.html` is a limited literature walkthrough. Start the Python server for the complete workspace.
