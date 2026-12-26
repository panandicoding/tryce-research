# Tryce Research · Changelog

[项目首页 · Home](README.md)　·　[中文指南](docs/AUTO_RESEARCH_ZH.md)　·　[English guide](docs/AUTO_RESEARCH_EN.md)

## v0.72 · 从立题到匿名交付 / From proposal to anonymous submission

- 将 Web 工作台与 CLI 接入同一研究目录。应用与理论项目按 S0–S6 推进，立题、冻结方法和终审由研究者签字。教学沙箱独立保留。
- 引入评估锁、成本与收益止损、Git 方法回滚、配对留出验证、实验账本和运行回执。算力适配器支持 Kaggle 双 T4、Colab Pro 和 Kaggle Benchmarks Model Proxy。
- 文献支持多源降级与增量合并。LaTeX 表格从核验结果生成，跨家族无评分红队最多两轮。匿名 ZIP 导出公开测量字段，移除内部运行和切分标识。
- Web and CLI now share a study directory with seven stages, three human sign-offs and a separate teaching sandbox. The evaluator is locked before pilots. Cost-aware selection, Git rollback, paired holdouts and receipts preserve the evidence trail.
- Added three compute adapters, incremental multi-source literature search, verified LaTeX tables, a two-round cross-family review and anonymous export. The local regression suite exercises both successful submission and budget exhaustion with mocked external services.

## v0.71 · 新种子复验与远程任务恢复 / Paired simulation checks and GPU recovery

- 模拟研究可保留每次独立重复的原始分数。选优后可冻结方案，在未参与选择的种子上单独复验，生成配对数据、改善幅度、胜出次数、区间和第二张图。
- Kaggle 提交同时核对状态码和平台回执。并发已满时自动等待，已创建的任务中断后按原编号查询。记录 GPU、PyTorch、CUDA、实际计算时间与总用时。
- 论文区分开发和复验结果，支持英文标题、独立图号与引文。复查包包含逐次分数、复验程序和经提交哈希核对的 Kaggle 源码。
- Added optional fresh-seed comparisons of frozen simulation methods, paired bootstrap intervals, development and verification CSVs, and a second figure. Kaggle jobs track capacity, queueing, hardware and computation time. Recovery distinguishes a rejected push from an uncertain response.

- 以真实 Codex CLI 和 Kaggle Tesla T4 跑通三轮开发、独立配对复验及七节双语稿。修正小误差线被点标记遮挡的问题，精修改动数字或引文时会记录保留初稿的原因。
- Verified the full workflow with Codex CLI and four private Kaggle T4 jobs. The paper reports every round, and the review log distinguishes retained drafts from accepted edits.

[实测任务 · Live study](docs/assets/research71.jpg)　·　[配对复验 · Paired scores](docs/assets/paired71.jpg)　·　[双语稿 · Manuscript](docs/assets/paper71.jpg)

<details>
<summary>Codex × Kaggle T4 · 实机案例 / Study details</summary>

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

</details>

## v0.70 · Auto Research

- 从研究方向创建独立任务，联网调研、构思假设、设计实验、编写程序、按结果迭代、绘图和双语写作。
- 增加本机 WebAssembly、CUDA 容器、SSH 远程容器与 Kaggle T4。可暂停、单步、调整方案或接管稿件，支持重启恢复和完整复查包。
- Added a checkpointed research agent, model-free retrieval benchmark, three-seed comparisons, a fixed evaluator after baseline, bilingual revision safeguards and per-round code export.
- [中文操作说明](docs/SANDBOX_ZH.md) · [English instructions](docs/SANDBOX_EN.md)

- 实机截图 · Screenshots　[入口](docs/assets/autopilot.jpg) · [检索实验](docs/assets/iterations.jpg) · [人工介入](docs/assets/intervene.jpg)

## v0.69 · 全流程科研工作台 / End-to-end research workspace

- 新增实证研究与综述两条路线、项目进度、对照设计向导、项目内检索、研究矩阵和独立实验方案。
- 增加本机文本分类训练和自有 Python 批量实验。结果可自动生成图表并追加到双语稿件。
- 支持 Markdown 导入、整稿组装、跨章节翻译与精修、审稿返修任务，以及可编辑 Word 和打印稿导出。
- Added study and review workflows, local training, repeatable Python experiments, automatic charts and bilingual results, manuscript import, batch editing, revision tasks, DOCX output and print views.

