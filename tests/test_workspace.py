"""Offline end-to-end project and analysis tests. All providers are fixtures."""
import io
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

import atlas
import workspace
from analysis_tools import measure
from figures import chart

PAIR = 'id,y,a,b\n1,A,A,A\n2,B,B,C\n3,D,B,D\n4,D,B,C'
SWEEP = 'id,split,score,label\n1,dev,0.4,1\n2,dev,0.3,0\n3,test,0.45,0\n4,test,0.5,1'


class ResearchTools(unittest.TestCase):
    def test_small_error_bars_remain_visible(self):
        exp=measure("Round,Score\nR1,4.9\nR1,5.1\nR2,0.9\nR2,1.1","csv")
        svg=chart(exp,dict(kind="line",metric="loss",title="Results",axis="Round",zero=False,errors=True))
        ElementTree.fromstring(svg)
        self.assertIn("5 ± 0.141",svg)
        self.assertGreater(svg.rindex('stroke="#263e48"'),svg.rindex('r="4.4"'))

    def test_stats(self):
        x=measure("x,series,value\nb,z,2\nb,z,4\na,z,9","csv")
        self.assertEqual([g["x"] for g in x["points"]],["b","a"])
        c=x["points"][0]["cells"][0]
        self.assertEqual((c["n"],c["mean"]),(2,3))
        self.assertAlmostEqual(c["sd"],2**.5)
        self.assertIsNone(x["points"][1]["cells"][0]["sd"])

    def test_bad_rows_are_rejected(self):
        for raw in ("","a,a\n1,2","a,b\n2,","a,b\n3,NaN","x,series,value\n1,A,3\n2,B,5",
                    "a,b\n2,inf","a,b\n2,3,4","a,b\n2,1e25"):
            with self.subTest(raw=raw),self.assertRaises(ValueError):
                measure(raw,"csv")

    def test_pairs(self):
        record=measure(PAIR,"paired",tasks=[["test","y","a","b"]])
        pair=record["pairs"][0]
        self.assertEqual([pair[k] for k in ["both","lost","gained","neither"]],[1,1,1,1])
        for spec in ([],[["test","y","a","a"]],[["test","y","a","no"]]):
            with self.assertRaises(ValueError):
                measure(PAIR,"paired",tasks=spec)

    def test_dev_selection_is_independent_of_test(self):
        record=measure(SWEEP,"sweep",9)
        self.assertEqual(len(record["trace"]),9)
        self.assertEqual(record["test"]["threshold"],.4)
        self.assertEqual(record["test"]["baseline"],100)
        self.assertEqual(record["test"]["selected"],50)
        other=measure(SWEEP.replace("0.45,0","0.45,1"),"sweep",9)
        self.assertEqual(record["trace"],other["trace"])
        self.assertEqual(other["test"]["selected"],100)
        for v in (SWEEP.replace("3,test","1,test"),SWEEP.replace("test","dev"),SWEEP.replace("0.4,","-1,")):
            with self.assertRaises(ValueError):
                measure(v,"sweep",9)

    def test_figure_types_are_safe_xml(self):
        e=measure('x,<script>\nA&1,-1\nA&1,-2\nB,2',"csv")
        for kind in ("bar","dot","line"):
            f=dict(kind=kind,errors=True,zero=True,title="a<b",axis="x",metric="F1 (%)")
            svg=chart(e,f)
            self.assertNotIn("<script>",svg)
            ElementTree.fromstring(svg)
            self.assertIn("SD=",svg)

    def test_bilingual_warning(self):
        self.assertEqual(workspace.consistency("准确率 30％ [S1]","Accuracy 30% [S1]","准确率 = accuracy"),[])
        self.assertEqual(len(workspace.consistency("可能 2% [S1]","accuracy 3% [S2]","准确率 = accuracy")),4)


