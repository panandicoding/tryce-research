"""Offline publication gates. Citations, providers and all scientific values are synthetic."""
from copy import deepcopy
from zipfile import ZipFile
from datetime import datetime, timezone
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from harness_core import GateFailure, canonical, digest, load, read, write
from harness_core import latex_pipeline as tex, literature as lit, state_machine as sm, redteam as rt
from harness_core.schemas import STAGES
if __package__:
    from .test_harness_gates import Study
else:
    from test_harness_gates import Study

YEAR = datetime.now(timezone.utc).year


def papers(total=35, recent=14):
    return [dict(title=f"Fixture paper {i}", year=YEAR if i < recent else YEAR-3, authors=["A. Example"],
                 venue="ICML", doi=f"10.9999/fixture-{i}", arxiv="") for i in range(total)]


def collect(root, total=35, recent=14):
    with patch.object(lit, "search", return_value=papers(total,recent)):
        return lit.collect(root, "fixture", 80, ["crossref"])


def manuscript(root, template="acl"):
    keys = ",".join(r["key"] for r in load(root,lit.RECORDS))
    main = (tex.TEMPLATES/(template+".tex")).read_text("utf8")
    main = main.replace("TRYCEPLACEHOLDER Title","A controlled fixture for testing publication gates")
    main = main.replace("TRYCEPLACEHOLDER Cite",r"Prior results~\cite{"+keys+"}. Cite")
    main = main.replace(r"\includegraphics[width=\linewidth]{figures/overview.pdf}",
                        r"\begin{picture}(135,24)\put(0,0){\framebox(50,20){Input}}"
                        r"\put(50,10){\vector(1,0){30}}\put(80,0){\framebox(50,20){Output}}\end{picture}")
    write(root,tex.MAIN,main.replace("TRYCEPLACEHOLDER ","").encode())