- 实机截图 · Screenshots　[项目](docs/assets/workspace.jpg) · [训练](docs/assets/training.jpg) · [写作](docs/assets/author.jpg)

## v0.68 · 研究项目与双语工作台 / Research workspace

- Added persistent projects with linked hypotheses, selected passages, experiment snapshots, figures and bilingual manuscript sections.
- Added grouped CSV statistics, paired scoring, fixed-budget threshold search, SVG and PNG export, revision history and an offline review package.
- Added a Windows launcher and model-change warnings. Local model traffic stays on loopback.
- 新增[英文使用指南](docs/WORKSPACE_EN.md)、[演示数据](examples/context-position.csv)与该版本的实机截图（[概览](docs/assets/overview.jpg)、[绘图](docs/assets/figures.jpg)、[精修](docs/assets/bilingual.jpg)）。

- 新增本机项目首页、Idea、文献导入、实验快照、图表、分章写作、双语修订与复查导出。原版文献页保留在 /literature，合成实验室保留在 /lab。
- 支持 CSV 分组统计、配对评测和固定预算阈值搜索。图表与实验绑定，稿件可引用来源、实验和图号。复查包包含离线阅读稿和原始数据。
- 新增同名配置更换模型的启动前提醒，避免回环模型请求走系统代理。Windows 可用启动器打开，原 atlas.sqlite3 继续使用。

## v0.67 · Markdown 说明达到调用上限为何保留初稿

- 正式评审已保存、但因模型调用上限而未请求修订时，转发的 Markdown 也会说明保留初稿的原因。只补充已有记录，不重发请求。

## v0.66 · 辅助技术可按 DOI 区分同名来源

- 正式研究中，标题相同但 DOI 不同的来源在勾选、查看与弹窗标题的无障碍名称里带上 DOI。普通来源与导出不变。

## v0.65 · 不再混用同名不同 DOI 的摘要

- 跨检索式优先按 DOI 去重；标题相同但 DOI 不同的记录分开，遇到多个 DOI 时也不猜测无 DOI 记录的归属。此改动只影响新检索，不改写已保存记录。

## v0.64 · 保存模型主张时保留常见 NLP 记号

- 正式初稿和修订稿的主张及其局限说明保留 `<mask>`、`<unk>`、`<pad>` 和 `<eos>`。不影响摘要引文校验，也不改动已保存的报告。

## v0.63 · 导出的主张保留尖括号记号

- 正式 Markdown 的当前和历史稿中，已保存的主张与局限里的 `<mask>` 等符号不会被 Markdown 当成标签吞掉。引文核对和 JSON 不变。

## v0.62 · 沿用问题时提示未沿用的模型角色

- 旧模型配置已移除或不可用时，启动前会看到哪些角色目前采用内置方式。原研究及导出不受影响。

## v0.61 · 阶段导出标明是否已保存报告

- 正式研究尚未保存报告时，Markdown 明确说明无法判断是否有主张通过证据检查，不把未检查与检查结果为空混为一谈。已保存稿件和 JSON 不变。

## v0.60 · 停在来源筛选时标明预选项

- 正式任务在确认来源前停止时，页面说明已保存的预选项不含临时勾选；恢复后可以重新筛选。导出格式不变。

## v0.59 · 手机打开长引文时先看到高亮

- 当一段引文比摘要视窗还长时，打开出处会先露出高亮开头，不必手动寻找。短引文和导出内容不变。

## v0.58 · 阶段导出的版本标记与工作台一致

- 正式任务尚未完成时，Markdown 的评审溯源把最新版本标为「最新保存稿（未完成）」。任务完成后仍显示「当前报告」。

## v0.57 · 用报告里的编号直接找来源

- 在证据页搜索框粘贴 `[S1]` 或 `[S10]`，可精确找到对应的来源，不用重新搜索题名。原有文字搜索和筛选不变。

## v0.56 · 待核对的引文在主张旁标明

- 正式 Markdown 的主张首行只列仍能在已选摘要中逐字找到的引文编号。其余引文标为待核对，原因留在下一行。逐字找到不代表引文支持主张。

