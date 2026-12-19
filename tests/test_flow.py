"""Offline regression tests for full studies, surveys, scripts and final manuscripts."""
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest
import urllib.error
from unittest.mock import patch
from xml.etree import ElementTree
import zipfile

import training
import workspace
import test_workspace

ROOT = Path(__file__).resolve().parents[1]


class Training(unittest.TestCase):
    def test_search_does_not_select_on_test(self):
        a = training.train(training.SAMPLE,6)
        b = training.train(training.SAMPLE.replace("物流进度,物流","物流进度,退货"),6)
        self.assertEqual(a["trials"],b["trials"])
        self.assertEqual(a["holdout"]["winner"],b["holdout"]["winner"])
        self.assertNotEqual(a["holdout"]["selected"],b["holdout"]["selected"])
        self.assertEqual(len(a["predictions"]),4)
        self.assertEqual(len(a["trials"]),7)

    def test_training_refuses_leakage_and_invalid_inputs(self):
        for raw in (training.SAMPLE.replace("物流进度","退货申请"), training.SAMPLE.replace("11,test","1,test"),
                    training.SAMPLE.replace(",dev,",",test,"),training.SAMPLE.replace("物流进度,物流","物流进度,other")):
            with self.assertRaises(ValueError):
                training.train(raw,6)
        with self.assertRaises(ValueError):
            training.train(training.SAMPLE,100)


