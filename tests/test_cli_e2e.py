"""CLI acceptance on disposable projects. Git, evidence gates and TeX are real, all services are offline."""
from contextlib import redirect_stderr, redirect_stdout
import csv
from io import BytesIO, StringIO
from itertools import product
import json
import os
from pathlib import Path
import re
import socket
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from pypdf import PdfReader

from harness_core import canonical, digest, load, read, write, cli, ledger
from harness_core import compute_adapters as ca, latex_pipeline as tex, literature as lit
from harness_core import redteam as rt, state_machine as sm
from harness_core.schemas import ARCHIVED, STAGES
if __package__:
    from . import test_compute_adapters as cloud, test_harness_gates as gate, test_latex_and_redteam as pub
else:
    import test_compute_adapters as cloud, test_harness_gates as gate, test_latex_and_redteam as pub


class Terminal(StringIO):
    def isatty(self):
        return True


class CliAcceptance(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(TemporaryDirectory())
        self.root = Path(tmp)/"private-study-751"
        self.topic = gate.topic()
        self.samples = {}
        self.runs = []
        self.expect = ""
        self.enterContext(patch("sys.stdin",Terminal()))
        self.enterContext(patch("getpass.getuser",return_value="private-operator-894"))
        self.enterContext(patch.dict(os.environ,{"GEMINI_API_KEY":"offline-review-fixture"}))
        self.enterContext(patch("builtins.input",side_effect=self.confirm))
        self.enterContext(patch.object(socket.socket,"connect",side_effect=AssertionError("network disabled")))
        self.enterContext(patch.object(ca.compute,"command",side_effect=AssertionError("cloud CLI disabled")))
        self.gpu = self.enterContext(patch.object(ca.compute,"kaggle",side_effect=self.transport))
        self.search = self.enterContext(patch.object(lit,"search",side_effect=[pub.papers(21,18),pub.papers(36,18)[17:]]))
        self.reviewer = self.enterContext(patch.object(rt,"_dispatch",side_effect=[pub.BLOCK,pub.PASS]))
        self.process = self.enterContext(patch.object(subprocess,"run",wraps=subprocess.run))

    def confirm(self,prompt):
        # Only the synthetic project can reach this simulated terminal.
        if self.expect == "RUN":
            match = re.search(r"(RUN kaggle_t4x2 [0-9a-f]{12}): $",prompt)
            self.assertIsNotNone(match)
            self.expect = ""
            return match[1]
        self.assertTrue(self.expect and self.expect in prompt)
        answer,self.expect = self.expect,""
        return answer

    def transport(self,profile,source,*args,**kwargs):
        batch = cloud.unpack(source)
        self.assertEqual(batch["context"]["run_id"],self.runs[-1])
        self.assertEqual(set(batch["files"]),{"method/__init__.py","method/router.py","eval_harness/runner.py"})
        self.assertEqual(len(batch["samples"]),8 if self.gpu.call_count%2 else 2)
        result = cloud.gpu_output(batch,self.score)
        for row in result["rows"]:
            row.update(tokens=self.tokens,prediction="private-prediction-987")
        return canonical(result)

    def check_state(self):
        raw = read(self.root,sm.STATE)
        self.assertEqual(read(self.root,".stage.sha256").decode(),digest(raw))
        s = sm._state(self.root)
        self.assertEqual(s,json.loads(raw))
        log = read(self.root,ledger.LOG)
        self.assertEqual(digest(log),s["ledger_sha256"])
        self.assertTrue(log.startswith(ledger.HEADER))
        self.entries = list(csv.DictReader(StringIO(log.decode()),delimiter="\t"))
        self.assertEqual(len(self.entries),s["rounds"]+int(s["current_stage"] == ARCHIVED))
        if s["rounds"]:
            self.assertEqual(s["pilot_sha256"],digest(read(self.root,sm.PILOT)))
            for row,run in zip(self.entries[:s["rounds"]],load(self.root,sm.PILOT)["runs"],strict=True):
                for key in ("run_id","method_sha256"):
                    self.assertEqual(row[key],run[key])
                self.assertEqual(float(row["primary"]),run["metrics"]["primary"])
                self.assertEqual(float(row["cost"]),run["cost"]["total_tokens"])
        for stage,approval in s["human_approvals"].items():
            self.assertEqual(approval["artifact_sha256"],digest(read(self.root,sm.APPROVAL_FILES[stage])))
        self.state = s

    def command(self,action,*args,exit_code=0):
        if action != "init":
            self.check_state()
        out,err = Terminal(),StringIO()
        with redirect_stdout(out),redirect_stderr(err):
            code = cli.main([action,str(self.root),*args])
        self.check_state()
        self.assertEqual(code,exit_code,(action,err.getvalue(),out.getvalue()[-300:]))
        self.assertFalse(self.expect,"expected a human confirmation challenge")
        return json.loads((err.getvalue() or out.getvalue()).splitlines()[-1])

    def approve(self,stage):
        sha = digest(read(self.root,sm.APPROVAL_FILES[stage]))
        self.expect = f"APPROVE {stage} {sha[:12]}"
        result = self.command("approve","--stage",stage,"--note","Reviewed disposable fixture")
        self.assertEqual(result,dict(approved=stage,artifact_sha256=sha))

    def step(self,index,action="transition"):
        result = self.command(action)
        self.assertEqual(self.state["current_stage"],STAGES[index])
        self.assertEqual(result["current_stage"],STAGES[index])
        self.assertEqual(self.state["history"][-1]["gate"],f"G{index-1} PASS")
        return result

    def trial(self,method,score,tokens=20,target=None,model=0,task=0,*,exit_code=0):
        self.score,self.tokens = score,tokens
        self.runs.append(f"private-run-{len(self.runs)+1}")
        job = dict(run_id=self.runs[-1],method_name=method,model_id=gate.MODELS[model],
                   benchmark=gate.TASKS[task],owner="offline_operator",dtype="float16",git_commit="cafe123",
                   estimated_seconds=1500,estimated_usd=0,timeout_seconds=3600)
        if target:
            job.update(target=target)
        write(self.root,"trial.json",job)
        self.expect = "RUN"
        result = self.command("run-trial","--backend",ca.KAGGLE,"--note","Mock upload only",exit_code=exit_code)
        self.assertEqual(self.gpu.call_count,2*len(self.runs))
        receipt = load(self.root,sm.RECEIPT)
        self.assertTrue(receipt["preflight_passed"])
        self.assertEqual(receipt["n_effective"],10)
        self.assertEqual(receipt["run_id"],self.runs[-1])
        self.assertAlmostEqual(receipt["metrics"]["primary"],score)
        return result

    def start(self):
        self.command("init","--venue",self.topic["target_venue"])
        write(self.root,sm.TOPIC,self.topic)
        write(self.root,"literature/anchors.json",self.topic["anchor_papers"])
        self.assertEqual(self.command("status",exit_code=1)["blocker"],"human approval required: S0")
        self.approve("S0")
        self.step(1)
        config = dict(gate.CONFIG,cluster_unit="dialogue_id")
        for name,key in (("dev","dev_split"),("heldout","heldout_test_split")):
            data = b"".join(canonical(dict(id=f"item{i}",cluster_id=f"c{i%5}",input=f"private-{name}-row-{i}",
                                           target="A",choices=["A","B"]))+b"\n" for i in range(10))
            self.samples[name] = data
            write(self.root,f"eval_harness/{name}.jsonl",data)
            config[key] = dict(config[key],sha256=digest(data))
        write(self.root,"eval_harness/config.json",config)
        write(self.root,"eval_harness/runner.py",
              b"from method.router import predict\n\ndef evaluate(row, ctx):\n"
              b"    answer = predict(row)\n    return dict(prediction=answer, score=float(answer == row['target']), "
              b"tokens=20, truncated=False)\n")
        self.method = "method/router.py"
        write(self.root,self.method,b"def predict(row):\n    return row['choices'][0]\n")
        inspected = self.command("inspect-eval")
        for method,score in zip(gate.BASELINES,(.65,.70)):
            self.trial(method,score)
        self.assertEqual(self.command("lock-eval")["sha256"],inspected["sha256"])
        self.step(2)
        self.original = read(self.root,self.method)
        self.command("advance")
        self.assertNotIn(config["heldout_test_split"]["id"],read(self.root,"CURRENT_TASK.md").decode())

    def pilot(self,score,tokens=20,*,kill=False):
        threshold = self.state["rounds"]+1
        candidate = (f"def predict(row):\n    older = len(row.get('history', [])) >= {threshold}\n"
                     "    return row['choices'][int(older)]\n").encode()
        ref = ledger.REPO+"/refs/heads/pilot"
        previous_commit = read(self.root,ref)
        previous = read(self.root,self.method)
        write(self.root,self.method,candidate)
        result = self.trial("Router",score,tokens,exit_code=int(kill))
        decision = self.entries[self.state["rounds"]-1]["decision"]
        self.assertEqual(read(self.root,self.method),candidate if decision=="KEEP" else previous)
        self.assertEqual(read(self.root,ref) != previous_commit,decision=="KEEP")
        self.assertEqual(self.state["incumbent_sha256"],ledger.method_digest(self.root))
        if not kill:
            self.assertEqual(result["decision"],decision)
        return result

    def matrix(self):
        arms = ["Router",*gate.BASELINES]
        for i,j in product(range(2),repeat=2):
            for name,score in zip(arms,(.76,.65,.70)):
                self.trial(name,score,20,"full",i,j)
            for name in gate.CONFIG["ablations"]:
                self.trial(name,.71,20,"ablation",i,j)
        for name,score in zip(arms,(.75,.64,.68)):
            self.trial(name,score,20,"heldout")
        self.assertEqual([len(load(self.root,p)["runs"]) for p in (sm.FULL,sm.ABLATION,sm.JUDGE)],[12,8,3])
        self.assertEqual([r["method_name"] for r in load(self.root,sm.JUDGE)["runs"]],arms)
        self.step(4,"submit")
        self.assertEqual(self.state["judge_sha256"],digest(read(self.root,sm.JUDGE)))
        self.assertEqual(len(self.state["used_judges"]),2)
        self.assertEqual(len(self.state["used_run_ids"]),27)

    def draft(self):
        result = self.command("literature","--query","retrieval","--source","crossref","--source","openalex")
        self.assertEqual(self.search.call_count,2)
        self.assertEqual((result["matched"],result["recent_top"]),(36,18))
        self.assertEqual({row["source"] for row in load(self.root,lit.RECORDS)},{"crossref","openalex"})
        self.command("init-paper")
        pub.manuscript(self.root)
        main = read(self.root,tex.MAIN).decode()
        for old,new in (
            ("State the research question and the supported finding.",
             "We test a memory router on simulated dialogues. The router ranks first in this controlled example."),
            ("Cite the relevant verified sources and explain the contribution.",
             "We study whether retrieval improves paired memory predictions under a fixed budget."),
            ("Describe the figure, units and uncertainty.","A single retrieval step from input to output."),
            ("State the protocol and independent sampling unit.",
             "We evaluate ten examples in five independent dialogue clusters per condition."),
            ("Interpret Table", "The router leads both comparators. See Table"),
            ("with numerical macros.",r"for its held-out F1 of \TryceMainRowAValue{}."),
            ("Specify the scope supported by the evidence.","The results describe simulated responses only."),
            ("State the reproduction procedure.","Use the included source and the reported cluster intervals.")):
            self.assertIn(old,main)
            main = main.replace(old,new)
        write(self.root,tex.MAIN,main.encode())
        self.command("render-tables")
        self.audit()

    def audit(self):
        before = self.process.call_count
        report = self.command("audit-paper")
        tools = [Path(c.args[0][0]).stem.lower() for c in self.process.call_args_list[before:]]
        self.assertEqual(tools,["pdflatex","bibtex","pdflatex","pdflatex"])
        self.assertEqual(report["gate"],"PASS")
        self.assertEqual(report["pdf_sha256"],digest(read(self.root,tex.PDF)))
        self.assertEqual(report["cited"],36)

    def review(self,n,expected):
        prep = self.command("redteam")
        self.assertFalse(prep["sent"])
        self.assertEqual(self.reviewer.call_count,n-1)
        packet = load(self.root,"reviews/preview.json")
        self.expect = "REVIEW "+digest(canonical(packet))[:12]
        result = self.command("redteam","--dispatch",exit_code=int(expected=="BLOCK"))
        self.assertEqual((result["round"],result["gate"]),(n,expected))
        self.assertEqual(self.reviewer.call_args.args,("gemini",pub.PROVIDERS,packet))
        self.assertEqual(self.state["redteam_rounds"],n)
        self.assertNotIn('"score":',canonical(load(self.root,rt._paths(n)[1])).decode())

    def check_archive(self,path):
        self.assertEqual(path,"exports/"+self.root.name+"_submission.zip")
        with ZipFile(self.root/path) as z:
            self.assertIsNone(z.testzip())
            manifest = json.loads(z.read("manifest.json"))
            self.assertEqual(sorted(z.namelist()),sorted([*manifest,"manifest.json"]))
            self.assertTrue({tex.PDF,tex.MAIN,lit.BIB,*tex.GENERATED,self.method,"eval_harness/runner.py"} <= manifest.keys())
            for name,checksum in manifest.items():
                self.assertEqual(digest(z.read(name)),checksum)
            for name in (tex.PDF,tex.MAIN,self.method,"eval_harness/runner.py",*tex.GENERATED):
                self.assertEqual(z.read(name),read(self.root,name))
            cfg = json.loads(z.read("eval_harness/config.json"))
            self.assertEqual((cfg["dev_split"],cfg["heldout_test_split"]),("development","heldout"))
            for src,label in ((sm.BASE,"baselines"),(sm.PILOT,"pilot"),(sm.FULL,"main"),
                              (sm.ABLATION,"ablations"),(sm.JUDGE,"heldout")):
                exported = json.loads(z.read("results/"+label+".json"))["runs"]
                for row,original in zip(exported,load(self.root,src)["runs"],strict=True):
                    self.assertEqual(row["metrics"],{"f1":original["metrics"]["f1"]})
                    self.assertEqual(row["cost"],original["cost"])
                    for k in ("model_id","method_name","benchmark","cluster_ci95","n_effective"):
                        self.assertEqual(row[k],original[k])
            doc = PdfReader(BytesIO(z.read(tex.PDF)),strict=True)
            visible = "\n".join(page.extract_text() for page in doc.pages)
            self.assertIn("Anonymous Authors",visible)
            self.assertIn("0.750000",visible)
            self.assertFalse((doc.metadata or {}).get("/Author"))
            self.assertNotRegex(visible,tex.INTERNAL)
            forbidden = [self.root.name,str(self.root),"private-operator-894","private-prediction-987",
                         "private-judge-901","private-heldout-row","private-dev-row","offline-review-fixture",
                         "cafe123",*self.runs,*[digest(x) for x in self.samples.values()],
                         "human_approvals","KILLED_ARCHIVED","S3_FULL_MATRIX","S2_KILLER_PILOT",
                         "raw_predictions_sha256","eval_lock_sha256","method_sha256","git_commit",'"run_id"']
            for name in z.namelist():
                self.assertNotRegex(name,r"(^/|\\|\.\.|:|^reviews/|^archive/|^\.|\.jsonl$|STAGE\.json|experiments\.tsv)")
                raw = z.read(name)
                for marker in forbidden:
                    self.assertFalse(marker.lower().encode() in raw.lower(),f"private binary marker in {name}")
                content = visible+str(doc.metadata) if name == tex.PDF else raw.decode()
                self.assertNotRegex(content,tex.LEAK)
                self.assertNotRegex(content,r"(?i)(?:api[_-]?key|password|access_token|client_secret)[\"']?\s*[:=]")
                for marker in forbidden:
                    self.assertFalse(marker.casefold() in (name+content).casefold(),f"private text marker in {name}")

    def test_cli_discard_keep_paired_judge_revision_and_anonymous_submission(self):
        self.start()
        self.assertEqual(self.pilot(.69)["G2"],"IN_PROGRESS")
        self.assertEqual(read(self.root,self.method),self.original)
        self.assertEqual(self.pilot(.76)["G2"],"PASS")
        self.assertEqual([r["decision"] for r in self.entries],["DISCARD","KEEP"])
        self.assertNotEqual(read(self.root,self.method),self.original)
        self.approve("S2")
        self.step(3)
        self.matrix()
        self.draft()
        self.step(5)
        write(self.root,rt.CONFIG,pub.PROVIDERS)
        self.review(1,"BLOCK")
        self.command("transition",exit_code=1)
        write(self.root,rt._paths(1)[2],b"[1] Restricted the claim to the paired simulated conditions.\n")
        write(self.root,tex.MAIN,read(self.root,tex.MAIN).replace(
            b"The router leads both comparators.",b"On these simulated pairs the router leads both comparators."))
        self.command("redteam",exit_code=1)
        self.audit()
        self.review(2,"PASS")
        self.approve("S5")
        result = self.step(6)
        self.assertEqual([e["to"] for e in self.state["history"]],list(STAGES[1:]))
        self.assertEqual(set(self.state["human_approvals"]),{"S0","S2","S5"})
        self.check_archive(result["bundle"])

    def test_cli_full_budget_kill_and_all_terminal_commands_refused(self):
        self.start()
        cap = self.topic["kill_criteria"]["max_pilot_rounds"]
        for i in range(cap):
            # Alternately below the gain floor or over the 1.15x cost cap despite a higher score.
            result = self.pilot(.81 if i%2 else .69,30 if i%2 else 20,kill=i==cap-1)
            if i<cap-1:
                self.assertEqual(result["G2"],"IN_PROGRESS")
        self.assertEqual(self.state["current_stage"],ARCHIVED)
        self.assertEqual([e["to"] for e in self.state["history"]],[STAGES[1],STAGES[2],ARCHIVED])
        self.assertEqual([r["decision"] for r in self.entries],["DISCARD"]*cap+["KILLED"])
        report = load(self.root,"kill_report.json")
        self.assertEqual((report["stage"],report["rounds"]),(STAGES[2],cap))
        self.assertEqual(len(report["decisions"]),cap)
        self.assertTrue(all(d["decision"]=="DISCARD" for d in report["decisions"]))
        self.assertGreater(float(report["decisions"][1]["gain"]),.04)
        self.assertGreater(report["decisions"][1]["cost"],200*1.15)
        self.assertEqual(report["pilot_sha256"],self.state["pilot_sha256"])
        def snapshot():
            return [read(self.root,f) for f in (sm.STATE,".stage.sha256",ledger.LOG,"kill_report.json",sm.PILOT)]
        frozen,calls = snapshot(),self.gpu.call_count
        for args in (("transition",),("submit",),("approve","--stage","S2","--note","post archive"),
                     ("unlock-eval","--reason","post archive"),("run-trial","--backend",ca.KAGGLE,"--note","post archive")):
            with self.subTest(action=args[0]):
                result = self.command(*args,exit_code=1)
                self.assertEqual(result,dict(gate="FAIL",blocker="terminal stage"))
                self.assertEqual(frozen,snapshot())
        self.assertEqual(self.gpu.call_count,calls)
        self.search.assert_not_called()
        self.reviewer.assert_not_called()
        self.assertFalse(any((self.root/p).exists() for p in (sm.FULL,sm.ABLATION,sm.JUDGE,tex.PDF)))
        self.assertFalse(list((self.root/"exports").iterdir()))
