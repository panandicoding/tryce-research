from concurrent.futures import ThreadPoolExecutor
import json
import os
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

import atlas
import experiment as lab


class EngineTest(unittest.TestCase):
    def test_oracle_and_partitions(self):
        self.assertTrue(lab.inspect(10, 30, 9))
        self.assertFalse(lab.inspect(10, 30, 10))
        self.assertFalse(lab.inspect(-10, 30, 11))
        self.assertFalse(lab.inspect(-40, 30, 1))
        groups = set()
        for split in ("train", "dev", "holdout"):
            rows = lab.sample(split, 123, 256)
            self.assertEqual(sum(label for _, label in rows), 128)
            for (g, r, c, _), label in rows:
                self.assertNotIn((abs(g), r, c), groups)
                groups.add((abs(g), r, c))
                self.assertEqual(label, r - abs(g) > 2*c)

    def test_repeatable_bounded_adaptation(self):
        a = lab.search({})
        self.assertEqual(a, lab.search(lab.DEFAULTS))
        self.assertEqual(a["trials"][0]["correct"], 57)
        self.assertEqual(a["winner"], 5)
        incumbent = 0
        seen = set()
        for step, trial in enumerate(a["trials"]):
            key = lab.digest(trial["config"])
            self.assertNotIn(key, seen)
            seen.add(key)
            self.assertEqual(trial["correct"] + trial["missed"] + trial["false_inspect"], a["size"])
            if step:
                self.assertEqual(trial["parent"], incumbent)
                delta = trial["correct"] - a["trials"][incumbent]["correct"]
                self.assertEqual(trial["delta"], delta)
                self.assertEqual(trial["decision"], "keep" if delta > 0 else "discard")
                if delta > 0:
                    incumbent = step
        self.assertEqual(incumbent, a["winner"])
        self.assertEqual(len(lab.search({"budget": 12, "size": 32})["trials"]), 13)

    def test_validation_and_no_improvement(self):
        for params in ({"budget": 0}, {"budget": 13}, {"size": 63}, {"size": 258},
                       {"seed": -3}, {"size": 32.0}, {"seed": False}, {"custom": {}}, []):
            with self.assertRaises(ValueError):
                lab.search(params)
        with patch("experiment.evaluate", return_value={"correct": 32, "missed": 0, "false_inspect": 0}):
            run = lab.search({"size": 32, "budget": 12})
        self.assertEqual(run["winner"], 0)
        self.assertTrue(all(t["decision"] == "discard" for t in run["trials"][1:]))


def branch_job(left="ticket", right="scaled", **params):
    return {"mode": "branches", "branches": [{"name": "假设甲", "axis": left},
                                             {"name": "假设乙", "axis": right}], **params}


