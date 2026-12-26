"""Offline cloud transports. No actual credential, approval or cloud command is used."""
import base64
from copy import deepcopy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import warnings
import re
import threading
import unittest
from unittest.mock import Mock, patch
import zlib

import agent_compute as compute
from harness_core import GateFailure, canonical, digest, load, read, write, remote_worker
from harness_core import compute_adapters as ca, gates, ledger, model_proxy as proxy, state_machine as sm
from harness_core.eval_lock import inspect_eval
from harness_core.schemas import model_info, STAGES
from itertools import product
if __package__:
    from .test_harness_gates import Study, CONFIG, MODELS, BASELINES, TASKS
else:
    from test_harness_gates import Study, CONFIG, MODELS, BASELINES, TASKS


def unpack(source):
    blob = re.search(r"\nrun\('([A-Za-z0-9+/=]+)'\)", source)[1]
    return json.loads(zlib.decompress(base64.b64decode(blob)))


def gpu_output(spec, score=.65):
    return dict(fingerprint=spec["fingerprint"], dtype=spec["context"]["dtype"], device_names=[spec["gpu"]]*spec["count"], wall_seconds=8,
                peak_vram_gb=7.1, complete=True, convergence_warnings=0,
                rows=[dict(id=s["id"], prediction="mock", score=score, tokens=20, truncated=False,
                           latency_ms=25) for s in spec["samples"]])


def balances(daily="9.85", monthly="99.70"):
    return json.dumps([dict(period=p, used=u, remaining=r, total=t)
                       for p, u, r, t in [("Daily", "$0.15", daily, "$10.00"),
                                          ("Monthly", "$0.30", monthly, "$100.00")]])


class Transport:
    """Protocol fake at the subprocess boundary. Unknown commands are always errors."""
    def __init__(self):
        self.calls, self.packages, self.metadata, self.remote = [], [], [], {}
        self.score, self.failure, self.balance = .65, "", 100.0
        self.gpu_quota, self.proxy_quota = "45h", balances()
        self.fail_hook = None
        self.billing = 1000000
        self.n429 = 0
        self.batch_questions = {}

    def __call__(self, argv, event, seconds, stdin=b"", **kw):
        self.calls.append(argv)
        if argv[0] == ca.COLAB_CLI:
            command = argv[1]
            if command == self.failure:
                raise TimeoutError("private-test")
            if command == "usage":
                return 0, f"Current balance: {self.balance} compute units\nUsage rate: 0/hr\nActive assignments: 0"
            if command == "upload":
                self.packages.append(unpack(Path(argv[4]).read_text(encoding="utf8")))
            elif command == "exec":
                assert b"trial.py" in stdin
            elif command == "download":
                Path(argv[-1]).write_bytes(canonical(gpu_output(self.packages[-1], self.score)))
            elif command == "stop":
                self.balance -= .5
                assert not event.is_set()
            elif command != "new":
                raise AssertionError(command)
            return 0, ""
        if argv[:2] == ["kaggle", "benchmarks"]:
            if argv[2] == "quota":
                return 0, self.proxy_quota
            command, slug = argv[3:5]
            if command == "push":
                src = Path(argv[6]).read_text(encoding="ascii")
                compile(src, "mock_remote_task", "exec")
                assert "{input}" not in src
                self.batch_questions[slug] = json.loads(re.search(r"questions = (.+)", src)[1])
                self.remote[slug] = (re.search('identity="([a-f0-9]+)"', src)[1],
                                     int(re.search("question-([0-9]+)", src)[1]))
            elif command == "run":
                if self.n429 > 0:
                    self.n429 -= 1
                    return 1, "HTTP 403 reservation"
                if self.failure == "unknown":
                    self.failure = ""
                    raise TimeoutError()
            elif command == "download":
                identity, index = self.remote[slug]
                out = dict(identity=identity, answer="AB"[index%2], tokens=8, latency_ms=30,
                           nanodollars=self.billing)
                if self.failure == "parse":
                    out["answer"] = "?"
                batch = []
                for i, (turns, _) in enumerate(self.batch_questions[slug]):
                    label = "AB"[int(re.search(r"question-(\d+)", turns[0])[1])%2]
                    if self.failure == "parse":
                        label = "?"
                    batch.append(dict(out, index=i, answer=label, history=[label]*len(turns)))
                if self.failure == "partial":
                    batch.pop()
                Path(argv[-1], "tryce-answer.json").write_bytes(canonical(batch))
            else:
                raise AssertionError(command)
            return 0, ""
        if argv[:2] == ["kaggle", "quota"]:
            return 0, json.dumps([dict(resource="GPU", remaining=self.gpu_quota)])
        assert argv[:2] == ["kaggle", "kernels"]
        if argv[2] == "push":
            tmp = Path(argv[4])
            meta = load(tmp, "kernel-metadata.json")
            src = read(tmp, "trial.py").decode("utf8")
            compile(src, "remote_only", "exec")
            self.metadata.append(meta)
            self.packages.append(unpack(src))
            if self.failure == "busy":
                self.failure = ""
                return 1, "Kernel push error: maximum batch gpu session count of 2 reached"
            if self.failure == "uncertain":
                self.failure = ""
                raise TimeoutError()
            return 0, "successfully pushed "+meta["id"]
        if argv[2] == "status":
            return 0, "KernelWorkerStatus.COMPLETE"
        if argv[2] == "list":
            return 0, "ref,title,author\n"
        if argv[2] == "output":
            result = gpu_output(self.packages[-1], self.score)
            if self.fail_hook:
                self.fail_hook(result)
            Path(argv[5], "tryce-result.json").write_bytes(canonical(result))
            return 0, ""
        raise AssertionError(argv[2])


