"""Pure gates over contracts. Positive verdicts carry freshly derived facts, never input verdicts."""
from decimal import Decimal
from itertools import product
import re

from . import canonical, closed, require
from .eval_lock import split_id, validate_splits
from .schemas import (COSTS, STAGES, fields, items, model_info, names, norm, number, sha,
                      text, token, validate_topic)


@closed
def check_g0(topic, anchors=None):
    validate_topic(topic)
    if anchors is not None:
        require(canonical(anchors) == canonical(topic["anchor_papers"]), "anchor evidence mismatch")
    return True


def cost_of(r, topic):
    key = COSTS[topic["kill_criteria"]["cost_budget_metric"]]
    return number(r["cost"][key], "cost", lo=0)


def hardware(r, topic):
    h = r["hardware"]
    fields(h, "backend device_name peak_vram_gb wall_seconds", "hardware", "device_count device_map")
    backend, device = norm(h["backend"]), norm(h["device_name"])
    require(backend in {"kaggle_t4x2", "kaggle", "colab_pro", "kaggle_benchmarks_proxy",
                        "local_cpu", "local_cuda", "ssh", "docker", "colab_l4", "colab_a100"},
            "unknown backend")
    require(number(h["wall_seconds"], "wall time") > 0, "empty run")
    peak = number(h["peak_vram_gb"], "peak memory", lo=0)
    dtype = r["dtype"]
    require(dtype in ("float16", "float32", "float64", "bfloat16", "api"), "unknown or quantized dtype")
    is_t4 = "t4" in device
    if is_t4:
        require(dtype in ("float16", "float32") and peak > 0, "T4 requires FP16/FP32 and recorded GPU memory")
    if "device_count" in h:
        number(h["device_count"], "device_count", integer=True, lo=1)
    kaggle = backend in ("kaggle", "kaggle_t4x2")
    if backend == "kaggle_t4x2":
        require(re.fullmatch(r"(?:nvidia )?(?:tesla )?t4\s*x\s*2", device.replace("×", "x"))
                and h.get("device_count", 2) == 2 and h.get("device_map", "auto") == "auto",
                "dual T4 allocation not confirmed")
    if topic["track"] == "mainstream_app":
        family, size = model_info(r["model_id"])
        require(norm(r["model_family"]) == family, "model family mismatch")
        if (kaggle or is_t4) and size is not None and 7 <= size <= 9:
            require(backend == "kaggle_t4x2" and is_t4 and dtype == "float16", "7–9B requires dual T4 FP16")
        require(backend != "local_cpu" and "cpu" not in device, "CPU fallback")
        require((backend == "kaggle_benchmarks_proxy") == (dtype == "api"), "backend precision mismatch")
        require(dtype == "api" or peak > 0, "missing accelerator measurement")


def cluster_unit(value):
    unit = norm(value)
    require(re.fullmatch(r"[a-z][a-z0-9_]*", unit)
            and not re.search(r"translat|slice|chunk|trajectory|window|fragment|token|segment|repeat", unit),
            "invalid independent cluster unit")
    return value


