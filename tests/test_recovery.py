"""Local HTTP fixtures only: no live model, paid call or external literature request."""
import json
from copy import deepcopy
import socket
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import atlas


class ReviewerRecovery(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)/"test.sqlite3"
        self.calls = []
        self.responses = []
        self.providers = {}
        for name in ("authors", "critic"):
            mock = ThreadingHTTPServer(("127.0.0.1",0), self.handler(name))
            self.launch(mock)
            self.addCleanup(self.close, mock)
            self.providers[name] = dict(id=name, provider="compatible", model=name+"-fixture",
                ready=True, name=name, kind="chat", key="fixture-only-key-"+name,
                base=f"http://127.0.0.1:{mock.server_port}/v1")
        self.papers = atlas.demo_sources()[:1]
        fixture = patch("atlas.sources",return_value=(self.papers,[],1))
        self.search = fixture.start()
        self.addCleanup(fixture.stop)
        self.open_app()
        self.addCleanup(self.close_app)

    @staticmethod
    def launch(server):
        threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.02},daemon=True).start()

    @staticmethod
    def close(server):
        server.shutdown()
        server.server_close()

    def open_app(self):
        self.app = atlas.Atlas(self.path, self.providers)
        self.web = atlas.serve(self.app,0)
        self.launch(self.web)

    def close_app(self):
        self.close(self.web)
        self.app.pool.shutdown(wait=True)
        self.app.db.close()

    def handler(self, name):
        case = self

        class Simulated(BaseHTTPRequestHandler):
            def log_message(self,*args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                case.calls.append((name,body["model"],self.path))
                if name=="critic":
                    response=case.responses.pop(0)
                    if response=="hold":
                        case.entered.set()
                        case.release.wait(3)
                        response={"issues":[]}
                    if response=="disconnect":
                        self.connection.shutdown(socket.SHUT_RDWR)
                        self.connection.close()
                        return
                    if response=="http_error":
                        self.send_error(503,"fixture-only-key-critic")
                        return
                else:
                    user=json.loads(body["messages"][-1]["content"])
                    if "sources" not in user:
                        response={"queries":["fixture"]}
                    else:
                        response={"claims":[dict(statement="edited" if "draft" in user else "original",
                            evidence=[dict(id="S1",quote=case.papers[0]["abstract"][:18])])]}
                raw=json.dumps(dict(choices=[dict(message=dict(content=json.dumps(response)))],
                                    model=name+"-returned")).encode()
                self.send_response(200)
                self.send_header("Content-Type","application/json")
                self.send_header("Content-Length",str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        return Simulated

    def api(self, suffix="", body=None):
        url=f"http://127.0.0.1:{self.web.server_port}/api/runs"+suffix
        req=urllib.request.Request(url, data=None if body is None else json.dumps(body).encode(),
                                  headers={"Content-Type":"application/json"})
        with urllib.request.urlopen(req, timeout=3) as res:
            return res.read().decode() if suffix.endswith("/md") else json.load(res)

    def launch_run(self):
        result=self.api("",dict(question="Fixture recovery",mode="live",gate=True,
                           models=dict(plan="authors",write="authors",review="critic")))
        self.runpath="/"+result["id"]
        self.wait("paused")
        self.api(self.runpath+"/continue",{"selected":["S1"]})

    def wait(self, status):
        for _ in range(300):
            st=self.api(self.runpath)
            if st["status"]==status and st["id"] not in self.app.active:
                return st
            time.sleep(.01)
        self.fail(f"expected {status}, got {st['status']}")

    def rejected(self, data):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self.api(self.runpath+"/resume",data)
        self.assertEqual(ctx.exception.code,400)

    def test_checkpoint_warning_precedes_draft_until_recovery(self):
        self.responses=["disconnect",{"issues":["Check the claim."]}]
        self.launch_run()
        before=self.wait("interrupted")
        md=self.api(self.runpath+"/md")
        self.assertTrue(md.startswith("# Fixture recovery\n\n**未完成报告 · 已中断**"))
        self.assertLess(md.index("仅供核对进度"),md.index("## 研究主张与引文"))
        self.assertLess(md.index("## 研究主张与引文"),md.index("original [S1]"))
        self.assertIn("- 最新保存稿（未完成）：v1",md)
        self.assertNotIn("- 当前报告：",md)
        self.assertEqual(self.api(self.runpath+"/json"),before)
        self.api(self.runpath+"/resume",{"retry_review":"C3"})
        after=self.wait("complete")
        final=self.api(self.runpath+"/md")
        self.assertTrue(final.startswith("# Fixture recovery\n\n**证据范围："))
        self.assertNotIn("未完成报告",final)
        self.assertIn("- 当前报告：v2",final)
        self.assertNotIn("最新保存稿（未完成）",final)
        self.assertIn("edited [S1]",final)
        self.assertEqual(self.api(self.runpath+"/json"),after)

    def test_disconnect_restart_then_confirm_across_two_mock_providers(self):
        self.responses=["disconnect",{"issues":["Check the claim."]}]
        self.launch_run()
        first=self.wait("interrupted")
        self.assertEqual(first["review_retry"],dict(call_id="C3",reason="unknown",
                                                   profile="critic",model="critic-fixture"))
        self.assertIsNone(first["provenance"]["review"])
        self.assertEqual(first["usage"][-1]["status"],"attempted")
        self.assertIn("可能重复计费",self.api(self.runpath+"/md"))
        self.close_app()
        self.open_app()
        self.rejected({})
        self.rejected({"retry_review":"C2"})
        self.providers["critic"]["model"]="different"
        self.rejected({"retry_review":"C3"})
        self.providers["critic"]["model"]="critic-fixture"
        self.assertEqual(len(self.calls),3)
        self.api(self.runpath+"/resume",{"retry_review":"C3"})
        recovered=self.wait("complete")
        self.rejected({"retry_review":"C3"})
        self.assertNotIn("review_retry",recovered)
        self.assertEqual([t[0] for t in self.calls],["authors","authors","critic","critic","authors"])
        self.assertTrue(all(model==name+"-fixture" and path=="/v1/chat/completions"
                            for name,model,path in self.calls))
        self.assertEqual(self.search.call_count,1)
        self.assertEqual([u["status"] for u in recovered["usage"]],["ok","ok","attempted","ok","ok"])
        self.assertEqual(recovered["provenance"]["review"]["actor"]["call_id"],"C4")
        self.assertEqual(recovered["provenance"]["current"],"v2")
        for key in ("plan","sources","selected","coverage"):
            self.assertEqual(recovered[key],first[key])
        self.assertEqual(recovered["provenance"]["versions"][0],first["provenance"]["versions"][0])
        exported=json.dumps(self.api(self.runpath+"/json"))+self.api(self.runpath+"/md")
        for secret in ("fixture-only-key-", "127.0.0.1:", atlas.SYS):
            self.assertNotIn(secret,exported)

    def test_empty_review_explained_only_for_matching_completed_model_call(self):
        self.responses=[{"issues":[]}]
        self.launch_run()
        st=self.wait("complete")
        notice="评审模型未提出意见，不代表已证实报告中的主张。"
        md=self.api(self.runpath+"/md")
        self.assertEqual(md.split("## 反方审查")[1].split("## 检索覆盖")[0].strip(),notice)
        self.assertEqual(self.api(self.runpath+"/json"),st)
        trace=st["provenance"]
        for change in ({"status":"interrupted"},{"mode":"demo"},{"mode":"case"},
                       {"provenance":None},{"review_retry":{}},{"models":{}},
                       {"review":["comment"]},{"usage":[]},
                       {"provenance":trace|{"review":trace["review"]|{"actor":atlas.actor()}}},
                       {"provenance":trace|{"current":"v2"}}):
            self.assertNotIn(notice,atlas.markdown(st|change))

    def test_review_fallback_is_explained_next_to_checklist(self):
        self.responses=["http_error",{"issues":False},{"issues":[]}]
        self.launch_run()
        def section(md):
            return md.split("## 反方审查")[1].split("## 检索覆盖")[0]
        for index,cause in [(3,"模型评审调用失败"),(4,"模型评审返回格式不兼容")]:
            st=self.wait("complete")
            part=section(self.api(self.runpath+"/md"))
            notice=cause+"；尚未决定是否重试评审。"
            self.assertIn(notice,part)
            self.assertLess(part.index(notice),part.index("- 结构化检查"))
            self.assertEqual(self.api(self.runpath+"/json"),st)
            for change in ({'review_retry':None},
                           {'review_retry':st['review_retry']|{'call_id':'C1'}},
                           {'status':'interrupted'},{'models':{}}):
                self.assertNotIn(notice,section(atlas.markdown(st|change)))
            capped=deepcopy(st)
            for j in range(index+1,13):
                capped['usage'].append(capped['usage'][-1]|{'id':f'C{j}'})
            capped['provenance']['review']['actor']['call_id']='C12'
            capped['review_retry']['call_id']='C12'
            capped_part=section(atlas.markdown(capped))
            self.assertIn(cause+"；已达到调用上限，不能重试评审。",capped_part)
            self.assertNotIn(notice,capped_part)
            self.api(self.runpath+"/resume",{"retry_review":"C"+str(index)})
        self.wait("complete")
        self.assertNotIn("重试评审",section(self.api(self.runpath+"/md")))
        self.assertIn("评审模型未提出意见，不代表已证实报告中的主张。",section(self.api(self.runpath+"/md")))

    def test_completed_fallback_retry_is_explicit_and_scoped(self):
        self.responses=["http_error",{"issues":False},{"issues":[]}]
        self.launch_run()
        for index,reason in [(3,"failed"),(4,"incompatible")]:
            state=self.wait("complete")
            self.assertEqual(state["provenance"]["review"]["origin"],"checklist")
            self.assertEqual(state["review_retry"]["reason"],reason)
            self.rejected({})
            self.rejected({"retry_review":"C"+str(index-1)})
            self.api(self.runpath+"/resume",{"retry_review":"C"+str(index)})
        state=self.wait("complete")
        self.assertEqual(state["provenance"]["review"]["origin"],"model")
        self.assertNotIn("review_retry",state)
        self.assertEqual(len(state["review_history"]),2)
        self.assertEqual([u["status"] for u in state["usage"]],["ok","ok","failed","incompatible","ok"])
        self.assertEqual([t[0] for t in self.calls],["authors","authors","critic","critic","critic"])
        self.assertNotIn("fixture-only-key-",json.dumps(state)+self.api(self.runpath+"/md"))
        self.search.assert_called_once()

    def test_call_cap_and_inflight_double_click(self):
        self.responses=["disconnect","hold"]
        self.entered=threading.Event()
        self.release=threading.Event()
        self.launch_run()
        original=self.wait("interrupted")
        capped=deepcopy(original)
        for index in range(4,13):
            capped["usage"].append(capped["usage"][-1] | {"id":f"C{index}"})
        capped["review_retry"]["call_id"]="C12"
        self.app.save(capped)
        self.rejected({"retry_review":"C12"})
        self.assertEqual(self.api(self.runpath)["review_retry"],capped["review_retry"])
        self.assertEqual(len(self.calls),3)
        self.app.save(original)
        try:
            self.api(self.runpath+"/resume",{"retry_review":"C3"})
            self.assertTrue(self.entered.wait(2))
            self.rejected({"retry_review":"C3"})
            self.assertEqual(len(self.calls),4)
        finally:
            self.release.set()
        self.wait("complete")
        self.assertEqual(len(self.calls),4)
        self.search.assert_called_once()

    def test_last_allowed_review_preserves_critique_without_over_budget_revision(self):
        self.responses=["disconnect",{"issues":["Review survives the budget limit."]}]
        self.launch_run()
        state=self.wait("interrupted")
        for index in range(4,12):
            state["usage"].append(state["usage"][-1] | {"id":f"C{index}"})
        state["review_retry"]["call_id"]="C11"
        self.app.save(state)
        self.api(self.runpath+"/resume",{"retry_review":"C11"})
        result=self.wait("complete")
        self.assertEqual(len(result["usage"]),12)
        self.assertEqual(result["review"],["Review survives the budget limit."])
        self.assertEqual(result["provenance"]["current"],"v1")
        self.assertEqual(result["provenance"]["revision"]["status"],"skipped")
        self.assertIn("达到上限",result["warnings"][-1])
        notice="已保存评审；模型调用次数达到上限，未请求修订，保留初稿。"
        md=self.api(self.runpath+"/md")
        self.assertEqual(md.count(notice),1)
        self.assertLess(md.index("## 反方审查"),md.index(notice))
        self.assertLess(md.index(notice),md.index("Review survives the budget limit."))
        self.assertEqual(result,self.api(self.runpath+"/json"))
        for change in ({"warnings":[]},{"warnings":[notice+"?"]},{"review":["different"]},
                       {"usage":result["usage"][:-1]},{"status":"stopped"},
                       {"provenance":result["provenance"]|{"revision":None}}):
            self.assertNotIn(notice,atlas.markdown(result|change))
        self.assertEqual(len(self.calls),4)

    def test_crash_during_review_and_after_review_commit(self):
        self.responses=[{"issues":[]}]
        self.launch_run()
        state=self.wait("complete")
        # A committed review is reusable even when stage advancement was interrupted.
        state.update(status="running",stage=4)
        state["provenance"]["revision"]=None
        self.app.save(state)
        self.close_app()
        self.open_app()
        self.wait("interrupted")
        self.api(self.runpath+"/resume",{})
        saved=self.wait("complete")
        self.assertEqual(len(self.calls),3)
        self.assertNotIn("review_retry",saved)
        # A crash before the response was committed only has the pre-dispatch record.
        state["provenance"]["review"]=None
        state["usage"][-1]["status"]="attempted"
        self.app.save(state)
        self.close_app()
        self.open_app()
        pending=self.wait("interrupted")
        self.assertEqual(pending["review_retry"]["reason"],"unknown")
        self.rejected({})
        self.assertEqual(len(self.calls),3)
        self.search.assert_called_once()



    def test_export_retry_budget_real_ledger(self):
        self.responses=["http_error"]*8 + [{"issues":False},"disconnect"]
        self.launch_run()
        for index in range(3,13):
            state=self.wait("interrupted" if index==12 else "complete")
            self.assertEqual(len(state["usage"]),index)
            md=self.api(self.runpath+"/md")
            self.assertEqual(state,self.api(self.runpath))
            if index<12:
                self.assertIn(f"待决定是否重试评审：C{index} ·",md)
                self.api(self.runpath+"/resume",{"retry_review":f"C{index}"})
        self.rejected({"retry_review":"C12"})
        self.assertEqual(len(self.calls),12)
        self.assertNotIn("待决定是否重试评审",md)
        self.assertIn("已达到模型调用上限，不能重试评审：C12 · 结果未确认，该请求可能已计费",md)


if __name__=="__main__":
    unittest.main()
