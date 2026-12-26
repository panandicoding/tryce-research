# Tryce Research guide

[Home](../README.md) · [中文](AUTO_RESEARCH_ZH.md) · [Compute](#compute) · [Troubleshooting](#checks) · [Manual workspace](WORKSPACE_EN.md)

## First run

Install Python 3.12 and Git. Work from the repository root in a virtual environment. For S4 and the full test suite, add a TeX distribution with `pdflatex` and `bibtex` to PATH. The Python requirements include `pypdf`.

| Platform | Create | Activate |
|---|---|---|
| Windows PowerShell | `py -3.12 -m venv .venv` | `.\.venv\Scripts\Activate.ps1` |
| macOS / Linux | `python3.12 -m venv .venv` | `source .venv/bin/activate` |

```sh
python -m pip install -r requirements-agent.txt
python launch.py
```

1. Open [Auto Research](http://127.0.0.1:8765/?new=study#agent). Enter a question, select a research track and venue, identify your main model and choose a reviewer from another model family. Creating a project writes local files.
2. Expand **本机目录与阶段任务** (local directory and stage tasks). Replace `PROJECT_DIR` in the commands below with this directory, keeping the quotes. Click **刷新证据** (refresh evidence) after CLI edits. The Web UI and CLI share a write lock.
3. Click **填写立题契约** (proposal form). Use `status` to find blockers and `advance` to write `CURRENT_TASK.md`. Give an external coding agent only the files and permissions needed at this stage.
4. In a formal study, the researcher or an external agent supplies implementation, data and manuscript. To try continuous literature search, coding, iteration and bilingual drafting, choose **教学沙箱** ([teaching sandbox](SANDBOX_EN.md)). Those runs are labeled `NON_PUBLISHABLE`.

![New study with track, venue, model and reviewer settings](assets/new-study.png)

**CLI only** · Initialize a standalone study in an empty directory. CLI projects do not automatically appear in the Web UI. For both interfaces, create the study in the Web UI first and reuse its directory. Initialize each study once.

```sh
python -m harness_core.cli init studies/cache --track mainstream_app --venue ACL2027
python -m harness_core.cli status studies/cache
python -m harness_core.cli advance studies/cache
```

The new study lacks anchors so `status` exits with 1. Proof-only `pure_theory` proposals stay at S0 for human review. Register a numerical validation plan to proceed to S1.

<a id="stages"></a>

## S0–S6 in practice

### S0 · Define what would count as progress

For a long-context question answering study, fix the comparators, cache size and cost unit before deciding the smallest meaningful gain. The example proposal references [SCOPE](https://aclanthology.org/2025.acl-long.529/), [ClusterAttn](https://aclanthology.org/2025.acl-long.703/) and [Lookahead Q-Cache](https://aclanthology.org/2025.emnlp-main.1732/). It shows a plan awaiting review.

- Register at least three distinct accepted papers from recognized venues in the current or preceding calendar year. Include title, venue, year, DOI or arXiv ID, models, benchmarks and baselines. Keep `anchor_papers` in `S0_topic.json` identical to `literature/anchors.json`.
- For `mainstream_app`, plan at least two modern model families, two real benchmarks and two external baselines from different papers. Match baselines to `baselines_used` or `proposed_method`. Toy models and proxy tasks fail the gate. Audit contributions also require two external repositories with full commit IDs.
- Register the primary metric, direction, minimum gain, maximum cost ratio and 3–12 pilot rounds. Enter three plain-language statements of 20–600 characters each and three possible rejection reasons with remedies. See the [proposal template](../templates/project_skeleton/S0_topic.json).
- Verify the original papers and comparability. Click **人工签字** (human approval) or run `approve` in an interactive terminal. Write your own rationale and type the challenge yourself. An agent cannot sign. Editing a signed artifact invalidates the approval.

```sh
python -m harness_core.cli approve "PROJECT_DIR" --stage S0 --note "Checked sources, baselines and registered thresholds"
python -m harness_core.cli transition "PROJECT_DIR"
```

### S1 · Reproduce and lock the evaluation

Register distinct development and holdout IDs, file hashes, independent cluster units and ablations in `eval_harness/config.json`. Supply `runner.py` and disjoint data. Use `inspect-eval` to inspect the fingerprint. Run each external baseline using [the compute instructions](#compute) or import measured local [receipts](../harness_core/gates.py) in the `runs` array of `results/verified/s1_baselines.json`.

Check models, benchmarks, sample sizes, hardware and precision before locking the evaluator.

```sh
python -m harness_core.cli inspect-eval "PROJECT_DIR"
python -m harness_core.cli lock-eval "PROJECT_DIR"
python -m harness_core.cli transition "PROJECT_DIR"
```

### S2 · Iterate on development data

Edit only `method/`. The `run-trial` command records the pilot automatically. For manual import, put the receipt in `results/verified/run_receipt.json` and run `submit` once. Avoid duplicate submissions.

Check `experiments.tsv` for gain over the strongest baseline, cost and method hash. An improvement over the incumbent within budget earns `KEEP` and a local Git snapshot. A `DISCARD` restores the earlier method. A kept candidate can still fall below the registered threshold. `IN_PROGRESS` allows another trial. If the budget runs out first, the study writes `kill_report.json` and ends in the irreversible `KILLED_ARCHIVED` state.

After G2 passes, check the receipt and winning implementation, then sign and freeze the method.

```sh
python -m harness_core.cli approve "PROJECT_DIR" --stage S2 --note "Verified gain, cost and the selected method"
python -m harness_core.cli transition "PROJECT_DIR"
```

### S3 · Complete the paired holdout

Set `target` in `trial.json` for each model, benchmark and method. Finish the `full` development matrix with the winner and every baseline, then `ablation`, then `heldout`. The default `judge_scope=winner` selects the winner's model and benchmark. Register `full` in advance for the whole matrix. Evaluate the winner and each external baseline exactly once per holdout cell. The first authorized holdout request freezes the development matrix.

Only after all three `s3_*.json` files are complete, run `python -m harness_core.cli submit "PROJECT_DIR"`. Submission binds the holdout evidence even if the gate fails. You cannot replace a failed result with another attempt on the same holdout.

### S4 · Build and audit the paper

The `literature` command is available from S0 to S4. Search terms go to the selected external catalogs. Repeat `--query` to combine searches and add `--append` to merge prior records. A failed source produces a warning. The search deduplicates titles, DOIs and arXiv IDs and requires 35 valid records to write the result. Read each original paper to verify the claims.

```sh
python -m harness_core.cli literature "PROJECT_DIR" --query "KV cache compression" --query "long context retrieval" --limit 50
python -m harness_core.cli init-paper "PROJECT_DIR"
python -m harness_core.cli render-tables "PROJECT_DIR"
```

Edit `paper/main.tex`, add your figures and replace placeholders. Tables and numeric macros come from verified results. Cite at least 35 works, with at least 40% from recognized venues in the current or previous two calendar years. The audit checks anonymity, compilation, unresolved references, Figure 1 and Table 1 in the first three pages, and main-text and appendix limits. The 21 venue profiles use four working templates. Check the current venue's submission rules before sending.

```sh
python -m harness_core.cli audit-paper "PROJECT_DIR"
python -m harness_core.cli transition "PROJECT_DIR"
```

### S5 · Request an independent review

The Web UI creates `reviews/providers.json`. For CLI studies, follow [model setup](#model). Run `python -m harness_core.cli redteam "PROJECT_DIR"` first. Inspect `reviews/preview.json` for the manuscript, references, proposal and five verified result sets. Only after reviewing the outgoing materials, add `--dispatch` and confirm interactively. Dispatch may incur charges. A failed call can consume a round.

The reviewer must belong to a different family. Numeric scores are forbidden. There are at most two rounds. After a first-round `BLOCK`, click **填写逐条答复** (respond to each defect) or write `reviews/response_r1.md`. Use one numbered line per defect in order, starting with `[1] `, followed by at least ten characters. Revise the manuscript, repeat `audit-paper`, preview again and confirm the second dispatch. A second block requires human intervention. Sign only after a pass.

```sh
python -m harness_core.cli approve "PROJECT_DIR" --stage S5 --note "Checked final draft, review and anonymity"
python -m harness_core.cli transition "PROJECT_DIR"
```

### S6 · Inspect the bundle

Open `exports/<project>_submission.zip` in the study directory. Check the anonymous PDF, LaTeX sources, reviewable code, five public measurement sets and `manifest.json`. Raw observations, private split identifiers, internal run IDs and approvals stay local. Inspect filenames and images yourself before submitting to the venue.

<a id="compute"></a>

## Compute and consent

Prepare `eval_harness/dev.jsonl` and `eval_harness/heldout.jsonl` with their actual SHA-256 hashes. Give every row a unique `id` and an independent `cluster_id`. Plan at least five independent clusters. GPU evaluators implement `evaluate(row, context)` and return prediction, score, usage, truncation and actual precision. See the [input and trial examples](../templates/project_skeleton/README.md).

| Backend | Configuration |
|---|---|
| `kaggle_t4x2` | Authenticate the Kaggle CLI. Set `owner`, model and precision. T4 excludes BF16. A 7–9B model on T4 requires two cards and FP16. Network access is off by default. Pin remote weights to exact revisions. |
| `colab_pro` | Provide a working `colab.cmd` one directory above the repository. Set `gpu` or choose `colab_l4`, `colab_a100` or `colab_t4`. Verify session release and balance after each run. |
| `kaggle_benchmarks_proxy` | Choose an available Kaggle model with `dtype=api`. Set positive `estimated_usd`, `max_usd` and `max_request_usd`. The cap is USD 10 per trial. The per-item bound times sample count must fit the cap. Use `concurrency` from 1–4 and `batch_size` for items per task. |
| Self-managed | Run in a controlled environment and import measured receipts. See [WASI, CUDA Docker and SSH](SANDBOX_EN.md#gpu) for the teaching sandbox. |

Update `trial.json` in the study root before each trial. Replace all illustrative values with the registered ones. Give each new run a unique ID. For example, a Kaggle development run might use this structure.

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

For Proxy tasks use `mode=choice` for multiple choice or `mode=open_ended` for free text. Use `scorer=runner` for a custom `score(row, answer, context)` in the frozen `eval_harness/runner.py` under WASI. Budget for all turns per item.

The following command requests permission for a real upload and computation. Check code, data rights, destination, cost and remaining quota first.

```sh
python -m harness_core.cli run-trial "PROJECT_DIR" --backend kaggle_t4x2 --preflight-n 8 --note "Reviewed upload and budget for this trial"
```

Estimates above 1,200 seconds or USD 1, or a Proxy cap above USD 1, trigger a preflight with 5–10 real samples, default 8. Preflight consumes quota. After an interruption inspect remote job IDs and `results/_pending/` before retrying. Stopping the local process may leave a remote task running.

<a id="model"></a>

## Model setup

Use [models.example.json](../models.example.json) to create `local-models.json` in the repository root, or set `ATLAS_MODELS`. Use `key_env` to reference environment variables and restart the server. Set the reviewer provider to `atlas:PROFILE_ID` to reuse a configured compatible endpoint or Ollama. The model ID must match the profile. Native routes use `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` or `GEMINI_API_KEY`. Substitute your actual providers and model IDs in `reviews/providers.json`.

```json
{
  "main_provider": "codex",
  "main_model": "codex",
  "redteam_provider": "google",
  "redteam_model": "gemini-3-pro"
}
```

<a id="checks"></a>

## Troubleshooting

- **Blocked gate** · Use `status` to locate the first blocker. Exit codes are 0 for success, 1 for a blocked or archived study and 2 for invalid arguments. `advance` writes the current task. `transition` requests the next stage.
- **Unhealthy trial** · Inspect preflight, parse failures and truncation (each at most 5%), convergence warnings (zero), sample independence, costs and the 95% cluster interval. Smoke tests cannot supply formal evidence.
- **HTTP 409** · Save unsent edits separately, refresh evidence and review the current version. Signatures, dispatch, archive and evaluator reset require the local same-origin Web UI when using the browser.
- **Faulty evaluator** · After confirming the fault, run `unlock-eval "PROJECT_DIR" --reason "specific issue"`. This returns to S1 and invalidates earlier results and S2 approval. Replace any used holdout. Never edit state files manually.
- **Storage** · Back up the database and the adjacent `.agent-work/` together. Keep credentials, local configuration, private data and study folders out of Git. Stop the old server before restarting after an update.