## v0.55 · 导出时保留检索式原文

- 正式 Markdown 的检索覆盖和研究轨迹会保留检索式里的特殊符号，例如 `<mask>` 和 `<unk>`，避免不同的检索式在读者眼里变成同一句。检索结果与覆盖判断不变。

## v0.54 · 核对来源后回到原位置

- 正式任务运行中，如果证据没有更新，后台刷新不再重绘来源列表。从「检索覆盖」关掉来源窗口后，可以继续用键盘检查原来的条目。真实更新仍会立即显示。

## v0.53 · 确认失败时找回已保存的记录

- 如果来源确认的响应失败，只重新读取当前任务，不重复提交。已推进的任务会显示服务器保存的选择；仍在等确认时保留本页未确认的选择和原来的错误提示。

## v0.52 · 查引文时保留键盘位置

- 正式报告仍在评审时，内容没有变化的后台检查不再重绘报告。关闭引文窗口可以回到刚才的按钮，继续逐条核对。报告更新后仍正常显示新内容。

## v0.51 · 看完版本对照即可下载报告

- 正式报告完成修订后，在版本对照末尾也能下载和顶部相同的 Markdown，旁边提示转发前检查旧稿等内容。仅下载，不自动发送。

## v0.50 · 没有评审意见不等于结论已证实

- 正式 Markdown 遇到确实完成但未提出意见的模型评审，会在评审段说明这一状态，并提醒它不等于主张已经证实。

## v0.49 · 导出就近说明模型评审状态

- 已完成的正式报告若因模型评审失败而保留内置核对清单，会在清单旁说明模型评审未完成，并区分可确认重试和已达调用上限。

## v0.48 · 从旧稿的引文旁打开出处

- 已完成的正式报告在版本记录中附上可核对引文的来源页，方便对照修订前后的依据。引文未通过核对或来源地址不可用时，不添加链接。

## v0.47 · 导出保留文献标题的原始符号

- 正式 Markdown 文献表保留标题中的星号、反引号等字面符号，方便按原题录复查。已选仅有题录的条目也适用；不改变来源地址或引文核查。

## v0.46 · 导出引文保留原始符号

- 正式 Markdown 的当前稿和旧稿保留已核对引文中的星号、反引号等符号，避免被渲染器解释成排版。来源链接和 JSON 不变。

## v0.45 · 任务刷新不打断键盘浏览

- 研究记录列表刷新时，焦点留在仍可见的同一条记录。主动打开记录或新建任务，仍按原方式移动焦点。

## v0.44 · 兼容旧编码终端启动

- 启动提示可在 ASCII、CP1252 等编码下输出。启动后中文网页和导出仍为 UTF-8。

## v0.43 · 网页也标明无法核对的存档引文

- 正式记录的报告和历史版本只把能在已选摘要中逐字核对的片段列作引文，其余标注待核对及原因。保留原始记录和导出。

## v0.42 · 案例按复查顺序支持键盘操作

- 核对当前引文、查看覆盖缺口后，继续按 Tab 就能进入修订对照。顶部评审入口与导出内容不变。

## v0.41 · 重试被拒绝后键盘焦点不丢失

- 原评审检查点刷新后仍可重试时，键盘焦点回到同一按钮。若已切换研究记录或移动焦点，不拉回原处。
- 不自动重发，不改变费用提示、重试限制或报告。

## v0.40 · 导出不把未核实引文当摘录

- 正式 Markdown 复核当前和历史版本的已存引文。摘要找不到对应文字、来源缺失或不唯一时，标为「引文待核对」。
- 已核实的摘录、JSON 与保存的记录不变。

## v0.39 · 无模型摘录不被短摘要挡住

- 正式研究使用内置摘录时，跳过只有题录或不足引文长度的来源，再按已选顺序摘录，最多六条。
- 未选文献不会进入报告；未改动模型生成或公开案例。

## v0.38 · 复查完就能导出报告

- 公开论文案例的版本对照末尾也可下载同一份 Markdown；读完不用返回页首。网页版和单文件预览均可操作。
- 不改导出的内容、正式研究或演示样例。

## v0.37 · 看检索缺口时也能看到失败提示

