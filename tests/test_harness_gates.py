"""Synthetic evidence only. No evaluator, model, network, GPU or real approval is used."""
from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
from datetime import datetime, timezone
from io import StringIO
import json
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from harness_core import GateFailure, digest, load, read, write
from harness_core import cli, gates, ledger, state_machine as sm
from harness_core.eval_lock import inspect_eval
from harness_core.schemas import ARCHIVED, STAGES, model_info

MODELS = ["Qwen/Qwen2.5-7B-Instruct", "meta-llama/Llama-3.1-8B-Instruct"]
TASKS = ["LoCoMo", "LongMemEval"]
BASELINES = ["MemAlpha", "MemBeta"]
CONFIG = {"dev_split": {"id": "dev", "sha256": "1"*64},
          "heldout_test_split": {"id": "private-Judge-901", "sha256": "2"*64},
          "ablations": ["no-routing", "no-cache"]}


def topic():
    papers = [dict(id=f"S{i}", title=f"Fixture paper {i}", venue=venue,
                   year=datetime.now(timezone.utc).year, doi_or_arxiv=f"10.9999/mock-{i}",
                   models_used=MODELS.copy(), benchmarks_used=TASKS.copy(), baselines_used=[method])
              for i, (venue, method) in enumerate(zip(["ICML", "ACL", "EMNLP"], BASELINES+["MemGamma"]))]
    return dict(track="mainstream_app", target_venue="ACL2027", contribution_type="method",
                anchor_papers=papers, planned_models=MODELS.copy(), planned_benchmarks=TASKS.copy(),
                plain_pitch=dict(who_cares="Long dialogue agents lose key facts after several turns of conversation.",
                                 core_idea="Route recent and older memories through separate retrieval queues.",
                                 expected_table1="Improve F1 over MemAlpha and MemBeta on LoCoMo by four points at equal cost."),
                premortem_rejects=[dict(attack=attack, mitigation=fix) for attack, fix in
                                   [("confounding", "pair seeds"), ("leakage", "hold out users"),
                                    ("budget mismatch", "match token counts")]],
                external_baselines=[dict(name=b, source_id=f"S{i}") for i, b in enumerate(BASELINES)],
                kill_criteria=dict(primary_metric="f1", direction="max", min_gain_over_best_baseline=.04,
                                   cost_budget_metric="tokens", max_cost_overhead_ratio=1.15, max_pilot_rounds=3))


def receipt(lock, name="r1", score=.74, stage=2, method="Router", model=0, task=0, cost=100, judge=False):
    return dict(run_id=name, stage=STAGES[stage], method_name=method, git_commit="facebad", method_sha256="a"*64,
                eval_lock_sha256=lock["sha256"], model_id=MODELS[model], model_family=["qwen", "llama"][model],
                dtype="float16", hardware=dict(backend="kaggle_t4x2", device_name="Tesla T4 x2",
                                               peak_vram_gb=16.4, wall_seconds=842.3),
                benchmark=TASKS[task], split=CONFIG["heldout_test_split"]["id"] if judge else "dev",
                n_total=100, n_effective=96, parse_fails=4, truncations=2, convergence_warnings=0,
                metrics=dict(primary=score, f1=score), cost=dict(total_tokens=cost, avg_latency_ms=20),
                cluster_ci95=dict(unit="dialogue_id", n_clusters=10, lo=score-.02, hi=score+.02),
                is_smoke=False, preflight_passed=True, raw_predictions_sha256=digest(name.encode()))


def baselines(lock):
    return {"runs": [receipt(lock, f"base{i}", value, 1, BASELINES[i]) for i, value in enumerate([.65, .70])]}


