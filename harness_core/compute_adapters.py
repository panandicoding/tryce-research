"""Approved CLI-only compute. Project Python runs remotely, never in this process."""
import base64
import math
from pathlib import Path
import re
import sys
import tempfile
import threading
from uuid import uuid4
import zlib

import agent_compute as compute
from . import (canonical, closed, digest, file, load, parse_json, read, require,
               write, writer)
from . import gates, ledger, model_proxy, state_machine as sm
from .eval_lock import manifest, inspect_eval, split_id, verify_eval_lock
from .schemas import STAGES, fields, items, model_info, names, norm, number, text, token

KAGGLE = "kaggle_t4x2"
COLAB = "colab_pro"
PROXY = "kaggle_benchmarks_proxy"
BACKENDS = (KAGGLE, COLAB, PROXY, "colab_l4", "colab_a100", "colab_t4")
COLAB_CLI = str(Path(__file__).resolve().parents[2]/"colab.cmd")
WORKER = Path(__file__).with_name("remote_worker.py")
MAX_RESULT = 32*1024**2


def needs_preflight(seconds, usd):
    return (number(seconds, "estimated_seconds", lo=0) > 1200 or
            number(usd, "estimated_usd", lo=0) > 1)


def _job(root, backend, topic, lock, stage, preflight_n):
    require(backend in BACKENDS, "unsupported backend")
    j = load(root, "trial.json")
    fields(j, "run_id method_name git_commit model_id benchmark dtype estimated_seconds estimated_usd "
           "timeout_seconds", "trial", "owner gpu dataset_sources enable_internet hf_sources batch_size "
           "max_usd max_request_usd concurrency max_peak_vram_gb max_seconds_per_item mode scorer target")
    token(j["run_id"], "run_id")
    text(j["method_name"], "method")
    require(re.fullmatch("[0-9a-f]{7,40}", j["git_commit"]), "invalid git commit")
    require(j["model_id"] in topic["planned_models"] and j["benchmark"] in topic["planned_benchmarks"],
            "undeclared model or benchmark")
    if stage == STAGES[3]:
        require(j.get("target") in ("full", "ablation", "heldout"), "S3 requires target")
    else:
        require("target" not in j, "S3 target not permitted at this stage")
    methods = {b["name"] for b in topic["external_baselines"]}
    if stage == STAGES[1]:
        require(j["method_name"] in methods, "unknown comparator")
    elif stage == STAGES[2]:
        require(norm(j["method_name"]) not in {norm(m) for m in methods}, "pilot impersonates comparator")
    number(j["timeout_seconds"], "timeout", integer=True, lo=1, hi=43200)
    number(j["estimated_seconds"], "estimate", lo=.001, hi=j["timeout_seconds"])
    number(j["estimated_usd"], "estimated_usd", lo=0)
    number(preflight_n, "preflight_n", integer=True, lo=5, hi=10)
    family, size = model_info(j["model_id"])
    require(topic["track"] == "mainstream_app", "cloud runners require a declared application model")
    if backend.startswith("colab_") and backend != COLAB:
        requested = backend.split("_")[1].upper()
        require(j.get("gpu", requested) == requested, "conflicting Colab device")
        j["gpu"], backend = requested, COLAB
    if backend == KAGGLE:
        require(re.fullmatch(r"[a-zA-Z0-9_]{2,50}", j["owner"]), "invalid Kaggle owner")
        require(j.get("gpu", "T4") == "T4", "Kaggle requires T4")
        j["gpu"] = "T4"
    elif backend == COLAB:
        require(j.get("gpu") in ("T4", "L4", "A100"), "unsupported Colab device")
    else:
        require(j["dtype"] == "api" and "gpu" not in j, "proxy expects api dtype")
        j["gpu"] = "Model Proxy"
    if backend != PROXY:
        require(j["dtype"] in ("float16", "float32", "bfloat16"), "unsupported precision")
        if j["gpu"] == "T4":
            require(j["dtype"] != "bfloat16", "T4 does not support BF16")
            if size is not None and 7 <= size <= 9:
                require(backend == KAGGLE and j["dtype"] == "float16", "7–9B requires dual T4 FP16")
    datasets = j.get("dataset_sources", [])
    sources = j.get("hf_sources", [])
    require(type(datasets) is list and (not datasets or backend == KAGGLE)
            and all(re.fullmatch(r"[\w-]+/[\w.-]+", v) and ".." not in v for v in datasets),
            "invalid Kaggle dataset source")
    require(type(sources) is list and j.get("enable_internet", False) is bool(sources)
            and (not sources or backend != PROXY), "internet requires pinned HF downloads")
    for x in sources:
        fields(x, "repo_id revision repo_type", "HF source", "")
        require(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", x["repo_id"]) and ".." not in x["repo_id"]
                and x["repo_type"] in ("model", "dataset") and re.fullmatch("[a-f0-9]{40}", x["revision"]),
                "HF downloads require immutable revisions")
    held = j.get("target") == "heldout"
    split = lock["heldout_test_split" if held else "dev_split"]
    j.update(backend=backend, stage=stage, model_family=family, split=split_id(split),
             eval_lock_sha256=lock["sha256"], method_sha256=ledger.method_digest(root))
    raw = read(root, "eval_harness/heldout.jsonl" if held else "eval_harness/dev.jsonl")
    if isinstance(split, dict):
        require(digest(raw) == split["sha256"], "development data or Judge data differs from registered split")
    if held:
        require(digest(raw) != digest(read(root, "eval_harness/dev.jsonl")), "Judge duplicates development data")
    samples = [parse_json(line) for line in raw.splitlines()]
    if any("benchmark" in sample for sample in samples):
        samples = [sample for sample in samples if sample["benchmark"] == j["benchmark"]]
    items(samples, "samples", 5)
    names([token(s["id"], "sample id") for s in samples], "sample ids")
    require(len({token(s["cluster_id"], "cluster") for s in samples}) >= 5, "need five independent clusters")
    threshold = needs_preflight(j["estimated_seconds"], j["estimated_usd"])
    if backend == PROXY:
        j.setdefault("mode", "choice")
        j.setdefault("scorer", "default")
        j["metric"] = topic["kill_criteria"]["primary_metric"]
        threshold |= number(j["max_usd"], "proxy task cap", lo=0) > 1
    j["preflight_n"] = min(len(samples), preflight_n) if threshold else 0
    j["batch_size"] = number(j.get("batch_size", 1 if backend == PROXY else len(samples)), "batch_size", integer=True, lo=1)
    for key in ("max_peak_vram_gb", "max_seconds_per_item"):
        if key in j:
            require(number(j[key], key) > 0, "invalid preflight ceiling")
    worker = WORKER if backend != PROXY else Path(model_proxy.__file__)
    j["fingerprint"] = digest(canonical(j)+worker.read_bytes())
    return j, samples