- 正式研究曾有已记录的检索失败时，在报告和证据库的检索覆盖中提醒：不能断定检索已经完整执行。不会猜哪条检索式失败，也不改覆盖计数。
- 导出、保存数据和离线案例不变。

## v0.36 · 导出区分内置核对清单与模型意见

- 正式 Markdown 的首处反方审查，若存档能确认输出来自内置清单，直接说明不是模型评审意见。旧记录来源不明时不猜测。
- 未改动评审内容、旧稿、JSON 或公开案例。

## v0.35 · 引文无法在已存摘要中核对时明确提示

- 正式报告的引文弹窗区分找到原句、摘要中没有对应片段，以及本次记录缺少摘要或引文。不把未匹配当成已经核对，也不判断全文是否包含该句。
- 未改动保存的主张、摘要、导出或公开案例。

## v0.34 · 从长版本对照回到报告

- 已完成的正式研究可在版本对照末尾直接返回研究报告。键盘焦点落到主张列表开头，不用滚回页首找标签。
- 不推断新旧稿主张的对应关系。公开案例、演示、导出与保存数据不变。

## v0.33 · 界面区分未完成的阶段记录

- 未完成的正式研究在报告开头提示不是最终结论；查看引文和评审版本时也保留未完成标记。阶段记录仍可复查。
- 导出、保存数据和公开案例不变。

## v0.32 · 公开案例的文档直达

- 首页和设计说明可直达案例操作、导出复查和 Q2 对照建议，不再让三条入口落到同一段概览。保留原链接入口。
- 仅修改文档；工作台与导出不变。

## v0.31 · 未完成报告在正文前标明状态

- 从中断、失败或停止的正式任务导出的 Markdown，会在开头标明未完成。合作者只看到文件，也不会把保留的阶段记录当成最终结论。
- 已完成报告、JSON 和公开案例不变。

## v0.30 · 文献列表指出哪条只有题录

- 正式 Markdown 在已选但没有摘要的文献旁标注「仅题录」，即使这条记录无法归入某个检索式。
- 注记只表示本次保留记录没有可查看的摘要，不评价相关性或证据强度。来源数据、JSON、公开案例与合成演示不变。

## v0.29 · 区分已选题录与可查看摘要

- 正式运行确认来源后，运行轨迹与 Markdown 分别列出已选记录总数、含摘要数和仅题录数。选中题录不代表有可引用的摘要。
- 数量只反映本次确认的记录和摘要是否存在，不判断证据支持度。旧记录、公开案例和合成演示保持原样。

## v0.28 · 核对缺口时保留展开状态

- 同一份研究的「报告」和「证据库」各自记住检索覆盖是展开还是收起。打开原文或切换视图后，不必重新展开查找缺口。
- 状态仅用于当前加载的记录，不改变来源、覆盖判断或导出。

## v0.27 · 在当前评审记录保留浏览位置

- 从版本对照切去核对报告、来源或运行记录，再回来时，初稿和修订稿分别保留各自选中的主张。
- 浏览位置不写入研究记录或导出，不跨研究或页面刷新。离线演示重新打开同一条仍在内存的记录时，保留该记录自己的位置。

## v0.26 · 导出说明何时不能重试评审

- 达到模型调用上限时，正式 Markdown 与界面一样注明不能重试，不再显示为待决定。若上一请求结果不明，继续提醒该请求可能已计费。
- 模型调用上限、重试流程、完整 JSON 与演示不变。

## v0.25 · 首页聚焦当前版本

- 首页用一个案例说明如何核对原文、识别证据缺口和分享报告；启动和模型配置入口分开。历史版本只在本文件逐条列出。
- 程序与 v0.24 相同。

## v0.24 · 离线轨迹显示实际选中数

- 离线合成演示只确认部分来源时，研究轨迹和 JSON 的「证据已选定」按实际勾选计数，不再显示预设的 4 条。
- 去重检索总数、主张、覆盖统计、公开案例和本地服务版不变。

## v0.23 · 键盘筛选时不跳回页首

- 在「已选来源」里取消一条后，焦点留在相邻来源；当前列表为空时，回到筛选器。
- 不改勾选内容、筛选条件或报告，不会替你确认来源。

## v0.22 · 案例报告注明评审对象

