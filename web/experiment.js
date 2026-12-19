'use strict';
const el = id => document.getElementById(id);
const path = '/api/experiments';
const project = new URLSearchParams(location.search).get('project');
if(/^[0-9a-f]{32}$/.test(project)) document.querySelector('.back').href='/?project='+project+'#experiment';
const pct = (n,size) => (100*n/size).toFixed(1)+'%';
const signed = n => (n>0?'+':'')+n;
const fmt = c => [c.ticket?'含票号':'无票号',c.scaled?'已缩放':'原始尺度','k='+c.k,c.metric].join(' · ');
const text = (tag,str) => {
  const node=document.createElement(tag);
  node.textContent=str;
  return node;
};
let current=null;
async function request(url,body){
  const response=await fetch(url,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});
  const data=await response.json();
  if(!response.ok) throw new Error(data.error || '请求失败');
  return data;
}
async function run(action){
  const controls=['history','start','reveal','seed','size','budget','nameA','nameB','axisA','axisB','searchMode','branchMode'];
  controls.forEach(id=>el(id).disabled=true);
  el('message').hidden=true;
  try{ await action(); }
  catch(err){
    el('message').textContent='操作未完成：'+err.message;
    el('message').hidden=false;
    el('history').value=current?.id || '';
  }finally{controls.forEach(id=>el(id).disabled=false);setMode();}
}
function example(){
  const fee=Number(el('cost').value);
  el('price').textContent=fee;
  const diff=10-fee;
  el('answer').textContent='直接选 B，期望收益 110。先看再选，扣费后为 '+(120-fee)+'。'+
    (diff>0?'值得查看。':diff===0?'收益相同，按规则不查。':'不值得查看。');
  el('answer').classList.toggle('stop',diff<=0);
}
function chart(r){
  const svg=el('chart');
  svg.replaceChildren();
  const draw=(tag,attrs,txt='')=>{
    const node=document.createElementNS('http://www.w3.org/2000/svg',tag);
    for(const [k,v] of Object.entries(attrs)) node.setAttribute(k,v);
    node.textContent=txt;
    svg.append(node);
    return node;
  };
  const x=i=>52+i*525/r.budget;
  const y=count=>134-count*120/r.size;
  for(const n of [0,50,100]){
    const h=y(n*r.size/100);
    draw('line',{x1:52,y1:h,x2:577,y2:h,stroke:'#dfe4e0','stroke-dasharray':'4 3'});
    draw('text',{x:43,y:h+5,fill:'#596b67','text-anchor':'end'},n+'%');
  }
  let top=0, trace='';
  for(const t of r.trials){
    top=Math.max(top,t.correct);
    trace+=t.step?' H'+x(t.step)+' V'+y(top):'M52 '+y(top);
  }
  draw('path',{d:trace,fill:'none',stroke:'#086c59','stroke-width':2.5});
  for(const t of r.trials){
    const dropped=t.decision==='discard';
    const dot=draw('circle',{cx:x(t.step),cy:y(t.correct),r:5,fill:dropped?'white':'#086c59',stroke:dropped?'#7c918b':'white','stroke-width':2});
    const title=document.createElementNS('http://www.w3.org/2000/svg','title');
    title.textContent='#'+t.step+' · '+t.correct+'/'+r.size;
    dot.append(title);
    draw('text',{x:x(t.step),y:159,fill:'#596b67','text-anchor':'middle'},t.step);
  }
}
function change(t,rows){
  if(!t.step)return fmt(t.config);
  const parent=rows[t.parent].config,c=t.config;
  return [parent.ticket===c.ticket?'':c.ticket?'恢复票号':'移除票号',
    parent.scaled===c.scaled?'':c.scaled?'缩放特征':'恢复原始尺度',
    parent.k===c.k?'':'k='+c.k,
    parent.metric===c.metric?'':c.metric].filter(Boolean).join(' · ');
}
const axes = {
  ticket: {name:'移除无关票号', label:'票号', values:{true:'保留',false:'移除'}},
  scaled: {name:'统一特征尺度', label:'特征尺度', values:{false:'原始',true:'缩放'}},
  k: {name:'增加近邻数', label:'近邻数', values:{1:'1',3:'3'}},
  metric: {name:'改用欧氏距离', label:'距离', values:{L1:'L1',L2:'L2'}}
};
const letters = ['A','B'];
const outcomes = {selected:'已选',improved:'改善 · 未选',tie:'持平',worse:'退步',failed:'评估失败'};
const chosenName = r => r.mode==='branches'
  ? (r.winner ? '分支 '+letters[r.winner-1]+'「'+r.branches[r.winner-1].name+'」' : '基线')
  : '方案 #'+r.winner;