@closed
def check_sanity(receipt, s0_topic, eval_lock):
    """Require a complete measured receipt, including the true independent sample count."""
    r, t = receipt, s0_topic
    validate_topic(t)
    validate_splits(eval_lock)
    fields(r, "run_id stage method_name git_commit method_sha256 eval_lock_sha256 model_id model_family dtype hardware "
           "benchmark split n_total n_effective parse_fails truncations convergence_warnings metrics cost "
           "cluster_ci95 is_smoke preflight_passed raw_predictions_sha256", "receipt",
           "class_distribution baseline_floor parse_fail_rate truncation_rate")
    require(r["is_smoke"] is False and r["preflight_passed"] is True, "smoke or no preflight")
    token(r["run_id"], "run_id")
    text(r["method_name"], "method_name")
    token(r["model_family"], "model family")
    require(re.fullmatch("[0-9a-f]{7,40}", r["git_commit"]), "invalid git commit")
    require(sha(r["eval_lock_sha256"], "eval_lock_sha256") == eval_lock["sha256"], "changed evaluator")
    sha(r["method_sha256"], "method digest")
    sha(r["raw_predictions_sha256"], "predictions digest")
    require(r["stage"] in STAGES[1:4], "invalid receipt stage")
    allowed = [split_id(eval_lock["dev_split"])]
    if r["stage"] == STAGES[3]:
        allowed.append(split_id(eval_lock["heldout_test_split"]))
    require(r["split"] in allowed, "wrong or premature evaluation split")
    require(r["model_id"] in t["planned_models"] and r["benchmark"] in t["planned_benchmarks"],
            "unplanned benchmark or model")
    hardware(r, t)
    total = number(r["n_total"], "n_total", integer=True, lo=1)
    n = number(r["n_effective"], "n_effective", integer=True, lo=1, hi=total)
    for k, rate in (("parse_fails", "parse_fail_rate"), ("truncations", "truncation_rate")):
        count = number(r[k], k, integer=True, lo=0, hi=total)
        require(count*20 <= total, f"{k} above 5%")
        if rate in r:
            require(number(r[rate], rate) == count/total, "rate contradicts count")
    require(n <= total-r["parse_fails"], "parse failures counted as valid")
    number(r["convergence_warnings"], "convergence warnings", integer=True, lo=0, hi=0)
    for key in ("metrics", "cost"):
        require(type(r[key]) is dict and r[key], f"missing {key}")
        for k, v in r[key].items():
            token(k, key)
            number(v, key, lo=0 if key == "cost" else None)
    plan = t["kill_criteria"]
    value = r["metrics"]["primary"]
    require(value == r["metrics"][plan["primary_metric"]], "primary metric inconsistent with contract")
    require(cost_of(r, t) > 0, "nonpositive billed units")
    if "class_distribution" in r:
        dist = r["class_distribution"]
        require(type(dist) is dict, "invalid class counts")
        counts = [number(x, "class count", integer=True, lo=0) for x in dist.values()]
        require(sum(counts) == n and sum(x > 0 for x in counts) >= 2, "empty or collapsed classes")
    if "baseline_floor" in r:
        floor = number(r["baseline_floor"], "baseline floor")
        require(value > floor if plan["direction"] == "max" else value < floor, "at or below floor")
    ci = r["cluster_ci95"]
    fields(ci, "unit n_clusters lo hi", "cluster_ci95", "")
    cluster_unit(ci["unit"])
    number(ci["n_clusters"], "independent clusters", integer=True, lo=5, hi=n)
    require(number(ci["lo"], "CI lower") <= value <= number(ci["hi"], "CI upper"), "inconsistent CI")
    return True


def batch(report, stage, topic, lock, *, heldout=False):
    fields(report, "runs", "result bundle", "")
    runs = items(report["runs"], "runs")
    expected = split_id(lock["heldout_test_split" if heldout else "dev_split"])
    for r in runs:
        check_sanity(r, topic, lock)
        require(r["stage"] == stage and r["split"] == expected, "receipt from wrong stage or split")
    names([r["run_id"] for r in runs], "run ids")
    return runs


def cohort(r):
    return (r["model_id"], r["benchmark"], r["split"], r["n_total"], r["dtype"],
            r["hardware"]["backend"], r["hardware"]["device_name"], r["cluster_ci95"]["unit"])


def ranked(r, topic):
    sign = 1 if topic["kill_criteria"]["direction"] == "max" else -1
    return sign * Decimal(str(r["metrics"]["primary"]))


@closed
def check_g1(baselines, topic, eval_lock):
    runs = batch(baselines, STAGES[1], topic, eval_lock)
    expected = {b["name"] for b in topic["external_baselines"]}
    require(len(runs) == len(expected) >= 2 and {r["method_name"] for r in runs} == expected,
            "missing or duplicate external SOTA baseline")
    require(len({cohort(r) for r in runs}) == 1, "incomparable baseline conditions")
    return max(runs, key=lambda r: (ranked(r, topic), -cost_of(r, topic)))