- 已完成的公开案例 Markdown 注明 R1 评审的是初稿 v1，而非修订稿 v2，并说明主张编号怎样对应完整记录中的稿件版本。
- 来源节选、证据缺口、完整 JSON 和正式检索报告不变。

## v0.21 · 切换研究后，接着筛选来源

- 在同一标签页切到另一项研究再回来，仍处于原确认步骤的任务保留未确认勾选，包括全部取消。选择不会带到另一项研究。
- 未确认改动仅在当前标签页暂存。刷新、停止任务或读到变化后的任务记录，不沿用旧勾选；确认后才进入综合。

## v0.20 · 「无匹配」不等于检索顺利完成

- 如果正式运行留下已识别的文献检索失败记录，导出的 Markdown 会在「检索覆盖」里标注。正常查无匹配与曾发生检索失败不再显示成同一份覆盖说明。
- 告警无法追溯到具体检索式；提示不逐条归因，也不转发原始错误。覆盖统计、完整 JSON、演示和公开案例不变。

## v0.19 · 输入前就说明当前模式

- 把演示和正式模式的提示移到问题输入框前。演示会展示固定的合成示例，不回答输入的问题；正式模式仍提示哪些内容可能发给外部服务。
- 不改变默认模式、快捷键、检索或导出。

## v0.18 · 打开源码页时也知道下一步

- 直接打开 `web/index.html` 时先显示本地服务和离线预览的启动说明，不显示无法使用的研究按钮。
- 正常打开本地工作台或生成的 `preview.html` 时，案例、正式运行和导出流程不变。

## v0.17 · 第一次打开案例，先看原文

- 公开论文案例在确认来源之前提供查看 S1 摘要的入口。看完可以直接返回，不会替你选中来源或继续任务。
- 首页补充生成和打开离线预览的步骤，区分独立预览文件与源码页面；正式检索仍需要启动本地服务。

## v0.16 · 从导出的引文打开来源页

- 已完成的正式 Markdown 报告会在当前引文旁提供来源页链接（若有可用链接），不用先翻到末尾的文献表。
- 来源页链接不等于全文访问或语义核验。旧稿、来源记录、完整 JSON 和公开案例不变。

## v0.15 · 分清在读哪版、评审的是哪版

- 有完整修订记录的正式 Markdown 会在当前主张、评审意见和旧稿旁标注版本。对初稿的评审不再紧跟修订结论却不注明对象。
- 标签不意味着修订稿已重新评审，也不判断各条意见是否已经解决。完整 JSON、合成演示和公开案例不变。

## v0.14 · 下载前就知道文件里有什么

- 正式检索区分供阅读的 Markdown 和完整记录 JSON；未完成的任务会标出「未完成报告」。
- 两种文件都可能带上检索式、历史稿、评审和模型记录，JSON 还可能包含未选来源。下载入口提示转发前核对；不改变文件本身或公开案例。

## v0.13 · 把主张和引文放在一起核对

- 点主张旁的引文编号，同一窗口会显示这句话、版本信息和对应的原文节选。点旧稿里的编号，看到的是当时的主张，而非当前结论。
- 单独打开来源时，不关联任何主张。引文高亮只用于定位，是否支持主张仍需读者判断。

## v0.12 · 引文能找到，主张还要核对

- 正式检索导出的 Markdown 在「研究主张与引文」之前说明核查范围。摘要写的是“未提高”，报告却说“提高了”，即使引文原样保留，主张也可能是错的。
- 本地测试用合成摘要和模拟模型响应复查这条提示。它不会自动判断语义或删除所有缺乏支持的主张。公开论文案例、合成演示和 JSON 导出不变。

## v0.11 · 先读结论，再查缺口

[查看当时的界面 · Screenshot](docs/assets/public-case-v0.11.png)

- 完成公开论文案例后，「研究报告」先显示修订结论和可点开的 S1 原文节选，再显示展开的「案例覆盖」。Q2 仍标为「本案例未覆盖」。
- 只调整这一份案例报告的阅读顺序。「证据库」、正式检索、合成演示和导出内容不变。

## v0.10 · 从一条主张开始复查

[查看当时的界面 · Screenshot](docs/assets/public-case-v0.10.png)