class BranchTest(unittest.TestCase):
    def test_common_rows_parent_and_per_item_comparison(self):
        with patch("experiment.evaluate", wraps=lab.evaluate) as score:
            run = lab.search(branch_job())
        self.assertEqual(score.call_count, 3)  # No repeated candidate fits for pairing.
        for invocation in score.call_args_list:
            self.assertIs(invocation.args[0], score.call_args_list[0].args[0])
            self.assertIs(invocation.args[1], score.call_args_list[0].args[1])
        serial = lab.search({"budget": 2})
        for key in ("dev_sha256", "train_sha256"):
            self.assertEqual(run[key], serial[key])
        self.assertEqual(run["trials"][0], serial["trials"][0])
        self.assertEqual([t["correct"] for t in run["trials"]], [57, 85, 80])
        self.assertEqual([t["delta"] for t in run["trials"]], [0, 28, 23])
        self.assertEqual(run["winner"], 1)
        self.assertEqual(run["budget"], 2)
        self.assertEqual([b["outcome"] for b in run["branches"]], ["selected", "improved"])
        self.assertEqual(run["comparison"], {"status":"complete", "left_only":11, "right_only":6,
                                              "both_correct":74, "both_wrong":5, "delta":5})
        for branch in run["branches"]:
            trial = run["trials"][branch["step"]]
            self.assertEqual((branch["allocated"], branch["spent"]), (1, 1))
            self.assertEqual(branch["stop_reason"], "budget_exhausted")
            self.assertEqual((branch["parent"], trial["parent"]), (0, 0))
            self.assertEqual(branch["before"], lab.BASE[branch["axis"]])
            self.assertNotEqual(branch["before"], branch["after"])
            self.assertEqual(trial["config"], lab.BASE | {branch["axis"]:branch["after"]})
        swapped = lab.search(branch_job("scaled","ticket"))
        self.assertEqual(swapped["winner"], 2)
        self.assertEqual(swapped["comparison"]["delta"], -5)
        self.assertEqual(swapped["comparison"]["left_only"], 6)

    def test_predeclared_ties_do_not_depend_on_order(self):
        for left, right in (("ticket","scaled"), ("scaled","ticket")):
            run = lab.search(branch_job(left, right, seed=0, size=32))
            self.assertEqual([t["correct"] for t in run["trials"]], [20,30,30])
            self.assertEqual(run["selection_reason"], "axis_priority")
            self.assertEqual(run["branches"][run["winner"] - 1]["axis"], "ticket")
            self.assertEqual(run["comparison"]["left_only"], 1)
            self.assertEqual(run["comparison"]["right_only"], 1)
        run = lab.search(branch_job("k", "metric", seed=1, size=32))
        self.assertEqual([t["correct"] for t in run["trials"]], [20,19,20])
        self.assertEqual([b["outcome"] for b in run["branches"]], ["worse","tie"])
        self.assertEqual(run["selection_reason"], "baseline")
        self.assertEqual(run["winner"], 0)

    def test_incomplete_branch_does_not_pollute_other_branch(self):
        evaluate = lab.evaluate
        def fail_ticket(training, dev, cfg, **kwargs):
            if not cfg["ticket"]:
                kwargs["hits"].append(True)
                cfg["k"] = 99
                raise RuntimeError("private-error-text")
            return evaluate(training, dev, cfg, **kwargs)
        with patch("experiment.evaluate", side_effect=fail_ticket) as fn:
            run = lab.search(branch_job())
        self.assertEqual(fn.call_count, 3)
        self.assertEqual(run["winner"], 2)
        self.assertEqual(run["trials"][2]["correct"], 80)
        self.assertEqual(run["trials"][1]["config"]["k"], 1)
        self.assertIsNone(run["trials"][1]["correct"])
        self.assertEqual(run["branches"][0]["spent"], 1)
        self.assertEqual(run["branches"][0]["stop_reason"], "evaluation_failed")
        self.assertNotIn("private-error-text", json.dumps(run))
        self.assertEqual(run["comparison"]["status"], "incomplete")
        self.assertTrue(all(v is None for k, v in run["comparison"].items() if k != "status"))

    def test_reject_invalid_branch_configuration_before_sampling(self):
        valid = branch_job()
        left, right = valid["branches"]
        invalid = [None, [], [left], [left,right,left], [left, []], [left, {"axis": "scaled"}],
                   [left, right | {"config": {}}], [left, right | {"axis": []}],
                   [left, right | {"name": left["name"]}], [left, right | {"name": 1}],
                   [left, right | {"name": "x"*41}], [left, right | {"name": "  "}],
                   [left, right | {"name": chr(0)}], [left, right | {"name": chr(0xd800)}],
                   [left | {"name":"Ａ"}, right | {"name":"a"}]]
        jobs = [valid | {"branches": v} for v in invalid]
        jobs += [branch_job("k","k"), branch_job("unknown"), branch_job(budget=3),
                 branch_job(budget=2.0), branch_job(mode="search"), branch_job(winner=0)]
        with patch("experiment.sample") as sample:
            for job in jobs:
                with self.subTest(job=job), self.assertRaises(ValueError):
                    lab.search(job)
            sample.assert_not_called()


class ApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "previous.sqlite3")
        old = sqlite3.connect(self.db)
        old.execute("CREATE TABLE runs (id TEXT PRIMARY KEY, updated TEXT, data TEXT)")
        old.execute("INSERT INTO runs VALUES ('legacy','previous',?)", (json.dumps({"status":"complete"}),))
        old.commit()
        old.close()
        self.a = atlas.Atlas(self.db, {})
        self.server = atlas.serve(self.a, 0)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.a.pool.shutdown()
        self.a.db.close()
        self.tmp.cleanup()

    def call(self, suffix="", data=None):
        req = urllib.request.Request(self.url + "/api/experiments" + suffix,
            data=json.dumps(data).encode() if data is not None else None,
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=5) as res:
            if suffix.endswith("/json"):
                self.assertIn("attachment",res.getheader("Content-Disposition"))
            return json.load(res)

    def test_branch_roundtrip_and_frozen_holdout(self):
        legacy = self.call("", {"budget":1, "size":32})
        self.assertNotIn("mode", legacy)
        with self.assertRaises(urllib.error.HTTPError) as err:
            self.call("", branch_job("ticket","ticket"))
        self.assertEqual(err.exception.code, 400)
        original = self.call("", branch_job())
        history = self.call()
        self.assertEqual([x["mode"] for x in history], ["branches", "search"])
        self.assertEqual(history[0]["branch_names"], ["假设甲", "假设乙"])
        self.assertEqual(self.call("/"+legacy["id"]), legacy)
        prefix = "/" + original["id"]
        self.assertEqual(self.call(prefix+"/json"), original)
        with self.assertRaises(urllib.error.HTTPError) as err:
            self.call(prefix+"/holdout", {"confirm":True,"winner":2})
        self.assertEqual(err.exception.code, 400)
        with patch("experiment.evaluate",wraps=lab.evaluate) as score:
            opened = self.call(prefix+"/holdout", {"confirm":True})
            self.assertEqual(self.call(prefix+"/holdout", {"confirm":True}), opened)
        self.assertEqual([c.args[2] for c in score.call_args_list],
                         [original["trials"][k]["config"] for k in (0, original["winner"])])
        self.assertNotIn("branches", opened["holdout"])
        self.assertEqual(opened | {"holdout":None}, original)
        self.assertEqual(self.call(prefix+"/json"), opened)
        reopened = atlas.Atlas(self.db,{})
        try:
            self.assertEqual(reopened.lab.get(original["id"]), opened)
            self.assertEqual(reopened.lab.get(legacy["id"]), legacy)
        finally:
            reopened.pool.shutdown()
            reopened.db.close()

    def test_branch_failures_are_not_zero_scores(self):
        evaluate = lab.evaluate
        def fail_candidates(training, dev, cfg, **kwargs):
            if cfg != lab.BASE:
                raise ValueError("sensitive exception detail")
            return evaluate(training, dev, cfg, **kwargs)
        with patch("experiment.evaluate", side_effect=fail_candidates):
            record = self.call("", branch_job(size=32))
        self.assertEqual(record["selection_reason"], "no_valid_branch")
        self.assertEqual([b["outcome"] for b in record["branches"]], ["failed","failed"])
        self.assertTrue(all(t["correct"] is None for t in record["trials"][1:]))
        self.assertEqual(self.call("/"+record["id"]), record)
        with patch("experiment.sample") as fn, self.assertRaises(urllib.error.HTTPError) as err:
            self.call("/"+record["id"]+"/holdout", {"confirm":True})
        self.assertEqual(err.exception.code, 400)
        fn.assert_not_called()
        with patch("experiment.evaluate", side_effect=RuntimeError("private")):
            with self.assertRaises(urllib.error.HTTPError) as err:
                self.call("", branch_job(size=32))
            self.assertEqual(err.exception.code, 400)
            self.assertNotIn(b"private",err.exception.read())
        self.assertEqual(len(self.call()), 1)

    def test_adaptive_search_gate_and_legacy_db(self):
        self.assertEqual(self.a.get("legacy"), {"status":"complete"})
        for file in ("/lab","/experiment.css","/experiment.js"):
            with urllib.request.urlopen(self.url+file,timeout=3) as r:
                self.assertTrue(r.read())
        with patch("experiment.sample", wraps=lab.sample) as samples:
            original = self.call("", {"size":32,"budget":3})
            prefix = "/" + original["id"]
            self.assertIsNone(original["holdout"])
            self.assertEqual(self.call(prefix+"/json"), original)
            salt = self.a.db.execute("SELECT salt FROM experiments").fetchone()[0]
            self.assertEqual(lab.digest(salt), original["commitment"])
            self.assertNotIn(salt, json.dumps([original,self.call(),self.call(prefix)]))
            for body in ({},{"confirm":1},{"confirm":True,"winner":1},{"confirm":False}):
                with self.assertRaises(urllib.error.HTTPError) as e:
                    self.call(prefix+"/holdout",body)
                self.assertEqual(e.exception.code, 400)
            self.assertEqual([c.args[0] for c in samples.call_args_list], ["train","dev"])
            with ThreadPoolExecutor(max_workers=4) as pool:
                records = list(pool.map(lambda _: self.call(prefix+"/holdout",{"confirm":True}),range(4)))
            self.assertEqual([c.args[0] for c in samples.call_args_list].count("holdout"), 1)
        opened = records[0]
        self.assertEqual(records, [opened]*4)
        self.assertEqual(opened | {"holdout":None}, original)
        self.assertEqual(opened["holdout"]["salt"], salt)
        self.assertEqual(self.call(prefix+"/json"), opened)
        self.assertTrue(self.call()[0]["revealed"])
        self.assertNotEqual(self.call("",{"size":32,"budget":3})["commitment"],original["commitment"])
        reopened = atlas.Atlas(self.db,{})
        try:
            self.assertEqual(reopened.lab.get(original["id"]), opened)
            self.assertEqual(reopened.get("legacy"), {"status":"complete"})
        finally:
            reopened.pool.shutdown()
            reopened.db.close()


if __name__ == "__main__":
    unittest.main()
