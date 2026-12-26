# Tryce Research 研究项目

从 TryceResearch 仓库根目录运行以下命令，`<dir>` 指独立研究目录。要求 Python 3.12 和本地 Git。
初始化会拒绝覆盖非空目录。默认走 `mainstream_app`。可选 `pure_theory` 或仅供教学的 `legacy_sandbox`。

```powershell
python -m harness_core.cli init <dir> --venue ACL2027
python -m harness_core.cli status <dir>
python -m harness_core.cli advance <dir>
```

`advance` 只生成当前阶段的 `CURRENT_TASK.md`。`status` 给出当前门禁、首个阻塞原因和已有最优值。
命令返回 0 表示操作成功，1 表示门禁阻断或项目已止损，2 表示 CLI 参数有误。
S2 正常记账且未达标时返回 `IN_PROGRESS` 和退出码 0，止损归档的最后一轮也会记账，请先查看 JSON 中的轮次、决策与阶段，避免重复提交。

## S0 立题

填写 `S0_topic.json` 并将 `anchor_papers` 的同一个数组写入 `literature/anchors.json`。
所有契约使用 UTF-8 JSON，拒绝重复键、非有限数字和空字段。锚点需要 `title`、`venue`、`year`、
`doi_or_arxiv` 和三个字符串列表 `models_used`、`benchmarks_used`、`baselines_used`。
至少三篇来自当前或上一公历年白名单会议。可加唯一的 `id` 供 `source_id` 引用，默认用规范化的 DOI 或 arXiv 编号。
本地校验只检查字段、时间和引用关系，人工审批时须核对真实发表记录、基线强度和有效性。

- 技术贡献可选 `method`、`audit`、`empirical`、`benchmark`。三句大白话各 20 至 600 字，无公式。列出三条不同拒稿理由和修复措施。
- 主流应用需两种现代模型家族和两个主流基准。小于 1.5B 的模型不可豁免。白名单外可引用顶会锚点列出的真实基准，代理任务黑名单优先。
- 至少两个外部基线，元素格式为 `{"name": "方法名", "source_id": "S1"}`。须对应近三年不同来源的 `baselines_used` 或 `proposed_method`。
  审计还须在 `audit_only_guard` 列出至少两个不同开源仓库，每项含 `url`、完整 40 位 `commit`、`source_id`。
- 预先填好 `kill_criteria`。方向为 `max` 或 `min`，增益用指标原始单位，成本上限是相对最强外部基线的倍数。
  计费指标 `tokens / latency_ms / gpu_sec / usd` 分别对应回执中 `total_tokens / avg_latency_ms / gpu_sec / usd`。轮数限 3 至 12。
- 纯理论需使用 `theory` 贡献。仅证明项目在 S0 人审后保留，不能转 S1。若有预注册数值验证，在 S0 填写两个模型或估计器、两种基准或合成场景、外部方法和止损条件，重新签署后走 S1 至 S3，可用本地 CPU。

**仅限人工**在交互终端核对内容和摘要，执行 `python -m harness_core.cli approve <dir> --stage S0 --note "审查意见"`。
按终端提示确认，再运行 `python -m harness_core.cli transition <dir>`。不得让代理代签。
修改已签文件的任何字节都会使原签字失效。仍在本阶段时由人重新审签，已离开 S0 后更换立题应新建项目。

## S1 裁判与基线

在 `eval_harness/` 放入评测源码和 `config.json`。分别为两份切分填写不同 ID 和实际内容 SHA-256，
在 `ablations` 预先列出需要覆盖的消融方法名。运行 `inspect-eval <dir>` 取得复合指纹。
以下命令均省略 `python -m harness_core.cli` 前缀。

1. 将正式基线回执按 `{"runs": [回执对象, ...]}` 写入 `results/verified/s1_baselines.json`。
   各回执应使用 `S1_BASELINE_LOCK`、开发集 ID、相同模型、样本数、基准、硬件和精度。
   每条回执的 `eval_lock_sha256` 对应上述复合指纹。冒烟产物只能进入 `results/_smoke_only/`。
2. 执行 `lock-eval <dir>` 再 `transition <dir>`。进入 S2 时自动创建项目私有的 `.method-history` Git 分支 `pilot`。
3. 如裁判存在错误，执行 `unlock-eval <dir> --reason "修复原因"`。旧结果、审批快照、裁判锁和账本移入
   `archive/reset-*/`，取消 S2 审批并回退 S1。修复后必须重新复现基线并使用新的运行 ID，已提交过的留出集 ID 和内容摘要均不可复用。

## S2 逐轮提交