def _bundle(root, job):
    files = {}
    for source, entries in (("method", manifest(root, "method")),
                            ("eval_harness", verify_files(root, job))):
        for entry in entries:
            name = source+"/"+entry["path"]
            if source == "eval_harness" and not (name == "eval_harness/runner.py" or
                                                 name.startswith("eval_harness/lib/") and name.endswith(".py")):
                continue
            raw = read(root, name)
            require(digest(raw) == entry["sha256"], "source changed while packaging")
            _public(raw)
            files[name] = base64.b64encode(raw).decode()
    require("eval_harness/runner.py" in files, "missing eval_harness/runner.py")
    require(ledger.method_digest(root) == job["method_sha256"], "method drift")
    return files


def verify_files(root, job):
    lock = verify_eval_lock(root) if job["stage"] in STAGES[2:4] else inspect_eval(root)
    require(lock["sha256"] == job["eval_lock_sha256"], "evaluator drift")
    return lock["files"]


def _public(data):
    require(not re.search(rb"(?i)(?:sk-|gh[pousr]_|github_pat_|hf_)[\w-]{16,}|-----BEGIN .*PRIVATE KEY"
                          rb"|bearer\s+\S{12,}|(?:api[_-]?key|token|password|secret)[\"']?\s*[:=]\s*[\"']"
                          rb"[^\"'\s]{12,}[\"']", data), "possible credential in upload")