- 项目首页用公开论文案例展示复查路径：核对原文、指出缺口、理解修改，再把报告交给合作者。
- 详细的[使用指南](docs/USER_GUIDE.md)保留了多模型配置、检索范围、失败恢复、导出字段、验证命令和独立实验室说明。本次调整不改变任务数据和运行流程。

## v0.9 · 未回答的问题，需要什么证据？

- 公开论文案例的 Q2 旁和 Markdown 报告中都给出一项对照建议，说明要固定哪些条件、比较什么指标。
- 建议不算证据。Q2 保持未覆盖，原始 JSON 记录不变；正式检索和合成演示不添加这项建议。

## v0.8 · 给合作者的 Markdown 报告

- 已完成的公开论文案例先列当前结论、摘要节选和论文链接，再列未回答的问题与修改理由。已撤回的初稿放在末尾，单独标注。
- 旧版已完成的公开案例可以重新导出。JSON 仍保留完整记录，正式检索和合成演示的 Markdown 版式不变。

## v0.7 · 公开论文案例

- 用一段公开论文摘要展示为什么逐字引用仍可能夸大结论。核对 S1 原文、查看案例未覆盖的 Q2，再对照初稿、评审意见和修订稿。
- 导出 Markdown 或 JSON，离开工作台仍可复查。案例中的评审和修改是编写好的示例，不是实际评审或复现实验。
- 保留原有合成演示和正式检索，三者分开标记。

## v0.6 · 评审中断恢复

- 评审失败、回复不兼容或请求结果未确认时，显示原因和调用编号。手动确认后只重新运行评审和满足条件的修订，复用已保存的初稿及证据。
- 不自动重发结果未确认的评审请求，提醒可能重复计费。保留过去的调用与已生成的检查记录。
- 恢复范围仅限评审，离线演示仍不访问模型服务。

## v0.5 · 检索覆盖

[查看当时的界面 · Screenshot](docs/assets/coverage-v0.5.png)

- 证据库和报告可按检索式核对已选摘要、仅题录来源和排除项。筛选时预览，确认后保存，JSON 和 Markdown 均保留检索覆盖信息。
- 多条检索式命中同一来源时，每行保留这个来源一次。归属缺失、已选无摘要、匹配项被排除与本次未保留匹配记录分开显示。旧记录缺少映射时不推断。
- 仅说明本次保留的来源是否具备摘要，不评价主题相关性、证据质量或结论是否成立。演示使用固定合成子问题，包含一项无匹配的对照。

## v0.4 · 评审溯源

- 新增初稿、评审意见与修订稿对照，保留每个版本自己的主张、摘要原文与来源编号。Markdown 与 JSON 可导出溯源记录。
- 记录模型请求与结果，区分模型回复、调用失败、格式不兼容、内置摘录及固定演示。无意见或修订内容相同时不会虚构新版本。
- 演示使用合成材料和固定修订，不调用模型。真实评审只关联到报告版本，不推断单条意见与单条主张的因果关系。
- 名称改为 Tryce Research。启动脚本、数据库文件和配置变量继续兼容旧版，历史数据不会自动补造缺失的溯源。

## v0.3 · 双分支对照

- 本地实验室新增具名假设对照。两条分支各改一项，独立从相同基线出发，共用同一批题，不会把第一条分支的效果带到第二条。
- 新增逐题胜负与共同对错统计、同分规则、单支失败隔离。记录父试验、实际改动、每支预算和停止原因，可从历史记录恢复并导出 JSON。
- 保留逐轮搜索、旧数据库及留出集确认流程。开发集选定后不可改选；留出集不参与候选间比较。
- 限制：只支持内置合成决策题的四种改动，两支各评估一次。不是通用实验执行器，也不代表大模型或人类能力。实验室需要本地 Python 服务，单文件预览仅展示文献流程。

## v0.2 · 本地实验室与文献工作台

- 加入独立的离线近邻策略搜索，支持固定预算、逐轮保留或舍弃、留出评估和结果导出。
- 更新文献研究界面，支持来源筛选、查看摘要、证据追溯与运行记录。

## 后续方向

下一步关注真实文献报告中的交接问题，尤其是怎样区分原文、模型意见和作者判断。合成实验室的评估器扩展暂缓。