只编辑 `method/`。每轮把一个独立的正式回执对象写入 `results/verified/run_receipt.json`，执行 `submit <dir>`。
必填字段见仓库规格书第 2.4 节及 `harness_core/gates.py` 的 `check_sanity`。运行 ID 不可重复。每个回执还须有 `method_sha256`，S2 与 `ledger.method_digest(root)` 一致，S3 获胜方法和消融须与已冻结的摘要一致。外部方法记录自己的版本和摘要。
`submit` 只验证已有回执。若使用下文的 `run-trial`，成功后会自动入账，无需再次 `submit`。请勿在方法目录、回执、参数或备注中放入凭证。

系统计算相对最强外部基线的增益和成本。达预算且优于当前最佳则 KEEP 并提交快照，其他有效候选 DISCARD，
改动会归档并恢复原方法。`experiments.tsv` 和 `results/verified/s2_pilot.json` 由系统维护。
达到预设门槛后停止试验，由人执行 `approve <dir> --stage S2 --note "审查意见"`，再 `transition <dir>`。
耗尽轮次未达标会生成 `kill_report.json`。也可用 `kill <dir> --reason "原因"` 主动止损。归档不可恢复。

## S3 冻结后验证

冻结方法后才可提交以下 `results/verified/` 文件，均使用 `{"runs": [...]}` 和 `S3_FULL_MATRIX`。

- `s3_full.json` 覆盖全部模型、基准和方法组合，含所有外部基线。
- `s3_ablation.json` 覆盖全部模型、基准和预先声明的消融项。
- `s3_heldout.json` 在获胜模型与基准组合或全矩阵中，同时对获胜方法及每个外部基线各评一次，按组合配对提交。首次提交即消费本次留出资格，失败须重置并换新切分。

运行 `submit <dir>` 重验 G0 至 G3。通过后停在 S4。`paper/` 下已准备正文、参考文献、表格和图片目录。
S3 支持独立提交配对证据或以 `run-trial` 逐项生成。

本地工作区须由可信操作者控制。摘要用于检出修改，终端签字依赖本机身份。任务包只列允许的上下文，
外部代理隔离应只提供当前任务包和可写的 `method/`，勿向其开放整个项目、评测目录、状态或留出数据。


## S1–S3 云端计算

仅在人工批准远端计算且确认数据可上传后使用。命令会显示本次任务摘要并要求人在交互终端确认。
配置文件不存授权、密钥、连接字符串或 Cookie。任务从仓库根目录启动。教学沙箱使用独立的 WASI、Docker、SSH 和 Kaggle 入口。

### 1. 先准备开发集和计分规则

- 在 S1 锁定前将公开样本逐行写入 `eval_harness/dev.jsonl`。每行至少有唯一字符串 `id` 和真实独立单位 `cluster_id`，至少五个独立集群。
  把原始文件的 SHA-256 写到 `config.json` 的 `dev_split.sha256`，填写 `cluster_unit`，例如 `dialogue_id`。
  不要放入留出行、个人信息或凭证。不要把留出数据混进代码或挂载数据集。
- GPU 任务需要 `eval_harness/runner.py` 提供 `evaluate(row, context)`。返回字典，须含字符串预测 `prediction`、每样本主指标贡献 `score`、
  实测整数 `tokens`、布尔 `truncated` 和实测 `dtype`。解析失败时预测与得分都填 JSON null 对应的 Python `None`。
  `context` 含方法名 `method_name`、模型 ID、精度、基准、开发集 ID、`device_map="auto"` 和已固定版本的 `snapshots` 路径。
  计分程序须自行正确加载权重并核对实际精度，禁止把测试答案交给待测模型。
- 上传包只包含 `method/` 下的允许文件、`eval_harness/runner.py`、`eval_harness/lib/*.py` 和本批开发集。
  远端记录实际卡数、峰值显存、处理时间和收敛告警。每个批次在新运行环境启动，适合批次之间独立的评测任务。
  本地按有效样本计算主指标均值，以独立集群稳健标准误构建正态近似 95% 区间。非可加指标须使用独立评测流程。
- Proxy 默认采用 `mode=choice`，样本再提供 `input`、`choices` 字符串列表和 `target`。`method/prompt.txt` 中含一个 `{input}`。
  选填 `image_base64`（JPEG/PNG），`input` 可用字符串数组表达多轮对话。每道题独立建会话，参考答案留在本地。主指标选择 `accuracy`、`em` 或 `exact_match`。非法输出保守地同时计入解析失败和潜在截断。
- Proxy 可指定 `batch_size` 将多条样本合入一个远端任务，默认 1。`mode=open_ended` 支持开放回答的精确匹配或 token F1，中文按单字计。`scorer=runner` 使用冻结的 `eval_harness/runner.py`，在无宿主文件权限的 WASI 沙箱运行 `score(row, answer, context)`，返回 `prediction`、`score`、`truncated`。`context["history"]` 包含本题各轮回答。多臂提示词可在 `method/prompts.json` 按方法名提供。单条预算须覆盖该题全部轮次。

