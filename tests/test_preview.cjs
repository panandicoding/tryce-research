const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(process.argv[2],'utf8');
const script=html.match(/<script>([\s\S]*?)<\/script>/)[1];
assert.ok(!script.includes("fetch('/api/'"));
assert.match(html,/Tryce Research/);
assert.match(html,/id="coverage"/);
assert.match(html,/data-tab="review"/);
const fragment=script.slice(script.indexOf('const fixture ='),script.indexOf('function selectionMode'));
const runner=vm.runInNewContext(fragment+`
(async()=>{
 const k=await api('config');
 const a=await api('runs',{mode:'demo',gate:true,question:k.demo_question});
 const paused=await api('runs/'+a.id);
 const stopped=await api('runs/'+a.id+'/stop',{});
 const resumed=await api('runs/'+a.id+'/resume',{});
 const b=await api('runs/'+a.id+'/continue',{selected:['S2']});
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
 }
 assert.equal(b.status,'complete');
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
 assert.match(decoded,/已选摘要：S2；已选元数据：无；已排除：S1、S3/);
 assert.match(decoded,/Q3 .*保留结果无匹配/);
 assert.doesNotMatch(decoded,/\[S[134]\]/);
 const exported=JSON.parse(decodeURIComponent(json.split(',')[1]));
 assert.deepEqual(exported.coverage,JSON.parse(JSON.stringify(b.coverage)));
 assert.equal(exported.provenance.versions.length,2);
 assert.deepEqual(exported.provenance.versions[1].report,exported.report);
 console.log('Offline preview: paused privacy, source selection, query coverage and gaps, two-version review and exports OK');
}).catch(e=>{console.error(e);process.exitCode=1});