function axisLabel(key,before,after){
  const axis=axes[key];
  return axis.label+'：'+axis.values[before]+' → '+axis.values[after];
}
function readBranches(){
  return letters.map(letter=>({name:el('name'+letter).value.trim(),axis:el('axis'+letter).value}));
}
function validateBranches(){
  const [a,b]=readBranches();
  const message = !a.name || !b.name ? '请为两条假设分别命名。'
    : a.axis===b.axis ? '请选择两个不同的改动项。'
    : a.name===b.name ? '请使用不同的假设名称。' : '';
  el('validation').textContent=message;
  el('validation').hidden=!message;
  el('axisB').setCustomValidity(a.axis===b.axis?'请选择与分支 A 不同的改动项。':'');
  el('nameA').setCustomValidity(!a.name?'请输入假设名称。':'');
  el('nameB').setCustomValidity(!b.name?'请输入假设名称。':a.axis!==b.axis && a.name===b.name?'请更换假设名称。':'');
}
function setMode(){
  const branches=el('branchMode').checked;
  el('searchControls').hidden=branches;
  el('branchControls').hidden=!branches;
  el('branchControls').querySelectorAll('input,select').forEach(control=>control.disabled=!branches);
  el('budget').disabled=branches;
  if(branches) validateBranches();
}
function initBranches(){
  for(const [i,letter] of letters.entries()){
    const select=el('axis'+letter), input=el('name'+letter);
    for(const [key,axis] of Object.entries(axes)){
      const [before,after]=Object.keys(axis.values);
      select.add(new Option(axisLabel(key,before,after),key));
    }
    select.selectedIndex=i;
    select.onchange=()=>{
      if(!input.value.trim() || Object.values(axes).some(a=>a.name===input.value.trim())){
        input.value=axes[select.value].name;
      }
      validateBranches();
    };
    input.oninput=validateBranches;
  }
  el('searchMode').onchange=el('branchMode').onchange=setMode;
  setMode();
}
function branchCard(branch,r,i){
  const trial=r.trials[branch.step];
  const card=document.createElement('article');
  card.className='branch '+branch.outcome;
  const head=document.createElement('div');
  head.className='row';
  const letter=text('b',letters[i]);
  letter.className=i?'letter b':'letter';
  const status=text('span',outcomes[branch.outcome]);
  status.className='outcome';
  head.append(letter,status);
  card.append(head,text('h3',branch.name),text('p',axisLabel(branch.axis,branch.before,branch.after)));
  if(branch.outcome==='failed'){
    card.append(text('p','评估未完成，不计分。本次尝试已记录。'));
  }else{
    const score=document.createElement('div');
    score.className='score';
    const delta=text('span','较基线 '+signed(trial.delta)+' 题');
    delta.className=trial.delta>0?'gain':trial.delta<0?'loss':'';
    score.append(text('strong',pct(trial.correct,r.size)),delta);
    card.append(score,text('small',trial.correct+'/'+r.size+' 正确　误查 '+trial.false_inspect+'　漏查 '+trial.missed));
  }
  return card;
}
function pairedComparison(r){
  const c=r.comparison;
  const full=c.status==='complete';
  const bar=el('split'), breakdown=el('breakdown');
  bar.replaceChildren();
  breakdown.replaceChildren();
  bar.toggleAttribute('hidden',!full);
  breakdown.hidden=!full;
  el('diff').textContent=full ?
    '同一开发集 · '+r.size+' 题　A − B = '+signed(c.delta)+' 题' :
    '分支评估不完整，无法比较逐题结果。';
  if(!full) return;
  const values=[
    ['both_correct','都答对','#627873'],['left_only','仅 A 答对','#07846b'],
    ['right_only','仅 B 答对','#6272b4'],['both_wrong','都答错','#d5ad70']
  ];
  let start=0;
  for(const [key,label,color] of values){
    const rect=document.createElementNS('http://www.w3.org/2000/svg','rect');
    rect.setAttribute('x',String(start*600/r.size));
    rect.setAttribute('width',String(c[key]*600/r.size));
    rect.setAttribute('height','10');
    rect.setAttribute('fill',color);
    bar.append(rect);
    start+=c[key];
    const item=text('span',label+' ');
    item.className=key;
    item.append(text('b',c[key]));
    breakdown.append(item);
  }
}
function renderBranches(r){
  const base=r.trials[0];
  el('baseConfig').textContent=fmt(base.config);
  el('baseScore').textContent=pct(base.correct,r.size)+' · '+base.correct+'/'+r.size+' 题';
  el('branchCards').replaceChildren(...r.branches.map((b,i)=>branchCard(b,r,i)));
  el('seedInfo').textContent='种子 '+r.seed+'　·　训练集 '+r.train_size+' 题　·　开发集 '+r.size+' 题';
  el('fingerprints').replaceChildren(
    text('dt','评估版本'),text('dd',r.version),
    text('dt','训练集 SHA-256'),text('dd',r.train_sha256),
    text('dt','开发集 SHA-256'),text('dd',r.dev_sha256));
  pairedComparison(r);
  const incomplete=r.comparison.status!=='complete';
  const decision=el('decision');
  decision.classList.toggle('neutral',!r.winner);
  if(r.selection_reason==='no_valid_branch'){
    decision.textContent='两条分支均未完成。未选出新方案，也不计算分支差值。';
  }else if(!r.winner){
    decision.textContent='保留基线。'+(incomplete?'唯一完成的分支未超过基线。':'两条分支都未超过基线，持平不替换。');
  }else{
    const reason=r.selection_reason==='axis_priority'?'两条分支同分且均超过基线，按预设改动项顺序选择。':
      (incomplete?'仅此分支完成评估并超过基线，无法比较两条分支。':'在开发集上比基线多答对 '+r.trials[r.winner].delta+' 题。');
    decision.replaceChildren(text('b','选定分支 '+letters[r.winner-1]+'。'),reason);
  }
}
function renderSearch(r){
  const best=r.trials[r.winner], baseline=r.trials[0];
  el('stats').replaceChildren();
  for(const [name,value] of [['基线准确率',pct(baseline.correct,r.size)],['最佳准确率',pct(best.correct,r.size)],['多答对',signed(best.correct-baseline.correct)+' 题']]){
    const box=text('div',name);
    box.append(text('strong',value));
    el('stats').append(box);
  }
  chart(r);
  el('kept').textContent='采纳 '+r.trials.filter(t=>t.decision==='keep').length+' / '+r.budget+' 轮';
  el('summary').textContent='已选 #'+r.winner+'　'+fmt(best.config)+'　·　'+best.correct+'/'+r.size+' 题正确';
}
function renderGate(r){
  const test=r.holdout;
  const blocked=r.selection_reason==='no_valid_branch';
  el('reveal').hidden=!!test || blocked;
  el('reveal').textContent=r.winner?'评估已选策略':'仅评估基线';
  if(blocked){
    el('description').textContent='两条分支都未完成，不能评估留出集。';
  }else if(!r.winner){
    el('description').textContent=test
      ? '仅评估基线：'+test.baseline.correct+'/'+r.size+' 题正确。没有新方案可比较。结果已归档。'
      : '未选出优于基线的新方案。确认后只评估基线，不报告提升。';
  }else{
    el('description').textContent=test
      ? '基线 '+test.baseline.correct+'/'+r.size+'，'+chosenName(r)+' 为 '+test.selected.correct+'/'+r.size+'（'+signed(test.delta)+' 题）。已归档，不再调参。'
      : chosenName(r)+' 已固定，尚未查看留出集。确认后才会用 '+r.size+' 道新题对比它与基线。';
  }
}
function renderLedger(r){
  const branches=r.mode==='branches';
  el('stamp').textContent='SEED '+r.seed+' · N='+r.size+' · '+r.id.slice(0,8);
  el('ledgerTitle').textContent=branches?'分支记录':'逐轮记录';
  el('stepTitle').textContent=branches?'方案':'轮次';
  el('ledgerNote').textContent=(branches?'各分支均与共同基线比较，每条分支的预算为一次评估。':'每轮与此前最佳方案比较。')+
    '误查指不值得却查看，漏查指值得却没有查看。';
  const labels=Array.from(document.querySelectorAll('#ledger th'),th=>th.textContent);
  el('trials').replaceChildren();
  for(const t of r.trials){
    const row=document.createElement('tr');
    const branch=branches && t.step ? r.branches[t.step-1] : null;
    const status=branch?outcomes[branch.outcome]:{keep:'采纳',discard:'舍弃',baseline:'基线'}[t.decision];
    const selected=t.step===r.winner && r.selection_reason!=='no_valid_branch';
    const cells=[
      branches?(branch?letters[t.step-1]:'基线'):'#'+t.step,
      t.step?(branches?'基线':'#'+t.parent):'–',
      branch?axisLabel(branch.axis,branch.before,branch.after):change(t,r.trials),
      t.correct==null?'–':t.correct+'/'+r.size,
      t.step && t.delta!=null?signed(t.delta):'–',t.false_inspect??'–',t.missed??'–',
      selected&&!branch?status+' · 已选':status
    ];
    cells.forEach((v,i)=>{
      const cell=text('td',v);
      cell.dataset.label=labels[i];
      row.append(cell);
    });
    row.classList.toggle('winner',selected);
    el('trials').append(row);
  }
}
function render(r){
  current=r;
  el('example').hidden=!!r;
  for(const id of ['result','gate','ledger']) el(id).hidden=!r;
  if(!r)return;
  const branches=r.mode==='branches';
  el('size').value=r.size;
  el('seed').value=r.seed;
  el(branches?'branchMode':'searchMode').checked=true;
  el('download').href=path+'/'+r.id+'/json';
  el('searchResult').hidden=branches;
  el('branchResult').hidden=!branches;
  el('resultTitle').textContent=branches?'分支对照 · 开发集':'开发集表现';
  if(branches){
    r.branches.forEach((b,i)=>{
      el('name'+letters[i]).value=b.name;
      el('axis'+letters[i]).value=b.axis;
    });
    renderBranches(r);
  }else{
    el('budget').value=r.budget;
    el('count').textContent=r.budget+' 轮';
    renderSearch(r);
  }
  setMode();
  renderGate(r);
  renderLedger(r);
}
async function records(recent=null){
  const items=await request(path);
  el('history').replaceChildren(new Option('＋ 新实验',''));
  for(const item of items){
    const stamp=new Date(item.created).toLocaleString('zh-CN',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'});
    const label=item.mode==='branches'?'双分支':'逐轮';
    const opt=new Option(label+' · '+stamp+' · '+item.id.slice(0,6)+(item.revealed?' · 已评估':''),item.id);
    if(item.branch_names?.length) opt.title=item.branch_names.join(' / ');
    el('history').add(opt);
  }
  const latest=recent || (items.length ? await request(path+'/'+items[0].id) : null);
  render(latest);
  el('history').value=latest?.id || '';
}
el('cost').oninput=example;
el('budget').oninput=()=>el('count').textContent=el('budget').value+' 轮';
el('settings').onsubmit=event=>{
  event.preventDefault();
  const args={seed:Number(el('seed').value),size:Number(el('size').value)};
  if(el('branchMode').checked){
    args.mode='branches';
    args.branches=readBranches();
  }else args.budget=Number(el('budget').value);
  run(async()=>{
    await records(await request(path,args));
    el('resultTitle').focus({preventScroll:true});
    if(matchMedia('(max-width:800px)').matches) el('result').scrollIntoView({block:'start'});
  });
};
el('history').onchange=()=>run(async()=>{
  const id=el('history').value;
  render(id?await request(path+'/'+id):null);
});
el('reveal').onclick=()=>{
  el('confirmText').textContent='实验 '+current.id.slice(0,8)+'，用 '+current.size+' 道新题'+
    (current.winner?'评估基线和'+chosenName(current)+'。':'仅评估基线。');
  el('confirm').returnValue='';
  el('confirm').showModal();
};
el('confirm').onclose=()=>{
  if(el('confirm').returnValue==='yes'){
    const id=current.id;
    run(async()=>records(await request(path+'/'+id+'/holdout',{confirm:true})));
  }
};
initBranches();
example();
run(()=>records());
