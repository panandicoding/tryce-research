"""Build a single-file offline demo using a real completed fixture run."""
from pathlib import Path
import json, tempfile, time, re
import atlas
ROOT=Path(__file__).parent
def generate(path):
    with tempfile.TemporaryDirectory() as tmp:
        a=atlas.Atlas(str(Path(tmp)/'demo.sqlite'),{})
        s=a.create({'question':atlas.DEMO_QUESTION,'mode':'demo','gate':False})
        case=a.create({'mode':'case','gate':True})
        deadline=time.monotonic()+10
        while True:
            with a.lock:
                if case['id'] not in a.active: break
            if time.monotonic()>deadline: raise RuntimeError('Public case failed to pause')
            time.sleep(.01)
        assert a.get(case['id'])['status']=='paused'
        a.control(case['id'],'continue',{'selected':['S1']})
        a.pool.shutdown(wait=True)
        public_case=a.get(case['id'])
        assert public_case['status']=='complete' and not public_case['usage']
        fixture=a.get(s['id'])
        a.db.close()
        assert fixture['status']=='complete'
    html=(ROOT/'web/index.html').read_text(encoding='utf-8')
    css=(ROOT/'web/style.css').read_text(encoding='utf-8')
    js=(ROOT/'web/app.js').read_text(encoding='utf-8')
    js=js.replace("a.href='/api/runs/'+run.id+'/'+format;", "a.href=previewExport(run,format);a.download=(run.mode==='case'?'tryce-case.':'tryce-demo.')+format;")
    code=r"""
const fixture = @@FIXTURE@@;
const publicCase = @@CASE@@;
const caseMarkdown = @@MARKDOWN@@;
const localRuns = {};
function fresh(d){
  const isCase=d.mode==='case';
  if(isCase && d.case_id!==undefined && d.case_id!==publicCase.case_id) throw Error('未知的公开案例。');
  const x=JSON.parse(JSON.stringify(isCase?publicCase:fixture));
  x.id=String(Date.now())+String(Math.random()).slice(2);
  if(!isCase) {
    if(!d.question||d.question.trim().length<4)throw Error('请输入至少四个字符。');
    x.question=d.question.trim();x.gate=!!d.gate;
  }
  if(x.gate){x.status='paused';x.stage=2;}
  return x;
}
function previewExport(s,format){
  if(s.mode==='case'){
    if(s.status!=='complete')throw Error('请先确认论文来源。');
    return 'data:'+(format==='json'?'application/json':'text/markdown')+';charset=utf-8,'+
      encodeURIComponent(format==='json'?JSON.stringify(s,null,2):caseMarkdown);
  }
  const prov=s.provenance;
  const md=['# '+s.question,'','离线演示：合成示例，不可引用。','',
    '## Tryce Research · 评审溯源','固定演示，未调用模型。引文匹配不代表主张得到支持。'];
  if(s.coverage?.rows?.length){
    md.push('','## 检索覆盖','仅统计保留结果；检索命中不代表相关或支持结论。');
    for(const row of s.coverage.rows){
      md.push('- '+row.id+' '+row.query+' · '+coverageLabels[row.status],
        '  - 已选摘要：'+(row.abstract_ids.join('、')||'无')+
        '；已选元数据：'+(row.metadata_ids.join('、')||'无')+
        '；已排除：'+(row.excluded_ids.join('、')||'无'));
    }
  }
  const versions=prov?.versions || (s.report?[{id:'',report:s.report}]:[]);
  for(const v of versions){
    md.push('','## '+v.id.toUpperCase()+' '+(v.kind==='draft'?'初稿':v.kind==='revision'?'修订稿':'报告'));
    for(const c of v.report.claims){
      md.push('','- '+c.statement,...c.evidence.map(e=>'  - ['+e.id+'] '+e.quote));
      if(c.caveat) md.push('  - 限制：'+c.caveat);
    }
    if(prov?.review?.version===v.id){
      md.push('','### 演示评审意见',...prov.review.issues.map(issue=>'- '+issue.id+' '+issue.text));
    }
  }
  return 'data:'+(format==='json'?'application/json':'text/markdown')+';charset=utf-8,'+encodeURIComponent(format==='json'?JSON.stringify(s,null,2):md.join('\n'));
}
function summary(x){
  if(x.status==='complete')return {...x};
  const {report,provenance,revised,synthesis,...rest}=x;
  return {...rest,review:[],events:x.events.slice(0,3)};
}
async function api(path,d){
  if(path==='config')return {models:[],demo_question:fixture.question,case_question:publicCase.question,case_gap_check:@@GAP_CHECK@@};
  if(path==='runs'){
    if(!d)return Object.values(localRuns).reverse().map(summary);
    if(!['demo','case'].includes(d.mode))throw Error('离线预览无后端。正式检索请启动源码包。');
    const x=fresh(d);localRuns[x.id]=x;return summary(x);
  }
  const [,id,act]=path.split('/');const x=localRuns[id];
  if(!x)throw Error('找不到任务');
  if(act==='continue'){
    if(x.status!=='paused'||!Array.isArray(d.selected)||!d.selected.length||
        d.selected.some(id=>!x.sources.some(s=>s.id===id)))throw Error('至少选一条有效来源。');
    x.selected=[...new Set(d.selected)];x.status='complete';x.stage=6;
    x.coverage=coverageProjection(x,new Set(x.selected));
    // The demo fixture was generated with every source selected. Preserve
    // retrieval totals and event times, but report the confirmed subset.
    if(x.mode==='demo'){
      for(const e of x.events){
        if(e.message==='证据已选定 · '+fixture.selected.length+' 条')
          e.message='证据已选定 · '+x.selected.length+' 条';
      }
    }
    const keep=c=>c.evidence.every(e=>x.selected.includes(e.id));
    x.report.claims=x.report.claims.filter(keep);
    for(const v of x.provenance?.versions||[]) v.report.claims=v.report.claims.filter(keep);
  }else if(act==='stop' && x.status==='paused'){x.status='stopped';}
  else if(act==='resume' && x.status==='stopped'){x.status='paused';}
  else if(act)throw Error('当前状态不能执行该操作。');
  return summary(x);
}

"""
    for key,data in [('@@FIXTURE@@',fixture),('@@CASE@@',public_case),('@@GAP_CHECK@@',atlas.CASE_GAP_CHECK),('@@MARKDOWN@@',atlas.markdown(public_case))]:
        code=code.replace(key,json.dumps(data,ensure_ascii=False).replace('<','\\u003c'))
    js=re.sub(r'async function api\(path,d\)\{[^\n]+\}',lambda _:code,js,count=1)
    js+="\n$('#question').value=fixture.question;updateCount();\n"
    html=html.replace('<link rel="stylesheet" href="/style.css"><script defer src="/app.js"></script>','<style>'+css+'</style>')
    html=html.replace('<option value="live">正式 · 检索真实文献</option>','<option value="live" disabled>正式 · 需要启动后端</option>')
    html=html.replace('LOCAL FIRST','OFFLINE PREVIEW').replace('</body>','<script>'+js+'</script></body>')
    Path(path).write_text(html,encoding='utf-8')
if __name__=='__main__':
    import sys
    generate(sys.argv[1] if len(sys.argv)>1 else 'preview.html')
