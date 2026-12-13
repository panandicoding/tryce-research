# Tryce Research

**A local-first research agent for literature search and multi-model review.** Trace quotes back to abstracts, spot gaps in your search, and compare drafts before and after review.

**本地优先的多模型研究工作台。** 在写报告前看清哪些检索式还缺摘要，评审后对照初稿与修订稿，点来源编号核对原文。

[检索覆盖](#v05检索覆盖) · [评审溯源](#v04评审溯源) · [模型配置](#多模型按角色设置不把密钥放进网页) · [离线实验室](#实验室启动一次离线搜索) · [能力边界](#设计与边界) · [更新记录](CHANGELOG.md) · [MIT](LICENSE)

## Quick start · 本地启动

Python 3.10+ · 仅需标准库 · 离线演示无需 API 密钥。下载并解压源码，在项目目录运行：

| Windows | macOS / Linux |
| --- | --- |
| `py atlas.py` | `python3 atlas.py` |

打开 [http://127.0.0.1:8765/](http://127.0.0.1:8765/)，点击 **填入演示题 → 启动研究**。演示不联网，使用固定合成材料。

### v0.5 · 两个缺口，两种原因

在证据库取消勾选 **S2 和 S4**。第二项曾命中两条来源，但都被你排除了；第三项在本次保留结果中没有匹配。重新勾选 S2，看看哪一行发生变化。

![Tryce Research v0.5 离线演示：Q1 有已选摘要，Q2 的来源均已排除，Q3 在保留结果中无匹配](docs/assets/coverage-v0.5.png)

确认所选来源后，进入 **研究报告 → 评审溯源** 对照两个版本。检索命中不代表相关，逐字引文也不能证明结论成立。

## 使用与配置

关闭终端可停止服务；任务保存在本地 `atlas.sqlite3`。可换端口 `--port 9876` 或数据库 `--db path.sqlite3`。文献工作台和实验室是两个独立流程，不会从论文自动生成或执行实验代码。

正式模式默认检索 Crossref 和 arXiv。有摘要才能产生带证据的主张；只有书目信息的结果仍显示在证据库。可用 `OPENALEX_API_KEY` 加入 OpenAlex。建议在未配置规划模型时用具体的英文检索词。正式模式不配置模型仍可使用：综合退回到已选摘要摘录，明确标注不是模型分析。

## v0.5：检索覆盖

在 **证据库** 或 **研究报告** 中展开 **检索覆盖**，查看每条检索式对应的已选摘要、仅有题录的已选来源，以及排除的来源。修改勾选时可预览变化；确认后服务器保存这次选择，Markdown 和 JSON 反映已保存状态。筛选列表本身不是排除操作。

演示中的四条合成材料对应三条固定子问题，不随输入问题变化。S2 同时属于前两条；只选 S2，两项都有已选摘要。只选 S4，第一项的来源全部排除。第三项“同一任务中人类与模型的错误分布是否相同？”在本次保留结果中无匹配。这是**不同原因造成的缺口**，不表示研究问题已被回答或相关研究不存在。

- **范围**：正式模式按实际检索式分组，不用模型推断主题。一条查询不一定等于一个独立子问题。以最终保留的去重记录为准，不代表检索引擎的全部命中。跨检索式命中的同一条记录可在多行出现，每行只计一次。摘要按合并后的记录判断，可能来自另一个索引。非空摘要不等于可引用片段、相关文献或支持结论的证据。
- **字段**：单次运行及 JSON 导出的 `coverage.rows` 按检索式顺序列出 `abstract_ids`、`metadata_ids`、`excluded_ids`。行状态依次区分 `available`（有已选摘要）、`metadata_only`（已选仅题录）、`excluded`（全部未选）、`unknown`（归属不明）与 `no_match`（本次保留结果无匹配）。
- **缺失信息**：顶层 `coverage.status` 的 `available / partial / unavailable` 仅说明检索归属记录是否完整，不是研究证据评级。`unmapped_ids` 单列归属不明的来源。旧记录没有 `coverage` 时不补造映射。若检索服务失败，应另查告警，不能从空结果推断不存在相关研究。

## v0.4：评审溯源

在 **研究报告 → 查看评审与版本** 或 **评审溯源** 中，先看评审意见，再核对初稿和修订稿的来源编号与摘要片段。演示模式会用同一段合成材料，展示一条过度归因的初稿如何改成更谨慎的说法。它不调用模型，也不是实测结论。

- **版本保存**：初稿为 `v1`，评审记录为 `R1`，意见编号从 `I1` 开始。只有通过摘录检查且内容改变的修订才新增 `v2`；旧版本不会被新稿覆盖。评审针对整份初稿，不假设逐条对应。引用检查只核对来源 ID 和摘要中的原文片段，不能证明语义支持，也不能替代同行评审。
- **实际路径**：模型调用编号为 `C1` 等，分别记录请求模型、服务返回的型号（如有）、配置 ID 和状态。尝试不等于成功；服务未返回型号时，显示的是请求 ID，不能核实服务端实际版本。内置摘录、核对清单与合成示例单独标识，均不冒充模型输出。模型没有意见不代表它已验证论断。
- **失败行为**：写作模型未接入、调用失败或初稿格式不兼容时，使用已选摘要摘录。评审不可用时，显示内置核对提示，不触发模型修订。只有模型初稿收到有效的非空模型意见时，才请求一次改写。修订失败、不合规或内容不变均保留初稿。
- **导出与兼容**：`GET /api/runs/{id}` 与 `/json` 导出中的 `provenance` 包含 `versions`、`current`、`review` 和 `revision`，可按 `actor.call_id` 查 `usage`。Markdown 保留版本、意见及摘要出处。旧记录未保存溯源时不补造历史。导出不附服务地址、密钥配置或原始模型请求，但可能包含研究问题、查询、摘要、旧稿和已被否决的说法，分享前请检查。版本记录是本地快照，不是防篡改日志。

为兼容旧安装，仍沿用 `atlas.py`、`atlas.sqlite3` 和 `ATLAS_MODELS`，无需改名或迁移原有数据。

## 多模型：按角色设置，不把密钥放进网页

在启动服务前设置环境变量。按你在各服务实际可用的模型 ID 修改；不要把真实密钥写入 repo。下面是 Windows PowerShell 示例：

```powershell
$env:OPENAI_API_KEY = 'your-key'
$env:ANTHROPIC_API_KEY = 'your-key'
$env:GEMINI_API_KEY = 'your-key'
$env:ATLAS_MODELS = @'
[
  {"id":"oai","name":"OpenAI","provider":"openai","model":"YOUR_OPENAI_MODEL_ID"},
  {"id":"claude","name":"Claude","provider":"anthropic","model":"YOUR_CLAUDE_MODEL_ID"},
  {"id":"gemini","name":"Gemini","provider":"gemini","model":"YOUR_GEMINI_MODEL_ID"},
  {"id":"ollama","name":"Ollama 本地","provider":"ollama","model":"YOUR_PULLED_OLLAMA_TAG"}
]
'@
py atlas.py
```

Bash：`export ATLAS_MODELS="$(cat models.example.json)"`，再分别 export 密钥。只使用本地模型时，删掉不用的配置并保持 Ollama 已启动、模型已下载。 `compatible` 可加其他兼容端点，例如用 `base_url` 指向你的 OpenAI 兼容网关；映射用 `key_env`，本地免密端点填空串。管理员才能改变端点，前端没有写入口。支持 OpenAI Chat Completions、Anthropic Messages、Gemini OpenAI 兼容接口、Ollama 及其他兼容服务。实际支持的模型参数取决于供应商；没有真实密钥时不能验证云厂商账户模型。

在 UI 切到「正式」，分别选择规划、综合、审查模型。也可以同一个模型做三个角色，或关闭任意角色使用内置流程。**正式模式会把检索词发给索引服务；选了云端模型时，问题及相应摘要也会发去服务商。** 不要放未获授权的保密数据；云 API 可能收费。

## 设计与边界

- **有边界的流程，而不是无限 agent 循环。** 规划至多 3 条查询，每次最多纳入 12 条记录；综合与审查最多一轮修订。单次任务常规最多 4 次模型请求（含规划、综合、审查、修订），记录实际用量；恢复流程还有累计上限。arXiv 进程内串行限速。
- **人可以在关键处接管。** 默认证据关卡暂停再继续，可增减来源。运行可停止，网络调用需要等待返回或超时；中断、失败可从检查点恢复。若要换检索词或模型，建立新任务。
- **证据分级。** 正式模式只抓取公开文献索引的元数据和摘要；预印本、仅元数据条目分别标识。合成材料在离线演示中标明，不默认混入正式结果。程序拒绝选定来源中不存在的引用、原文里不存在的片段；这不检查反推、因果或语义蕴含。人仍需核查全文。审查模型反馈及修订状态均保留。
- **可审计输出。** Markdown 面向阅读，JSON 保存查询、选中来源、提示阶段对应模型、用量（供应商返回时）、告警与运行轨迹。不会记录 API 密钥。摘要可能受版权保护；开源时勿提交私人数据库，转发报告前检查来源许可。
- **部署与能力限制。** 服务只绑定回环地址，面向单用户，不要直接暴露到互联网。没有团队认证、全文阅读、任意实验代码执行、浏览器自动化或自动投稿。网上文本和模型输出是数据；不执行它们。扩展新模型可参考 `PRESETS` 和 `model_request`，新学术来源参考 `sources`。
- **离线预览**：独立 HTML 可双击打开。用固定合成材料模拟筛选、综合与导出，只展示工作台交互。实际研究使用 Python 服务。

## 验证

```sh
python -m unittest discover -s tests -v
node --check web/app.js  # 可选
node --check web/experiment.js  # 可选
python build_preview.py preview.html
node tests/test_preview.cjs preview.html  # 可选
```

测试覆盖 Demo 端到端、门槛筛选、跨查询去重与检索缺口、报告导出、运行恢复、来源/引用拦截、跨站请求拦截、模型路由、两类模型协议、版本快照、模型失败回退与旧记录兼容。测试以模拟模型响应为主，不代表已用真实 API 密钥验证所有模型。正式文献入口和来源状态可在「模型与数据源」及运行轨迹查看。

接口参考：[Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/) · [arXiv](https://info.arxiv.org/help/api/user-manual.html) · [OpenAlex](https://help.openalex.org/api/) · [OpenAI](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create) · [Anthropic](https://platform.claude.com/docs/en/api/messages) · [Gemini](https://ai.google.dev/gemini-api/docs/openai) · [Ollama](https://docs.ollama.com/api/openai-compatibility)


## 实验室：启动一次离线搜索

启动 Python 服务后，选择 **实验室**，或打开 [本机 /lab](http://127.0.0.1:8765/lab)。可先拖动示例中的费用滑块，再按 **启动实验**。离线单文件预览不含 Python 计算服务。

- **任务**：路线 A 固定得 100；路线 B 等概率得 100 + 差值 ± 波动幅度。若花费成本查明 B 再择优的期望收益严格高于直接决策，则应查看。根据这个规则生成标签。各组中两类各半，按（绝对差值、波动幅度、费用）分组隔离，不让等价题跨集。
- **搜索**：固定训练集 128 题；开发集 32–256 题（偶数）。以含无关随机票号、不缩放、曼哈顿距离的 1 近邻为基线。优先尝试改变一项设置：票号、缩放、近邻数、距离；邻域耗尽则尝试组合。最多评估 12 个不同候选，基线另计。只有同一开发集答对数严格上升才采纳。每次运行的逐轮改动、配置、误查与漏查数、决策和数据指纹可导出 JSON。
- **留出集**：每次运行独立预设随机种子，公开其 SHA-256 承诺。先固定开发集所选策略，只有点击 **评估已选策略 → 确认评估** 才生成同样大小的留出集，对比基线和所选策略。重复请求只读取归档；确认后的 JSON 含复现用种子。同一用户可访问本机数据库，这不是对数据库所有者的加密隔离。
- **解释**：这是含刻意干扰项的合成流程示例，不是人类或大模型能力实验。多轮选择会高估开发集表现；不要挑多次运行中的最高留出分数。实验室不联网、不使用模型额度，也不执行用户提供的代码。

可用 `python -c "import experiment as e; print(e.search({}))"` 复算默认开发集结果。不触碰留出集，不写数据库。默认种子 42、开发集 96 题、8 个候选，基线 57/96，最终选择第 5 轮 87/96。接口：`POST /api/experiments` 接受 `{"seed":42,"budget":8,"size":96}`，`GET /api/experiments` 返回最近 100 条摘要；`GET /api/experiments/{id}` 读取记录，后缀 `/json` 为下载；仅在明确确认时 `POST /api/experiments/{id}/holdout` 并传入 `{"confirm":true}`。

## v0.3：双分支对照

进入 **实验室 → 双分支对照**。给两条假设取名、各选一项不同改动，然后启动实验。**名称只是标签**，不会把文字送给模型，也不决定实际改动。导出的 JSON 会保存名称，分享前请检查。

例如，要区分「移除无关票号」和「仅缩放特征」的效果，使用以下请求体调用 `POST /api/experiments`：

```json
{
  "mode": "branches",
  "seed": 42,
  "size": 96,
  "branches": [
    {"name": "移除无关票号", "axis": "ticket"},
    {"name": "仅缩放特征", "axis": "scaled"}
  ]
}
```

- **控制变量**：A、B 都从基线 #0 派生，用相同的训练集、开发集和评估器，不继承对方的改动。固定可选项为 `ticket`（移除票号）、`scaled`（开启固定缩放）、`k`（1→3 近邻）、`metric`（L1→L2）。名称须为不同的 1–40 字可显示文本。总预算只能省略或设为 2，即每支 1 次评估，基线另计。没有多层分叉或无限重试。
- **读结果**：示例基线答对 57/96，A 为 85/96，B 为 80/96。A 多答对 5 题，但并非每题都占优：共同答对 74、仅 A 答对 11、仅 B 答对 6、共同答错 5。`trials[].delta` 是各支相对基线的答对数变化；`comparison.delta` 是 A 减 B。这是开发集描述统计，不是显著性或外部有效性结论。
- **选择与失败**：仅答对数严格超过基线者可入选，取其中最高者。若同时超过基线且同分，按 `ticket → scaled → k → metric` 固定优先级决定，交换位置不改变入选改动。与基线打平则保留基线。分支失败消耗本支预算，分数为 `null`，不影响另一支；逐题比较标为 `incomplete`。两支都失败则禁用留出评估。公共基线评估失败则不建立实验。
- **冻结与复查**：`branches[]` 保存名称、父试验、实际改动、预算、结果与停止原因，按 `step` 对应 `trials[]`。留出评估仍需明确确认，只有基线与已选方案参与，不能将两个候选都拿到留出集上再挑。若保留基线，只计算一次基线。旧版逐轮记录无需迁移。

更多变更见 [CHANGELOG.md](CHANGELOG.md)。
