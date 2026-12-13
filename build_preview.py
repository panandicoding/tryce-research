"""Build a single-file offline demo using a real completed fixture run."""
from pathlib import Path
import json, tempfile, time, re
import atlas
ROOT=Path(__file__).parent
def generate(path):
    with tempfile.TemporaryDirectory() as tmp:
        a=atlas.Atlas(str(Path(tmp)/'demo.sqlite'),{})
        s=a.create({'question':atlas.DEMO_QUESTION,'mode':'demo','gate':False})
        a.pool.shutdown(wait=True)
        fixture=a.get(s['id'])
        a.db.close()
        assert fixture['status']=='complete'
    html=(ROOT/'web/index.html').read_text(encoding='utf-8')
    css=(ROOT/'web/style.css').read_text(encoding='utf-8')
    js=(ROOT/'web/app.js').read_text(encoding='utf-8')
    js=js.replace("a.href='/api/runs/'+run.id+'/'+format;", "a.href=previewExport(run,format);a.download='tryce-demo.'+format;")
    code=r"""
const fixture = @@FIXTURE@@;
const localRuns = {};
function fresh(d){
  const x=JSON.parse(JSON.stringify(fixture));
  x.id=String(Date.now())+String(Math.random()).slice(2);
  if(!d.question||d.question.trim().length<4)throw Error('请输入至少四个字符。');
  x.question=d.question.trim();x.gate=!!d.gate;
  if(x.gate){x.status='paused';x.stage=2;}
  return x;
}
function previewExport(s,format){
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
  if(path==='config')return {models:[],demo_question:fixture.question};
  if(path==='runs'){
    if(!d)return Object.values(localRuns).reverse().map(summary);
    if(d.mode!=='demo')throw Error('离线预览无后端。正式检索请启动源码包。');
    const x=fresh(d);localRuns[x.id]=x;return summary(x);
  }
  const [,id,act]=path.split('/');const x=localRuns[id];
  if(!x)throw Error('找不到任务');
  if(act==='continue'){
    if(x.status!=='paused'||!Array.isArray(d.selected)||!d.selected.length||
        d.selected.some(id=>!x.sources.some(s=>s.id===id)))throw Error('至少选一条有效来源。');
    x.selected=d.selected;x.status='complete';x.stage=6;
    x.coverage=coverageProjection(x,new Set(x.selected));
    const keep=c=>c.evidence.every(e=>x.selected.includes(e.id));
    x.report.claims=x.report.claims.filter(keep);
    for(const v of x.provenance?.versions||[]) v.report.claims=v.report.claims.filter(keep);
  }else if(act==='stop'){x.status='stopped';}
  else if(act==='resume'){x.status='paused';}
  return summary(x);
}
const initial=fresh({question:fixture.question,gate:true});
localRuns[initial.id]=initial;
""".replace('@@FIXTURE@@',json.dumps(fixture,ensure_ascii=False).replace('<','\\u003c'))
    js=re.sub(r'async function api\(path,d\)\{[^\n]+\}',lambda _:code,js,count=1)
    js+="\n$('#question').value=fixture.question;load(initial.id,true);\n"
    html=html.replace('<link rel="stylesheet" href="/style.css"><script defer src="/app.js"></script>','<style>'+css+'</style>')
    html=html.replace('<option value="live">正式 · 检索真实文献</option>','<option value="live" disabled>正式 · 需要启动后端</option>')
    html=html.replace('LOCAL FIRST','OFFLINE PREVIEW').replace('</body>','<script>'+js+'</script></body>')
    Path(path).write_text(html,encoding='utf-8')
if __name__=='__main__':
    import sys
    generate(sys.argv[1] if len(sys.argv)>1 else 'preview.html')
