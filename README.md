# Tryce Research

**v0.67** · Local-first evidence review
**Trace a research claim back to the passage it cites.** Tryce is a local-first review workspace for independent researchers and small teams. Send a collaborator one Markdown file with the current claim, the quoted passage, and the reason for the revision.

**论文说「往往」，报告却写成了「一定」。** 用 Tryce 把这句话和原文放在一起读，看看为什么要改，哪些问题还没有证据。合作者不用安装 Tryce，也能复查你导出的报告。

[Quick start · 本地启动](#start)　·　[Example · 公开案例](#example)　·　[Guide · 使用指南](docs/USER_GUIDE.md)　·　[Models · 模型配置](docs/USER_GUIDE.md#多模型按角色设置不把密钥放进网页)

![公开论文案例：对照修订后的主张和 S1 摘要原文，查看 Q2 还缺什么证据](docs/assets/public-case-v0.11.png)

<a name="start"></a>

## Quick start · 本地启动

Python 3.10+ · Standard library only · Chinese interface · Offline example, no API key

Clone or download the source. 在项目根目录运行，无需安装依赖。

```sh
git clone https://github.com/panandicoding/tryce-research.git
cd tryce-research
```

| Windows | macOS / Linux |
| --- | --- |
| `py atlas.py` | `python3 atlas.py` |

Open [http://127.0.0.1:8765/](http://127.0.0.1:8765/) → **打开公开论文案例** → **查看 S1 摘要节选** → close the excerpt → **确认 1 条并继续**.

<details>
<summary>Single-file preview · 只想离线看案例？</summary>

Run `python3 build_preview.py preview.html` (Windows: `py build_preview.py preview.html`), then open `preview.html`. Built-in examples only. Export before reloading.

双击生成的 `preview.html`，不要直接打开 `web/index.html`。单文件只含内置示例，刷新前记得导出。

</details>

<a name="example"></a>
<a name="v07公开论文案例"></a>
<a name="v08复查导出报告"></a>
<a name="v09下一步查什么"></a>

## Often or always? · 一句话怎么复查

The *Lost in the Middle* abstract says **often**. Does that justify **always**? Open **S1** beside the revised claim, then compare the original draft under **为什么修订？ →**. The paper is real. The drafts and review are scripted, not a replication.

1. **[对照原文](docs/USER_GUIDE.md#public-case)。** 在修订结论旁点 **S1**，找到摘要里的 `often`。再点「为什么修订？ →」，对照初稿中的「一定」。高亮只标出引文，措辞是否准确由你判断。
2. **找出证据缺口。** 同样的位置效应也会出现在中文临床问答中吗？「案例覆盖」里的 **Q2** 还没有答案。[下一步对照实验](docs/USER_GUIDE.md#q2-comparison)只是建议，尚未执行。
3. **交给合作者。** 在版本对照末尾点「给同事读 · Markdown ↓」。[复查报告](docs/USER_GUIDE.md#review-export)时，先看当前结论和证据，撤回的初稿放在末尾。下载不会自动发送文件。

*Source · 出处：* Liu et al., [Lost in the Middle](https://aclanthology.org/2024.tacl-1.9/), TACL 2024, abstract, sentence 4. © 2024 Association for Computational Linguistics, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

<a name="设计与边界"></a>
<a name="多模型按角色设置不把密钥放进网页"></a>
<a name="v05检索覆盖"></a>
<a name="v04评审溯源"></a>
<a name="v06恢复评审"></a>

## Your own question · 换成自己的研究问题

Choose **正式 · 检索真实文献**. Select abstracts before synthesis. Use separate local or cloud models for planning, writing, and review, or work with excerpts alone. **A quote match checks wording, not whether the evidence supports the claim.**

| 工作环节 | 你可以核对什么 |
| --- | --- |
| 筛选文献 | 检索题录与摘要，不自动阅读全文。同名但 DOI 不同的论文分开保留。确认勾选后，再看[哪些检索式有对应来源](docs/USER_GUIDE.md#v05检索覆盖)。 |
| 复查结论 | 对照主张和摘要节选，有链接时可打开来源页。沿[修订记录](docs/USER_GUIDE.md#v04评审溯源)查看评审针对的是哪一稿；达到调用上限而未改稿时，仍能看见原因与评审意见。 |
| 分享结果 | 正式报告有修订稿时，可在版本对照末尾下载 Markdown。引文与文献标题保留原始符号，旧稿引文旁也可打开来源页。JSON 保留更完整的记录，可能包括未选来源。 |

**Privacy · 分享前检查**　Live searches send queries to external indexes. Cloud models may receive questions and abstracts and incur charges. Review both exports before sharing. 正式检索会向外部索引发送检索词；云端模型可能接收问题和摘要并产生费用。两种导出都可能包含检索式、旧稿、评审意见和模型记录。

---

[使用边界](docs/USER_GUIDE.md#设计与边界) · [失败恢复](docs/USER_GUIDE.md#v06恢复评审) · [设计说明](docs/DESIGN_NOTES_ZH.md) · [Tests](docs/USER_GUIDE.md#验证) · [Changelog](CHANGELOG.md) · [MIT](LICENSE)