def matrix(lock, method_hash="a"*64, all_cells=False):
    def bundle(methods):
        return {"runs": [receipt(lock, f"{m}-{i}-{j}", stage=3, method=m, model=i, task=j)
                         for m, i, j in product(methods, range(2), range(2))]}
    full, abl = bundle(["Router"]+BASELINES), bundle(CONFIG["ablations"])
    held = {"runs": [receipt(lock, "judge-"+r["run_id"], stage=3, method=r["method_name"],
                              model=MODELS.index(r["model_id"]), task=TASKS.index(r["benchmark"]), judge=True)
                     for r in full["runs"] if all_cells or
                     (r["model_id"] == MODELS[0] and r["benchmark"] == TASKS[0])]}
    for r in full["runs"]+abl["runs"]+held["runs"]:
        if r["method_name"] in BASELINES:
            r.update(method_sha256="b"*64, git_commit="abc1234")
        else:
            r["method_sha256"] = method_hash
    return full, abl, held


class Contracts(unittest.TestCase):
    def setUp(self):
        self.t = topic()
        self.lock = {**deepcopy(CONFIG), "sha256": "e"*64}
        self.run = receipt(self.lock)
        self.base = baselines(self.lock)

    def test_g0_valid_topic_and_cross_checked_anchors(self):
        self.assertTrue(gates.check_g0(self.t, self.t["anchor_papers"]))
        with self.assertRaises(GateFailure):
            gates.check_g0(self.t, [])

    def test_published_benchmark_and_proposed_method(self):
        p = self.t["anchor_papers"][0]
        p.update(proposed_method=BASELINES[0], baselines_used=[], benchmarks_used=["New-Bench"])
        self.t["planned_benchmarks"][0] = "new-bench"
        self.assertTrue(gates.check_g0(self.t))
        p["proposed_method"] = "unrelated"
        with self.assertRaises(GateFailure):
            gates.check_g0(self.t)
        self.t["anchor_papers"].append(dict(p, title="Other", id="P", venue="arXiv", doi_or_arxiv="2601.10101"))
        p.update(proposed_method=BASELINES[0], benchmarks_used=TASKS)
        with self.assertRaises(GateFailure):
            gates.check_g0(self.t)

    def test_proxy_blacklist_overrides_anchor(self):
        for name in ("Time-zone table", "Stack_Overflow", "8-puzzle", "synthetic", "Simulation", "ToyBench"):
            self.t["anchor_papers"][0]["benchmarks_used"] = [name]
            self.t["planned_benchmarks"][0] = name
            with self.subTest(name=name), self.assertRaises(GateFailure):
                gates.check_g0(self.t)

    def test_frontier_moe_vision_and_toy_ids(self):
        for name, family in (("gpt-6.3", "openai"), ("claude-4-opus", "claude"), ("gemini-2.5-flash", "gemini"),
                             ("gemini-3.1-pro", "gemini"), ("deepseek-v3", "deepseek"), ("deepseek-r1", "deepseek"),
                             ("kimi-k2-thinking", "kimi"), ("LLaVA-1.5-7B", "llava"), ("MiniCPM-V-8B", "minicpm"),
                             ("molmo-7B-D", "molmo")):
            self.assertEqual(model_info(name)[0], family)
        self.assertEqual(model_info("Qwen/Qwen3-30B-A3B"), ("qwen", 30))
        for bad in ("MLP", "ExtraTrees", "Ridge", "Qwen3-1B", "llava-700M", "kimi-k2-0.8B", "gpt-6.1-1B",
                    "Qwen3-30B-A0.5B", "MiniCPM-1.2B"):
            with self.subTest(bad=bad), self.assertRaises(GateFailure):
                model_info(bad)

    def test_pitch_chinese_and_english_limits(self):
        for line in ("语"*20, "a"*600):
            self.t["plain_pitch"]["who_cares"] = line
            self.assertTrue(gates.check_g0(self.t))
        for line in ("语"*19, "a"*601):
            self.t["plain_pitch"]["who_cares"] = line
            with self.assertRaises(GateFailure):
                gates.check_g0(self.t)

    def test_t4_fp32_allowed_except_seven_to_nine_billion(self):
        self.run["dtype"] = "float32"
        with self.assertRaises(GateFailure):
            gates.check_sanity(self.run, self.t, self.lock)
        self.run["model_id"] = self.t["planned_models"][0] = "Qwen3-4B"
        self.run["hardware"].update(backend="kaggle", device_name="Tesla T4")
        self.assertTrue(gates.check_sanity(self.run, self.t, self.lock))
        self.run["dtype"] = "bfloat16"
        with self.assertRaises(GateFailure):
            gates.check_sanity(self.run, self.t, self.lock)

    def test_full_judge_matrix_partial_baselines_and_frozen_ablations(self):
        args = (self.t, self.lock, self.run, CONFIG)
        self.assertTrue(gates.check_g3(*matrix(self.lock, all_cells=True), *args))
        for fault in ("only-winner", "missing", "partial-grid", "ablation", "winner", "cohort"):
            full, abl, held = matrix(self.lock, all_cells=fault == "partial-grid")
            if fault == "ablation":
                abl["runs"][0]["method_sha256"] = "c"*64
            elif fault == "winner":
                full["runs"][0]["method_sha256"] = "c"*64
            elif fault == "cohort":
                held["runs"][1]["n_total"] = 200
            else:
                del held["runs"][1 if fault == "only-winner" else -1:]
            with self.subTest(fault=fault), self.assertRaises(GateFailure):
                gates.check_g3(full, abl, held, *args)

    def test_g0_missing_old_unreviewed_or_duplicate_anchors(self):
        for fault in ("missing", "old", "arxiv", "duplicate", "title", "missing_id"):
            with self.subTest(fault=fault), self.assertRaises(GateFailure):
                t = topic()
                p, q, _ = t["anchor_papers"]
                if fault == "missing":
                    t["anchor_papers"].pop()
                elif fault == "old":
                    p["year"] -= 2
                elif fault == "arxiv":
                    p["venue"] = "arXiv"
                elif fault == "duplicate":
                    p["doi_or_arxiv"] = "https://doi.org/"+q["doi_or_arxiv"]
                elif fault == "title":
                    q["title"] = p["title"].upper()
                else:
                    del p["doi_or_arxiv"]
                gates.check_g0(t)

    def test_g0_formula_and_invalid_premortem(self):
        for suffix in ("$F$", "\\sum", "＄", "a"*601):
            with self.subTest(suffix=suffix), self.assertRaises(GateFailure):
                t = topic()
                t["plain_pitch"]["core_idea"] += suffix
                gates.check_g0(t)
        self.t["premortem_rejects"][0]["mitigation"] = "在 Limitations 诚实说明"
        with self.assertRaises(GateFailure):
            gates.check_g0(self.t)

    def test_g0_missing_weak_or_unlinked_sota(self):
        for mode in ("one", "unknown", "duplicate", "weak"):
            with self.subTest(mode=mode), self.assertRaises(GateFailure):
                t = topic()
                b = t["external_baselines"]
                if mode == "one":
                    b.pop()
                elif mode == "unknown":
                    b[1]["source_id"] = "S5"
                elif mode == "duplicate":
                    b[1] = b[0]
                else:
                    b[0]["name"] = t["anchor_papers"][0]["baselines_used"][0] = "Uniform"
                gates.check_g0(t)

    def test_g0_toy_small_same_family_and_proxy(self):
        for model in ("Ridge", "ExtraTrees", "MLPRegressor", "Qwen2.5-0.5B", "Llama-3-8B"):
            with self.subTest(model=model), self.assertRaises(GateFailure):
                gates.check_g0({**self.t, "planned_models": [model, MODELS[1]]})
        with self.assertRaises(GateFailure):
            gates.check_g0({**self.t, "planned_benchmarks": ["timezone table", "LoCoMo"]})
        self.t["planned_models"].append("Qwen2.5-0.5B")
        self.t["exemptions"] = {"Qwen2.5-0.5B": "secondary size ablation only"}
        with self.assertRaises(GateFailure):
            gates.check_g0(self.t)

    def test_g0_invalid_stop_rules_and_missing_fields(self):
        for key, bad in (("max_pilot_rounds", 2), ("max_pilot_rounds", 13), ("direction", "more"),
                         ("max_cost_overhead_ratio", True), ("min_gain_over_best_baseline", 0)):
            with self.subTest(key=key, bad=bad), self.assertRaises(GateFailure):
                t = topic()
                t["kill_criteria"][key] = bad
                gates.check_g0(t)
        for name in self.t:
            with self.subTest(name=name), self.assertRaises(GateFailure):
                gates.check_g0({k: v for k, v in self.t.items() if k != name})

    def test_g0_audit_needs_two_distinct_pinned_repos(self):
        self.t["contribution_type"] = "audit"
        with self.assertRaises(GateFailure):
            gates.check_g0(self.t)
        repos = self.t["audit_only_guard"] = [dict(source_id=f"S{i}", commit="f"*40,
                                                    url=f"https://github.com/mock/repo{i}") for i in range(2)]
        self.assertTrue(gates.check_g0(self.t))
        repos[0]["url"] = repos[1]["url"]+".git"
        with self.assertRaises(GateFailure):
            gates.check_g0(self.t)

    def test_g0_theory_cannot_claim_application(self):
        t = dict(self.t, track="pure_theory", target_venue="COLT", contribution_type="theory")
        for key in ("planned_models", "planned_benchmarks", "external_baselines", "kill_criteria"):
            del t[key]
        with self.assertRaises(GateFailure):
            gates.check_g0(t)
        t["plain_pitch"]["who_cares"] = "Existing bounds are too loose to identify a threshold."
        self.assertTrue(gates.check_g0(t))

    def test_sanity_boundary_equal_five_percent_passes(self):
        self.run.update(parse_fails=5, n_effective=95, truncations=5, parse_fail_rate=.05,
                        class_distribution={"a": 90, "b": 5}, baseline_floor=.5)
        self.assertTrue(gates.check_sanity(self.run, self.t, self.lock))

    def test_sanity_rejects_warning_parse_truncate_smoke_preflight(self):
        for change in (dict(convergence_warnings=1), dict(parse_fails=6, n_effective=94),
                       dict(parse_fail_rate=.06), dict(truncations=6), dict(is_smoke=True),
                       dict(is_smoke=0), dict(preflight_passed=False), dict(preflight_passed=1),
                       dict(n_total=0), dict(n_effective=0), dict(n_effective=97),
                       dict(eval_lock_sha256="b"*64), dict(raw_predictions_sha256="invalid"),
                       dict(class_distribution={"only": 96}), dict(baseline_floor=.74),
                       dict(split=CONFIG["heldout_test_split"]["id"])):
            with self.subTest(change=change), self.assertRaises(GateFailure):
                gates.check_sanity({**self.run, **change}, self.t, self.lock)

    def test_sanity_missing_fields_nonfinite_and_types(self):
        for key in self.run:
            with self.subTest(key=key), self.assertRaises(GateFailure):
                gates.check_sanity({k: v for k, v in self.run.items() if k != key}, self.t, self.lock)
        for bad in ("0.74", float("nan"), float("inf"), True, None):
            with self.subTest(bad=bad), self.assertRaises(GateFailure):
                gates.check_sanity(dict(self.run, metrics=dict(primary=bad, f1=bad)), self.t, self.lock)

    def test_sanity_t4_precision_count_and_cpu_fallback(self):
        for dtype, h in (("bfloat16", {}), ("int4", {}), ("float16", {"device_count": 1}),
                         ("float16", {"backend": "kaggle", "device_name": "Tesla T4"}),
                         ("float16", {"device_name": "CPU"}), ("float16", {"device_map": "cpu"})):
            with self.subTest(dtype=dtype, hardware=h), self.assertRaises(GateFailure):
                gates.check_sanity(dict(self.run, dtype=dtype, hardware={**self.run["hardware"], **h}),
                                   self.t, self.lock)

    def test_sanity_clusters_and_ci(self):
        for bad in (dict(unit="translation_id"), dict(unit="slice"), dict(unit="trajectory"),
                    dict(n_clusters=4), dict(n_clusters=97), dict(lo=.8), dict(hi=.1)):
            with self.subTest(change=bad), self.assertRaises(GateFailure):
                gates.check_sanity(dict(self.run, cluster_ci95={**self.run["cluster_ci95"], **bad}),
                                   self.t, self.lock)

    def test_g1_strongest_matched_healthy_pair_required(self):
        self.assertEqual(gates.check_g1(self.base, self.t, self.lock)["method_name"], BASELINES[1])
        for change in (dict(is_smoke=True), dict(n_total=200), dict(method_name=BASELINES[0])):
            with self.subTest(change=change), self.assertRaises(GateFailure):
                b = deepcopy(self.base)
                b["runs"][1].update(change)
                gates.check_g1(b, self.t, self.lock)
        with self.assertRaises(GateFailure):
            gates.check_g1({"runs": self.base["runs"][:1]}, self.t, self.lock)

    def test_g2_gain_cost_and_min_direction(self):
        def evaluate(score, cost):
            return gates.check_g2({"runs": [receipt(self.lock, score=score, cost=cost)]},
                                  self.base, self.t, self.lock)
        self.assertEqual(evaluate(.74, 115)["verdict"], "PASS")
        for score, cost in ((.739, 100), (.8, 116)):
            with self.assertRaises(GateFailure):
                evaluate(score, cost)
        self.t["kill_criteria"]["direction"] = "min"
        self.assertEqual(evaluate(.61, 115)["baseline"]["method_name"], BASELINES[0])
        with self.assertRaises(GateFailure):
            evaluate(.62, 100)

    def test_g3_complete_matrix_and_single_judge(self):
        args = (self.t, self.lock, self.run, CONFIG)
        self.assertTrue(gates.check_g3(*matrix(self.lock), *args))
        for bad in ("coverage", "ablation", "twice", "dev", "revision", "ci", "smoke"):
            with self.subTest(bad=bad), self.assertRaises(GateFailure):
                full, abl, judge = matrix(self.lock)
                if bad == "coverage":
                    full["runs"].pop()
                elif bad == "ablation":
                    abl["runs"].pop()
                elif bad == "twice":
                    judge["runs"].append(dict(judge["runs"][0], run_id="judge2"))
                elif bad == "dev":
                    judge["runs"][0]["split"] = "dev"
                elif bad == "revision":
                    judge["runs"][0]["method_sha256"] = "f"*64
                elif bad == "ci":
                    del full["runs"][0]["cluster_ci95"]
                else:
                    abl["runs"][0]["is_smoke"] = True
                gates.check_g3(full, abl, judge, *args)