class ProjectServer(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.app=atlas.Atlas(self.root/"test.db",{})
        self.addCleanup(self.app.db.close)
        self.addCleanup(self.app.pool.shutdown)
        self.http=atlas.serve(self.app,0)
        self.addCleanup(self.http.server_close)
        threading.Thread(target=self.http.serve_forever,args=(.02,),daemon=True).start()
        self.addCleanup(self.http.shutdown)
        self.base=f'http://127.0.0.1:{self.http.server_port}/api/'
        self.client=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.p=self.call("projects",dict(title="Demo",question="Research question"))
        self.url="projects/"+self.p["id"]

    def call(self,path,data=None,headers=None):
        req=urllib.request.Request(self.base+path,
                data=json.dumps(data).encode() if data is not None else None,
                headers={"Content-Type":"application/json",**(headers or {})})
        with self.client.open(req,timeout=4) as resp:
            return json.load(resp) if resp.headers.get_content_type()=="application/json" else resp.read()

    def update(self,action,**data):
        self.p=self.call(self.url+"/"+action,dict(rev=self.p["rev"],**data))
        return self.p

    def test_evidence_to_manuscript_package(self):
        self.assertFalse(self.p["demo"])
        self.assertFalse(self.p["sources"])
        self.update("idea",title="A",hypothesis="Position matters",plan="Control speed")
        self.update("measure",name="First",mode="csv",metric="F1",csv="x,A,B\n1,0.3,0.5\n1,0.5,0.7")
        self.update("idea",id="I1",title="B",hypothesis="Changed prediction")
        self.assertEqual(self.p["experiments"][0]["idea"]["title"],"A")
        self.assertNotIn("csv",self.p["experiments"][0])
        run=self.app.create(dict(mode="case"))
        self.wait_for(run["id"],"paused")
        self.app.control(run["id"],"continue",{"selected":["S1"]})
        self.wait_for(run["id"],"complete")
        self.update("attach",id=run["id"])
        self.assertEqual(self.p["sources"][0]["quote"],atlas.CASE_QUOTE)
        self.update("figure",exp="E1",kind="bar",title="A & B",axis="x",metric="F1",errors=True)
        first="观察 [S1] [E1] [F1]"
        self.update("section",id="P5",zh=first,en="Result [E1]")
        self.update("section",id="P5",zh=first+" [S999]",en="Result [E1]")
        self.assertEqual(self.p["sections"][4]["history"][-1]["zh"],first)
        self.assertTrue(any('S999' in i["text"] for i in self.p["checks"]))
        self.assertEqual(self.call(self.url),self.p)
        with zipfile.ZipFile(io.BytesIO(self.call(self.url+"/zip"))) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(z.read("figures/F1.svg"),self.call(self.url+"/F1.svg"))
            self.assertEqual(z.read("data/E1.csv"),self.call(self.url+"/E1.csv"))
            self.assertEqual(z.read("review.html"),self.call(self.url+"/reader"))
            self.assertIn(b'href="#E1"',z.read("review.html"))
            self.assertIn(b'en,zh,note',z.read("terms.csv"))
            self.assertIn(atlas.CASE_QUOTE,z.read("both.md").decode())
            self.assertIn("literature/"+run["id"]+".md",z.namelist())
            self.assertIn(b"@misc{S1",z.read("references.bib"))
        with patch("workspace.__file__",str(self.root/"workspace.py")):
            saved=self.call(self.url+"/archive",dict(rev=self.p["rev"]))
            self.assertTrue(zipfile.is_zipfile(saved["path"]))

    def wait_for(self,ident,status):
        import time
        for _ in range(200):
            if self.app.get(ident)["status"]==status and ident not in self.app.active:
                return
            time.sleep(.01)
        self.fail("Run failed to reach "+status)

    def test_stale_and_cross_site_writes_do_not_change_project(self):
        self.update("terms",terms="证据 = evidence")
        for rev,headers,expected in [(1,{},409),(2,{"Origin":"https://example.org"},403)]:
            with self.assertRaises(urllib.error.HTTPError) as exc:
                self.call(self.url+"/terms",{"rev":rev,"terms":""},headers)
            self.assertEqual(exc.exception.code,expected)
        self.assertEqual(self.p,self.call(self.url))

    def test_sweep_duplicate_guard(self):
        self.update("measure",mode="sweep",budget=9,csv=SWEEP,name="A")
        with self.assertRaises(urllib.error.HTTPError):
            self.update("measure",mode="sweep",budget=19,csv=SWEEP,name="B")
        self.assertEqual(self.p,self.call(self.url))

    def test_assist_review_and_profile_drift(self):
        self.app.providers["edit"]=dict(ready=True,provider="compatible",model="editor",key="secret-fixture")
        self.update("section",id="P1",zh="中文原稿",en="")
        d=dict(rev=self.p["rev"],task="en",profile="edit",model="editor",section="P1")
        with patch.object(self.app,"ask",return_value=({"zh":"ignored","en":"Draft","reason":"translate"},{})) as ask:
            reply=self.call(self.url+"/suggest",d)
            self.assertEqual(reply["zh"],"中文原稿")
            self.assertEqual(reply["en"],"Draft")
            self.assertEqual(self.p,self.call(self.url))
            self.app.providers["edit"]["model"]="other"
            with self.assertRaises(urllib.error.HTTPError):
                self.call(self.url+"/suggest",d)
            with self.assertRaises(urllib.error.HTTPError):
                self.call("runs",dict(mode="live",question="Research question",models={"review":"edit"},
                                      expected_models={"review":"editor"}))
            self.assertEqual(ask.call_count,1)

    def test_guard_private_output(self):
        self.app.providers["m"]=dict(ready=True,provider="compatible",model="model",key="secret-fixture")
        with patch.object(self.app,"ask",return_value=({"reason":"secret-fixture","zh":"ok","en":"ok"},{})):
            with self.assertRaises(urllib.error.HTTPError) as exc:
                self.call(self.url+"/suggest",dict(rev=self.p["rev"],task="draft",profile="m",model="model",section="P2"))
            self.assertNotIn(b"secret-fixture",exc.exception.read())
