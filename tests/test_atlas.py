import json, os, tempfile, threading, time, unittest, urllib.request, urllib.error
from unittest.mock import patch
import atlas

class AtlasTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.a=atlas.Atlas(os.path.join(self.temp.name,'db'),{})
        self.h=atlas.serve(self.a,0)
        self.u='http://127.0.0.1:'+str(self.h.server_port)
        self.th=threading.Thread(target=self.h.serve_forever,daemon=True);self.th.start()
    def tearDown(self):
        self.h.shutdown();self.h.server_close();self.a.pool.shutdown(wait=True);self.a.db.close();self.temp.cleanup()
    def call(self,path,data=None,headers=None):
        h={'Content-Type':'application/json',**(headers or {})}
        with urllib.request.urlopen(urllib.request.Request(self.u+path,
            data=json.dumps(data).encode() if data is not None else None,headers=h),timeout=3) as r:
            return r.read() if path.endswith(('/md','.css','.js')) or path=='/' else json.load(r)
    def wait(self,i,status):
        for _ in range(300):
            st=self.call('/api/runs/'+i)
            if st['status']==status:return st
            time.sleep(.01)
        self.fail(st)
    def test_end_to_end_demo_gate_and_exports(self):
        self.assertIn(b'Tryce Research',self.call('/'))
        self.assertTrue(self.call('/style.css'))
        self.assertTrue(self.call('/app.js'))
        s=self.call('/api/runs',{'question':atlas.DEMO_QUESTION,'mode':'demo'})
        i=s['id'];p='/api/runs/'+i
        st=self.wait(i,'paused')
        self.assertEqual(len(st['sources']),4)
        self.assertEqual(st['plan']['queries'],list(atlas.DEMO_QUERIES))
        self.assertEqual([r['abstract_ids'] for r in st['coverage']['rows']],
                         [['S1','S2','S3'],['S2','S4'],[]])
        self.assertEqual(st['coverage']['rows'][2]['status'],'no_match')
        self.assertIn('来源选择尚待确认',self.call(p+'/md').decode())
        with self.assertRaises(urllib.error.HTTPError):self.call(p+'/continue',{'selected':['S99']})
        self.call(p+'/continue',{'selected':['S2']})
        st=self.wait(i,'complete')
        self.assertEqual(st['selected'],['S2'])
        self.assertEqual([r['abstract_ids'] for r in st['coverage']['rows']],[['S2'],['S2'],[]])
        self.assertEqual([r['excluded_ids'] for r in st['coverage']['rows']],[['S1','S3'],['S4'],[]])
        self.assertEqual(self.call(p+'/json')['coverage'],st['coverage'])
        md=self.call(p+'/md').decode()
        self.assertIn('检索命中不代表相关或支持结论',md)
        self.assertIn('未选：S1、S3',md)
        self.assertIn('本次保留结果无匹配',md)
        self.assertEqual(st['report']['claims'][0]['evidence'][0]['id'],'S2')
        self.assertIn('不可引用',self.call(p+'/md').decode())
        audit=st['provenance']
        self.assertEqual(st['usage'],[])
        self.assertEqual(audit['revision']['status'],'applied')
        self.assertEqual(audit['review']['origin'],'demo')
        old,new=audit['versions']
        self.assertNotEqual(old['report'],new['report'])
        for entry in (old,new,audit['revision'],audit['review']):
            self.assertEqual(entry['actor']['status'],'not_called')
        for version in audit['versions']:
            self.assertEqual([c['evidence'][0]['id'] for c in version['report']['claims']],['S2'])
        self.assertEqual(self.call(p+'/json')['id'],i)
        self.assertEqual(self.call('/api/runs')[0]['id'],i)
        b=atlas.Atlas(os.path.join(self.temp.name,'db'),{});self.assertEqual(b.get(i)['status'],'complete');b.pool.shutdown();b.db.close()
    def test_live_no_network_fixture(self):
        p=atlas.demo_sources()[0]|{'origin':'Crossref','url':'https://doi.org/10.example/1','kind':'article'}
        with patch('atlas.sources',return_value=([p],[],1)) as f:
            i=self.call('/api/runs',{'question':'LLM evaluation','mode':'live','gate':False})['id']
            st=self.wait(i,'complete')
            self.assertEqual(st['synthesis'],'extractive');self.assertEqual(st['search_calls'],1)
            self.assertTrue(st['report']['claims']);f.assert_called_once()
            self.assertEqual(st['provenance']['versions'][0]['origin'],'extractive')
            self.assertEqual(st['provenance']['review']['origin'],'checklist')
            self.assertEqual(st['provenance']['review']['actor']['status'],'not_called')
            self.assertFalse(st['usage'])
    def test_resumes_failed_retrieval(self):
        with patch('atlas.sources',return_value=([],['fixture error'],1)):
            i=self.call('/api/runs',{'question':'LLM evidence','mode':'live','gate':False})['id']
            failed=self.wait(i,'failed')
            self.assertEqual(failed['stage'],1)
            self.assertEqual(failed['coverage']['rows'][0]['status'],'no_match')
            self.assertIn('不表示不存在相关研究',atlas.markdown(failed))
        with patch('atlas.sources',return_value=(atlas.demo_sources(),[],1)):
            self.call('/api/runs/'+i+'/resume',{})
            self.assertEqual(self.wait(i,'complete')['stage'],6)
    def test_coverage_metadata_only_and_excluded_after_selection(self):
        self._providers()
        self.a.providers["plan"]=self.a.providers["write"] | {"id":"plan"}
        queries=["q-a","q-b","q-c"]
        fixtures=[atlas.demo_sources()[0] | {"queries":["q-a","q-b","q-a"]},
                  atlas.demo_sources()[1] | {"queries":["q-b"], "abstract":"  "},
                  atlas.demo_sources()[2] | {"queries":["q-b"], "abstract":""}]
        with patch("atlas.sources",return_value=(fixtures,[],6)), \
                patch("atlas.model_request",return_value=({"queries":queries},{})) as m:
            i=self.call("/api/runs",dict(mode="live",question="检索覆盖测试",
                        models={"plan":"plan","write":"write"}))["id"]
            path="/api/runs/"+i
            before=self.wait(i,"paused")["coverage"]
            self.assertEqual(before["rows"][1]["abstract_ids"],["S1"])
            self.assertEqual(before["rows"][1]["metadata_ids"],["S2","S3"])
            self.call(path+"/continue",{"selected":["S2","S3","S2"]})
            after=self.wait(i,"complete")
            self.assertEqual(m.call_count,1)  # A planner only; no abstract for synthesis.
        rows=after["coverage"]["rows"]
        self.assertEqual([r["status"] for r in rows],["excluded","metadata_only","no_match"])
        self.assertEqual([r["excluded_ids"] for r in rows],[["S1"],["S1"],[]])
        self.assertEqual(rows[1]["metadata_ids"],["S2","S3"])
        self.assertFalse(any(r["abstract_ids"] for r in rows))
        self.assertEqual(after["report"]["claims"],[])
        self.assertEqual(self.call(path+"/json")["coverage"],after["coverage"])
        md=self.call(path+"/md").decode()
        self.assertIn("匹配来源均未选",md)
        self.assertIn("已选仅题录：S2、S3",md)
        self.assertNotIn("已选有摘要：S1",md)

    def test_invalid_origin_and_host(self):
        for headers in ({'Origin':'https://example.org'},{'Host':'example.org'}):
            with self.assertRaises(urllib.error.HTTPError) as e:self.call('/api/runs',{'question':'Test'},headers)
            self.assertEqual(e.exception.code,403)
    def test_model_and_critic_routing(self):
        base={'base':'http://127.0.0.1:9999/v1','ready':True,'key':'fake-secret',
              'kind':'chat','provider':'compatible'}
        self.a.providers={k:base|dict(id=k,model=k+'-fixture',name=k) for k in atlas.ROLES}
        p=atlas.demo_sources()[0]
        packet={'claims':[{'statement':'Claim','evidence':[{'id':'S1','quote':p['abstract'][:22]}]}]}
        response=[({'queries':['diagnostic evaluation']},{}),(packet,{}),({'issues':['需要全文核查']},{}),(self._packet('修改后的断言'),{})]
        with patch('atlas.sources',return_value=([p],[],1)),patch('atlas.model_request',side_effect=response) as m:
            i=self.call('/api/runs',{'question':'Model diagnostics','mode':'live','gate':False,'models':{x:x for x in atlas.ROLES}})['id']
            st=self.wait(i,'complete')
        self.assertEqual([x.args[0]['id'] for x in m.call_args_list],['plan','write','review','write'])
        self.assertTrue(st['revised']);self.assertEqual(len(st['report']['claims']),1)
        self.assertNotIn('fake-secret',json.dumps(st))
    def _providers(self):
        base={'base':'http://127.0.0.1:8888/private-test','ready':True,'key':'secret-configuration',
              'kind':'chat','provider':'compatible'}
        self.a.providers={k:base|dict(id=k,model=k+'-requested',name=k) for k in ('write','review')}

    @staticmethod
    def _packet(text='初稿断言',sid='S1'):
        quote=next(p['abstract'][:20] for p in atlas.demo_sources() if p['id']==sid)
        return {'claims':[{'statement':text,'evidence':[{'id':sid,'quote':quote}]}]}

    def _run_fixture(self, responses):
        self._providers()
        with patch('atlas.sources',return_value=(atlas.demo_sources()[:2],[],1)), \
                patch('atlas.model_request',side_effect=responses) as m:
            i=self.call('/api/runs',dict(question='评审溯源测试',mode='live',gate=False,
                models={'write':'write','review':'review'}))['id']
            st=self.wait(i,'complete')
        self.assertEqual(m.call_count,len(responses))
        return st

    def test_real_revision_provenance_and_export(self):
        tokens={'reported_model':'editor-2026','input':35,'output':21,
                'unexpected':'secret-configuration','private':'http://127.0.0.1:8888/private-test'}
        responses=[(self._packet(),{}),({'issues':['原论断超出摘录范围。']},
                    {'reported_model':'critic-2026'}),(self._packet('新稿收窄范围','S2'),tokens)]
        st=self._run_fixture(responses)
        path='/api/runs/'+st['id']
        trace=st['provenance']
        old,new=trace['versions']
        self.assertEqual((old['id'],new['id'],trace['current']),('v1','v2','v2'))
        self.assertEqual([t['purpose'] for t in st['usage']],['draft','review','revision'])
        self.assertEqual(trace['review']['actor']['call_id'],'C2')
        self.assertEqual(trace['review']['actor']['provider'],'compatible')
        self.assertEqual(trace['review']['actor']['model'],'critic-2026')
        self.assertEqual(trace['review']['actor']['requested_model'],'review-requested')
        self.assertEqual(trace['review']['issues'],[{'id':'I1','text':'原论断超出摘录范围。'}])
        self.assertEqual(trace['review']['version'],old['id'])
        self.assertEqual(new['review_id'],trace['review']['id'])
        self.assertEqual(new['actor']['model'],'editor-2026')
        self.assertEqual(old['report']['claims'][0]['evidence'],responses[0][0]['claims'][0]['evidence'])
        self.assertEqual(new['report'],st['report'])
        self.assertEqual(st['report']['claims'][0]['evidence'][0]['id'],'S2')
        md=self.call(path+'/md').decode()
        for value in ('Tryce Research','v1','v2','R1','I1','[S1]','[S2]','初稿断言','新稿收窄范围',
                      '原论断超出摘录范围。','critic-2026','editor-2026'):
            self.assertIn(value,md)
        exported=self.call(path+'/json')
        self.assertEqual(exported['provenance'],trace)
        for private in ('secret-configuration','http://127.0.0.1:8888/private-test',atlas.SYS):
            self.assertNotIn(private,md+json.dumps(exported))
        reopened=atlas.Atlas(os.path.join(self.temp.name,'db'),{})
        try:
            self.assertEqual(reopened.get(st['id'])['provenance'],trace)
        finally:
            reopened.pool.shutdown()
            reopened.db.close()

    def test_no_unearned_revisions_or_unverified_calls(self):
        initial=self._packet()
        critique={'issues':['需要更强的证据']}
        scenarios=[
            ([(initial,{}),OSError('secret-configuration')], 'model','checklist','failed','skipped'),
            ([(initial,{}),({'issues':'bad'}, {})], 'model','checklist','incompatible','skipped'),
            ([(initial,{}),({'issues':[]}, {})], 'model','model','ok','skipped'),
            ([(initial,{}),({'issues':['secret-configuration']}, {})], 'model','checklist','incompatible','skipped'),
            ([(initial,{}),(critique,{}),OSError('private')], 'model','model','ok','failed'),
            ([(initial,{}),(critique,{}),({'claims':'malformed'}, {})], 'model','model','ok','incompatible'),
            ([(initial,{}),(critique,{}),(self._packet('unselected','S3'),{})], 'model','model','ok','incompatible'),
            ([(initial,{}),(critique,{}),(initial,{})], 'model','model','ok','unchanged'),
            ([(self._packet('unselected','S3'),{}),(critique,{})], 'extractive','model','ok','skipped'),
            ([OSError('private'),(critique,{})], 'extractive','model','ok','skipped')]
        for replies,source,origin,status,revision in scenarios:
            with self.subTest(source=source,origin=origin,status=status,revision=revision):
                s=self._run_fixture(replies)
                p=s['provenance']
                self.assertEqual(len(p['versions']),1)
                self.assertEqual(p['versions'][0]['origin'],source)
                self.assertEqual(p['review']['origin'],origin)
                self.assertEqual(p['review']['actor']['status'],status)
                self.assertEqual(p['revision']['status'],revision)
                self.assertEqual(p['current'],'v1')
                self.assertFalse(s['revised'])
                self.assertEqual(s['report'],p['versions'][0]['report'])
                self.assertNotIn('secret-configuration',json.dumps(s))
                self.assertNotIn('unselected',json.dumps(s))
                if source=='extractive':
                    self.assertIn(p['versions'][0]['actor']['status'],('failed','incompatible'))
                if revision=='skipped':
                    self.assertEqual(p['revision']['actor']['status'],'not_called')
                if origin=='model' and not s['review']:
                    self.assertEqual(p['review']['issues'],[])

    def test_pending_request_and_actual_config_not_stale_label(self):
        self._providers()
        entered,release=threading.Event(),threading.Event()
        def wait_request(profile,system,payload):
            entered.set()
            release.wait(3)
            return self._packet(),{}
        with patch('atlas.sources',return_value=(atlas.demo_sources()[:1],[],1)), \
                patch('atlas.model_request',side_effect=wait_request):
            i=self.call('/api/runs',dict(question='检查实际调用配置',mode='live',
                models={'write':'write','review':'review'}))['id']
            self.wait(i,'paused')
            self.a.providers['write']['model']='current-writer'
            del self.a.providers['review']
            self.call('/api/runs/'+i+'/continue',{'selected':['S1']})
            try:
                self.assertTrue(entered.wait(1))
                progress=self.call('/api/runs/'+i)
                self.assertEqual(progress['usage'][0]['status'],'attempted')
                self.assertFalse(progress['provenance']['versions'])
            finally:
                release.set()
            s=self.wait(i,'complete')
        self.assertEqual(s['provenance']['versions'][0]['actor']['model'],'current-writer')
        self.assertEqual(s['model_labels']['write'],'write-requested')
        self.assertEqual(s['provenance']['review']['actor']['status'],'not_called')
        self.assertEqual(len(s['usage']),1)

    def test_snapshot_isolation_and_legacy(self):
        p=atlas.demo_sources()[0]
        candidate=atlas.validated(self._packet(),[p])
        state=dict(provenance=atlas.empty_trace())
        atlas.snapshot(state,candidate,'model',atlas.actor())
        candidate['claims'].clear()
        state['report']['claims'][0]['evidence'][0]['quote']='mutated'
        self.assertEqual(state['provenance']['versions'][0]['report']['claims'][0]['evidence'][0]['quote'],
                         p['abstract'][:20])
        i=self.call('/api/runs',dict(question='旧记录测试',mode='demo',gate=False))['id']
        legacy=self.wait(i,'complete')
        del legacy['provenance']
        del legacy['coverage']
        self.a.save(legacy)
        archived=self.call('/api/runs/'+i+'/json')
        self.assertNotIn('provenance',archived)
        self.assertNotIn('coverage',archived)
        self.assertIn('尚无可用的检索归属记录',self.call('/api/runs/'+i+'/md').decode())
        self.assertIn('旧记录未保存版本溯源',self.call('/api/runs/'+i+'/md').decode())

    def test_stop_at_gate(self):
        i=self.call('/api/runs',{'question':'Model diagnostics','mode':'demo'})['id'];p='/api/runs/'+i
        self.wait(i,'paused');self.call(p+'/stop',{});self.wait(i,'stopped')
        self.call(p+'/resume',{});self.wait(i,'paused')
    def test_real_api_adapter_shape(self):
        base={'base':'http://127.0.0.1:9999/v1','model':'model','key':'key','provider':'openai'}
        with patch('atlas.request',return_value={'choices':[{'message':{'content':'{"value":"yes"}'}}]}) as m:
            x,_=atlas.model_request(base|{'kind':'chat'},'system',{})
            self.assertEqual(x,{'value':'yes'})
            self.assertEqual(m.call_args.args[0],base['base']+'/chat/completions')
            self.assertIn('max_completion_tokens',m.call_args.args[1])
        with patch('atlas.request',return_value={'content':[{'type':'text','text':'{"value":"yes"}'}]}) as m:
            x,_=atlas.model_request(base|{'kind':'anthropic'},'system',{})
            self.assertEqual(x,{'value':'yes'})
            self.assertEqual(m.call_args.args[2]['x-api-key'],'key')
    def test_no_invented_citations(self):
        x=atlas.validated({'claims':[{'statement':'Invented ref','evidence':[{'id':'S99','quote':'not a source'}]},
                                     {'statement':'Invented excerpt','evidence':[{'id':'S1','quote':'a long invented source'}]}]},atlas.demo_sources())
        self.assertEqual(x['claims'],[]);self.assertEqual(x['dropped_claims'],2)