class Study:
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)/"mock-study"
        sm.init_project(self.root, venue_name="ACL2027")
        self.t = topic()
        write(self.root, sm.TOPIC, self.t)
        write(self.root, "literature/anchors.json", self.t["anchor_papers"])
        write(self.root, "eval_harness/config.json", CONFIG)
        (self.root/"eval_harness/lib").mkdir()
        write(self.root, "eval_harness/lib/eval.py", b"# fixture only\n")
        self.lock = inspect_eval(self.root)
        self.method = self.root/"method/router.py"
        self.method.write_bytes(b"# original\n")

    def sign_fixture(self, stage):
        # Simulate an interactive human inside the temporary test only.
        fingerprint = digest(read(self.root, sm.APPROVAL_FILES[stage]))
        with patch("sys.stdin.isatty", return_value=True), patch("sys.stdout.isatty", return_value=True), \
                patch("builtins.input", return_value=f"APPROVE {stage} {fingerprint[:12]}"), \
                patch("getpass.getuser", return_value="synthetic-reviewer"):
            sm.approve(self.root, stage, "fixture reviewed")

    def start_s1(self):
        self.sign_fixture("S0")
        sm.transition(self.root)
        write(self.root, sm.BASE, baselines(self.lock))

    def start_s2(self):
        self.start_s1()
        sm.lock_eval(self.root)
        sm.transition(self.root)

    def trial(self, run_id="r1", score=.74, cost=100):
        write(self.root, sm.RECEIPT, dict(receipt(self.lock, run_id, score, cost=cost),
                                         method_sha256=ledger.method_digest(self.root)))
        return sm.submit(self.root)

    def start_s3(self):
        self.start_s2()
        self.trial()
        self.sign_fixture("S2")
        sm.transition(self.root)
        for path, value in zip((sm.FULL, sm.ABLATION, sm.JUDGE), matrix(self.lock, ledger.method_digest(self.root))):
            write(self.root, path, value)