### 2. 新建独立的 trial.json

下面的标识和版本只是字段示例。实际命令前替换为审批过的项目值。每条 S1 回执使用不同的已登记外部方法名。S2 使用候选方法名。

```json
{
  "run_id": "baseline_a_001",
  "method_name": "PublishedComparatorA",
  "git_commit": "1234567",
  "model_id": "Qwen/Qwen2.5-7B-Instruct",
  "benchmark": "LoCoMo",
  "dtype": "float16",
  "estimated_seconds": 1800,
  "estimated_usd": 0,
  "timeout_seconds": 3600,
  "owner": "your_kaggle_owner",
  "batch_size": 100
}
```

```powershell
python -m harness_core.cli run-trial <dir> --backend kaggle_t4x2 --preflight-n 8 --note "已审查本次公开数据与资源计划"
```

- `kaggle_t4x2` 需要现有 Kaggle CLI 会话及 `owner`，上限 43200 秒。可用 `dataset_sources` 挂载公开数据。
  联网默认关闭。只有 `enable_internet=true` 且 `hf_sources` 非空时允许启用。每项需 `repo_id`、`repo_type`（model 或 dataset）及 40 位提交 `revision`。
  下载后启用 Hugging Face 离线模式。该设置不能代替网络防火墙，授权前须检查所有远端源码。
- `colab_pro` 设 `gpu` 为 T4、L4 或 A100。也可直接使用 `colab_t4`、`colab_l4` 或 `colab_a100`。本机需有上级目录 `colab.cmd`。
  7–9B 若使用 T4 必须改用 Kaggle 双卡 FP16。失败也会尝试停止本任务会话，保留账户前后余额差。延迟结算或其他会话会影响差额。
  出现 `active.json` 未清除时先人工核实该命名会话及扣费情况。
- `kaggle_benchmarks_proxy` 使用在本机 CLI 可用的型号，`dtype` 设 `api`。填写正数 `estimated_usd`、`max_usd`、`max_request_usd`，
  可设 `concurrency` 为 1 至 4。单条上界乘样本数必须在任务总额以内。按整批最坏报价预留，逐波检查日、月剩余额度。
  仅对明确的 403 预算预留冲突降并发退避。请用可验证的单条上界，提供方实际计费超过预留后会停止后续提交，已产生的费用不能撤销。

### 3. 预检、回收和重试

预计超过 1200 秒或 1 美元时先运行 5 至 10 条真实样本，默认 8 条，若样本更少则使用全部样本。Proxy 授权上限超 1 美元也触发预检。
预检复用开发集前缀，不重复计费。可另设 `max_peak_vram_gb` 和 `max_seconds_per_item`。失败即停止，须检查原因后再继续。

`results/_pending/` 保存指纹、远端任务标识、预检、成功批次及 Proxy 的逐条 `calls.jsonl`。同一运行 ID 和相同契约可再次人工确认后恢复。
不确定的提交优先回收，禁止盲目重发。GPU 可从已下载的完整批次继续。远端中断且未下载的批次不能承诺恢复每一条。
验收成功后把原始记录按摘要保存到 `results/verified/<raw_predictions_sha256>.jsonl`，并写出 `run_receipt.json`。
S3 在 `trial.json` 增加 `target`，可选 `full`、`ablation`、`heldout`。每次运行一个模型、基准、方法组合。先完成开发集主矩阵和消融，后执行 `eval_harness/heldout.jsonl`。开发和留出文件可用 `benchmark` 逐行标明所属基准，摘要按完整文件计算。裁判配置的 `judge_scope` 选 `winner`（默认）或 `full`。首次获批的留出请求便冻结开发矩阵，结果会逐臂追加，不可重评。全部配对收齐后再 `submit`，失败或提交不全需显式重置并更换切分。
S1 自动汇入 `s1_baselines.json`，收齐所有基线后才可锁定。S2 自动评判、记账、提交快照或回滚。


## 文献、论文和独立审查

以下命令在 TryceResearch 仓库根目录执行。先安装 `requirements-agent.txt` 中的依赖，准备本地 TeX 发行版（推荐 pdflatex 与 bibtex）。编译在临时目录中进行，禁用 shell escape。只编译可信的本地稿件。工作模板用于匿名初审和本地页数检查，正式提交前仍需对照当届会议官方格式。

### 检索和核验

```powershell
python -m harness_core.cli literature <dir> --query "research question" --limit 50
```

