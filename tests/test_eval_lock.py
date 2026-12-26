"""Byte-level lock and Coach/Judge separation, with mocked stage evidence."""
import os
import unittest

from harness_core import GateFailure, load, read, write, gates, ledger, state_machine as sm
from harness_core.eval_lock import inspect_eval, verify_eval_lock
from harness_core.schemas import STAGES
if __package__:
    from .test_harness_gates import Study, CONFIG, baselines
else:
    from test_harness_gates import Study, CONFIG, baselines


class EvalLockTests(Study, unittest.TestCase):
    def test_manifest_is_sorted_includes_nested_source_excludes_cache(self):
        self.start_s1()
        self.assertEqual(sm.lock_eval(self.root)["sha256"], self.lock["sha256"])
        cache = self.root/"eval_harness/lib/__pycache__"
        cache.mkdir()
        (cache/"file.pyc").write_bytes(b"fixture")
        paths = [r["path"] for r in verify_eval_lock(self.root)["files"]]
        self.assertEqual(paths, ["config.json", "lib/eval.py"])

    def test_single_byte_edit_add_delete_rename_or_config_change_fails(self):
        self.start_s1()
        sm.lock_eval(self.root)
        folder = self.root/"eval_harness"
        src = folder/"lib/eval.py"
        original = src.read_bytes()
        src.write_bytes(original.replace(b"f", b"F"))
        with self.assertRaises(GateFailure):
            verify_eval_lock(self.root)
        src.unlink()
        with self.assertRaises(GateFailure):
            verify_eval_lock(self.root)
        src.write_bytes(original)
        other = folder/"extra.py"
        other.write_bytes(b"#extra")
        with self.assertRaises(GateFailure):
            verify_eval_lock(self.root)
        other.unlink()
        src.rename(other)
        with self.assertRaises(GateFailure):
            verify_eval_lock(self.root)
        other.rename(src)
        self.assertEqual(verify_eval_lock(self.root), self.lock)
        config = folder/"config.json"
        config.write_bytes(config.read_bytes()+b" ")
        with self.assertRaises(GateFailure):
            verify_eval_lock(self.root)

    def test_g1_split_ids_or_hashes_equal_or_absent_fail(self):
        self.start_s1()
        for dev, test in (("dev", "dev"), ("Dev", "dev"), ("dev", {"id": "DEV", "sha256": "2"*64}),
                          (CONFIG["dev_split"], {"id": "judge", "sha256": "1"*64}),
                          (CONFIG["dev_split"], {"id": "judge"}), ("dev", None)):
            bad = dict(dev_split=dev, heldout_test_split=test)
            write(self.root, "eval_harness/config.json", bad)
            with self.subTest(splits=bad), self.assertRaises(GateFailure):
                inspect_eval(self.root)
            with self.assertRaises(GateFailure):
                gates.check_g1(baselines(self.lock), self.t, {**self.lock, **bad})
            with self.assertRaises(GateFailure):
                sm.lock_eval(self.root)
            self.assertFalse((self.root/sm.LOCK).exists())
        self.assertEqual(sm.status(self.root)["current_stage"], STAGES[1])

    def test_unhealthy_or_missing_baseline_cannot_lock(self):
        self.start_s1()
        b = baselines(self.lock)
        b["runs"][0]["convergence_warnings"] = 1
        write(self.root, sm.BASE, b)
        with self.assertRaises(GateFailure):
            sm.lock_eval(self.root)
        (self.root/sm.BASE).unlink()
        with self.assertRaises(GateFailure):
            sm.lock_eval(self.root)
        self.assertFalse((self.root/sm.LOCK).exists())

    def test_replacing_lock_and_relocking_fail(self):
        self.start_s2()
        write(self.root, "eval_harness/lib/eval.py", b"# changed")
        write(self.root, sm.LOCK, inspect_eval(self.root))
        with self.assertRaises(GateFailure):
            verify_eval_lock(self.root)
        for fn in (sm.advance, sm.submit, sm.transition, sm.lock_eval):
            with self.subTest(fn=fn), self.assertRaises(GateFailure):
                fn(self.root)
        self.assertEqual(sm.status(self.root)["gate"], "FAIL")

    def test_baseline_tamper_fails_even_with_healthy_new_receipts(self):
        self.start_s2()
        write(self.root, sm.BASE, read(self.root, sm.BASE)+b" ")
        with self.assertRaises(GateFailure):
            self.trial()
        self.assertEqual(load(self.root, sm.STATE)["rounds"], 0)

    def test_s2_packet_whitelists_development_only(self):
        self.start_s2()
        sm.advance(self.root)
        packet = read(self.root, "CURRENT_TASK.md").decode()
        self.assertIn("dev", packet)
        for hidden in [*CONFIG["heldout_test_split"].values(), "heldout", "eval_lock.json", "eval_harness"]:
            self.assertNotIn(hidden, packet)
        self.assertFalse((self.root/sm.JUDGE).exists())

    def test_unlock_after_drift_resets_and_archives_all_previous_scores(self):
        self.start_s3()
        write(self.root, "eval_harness/lib/eval.py", b"# new evaluator")
        with self.assertRaises(GateFailure):
            sm.transition(self.root)
        with self.assertRaises(GateFailure):
            sm.unlock_eval(self.root, " ")
        sm.unlock_eval(self.root, "fix split ordering")
        s = load(self.root, sm.STATE)
        self.assertEqual(s["current_stage"], STAGES[1])
        self.assertEqual(s["history"][-1]["gate"], "RESET")
        self.assertEqual(set(s["human_approvals"]), {"S0"})
        self.assertEqual(s["rounds"], 0)
        self.assertEqual(read(self.root, ledger.LOG), ledger.HEADER)
        self.assertFalse(any((self.root/sm.VERIFIED).iterdir()))
        self.assertFalse((self.root/sm.LOCK).exists())
        saved, = (self.root/"archive").glob("reset-*")
        self.assertTrue((saved/"verified/s2_pilot.json").is_file())
        with self.assertRaises(GateFailure):
            sm.transition(self.root)
        fresh = baselines(inspect_eval(self.root))
        write(self.root, sm.BASE, fresh)
        with self.assertRaisesRegex(GateFailure, "already consumed"):
            sm.lock_eval(self.root)
        for r in fresh["runs"]:
            r["run_id"] += "-new"
        write(self.root, sm.BASE, fresh)
        sm.lock_eval(self.root)
        self.assertEqual(sm.transition(self.root)["current_stage"], STAGES[2])
        self.lock = inspect_eval(self.root)
        with self.assertRaisesRegex(GateFailure, "already consumed"):
            self.trial("r1")
        self.assertEqual(self.trial("r2")["G2"], "PASS")

    def test_reset_cannot_reuse_consumed_judge_even_under_new_id(self):
        self.start_s3()
        sm.submit(self.root)
        sm.unlock_eval(self.root, "reviewed scoring bug")
        config = load(self.root, "eval_harness/config.json")
        config["heldout_test_split"]["id"] = "renamed-judge"
        write(self.root, "eval_harness/config.json", config)
        write(self.root, sm.BASE, baselines(inspect_eval(self.root)))
        with self.assertRaisesRegex(GateFailure, "already submitted"):
            sm.lock_eval(self.root)
        self.assertFalse((self.root/sm.LOCK).exists())

    def test_hardlinked_evaluator_fails_closed(self):
        os.link(self.root/"eval_harness/lib/eval.py", self.root/"alias.py")
        with self.assertRaises(GateFailure):
            inspect_eval(self.root)
