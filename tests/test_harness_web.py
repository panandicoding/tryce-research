"""Loopback HTTP integration. Human confirmations and model replies only exist in disposable fixtures."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import atlas
from harness_core import ledger, load, read, write, writer
from harness_core import state_machine as sm, redteam as rt, latex_pipeline as tex
from harness_core.schemas import STAGES, ARCHIVED, VENUES
if __package__:
    from . import test_workspace as ws, test_harness_gates as gate, test_latex_and_redteam as pub
else:
    import test_workspace as ws, test_harness_gates as gate, test_latex_and_redteam as pub


class Web(unittest.TestCase):
    call = ws.ProjectServer.call

    def setUp(self):
        ws.ProjectServer.setUp(self)
        self.body = dict(topic="Study memory retrieval",venue="ACL2027",providers=pub.PROVIDERS)
        self.origin = {"Origin":self.base.split("/api/")[0]}
        self.open_study()

    def open_study(self,**kw):
        self.p = self.call("agent",self.body | kw)
        self.id = self.p["id"]
        self.url = "agent/"+self.id+"/"
        self.root = Path(self.p["harness"]["root"])

    def refresh(self):
        self.p = self.call("projects/"+self.id)
        return self.p["harness"]

    def post(self,action,**kw):
        self.p = self.call(self.url+action,dict(rev=self.p["rev"])|kw,self.origin)
        return self.p["harness"]

    def reject(self,action,code=400,**kw):
        with self.assertRaises(HTTPError) as exc:
            self.post(action,**kw)
        self.assertEqual(exc.exception.code,code,exc.exception.read())

    def sign(self,stage):
        prompt = f"APPROVE {stage} "+self.p["harness"]["artifact"]["sha256"][:12]
        with patch("getpass.getuser",return_value="fixture-human"):
            self.post("approve",stage=stage,note="Reviewed fixture",confirmation=prompt)

    def s1(self):
        self.post("save-topic",topic=gate.topic())
        self.sign("S0")
        self.post("transition")
        write(self.root,"eval_harness/config.json",gate.CONFIG)
        write(self.root,"eval_harness/model.py",b"raise AssertionError('must never execute')")
        self.lock = sm.inspect_eval(self.root)
        write(self.root,sm.BASE,gate.baselines(self.lock))
        self.refresh()

    def s2(self):
        self.s1()
        self.post("lock-eval")
        self.post("transition")

    def test_default_track_venue_theory_and_no_legacy_worker(self):
        cfg = self.call("config")["agent"]["harness"]
        self.assertEqual(set(cfg["venues"]),VENUES)
        self.assertEqual(cfg["stages"],[*STAGES,ARCHIVED])
        self.assertEqual(cfg["mandatory"],["S0","S2","S5"])
        self.assertEqual(self.p["harness"]["track"],"mainstream_app")
        self.assertTrue((self.root/"CURRENT_TASK.md").exists())
        self.assertFalse(self.app.agent.live)
        self.assertEqual(self.call("agent")[0]["stage"],STAGES[0])
        self.open_study(track="pure_theory",venue="COLT")
        self.assertEqual(self.refresh()["topic"]["contribution_type"],"theory")
        self.assertEqual(self.call(self.url+"status")["rev"],self.p["rev"])
        self.reject("resume",404)
        self.reject("transition")
        with self.assertRaises(HTTPError):
            self.call("projects/"+self.id+"/meta",dict(rev=1,question="bypass"))

    def test_explicit_legacy_and_unversioned_clients_cannot_enter_publication_gates(self):
        lite = dict(topic="Retrieval",engine="retrieval",compute="cpu",expected="文献检索基准")
        with patch.object(self.app.agent,"launch") as launch:
            for body in (lite,lite|dict(track="legacy_sandbox")):
                demo = self.call("agent",body)
                launch.assert_called_with(demo["id"])
                self.assertNotIn("harness",demo)
                self.assertEqual(demo["agent"]["track"],"legacy_sandbox")
                self.assertEqual(demo["agent"]["publication"],"NON_PUBLISHABLE")
                with self.assertRaises(HTTPError) as exc:
                    self.call("agent/"+demo["id"]+"/transition",dict(rev=demo["rev"]))
                self.assertEqual(exc.exception.code,404)

    def test_conflicting_or_missing_rev_wrong_stage_and_override_denied(self):
        for action in ("approve","lock-eval","redteam","audit-paper","kill","submit"):
            self.reject(action,409,rev=0)
            self.reject(action,409,rev=True)
            self.reject(action,409,rev=None)
            self.reject(action,force=True)
            self.reject(action)
        self.assertEqual(self.refresh()["current_stage"],STAGES[0])
        with writer(self.root):
            self.reject("advance")
        self.assertTrue(self.post("advance")["packet"])
        self.reject("advance",409,rev=1)

    def test_invalid_creation_no_credentials_or_client_paths(self):
        for kw in (dict(track="unknown"),dict(venue="arXiv"),dict(root="outside"),dict(topic="api_key=bad"),
                   dict(providers=pub.PROVIDERS|{"redteam_provider":"openai","redteam_model":"gpt-6"}),
                   dict(providers=pub.PROVIDERS|{"key":"private"})):
            with self.assertRaises(HTTPError):
                self.open_study(**kw)
        self.assertEqual(len(self.call("agent")),1)

    def test_nlp_token_terms_survive_create_save_and_read(self):
        self.open_study(topic="Token: A Survey with max_token=512")
        t = gate.topic()
        t["anchor_papers"][0]["title"] = "Token: A Survey of Secret: Sharing"
        t["plain_pitch"]["core_idea"] += " Set max_token=512."
        self.post("save-topic",topic=t)
        self.assertEqual(self.refresh()["topic"],t)
        self.assertEqual(self.p["question"],"Token: A Survey with max_token=512")
        self.assertEqual(self.call(self.url+"status")["harness"]["topic"],t)

    def test_explicit_and_opaque_credentials_blocked_before_storage(self):
        before = read(self.root,sm.TOPIC)
        for key in ("api_key","access_token","auth-token","refreshToken","client-secret","secret_key","password"):
            with self.subTest(key=key),self.assertRaises(HTTPError):
                self.open_study(topic=key+"=bad")
        for secret in ("sk-"+"x"*20,"github_pat_"+"a"*17,"ghp_"+"b"*18,"hf_"+"c"*19,
                       "Bearer "+"x"*8,"-----BEGIN RSA PRIVATE KEY-----",
                       "token: "+"d"*16,"secret="+"e"*17,'token: "'+"f"*16+'"'):
            with self.subTest(prefix=secret[:3]):
                t = gate.topic()
                t["anchor_papers"][0]["title"] = secret
                self.reject("save-topic",topic=t)
        self.assertEqual(read(self.root,sm.TOPIC),before)
        self.assertEqual(len(self.call("agent")),1)

    def test_destructive_actions_require_local_origin(self):
        for action in ("kill","unlock-eval","approve","redteam"):
            for headers in ({},{"Origin":"https://invalid.example"}):
                with self.subTest(action=action,headers=headers),self.assertRaises(HTTPError) as error:
                    self.call(self.url+action,dict(rev=self.p["rev"],dispatch=True),headers)
                self.assertEqual(error.exception.code,403)
        self.assertEqual(self.refresh()["current_stage"],STAGES[0])
        self.reject("save-response",response="[1] This stage has no review.")

    def test_approval_challenge_origin_and_external_artifact_invalidation(self):
        self.reject("save-topic",topic=gate.topic()|dict(anchor_papers=[]))
        self.post("save-topic",topic=gate.topic())
        with self.assertRaises(HTTPError) as exc:
            self.call(self.url+"approve",dict(rev=self.p["rev"],stage="S0"))
        self.assertEqual(exc.exception.code,403)
        self.reject("approve",stage="S0",note="checked",confirmation="yes")
        self.assertFalse(load(self.root,sm.STATE)["human_approvals"])
        self.sign("S0")
        self.assertEqual(self.refresh()["approvals"]["S0"],"signed")
        write(self.root,sm.TOPIC,read(self.root,sm.TOPIC)+b" ")
        self.reject("transition",409)
        self.assertEqual(self.refresh()["approvals"]["S0"],"invalid")
        self.reject("transition")
        self.sign("S0")
        self.assertEqual(self.post("transition")["current_stage"],STAGES[1])

    def test_lock_healthy_baselines_receipt_ledger_and_hidden_judge(self):
        self.s1()
        view = self.post("lock-eval")
        self.assertTrue(view["locked"])
        self.assertEqual([b["best"] for b in view["baselines"]],[False,True])
        self.post("transition")
        write(self.root,sm.RECEIPT,gate.receipt(self.lock)|dict(method_sha256=ledger.method_digest(self.root)))
        self.assertEqual(self.refresh()["receipt"]["gate"],"PASS")
        view = self.post("submit")
        self.assertIn("\tKEEP\t",view["ledger"][1])
        self.assertNotIn(gate.CONFIG["heldout_test_split"]["id"],json.dumps(self.p))
        self.reject("transition")
        self.sign("S2")
        self.assertEqual(self.post("transition")["current_stage"],STAGES[3])

    def test_cli_baseline_receipt_retained_at_pilot_entry(self):
        self.s1()
        write(self.root,sm.RECEIPT,load(self.root,sm.BASE)["runs"][-1])
        sm.lock_eval(self.root)
        sm.transition(self.root)
        panel = self.refresh()
        self.assertEqual(panel["receipt"]["stage"],STAGES[1])
        self.assertEqual(panel["receipt"]["gate"],"PASS")
        self.assertEqual(len(panel["baselines"]),2)
        write(self.root,sm.RECEIPT,load(self.root,sm.BASE)["runs"][0])
        self.assertEqual(self.refresh()["receipt"]["gate"],"FAIL")

    def test_bad_receipt_and_changed_eval_never_show_green(self):
        self.s2()
        write(self.root,sm.RECEIPT,gate.receipt(self.lock)|dict(parse_fails=6))
        self.assertEqual(self.refresh()["receipt"]["gate"],"FAIL")
        self.reject("submit")
        write(self.root,"eval_harness/model.py",b"# changed")
        self.assertFalse(self.refresh()["baselines"])
        self.reject("submit")
        self.assertEqual(len(self.refresh()["ledger"]),1)

    def test_archive_is_irreversible_and_persisted(self):
        self.reject("kill",reason="stop",confirmation="yes")
        view = self.post("kill",reason="stop",confirmation="KILL "+self.id[:8])
        self.assertEqual(view["current_stage"],ARCHIVED)
        self.assertEqual(self.refresh()["reason"],"stop")
        for action in ("advance","transition","submit","approve","unlock-eval"):
            self.reject(action)
        self.assertEqual(self.call("agent")[0]["stage"],ARCHIVED)

    def test_review_profile_secrets_stay_out_of_api_sqlite_and_files(self):
        profile = dict(id="local",model="qwen3:8b",name="Local",provider="ollama",ready=True,
                       kind="chat",key="fixture-sensitive",base="http://localhost:1234")
        self.app.providers["local"] = profile
        self.open_study(providers=pub.PROVIDERS|dict(redteam_provider="atlas:local",redteam_model=profile["model"]))
        for value in (self.call("config"),self.refresh(),self.app.workspace.get(self.id),load(self.root,rt.CONFIG)):
            self.assertNotIn(profile["key"],json.dumps(value))
            self.assertNotIn(profile["base"],json.dumps(value))

    def enter_review(self):
        self.s2()
        write(self.root,sm.RECEIPT,gate.receipt(self.lock)|dict(method_sha256=ledger.method_digest(self.root)))
        self.refresh()
        self.post("submit")
        self.sign("S2")
        self.post("transition")
        for name,bundle in zip((sm.FULL,sm.ABLATION,sm.JUDGE),gate.matrix(self.lock,ledger.method_digest(self.root))):
            write(self.root,name,bundle)
        self.refresh()
        self.post("submit")
        pub.collect(self.root)
        self.refresh()
        self.post("init-paper")
        pub.manuscript(self.root)
        self.refresh()
        self.post("render-tables")
        self.assertEqual(self.post("audit-paper")["gate"],"PASS")
        self.post("transition")
        self.reject("save-response",response="[1] Still no review to address.")

    def test_http_paper_audit_review_preview_confirm_and_blockers(self):
        self.enter_review()
        with patch.object(rt,"_dispatch",return_value=pub.BLOCK) as mock, \
                patch.dict(rt.os.environ,{"GEMINI_API_KEY":"fixture"}):
            review = self.post("redteam")["review"]
            self.reject("redteam",dispatch=True,confirmation="yes")
            mock.assert_not_called()
            self.assertFalse((self.root/"reviews/request_r1.json").exists())
            blocked = self.post("redteam",dispatch=True,confirmation="REVIEW "+review["preview_sha256"][:12])
            mock.assert_called_once()
        self.assertEqual(blocked["review"]["verdict"],"BLOCK")
        self.assertTrue(blocked["review"]["defects"])
        self.assertEqual(len(blocked["review"]["reasons"]),3)
        self.reject("transition")
        self.reject("redteam")

    def test_response_after_block_requires_all_defects_fresh_audit_and_preview(self):
        self.enter_review()
        path = "reviews/response_r1.md"
        first = pub.BLOCK["hard_defects"][0]
        block = dict(pub.BLOCK,hard_defects=[first,dict(first,location="Discussion",issue="Missing scope")])
        with patch.object(rt,"_dispatch",side_effect=[block,pub.PASS]) as mock, \
                patch.dict(rt.os.environ,{"GEMINI_API_KEY":"fixture"}):
            def review():
                sha = self.post("redteam")["review"]["preview_sha256"]
                return self.post("redteam",dispatch=True,confirmation="REVIEW "+sha[:12])["review"]
            self.assertEqual(review()["verdict"],"BLOCK")
            a,b = "[1] Reduced the scope of the interpretation.", "[2] Limited the claim to the observed tasks."
            for bad in (a,b+"\n"+a,a+"\n"+a,a+"\n[2] short",a+"\n[2] api_key=bad secret",
                        a+"\n"+b+"\n[3] Undeclared change"):
                self.reject("save-response",response=bad)
                self.assertFalse((self.root/path).exists())
            view = self.post("save-response",response=a+"\n"+b)
            self.assertEqual(view["review"]["responses"],[a[4:],b[4:]])
            self.assertEqual(read(self.root,path).decode().splitlines(),[a,b])
            self.reject("redteam")
            write(self.root,tex.MAIN,read(self.root,tex.MAIN).replace(b"Interpret Table",b"Compare Table"))
            self.refresh()
            self.reject("redteam")
            self.post("audit-paper")
            preview = self.post("redteam")["review"]["preview_sha256"]
            self.post("save-response",response=a+"\n"+b+" Revised.")
            self.reject("redteam",dispatch=True,confirmation="REVIEW "+preview[:12])
            self.assertEqual(review()["verdict"],"PASS")
            self.assertEqual(mock.call_count,2)
            self.assertEqual(mock.call_args.args[2]["previous"]["response"],a+"\n"+b+" Revised.")
            self.reject("save-response",response=a+"\n"+b)
            self.reject("redteam")