class Literature(Study, unittest.TestCase):
    def test_single_source_error_warns_without_secrets_and_continues(self):
        with patch.object(lit,"search",side_effect=[TimeoutError("private"),papers()]) as search:
            result = lit.collect(self.root,"term",sources=["arxiv","crossref"])
        self.assertEqual(search.call_count,2)
        self.assertEqual(result["warnings"],[dict(source="arxiv",query_index=1,error="TimeoutError")])
        self.assertEqual(lit.verify_bibliography(self.root)["cited"],35)

    def test_append_preserves_keys_rejects_drift_and_all_sources_down(self):
        collect(self.root,37)
        original = load(self.root,lit.RECORDS)
        with patch.object(lit,"search",return_value=papers(42)[33:]):
            result = lit.collect(self.root,"term",35,["crossref"],append=True)
        self.assertEqual(result["matched"],42)
        self.assertTrue(all(r in load(self.root,lit.RECORDS) for r in original))
        with patch.object(lit,"search",side_effect=TimeoutError()), self.assertRaises(GateFailure):
            lit.collect(self.root,"term",append=True)
        self.assertEqual(len(load(self.root,lit.RECORDS)),42)
        write(self.root,lit.CSV,b"drift")
        with patch.object(lit,"search",return_value=papers(44)), self.assertRaises(GateFailure):
            lit.collect(self.root,"term",append=True)

    def test_multi_query_cli_append_and_34_distinct_with_timeout(self):
        from harness_core.cli import parser
        kwargs = vars(parser().parse_args(["literature",str(self.root),"--query","one","--query","two",
                                           "--source","crossref","--append"]))
        with patch.object(lit,"search",side_effect=[papers(22),papers()[20:]]):
            self.assertEqual(kwargs.pop("handler")(**kwargs)["matched"],35)
        with patch.object(lit,"search",side_effect=[TimeoutError(),papers(34)*2]), self.assertRaises(GateFailure):
            lit.collect(self.root,"term",sources=["openalex","crossref"])
        self.assertEqual(lit.verify_bibliography(self.root)["cited"],35)

    def test_35_citations_exactly_40_percent(self):
        collect(self.root)
        self.assertEqual(lit.verify_bibliography(self.root), dict(cited=35,recent_top=14))
        with self.assertRaises(GateFailure):
            lit.verify_bibliography(self.root, [r["key"] for r in load(self.root,lit.RECORDS)][:34])

    def test_34_entries_or_13_recent_fail(self):
        with self.assertRaises(GateFailure):
            collect(self.root,34)
        collect(self.root,recent=13)
        with self.assertRaises(GateFailure):
            lit.verify_bibliography(self.root)

    def test_bib_and_verification_table_tampering(self):
        collect(self.root)
        for path in (lit.BIB,lit.CSV):
            original = read(self.root,path)
            write(self.root,path,original.split(b"\n",1)[1])
            with self.assertRaises(GateFailure):
                lit.verify_bibliography(self.root)
            write(self.root,path,original)

    def test_rewriting_all_catalogue_outputs_cannot_change_accepted_sources(self):
        collect(self.root)
        rows = load(self.root,lit.RECORDS)
        rows[0]["authors"] = ["Changed"]
        bib,csv = lit._exports(rows)
        write(self.root,lit.RECORDS,rows)
        write(self.root,lit.BIB,bib)
        write(self.root,lit.CSV,csv)
        with self.assertRaisesRegex(GateFailure,"provenance"):
            lit.verify_bibliography(self.root)

    def test_duplicate_or_invalid_identifier_never_counts(self):
        for bad in (dict(doi="invented"),dict(doi="10.9999/fixture-1"),dict(title="FIXTURE PAPER 1")):
            fixtures = papers()
            fixtures[0].update(bad)
            with patch.object(lit,"search",return_value=fixtures), self.assertRaises(GateFailure):
                lit.collect(self.root,"test",35)

    def test_all_sources_and_preprint_classification(self):
        api = [
            dict(data=[dict(title="sample",year=YEAR,venue="NeurIPS",externalIds={"DOI":"10.1234/test"},
                            authors=[dict(name="A. Example")])]),
            dict(results=[dict(title="sample",publication_year=YEAR,primary_location={"source":{"display_name":"ICML"}},
                               doi="https://doi.org/10.1234/test",authorships=[dict(author={"display_name":"A"})])]),
            dict(message={"items":[{"title":["sample"],"DOI":"10.1234/test","container-title":["ACL"],
                                    "issued":{"date-parts":[[YEAR]]},"author":[dict(family="A")]}]}),
            b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>sample</title><published>2025-01-01</published>'
            b'<author><name>A</name></author><id>https://arxiv.org/abs/2501.10101v3</id></entry></feed>']
        for provider, obj in zip(lit.SOURCES,api):
            with patch.object(lit,"_get",return_value=obj if type(obj) is bytes else canonical(obj)):
                records = lit.search(provider,"test",35)
                item = lit._validate(records[0],provider,YEAR)
                self.assertEqual(bool(item["top_venue"]), provider != "arxiv")
        for v in ("Findings of ACL", "NeurIPS Workshop", "arXiv", "unknown venue"):
            self.assertFalse(lit.identify_venue(v))
        self.assertEqual(lit.identify_venue("Annual Meeting of the Association for Computational Linguistics"),"ACL")

    def test_retry_after_and_provider_errors_fail_closed(self):
        error = HTTPError("https://example.invalid",429,"private",{"Retry-After":"3"},None)
        with patch.object(lit,"urlopen",side_effect=error) as call, patch.object(lit.time,"sleep") as wait:
            with self.assertRaisesRegex(GateFailure,"429"):
                lit.search("semantic_scholar","test",35)
            self.assertEqual(call.call_count,4)
            self.assertEqual(wait.call_count,3)
            wait.assert_called_with(3)


