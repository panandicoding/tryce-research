# Auto Research guide

[Home](../README.md) · [中文指南](AUTO_RESEARCH_ZH.md) · [Manual workspace](WORKSPACE_EN.md) · [Compute examples](../compute.example.json)

## Start from a direction

1. Complete the one-time setup below. Run `python launch.py` and keep the terminal open.
2. Open [Auto Research](http://127.0.0.1:8765/#agent). If a job is open, click **新建任务**. Enter a direction such as “How does the proportion of outliers affect estimation error in small-sample regression?” Each job creates a separate project.
3. Review **研究模型** (model) and **计算节点** (compute). The default is the local CPU. Clicking **启动自主研究** authorizes a sequence of model requests. Remote GPU targets require a separate acknowledgement of data transfer and resource use.
4. Inspect the sources, hypothesis, protocol, code, scores and log. The job runs continuously by default. Use **打开论文** to edit the paper, **审稿与交付** to review it or **导出** to export.

To try the workflow without a model or runtime, launch with Python 3.10+ and choose **轻量模式 · 文献检索基准**. Enter `long context retrieval`. This built-in benchmark ranks abstracts given partial titles. It compares term frequencies, inverse document frequency weighting and phrase lengths using mean reciprocal rank over three random samples. It needs at least four abstracts and a network connection. Its report uses templates and only addresses retrieval within that set.

<a name="model"></a>

## One-time setup for the full agent

Use Python 3.11 or later. Run these commands in the project directory using the same interpreter. Substitute `py -3` on Windows or `python3` on macOS and Linux as appropriate.

```sh
python -m pip install --target .tryce-runtime -r requirements-agent.txt
python launch.py
```

The first command installs [wasi-python](https://pypi.org/project/wasi-python/) and Wasmtime for local CPU execution. Each experiment gets a fresh WebAssembly guest with the standard library, bundled packages such as NumPy, a 1 GiB memory limit and no project directory mount. GPU-only users can skip the CPU installation. The research model and experiment computer are independent.

- **Codex CLI.** Check `codex login status` in the same terminal. A visible option means the CLI was found. The app uses [non-interactive Codex](https://developers.openai.com/codex/noninteractive/) in a temporary directory with read-only sandboxing and subagents, shell, apps, plugins and web search disabled. Update the CLI if it rejects the flags, or configure another provider.
- **Local model or API.** Copy [models.example.json](../models.example.json) to `local-models.json`. Follow the [model instructions](WORKSPACE_EN.md#models), remove unused profiles and replace placeholders. Choose a model that can write Python, structured JSON and bilingual text. Keep credentials in environment variables. The launcher reads this file. When running `atlas.py` directly, set `ATLAS_MODELS`. Stop and restart the server after changes.
- **Scope.** The agent allows up to 40 model requests per task, including planning, ideation, design, code generation, drafting and revision. Providers may charge for usage. Crossref, arXiv and optionally OpenAlex receive search terms. Model inputs include the topic, instructions, abstract excerpts, protocol, column names, code, metrics, some error information, glossary and relevant text. Keep secrets and restricted materials out of these fields.

## Inputs and iteration

Expand **实验预算、数据和人工检查点** for budgets, data and checkpoints. The default paper limit is 12, adjustable from 4 to 16. The full agent can propose two queries. The workspace merges duplicates and stores metadata and abstract excerpts. By default, only papers with abstracts enter the study. Check each claim against the original paper.

- Upload a UTF-8 CSV with 2–80 distinct column names, complete cells, at most 5,000 rows and 200,000 characters. Serialized rows must fit in 1.5 million JSON characters. The model receives column names. Experiment code reads the rows. CSV error text is reduced to an exception category. Names, scores and outputs can still disclose information. Remove sensitive data first. Mark synthetic uploads with **上传的是模拟数据**.
- Without a CSV the agent can study the retrieved texts or design a simulation reproducible from seeds. Simulations are labeled in the results and draft. Experiment programs cannot download arbitrary datasets. Studies requiring particular weights, observations or equipment need suitable inputs or a [manual workflow](WORKSPACE_EN.md#runner).
- Choose 2–6 rounds including baseline, default 3. Each attempt gets 30–1,800 seconds, default 120. Model calls, queueing and retrieval take additional time. Each round evaluates seeds 17, 29 and 53. The log retains scores, mean, sample standard deviation and decisions. A strict improvement in the chosen direction replaces the incumbent. Up to two automatic repairs are allowed after a program error. Failed attempts may consume resources.
- The baseline defines two top-level functions. `evaluate(seed, data, device)` prepares and splits data, calls `predict` and returns one numeric score. `predict` implements the method being compared. Keep imports and helpers inside the functions. Once baseline succeeds, the evaluator is fixed and only `predict` can change. Review code for leakage, objective direction, randomization, budgets and independence of test data. Validate the chosen method on fresh data.

## Intervene at any stage

| Intent | Controls |
| --- | --- |
| Review before continuing | Set checkpoints after literature search, hypothesis, protocol, code, iteration or drafting. Code and iteration can pause every round. |
| Pause a live job | Select **暂停并调整**, then **介入调整** when paused. Saving changes leaves the job paused. Use **只走一步** for one step or **继续运行** to resume. Drafting and polishing advance one section at a time. |
| Change inputs | Revise the query after search. Select abstracts or change compute before baseline. Switching compute can trigger redesign and is blocked while a remote result is pending. |
| Edit methods | Change the method and criterion before baseline. Give instructions, edit the next program or request regeneration. Previous trials stay in the record. |
| Take over writing | Pause, edit in **论文写作** and save. Existing sections and manual edits are preserved. Revisions that alter numbers or citations leave the original intact. |
| End experiments early | With a completed round, pause during experimentation and choose the option to plot and write from existing results. **停止** permanently ends scheduling and retains saved work. |
| Recover | Closing the page leaves the server running. A restart pauses interrupted tasks. In **任务记录**, check pending requests before resuming. An interrupted request may already have incurred charges. |

Pausing can take time while a request finishes. Check remote jobs on the corresponding service as well.

<a name="gpu"></a>

## Local and remote GPUs

Copy [compute.example.json](../compute.example.json) to `local-compute.json` and keep only the targets you intend to use. Give each target a unique `id`. The app supplies `cpu`. Restart after changes. The selector checks for the client executable. Verify the actual environment separately.

**Local CUDA and SSH CUDA.** The execution host needs Docker, an NVIDIA container runtime and a preinstalled image with `timeout`, `python` and CUDA-enabled PyTorch usable as UID 65534. Set `image` to your local tag. Run this smoke check on the execution host, replacing the example tag as needed.

```sh
docker run --rm --pull=never --network=none --gpus=all --user=65534:65534 --entrypoint timeout tryce-torch:local 60 python -I -c "import torch; print(torch.cuda.get_device_name(0))"
```

For SSH, set `host` to an existing SSH alias, e.g. `my-gpu`. Verify its host key and confirm `ssh -oBatchMode=yes -oStrictHostKeyChecking=yes my-gpu docker version` succeeds. Configure identity, user and port in SSH. The remote account must be able to run containers. Tryce streams the program and inputs over standard input. The container gets a read-only root, no host mounts, no network, two CPUs and 4 GiB of host memory. CUDA code must allocate GPU tensors. There is no dedicated VRAM limit. Prefer a dedicated worker. Check for remaining containers if connectivity fails during cleanup.

**Kaggle T4.** Set `kind` to `kaggle` and `owner` to your username. Use an authenticated CLI supporting `kaggle quota --format json` and [Kernels](https://github.com/Kaggle/kaggle-cli/blob/main/skills/references/kernels.md). Each new submission checks available GPU time and creates a private script with internet disabled. Code and data remain in that account until you remove them. Tryce retrieves `tryce-result.json`. After an interruption it checks the recorded job ID. An uncertain submission is never automatically resubmitted. A reported remote failure pauses the job for review. A local stop cannot withdraw an existing cloud job.

## Export and verification

Select **导出** for Word, Markdown, print views or a complete ZIP. The archive includes `agent/record.json` for the job log, `agent/data.json` for inputs and `agent/R1.py` etc. for programs with embedded inputs. Inspect generated code before running it in isolation. Check raw data, history and notes before sharing a ZIP. Back up `atlas.sqlite3` before upgrading.

Run `python -m unittest discover -s tests -q`. With the optional CPU runtime installed, the suite executes a real NumPy experiment. Model replies and remote transports are fixtures. The tests consume no GPU quota.