def gpu_source(job, files, samples):
    context = {k:job[k] for k in ("run_id", "stage", "method_name", "model_id", "dtype", "benchmark", "split")}
    context["device_map"] = "auto"
    spec = dict(context=context, samples=samples, files=files, count=2 if job["backend"] == KAGGLE else 1,
                fingerprint=job["fingerprint"], gpu=job["gpu"], backend=job["backend"],
                hf_sources=job.get("hf_sources", []))
    blob = base64.b64encode(zlib.compress(canonical(spec))).decode()
    return WORKER.read_text(encoding="utf8") + "\nrun("+repr(blob)+")\n"


def _kaggle(job, source, cache, event, seconds):
    meta = {"internet": job.get("enable_internet", False), "datasets": job.get("dataset_sources", [])}
    require(len(source.encode()) < 5_000_000, "Kaggle script too large; mount a dataset or reduce batch_size")
    def checkpoint(remote):
        write(cache, "remote.json", remote)
    remote = load(cache, "remote.json") if file(cache, "remote.json").exists() else None
    if remote and remote["state"] == "submitting":
        require(remote["hash"] == digest(source.encode()) and remote["id"].startswith(job["owner"]+"/"),
                "uncertain submission does not match source")
        status, msg = compute.command(["kaggle", "kernels", "status", remote["id"]], event, 45)
        if status:
            require(msg == "HTTP 404", "uncertain submission, cannot retry")
            compute.verify_missing(remote["id"], event)
            remote = None
    raw = compute.kaggle({"owner": job["owner"]}, source, event, seconds, remote, checkpoint, package=meta)
    return parse_json(raw)


def _colab_command(args, event, timeout=90):
    code, out = compute.command([COLAB_CLI, *args], event, timeout)
    require(code == 0, "Colab "+args[0]+" failed")
    return out


def _balance(event):
    usage = _colab_command(["usage"], event)
    match = re.search(r"Current balance:\s*(\d+(?:\.\d+)?) compute units", usage)
    require(match, "invalid Colab usage")
    return number(float(match[1]), "Colab units", lo=0)


def _colab(job, source, cache, event, seconds):
    require(not file(cache, "active.json").exists(), "unresolved Colab session: verify release before retry")
    before = _balance(event)
    require(before > 0, "no Colab compute units")
    name = "tryce-"+uuid4().hex[:16]
    args = ["-s", name]
    with tempfile.TemporaryDirectory(prefix="tryce-colab-") as td:
        # Use only fixed filenames and validated identifiers with the Windows wrapper.
        path = Path(td)
        (path/"trial.py").write_text(source, encoding="utf8")
        require(not re.search(r"[&|<>^%!\r\n]", td), "unsupported wrapper path")
        created = False
        write(cache, "active.json", {"session": name, "before": before})
        try:
            _colab_command(["new", *args, "--gpu", job["gpu"]], event, 240)
            created = True
            _colab_command(["upload", *args, str(path/"trial.py"), "trial.py"], event)
            code, _ = compute.command([COLAB_CLI, "exec", *args, "--timeout", "0"], event, seconds,
                                      stdin=b'import runpy\nrunpy.run_path("/content/trial.py")\n')
            require(code == 0, "Colab execution failed")
            result = path/"tryce-result.json"
            _colab_command(["download", *args, "tryce-result.json", str(result)], event)
            require(result.is_file() and result.stat().st_size <= MAX_RESULT, "invalid Colab result")
            payload = load(path, result.name)
            write(cache, "downloaded.json", payload)
        finally:
            marker = file(cache, "active.json")
            if not created:
                marker.unlink(missing_ok=True)
            else:
                original = sys.exc_info()[1]
                cleanup = threading.Event()
                try:
                    _colab_command(["stop", *args], cleanup, 120)
                    marker.unlink(missing_ok=True)
                    after = _balance(cleanup)
                    usage = {"before": before, "after": after, "delta": round(before-after, 6), "session": name}
                    write(cache, name+"-usage.json", usage)
                    require(after <= before, "Colab balance increased; verify accounting")
                except Exception as cleanup_error:
                    # Preserve both the original failure and cleanup diagnostics without command output.
                    if original is not None:
                        raise original from cleanup_error
                    raise
    payload["compute_units"] = usage["delta"]
    return payload