@closed
def evaluate_pilot(pilot, baselines, topic, eval_lock):
    """Recompute every decision against the strongest external comparator, not a self-reported best."""
    base = check_g1(baselines, topic, eval_lock)
    runs = batch(pilot, STAGES[2], topic, eval_lock)
    k = topic["kill_criteria"]
    cap = k["max_pilot_rounds"]
    require(len(runs) <= cap, "pilot limit exceeded")
    names([r["run_id"] for r in baselines["runs"]+runs], "run ids")
    floor = Decimal(str(k["min_gain_over_best_baseline"]))
    budget = Decimal(str(cost_of(base, topic))) * Decimal(str(k["max_cost_overhead_ratio"]))
    best = base
    decisions = []
    for r in runs:
        require(cohort(r) == cohort(base), "pilot differs from baseline conditions")
        require(norm(r["method_name"]) not in {norm(b["method_name"]) for b in baselines["runs"]},
                "pilot cannot impersonate baseline")
        gain = ranked(r, topic)-ranked(base, topic)
        affordable = Decimal(str(cost_of(r, topic))) <= budget
        keep = affordable and ranked(r, topic) > ranked(best, topic)
        if keep:
            best = r
        decisions.append({"run_id": r["run_id"], "gain": str(gain), "cost": cost_of(r, topic),
                          "decision": "KEEP" if keep else "DISCARD"})
    passed = ranked(best, topic)-ranked(base, topic) >= floor
    return {"verdict": "PASS" if passed else "KILLED" if len(runs) == cap else "IN_PROGRESS",
            "decisions": decisions, "best": best, "baseline": base}


@closed
def check_g2(pilot, baselines, topic, eval_lock):
    result = evaluate_pilot(pilot, baselines, topic, eval_lock)
    require(result["verdict"] == "PASS", "G2: gain or cost threshold not met")
    return result


@closed
def check_development(full, ablation, topic, eval_lock, winner, config):
    """Validate all development evidence before revealing any Judge result."""
    validate_splits(config)
    for key in ("dev_split", "heldout_test_split"):
        require(config[key] == eval_lock[key], "matrix split configuration changed")
    check_sanity(winner, topic, eval_lock)
    require(winner["stage"] == STAGES[2], "expected S2 winner")
    matrix = batch(full, STAGES[3], topic, eval_lock)
    ablated = batch(ablation, STAGES[3], topic, eval_lock)
    names([r["run_id"] for r in matrix+ablated], "matrix run ids")
    methods = [winner["method_name"], *(b["name"] for b in topic["external_baselines"])]
    variants = config["ablations"]
    names(variants, "ablations")
    names(methods+variants, "methods and ablations")
    models, tasks = topic["planned_models"], topic["planned_benchmarks"]
    require(len(models) >= 2 and len(tasks) >= 2, "matrix coverage")
    if topic["track"] == "mainstream_app":
        require(len({norm(r["model_family"]) for r in matrix}) >= 2, "model family coverage")
    for runs, arms in ((matrix, methods), (ablated, variants)):
        cells = {(r["model_id"],r["benchmark"],r["method_name"]) for r in runs}
        require(len(cells) == len(runs) and cells == set(product(models, tasks, arms)), "incomplete matrix")
    for model, task in product(models, tasks):
        same = [r for r in matrix+ablated if r["model_id"] == model and r["benchmark"] == task]
        require(len({cohort(r) for r in same}) == 1, "unmatched matrix cells")
    for r in matrix+ablated:
        if r["method_name"] == winner["method_name"] or r["method_name"] in variants:
            require(r["method_sha256"] == winner["method_sha256"], "unfrozen method digest")
    return methods


@closed
def check_g3(full, ablation, heldout, topic, eval_lock, winner, config):
    methods = check_development(full, ablation, topic, eval_lock, winner, config)
    models, tasks = topic["planned_models"], topic["planned_benchmarks"]
    final = batch(heldout, STAGES[3], topic, eval_lock, heldout=True)
    names([r["run_id"] for r in full["runs"]+ablation["runs"]+final], "matrix run ids")
    measured = {(r["model_id"], r["benchmark"], r["method_name"]) for r in final}
    primary = {(winner["model_id"], winner["benchmark"], m) for m in methods}
    allowed = {"winner":(primary,), "full":(set(product(models, tasks, methods)),),
               None:(primary, set(product(models, tasks, methods)))}
    require(len(measured) == len(final) and measured in allowed[config.get("judge_scope")],
            "Judge requires exactly one winner and each baseline per cell")
    for model, task in {(m, b) for m, b, _ in measured}:
        paired = [r for r in final if (r["model_id"], r["benchmark"]) == (model, task)]
        require(len({cohort(r) for r in paired}) == 1, "unmatched Judge cohort")
    for r in final:
        if r["method_name"] == winner["method_name"]:
            require(r["method_sha256"] == winner["method_sha256"], "unfrozen method digest")
    return True
