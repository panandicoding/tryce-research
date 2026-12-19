"""End-to-end HTTP jobs, real WASI when installed, and mocked remote transports."""
import io
import json
import threading
import time
import unittest
import urllib.error
import zipfile
from pathlib import Path
from unittest.mock import patch

import atlas
import agent_compute as compute
import agent_methods as methods
import test_workspace

LITE=dict(topic="Retrieval",engine="retrieval",compute="cpu",expected="文献检索基准")
FULL=dict(topic="Regression",engine="writer",compute="cpu",expected="model",modelConsent=True)
SCORER="""def evaluate(seed,data,device):
    import numpy as np
    x = np.asarray([float(i['x']) for i in data])
    y = np.asarray([float(i['y']) for i in data])
    return np.mean((predict(x)-y)**2)
"""
PREDICT="def predict(x):\n    return x * "


def papers(queries,limit):
    return [dict(title=k+" retrieval",abstract="We investigate the "+k+" retrieval task.",origin="fixture")
            for k in ("paper","book","news","author","report")],[],1


class AgentTests(unittest.TestCase):
    setUp=test_workspace.ProjectServer.setUp
    call=test_workspace.ProjectServer.call

    def start(self,opts=LITE,search=papers):
        self.app.agent.search=search
        self.job=self.call("agent",opts)["id"]

    def settled(self,expected="paused"):
        deadline=time.monotonic()+65
        while time.monotonic()<deadline:
            with self.app.lock:
                if self.job not in self.app.agent.live:
                    break
            time.sleep(.01)
        p=self.call("projects/"+self.job)
        a=p["agent"]
        self.assertEqual(a["status"],expected,(a["stage"],a.get("error"),a["errors"][-1:]))
        return p

    def act(self,op,**opts):
        rev=self.app.workspace.get(self.job)["rev"]
        return self.call("agent/"+self.job+"/"+op,{"rev":rev}|opts)

    def test_lite_package_and_history(self):
        self.start()
        p=self.settled("complete")
        a=p["agent"]
        self.assertEqual((len(a["trials"]),a["calls"],len(p["figures"])),(3,[],1))
        self.assertNotIn("data",a)
        self.assertEqual(a["rows"],5)
        self.assertEqual(self.call("agent")[0]["id"],self.job)
        self.assertTrue(all(x["zh"] and x["en"] for x in p["sections"]))
        with zipfile.ZipFile(io.BytesIO(self.call("projects/"+self.job+"/zip"))) as z:
            self.assertIn("agent/record.json",z.namelist())
            self.assertEqual(len(json.loads(z.read("agent/data.json"))),5)
            for i in range(1,4):
                src=z.read(f"agent/R{i}.py")
                compile(src,"round","exec")
                self.assertIn(b"def evaluate",src)
        self.assertEqual(self.p,self.call(self.url))

    def test_intervention_manual_copy_and_early_finish(self):
        self.start(LITE|dict(gates=["search","decide","write"]))
        p=self.settled()
        self.assertEqual(p["agent"]["stage"],"idea")
        with self.assertRaises(urllib.error.HTTPError):
            self.act("apply",rev=p["rev"]-1)
        with self.assertRaises(urllib.error.HTTPError):
            self.act("apply",selected=["S1"])
        self.act("step",selected=["S1","S2","S3","S4"])
        p=self.settled()
        self.assertEqual(p["agent"]["stage"],"design")
        self.act("resume",rounds=4)
        p=self.settled()
        self.assertEqual(p["agent"]["rows"],4)
        self.assertEqual(len(p["agent"]["trials"]),1)
        self.act("finish")
        p=self.settled()
        self.assertEqual(p["agent"]["stage"],"polish")
        self.call("projects/"+self.job+"/section",dict(rev=p["rev"],id="P2",zh="自写",en="Manual"))
        self.act("resume")
        p=self.settled("complete")
        self.assertEqual(p["sections"][1]["en"],"Manual")

    def test_pause_fences_inflight_and_stop(self):
        entered=threading.Event()
        release=threading.Event()
        def slow(*args,**kwargs):
            entered.set()
            release.wait(4)
            return papers(*args,**kwargs)
        self.start(search=slow)
        self.assertTrue(entered.wait(3))
        try:
            with self.assertRaises(urllib.error.HTTPError) as err:
                self.call("projects/"+self.job+"/terms",dict(rev=self.app.workspace.get(self.job)["rev"],terms="a=b"))
            self.assertEqual(err.exception.code,409)
            self.act("pause")
        finally:
            release.set()
        self.assertFalse(self.settled()["sources"])
        self.act("apply",query="adjusted")
        self.act("stop")
        self.assertEqual(self.settled("stopped")["agent"]["query"],"adjusted")
        with self.assertRaises(urllib.error.HTTPError):
            self.act("resume")

    def test_restart_pauses_without_resubmitting(self):
        with patch.object(self.app.agent,"launch"):
            self.start()
        new=atlas.Atlas(self.root/"test.db",{})
        try:
            self.assertFalse(new.agent.live)
            self.assertEqual(new.workspace.get(self.job)["agent"]["status"],"paused")
        finally:
            new.pool.shutdown()
            new.db.close()

    def test_change_gpu_requires_consent_and_freezes_after_baseline(self):
        self.app.agent.nodes["gpu"]=dict(kind="ssh",ready=True,name="GPU",host="private-host")
        self.app.agent.nodes["cpu"]["ready"]=True
        self.app.providers["writer"]=dict(model="model",ready=True)
        self.app.ask=lambda *args:(dict(query="regression",focus="study"),{})
        self.start(FULL|dict(gates=["search"]))
        self.settled()
        with self.assertRaises(urllib.error.HTTPError):
            self.act("apply",compute="gpu")
        item=self.act("apply",compute="gpu",remoteConsent=True)
        self.assertEqual(item["agent"]["kind"],"ssh")
        self.act("stop")
        self.start(LITE|dict(gates=["decide"]))
        self.settled()
        with self.assertRaises(urllib.error.HTTPError):
            self.act("apply",compute="gpu",remoteConsent=True)

    def test_invalid_budget_or_missing_consent(self):
        self.app.providers["writer"]=dict(model="model",ready=True)
        self.app.agent.nodes["gpu"]=dict(kind="ssh",ready=True,name="GPU",host="private-host")
        for opts in (LITE|dict(rounds=7),LITE|dict(timeout=1),LITE|dict(csv="x,y\n1,2"),
                     FULL|dict(compute="gpu"),FULL|dict(modelConsent=False),LITE|dict(expected="different")):
            with self.subTest(opts=opts),self.assertRaises(urllib.error.HTTPError):
                self.call("agent",opts)
        self.assertEqual(self.call("agent"),[])
        self.assertNotIn("private-host",str(self.app.agent.config()))

    def test_no_fake_evidence_and_resume(self):
        self.start(search=lambda *a,**k:([],[],0))
        p=self.settled("failed")
        self.assertFalse(p["ideas"])
        self.app.agent.search=papers
        self.act("resume",query="new query")
        self.assertEqual(self.settled("complete")["agent"]["query"],"new query")

    @unittest.skipUnless(compute.executors()["cpu"]["ready"],"Install requirements-agent.txt to exercise WASI")
    def test_generated_code_and_bilingual_edits(self):
        requests=[]
        self.app.providers["writer"]=dict(model="model",ready=True)
        def inference(profile,prompt,data):
            requests.append(data)
            if "one English academic" in prompt:
                answer=dict(query="regression models",focus="误差如何随权重变化")
            elif "falsifiable" in prompt:
                answer=dict(title="Weight",hypothesis="gain",alternative="null",plan="compare",metric="MSE",
                            gap="gap",sources=["S1"],readings=[dict(id="S1",quote="We investigate",finding="Finding")])
            elif "Design an executable" in prompt:
                answer=dict(name="Weight",method="linear",data="CSV",kind="csv",baseline="1x",change="slope",
                            criterion="lower",metric="MSE",direction="min")
            elif "complete runnable Python" in prompt:
                r=data["round"]
                expr={1:"1",2:"2",3:"3"}[r]
                if r==1 and not data["failure"]:
                    expr="bad_name"
                answer=dict(reason="change slope",code=PREDICT+expr+"\n\n"+(SCORER if r==1 else ""))
            elif "Edit the two" in prompt:
                answer=dict(zh=data["zh"]+"。",en=data["en"]+".")
                if "[E1]" in data["en"]:
                    answer["en"]+=" 987654"
            else:
                answer=dict(zh="观察 [S1]",en="Observed [S1]")
            return answer,dict(input=100,output=50)
        self.app.ask=inference
        self.start(FULL|dict(csv="x,y,private\n1,2,hidden-value\n2,4,something",synthetic=True))
        p=self.settled("complete")
        a=p["agent"]
        self.assertNotIn("hidden-value",json.dumps(requests))
        self.assertEqual(len(a["errors"]),1)
        self.assertIn("NameError",a["errors"][0]["error"])
        self.assertEqual([t["mean"] for t in a["trials"]],[2.5,0,2.5])
        self.assertEqual([t["kept"] for t in a["trials"]],[True,True,False])
        self.assertEqual(a["best"],2)
        self.assertEqual(p["sources"][0]["finding"],"Finding")
        self.assertTrue(p["experiments"][0]["synthetic"])
        self.assertIn("2.5 ± 0",p["sections"][4]["zh"])
        self.assertNotIn("987654",p["sections"][4]["en"])
        self.assertIn("Simulation study",p["sections"][4]["en"])
        self.assertEqual(len(p["sections"][2]["history"]),2)
        self.assertEqual(len([x for x in requests if "incumbent" in x][-1]["history"]),2)