def _checked_batch(job, result, samples, *, preflight=False):
    fields(result, "fingerprint dtype device_names peak_vram_gb wall_seconds convergence_warnings rows complete",
           "worker result", "compute_units")
    require(result["complete"] is True and result["fingerprint"] == job["fingerprint"], "wrong or partial result")
    require(result["dtype"] == job["dtype"], "precision mismatch")
    devices = result["device_names"]
    count = 2 if job["backend"] == KAGGLE else 1
    require(type(devices) is list and len(devices) == count and
            all(re.search(r"\b"+re.escape(job["gpu"])+r"\b", d, re.I) for d in devices),
            "unexpected GPU allocation")
    number(result["convergence_warnings"], "convergence warnings", integer=True, lo=0, hi=0)
    seconds = number(result["wall_seconds"], "batch duration", lo=0)
    require(0 < seconds <= job["timeout_seconds"], "batch timeout")
    peak = number(result["peak_vram_gb"], "peak VRAM", lo=0)
    capacities = {"T4": 16, "L4": 24, "A100": 80, "Model Proxy": 0}
    require(peak <= min(capacities[job["gpu"]], job.get("max_peak_vram_gb", 100))
            and (job["backend"] == PROXY or peak > 0), "peak memory unavailable or excessive")
    if job["backend"] == COLAB:
        number(result["compute_units"], "compute units", lo=0)
    rows = items(result["rows"], "batch outputs")
    require([r["id"] for r in rows] == [s["id"] for s in samples], "sample alignment failure")
    for r in rows:
        fields(r, "id prediction score tokens truncated latency_ms", "worker output", "nanodollars answer history wave elapsed")
        number(r["tokens"], "token count", integer=True, lo=0)
        number(r["latency_ms"], "latency", lo=0)
        require(type(r["truncated"]) is bool, "missing truncation observation")
        if r["prediction"] is None:
            require(r["score"] is None, "failed parse must not receive a score")
        else:
            require(isinstance(r["prediction"], str) and r["prediction"].strip(), "invalid prediction")
            number(r["score"], "per-example primary metric")
    if preflight:
        require(5 <= len(rows) <= 10, "preflight requires 5 to 10 real observations")
        require(sum(r["prediction"] is None for r in rows)*20 <= len(rows) and
                sum(r["truncated"] for r in rows)*20 <= len(rows), "preflight parse/truncation failure")
        elapsed = seconds if job["backend"] == PROXY else sum(r["latency_ms"] for r in rows)/1000
        require(0 < elapsed/len(rows) <= job.get("max_seconds_per_item", job["timeout_seconds"]/job["total"])
                and elapsed/len(rows)*job["total"] <= job["timeout_seconds"], "preflight time budget exceeded")
    return True


def _gpu_batches(root, job, samples, cache, event, preflight):
    files = _bundle(root, job)
    offset = 0
    parts = []
    elapsed = 0
    while offset < len(samples):
        verify_files(root, job)
        require(job["method_sha256"] == ledger.method_digest(root), "method changed before batch")
        first = offset == 0 and job["preflight_n"] > 0
        size = job["preflight_n"] if first else job["batch_size"]
        subset = samples[offset:offset+size]
        folder = file(cache, f"batch-{offset}")
        folder.mkdir(exist_ok=True)
        source = gpu_source(job, files, subset)
        if file(folder, "result.json").exists():
            saved = load(folder, "result.json")
            result = saved["result"]
            require(saved["checksum"] == digest(source.encode()+canonical(result)), "invalid batch checkpoint")
        else:
            seconds = math.floor(job["timeout_seconds"]-elapsed)
            require(seconds > 0, "task time budget exhausted")
            if first:
                seconds = min(1200, seconds)
            backend = _kaggle if job["backend"] == KAGGLE else _colab
            result = backend(job, source, folder, event, seconds)
            write(folder, "result.json", {"result": result, "checksum": digest(source.encode()+canonical(result))})
        _checked_batch(job, result, subset)
        if first:
            preflight(result)
        elapsed += result["wall_seconds"]
        require(elapsed <= job["timeout_seconds"], "cumulative runtime exceeded")
        parts.append(result)
        offset += len(subset)
    return {**parts[0], "wall_seconds": elapsed, "peak_vram_gb": max(r["peak_vram_gb"] for r in parts),
            "rows": [row for r in parts for row in r["rows"]],
            "compute_units": sum(r.get("compute_units", 0) for r in parts)}


