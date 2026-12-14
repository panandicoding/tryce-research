"""The opt-in case is an editorial walkthrough, never a fresh search."""
import hashlib
import json
import os
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

import atlas


class PublicCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db_path = os.path.join(temp.name, "case.sqlite3")
        self.app = atlas.Atlas(self.db_path, {})
        self.addCleanup(self.app.db.close)
        self.addCleanup(self.app.pool.shutdown)
        self.http = atlas.serve(self.app, 0)
        self.addCleanup(self.http.server_close)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.addCleanup(self.http.shutdown)
        self.base = "http://127.0.0.1:" + str(self.http.server_port)

    def request(self, path, payload=None):
        data = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(self.base + path, data, {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=5) as response:
            return response.read().decode() if path.endswith("/md") else json.load(response)

    def wait(self, path, expected):
        for _ in range(300):
            st = self.request(path)
            if st["status"] == expected and st["id"] not in self.app.active:
                return st
            time.sleep(.01)
        self.fail(st["events"])

    @patch("atlas.model_request", side_effect=AssertionError("unexpected inference"))
    @patch("atlas.sources", side_effect=AssertionError("unexpected search"))
    @patch("atlas.request", side_effect=AssertionError("unexpected network"))
    def test_case_handoff_and_restart(self, request, sources, model_request):
        config = self.request("/api/config")
        self.assertEqual(config["case_question"], atlas.CASE_QUESTION)
        self.assertEqual(config["case_gap_check"], atlas.CASE_GAP_CHECK)
        for phrase in ("尚未执行", "同一中文临床问答数据集", "题目、模型、证据文本和上下文长度",
                       "开头、中间和结尾", "逐题配对", "准确率差", "置信区间"):
            self.assertIn(phrase, config["case_gap_check"])
        run = self.request("/api/runs", {"mode": "case", "gate": False,
            "question": "replace the question?", "models": {"review": "unconfigured"}})
        path = "/api/runs/" + run["id"]
        paused = self.wait(path, "paused")
        self.assertEqual(paused["case_id"], "lost-in-the-middle-v1")
        self.assertEqual(paused["question"], atlas.CASE_QUESTION)
        self.assertNotIn("report", paused)
        self.assertIn("来源选择尚待确认", self.request(path + "/md"))
        self.assertEqual(paused["provenance"]["versions"], [])
        for action, payload in [("continue", {"selected": []}), ("continue", {"selected": ["S2"]}),
                                ("resume", {})]:
            with self.assertRaises(urllib.error.HTTPError):
                self.request(path + "/" + action, payload)
        self.request(path + "/continue", {"selected": ["S1"]})
        st = self.wait(path, "complete")
        self.assertEqual(st["search_calls"], 0)
        self.assertEqual(st["usage"], [])
        self.assertEqual(st["synthesis"], "editorial")
        self.assertNotIn("case_gap_check", st)
        self.assertNotIn(atlas.CASE_GAP_CHECK, json.dumps(st, ensure_ascii=False))
        for boundary in (request, sources, model_request):
            boundary.assert_not_called()
        source, = st["sources"]
        self.assertEqual(source["url"], "https://aclanthology.org/2024.tacl-1.9/")
        self.assertEqual(source["doi"], "10.1162/tacl_a_00638")
        self.assertEqual(hashlib.sha256(source["abstract"].encode()).hexdigest(), "be87be20a6cc7dd909361f2518ed46cd6eba976376182e49b7f5326dac0efa97")
        self.assertLessEqual(len(source["abstract"].split()), 25)
        q1, q2 = st["coverage"]["rows"]
        self.assertEqual((q1["status"], q1["abstract_ids"]), ("available", ["S1"]))
        self.assertEqual((q2["status"], q2["abstract_ids"]), ("no_match", []))
        trace = st["provenance"]
        draft, revised = trace["versions"]
        self.assertEqual(trace["review"]["version"], draft["id"])
        self.assertEqual(revised["review_id"], trace["review"]["id"])
        self.assertIn("often", trace["review"]["issues"][0]["text"])
        self.assertEqual(trace["review"]["origin"], "editorial")
        self.assertEqual(trace["review"]["actor"]["status"], "not_called")
        for v in (draft, revised):
            self.assertEqual(v["origin"], "editorial")
            self.assertEqual(v["actor"]["status"], "not_called")
            self.assertEqual(v["report"]["claims"][0]["evidence"],
                             [{"id": "S1", "quote": source["abstract"]}])
        self.assertIn("一定", draft["report"]["claims"][0]["statement"])
        self.assertIn("往往", revised["report"]["claims"][0]["statement"])
        self.assertEqual(st["report"], revised["report"])
        self.assertEqual(st, self.request(path + "/json"))
        text = self.request(path + "/md")
        for expected in (st["case_notice"], st["case_id"], "S1", "Q2", q2["query"],
                         "v1.1", "v2.1", "R1", source["url"], source["abstract"], source["license"],
                         draft["report"]["claims"][0]["statement"], revised["report"]["claims"][0]["statement"]):
            self.assertIn(expected, text)
        self.assertNotIn("合成演示", text)
        # A recipient should be able to read through the decision before seeing
        # the superseded overclaim, without interpreting repeated status logs.
        landmarks = ["## 当前结论 · v2.1", revised["report"]["claims"][0]["statement"],
                     "## Q1 · S1 摘要原文", source["abstract"], "](" + source["url"] + ")",
                     source["locator"], "](https://doi.org/" + source["doi"] + ")",
                     "## Q2 · 尚未回答", q2["query"],
                     "不表示没有相关研究", "### 什么证据能回答 Q2？", config["case_gap_check"],
                     "## 为什么修订 · R1",
                     f'R1 评审的是初稿 {trace["review"]["version"]}，不是修订稿 {trace["current"]}。'
                     f'{draft["id"]}.1 和 {revised["id"]}.1 分别指两版的第 1 条主张。',
                     trace["review"]["issues"][0]["text"],
                     "\n---\n", "## 已撤回的初稿 · v1.1（非当前结论）",
                     draft["report"]["claims"][0]["statement"]]
        positions = [text.index(item) for item in landmarks]
        self.assertEqual(positions, sorted(positions))
        for item in landmarks:
            self.assertEqual(text.count(item), 1, item)
        self.assertEqual(self.request(path + "/json"), st)
        other = atlas.Atlas(self.db_path, {})
        try:
            self.assertEqual(other.get(run["id"]), st)
            self.assertEqual(atlas.markdown(other.get(run["id"])), text)
        finally:
            other.pool.shutdown()
            other.db.close()

    def test_unfinished_or_mismatched_handoff_never_advertises_draft(self):
        run = self.request("/api/runs", {"mode": "case"})
        path = "/api/runs/" + run["id"]
        paused = self.wait(path, "paused")
        paused_text = self.request(path + "/md")
        self.assertNotIn(atlas.CASE_QUOTE, paused_text)
        self.assertNotIn(atlas.CASE_GAP_CHECK, paused_text)
        self.request(path + "/continue", {"selected": ["S1"]})
        st = self.wait(path, "complete")
        draft = st["provenance"]["versions"][0]["report"]
        incomplete = paused | {"status": "interrupted", "stage": 4, "report": draft}
        partial_text = atlas.markdown(incomplete)
        self.assertNotIn(draft["claims"][0]["statement"], partial_text)
        self.assertIn("暂无可交付", partial_text)
        for invalid in ({"selected": []}, {"report": draft}, {"coverage": {}},
                        {"provenance": st["provenance"] | {"review": None}},
                        {"sources": [st["sources"][0] | {"url": "https://example.invalid/other"}]}):
            text = atlas.markdown(st | invalid)
            self.assertNotIn("## 当前结论", text)
            self.assertNotIn("R1 评审的是", text)
            self.assertNotIn("example.invalid", text)
            self.assertNotIn(atlas.CASE_GAP_CHECK, text)
            self.assertNotIn(draft["claims"][0]["statement"], text)
            self.assertIn("请核对 JSON", text)

    def test_unknown_case_and_missing_or_replaced_source(self):
        with self.assertRaises(urllib.error.HTTPError):
            self.request("/api/runs", {"mode": "case", "case_id": "not-a-case"})
        for batch in ([], [atlas.case_sources()[0] | {"abstract": "replaced excerpt"}]):
            for revised in (False, True):
                with self.assertRaises(ValueError):
                    atlas.case_report(batch, revised=revised)