class Ready(Study):
    def ready(self):
        self.start_s3()
        sm.submit(self.root)
        collect(self.root)
        tex.init_paper(self.root)
        manuscript(self.root)
        tex.render_tables(self.root)


class Publication(Ready,unittest.TestCase):
    def test_real_compilation_and_frozen_g4(self):
        self.ready()
        for template in ("icml", "iclr", "neurips", "acl"):
            with self.subTest(template=template):
                manuscript(self.root,template)
                report = tex.audit_paper(self.root)
                self.assertEqual(report["gate"], "PASS")
        self.assertTrue(read(self.root,tex.PDF).startswith(b"%PDF-"))
        self.assertEqual(sm.status(self.root)["gate"],"PASS")
        write(self.root,tex.PDF,b"modified")
        with self.assertRaises(GateFailure):
            sm.transition(self.root)

    def test_uncited_ghost_references_and_macro_override_blocked(self):
        self.ready()
        src = read(self.root,tex.MAIN).decode()
        hidden = src.replace(r"Prior results~\cite", r"\iffalse Prior results~\cite").replace("}. Cite", r"}.\fi Cite")
        write(self.root,tex.MAIN,hidden.encode())
        with self.assertRaises(GateFailure):
            tex.audit_paper(self.root)
        with self.assertRaises(GateFailure):
            tex.scan_manuscript(src+r"\renewcommand{\TryceMainRowAValue}{100}")
        tex._blind("https://doi.org/10.1000/example", [])
        with self.assertRaises(GateFailure):
            tex._blind("https://github.com/person/study", [])

    def test_all_venues_working_templates_and_limits(self):
        from harness_core.schemas import VENUES
        self.assertEqual(set(tex.LIMITS),VENUES)
        for name in sorted(VENUES):
            root = self.root.parent/("project-"+name)
            sm.init_project(root,venue_name=name)
            result = tex.init_paper(root)
            template = result["template"].lower()
            self.assertIn(template,{"acl","iclr","neurips","icml"} if name in
                          {"ICML","NEURIPS"} else {"acl","iclr"})
            self.assertEqual(read(root,tex.MAIN),(tex.TEMPLATES/(template+".tex")).read_bytes())
            self.assertGreater(result["body_limit"],0)

    def test_fixed_precision_and_ceil_escape_residue(self):
        self.ready()
        judge = load(self.root,sm.JUDGE)
        metric = load(self.root,sm.TOPIC)["kill_criteria"]["primary_metric"]
        judge["runs"][0]["metrics"][metric] = 0.7400000000000001
        write(self.root,sm.JUDGE,judge)
        macros = tex._tables(self.root)[tex.GENERATED[0]]
        self.assertIn(b"{0.740000}",macros)
        self.assertNotIn(b"7400000000000001",macros)
        src = read(self.root,tex.MAIN).decode()
        self.assertTrue(tex.scan_manuscript(src+r"$\lceil x \rceil$ \tabcolsep"))
        for residue in ("\x09abcolsep","\x0dceil "):
            with self.assertRaises(GateFailure):
                tex.scan_manuscript(src+residue)

    def test_tables_and_macros_recomputed(self):
        self.ready()
        self.assertTrue(tex.verify_tables(self.root))
        for path in tex.GENERATED:
            before = read(self.root,path)
            write(self.root,path,before.replace(b"Value",b"Cost",1))
            with self.assertRaises(GateFailure):
                tex.verify_tables(self.root)
            write(self.root,path,before)

    def test_no_tex_static_audit_only(self):
        self.ready()
        with patch.object(tex.shutil,"which",return_value=None), self.assertRaisesRegex(GateFailure,"install"):
            tex.audit_paper(self.root)
        self.assertEqual(load(self.root,tex.AUDIT)["static"],"PASS")
        self.assertEqual(sm.status(self.root)["gate"],"FAIL")

    def test_page_limits_early_figure_table_and_metadata(self):
        pages = ["Figure 1: A", "", "Table 1: B"]+[""]*5+["References"]+["Appendix"]*10
        starts = {"REFERENCES":9,"APPENDIX":10}
        self.assertEqual(tex.check_pages(pages,starts,"ACL",{})["appendix_pages"],10)
        for copy,marks,meta in ((pages+["extra"],starts,{}),(pages,dict(REFERENCES=10,APPENDIX=11),{}),
                                 (pages,starts,{"/Author":"Private Example"}),(pages,starts,{"/Title":r"C:\Users\x"})):
            with self.assertRaises(GateFailure):
                tex.check_pages(copy,marks,"ACL",meta)
        for i in (0,2):
            copy = pages.copy()
            copy[3],copy[i] = copy[i],""
            with self.assertRaises(GateFailure):
                tex.check_pages(copy,starts,"ICML",{})
        self.assertEqual(tex.check_pages(pages,dict(REFERENCES=10,APPENDIX=11),"ICLR",{})["body_pages"],9)

    def test_publication_rejects_local_paths_and_credentials_but_allows_nlp_titles(self):
        tex._blind("Token: A Survey of models using max_token=512",[])
        for marker in ("file:///anonymous/path","/tmp/local/experiment","/mnt/volume/heldout",
                       "client_secret=example","api_key=bad","refresh-token: local",
                       "github_pat_"+"0"*20,"token="+"x"*16):
            with self.subTest(prefix=marker[:4]),self.assertRaises(GateFailure):
                tex._blind(marker,[])

    def test_anonymity_defensive_writing_and_unresolved_refs(self):
        self.ready()
        src = read(self.root,tex.MAIN)
        for bad in ("No human verification","We began with","Internal research draft",r"C:\Users\someone",
                    "??","ef{table}","\tabcolsep","example@example.org","https://github.com/author/project",
                    "cannot establish causality","all data are archival"):
            write(self.root,tex.MAIN,src.replace(
                b"\\end{abstract}",bad.encode()+b"\\end{abstract}"))
            with self.subTest(bad=bad),self.assertRaises(GateFailure):
                tex.static_audit(self.root)
        write(self.root,tex.MAIN,src)
        write(self.root,"method/file.py",b"# /home/identity/file")
        with self.assertRaises(GateFailure):
            tex.static_audit(self.root)