def _hardware(job, peak, elapsed):
    dual = job["backend"] == KAGGLE
    return dict(backend=job["backend"], device_name="Tesla T4 x2" if dual else job["gpu"],
                device_count=2 if dual else 1, peak_vram_gb=peak, wall_seconds=elapsed,
                device_map="auto" if job["backend"] != PROXY else "api")


def _confidence(rows, samples, unit):
    # Cluster sandwich SE for the example-weighted mean, with a finite-cluster correction.
    groups = {}
    scores = []
    for r, s in zip(rows, samples, strict=True):
        if r["prediction"] is not None:
            groups.setdefault(s["cluster_id"], []).append(r["score"])
            scores.append(r["score"])
    k, n = len(groups), len(scores)
    require(k >= 5, "insufficient independent clusters")
    mean = math.fsum(scores)/n
    sums = [math.fsum(group)-mean*len(group) for group in groups.values()]
    se = math.sqrt(math.fsum(v*v for v in sums)*k/(k-1))/n
    return n, mean, dict(unit=unit, n_clusters=k, lo=mean-1.959964*se, hi=mean+1.959964*se)


@closed
def build_receipt(job, samples, payload, topic, lock, unit):
    _checked_batch(job, payload, samples)
    rows = payload["rows"]
    total, elapsed = len(rows), payload["wall_seconds"]
    raw = b"".join(canonical(r)+b"\n" for r in rows)
    n, mean, interval = _confidence(rows, samples, unit)
    method = {k:job[k] for k in ("run_id", "stage", "method_name", "git_commit", "method_sha256", "benchmark",
                                 "split", "model_id", "model_family", "dtype", "eval_lock_sha256")}
    cost = dict(total_tokens=sum(r["tokens"] for r in rows),
                avg_latency_ms=math.fsum(r["latency_ms"] for r in rows)/total)
    if job["backend"] == PROXY:
        cost["usd"] = sum(r["nanodollars"] for r in rows)/model_proxy.NANO
        require(0 < cost["usd"] <= job["max_usd"], "invalid billed amount")
        dist = {}
        for r in rows:
            if r["prediction"] is not None:
                dist[r["prediction"]] = dist.get(r["prediction"], 0)+1
        if job["mode"] == "choice":
            method["class_distribution"] = dist
    else:
        cost["gpu_sec"] = elapsed*(2 if job["backend"] == KAGGLE else 1)
        if job["backend"] == COLAB:
            cost["compute_units"] = payload["compute_units"]
    metric = topic["kill_criteria"]["primary_metric"]
    receipt = dict(**method, hardware=_hardware(job, payload["peak_vram_gb"], elapsed), n_total=total,
                   n_effective=n, parse_fails=total-n, truncations=sum(r["truncated"] for r in rows),
                   convergence_warnings=payload["convergence_warnings"], cluster_ci95=interval,
                   metrics={"primary": mean, metric: mean}, cost=cost, is_smoke=False,
                   preflight_passed=True, raw_predictions_sha256=digest(raw))
    gates.check_sanity(receipt, topic, lock)
    return receipt, raw


def _authorize(job, note):
    require(sys.stdin.isatty() and sys.stdout.isatty(), "an interactive operator must approve remote compute")
    phrase = f"RUN {job['backend']} {job['fingerprint'][:12]}"
    print(f"Cloud upload: {job['run_id']}, {job['model_id']}, {job['benchmark']}, "
          f"{job.get('target', 'dev')}, {job['method_name']}, "
          f"n={job['total']}, preflight={job['preflight_n']}, device={job['gpu']}, "
          f"timeout={job['timeout_seconds']}s, estimate USD={job['estimated_usd']}, "
          f"USD cap={job.get('max_usd','n/a')}, HF sources={len(job.get('hf_sources', []))}. {note}")
    require(input(f"To authorize this cloud job type {phrase}: ") == phrase, "cloud execution declined")