class CoverageTest(unittest.TestCase):
    def test_missing_membership_is_not_negative_evidence(self):
        papers=[{"id":"S1","queries":["Q1"],"abstract":"some text"},
                {"id":"S2","queries":["not a planned query"],"abstract":"more"},
                {"id":"S3","queries":"Q2","abstract":"text"},{"id":"S4"}]
        result=atlas.query_coverage(["Q1","Q2"],papers,["S1","S2","S3","S4"])
        self.assertEqual(result["status"],"partial")
        self.assertEqual(result["unmapped_ids"],["S2","S3","S4"])
        self.assertEqual(result["rows"][1]["status"],"unknown")
        self.assertFalse(result["rows"][1]["abstract_ids"])
        missing=atlas.query_coverage(["Q3"],papers,[])
        self.assertEqual(missing["status"],"unavailable")
        self.assertEqual(missing["rows"][0]["status"],"unknown")
        self.assertEqual(atlas.query_coverage([],[],[])["status"],"unavailable")
        self.assertEqual(atlas.query_coverage(["Q1"],[],[])["rows"][0]["status"],"no_match")

    def test_duplicate_index_hits_preserve_each_query_once(self):
        paper=atlas.demo_sources()[0] | {"doi":"10.1/mock"}
        def records(q,n):
            return [paper | {"abstract":"" if q=="first" else "abstract on merged source"}]
        with patch.dict(os.environ,{"OPENALEX_API_KEY":""}), \
                patch("atlas.crossref",side_effect=records),patch("atlas.arxiv",side_effect=records):
            papers,warnings,calls=atlas.sources(["first","second"])
        self.assertEqual(len(papers),1)
        self.assertEqual((warnings,calls),([],4))
        self.assertEqual(papers[0]["queries"],["first","second"])
        result=atlas.query_coverage(["first","second","first"],papers*2,["S1","S1"])
        self.assertEqual([row["abstract_ids"] for row in result["rows"]],[["S1"],["S1"]])
        self.assertTrue(all(not r["metadata_ids"] for r in result["rows"]))


if __name__=='__main__':unittest.main()