class StateTests(Study, unittest.TestCase):
    def test_init_status_legacy_and_nonempty_guard(self):
        self.assertEqual(sm.status(self.root)["blocker"], "human approval required: S0")
        with self.assertRaises(GateFailure):
            sm.init_project(self.root)
        old = self.root.parent/"old"
        self.assertEqual(sm.init_project(old, "legacy_sandbox")["publication"], "NON_PUBLISHABLE")
        with self.assertRaises(GateFailure):
            sm.transition(old)

    def test_approval_requires_interactive_current_human_challenge(self):
        with patch("sys.stdin.isatty", return_value=False), self.assertRaises(GateFailure):
            sm.approve(self.root, "S0", "attempt")
        with patch("sys.stdin.isatty", return_value=True), patch("sys.stdout.isatty", return_value=True), \
                patch("builtins.input", return_value="yes"), self.assertRaises(GateFailure):
            sm.approve(self.root, "S0", "wrong challenge")
        for stage in ("S2", "S5"):
            with self.assertRaises(GateFailure):
                sm.approve(self.root, stage, "too early")
        self.assertEqual(load(self.root, sm.STATE)["human_approvals"], {})

    def test_s0_signature_invalidated_by_one_byte_requires_resign(self):
        self.sign_fixture("S0")
        self.assertEqual(sm.status(self.root)["gate"], "PASS")
        write(self.root, sm.TOPIC, read(self.root, sm.TOPIC)+b" ")
        self.assertEqual(sm.status(self.root)["gate"], "FAIL")
        with self.assertRaises(GateFailure):
            sm.transition(self.root)
        self.sign_fixture("S0")
        self.assertEqual(sm.submit(self.root)["current_stage"], STAGES[1])
        write(self.root, sm.TOPIC, read(self.root, sm.TOPIC)+b" ")
        with self.assertRaises(GateFailure):
            sm.advance(self.root)

    def test_internal_gate_exception_blocks_and_redacts(self):
        self.sign_fixture("S0")
        before = read(self.root, sm.STATE)
        with patch.object(gates, "validate_topic", side_effect=RuntimeError("private-test-marker")):
            self.assertEqual(sm.status(self.root)["gate"], "FAIL")
            with self.assertRaises(GateFailure) as exc:
                sm.transition(self.root)
        self.assertNotIn("private-test-marker", str(exc.exception))
        self.assertEqual(read(self.root, sm.STATE), before)

    def test_forged_approval_in_stage_is_rejected(self):
        s = load(self.root, sm.STATE)
        s["human_approvals"]["S0"] = dict(approved=True, approver="forged",
                                           timestamp=datetime.now(timezone.utc).isoformat(), note="forged",
                                           artifact_sha256=digest(read(self.root, sm.TOPIC)))
        write(self.root, sm.STATE, s)
        with self.assertRaisesRegex(GateFailure, "integrity"):
            sm.transition(self.root)

    def test_rejects_malformed_json_corrupt_history_and_concurrent_writer(self):
        raw = read(self.root, sm.TOPIC)
        for malformed in (b"{", b'{"a":1,"a":2}', b'{"a":NaN}', b'{"a":1e999}'):
            write(self.root, sm.TOPIC, malformed)
            with self.assertRaises(GateFailure):
                load(self.root, sm.TOPIC)
            with self.assertRaises(GateFailure):
                sm.transition(self.root)
        write(self.root, sm.TOPIC, raw)
        with sm.writer(self.root), self.assertRaises(GateFailure):
            sm.transition(self.root)
        s = load(self.root, sm.STATE)
        s.update(current_stage=STAGES[4])
        write(self.root, sm.STATE, s)
        with self.assertRaises(GateFailure):
            sm.status(self.root)

    def test_cli_no_override_or_abbreviation_and_future_gates_closed(self):
        with redirect_stderr(StringIO()), redirect_stdout(StringIO()):
            for option in ("--force", "--skip-gate", "--for", "--skip"):
                with self.subTest(option=option), self.assertRaises(SystemExit) as e:
                    cli.main(["transition", str(self.root), option])
                self.assertEqual(e.exception.code, 2)
            for cmd in ("run", "audit-paper", "redteam", "transition", "status"):
                self.assertEqual(cli.main([cmd, str(self.root)]), 1)
            self.assertEqual(cli.main(["run-trial", str(self.root), "--note", "mock", "--backend", "colab_l4"]), 1)
            self.assertEqual(cli.main(["advance", str(self.root)]), 0)
        self.assertEqual(load(self.root, sm.STATE)["current_stage"], STAGES[0])

    def test_cli_s2_progress_is_success_then_kill_exits_one(self):
        self.start_s2()
        for i, expected in enumerate((0, 0, 1)):
            write(self.root, sm.RECEIPT, dict(receipt(self.lock, f"try{i}", .68),
                                             method_sha256=ledger.method_digest(self.root)))
            with redirect_stdout(StringIO()) as stream:
                self.assertEqual(cli.main(["submit", str(self.root)]), expected)
            result = json.loads(stream.getvalue())
            if i < 2:
                self.assertEqual(result["G2"], "IN_PROGRESS")
                self.assertEqual(sm.status(self.root)["gate"], "IN_PROGRESS")
                with self.assertRaises(GateFailure):
                    sm.transition(self.root)
            else:
                self.assertEqual(result["current_stage"], ARCHIVED)

    def test_s2_wrong_method_digest_never_charged(self):
        self.start_s2()
        write(self.root, sm.RECEIPT, receipt(self.lock))
        with self.assertRaisesRegex(GateFailure, "digest mismatch"):
            sm.submit(self.root)
        self.assertEqual(sm.status(self.root)["rounds"], 0)

    def test_theory_without_experiments_holds_and_registered_plan_can_advance(self):
        self.root = self.root.parent/"theory"
        sm.init_project(self.root, "pure_theory", "COLT")
        t = dict(self.t, track="pure_theory", contribution_type="theory", target_venue="COLT")
        t["plain_pitch"]["who_cares"] = "Sharper bounds are needed in this regime."
        write(self.root, "literature/anchors.json", t["anchor_papers"])
        write(self.root, sm.TOPIC, {k:v for k,v in t.items() if k not in
                                  ("planned_models", "planned_benchmarks", "external_baselines", "kill_criteria")})
        self.sign_fixture("S0")
        with self.assertRaisesRegex(GateFailure, "proof-only"):
            sm.transition(self.root)
        t.update(planned_models=["EstimatorA", "EstimatorB"], planned_benchmarks=["synthetic-1", "synthetic-2"])
        write(self.root, sm.TOPIC, t)
        self.sign_fixture("S0")
        self.assertEqual(sm.transition(self.root)["current_stage"], STAGES[1])

    def test_killed_after_full_budget_cannot_jump_to_s4(self):
        self.start_s2()
        self.method.write_bytes(b"# candidate-A\n")
        self.assertEqual(self.trial("r1", .72)["decision"], "KEEP")
        self.method.write_bytes(b"# candidate-B\n")
        self.assertEqual(self.trial("r2", .71)["decision"], "DISCARD")
        self.assertEqual(self.method.read_bytes(), b"# candidate-A\n")
        self.assertEqual(self.trial("r3", .80, 116)["current_stage"], ARCHIVED)
        self.assertEqual(load(self.root, "kill_report.json")["rounds"], 3)
        self.assertIn(b"\tKILLED\t", read(self.root, ledger.LOG))
        for fn, args in ((sm.transition, (STAGES[4],)), (sm.transition, ()), (sm.submit, ()),
                         (sm.unlock_eval, ("retry",)), (sm.advance, ()), (sm.kill, ("again",))):
            with self.subTest(fn=fn), self.assertRaises(GateFailure):
                fn(self.root, *args)
        self.assertEqual(sm.status(self.root)["current_stage"], ARCHIVED)

    def test_private_method_file_never_enters_snapshot(self):
        self.start_s1()
        sm.lock_eval(self.root)
        self.method.write_bytes(b"api_key = '" + b"x"*20 + b"'")
        with self.assertRaisesRegex(GateFailure, "credential"):
            sm.transition(self.root)
        self.assertFalse((self.root/ledger.REPO).exists())
        self.assertEqual(sm.status(self.root)["current_stage"], STAGES[1])

    def test_s2_bad_receipt_replay_and_ledger_tamper(self):
        self.start_s2()
        write(self.root, sm.RECEIPT, dict(receipt(self.lock), is_smoke=True))
        with self.assertRaises(GateFailure):
            sm.submit(self.root)
        self.assertEqual(sm.status(self.root)["rounds"], 0)
        self.trial("same", .69)
        with self.assertRaises(GateFailure):
            self.trial("same", .79)
        self.assertEqual(sm.status(self.root)["rounds"], 1)
        write(self.root, ledger.LOG, ledger.HEADER)
        with self.assertRaises(GateFailure):
            sm.transition(self.root)

    def test_s2_requires_approval_and_rechecks_method_and_pilot(self):
        self.start_s2()
        self.trial()
        with self.assertRaises(GateFailure):
            sm.transition(self.root)
        self.sign_fixture("S2")
        self.assertEqual(sm.status(self.root)["best_primary"], .74)
        self.method.write_bytes(b"# drift")
        with self.assertRaises(GateFailure):
            sm.transition(self.root)
        self.method.write_bytes(b"# original\n")
        write(self.root, sm.PILOT, read(self.root, sm.PILOT)+b" ")
        with self.assertRaises(GateFailure):
            sm.transition(self.root)

    def test_s3_pass_and_s4_blocked_until_publication_gates(self):
        self.start_s3()
        self.assertEqual(sm.submit(self.root)["current_stage"], STAGES[4])
        with self.assertRaises(GateFailure):
            sm.transition(self.root)
        s = load(self.root, sm.STATE)
        self.assertEqual([e["gate"] for e in s["history"]], [f"G{i} PASS" for i in range(4)])
        self.assertEqual(s["current_stage"], STAGES[4])

    def test_preloaded_judge_evidence_blocks_s2(self):
        self.start_s2()
        write(self.root, sm.JUDGE, matrix(self.lock)[2])
        with self.assertRaises(GateFailure):
            sm.advance(self.root)
        with self.assertRaises(GateFailure):
            self.trial()
        self.assertEqual(load(self.root, sm.STATE)["rounds"], 0)

    def test_accepted_matrix_is_frozen(self):
        self.start_s3()
        sm.submit(self.root)
        write(self.root, sm.FULL, read(self.root, sm.FULL)+b" ")
        with self.assertRaisesRegex(GateFailure, "matrix changed"):
            sm.advance(self.root)

    def test_failed_judge_cannot_be_replaced(self):
        self.start_s3()
        valid = read(self.root, sm.JUDGE)
        write(self.root, sm.JUDGE, {"runs": []})
        with self.assertRaises(GateFailure):
            sm.submit(self.root)
        write(self.root, sm.JUDGE, valid)
        with self.assertRaises(GateFailure):
            sm.transition(self.root)
        self.assertEqual(sm.status(self.root)["current_stage"], STAGES[3])
