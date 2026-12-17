const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(process.argv[2],'utf8');
const script=html.match(/<script>([\s\S]*?)<\/script>/)[1];
assert.ok(!script.includes("fetch('/api/'"));
assert.match(html,/Tryce Research/);
assert.match(html,/id="coverage"/);
assert.match(html,/data-tab="review"/);
assert.match(html,/id="retryDialog"/);
const {rememberSelection,selectionFor}=vm.runInNewContext(
  script.slice(script.indexOf('const selectionDrafts ='),script.indexOf('function updateSelection()'))+
  '\n({rememberSelection,selectionFor})',{});
const byCitation=vm.runInNewContext(
  script.slice(script.indexOf('function visibleSources('),script.indexOf('const selectionDrafts ='))+
  '\nvisibleSources',{run:{sources:[{id:'S1',abstract:'x'},{id:'S10',title:'Work [S1]'}]},
    choice:new Set(['S1']),$:id=>({value:id==='#search'?searchText:filterMode})});
let searchText=' [s1] ',filterMode='all';
const matches=()=>Array.from(byCitation(),s=>s.id).join(',');
assert.equal(matches(),'S1');
searchText='[S10]';filterMode='selected';assert.equal(matches(),'');
filterMode='metadata';assert.equal(matches(),'S10');
filterMode='all';searchText='S1';assert.equal(matches(),'S1,S10');
searchText='work [s1]';assert.equal(matches(),'S10');
const gate={id:'a',status:'paused',selected:['S1','S2'],sources:[{id:'S1'},{id:'S2'}],events:[],updated:'t'};
const picks=g=>Array.from(selectionFor(g)).join(',');
rememberSelection(gate,new Set());
assert.equal(picks({...gate,id:'b'}),'S1,S2');
assert.equal(picks(gate),'');
for(const changed of [{updated:'later'},{selected:['S2']},{events:['stop','resume']},
                      {sources:[{id:'S1',title:'replaced'},{id:'S2'}]},{status:'complete'},{status:'stopped'}]){
  const draft=new Set(['S1']);
  rememberSelection(gate,draft);
  draft.clear();
  assert.equal(picks(gate),'S1');
  assert.equal(picks({...gate,...changed}),(changed.selected || gate.selected).join(','));
  assert.equal(picks(gate),'S1,S2');
}
const keepDraftView=vm.runInNewContext(
  script.slice(script.indexOf('function keepDraftView('),script.indexOf('async function load('))+
  '\nkeepDraftView',{});
const reading={id:'a',mode:'live',status:'running',report:{claims:[{statement:'初稿'}]},sources:[{id:'S1'}]};
assert.equal(keepDraftView(reading,JSON.parse(JSON.stringify(reading)),'report',false),true);
for(const change of [{id:'b'},{status:'complete'},{report:{claims:[]}},{sources:[]},{warnings:['new']}])
  assert.equal(keepDraftView(reading,{...reading,...change},'report',false),false);
assert.equal(keepDraftView(reading,reading,'report',true),false);
const browsing={...reading,report:null};
assert.equal(keepDraftView(browsing,JSON.parse(JSON.stringify(browsing)),'evidence',false),true);
for(const change of [{id:'b'},{status:'complete'},{sources:[]},{coverage:{rows:[]}},{report:reading.report}])
  assert.equal(keepDraftView(browsing,{...browsing,...change},'evidence',false),false);
assert.equal(keepDraftView(browsing,browsing,'evidence',true),false);
assert.equal(keepDraftView(browsing,browsing,'report',false),false);
assert.equal(keepDraftView(browsing,browsing,'review',false),false);
assert.equal(keepDraftView(browsing,browsing,'audit',false),false);
assert.equal(keepDraftView(null,reading,'report',false),false);
const exportInfo=vm.runInNewContext(
  script.slice(script.indexOf('function exportInfo('),script.indexOf('function paint('))+
  '\nexportInfo',{});
const comparison=vm.runInNewContext(
  script.slice(script.indexOf('function completedComparison('),script.indexOf('function paint('))+
  '\ncompletedComparison',{});