class Workflow(unittest.TestCase):
    setUp = test_workspace.ProjectServer.setUp
    call = test_workspace.ProjectServer.call
    update = test_workspace.ProjectServer.update

    def plan(self, mode="train"):
        self.update("idea",title="Initial",hypothesis="Prediction",plan="First method")
        self.update("protocol",name="Plan",mode=mode,method="Control",conditions="mean\nmedian",metric="MAE",
                    repeats=2,data="Synthetic",criterion="Repeat across seeds")
        self.update("idea",id="I1",title="Revised",hypothesis="Changed",plan="Another method")

    def test_old_projects_read_without_rewriting(self):
        old = self.app.workspace.get(self.p["id"])
        for key in ("route","tasks","protocols","venue","deadline"):
            old.pop(key)
        with self.app.db:
            self.app.workspace.store(old)
        self.assertEqual(self.call(self.url),self.p)
        self.update("task",text="Revise",target="write")
        self.assertTrue(any("Revise" in i["text"] for i in self.p["checks"]))
        self.update("toggle",id="T1")
        self.assertFalse(any("Revise" in i["text"] for i in self.p["checks"]))

    def test_survey_and_matrix(self):
        self.p=self.call("projects",dict(question="What methods exist?",route="survey"))
        self.url="projects/"+self.p["id"]
        self.assertEqual(self.p["title"],self.p["question"])
        self.assertEqual(self.p["sections"][4]["title"],"主题综合")
        self.assertFalse(any(i["page"] in ("idea","experiment","figure") for i in self.p["checks"]))
        self.update("source",title="Sample",quote="Source text")
        self.update("annotation",id="S1",theme="A",method="M",finding="F",manual="Do not overwrite")
        self.assertEqual(self.p["sources"][0]["quote"],"Source text")
        self.assertEqual(self.p["sources"][0]["method"],"M")
        self.assertIn(b"Thematic synthesis",self.call(self.url+"/en"))
        p=self.app.workspace.get(self.p["id"])
        p["sources"][0]["quote"]=""
        workspace.edit(p,"annotation",dict(id="S1",manual="New excerpt",locator="p. 2"),None)
        self.assertEqual(p["sources"][0]["quote"],"New excerpt")
        self.assertEqual(p["sources"][0]["locator"],"p. 2")
        self.assertIn("手动补录",p["sources"][0]["origin"])

    def test_protocol_training_plot_write_and_clean_paper(self):
        self.plan()
        self.update("section",id="P5",zh="保留原稿",en="Older draft")
        self.update("review",note="PRIVATE REVIEW")
        self.update("measure",name="Classify",mode="train",csv=training.SAMPLE,budget=6,protocol="D1",
                    note="PRIVATE NOTE",plot=True,write=True)
        e=self.p["experiments"][0]
        self.assertEqual(e["idea"]["title"],"Initial")
        self.assertTrue(e["synthetic"])
        s=self.p["sections"][4]
        self.assertIn("保留原稿",s["zh"])
        self.assertIn("[E1] [F1]",s["en"])
        self.assertEqual(s["history"][-1]["en"],"Older draft")
        self.assertEqual(self.p["figures"][0]["kind"],"bar")
        paper=self.call(self.url+"/paper.en").decode()
        self.assertNotIn("保留原稿",paper)
        self.assertNotIn("PRIVATE",paper)
        self.assertIn("<svg",paper)
        self.assertIn("1g/1",paper)
        self.assertIn("训练 n=6",self.call(self.url+"/reader").decode())
        with self.assertRaises(urllib.error.HTTPError):
            self.update("measure",name="Retry",mode="train",csv=training.SAMPLE,budget=9)
        self.assertEqual(self.p,self.call(self.url))

    def test_batch_is_atomic_and_reversible(self):
        self.update("batch",reason="Draft",entries=[dict(id="P2",zh="Introduction"),dict(id="P7",en="Notes")])
        with self.assertRaises(urllib.error.HTTPError):
            self.update("batch",reason="Bad",entries=[dict(id="P2",zh="Bad"),dict(id="P2",zh="Again")])
        self.assertEqual(self.p,self.call(self.url))
        self.update("batch",reason="Translation",entries=[dict(id="P2",zh="引言",en="Introduction")])
        self.assertEqual(self.p["sections"][1]["history"][-1]["zh"],"Introduction")

    def test_atomic_failure(self):
        self.update("section",id="P5",zh="x"*29999)
        with self.assertRaises(urllib.error.HTTPError):
            self.update("measure",mode="csv",name="Test",metric="Cost",csv="x,cost\n1,3",plot=True,write=True)
        self.assertEqual(self.p,self.call(self.url))

    def test_script_grid(self):
        self.plan("script")
        cmd=[sys.executable,str(ROOT/"run_study.py"),self.p["id"],"D1",str(ROOT/"examples"/"trial_example.py"),
             "--write","--port",str(self.http.server_port)]
        done=subprocess.run(cmd,capture_output=True,timeout=60)
        self.assertEqual(done.returncode,0,done.stderr)
        self.p=self.call(self.url)
        e=self.p["experiments"][0]
        self.assertTrue(e["synthetic"])
        self.assertEqual(e["rows"],4)
        self.assertEqual(e["idea"]["title"],"Initial")
        self.assertTrue(self.p["figures"][0]["errors"])
        self.assertIn("median",self.p["sections"][4]["en"])
        self.assertIn("mean",self.p["sections"][4]["en"])
        with self.assertRaises(urllib.error.HTTPError):
            self.update("measure",mode="script",protocol="D1",name="Bad",csv="condition,score\nmean,0")
        self.assertEqual(self.p,self.call(self.url))

    def test_word_uses_cited_sources_only(self):
        self.update("source",title="A & B",quote="PRIVATE")
        self.update("source",title="UNCITED",quote="PRIVATE")
        self.update("section",id="P4",zh="中文",en="English [S1]")
        data=self.call(self.url+"/docx",dict(lang="en",images={},rev=self.p["rev"]))
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for path in z.namelist():
                ElementTree.fromstring(z.read(path))
            xml=z.read("word/document.xml").decode()
            self.assertIn("A &amp; B",xml)
            for value in ("中文","PRIVATE","UNCITED"):
                self.assertNotIn(value,xml)

    def test_ai_review_omits_raw_data(self):
        self.update("measure",mode="csv",name="M",metric="Score",csv="t,x\n1,77")
        self.app.providers["m"]=dict(ready=True,model="test",key="fake-credential")
        reply={"issue":"A","revision":"B","test":"C"}
        with patch.object(self.app,"ask",return_value=(reply,{})) as ask:
            res=self.call(self.url+"/suggest",dict(rev=self.p["rev"],profile="m",model="test",task="critique"))
            self.assertEqual(res,reply)
            self.assertNotIn("t,x",json.dumps(ask.call_args.args[2]))
            self.assertEqual(self.call(self.url),self.p)