PROVIDERS = dict(main_provider="codex", main_model="gpt-6.1", redteam_provider="google", redteam_model="gemini-3-pro")
PASS = dict(verdict="PASS", top3_fatal_reject_reasons=[], hard_defects=[], scope_creep_check="No expansion.")
BLOCK = dict(verdict="BLOCK", scope_creep_check="Repair or remove only.",
             top3_fatal_reject_reasons=[dict(dimension=d,reason="Evidence mismatch",evidence_ref="Table 1")
                                        for d in sorted(rt.DIMENSIONS)[:3]],
             hard_defects=[dict(severity="major", location="Results", issue="Claim too broad",
                                required_fix="fix_bug_or_cut_weak_branch_only")])


class Protocol(unittest.TestCase):
    def test_score_rating_probability_and_nested_extra_keys_rejected(self):
        self.assertTrue(rt.validate_review(BLOCK))
        self.assertTrue(rt.validate_review(PASS))
        for k in ("score","rating","accept_probability","unexpected"):
            for where in (None,"hard_defects","top3_fatal_reject_reasons"):
                obj = deepcopy(BLOCK)
                (obj if not where else obj[where][0])[k] = 0
                with self.subTest(k=k,where=where), self.assertRaises(GateFailure):
                    rt.validate_review(obj)

    def test_scope_and_open_defects_never_pass(self):
        for bad in (dict(BLOCK,verdict="PASS"), dict(PASS,verdict="BLOCK"),
                    dict(BLOCK,scope_creep_check="Please prove a new theorem"),
                    dict(PASS,scope_creep_check="rating: 4")):
            with self.assertRaises(GateFailure):
                rt.validate_review(bad)

    def test_alias_or_false_provider_cannot_hide_family(self):
        self.assertEqual(rt.check_providers(PROVIDERS),"gemini")
        for p,m in (("OpenAI","gpt-6.2"),("codex","codex"),("Google","gpt-6.1"),("azure-openai","gpt-4o")):
            with self.assertRaises(GateFailure):
                rt.check_providers(dict(PROVIDERS,redteam_provider=p,redteam_model=m))

    def test_atlas_local_and_compatible_routing(self):
        import atlas
        for provider,model,family in (("ollama","qwen2.5:7b","qwen"),("compatible","grok-4.5-0708","grok")):
            profiles = atlas.provider_table([dict(provider=provider,id="review",base_url="http://localhost:1234",
                                                  key_env="",model=model)])
            cfg = dict(PROVIDERS,redteam_provider="atlas:review",redteam_model=model)
            with rt.using_profiles(profiles),patch.object(atlas,"model_request",return_value=(PASS,{})) as mock:
                self.assertEqual(rt.check_providers(cfg),family)
                self.assertEqual(rt._dispatch(family,cfg,{}),PASS)
                self.assertEqual(mock.call_args.args[0]["model"],model)
                mock.return_value = (PASS,dict(reported_model="gpt-6"))
                with self.assertRaises(GateFailure):
                    rt._dispatch(family,cfg,{})
                profiles["review"]["ready"] = False
                with self.assertRaises(GateFailure):
                    rt.check_providers(cfg)

    def test_unroutable_family_same_family_or_spoofed_profile_fails(self):
        cfg = dict(PROVIDERS,redteam_provider="grok",redteam_model="grok-4.5")
        with rt.using_profiles({}),self.assertRaises(GateFailure):
            rt.check_providers(cfg)
        with rt.using_profiles({"local":dict(ready=True,model="gpt-6",provider="compatible")}):
            for model in ("gpt-6","gemini-3-pro"):
                with self.assertRaises(GateFailure):
                    rt.check_providers(dict(cfg,redteam_provider="local",redteam_model=model))
        with self.assertRaises(GateFailure):
            rt._dispatch("grok",PROVIDERS,{})
        review = deepcopy(BLOCK)
        review["top3_fatal_reject_reasons"][0]["dimension"] = "model_or_benchmark"
        self.assertTrue(rt.validate_review(review))

    def test_real_protocol_envelopes_with_mock_http(self):
        from io import BytesIO
        for family, reply in (
            ("openai",dict(status="completed",output=[dict(type="message",content=[
                dict(type="output_text",text=json.dumps(PASS))])])),
            ("claude",dict(stop_reason="end_turn",content=[dict(type="text",text=json.dumps(PASS))])),
            ("gemini",dict(candidates=[dict(finishReason="STOP",content=dict(parts=[dict(text=json.dumps(PASS))]))]))):
            with patch.dict(rt.os.environ,{rt.KEYS[family]:"mock"}), patch.object(rt,"build_opener") as client:
                client.return_value.open.return_value = BytesIO(canonical(reply))
                cfg = dict(PROVIDERS,redteam_provider=family,
                           redteam_model=dict(openai="gpt-6",claude="claude-4-opus",gemini="gemini-3-pro")[family])
                if family == "openai":
                    cfg.update(main_provider="google",main_model="gemini-3-pro")
                self.assertEqual(rt._dispatch(family,cfg,{"fixture":True}),PASS)