const pair=[{id:'v1',kind:'draft',report:{}},{id:'v2',kind:'revision',report:{}}];
const saved={current:'v2',revision:{status:'applied'},versions:pair};
const finished={mode:'live',status:'complete',report:{},provenance:saved};
assert.equal(comparison(finished),true);
for(const patch of [{mode:'case'},{mode:'demo'},{report:null},{status:'interrupted'},
  {status:'stopped'},{status:'failed'},{provenance:null},{provenance:{...saved,current:'v1'}},
  {provenance:{...saved,revision:{status:'skipped'}}},{provenance:{...saved,versions:pair.slice(0,1)}},
  {provenance:{...saved,versions:[pair[0],pair[0]]}}]) assert.equal(comparison({...finished,...patch}),false);
const live=exportInfo('live','complete');
assert.equal(live.md,'阅读报告 · Markdown');
assert.equal(live.json,'完整记录 · JSON');
assert.match(live.note,/检索式.*旧稿.*评审意见.*模型调用记录.*JSON.*未选来源/);
for(const state of ['stopped','interrupted','failed']) {
  assert.equal(exportInfo('live',state).md,'未完成报告 · Markdown');
  assert.equal(exportInfo('live',state).note,live.note);
  assert.equal(exportInfo('case',state),null);
}
for(const state of ['paused','running','queued']) assert.equal(exportInfo('live',state),null);
assert.equal(exportInfo('case','complete').md,'给同事读 · Markdown');
assert.equal(exportInfo('demo','complete').md,'MD');
for(const mode of ['case','demo']) assert.equal(exportInfo(mode,'complete').note,undefined);
const recovery=vm.runInNewContext(
  script.slice(script.indexOf('function reviewRecovery('),script.indexOf('function showRecovery('))+
  '\nreviewRecovery',{});
const interrupted={id:'demo-id',mode:'live',status:'interrupted',usage:[],
  review_retry:{call_id:'C3',reason:'unknown',profile:'critic',model:'local-reviewer'}};