class ExecutionTests(unittest.TestCase):
    def test_frozen_evaluator(self):
        full,ev=methods.study_program(PREDICT+"1\n\n"+SCORER)
        changed,_=methods.study_program(PREDICT+"2",ev)
        self.assertTrue(changed.endswith(ev))
        for code in (full.replace("np.mean","np.sum"),"print('x')\n"+full,"def f(:"):
            with self.assertRaises(ValueError):
                methods.study_program(code,ev)

    def test_invalid_results(self):
        for scores in ([],[True,1,2],[1,2,float("inf")],[0,0,"x"],[0]*4):
            with self.assertRaises(compute.TrialError):
                compute.validate(dict(scores=scores))

    def test_ssh_command_and_gpu_wrapper(self):
        cmd=compute.docker_args(dict(kind="ssh",host="research",image="torch:v1"),"tryce-test",50)
        for flag in ("-oStrictHostKeyChecking=yes","--network=none","--read-only","--gpus=all","--pull=never","timeout"):
            self.assertIn(flag,cmd)
        body=compute.program(PREDICT+"1\n"+SCORER,[],True)
        compile(body,"gpu","exec")
        self.assertIn("cuda.max_memory_allocated",body)
        self.assertIn("cuda.is_available",body)

    def test_kaggle_private_push_and_recovery(self):
        saved=[]
        pushes=[]
        def command(args,*extra,**kwargs):
            if args[1]=="quota":
                return 0,'[{"resource":"GPU","remaining":"10h"}]'
            if args[2]=="push":
                pushes.append(args)
                meta=json.loads((Path(args[4])/"kernel-metadata.json").read_text())
                self.assertTrue(meta["is_private"])
                self.assertFalse(meta["enable_internet"])
                self.assertEqual(meta["id"],saved[0]["id"])
                return 1,""
            if args[2]=="status":
                return 0,"KernelWorkerStatus.COMPLETE"
            if args[2]=="output":
                (Path(args[5])/"tryce-result.json").write_text('{"scores":[1,2,3],"device":"T4"}')
                return 0,""
            raise AssertionError()
        with patch.object(compute,"command",command):
            args=(dict(owner="example"),"code",threading.Event(),120)
            with self.assertRaises(ValueError):
                compute.kaggle(*args,None,saved.append)
            self.assertEqual(compute.kaggle(*args,saved[0],saved.append)["device"],"T4")
            self.assertEqual(len(pushes),1)

    def test_missing_gpu_and_failed_kaggle_do_not_trigger_repair(self):
        with patch.object(compute,"command",return_value=(125,"")) as cmd:
            with self.assertRaisesRegex(ValueError,"节点不可用") as exc:
                compute.container(dict(kind="cuda",image="torch:local"),"code",threading.Event(),60)
            self.assertNotIsInstance(exc.exception,compute.TrialError)
            self.assertEqual(cmd.call_count,1)
        with patch.object(compute,"command",return_value=(0,"KernelWorkerStatus.ERROR")) as cmd:
            item=dict(id="example/sample",hash=compute.hashlib.sha256(b"code").hexdigest())
            with self.assertRaises(compute.KaggleFailure):
                compute.kaggle(dict(owner="example"),"code",threading.Event(),60,item,self.fail)
            self.assertEqual(cmd.call_count,1)

    def test_codex_uses_stdin_and_ephemeral_workdir(self):
        def fake(argv,event,seconds,stdin,folder):
            self.assertIn("--ephemeral",argv)
            self.assertIn("read-only",argv)
            self.assertIn("--no-subagents",argv)
            self.assertNotIn("My project",str(argv))
            self.assertIn(b"My project",stdin)
            self.assertNotEqual(Path(folder),compute.ROOT)
            Path(argv[argv.index("--output-last-message")+1]).write_text('{"ok":true}')
            return 0,"status message"
        with patch.object(compute,"command",fake):
            self.assertTrue(compute.codex("test",dict(topic="My project"),threading.Event())["ok"])

    def test_quota_refusal(self):
        with patch.object(compute,"command",return_value=(0,'[{"resource":"GPU","remaining":"0h"}]')) as cmd:
            with self.assertRaises(ValueError):
                compute.kaggle(dict(owner="example"),"test",threading.Event(),60,None,self.fail)
            self.assertEqual(cmd.call_count,1)