- 可从 S0 到 S4 使用。检索会把查询词发送给外部索引，避免在其中填写私人资料。默认查询 Semantic Scholar、OpenAlex、Crossref 和 arXiv。可用重复的 `--source semantic_scholar`、`--source openalex`、`--source crossref`、`--source arxiv` 指定来源。请求限流会退避，单个来源故障会记录脱敏警告并继续。重复 `--query` 可合并检索词，`--append` 可合并已经核验的记录。有效去重结果不足 35 条不会写入。可选密钥只通过环境变量 `SEMANTIC_SCHOLAR_API_KEY` 和 `OPENALEX_API_KEY` 读取。
- `--limit` 取 35 至 80。按接口返回的 DOI、arXiv ID 和规范化标题去重。`literature/records.json` 与 `literature/verification_table.csv` 记录来源、标识和 venue 识别结果。每条 `catalogue_match` 表示在所列接口匹配到元数据。需人工核对文章内容、真实发表状态以及引文是否支持原文。仅有预印本记录不计入近期顶会。
- 检索会重建所管理的 `paper/refs.bib`。请将私人文献库另行保管。使用生成的稳定引用键，例如 `\cite{tr...}`。G4 对实际编译的引文再核对一次，要求至少 35 篇不同文献，当前及前两个公历年正式顶会占比至少 40%。

### S4 单源成稿

```powershell
python -m harness_core.cli init-paper <dir>
python -m harness_core.cli render-tables <dir>
python -m harness_core.cli audit-paper <dir>
```

1. `init-paper` 只写入空的 `paper/main.tex`。内置 ICML、ACL（正文 8 页）及 NeurIPS、ICLR（正文 9 页）精简骨架。只保留一套拟提交的 TeX、BibTeX 文件，归档草稿请移到 `paper/` 之外。
2. `render-tables` 从已通过 G3 的正式数据生成 `macros.tex`、`tables/main_table.tex`、`tables/ablation_table.tex`。宏名包含表、行和指标，正文引用宏。修改实验须回到相应门禁重新核验，请勿手改生成文件。
3. 替换全部 `TRYCEPLACEHOLDER` 及图稿。Figure 1 与主表 Table 1 都必须在正文前三页。保持参考文献在正文后、`\appendix` 在参考文献后，附录总计最多 10 页。可在 `reviews/identities.json` 提供需要禁止出现的姓名、单位等字符串数组，该文件不随评审包发出。自动扫描不能代替人工核对图片中文字及身份线索。
4. `audit-paper` 会写入 `paper/audit.json`，通过时更新 `paper/main.pdf`。无 TeX 环境时保留静态体检结果并拒绝推进。源码、证据、PDF 或审计记录有变动时重新核验。通过后执行 `transition <dir>` 进入 S5。

### S5 跨模型无分审查

在 `reviews/providers.json` 配置实际主研究模型和独立审查模型。例子仅说明配置结构，请使用确有访问权限的模型 ID。

```json
{
  "main_provider": "codex",
  "main_model": "gpt-6.1",
  "redteam_provider": "google",
  "redteam_model": "gemini-3-pro"
}
```

```powershell
python -m harness_core.cli redteam <dir>
```

默认仅生成 `reviews/preview.json`，不联网、不占轮次。核对立题、正式 JSON 回执、稿件、数值表格和文献能否外发。Codex 和 OpenAI 视为同族，Google 和 Gemini、Anthropic 和 Claude 各自归并。内置在线调用支持 OpenAI、Google Gemini、Anthropic 三种 API，分别使用 `OPENAI_API_KEY`、`GEMINI_API_KEY`、`ANTHROPIC_API_KEY`。切勿将密钥放入项目文件。

- 仅由获授权的操作者执行 `redteam <dir> --dispatch` 并在终端逐次确认。提交前先记轮次。请求不确定或响应不符合契约时停止，禁止人工改写结果。
- BLOCK 后核对 `reviews/redteam_r1.json`，每个硬缺陷在 `reviews/response_r1.md` 单独写一行，例如 `[1] 已收窄结果段结论并核对主表。`。只修复缺陷或删减弱支线。修稿、重新执行 `audit-paper`，再准备第二轮。第二次仍 BLOCK，停止自动审查并交给人处理。
- PASS 后由人执行 `approve <dir> --stage S5 --note "终审意见"`。再执行 `transition <dir>`，系统复验 G0 至 G5 和三次签字，在 `exports/` 生成匿名 PDF、可复现源码、正式指标与 SHA-256 清单组成的 ZIP。不会向会议系统提交，也不会附带审批记录、私人配置、原始输入和模型对话。


### 匿名投稿包的边界

`results/` 中的 `baselines.json`、`pilot.json`、`main.json`、`ablations.json` 和 `heldout.json` 仅包含可公开的测量字段。每个文件按本机正式结果的原顺序保留主指标、成本、聚类区间与有效样本数。原始回执、运行编号、提交哈希和切分摘要保留在本机。压缩包中的 `eval_harness/config.json` 用 `development` 与 `heldout` 表示两类切分。复查源码时需自行准备有授权的数据，不能把匿名包当作原项目目录恢复运行。提交前请人工复核图像内容及匿名要求。
