import json, os, subprocess, sys, tempfile, threading, time, unittest, urllib.request, urllib.error
from copy import deepcopy
from unittest.mock import patch
import atlas

class LaunchTest(unittest.TestCase):
    def test_redirected_ascii_startup(self):
        env = dict(os.environ, PYTHONIOENCODING='ascii', ATLAS_MODELS='[]')
        with tempfile.TemporaryDirectory() as work, tempfile.TemporaryFile() as log:
            with subprocess.Popen([sys.executable, '-B', '-S', atlas.__file__, '--port', '0'],
                                  env=env, cwd=work, stdout=log, stderr=subprocess.STDOUT) as child:
                try:
                    deadline = time.monotonic() + 8
                    while not os.fstat(log.fileno()).st_size and child.poll() is None:
                        if time.monotonic() >= deadline:
                            self.fail('No startup banner')
                        time.sleep(.02)
                    log.seek(0)
                    banner = log.readline().decode('ascii').strip()
                    self.assertRegex(banner, r'^Tryce Research .*http://127\.0\.0\.1:\d+$')
                    client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                    with client.open(banner.split()[-1] + '/api/config', timeout=3) as response:
                        self.assertEqual(json.load(response)['case_question'], atlas.CASE_QUESTION)
                finally:
                    child.kill()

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
        self.assertIn('## 结论与证据',md)
        self.assertNotIn('引文核查仅确认',md)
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
    def test_live_title_only_unknown_membership(self):
        ps = atlas.demo_sources()
        for p in ps:
            p.pop('queries', None)
        ps[1]['abstract'] = '  '
        ps[2]['abstract'] = ''
        with patch('atlas.sources', return_value=(ps, [], 1)):
            i = self.call('/api/runs', dict(question='合成检索测试', mode='live'))['id']
            path = '/api/runs/' + i
            self.wait(i, 'paused')
            self.call(path + '/continue', {'selected': ['S1', 'S2']})
            st = self.wait(i, 'complete')
            md = self.call(path + '/md').decode()
            self.assertIn('无法确认检索式与来源的归属', md)
            bib = md.split('## 文献\n')[1].split('\n## 研究轨迹')[0]
            self.assertRegex(bib, r'(?m)^- \[S2\] .* · 仅题录（本次无摘要）$')
            self.assertEqual(bib.count('仅题录'), 1)
            self.assertNotIn('[S3]', bib)
            self.assertEqual(self.call(path + '/json'), st)

    def test_live_excerpt_limit_counts_usable_abstracts_not_metadata(self):
        template=atlas.demo_sources()[0]
        papers=[template|dict(id=f'S{i}', title=f'条目{i}', abstract='短' if i<=6 else template['abstract'])
                for i in range(1,13)]
        with patch('atlas.sources',return_value=(papers,[],1)):
            i=self.call('/api/runs',dict(question='摘录覆盖检查',mode='live'))['id']
            p='/api/runs/'+i
            self.wait(i,'paused')
            self.call(p+'/continue',{'selected':[s['id'] for s in papers if s['id']!='S8']})
            st=self.wait(i,'complete')
            md=self.call(p+'/md').decode()
        self.assertEqual(st['synthesis'],'extractive')
        self.assertEqual(st['usage'],[])
        self.assertIn('[S7] 摘要片段：'+template['abstract'][:195],md)
        self.assertNotIn('暂无通过证据检查的主张。',md)
        self.assertEqual([x['evidence'][0]['id'] for x in st['report']['claims']],
                         ['S7','S9','S10','S11','S12'])
        metadata=[s|{'abstract':''} for s in papers]
        self.assertEqual(atlas.excerpts(metadata,False)['claims'],[])
        mixed=metadata[:2]+[s|{'abstract':template['abstract']} for s in papers[2:]]
        capped=atlas.excerpts(mixed,False)
        self.assertEqual([x['evidence'][0]['id'] for x in capped['claims']],
                         ['S3','S4','S5','S6','S7','S8'])
        self.assertEqual(self.call(p+'/json'),st)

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
            md=self.call('/api/runs/'+i+'/md').decode()
            notice='以下为内置核对清单，不是模型评审意见。'
            self.assertIn('## 反方审查\n\n'+notice+'\n\n- '+st['review'][0],md)
            for change in ({'status':'stopped'}, {'review':['与存档不一致']}, {'mode':'demo'}):
                self.assertNotIn(notice,atlas.markdown(st|change))
            older=deepcopy(st)
            older.pop('provenance')
            self.assertNotIn(notice,atlas.markdown(older))
            self.assertIn(' · [来源页 S1](<https://doi.org/10.example/1>)',md)
            self.assertEqual(self.call('/api/runs/'+i+'/json'),st)
    def test_live_audit_distinguishes_selected_records_from_abstracts(self):
        question = "不同检索来源的摘要覆盖"
        ps = atlas.demo_sources()
        ps[1]['abstract'] = ''
        ps[2]['abstract'] = ' \t\n '
        for p in ps:
            p['queries'] = [question]
        for selected, counts in (
                (['S1', 'S3'], (2, 1, 1)),
                (['S2', 'S3'], (2, 0, 2)),
                (['S1', 'S4'], (2, 2, 0))):
            with self.subTest(selected=selected), patch('atlas.sources', return_value=(ps, [], 1)):
                i = self.call('/api/runs', {'question': question, 'mode': 'live'})['id']
                path = '/api/runs/' + i
                self.wait(i, 'paused')
                message = '已选来源 %d 条 · 有摘要 %d 条 · 仅题录 %d 条' % counts
                # The provisional select-all state must not be reported as a
                # confirmed choice (before the user confirms the selected subset).
                self.assertNotIn('已选来源 ', self.call(path + '/md').decode().split('## 研究轨迹')[1])
                self.call(path + '/continue', {'selected': selected})
                st = self.wait(i, 'complete')
                self.assertEqual(st['selected'], selected)
                self.assertEqual([e['message'] for e in st['events'] if e['message'].startswith('已选来源 ')], [message])
                self.assertNotIn('证据已选定 · 2 条', [e['message'] for e in st['events']])
                self.assertIn(message, self.call(path + '/md').decode().split('## 研究轨迹')[1])
                self.assertEqual(self.call(path + '/json'), st)
                self.assertEqual(st['usage'], [])

    def test_source_navigation_is_local_to_each_current_claim(self):
        papers=atlas.demo_sources()
        for p in papers:
            p['url']='https://example.org/paper/'+p['id']
        papers[1]['url']='https://example.org/issue(2)?v=1&n=2'
        refs=[dict(id=p['id'],quote=p['abstract']) for p in papers[:2]]
        c=dict(statement='合成主张',evidence=[refs[1],refs[0],refs[1]],caveat='')
        st=dict(question='合成问题',mode='live',status='complete',sources=papers,
                selected=['S1','S2','S3'],report=dict(claims=[c,c]))
        copy=deepcopy(st)
        md=atlas.markdown(st)
        self.assertEqual(st,copy)
        link=' · [来源页 S2](<https://example.org/issue(2)?v=1&amp;n=2>)'
        self.assertEqual(md.count('[S2] 摘要片段：'+refs[1]['quote']+link),2)
        self.assertEqual(md.count('[来源页 S1]'),2)
        self.assertEqual(md.count('[来源页 '),4)
        self.assertNotIn('[来源页 ',md.split('## 局限')[1])
        self.assertNotIn('example.org/paper/S4',md)
        for change in [dict(mode='demo'),dict(status='interrupted'),dict(selected=[]),
                       dict(sources=papers+papers),dict(sources=[p|{'abstract':'另一个摘录'} for p in papers])]:
            self.assertNotIn('[来源页 ',atlas.markdown(st|change))

    def test_source_link_skips_unusable_saved_destinations(self):
        p=atlas.demo_sources()[0]
        ref=dict(id='S1',quote=p['abstract'])
        st=dict(mode='live',status='complete',sources=[p],selected=['S1'])
        for url in ('', None,'http://example.org/1','https://@example.org/',
                    'https://example.org:99999/','https://bad..example.org',
                    'https://localhost/','https://127.0.0.1/','https://[::1]/',
                    'https://example.org/a b','https://example.org/bad%xx',
                    'https://example.org/path>)[other](<https://example.net/',
                    'https://example.org/path\nother',r'https://example.org/\other'):
            with self.subTest(url=url):
                p['url']=url
                self.assertEqual(atlas.source_page(st,ref),'')

    def test_live_quote_match_is_not_semantic_support(self):
        # A correct citation can still contradict a model's statement.
        self._providers()
        question = "新方法是否提高了问答准确率？"
        quote = "在相同测试集上，新方法未提高问答准确率。"
        claim = "新方法提高了问答准确率。"
        source = atlas.demo_sources()[0] | dict(title="合成问答对照", abstract=quote,
                                                  queries=[question], url="")
        packet = {"claims":[{"statement":claim, "evidence":[{"id":"S1","quote":quote}]}]}
        with patch("atlas.sources",return_value=([source],[],1)), \
                patch("atlas.model_request",side_effect=[(packet,{}),({"issues":[]},{})]) as calls:
            i=self.call("/api/runs",dict(question=question,mode="live",gate=False,
                models={"write":"write","review":"review"}))["id"]
            st=self.wait(i,"complete")
        self.assertEqual(calls.call_count,2)
        self.assertEqual(st["provenance"]["current"],"v1")
        self.assertEqual(st["provenance"]["review"]["issues"],[])
        self.assertEqual(st["report"]["dropped_claims"],0)
        path="/api/runs/"+i
        md=self.call(path+"/md").decode()
        self.assertIn(claim,md)
        self.assertIn(quote,md)
        self.assertIn("## 研究主张与引文",md)
        self.assertIn("引文核查仅确认所选摘要中有这段文字，不判断摘要是否支持主张。",md.split("## 研究主张与引文")[0])
        self.assertEqual(self.call(path+"/json"),st)

    def test_resumes_failed_retrieval(self):
        with patch('atlas.sources',return_value=([],['fixture error'],1)):
            i=self.call('/api/runs',{'question':'LLM evidence','mode':'live','gate':False})['id']
            failed=self.wait(i,'failed')
            self.assertEqual(failed['stage'],1)
            self.assertEqual(failed['coverage']['rows'][0]['status'],'no_match')
            self.assertIn('不表示不存在相关研究',atlas.markdown(failed))
            md=self.call('/api/runs/'+i+'/md').decode()
            self.assertIn('尚未保存报告，无法判断是否有主张通过证据检查。',md)
            self.assertNotIn('暂无通过证据检查的主张。',md)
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

    def test_live_token_names_only_in_claim_text(self):
        def packet(prefix):
            x = self._packet(prefix + ' <mask> <unk> <em>word</em> <MASK> <pad x>')
            c = x['claims'][0]
            c['caveat'] = 'Only <pad> and <eos>'
            c['evidence'][0]['quote'] += '<mask>'
            x['limitations'] = ['Other <pad>']
            return x
        self.assertEqual(atlas.validated(packet('A'), atlas.demo_sources())['claims'][0]['statement'], 'A word')
        st = self._run_fixture([(packet('A'),{}),({'issues':['Revisit']},{}),(packet('B'),{})])
        saved = self.call('/api/runs/'+st['id']+'/json')
        self.assertEqual(len(saved['provenance']['versions']), 2)
        for prefix, version in zip('AB', saved['provenance']['versions']):
            report = version['report']
            c = report['claims'][0]
            self.assertEqual(c['statement'], prefix + ' <mask> <unk> word')
            self.assertEqual(c['caveat'], 'Only <pad> and <eos>')
            self.assertEqual(c['evidence'], self._packet()['claims'][0]['evidence'])
            self.assertEqual(report['limitations'], ['Other'])

    def test_saved_claims_link_their_own_sources(self):
        st=self._run_fixture([(self._packet(),{}),({'issues':['检查证据范围']},{}),
                              (self._packet('新主张','S2'),{})])
        path='/api/runs/'+st['id']
        for p in st['sources']:
            p['url']='https://example.org/paper/'+p['id']
        refs=st['provenance']['versions'][0]['report']['claims'][0]['evidence']
        refs.append(deepcopy(refs[0]))
        self.a.save(st)
        md=self.call(path+'/md').decode()
        current,history=md.split('### v1 · ')
        old,new=history.split('### v2 · ')
        for part,sid in ((current,'S2'),(old,'S1'),(new,'S2')):
            self.assertEqual(part.count('[来源页 '),1)
            self.assertIn(f'[来源页 {sid}](<https://example.org/paper/{sid}>)',part)
        self.assertEqual(self.call(path+'/json'),st)
        self.assertNotIn('[来源页 ',atlas.markdown(st|{'status':'interrupted'}))
        self.assertNotIn('[来源页 S1]',atlas.markdown(st|{'selected':['S2']}))
        refs[0]['quote']='未收录的引文'
        self.assertEqual(atlas.markdown(st).count('[来源页 S1]'),1)

    def test_literal_live_bibliography_titles(self):
        st=self._run_fixture([(self._packet(),{}),({'issues':[]},{})])
        title='Evaluating *few-shot* labels with [MASK] and `delta`'
        st['sources'][0].update(title=title,url='https://example.org/article')
        st['sources'][1].update(title='~~pilot~~ estimates',abstract='',url='')
        st['sources'].extend([dict(id='S3',title='Plain title',abstract='Available',url=''),
                              dict(id='S4',title='Excluded title',abstract='',url='')])
        st['selected'].append('S3')
        self.a.save(st)
        path='/api/runs/'+st['id']
        md=self.call(path+'/md').decode()
        self.assertIn('- [S1] `` '+title+' `` · https://example.org/article',md)
        self.assertIn('- [S2] ` ~~pilot~~ estimates ` · 仅题录（本次无摘要）',md)
        self.assertIn('- [S3] Plain title\n',md)
        self.assertNotIn('Excluded title',md)
        self.assertEqual(self.call(path+'/json'),st)
        self.assertIn('- [S1] '+title,atlas.markdown(st|{'mode':'demo'}))

    def test_literal_live_excerpt_in_current_and_saved_markdown(self):
        st=self._run_fixture([(self._packet(),{}),({'issues':[]},{})])
        quote=r'α *score* + β `delta` uses x_1, ~~y~~, [a](b) and \(α < β\).'
        escaped='`` '+quote+' ``'
        st['sources'][0].update(abstract=quote,url='https://example.org/article')
        for report in (st['report'],st['provenance']['versions'][0]['report']):
            report['claims'][0]['evidence'][0]['quote']=quote
        self.a.save(st)
        path='/api/runs/'+st['id']
        md=self.call(path+'/md').decode()
        self.assertEqual(md.count('摘要片段：'+escaped),2)
        self.assertEqual(md.count(escaped+' · [来源页 S1](<https://example.org/article>)'),2)
        self.assertEqual(self.call(path+'/json'),st)
        self.assertIn('摘要片段：'+quote,atlas.markdown(st|{'mode':'demo'}))

    def test_claim_line_separates_uncertain_refs_from_matching_passages(self):
        valid = self._packet('甲', 'S1')['claims'][0]
        missing = self._packet('乙', 'S2')['claims'][0]
        mixed = dict(statement='丙', evidence=valid['evidence'] + missing['evidence'])
        packet = dict(claims=[valid, missing, mixed])
        st = self._run_fixture([(packet, {}), (dict(issues=[]), {})])
        st['sources'][1]['abstract'] = ''
        self.a.save(st)
        path = '/api/runs/' + st['id']
        md = self.call(path + '/md').decode()
        self.assertIn('- 甲 [S1]\n', md)
        self.assertIn('- 乙（引文待核对）\n', md)
        self.assertIn('- 丙 [S1]（另有引文待核对）\n', md)
        self.assertIn('[S2] 引文待核对：缺少摘要', md)
        self.assertEqual(self.call(path + '/json'), st)

    def test_recipient_rechecks_saved_quotes_in_live_markdown(self):
        st=self._run_fixture([(self._packet(),{}),({'issues':['检查范围']},{}),
                              (self._packet('新主张','S2'),{})])
        path='/api/runs/'+st['id']
        original=self.call(path+'/md').decode()
        self.assertNotIn('引文待核对',original)
        stale=deepcopy(st)
        for p in stale['sources']:
            p.update(abstract='不同的摘要内容',url='https://example.org/'+p['id'])
        self.a.save(stale)
        md=self.call(path+'/md').decode()
        self.assertEqual(md.count('引文待核对：保存的摘要中未找到这段文字'),3)
        self.assertNotIn('引文核查仅确认',md)
        self.assertNotIn('[来源页 ',md)
        self.assertNotIn('摘要片段：',md)
        self.assertEqual(self.call(path+'/json'),stale)
        quote=st['report']['claims'][0]['evidence'][0]['quote']
        for changes,why in [({'selected':['S1']},'未选中该来源'),
                            ({'sources':st['sources'][:1]},'缺少来源记录'),
                            ({'sources':st['sources']*2},'来源编号重复'),
                            ({'sources':[p|dict(abstract=' ') for p in st['sources']]},'缺少摘要')]:
            check=atlas.markdown(st|changes)
            self.assertIn('[S2] 引文待核对：'+why,check)
            self.assertNotIn(quote,check)
        older=deepcopy(st)
        del older['provenance']['versions'][0]['report']['claims'][0]['evidence'][0]['quote']
        check=atlas.markdown(older)
        self.assertIn('[S1] 引文待核对：缺少引文',check)
        self.assertIn('[S2] 摘要片段：'+quote,check)
        self.assertNotIn('引文核查仅确认',check)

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
        markers=['## 研究主张与引文 · 当前修订稿 v2','新稿收窄范围',
                 '## 反方审查 · R1 针对初稿 v1，不是对修订稿 v2 的评审','原论断超出摘录范围。',
                 '### v1 · 初稿（非当前版本）','初稿断言']
        positions=[md.index(text) for text in markers]
        self.assertEqual(positions,sorted(positions))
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

    def test_live_handoff_requires_matching_snapshots_and_review(self):
        st=self._run_fixture([(self._packet(),{}),({'issues':['针对初稿的意见']},{}),
                              (self._packet('修订后的陈述'),{})])
        for field,path,value in [
            ('status',(), 'interrupted'),('revised',(),False),('review',(),['不同的意见']),
            ('report',(),st['provenance']['versions'][0]['report']),
            ('current',('provenance',),'v1'),('schema',('provenance',),2),
            ('origin',('provenance','review'),'checklist'),
            ('status',('provenance','review','actor'),'failed'),
            ('version',('provenance','review'),'v2'),
            ('status',('provenance','revision'),'unchanged'),
            ('review_id',('provenance','versions',1),'other'),
            ('kind',('provenance','versions',0),'revision'),
        ]:
            with self.subTest(path=path,field=field):
                changed=deepcopy(st)
                entry=changed
                for key in path:
                    entry=entry[key]
                entry[field]=value
                md=atlas.markdown(changed)
                self.assertIn('## 研究主张与引文\n',md)
                self.assertIn('## 反方审查\n',md)
                self.assertNotIn('（非当前版本）',md)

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
                self.assertIn('## 反方审查\n',atlas.markdown(s))
                self.assertEqual('以下为内置核对清单，不是模型评审意见。' in atlas.markdown(s),origin=='checklist')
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
    def test_live_gap_queries_keep_special_tokens_in_coverage_and_trace(self):
        queries = ["BERT <mask> token", "BERT <unk> token"]
        papers = [dict(id="S1", title="Index", url="", abstract="", queries=queries[:1])]
        state = dict(mode="live", status="complete", question="BERT", sources=papers,
                     selected=["S1"], plan={"queries": queries},
                     coverage=atlas.query_coverage(queries, papers, ["S1"]))
        saved = deepcopy(state)
        md = atlas.markdown(state)
        self.assertEqual(state, saved)
        self.assertIn("Q1 · ` BERT <mask> token `：已选仅有题录", md)
        self.assertIn("Q2 · ` BERT <unk> token `：本次保留结果无匹配", md)
        self.assertIn("检索式：` BERT <mask> token `；` BERT <unk> token `", md)
        for mode in ("case", "demo"):
            self.assertIn("Q1 · BERT <mask> token：", str(atlas.coverage_markdown(dict(state, mode=mode))))


    def test_live_markdown_distinguishes_empty_results_from_retrieval_failures(self):
        queries = ["q-a", "q-b"]
        notice = "本次运行曾有检索请求失败。告警未标明对应的检索式，不能据此认定检索已完整执行。"
        def run(failed):
            def fetch(name):
                def by_query(q, n):
                    if q == "q-a":
                        return [atlas.demo_sources()[0]]
                    if name in failed:
                        raise TimeoutError("private detail")
                    return []
                return by_query
            with patch.dict(os.environ, {"OPENALEX_API_KEY": ""}), \
                    patch("atlas.crossref", fetch("Crossref")), patch("atlas.arxiv", fetch("arXiv")):
                papers, warnings, attempts = atlas.sources(queries)
            self.assertEqual((attempts, len(warnings)), (4, len(failed)))
            state = dict(mode="live", status="complete", question="test", sources=papers,
                         selected=["S1"], warnings=warnings, plan={"queries": queries},
                         coverage=atlas.query_coverage(queries, papers, ["S1"]))
            saved = deepcopy(state)
            md = atlas.markdown(state)
            self.assertEqual(state, saved)
            self.assertIn("Q2 · q-b：本次保留结果无匹配", md)
            return md

        clean = run([])
        self.assertNotIn(notice, clean)
        for failed in [["Crossref"], ["Crossref", "arXiv"]]:
            md = run(failed)
            self.assertEqual(md.count(notice), 1)
            self.assertLess(md.index(notice), md.index("Q1 ·"))
            self.assertEqual(md.replace(notice + "\n", ""), clean)

    def test_retrieval_notice_is_scoped_and_never_echoes_warnings(self):
        base = dict(mode="live", coverage=atlas.query_coverage(["a"], [], []))
        original = atlas.coverage_markdown(base)
        for warnings in (None, "Crossref: TimeoutError", [None, {}], ["write · HTTP 503"],
                         ["Other: TimeoutError"], ["arXiv: TimeoutError private detail"],
                         ["Crossref: HTTP 200"], ["OpenAlex: HTTP 429\nextra"]):
            self.assertEqual(atlas.coverage_markdown(dict(base, warnings=warnings)), original)
        for warning in ("OpenAlex: HTTP 429", "arXiv: URLError", "Crossref: JSONDecodeError"):
            state = dict(base, warnings=[warning, "private detail"])
            lines = atlas.coverage_markdown(state)
            self.assertEqual(len(lines), len(original) + 1)
            self.assertNotIn(warning, str(lines))
            self.assertNotIn("private detail", str(lines))
            for mode in ("demo", "case"):
                self.assertEqual(atlas.coverage_markdown(dict(state, mode=mode)),
                                 atlas.coverage_markdown(dict(base, mode=mode)))
            legacy = atlas.coverage_markdown(dict(state, coverage=None))
            self.assertIn("曾有检索请求失败", str(legacy))
            self.assertIn("尚无可用的检索归属记录", str(legacy))
            self.assertNotIn(warning, str(legacy))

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

    def test_source_title_collision_never_bridges_dois(self):
        def hit(doi,abstract,title='Same title'):
            return dict(title=title,doi=doi,abstract=abstract,origin='Crossref')
        def records(q,n):
            if q=='first':return [hit('', 'ambiguous'),hit('10.1/a','')]
            return [hit('10.1/b','rival'),hit('10.1/a','correct','Other wording')]
        with patch.dict(os.environ,{"OPENALEX_API_KEY":""}), \
                patch("atlas.crossref",side_effect=records),patch("atlas.arxiv",return_value=[]):
            papers,warnings,calls=atlas.sources(["first","second"])
        self.assertEqual((warnings,calls),([],4))
        self.assertEqual([(p['doi'],p['abstract'],p['queries']) for p in papers],
                         [('10.1/a','correct',['first','second']),('','ambiguous',['first']),
                          ('10.1/b','rival',['second'])])

    def test_source_unique_title_retains_later_doi(self):
        paper=atlas.demo_sources()[0]
        with patch.dict(os.environ,{"OPENALEX_API_KEY":""}), \
                patch("atlas.crossref",return_value=[paper | dict(doi='',abstract='')]), \
                patch("atlas.arxiv",return_value=[paper | dict(doi='10.1/a',abstract='text')]):
            papers,warnings,calls=atlas.sources(["first"])
        self.assertEqual((warnings,calls),([],2))
        self.assertEqual([(p['doi'],p['abstract']) for p in papers],[('10.1/a','text')])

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