class ReviewFlow(Ready,unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.ready()
        tex.audit_paper(self.root)
        sm.transition(self.root)
        write(self.root,rt.CONFIG,PROVIDERS)

    def send(self,result):
        with patch.object(rt,"_approve_dispatch"), patch.object(rt,"_dispatch",return_value=result):
            return rt.redteam(self.root,True)

    def revise(self):
        write(self.root,"reviews/response_r1.md",b"[1] Narrowed the overbroad interpretation in Results.")
        write(self.root,tex.MAIN,read(self.root,tex.MAIN).replace(b"Interpret Table",b"Compare Table"))
        tex.audit_paper(self.root)

    def test_same_family_no_call_and_preview_no_charge(self):
        with patch.object(rt,"_dispatch") as call:
            self.assertFalse(rt.redteam(self.root)["sent"])
            data = load(self.root,"reviews/preview.json")
            self.assertTrue({sm.TOPIC,sm.BASE,sm.PILOT,sm.FULL,sm.ABLATION,sm.JUDGE,tex.MAIN,lit.BIB} <= data["files"].keys())
            write(self.root,rt.CONFIG,dict(PROVIDERS,redteam_provider="openai",redteam_model="gpt-6"))
            with self.assertRaises(GateFailure):
                rt.redteam(self.root,True)
            call.assert_not_called()
        self.assertEqual(load(self.root,sm.STATE)["redteam_rounds"],0)

    def test_only_five_verified_bundles_no_transient_receipt(self):
        (self.root/sm.RECEIPT).unlink(missing_ok=True)
        write(self.root,sm.VERIFIED+"private.json",{"note":"private"})
        rt.redteam(self.root)
        files = load(self.root,"reviews/preview.json")["files"]
        expected = {sm.BASE,sm.PILOT,sm.FULL,sm.ABLATION,sm.JUDGE}
        self.assertEqual({k for k in files if k.startswith(sm.VERIFIED)},expected)
        for path in expected:
            data = read(self.root,path)
            (self.root/path).unlink()
            with self.subTest(path=path),self.assertRaises(GateFailure):
                rt.redteam(self.root)
            write(self.root,path,data)

    def test_two_blocks_require_human_and_no_third_round(self):
        self.send(BLOCK)
        with self.assertRaises(GateFailure):
            self.send(PASS)
        self.revise()
        self.assertTrue(self.send(BLOCK)["human_decision_required"])
        with self.assertRaisesRegex(GateFailure,"exhausted"):
            self.send(PASS)
        with self.assertRaises(GateFailure):
            sm.transition(self.root)
        self.assertEqual(sm.status(self.root)["current_stage"],STAGES[5])

    def test_block_repair_pass_requires_signature_and_frozen_response(self):
        self.send(BLOCK)
        self.revise()
        self.send(PASS)
        with self.assertRaises(GateFailure):
            sm.transition(self.root)
        self.sign_fixture("S5")
        self.assertEqual(sm.status(self.root)["gate"],"PASS")
        write(self.root,"reviews/response_r1.md",b"tampered")
        with self.assertRaises(GateFailure):
            sm.transition(self.root)

    def test_edit_after_pass_or_invalid_review_cannot_self_approve(self):
        with self.assertRaises(GateFailure):
            self.send(dict(PASS, score=10))
        self.assertFalse((self.root/rt.FINAL).exists())
        with self.assertRaises(GateFailure):
            sm.transition(self.root)

    def test_edited_manuscript_invalidates_review_even_after_clean_recompile(self):
        self.send(PASS)
        write(self.root,tex.MAIN,read(self.root,tex.MAIN).replace(b"Interpret Table",b"Compare Table"))
        tex.audit_paper(self.root)
        with self.assertRaisesRegex(GateFailure,"no longer matches"):
            self.sign_fixture("S5")

    def test_review_pass_and_anonymous_export(self):
        self.send(PASS)
        self.sign_fixture("S5")
        result = sm.transition(self.root)
        self.assertEqual(result["current_stage"],STAGES[6])
        with ZipFile(self.root/result["bundle"]) as bundle:
            manifest = json.loads(bundle.read("manifest.json"))
            self.assertIn(tex.PDF,manifest)
            self.assertTrue(all(digest(bundle.read(p)) == value for p,value in manifest.items()))
            self.assertFalse(any("reviews" in p or "STAGE" in p for p in bundle.namelist()))