def _execute(root, job, samples, topic, lock, unit, note, event, on_authorized=None):
    for sample in samples:
        _public(canonical(sample))
    template = scorer = None
    if job["backend"] == PROXY:
        require(topic["kill_criteria"]["cost_budget_metric"] != "gpu_sec", "no GPU time for Model Proxy")
        if file(root, "method/prompts.json").is_file():
            template = load(root, "method/prompts.json")[job["method_name"]]
        else:
            template = read(root, "method/prompt.txt").decode("utf8")
        _public(template.encode())
        model_proxy.validate(job, samples, template)
        if job["scorer"] == "runner":
            scorer = read(root, "eval_harness/runner.py").decode("utf8")
            require(any(d["path"] == "runner.py" and d["sha256"] == digest(scorer.encode())
                        for d in lock["files"]), "unlocked scorer")
        else:
            require(job["metric"] in ("accuracy", "exact_match", "em", "f1"), "custom metric needs runner")
    else:
        _bundle(root, job)
        require(topic["kill_criteria"]["cost_budget_metric"] != "usd", "GPU receipts require measured cost units")
    cache = file(root, "results/_pending/"+digest(norm(job["run_id"]).encode()))
    cache.mkdir(parents=True, exist_ok=True)
    if file(cache, "binding.json").exists():
        require(load(cache, "binding.json")["fingerprint"] == job["fingerprint"], "run ID bound to another job")
    _authorize(job, note)
    verify_files(root, job)
    require(job["method_sha256"] == ledger.method_digest(root), "method changed during authorization")
    if on_authorized:
        on_authorized()
    write(cache, "binding.json", {"fingerprint": job["fingerprint"], "note": note})
    checked = not job["preflight_n"]

    def preflight(result):
        nonlocal checked
        subset = samples[:job["preflight_n"]]
        _checked_batch(job, result, subset, preflight=True)
        write(cache, "preflight.json", dict(n=len(subset), wall_seconds=result["wall_seconds"],
                                             peak_vram_gb=result["peak_vram_gb"],
                                             mean_latency_ms=sum(r["latency_ms"] for r in result["rows"])/len(subset)))
        checked = True

    if job["backend"] == PROXY:
        result = model_proxy.run(job, samples, template, cache, event, preflight, scorer=scorer)
    else:
        result = _gpu_batches(root, job, samples, cache, event, preflight)
    require(checked, "mandatory preflight missing")
    verify_files(root, job)
    require(ledger.method_digest(root) == job["method_sha256"], "method changed before verification")
    return build_receipt(job, samples, result, topic, lock, unit)


@closed
def run_trial(root, backend, note, preflight_n=8, *, event=None):
    """Each approval covers one job, including all its declared batches."""
    with writer(root):
        sm._note(note)
        s = sm._active(root)
        stage = s["current_stage"]
        if stage == STAGES[3]:
            return _matrix_trial(root, s, backend, note, preflight_n, event or threading.Event())
        require(stage in STAGES[1:3], "run-trial accepts S1/S2/S3 only")
        topic = sm._topic(root, s)
        if stage == STAGES[1]:
            require(s["lock_sha256"] is None, "baseline already locked")
            lock = inspect_eval(root)
            base = load(root, sm.BASE) if file(root, sm.BASE).exists() else {"runs":[]}
            if base["runs"]:
                gates.batch(base, stage, topic, lock)
        else:
            lock, base = sm._baseline(root, s, topic)
            _, prior = sm._pilot(root, s, topic, lock, base)
            require(not prior or prior["verdict"] == "IN_PROGRESS", "pilot already decided")
        job, samples = _job(root, backend, topic, lock, stage, preflight_n)
        job["total"] = len(samples)
        unit = gates.cluster_unit(load(root, "eval_harness/config.json")["cluster_unit"])
        sm._new_run({**s, "used_run_ids": s["used_run_ids"].copy()}, job)
        reference = {**job, "hardware": _hardware(job, 0, 0), "n_total": len(samples),
                     "cluster_ci95": {"unit": unit}}
        if base["runs"]:
            require(gates.cohort(reference) == gates.cohort(base["runs"][0]), "incompatible trial cohort")
            if stage == STAGES[1]:
                require(all(r["method_name"] != job["method_name"] for r in base["runs"]), "baseline already run")
                names([r["run_id"] for r in base["runs"]]+[job["run_id"]], "baseline run IDs")
        receipt, raw = _execute(root, job, samples, topic, lock, unit, note, event or threading.Event())
        require(sm._active(root) == s and sm._topic(root, s) == topic, "state changed during run")
        if stage == STAGES[2]:
            sm._baseline(root, s, topic)
        write(root, sm.VERIFIED+receipt["raw_predictions_sha256"]+".jsonl", raw)
        write(root, sm.RECEIPT, receipt)
        if stage == STAGES[2]:
            return sm._trial(root, s)
        base["runs"].append(receipt)
        write(root, sm.BASE, base)
        return {"current_stage": stage, "baseline_count": len(base["runs"]), "receipt": sm.RECEIPT}


