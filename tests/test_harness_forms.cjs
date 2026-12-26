'use strict';
// Exercise the deployed form callbacks without a server, browser profile or external packages.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
let submit, sent, html;
const page = {
  form: (_,content,button,callback)=>{html=content;submit=callback},
  input: ()=>'', area: (name,label,value)=>name+':'+value, opt: ()=>'',
  esc: String, p:{id:'mock',harness:{current_stage:'S0_TOPIC_ANCHOR',artifact:{name:'topic',sha256:'a'.repeat(64)}}}
};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../web/agent.js'),'utf8'),page);
page.studyRequest=(name,fields)=>{sent=JSON.parse(JSON.stringify({name,fields}))};
const papers = [{id:'A1',doi_or_arxiv:'10.001/Ref'},{id:'A2'}];
assert.equal(page.baselineLabel({name:'Ref',source_id:'a1'},papers),'Ref | 1');
assert.equal(page.baselineLabel({name:'Ref',source_id:'10.001/REF'},papers),'Ref | 1');
assert.equal(page.baselineLabel({name:'Ref',source_id:'missing'},papers),'Ref | ');
for(const bad of ['Foo | 0','Foo | 3','Foo | 1 | 2','Foo | 0x1','｜2'])
  assert.throws(()=>page.baselineRows(bad,papers));
page.topicForm({track:'mainstream_app',plain_pitch:{},anchor_papers:papers,
  premortem_rejects:[{}],kill_criteria:{},external_baselines:[]});
let fields={base:' \n  Method   One ｜ 1 \r\n \nOther | 2\n ',idea:' long \n  idea ',who:' who\n  cares ',
  table:' table  one ',a0:'  attack ',m0:' fix  now ',models:'  X， Y  ',bench:' B ',metric:' f1 '};
for(let i=0;i<2;i++)for(const name of ['title','ref','venue','models','bench','base','method','year'])
  fields['p'+i+name]='  field \t  value  ';
submit(fields);
const t=sent.fields.topic;
assert.deepEqual(t.external_baselines,[{name:'Method One',source_id:'A1'},{name:'Other',source_id:'A2'}]);
assert.deepEqual(t.plain_pitch,{who_cares:'who cares',core_idea:'long idea',expected_table1:'table one'});
assert.equal(t.anchor_papers[0].title,'field value');
assert.equal(t.premortem_rejects[0].mitigation,'fix now');
assert.equal(t.kill_criteria.primary_metric,'f1');
for(const [act,key] of [['studySign','note'],['studyKill','reason'],['studyReset','reason']]){
  page.studyAction(act);
  submit({[key]:' first\n second  ',confirmation:'  typed   challenge  '});
  assert.equal(sent.fields[key],'first second');
  if(act!=='studyReset')assert.equal(sent.fields.confirmation,'typed   challenge');
}
page.p.harness.review={defects:[{},{}],responses:['previous']};
page.studyAction('studyRespond');
assert.match(html,/reply0:previous/);
assert.match(html,/reply1:/);
submit({reply0:' Narrowed\n the claim. ',reply1:' Updated  Discussion.  '});
assert.deepEqual(sent,{name:'save-response',fields:{response:'[1] Narrowed the claim.\n[2] Updated Discussion.'}});
console.log('PASS topicForm, external_baselines, studySign, studyKill, studyReset, studyRespond');