const warning=recovery(interrupted);
assert.equal(warning.call,'C3');
assert.match(warning.risk,/重复计费/);
assert.equal(warning.blocked,'');
assert.equal(recovery({...interrupted,mode:'demo'}),null);
assert.equal(recovery({...interrupted,status:'running'}),null);
assert.equal(recovery({...interrupted,review_retry:undefined}),null);
assert.match(recovery({...interrupted,usage:Array(12)}).blocked,/上限/);
assert.match(recovery({...interrupted,review_retry:{...interrupted.review_retry,call_id:''}}).blocked,/不能重试/);
for(const reason of ['failed','incompatible']) {
  const retry=recovery({...interrupted,status:'complete',review_retry:{...interrupted.review_retry,reason}});
  assert.equal(retry.blocked,'');
  assert.notEqual(retry.title,warning.title);
  assert.match(retry.risk,/费用/);
}
const fragment=script.slice(script.indexOf('const fixture ='),script.indexOf('function selectionMode'));
const runner=vm.runInNewContext(fragment+`
(async()=>{
 const k=await api('config');
 const a=await api('runs',{mode:'demo',gate:true,question:k.demo_question});
 const paused=await api('runs/'+a.id);
 const stopped=await api('runs/'+a.id+'/stop',{});
 const resumed=await api('runs/'+a.id+'/resume',{});
 const b=await api('runs/'+a.id+'/continue',{selected:['S2','S2']});
 const all=await api('runs',{mode:'demo',gate:false,question:k.demo_question});
 const limited=coverageProjection(all,new Set(['S1']));
 const partial=coverageProjection({...all,coverage:{...all.coverage,status:'partial',unmapped_ids:['X']}},new Set(['S1']));
 const onlyMeta=coverageProjection({...all,sources:all.sources.map(s=>({...s,abstract:' '}))},new Set(['S2']));
 const legacy=coverageProjection({...all,coverage:undefined},new Set());
 return {limited,partial,onlyMeta,legacy,paused,stopped,resumed,b,all,md:previewExport(b,'md'),json:previewExport(b,'json')};
})()`,{});
runner.then(({limited,partial,onlyMeta,legacy,paused,stopped,resumed,b,all,md,json})=>{
 assert.equal(paused.status,'paused');
 assert.equal(stopped.status,'stopped');
 assert.equal(resumed.status,'paused');
 for(const item of [paused,stopped,resumed]){
   assert.equal(item.report,undefined);
   assert.equal(item.provenance,undefined);
   assert.equal(item.review.length,0);
   assert.ok(!item.events.some(e=>e.message.startsWith('证据已选定')));
 }
 assert.equal(b.status,'complete');
 const selectedEvents=record=>record.events.filter(e=>e.message.startsWith('证据已选定')).map(e=>e.message).join('|');
 assert.equal(selectedEvents(b),'证据已选定 · 1 条');
 assert.equal(selectedEvents(all),'证据已选定 · 4 条');
 assert.equal(b.selected.join(','),'S2');
 assert.ok(b.events.some(e=>e.message==='检索完成 · 4 条去重记录'));
 assert.equal(legacy,null);
 assert.equal(limited.rows[1].status,'excluded');
 assert.equal(limited.rows[2].status,'no_match');
 assert.equal(partial.rows[2].status,'unknown');
 assert.equal(onlyMeta.rows[0].status,'metadata_only');
 assert.equal(onlyMeta.rows[0].metadata_ids.join(','),'S2');
 assert.equal(b.coverage.rows.length,3);
 assert.equal(b.coverage.rows[0].abstract_ids.join(','),'S2');
 assert.equal(b.coverage.rows[0].excluded_ids.join(','),'S1,S3');
 assert.equal(b.coverage.rows[1].abstract_ids.join(','),'S2');
 assert.equal(b.coverage.rows[1].excluded_ids.join(','),'S4');
 assert.equal(b.coverage.rows[2].status,'no_match');
 assert.equal(all.coverage.rows[0].abstract_ids.join(','),'S1,S2,S3');
 assert.equal(b.provenance.current,'v2');
 assert.equal(b.provenance.review.origin,'demo');
 assert.equal(b.provenance.review.actor.status,'not_called');
 assert.equal(b.provenance.versions.length,2);
 for(const report of [b.report,...b.provenance.versions.map(v=>v.report)]){
   assert.equal(report.claims.length,1);
   assert.ok(report.claims[0].evidence.every(e=>e.id==='S2'));
 }
 assert.equal(all.provenance.versions[0].report.claims.length,all.sources.length);
 assert.ok(md.startsWith('data:text/markdown'));
 const decoded=decodeURIComponent(md);
 for(const pattern of [/V1 初稿/,/V2 修订稿/,/演示评审意见/,/\[S2\]/])assert.match(decoded,pattern);
 assert.match(decoded,/## 检索覆盖/);
 assert.doesNotMatch(decoded,/什么证据能回答 Q2|建议对照（尚未执行）/);
 assert.match(decoded,/已选摘要：S2；已选元数据：无；已排除：S1、S3/);
 assert.match(decoded,/Q3 .*保留结果无匹配/);
 assert.doesNotMatch(decoded,/\[S[134]\]/);
 const exported=JSON.parse(decodeURIComponent(json.split(',')[1]));
 assert.equal(selectedEvents(exported),'证据已选定 · 1 条');
 assert.deepEqual(exported.coverage,JSON.parse(JSON.stringify(b.coverage)));
 assert.equal(exported.provenance.versions.length,2);
 assert.deepEqual(exported.provenance.versions[1].report,exported.report);
 console.log('Offline preview: paused privacy, source selection, query coverage and gaps, two-version review and exports OK');
}).catch(e=>{console.error(e);process.exitCode=1});

// The public case is real cited material with an editorial replay, not a
// synthetic paper, a live retrieval, or an automatically verified conclusion.
assert.match(html,/id="openCase"/);
const caseRunner=vm.runInNewContext(fragment+`
(async()=>{
 const c=await api('config');
 const p=await api('runs',{mode:'case',gate:false,question:'ignored',models:{review:'ignored'}});
 if(c.case_question!==p.question || p.status!=='paused') throw Error('Case must be pinned and gated');
 let denied=0;
 for(const f of [
   ()=>api('runs',{mode:'case',case_id:'other'}),
   ()=>api('runs/'+p.id+'/continue',{selected:[]}),
   ()=>api('runs/'+p.id+'/continue',{selected:['S2']}),
   ()=>Promise.resolve(previewExport(p,'md'))
 ]) try { await f(); } catch { denied++; }
 const done=await api('runs/'+p.id+'/continue',{selected:['S1']});
 return {p,denied,done,gap:c.case_gap_check,md:previewExport(done,'md'),json:previewExport(done,'json')};
})()`,{});
caseRunner.then(({p,denied,done,gap,md,json})=>{
 assert.equal(denied,4);
 assert.equal(p.report,undefined);
 assert.equal(p.provenance,undefined);
 assert.equal(p.mode,'case');
 assert.equal(done.usage.length,0);
 assert.equal(done.search_calls,0);
 assert.equal(done.sources.length,1);
 assert.equal(done.coverage.rows[0].status,'available');
 assert.equal(done.coverage.rows[1].status,'no_match');
 assert.equal(done.provenance.review.origin,'editorial');
 const exported=JSON.parse(decodeURIComponent(json.split(',')[1]));
 const markdown=decodeURIComponent(md.split(',')[1]);
 assert.equal(exported.case_id,'lost-in-the-middle-v1');
 assert.equal(exported.provenance.versions.length,2);
 assert.equal(exported.provenance.current,'v2');
 assert.ok(markdown.includes(exported.sources[0].url));
 assert.ok(markdown.includes(exported.sources[0].locator));
 assert.ok(markdown.includes(exported.provenance.review.issues[0].text));
 assert.match(gap,/尚未执行.*中文临床问答.*开头、中间和结尾.*逐题配对.*准确率差.*置信区间/);
 assert.equal(markdown.split(gap).length,2);
 assert.ok(markdown.indexOf('## Q2 · 尚未回答') < markdown.indexOf('### 什么证据能回答 Q2？'));
 assert.ok(markdown.indexOf('### 什么证据能回答 Q2？') < markdown.indexOf(gap));
 assert.ok(markdown.indexOf(gap) < markdown.indexOf('## 为什么修订'));
 assert.equal(exported.case_gap_check,undefined);
 assert.ok(!JSON.stringify(exported).includes(gap));
 assert.equal(exported.coverage.rows[1].abstract_ids.length,0);
 assert.match(markdown,/未调用模型/);
 for (const v of exported.provenance.versions){
   assert.equal(v.origin,'editorial');
   const c=v.report.claims[0],e=c.evidence[0];
   assert.equal(e.id,'S1');
   assert.ok(exported.sources[0].abstract.includes(e.quote));
   assert.ok(markdown.includes(c.statement));
   assert.ok(markdown.includes(e.quote));
 }
 console.log('Offline paper case: source gate, gap, editorial revisions and matching exports OK');
}).catch(e=>{console.error(e);process.exitCode=1});

// A lost confirmation response and a concurrent confirmation are ambiguous.
// Re-read once, without re-posting, overwriting a paused draft or interrupting navigation.
(async()=>{
 for(const scenario of ['complete','paused','leaveBeforeRead','leaveDuringRead','readFailed']){
   const calls=[],messages=[],paints=[];
   const ctx={
     run:gate,choice:new Set(['S2']),epoch:1,mutation:false,tab:'evidence',
     error:e=>messages.push(e.message||e),paint:()=>paints.push(ctx.tab),
     reviewRecovery:()=>false,keepDraftView:()=>false,refreshHistory:async()=>{},
     api:async(path,data)=>{
       calls.push(path);
       if(data){
         if(scenario==='leaveBeforeRead') ctx.epoch++;
         throw Error('confirmation unavailable');
       }
       if(scenario==='leaveDuringRead') ctx.epoch++;
       if(scenario==='readFailed') throw Error('read unavailable');
       return scenario==='paused'?{...gate}:{...gate,status:'complete',selected:['S1']};
     }
   };
   await vm.runInNewContext(
     script.slice(script.indexOf('const selectionDrafts ='),script.indexOf('function updateSelection()'))+
     script.slice(script.indexOf('async function load('),script.indexOf('function updateCount('))+
     "\nrememberSelection(run,choice); change('continue',{selected:[...choice]})",ctx);
   assert.deepEqual(calls,scenario==='leaveBeforeRead'?['runs/a/continue']:['runs/a/continue','runs/a']);
   assert.equal(ctx.mutation,false);
   assert.deepEqual([...ctx.choice],scenario==='complete'?['S1']:['S2']);
   if(scenario==='paused') assert.deepEqual(paints,[]);
   if(scenario.startsWith('leave')){
     assert.deepEqual(messages,[]);
     assert.deepEqual(paints,[]);
   } else if(scenario==='complete'){
     assert.deepEqual(paints,['report']);
     assert.match(messages[0],/服务器保存/);
   } else assert.equal(messages.at(-1),'confirmation unavailable');
 }
})().catch(e=>{console.error(e);process.exitCode=1});