def _matrix_trial(root, s, backend, note, preflight_n, event):
    from . import save_state
    topic = sm._topic(root, s)
    lock, base = sm._baseline(root, s, topic)
    winner = sm._winner(root, s, topic, lock, base)
    sm._approved(root, s, "S2")
    sm.verify_matrix_files(root, s)
    bindings = s["cloud_matrix"]
    require(s["judge_sha256"] is None and not bindings.get("pending"), "Judge attempt consumed")
    require(not file(root, sm.JUDGE).exists() or sm.JUDGE in bindings, "manual Judge already present")
    job, samples = _job(root, backend, topic, lock, STAGES[3], preflight_n)
    job["total"] = len(samples)
    config = load(root, "eval_harness/config.json")
    unit = gates.cluster_unit(config["cluster_unit"])
    target = job["target"]
    path = {"full": sm.FULL, "ablation": sm.ABLATION, "heldout": sm.JUDGE}[target]
    arms = [winner["method_name"], *(b["name"] for b in topic["external_baselines"])]
    expected = config["ablations"] if target == "ablation" else arms
    require(job["method_name"] in expected, "unexpected matrix method")
    held = target == "heldout"
    require(held or sm.JUDGE not in bindings, "development matrix frozen")
    existing = {p:load(root, p) for p in (sm.FULL, sm.ABLATION, sm.JUDGE) if file(root, p).exists()}
    checks = {p:digest(read(root, p)) for p in existing}
    if held:
        gates.check_development(existing[sm.FULL], existing[sm.ABLATION], topic, lock, winner, config)
        scope = config.get("judge_scope", "winner")
        require(scope in ("winner", "full"), "invalid Judge scope")
        require(scope == "full" or all(job[k] == winner[k] for k in ("model_id", "benchmark")),
                "outside preregistered Judge cell")
    sm._new_run({**s, "used_run_ids": s["used_run_ids"].copy()}, job)
    reference = {**job, "hardware": _hardware(job, 0, 0), "n_total": len(samples),
                 "cluster_ci95": {"unit":unit}}
    for p, bundle in existing.items():
        for r in gates.batch(bundle, STAGES[3], topic, lock, heldout=p == sm.JUDGE):
            require(norm(r["run_id"]) != norm(job["run_id"]), "matrix run ID reused")
            if (p == sm.JUDGE) == held and all(job[k] == r[k] for k in ("model_id","benchmark")):
                require(job["method_name"] != r["method_name"], "duplicate matrix cell")
                require(gates.cohort(reference) == gates.cohort(r), "incomparable matrix conditions")

    def verify():
        require(sm._active(root) == s, "stage changed during matrix task")
        require(checks == {p:digest(read(root, p)) for p in (sm.FULL, sm.ABLATION, sm.JUDGE)
                           if file(root, p).exists()}, "matrix changed during task")
        sm._winner(root, s, topic, lock, base)

    def reserve():
        verify()
        if held:
            # Consume before sending anything. A failed Judge call cannot be retried for selection.
            bindings.update(checks)
            bindings["pending"] = job["fingerprint"]
            s["used_judges"] = sorted(set(s["used_judges"]) | sm._judge_keys(lock))
            save_state(root, s)

    receipt, raw = _execute(root, job, samples, topic, lock, unit, note, event, reserve)
    verify()
    report = existing.get(path, {"runs":[]})
    report["runs"].append(receipt)
    write(root, sm.VERIFIED+receipt["raw_predictions_sha256"]+".jsonl", raw)
    write(root, sm.RECEIPT, receipt)
    write(root, path, report)
    bindings[path] = digest(read(root, path))
    bindings.pop("pending", None)
    save_state(root, s)
    return {"current_stage":STAGES[3], "target":target, "count":len(report["runs"]), "bundle":path}