class Cloud(Study, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.transport = Transport()
        self.mock_command = self.enterContext(patch.object(compute, "command", side_effect=self.transport))
        self.event = Mock(spec=threading.Event)
        self.event.is_set.return_value = self.event.wait.return_value = False
        samples = [dict(id=f"item{i}", cluster_id=f"c{i%5}", input=f"question-{i}",
                        target="AB"[i%2], choices=["A", "B"]) for i in range(10)]
        data = b"".join(canonical(r)+b"\n" for r in samples)
        config = deepcopy(CONFIG)
        config["dev_split"]["sha256"] = digest(data)
        config["cluster_unit"] = "dialogue_id"
        write(self.root, "eval_harness/config.json", config)
        write(self.root, "eval_harness/dev.jsonl", data)
        write(self.root, "eval_harness/runner.py", b"# remote mock only\n")
        write(self.root, "eval_harness/private-judge.jsonl", b"PRIVATE JUDGE\n")
        self.lock = inspect_eval(self.root)
        self.job = dict(run_id="base0", method_name=BASELINES[0], model_id=MODELS[0], benchmark=TASKS[0],
                        git_commit="abcdef0", dtype="float16", estimated_seconds=300, estimated_usd=0,
                        timeout_seconds=3600, owner="fixture")

    def begin(self, proxy_mode=False):
        if proxy_mode:
            self.t["planned_models"][0] = "gpt-6.1"
            self.t["kill_criteria"]["primary_metric"] = "accuracy"
            write(self.root, sm.TOPIC, self.t)
            write(self.root, "method/prompt.txt", b"One choice only. {input}")
            self.job.update(model_id="gpt-6.1", dtype="api", max_usd=.5, max_request_usd=.05, estimated_usd=.2)
        self.sign_fixture("S0")
        sm.transition(self.root)

    def trial_remote(self, backend=ca.KAGGLE, n=8):
        write(self.root, "trial.json", self.job)
        with patch.object(ca, "_authorize"):
            return ca.run_trial(self.root, backend, "mock", n, event=self.event)

    def receipt(self):
        return load(self.root, sm.RECEIPT)

    def test_authorization_required_before_any_cloud_command(self):
        self.begin()
        write(self.root, "trial.json", self.job)
        with patch("sys.stdin.isatty", return_value=False), self.assertRaisesRegex(GateFailure, "interactive"):
            ca.run_trial(self.root, ca.KAGGLE, "mock")
        self.mock_command.assert_not_called()

    def test_thresholds_and_preflight_range(self):
        self.assertFalse(ca.needs_preflight(1200, 1))
        self.assertTrue(ca.needs_preflight(1200.1, 0))
        self.assertTrue(ca.needs_preflight(1, 1.001))
        self.begin()
        for n in (4, 11, True):
            with self.assertRaises(GateFailure):
                self.trial_remote(n=n)
        self.mock_command.assert_not_called()

    def test_kaggle_preflight_batches_pins_and_measured_receipt(self):
        self.begin()
        self.job.update(estimated_seconds=1500, timeout_seconds=43200, enable_internet=True,
                        dataset_sources=["fixture/public"], hf_sources=[
                            dict(repo_type="model", repo_id="fixture/model", revision="a"*40)])
        self.trial_remote()
        self.assertEqual([len(p["samples"]) for p in self.transport.packages], [8, 2])
        self.assertEqual(len({s["id"] for p in self.transport.packages for s in p["samples"]}), 10)
        package = self.transport.packages[0]
        self.assertIn("method/router.py", package["files"])
        self.assertIn("eval_harness/runner.py", package["files"])
        self.assertNotIn("eval_harness/private-judge.jsonl", package["files"])
        self.assertNotIn("eval_harness/config.json", package["files"])
        self.assertEqual(package["count"], 2)
        self.assertEqual(package["context"]["device_map"], "auto")
        self.assertTrue(all(m["is_private"] and m["enable_internet"] for m in self.transport.metadata))
        self.assertEqual(self.transport.metadata[0]["dataset_sources"], ["fixture/public"])
        pushes = [c for c in self.transport.calls if c[2] == "push"]
        self.assertEqual(pushes[0][-4:], ["--timeout","1200","--accelerator","NvidiaTeslaT4"])
        r = self.receipt()
        self.assertEqual(r["hardware"]["device_count"], 2)
        self.assertEqual(r["n_total"], 10)
        self.assertEqual(r["cost"]["total_tokens"], 200)
        self.assertEqual(r["cluster_ci95"]["n_clusters"], 5)
        self.assertEqual(r["method_sha256"], ledger.method_digest(self.root))
        self.assertTrue(gates.check_sanity(r, self.t, self.lock))
        raw, = (self.root/sm.VERIFIED).glob("*.jsonl")
        self.assertEqual(digest(raw.read_bytes()), r["raw_predictions_sha256"])

    def test_kaggle_two_baselines_lock_and_s2_auto_ledger(self):
        self.begin()
        self.trial_remote()
        self.job.update(method_name=BASELINES[1], run_id="base1")
        self.transport.score = .70
        self.trial_remote()
        sm.lock_eval(self.root)
        sm.transition(self.root)
        self.job.update(method_name="Router", run_id="pilot1")
        self.transport.score = .69
        self.assertEqual(self.trial_remote()["G2"], "IN_PROGRESS")
        self.job.update(run_id="pilot2")
        self.transport.score = .76
        self.assertEqual(self.trial_remote()["G2"], "PASS")
        self.assertEqual(sm.status(self.root)["rounds"], 2)
        with self.assertRaises(GateFailure):
            sm.transition(self.root)
        self.assertIn(b"\tKEEP\t", read(self.root, ledger.LOG))
        before = len(self.transport.calls)
        with self.assertRaises(GateFailure):
            self.trial_remote()
        self.assertEqual(len(self.transport.calls), before)

    def test_unpinned_internet_precision_and_oversized_timeout_fail_before_submission(self):
        self.begin()
        original = self.job
        for change in (dict(enable_internet=True), dict(enable_internet=True, hf_sources=[
                           dict(repo_type="model", repo_id="x/y", revision="main")]),
                       dict(dtype="float32"), dict(dtype="bfloat16"), dict(timeout_seconds=43201),
                       dict(dataset_sources=["../local"]), dict(estimated_usd=-1)):
            self.job = {**original, **change}
            with self.subTest(change=change), self.assertRaises(GateFailure):
                self.trial_remote()
        self.mock_command.assert_not_called()

    def test_preflight_defects_prevent_remaining_batches(self):
        self.begin()
        self.job.update(estimated_seconds=1250)
        hooks = [lambda v: v.update(convergence_warnings=1), lambda v: v.update(device_names=["T4"]),
                 lambda v: v.update(dtype="bfloat16"), lambda v: v.update(peak_vram_gb=17), lambda v: v.update(complete=False),
                 lambda v: v["rows"][0].update(prediction=None, score=None),
                 lambda v: v["rows"][0].update(truncated=True),
                 lambda v: v["rows"][0].update(latency_ms=9999999),
                 lambda v: v["rows"].pop(), lambda v: v.update(fingerprint="0"*64)]
        for i, hook in enumerate(hooks):
            self.job.update(run_id=f"bad{i}")
            self.transport.fail_hook = hook
            with self.subTest(i=i), self.assertRaises(GateFailure):
                self.trial_remote()
            self.assertEqual(len(self.transport.packages), i+1)
            self.assertFalse((self.root/sm.RECEIPT).exists())

    def test_preflight_on_cost_and_resume_verified_batches(self):
        self.begin()
        self.job.update(estimated_usd=1.01, batch_size=3)
        def interrupt(result):
            if len(self.transport.packages) == 2:
                raise TimeoutError()
        self.transport.fail_hook = interrupt
        with self.assertRaises(GateFailure):
            self.trial_remote(n=5)
        self.transport.fail_hook = None
        self.trial_remote(n=5)
        self.assertEqual([len(p["samples"]) for p in self.transport.packages], [5, 3, 2])
        self.assertEqual(self.receipt()["n_total"], 10)

    def test_kaggle_busy_backoff_and_uncertain_resume(self):
        self.begin()
        self.transport.failure = "busy"
        self.trial_remote()
        self.assertEqual(len(self.transport.packages), 2)
        self.event.wait.assert_called()
        self.transport.failure = "uncertain"
        self.job.update(run_id="retry", method_name=BASELINES[1])
        with self.assertRaises(GateFailure):
            self.trial_remote()
        self.trial_remote()
        self.assertEqual(len(self.transport.packages), 3)

    def test_unconfirmed_missing_never_pushes_twice(self):
        self.begin()
        self.transport.failure = "uncertain"
        with self.assertRaises(GateFailure):
            self.trial_remote()
        with patch.object(compute, "command", return_value=(1,"HTTP 404")), \
                patch.object(compute, "verify_missing", side_effect=ValueError) as check, \
                self.assertRaises(GateFailure):
            self.trial_remote()
        check.assert_called_once()
        self.assertEqual(len(self.transport.packages), 1)

    def test_gpu_quota_and_hash_binding(self):
        self.begin()
        self.transport.gpu_quota = "0h"
        with self.assertRaises(GateFailure):
            self.trial_remote()
        self.job["estimated_seconds"] += 1
        with self.assertRaisesRegex(GateFailure, "bound to another"):
            self.trial_remote()
        self.assertFalse(self.transport.packages)

    def test_colab_upload_download_stop_and_usage(self):
        self.begin()
        self.trial_remote("colab_l4")
        calls = self.transport.calls
        self.assertEqual([c[1] for c in calls], ["usage","new","upload","exec","download","stop","usage"])
        self.assertTrue(all(c[0].endswith("colab.cmd") for c in calls))
        self.assertEqual(calls[1][-2:], ["--gpu","L4"])
        self.assertEqual(len({c[3] for c in calls[1:-1]}), 1)
        self.assertEqual(self.receipt()["cost"]["compute_units"], .5)
        self.assertEqual(self.receipt()["hardware"]["device_name"], "L4")

    def test_colab_releases_on_all_exception_paths_and_redacts(self):
        self.begin()
        self.job["gpu"] = "A100"
        for failure in ("new","upload","exec","download"):
            self.job["run_id"] = failure
            self.transport.failure = failure
            self.transport.calls.clear()
            with self.subTest(failure=failure), self.assertRaises(GateFailure) as exc:
                self.trial_remote(ca.COLAB)
            self.assertNotIn("private-test", str(exc.exception))
            self.assertEqual(sum(c[1]=="stop" for c in self.transport.calls), int(failure != "new"))
            self.assertFalse(list(self.root.rglob("active.json")))
            self.assertFalse((self.root/sm.RECEIPT).exists())

    def test_colab_stop_failure_blocks_second_allocation(self):
        self.begin()
        self.transport.failure = "stop"
        with self.assertRaises(GateFailure):
            self.trial_remote("colab_l4")
        with self.assertRaisesRegex(GateFailure, "unresolved"):
            self.trial_remote("colab_l4")
        self.assertEqual(sum(c[1]=="new" for c in self.transport.calls), 1)

    def test_proxy_daily_monthly_task_and_malformed_quota(self):
        self.begin(True)
        for q in (balances("0.01"), balances(monthly="0.01"), "[]", "bad json", balances("-1")):
            self.transport.proxy_quota = q
            with self.subTest(q=q), self.assertRaises(GateFailure):
                self.trial_remote(ca.PROXY)
        self.assertFalse(self.transport.remote)
        self.transport.calls.clear()
        self.job.update(max_usd=.01, run_id="too-expensive")
        with self.assertRaises(GateFailure):
            self.trial_remote(ca.PROXY)
        self.mock_command.assert_called()
        self.assertFalse(self.transport.calls)

    def test_proxy_403_reduces_concurrency_and_journals_usage(self):
        self.begin(True)
        self.job.update(concurrency=2)
        self.transport.n429 = 1
        self.trial_remote(ca.PROXY)
        self.event.wait.assert_called_once_with(2)
        self.assertGreater(sum(c[2]=="quota" for c in self.transport.calls), 5)
        self.assertEqual(self.receipt()["cost"]["usd"], .01)
        self.assertEqual(self.receipt()["metrics"]["accuracy"], 1)
        journal, = (self.root/"results/_pending").glob("*/calls.jsonl")
        self.assertEqual(len(journal.read_bytes().splitlines()), 10)
        self.assertEqual(len([c for c in self.transport.calls if c[3]=="run"]), 11)

    def test_proxy_uncertain_submission_is_download_only_on_resume(self):
        self.begin(True)
        self.transport.failure = "unknown"
        with self.assertRaises(GateFailure):
            self.trial_remote(ca.PROXY)
        self.trial_remote(ca.PROXY)
        self.assertEqual(sum(c[3]=="run" for c in self.transport.calls), 10)

    def test_proxy_invalid_preflight_stops_at_eight(self):
        self.begin(True)
        self.job.update(max_usd=2, estimated_usd=1.5)
        self.transport.failure = "parse"
        with self.assertRaises(GateFailure):
            self.trial_remote(ca.PROXY)
        self.assertEqual(len(self.transport.remote), 8)
        self.assertFalse((self.root/sm.RECEIPT).exists())

    def test_proxy_charge_above_reservation_stops_immediately(self):
        self.begin(True)
        self.transport.billing = 60000000
        with self.assertRaisesRegex(GateFailure, "ceiling"):
            self.trial_remote(ca.PROXY)
        self.assertEqual(len(self.transport.remote), 1)


    def test_worker_counts_runtime_warning_and_enforces_actual_device(self):
        class ConvergenceWarning(Warning):
            pass
        def fake_evaluate(row, ctx):
            warnings.warn("mock nonconvergence", ConvergenceWarning)
            return dict(dtype="float16", prediction="x", score=.7, tokens=9, truncated=False)
        cuda = Mock()
        cuda.device_count.return_value = 2
        cuda.get_device_name.return_value = "Tesla T4"
        cuda.max_memory_allocated.return_value = 7*1024**3
        spec = dict(context={"dtype":"float16"}, samples=[{"id":"one"}], files={"eval_harness/runner.py":""}, count=2,
                    fingerprint="fixture", gpu="T4", backend=ca.KAGGLE, hf_sources=[])
        # Only this fixed test double is imported. No project source executes locally.
        modules = {"torch":SimpleNamespace(cuda=cuda),
                   "eval_harness.runner":SimpleNamespace(evaluate=fake_evaluate)}
        work = self.root/"testworker"
        work.mkdir()
        with patch.dict(sys.modules, modules), patch.object(remote_worker, "Path", return_value=work), \
                patch.object(sys, "path", sys.path.copy()), patch.dict(remote_worker.os.environ):
            blob = base64.b64encode(zlib.compress(canonical(spec)))
            remote_worker.run(blob)
            result = load(work, "tryce-result.json")
            self.assertEqual(result["convergence_warnings"], 1)
            self.assertEqual(result["peak_vram_gb"], 7)
            cuda.device_count.return_value = 1
            with self.assertRaisesRegex(RuntimeError, "allocation"):
                remote_worker.run(blob)

    def test_colab_t4_fp32_small_model(self):
        self.job["model_id"] = self.t["planned_models"][0] = "Qwen3-4B"
        self.job.update(gpu="T4", dtype="float32")
        write(self.root, sm.TOPIC, self.t)
        self.begin()
        self.trial_remote(ca.COLAB)
        self.assertEqual(self.receipt()["dtype"], "float32")
        self.assertEqual(self.transport.calls[1][-1], "T4")

    def test_invalid_unit_dataset_or_method_before_submission(self):
        self.begin()
        cfg = load(self.root, "eval_harness/config.json")
        write(self.root, "eval_harness/config.json", dict(cfg, cluster_unit="translation"))
        with self.assertRaisesRegex(GateFailure, "cluster"):
            self.trial_remote()
        write(self.root, "eval_harness/config.json", cfg)
        write(self.root, "trial.json", self.job)
        with patch.object(ca, "_authorize", side_effect=lambda *a: self.method.write_bytes(b"changed")), \
                self.assertRaisesRegex(GateFailure, "changed during authorization"):
            ca.run_trial(self.root, ca.KAGGLE, "mock")
        write(self.root, "eval_harness/dev.jsonl", b"{}\n")
        with self.assertRaisesRegex(GateFailure, "development data"):
            self.trial_remote()
        self.mock_command.assert_not_called()

    def test_failed_journal_integrity_blocks_further_inference(self):
        self.begin(True)
        self.transport.billing = 60000000
        with self.assertRaises(GateFailure):
            self.trial_remote(ca.PROXY)
        journal, = (self.root/"results/_pending").glob("*/calls.jsonl")
        journal.write_bytes(journal.read_bytes().replace(b"60000000", b"1"))
        count = len(self.transport.calls)
        with self.assertRaisesRegex(GateFailure, "journal"):
            self.trial_remote(ca.PROXY)
        self.assertEqual(len(self.transport.calls), count)

    def test_s2_tampered_lock_blocks_before_command(self):
        self.start_s2()
        write(self.root, "eval_harness/runner.py", b"changed")
        self.job.update(method_name="Router",run_id="tamper")
        with self.assertRaisesRegex(GateFailure, "fingerprint"):
            self.trial_remote()
        self.mock_command.assert_not_called()

    def test_cli_timeout_ambiguity_never_blindly_restarts(self):
        self.begin(True)
        self.transport.n429 = 10
        with self.assertRaisesRegex(GateFailure, "retry limit"):
            self.trial_remote(ca.PROXY)
        self.assertEqual(self.event.wait.call_count, 4)
        self.assertFalse((self.root/sm.RECEIPT).exists())


    def test_colab_timeout_zero_retry_creation_and_usage_failure_unlock(self):
        self.begin()
        self.transport.failure = "new"
        with self.assertRaises(GateFailure):
            self.trial_remote("colab_l4")
        self.assertEqual([x[1] for x in self.transport.calls], ["usage", "new"])
        self.transport.failure = ""
        def usage_after_stop(argv, *args, **kw):
            if argv[1] == "usage" and self.transport.calls[-1][1] == "stop":
                raise TimeoutError()
            return self.transport(argv,*args,**kw)
        self.mock_command.side_effect = usage_after_stop
        with self.assertRaises(GateFailure):
            self.trial_remote("colab_l4")
        cmd, = [c for c in self.transport.calls if c[1]=="exec"]
        self.assertEqual(cmd[-2:], ["--timeout", "0"])
        self.assertFalse(list(self.root.rglob("active.json")))

    def test_grok_batch_and_multi_turn(self):
        self.assertEqual(model_info("grok-4.5-0708"), ("grok", None))
        self.begin(True)
        samples = [json.loads(line) for line in read(self.root,"eval_harness/dev.jsonl").splitlines()]
        for item in samples:
            item["input"] = [item["input"], "What was the earlier answer?"]
        data = b"".join(canonical(row)+b"\n" for row in samples)
        write(self.root,"eval_harness/dev.jsonl",data)
        cfg = load(self.root,"eval_harness/config.json")
        cfg["dev_split"]["sha256"] = digest(data)
        write(self.root,"eval_harness/config.json",cfg)
        self.job.update(batch_size=4, mode="open_ended")
        self.trial_remote(ca.PROXY)
        self.assertEqual(sorted(map(len, self.transport.batch_questions.values())), [2,4,4])
        self.assertTrue(all(len(item[0]) == 2 for b in self.transport.batch_questions.values() for item in b))
        self.assertEqual(self.receipt()["n_total"], 10)
        self.assertNotIn("class_distribution", self.receipt())

    def test_open_ended_f1_and_custom_wasi_runner(self):
        sample = dict(id="a",input=["memory", "recall"], target="one two")
        rows = {"a":dict(id="a",answer="one three",history=["ack","one three"])}
        j = dict(mode="open_ended",metric="f1",method_name="test",model_id="grok-4.5-0708",
                 benchmark="LoCoMo",split="dev")
        self.assertEqual(proxy._score(j,[sample],rows,None,self.event)[0]["score"], .5)
        scorer = ('def score(row, answer, ctx):\n'
                  '    return dict(prediction=answer, score=int(ctx["history"][0]=="ack"), truncated=False)')
        result = proxy._score(j,[sample],rows,scorer,threading.Event())
        self.assertEqual(result[0]["score"], 1)
        with self.assertRaises(GateFailure):
            proxy._score(j,[sample],rows,'def score(*args): return {"score":1}',threading.Event())

    def test_proxy_batch_partial_download_fails(self):
        self.begin(True)
        self.transport.failure = "partial"
        self.job.update(batch_size=5)
        with self.assertRaisesRegex(GateFailure,"incomplete proxy batch"):
            self.trial_remote(ca.PROXY)
        self.assertFalse((self.root/sm.RECEIPT).exists())

    def test_proxy_preflight_uses_wall_clock(self):
        self.begin(True)
        self.job.update(concurrency=2, batch_size=4, estimated_usd=1.1, max_usd=2, max_seconds_per_item=1)
        def slow_report(argv,*a,**kw):
            response = self.transport(argv,*a,**kw)
            if argv[2:4] == ["tasks","download"]:
                path = Path(argv[-1],"tryce-answer.json")
                records = json.loads(path.read_bytes())
                path.write_bytes(canonical([dict(r,latency_ms=5000) for r in records]))
            return response
        self.mock_command.side_effect = slow_report
        self.trial_remote(ca.PROXY)
        self.assertEqual(self.receipt()["cost"]["avg_latency_ms"], 5000)
        self.assertLess(self.receipt()["hardware"]["wall_seconds"], 50)

    def cloud_s3(self):
        data = read(self.root,"eval_harness/dev.jsonl").replace(b"question-",b"reserved-")
        config = load(self.root,"eval_harness/config.json")
        config["heldout_test_split"]["sha256"] = digest(data)
        write(self.root,"eval_harness/heldout.jsonl",data)
        write(self.root,"eval_harness/config.json",config)
        self.begin()
        self.trial_remote()
        self.job.update(method_name=BASELINES[1],run_id="base1")
        self.trial_remote()
        sm.lock_eval(self.root)
        sm.transition(self.root)
        self.job.update(method_name="Router",run_id="pilot0")
        self.transport.score = .8
        self.trial_remote()
        self.sign_fixture("S2")
        sm.transition(self.root)

    def matrix_run(self, target, method, model=0, task=0):
        self.job.update(method_name=method, target=target, model_id=MODELS[model],benchmark=TASKS[task],
                        run_id=f"{target}-{method}-{model}-{task}")
        return self.trial_remote()

    def test_cloud_full_ablation_and_paired_judge(self):
        self.cloud_s3()
        with self.assertRaises(GateFailure):
            self.matrix_run("heldout","Router")
        for i,j in product(range(2),repeat=2):
            for method in ["Router"]+BASELINES:
                self.matrix_run("full",method,i,j)
            for method in CONFIG["ablations"]:
                self.matrix_run("ablation",method,i,j)
        for method in ["Router"]+BASELINES:
            self.matrix_run("heldout",method)
        self.assertEqual(len(load(self.root,sm.JUDGE)["runs"]), 3)
        self.assertIn("reserved-",self.transport.packages[-1]["samples"][0]["input"])
        with self.assertRaises(GateFailure):
            self.matrix_run("heldout","Router")
        with self.assertRaises(GateFailure):
            self.matrix_run("full","Router")
        self.assertEqual(sm.submit(self.root)["current_stage"], STAGES[4])

    def test_s3_wrong_target_method_or_digest_blocks_before_cloud(self):
        self.cloud_s3()
        n = len(self.transport.calls)
        for target,arm in (("full","Other"),("ablation","Router"),("invalid","Router")):
            with self.assertRaises(GateFailure):
                self.matrix_run(target,arm)
        self.method.write_bytes(b"changed")
        with self.assertRaises(GateFailure):
            self.matrix_run("full","Router")
        self.assertEqual(len(self.transport.calls), n)


class ProcessBoundary(unittest.TestCase):
    def test_actual_subprocess_argv_suppresses_non_json_version_banner(self):
        with patch.object(compute.subprocess, "Popen") as popen:
            process = popen.return_value.__enter__.return_value
            process.returncode = 0
            compute.command(["kaggle","benchmarks","quota","--format","json"], threading.Event(), 1)
            self.assertEqual(popen.call_args.args[0][1:], ["-W","benchmarks","quota","--format","json"])

    def test_403_requires_explicit_reservation_redacts_other_errors(self):
        for message, result in ((b"403 not authorized: private-test", "benchmark CLI error"),
                                (b"403 maximum reservation reached", "HTTP 403 reservation")):
            def proc(*args, **kwargs):
                kwargs["stderr"].write(message)
                p = Mock(returncode=1)
                p.poll.return_value = 1
                from contextlib import nullcontext
                return nullcontext(p)
            with patch.object(compute.subprocess, "Popen", side_effect=proc):
                code, value = compute.command(["kaggle","benchmarks","tasks","run"],threading.Event(),1)
                self.assertEqual((code,value), (1,result))

    def test_nominal_quota_cannot_override_daily_or_monthly_spend(self):
        malformed = balances().replace('"$0.15"', '"$10.01"')
        with patch.object(compute,"command",return_value=(0,malformed)), self.assertRaises(GateFailure):
            proxy.quota(threading.Event())
