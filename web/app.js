'use strict';
const $ = s => document.querySelector(s);
const offline = $('#envtag').textContent.includes('OFFLINE');
const statuses = {queued:'排队中',running:'进行中',paused:'等待确认',complete:'已完成',stopped:'已停止',failed:'需要检查',interrupted:'已中断'};
const stages = [
  ['研究规划','明确问题与检索式'],['文献检索','汇集并去重文献记录'],
  ['证据筛选','核对来源与摘要'],['证据综合','逐字匹配引文与摘要'],
  ['反方审查','检查反例与适用范围'],['报告归档','保留报告与运行轨迹']
];
const roles = {plan:'规划模型',write:'综合模型',review:'审查模型'};
let config = {models:[],demo_question:'模型的推理错误，究竟是取错数，还是算错数？'};
let run = null, choice = new Set(), tab = 'evidence', timer, epoch = 0, toastTimer, mutation = false;
let historyVersion = 0, records = [];
function error(e) {
  $('#toast').textContent = e.message || String(e);
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => $('#toast').textContent='',6000);
}
function el(t,c,v) {
  const x = document.createElement(t);
  if(c) x.className = c;
  if(v != null) x.textContent = v;
  return x;
}
function button(label,fn,cls='text') {
  const b = el('button',cls,label);
  b.type = 'button';
  b.addEventListener('click',fn);
  return b;
}
function append(p,...children) { p.append(...children); return p; }
function dateLabel(value) {
  const t = new Date(value);
  if(!Number.isFinite(+t)) return '';
  return t.toLocaleString('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false});
}
async function api(path,d){const r=await fetch('/api/'+path,d===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d)});const j=await r.json();if(!r.ok)throw Error(j.error||'请求未完成');return j;}
// Project the saved query memberships onto the current selection. Never infer
// matches from title/abstract text, or mistake a visible search filter for a gate.
const coverageLabels = {
  available:'已选摘要',metadata_only:'仅选元数据',excluded:'全部排除',
  no_match:'保留结果无匹配',unknown:'归属不明'
};
function coverageProjection(record,selected) {
  const original=record.coverage;
  if(original?.schema!==1 || original.scope!=='retained_sources' || !Array.isArray(original.rows)) return null;
  const unmapped=original.unmapped_ids || [];
  const rows=original.rows.map(row=>{
    const matches=new Set([...row.abstract_ids,...row.metadata_ids,...row.excluded_ids]);
    const abstract_ids=[], metadata_ids=[], excluded_ids=[];
    for(const s of record.sources) {
      if(!matches.has(s.id)) continue;
      if(!selected.has(s.id)) excluded_ids.push(s.id);
      else if(s.abstract?.trim()) abstract_ids.push(s.id);
      else metadata_ids.push(s.id);
    }
    const status=abstract_ids.length?'available':metadata_ids.length?'metadata_only':
      excluded_ids.length?'excluded':unmapped.length?'unknown':'no_match';
    return {...row,abstract_ids,metadata_ids,excluded_ids,status};
  });
  return {...original,rows};
}
function selectionMode() {
  const live = $('#mode').value === 'live';
  $('#routes').hidden = !live;
  if(!live) {
    $('#privacy').textContent = '演示使用固定的合成材料，与输入问题无关，不能用于引用。';
  } else {
    const gate = $('#gate').checked;
    $('#privacy').textContent = '问题或检索式将发送至学术索引。所选模型可能接收问题和摘要。' +
      (gate ? '确认来源后才会发送摘要。' : '当前将自动纳入来源并继续综合。') +
      (!$('#model-write')?.value ? '未选择综合模型，仅输出原文摘录。' : '');
  }
}
function configUI() {
  $('#routes').replaceChildren();
  for(const [key,label] of Object.entries(roles)) {
    const sel = el('select');
    sel.id = 'model-'+key;
    sel.append(new Option('内置 · 无模型调用',''));
    config.models.forEach(m => {
      const opt = new Option(m.name+' · '+m.model+(m.ready?'':'（未配置）'),m.id);
      opt.disabled = !m.ready;
      sel.append(opt);
    });
    $('#routes').append(append(el('label','',label),sel));
  }
  const row = (name,detail,state,ok) => append(el('div','model-row'),
    append(el('div','',name),el('small','',detail)),el('span',ok?'chip':'tag',state));
  $('#settingsNote').textContent = offline ? '离线预览仅使用内置示例。启动本地服务后可检索文献并连接模型。' :
    '仅检索元数据和摘要，不获取全文。未配置模型时可使用内置检索与摘要摘录。';
  $('#modellist').replaceChildren(
    row('Crossref / arXiv','正式模式公开索引',offline?'离线':'内置',!offline),
    row('OpenAlex','需要 OPENALEX_API_KEY',config.openalex?'已配置':'可选',config.openalex),
    ...config.models.map(x=>row(x.name,x.provider+' · '+x.model,x.ready?'可用':'未配置',x.ready)));
  selectionMode();
}
function paint() {
  const state = run?.status || 'idle';
  const demo = run?.mode === 'demo';
  $('#composer').hidden = !!run;
  $('#output').hidden = !run;
  $('#duplicate').hidden = !run;
  $('#contours').toggleAttribute('hidden',!!run);
  $('#status').textContent = statuses[state] || '待启动';
  $('#status').dataset.state = state;
  $('#crumb').textContent = run ? (demo?'演示记录':'正式记录') : '新建研究';
  $('#subtitle').textContent = run ? (demo?'DEMO / 合成示例':'LITERATURE REVIEW') : 'RESEARCH WORKSPACE';
  $('#title').textContent = run?.question || '新建文献研究';
  $('#byline').textContent = !run ? '提出一个可检验的问题，从文献摘要追溯每条结论。' : [
    offline ? '预览记录' : dateLabel(run.created), run.gate?'人工筛选':'自动纳入',
    run.sources.length+' 条来源', (run.report?.claims?.length ?? 0)+' 条主张'
  ].join('　·　');
  $('#steps').replaceChildren(...stages.map(([title,detail],i) => {
    const done = run && i < run.stage;
    const current = run && i === run.stage;
    const li = append(el('li',done?'done':current?'current':''),
      el('span','stepnumber',done?'✓':String(i+1).padStart(2,'0')),el('b','',title),el('small','',detail));
    if(current) li.setAttribute('aria-current','step');
    return li;
  }));
  renderHistory();
  const ops = $('#ops');
  ops.replaceChildren();
  if(!run) return;
  if(state === 'paused') {
    const confirm = button('',()=>change('continue',{selected:[...choice]}),'primary');
    confirm.id = 'confirm';
    ops.append(el('p','',demo?'勾选要纳入报告的示例，然后继续。':'请核对文献。仅所选来源会进入综合环节。'),confirm);
  }
  if(['paused','running'].includes(state)) {
    const stop = button(run.stopped?'正在停止…':'停止任务',()=>change('stop'));
    stop.disabled = run.stopped;
    ops.append(stop);
  }
  if(['failed','stopped','interrupted'].includes(state)) {
    ops.append(button('从检查点恢复',()=>change('resume'),'secondary'));
  }
  $('#exports').replaceChildren();
  if(['complete','failed','stopped','interrupted'].includes(state)) {
    for(const format of ['md','json']) {
      const a = el('a','secondary',format.toUpperCase()+' ↓');
      a.href='/api/runs/'+run.id+'/'+format;
      a.setAttribute('aria-label','下载 '+format.toUpperCase()+' 文件');
      $('#exports').append(a);
    }
  }
  $('#warnings').replaceChildren();
  if(demo) $('#warnings').append(el('p','note warn','演示材料为合成示例，不是真实论文或实验结果，不可引用。'));
  for(const w of new Set(run.warnings || [])) $('#warnings').append(el('p','note warn',w));
  $('#sourceCount').textContent = run.sources.length;
  content();
}
// Display coverage within the evidence and report views, not as a fifth tab.
let coverageView='';
function coverageRefs(ids,label,kind) {
  const group=append(el('div','coverage-refs '+kind),el('span','',label));
  for(const id of ids) {
    const source=run.sources.find(s=>s.id===id);
    if(!source) continue;
    const ref=button(id,()=>showSource(source),'source-ref');
    ref.setAttribute('aria-label',label+' · '+id+'：'+source.title);
    ref.title=source.title;
    group.append(ref);
  }
  return group;
}
function coveragePanel() {
  const panel=$('#coverage');
  const data=coverageProjection(run,choice);
  const legacy=!run.coverage && run.status==='complete';
  panel.hidden=!['evidence','report'].includes(tab) || (!data && !legacy && !run.coverage);
  if(panel.hidden) return;
  const key=run.id+'/'+tab;
  if(coverageView!==key) {
    panel.open=tab==='evidence' && !!data?.rows?.length;
    coverageView=key;
  }
  const body=$('#coverageBody'), count=$('#coverageCount'), gaps=$('#coverageGaps');
  body.replaceChildren();
  const rows=data?.rows || [];
  if(!data || data.status==='unavailable' || !rows.length) {
    count.textContent=legacy?'旧记录未保存检索映射':'缺少可用映射';
    gaps.hidden=true;
    body.append(el('p','coverage-info','无法确定每条检索式对应哪些来源，不将缺失记录当作检索无结果。'));
    if(data?.unmapped_ids?.length) body.append(coverageRefs(data.unmapped_ids,'归属不明','unmapped'));
    return;
  }
  const withAbstract=rows.filter(row=>row.status==='available').length;
  const unknown=rows.filter(row=>row.status==='unknown').length;
  const missing=rows.length-withAbstract-unknown;
  count.textContent=withAbstract+' / '+rows.length+' 项有已选摘要';
  gaps.hidden=!missing && !unknown && data.status!=='partial';
  gaps.textContent=[missing && missing+' 项缺口',unknown?unknown+' 项待核对':data.status==='partial'?'部分来源未归类':''].filter(Boolean).join(' · ');
  body.append(el('p','coverage-info','缺口指保留结果中没有已选摘要。命中不代表相关或支持结论。点编号查看来源。'));
  for(const row of rows) {
    const item=el('div','coverage-row');
    const heading=append(el('div','coverage-question'),el('span','query-id',row.id),el('span','',row.query));
    item.append(heading);
    const links=el('div','coverage-links');
    if(row.abstract_ids.length) links.append(coverageRefs(row.abstract_ids,'已选摘要','included'));
    if(row.metadata_ids.length) links.append(coverageRefs(row.metadata_ids,'已选元数据','metadata'));
    if(row.excluded_ids.length) links.append(coverageRefs(row.excluded_ids,'已排除','excluded'));
    if(row.status!=='available') links.append(el('span','coverage-gap',coverageLabels[row.status]));
    item.append(links);
    body.append(item);
  }
  if(data.unmapped_ids?.length) body.append(coverageRefs(data.unmapped_ids,'归属不明','unmapped'));
}
function visibleSources() {
  const query = $('#search').value.trim().toLowerCase();
  const filter = $('#filter').value;
  return run.sources.filter(s => {
    if(filter === 'selected' && !choice.has(s.id)) return false;
    if(filter === 'abstract' && !s.abstract) return false;
    if(filter === 'metadata' && s.abstract) return false;
    return [s.id,s.title,s.authors,s.abstract,s.doi,s.origin,s.year,s.venue].join(' ').toLowerCase().includes(query);
  });
}
function updateSelection() {
  if(run.status !== 'paused') return;
  const shown = visibleSources();
  const n = shown.filter(s=>choice.has(s.id)).length;
  const all = $('#selectAll');
  all.indeterminate = n>0 && n<shown.length;
  all.checked = n>0 && n===shown.length;
  all.disabled = !shown.length;
  $('#total').textContent = '已选 '+choice.size+' / '+run.sources.length+' 条';
  $('#confirm').textContent = '确认 '+choice.size+' 条并继续';
  $('#confirm').disabled = !choice.size;
}
function original(s) {
  if(!/^https?:\/\//i.test(s.url || '')) return null;
  const a = el('a','text','原始记录 ↗');
  a.href = s.url;
  a.target = '_blank';
  a.rel = 'noopener noreferrer';
  return a;
}
function metadata(s) { return [s.authors,s.venue,s.year,s.doi].filter(Boolean).join(' · '); }
function showSource(s,quote='') {
  const body = $('#sourceBody');
  const title = el('h2','',s.title);
  title.id = 'detailTitle';
  body.replaceChildren(el('div','eyebrow',s.id+' / '+s.origin),title,el('div','meta',metadata(s)));
  if(run.mode === 'demo') body.append(el('p','note warn','合成示例，不可引用。'));
  const abstract = el('p');
  const value = s.abstract || '';
  const index = quote ? value.indexOf(quote) : -1;
  if(index >= 0) {
    abstract.append(value.slice(0,index),el('mark','',quote),value.slice(index+quote.length));
  } else abstract.textContent = value || '索引未提供摘要。仅凭元数据，不能核实内容。';
  body.append(abstract);
  if(s.queries?.length) body.append(el('p','meta','检索式：'+s.queries.join('；')));
  const link = original(s);
  if(link) body.append(link);
  $('#sourceDetail').showModal();
  $('#sourceDetail').scrollTop = 0;
  abstract.querySelector('mark')?.scrollIntoView({block:'nearest'});
}
function sourceCard(s) {
  const editable = run.status === 'paused';
  const head = el('div','source-head');
  const heading = el('h3');
  if(editable) {
    const ck = el('input');
    ck.type='checkbox';
    ck.id = 'source-'+s.id;
    ck.checked = choice.has(s.id);
    const label = el('label','',s.title);
    label.htmlFor = ck.id;
    heading.append(label);
    ck.onchange = () => {
      if(ck.checked) choice.add(s.id); else choice.delete(s.id);
      if($('#filter').value === 'selected') content();
      else { updateSelection(); coveragePanel(); }
    };
    head.append(ck);
  } else heading.textContent = s.title;
  head.append(el('span','ref',s.id),heading);
  const card = append(el('article','card source'),head);
  if(metadata(s) && run.mode !== 'demo') card.append(el('div','meta',metadata(s)));
  if(s.abstract) card.append(el('p','excerpt',s.abstract));
  const flags = [s.origin,s.kind !== 'demo' && s.kind,s.abstract?'含摘要':'仅元数据'].filter(Boolean);
  const tags = append(el('div','tags'),...flags.map(v=>el('span','tag',v)));
  if(!editable && run.stage>=3 && choice.has(s.id)) tags.append(el('span','chip','已纳入'));
  const actions = append(el('div','actions'),button(s.abstract?'查看摘要':'查看详情',()=>showSource(s)));
  const link = original(s);
  if(link) actions.append(link);
  card.append(append(el('div','source-foot'),tags,actions));
  return card;
}
// A review concerns the whole draft. Version-local positions are not claim IDs.
const callStates = {ok:'调用成功',attempted:'已尝试，未记录结果',failed:'调用失败',incompatible:'结果不兼容',not_called:'未调用模型'};
const purposeNames = {plan:'规划',draft:'初稿',review:'评审',revision:'修订'};
const revisionStates = {
  applied:'已生成修订稿',unchanged:'修订未改变报告',failed:'修订失败，保留初稿',
  incompatible:'修订结果不兼容，保留初稿',skipped:'未执行修订'
};
function actorLabel(actor) {
  if(!actor) return '调用信息未记录';
  if(actor.status==='not_called') return '未调用模型';
  const model=actor.reported_model ? '服务返回 '+actor.reported_model : '请求模型 '+(actor.requested_model || actor.model);
  const requested=actor.reported_model && actor.requested_model && actor.reported_model!==actor.requested_model
    ? '请求模型 '+actor.requested_model : '';
  return [actor.call_id,actor.provider,model,requested,actor.profile && '配置 '+actor.profile,
    callStates[actor.status] || '调用结果未知'].filter(Boolean).join(' · ');
}
function reviewLabel(review) {
  if(!review) return '尚无评审记录';
  if(review.origin==='demo') return '固定演示 · 未调用模型';
  if(review.origin==='checklist') return '内置核对清单';
  return review.origin==='model' ? '模型评审' : '未记录评审来源';
}
function citation(e,context='') {
  const source = run.sources.find(item=>item.id===e.id);
  const ref = source ? button('['+e.id+']',()=>showSource(source,e.quote)) : el('span','',e.id+' ');
  if(source) {
    ref.setAttribute('aria-label',context+'核对 '+e.id+' 引文');
    ref.title = source.title;
  }
  return append(el('blockquote'),ref,e.quote);
}
function claimView(claim,context) {
  const card = append(el('article','card'),el('h3','',claim.statement));
  for(const e of claim.evidence || []) card.append(citation(e,context));
  if(claim.caveat) card.append(el('p','',claim.caveat));
  return card;
}
function reviewStatus(prov) {
  const status = prov.revision?.status;
  return revisionStates[status] || (prov.review?'尚无修订结果':'等待评审');
}
function traceSummary(c) {
  const prov=run.provenance;
  if(!prov?.versions?.length) {
    if(run.status==='complete') c.append(el('p','note','旧记录无版本溯源，无法还原各版主张或确认评审意见来源。'));
    return;
  }
  const b=button('查看评审与版本 →',()=>{
    const target=$('[data-tab=review]');
    target.click();
    target.focus();
  });
  c.append(append(el('div','review-link'),
    el('span','',[reviewLabel(prov.review),reviewStatus(prov)].join('　·　')),b));
}
function snapshot(version,active) {
  const panel=el('section','snapshot'+(active?' published':''));
  const tag=version.id.toUpperCase();
  const label=version.kind==='draft'?'初稿':'修订稿';
  const head=append(el('div','snapshot-head'),el('h3','',tag+'　'+label));
  if(active) head.append(el('span','chip','当前版本'));
  const source = version.origin==='demo'?'固定演示 · 未调用模型':
    version.origin==='extractive'?'摘要摘录 · 非模型综合':actorLabel(version.actor);
  panel.append(head,el('p','snapshot-source',source));
  const report=version.report;
  const claims=report.claims || [];
  const claimBox=el('div','snapshot-claims');
  if(!claims.length) claimBox.append(el('p','meta','本版没有通过引文检查的主张。'));
  else if(claims.length===1) claimBox.append(claimView(claims[0],label+' · '));
  else {
    const picker=el('select','claim-picker');
    picker.setAttribute('aria-label',label+'：选择要查看的主张');
    claims.forEach((item,i)=>{
      const opt=new Option('主张 '+(i+1)+' / '+claims.length,String(i));
      opt.title=item.statement;
      picker.append(opt);
    });
    picker.append(new Option('展开本版全部主张','all'));
    const refresh=()=>{
      const selected=picker.value;
      claimBox.replaceChildren();
      for(const [i,item] of claims.entries()) {
        if(selected==='all'||Number(selected)===i) claimBox.append(claimView(item,label+' · 主张 '+(i+1)+' · '));
      }
    };
    picker.onchange=refresh;
    refresh();
    panel.append(picker);
  }
  panel.append(claimBox);
  if(report.dropped_claims) panel.append(el('p','meta','未通过引文检查：'+report.dropped_claims+' 条。'));
  const notes=el('details','snapshot-note');
  for(const [name,values] of [['局限',report.limitations],['下一步',report.next_steps]]) {
    if(!values?.length) continue;
    notes.append(el('b','',name),append(el('ul'),...values.map(value=>el('li','',value))));
  }
  if(notes.childElementCount) {
    notes.prepend(el('summary','','本版局限与下一步'));
    panel.append(notes);
  }
  return panel;
}
function reviewPanel(c) {
  const prov=run.provenance;
  if(!prov?.versions?.length) {
    if(run.report || run.status==='complete') {
      c.append(el('p','note warn','旧记录无版本溯源。以下仅显示当时保存的意见，不推断评审者，也不重建初稿。'));
      if(run.review?.length) c.append(append(el('div','card'),el('h3','','历史意见'),
        append(el('ul'),...run.review.map(item=>el('li','',item)))));
    } else c.append(el('p','empty',run.status==='paused'?'请先确认来源。生成初稿后，这里将显示评审和修订记录。':'尚未生成初稿。'));
    return;
  }
  const {review,revision,versions}=prov;
  const top=el('section','review-card');
  top.append(append(el('div','snapshot-head'),el('h3','',review?review.id+'　评审意见 · '+review.version.toUpperCase():'评审进度'),
    el('span','chip',reviewStatus(prov))));
  const who=el('p','reviewer');
  who.append(el('b','',reviewLabel(review)));
  if(review && review.origin!=='demo') who.append('　'+actorLabel(review.actor));
  top.append(who);
  if(review?.origin==='checklist' && review.actor?.status!=='not_called') {
    top.append(el('p','meta','模型调用未提供可用意见，以下为内置核对项。'));
  }
  if(review?.origin==='model' && !review.issues.length) top.append(el('p','meta','评审模型未提出意见，不代表已证实报告中的主张。'));
  for(const issue of review?.issues || []) {
    top.append(append(el('p','issue'),el('span','ref',issue.id),el('span','',issue.text)));
  }
  if(revision?.actor && revision.actor.status!=='not_called' && revision.status!=='applied') {
    top.append(el('p','meta','修订调用：'+actorLabel(revision.actor)));
  }
  c.append(top);
  const multiple=versions.length>1;
  c.append(el('h3','snapshot-title',multiple?'版本对照':'已保存的版本'));
  if(multiple) c.append(el('p','snapshot-help','分别浏览各版主张。编号只表示版内顺序，不代表两版主张或评审意见一一对应。'));
  c.append(el('p','snapshot-help','点来源编号查看摘要原文。引文逐字匹配不代表内容支持主张。'));
  const grid=el('div','snapshots'+(multiple?'':' single'));
  for(const v of versions) grid.append(snapshot(v,v.id===prov.current));
  c.append(grid);
}
function report(c) {
  if(!run.report) {
    c.append(el('p','empty',run.status==='paused'?'先确认来源，再生成研究报告。':'尚未生成研究报告。'));
    return;
  }
  const scope = run.synthesis==='extractive'?'这是原文摘录，不是模型综合。':'点击来源编号可在摘要中核对引文。逐字匹配不代表主张已被验证。';
  c.append(el('p','note',scope+(run.provenance?.revision?.status==='applied'?' 审查后已修订一次。':'')+
    (run.report.dropped_claims?' 未通过引文检查的主张：'+run.report.dropped_claims+'。':'')));
  traceSummary(c);
  if(!run.report.claims.length) c.append(el('p','empty','没有可核查的主张。'));
  for(const claim of run.report.claims) c.append(claimView(claim,''));
  for(const [label,items] of [['局限',run.report.limitations],['下一步',run.report.next_steps],['反方审查',run.review]]) {
    if(items?.length) c.append(append(el('div','card'),el('h3','',label),append(el('ul'),...items.map(v=>el('li','',v)))));
  }
}
function audit(c) {
  if(run.plan) c.append(append(el('div','card'),el('h3','','检索计划'),el('p','',run.plan.focus),
    append(el('ul'),...run.plan.queries.map(q=>el('li','',q)))));
  const modelCard = append(el('div','card'),el('h3','','模型调用'));
  if(!run.usage.length) modelCard.append(el('p','','无模型调用。'));
  for(const u of run.usage) {
    const input=u.input ?? u.tokens?.input, output=u.output ?? u.tokens?.output;
    modelCard.append(el('p','',[u.id,purposeNames[u.purpose] || roles[u.role],u.provider,u.model,callStates[u.status] || u.status].filter(Boolean).join(' · ')+
      (input!=null?' · 输入 '+input+' / 输出 '+(output??'未记录')+' tokens':'')));
  }
  c.append(modelCard);
  for(const e of run.events) {
    const t = el('time','',dateLabel(e.time));
    t.dateTime = e.time;
    t.title = e.time;
    c.append(append(el('div','audit'),t,el('span','',e.message)));
  }
}
function content() {
  if(!run) return;
  document.querySelectorAll('[data-tab]').forEach(b=>{
    b.classList.toggle('active',b.dataset.tab===tab);
    b.setAttribute('aria-pressed',String(b.dataset.tab===tab));
  });
  const c = $('#content');
  c.replaceChildren();
  $('#filters').hidden = tab !== 'evidence' || !run.sources.length;
  $('#selection').hidden = tab !== 'evidence' || run.status !== 'paused';
  updateSelection();
  coveragePanel();
  if(tab==='report') return report(c);
  if(tab==='review') return reviewPanel(c);
  if(tab==='audit') return audit(c);
  const shown = visibleSources();
  if(!shown.length) c.append(el('p','empty',run.sources.length?'没有匹配的来源，请调整搜索或筛选条件。':'当前暂无文献。'));
  for(const s of shown) c.append(sourceCard(s));
}
function renderHistory() {
  $('#historyCount').textContent = records.length;
  $('#history').replaceChildren(...records.map(x=>{
    const b = button('',()=>load(x.id,true),x.id===run?.id?'active':'');
    b.title = x.question;
    if(x.id===run?.id) b.setAttribute('aria-current','page');
    return append(b,el('b','',x.question),el('small','',[
      x.mode==='demo'?'演示':'正式',statuses[x.status],!offline && dateLabel(x.updated)
    ].filter(Boolean).join(' · ')));
  }));
  if(!records.length) $('#history').append(el('p','','启动研究后，可在这里继续任务或查看报告。'));
}
async function refreshHistory() {
  const version = ++historyVersion;
  const data = await api('runs');
  if(version!==historyVersion) return;
  records = data;
  renderHistory();
}
function closeNav() {
  $('#navigation').classList.remove('open');
  $('#menuToggle').setAttribute('aria-expanded','false');
}
async function load(id,go=false) {
  if(go) { epoch++; clearTimeout(timer); closeNav(); }
  const seq = epoch;
  try {
    const next = await api('runs/'+id);
    if(seq!==epoch) return;
    const different = run?.id !== id;
    if(different || run?.status!==next.status) {
      choice = new Set(next.selected);
      if(next.status==='complete') tab='report';
      else if(next.status==='paused' || go) tab='evidence';
    }
    if(different) { $('#search').value=''; $('#filter').value='all'; }
    run = next;
    paint();
    if(go) { window.scrollTo(0,0); $('#title').focus({preventScroll:true}); }
    if(['running','queued'].includes(run.status)) timer = setTimeout(()=>load(id),1150);
    if(go || !['running','queued'].includes(run.status)) await refreshHistory();
  } catch(e) { if(seq===epoch) error(e); }
}
async function change(action,d={}) {
  if(!run || mutation) return;
  mutation = true;
  const id = run.id, seq = epoch;
  try {
    await api('runs/'+id+'/'+action,d);
    if(seq===epoch) await load(id,true);
    else await refreshHistory();
  } catch(e) { error(e); }
  finally { mutation=false; }
}
function updateCount() { $('#count').textContent = $('#question').value.length; }
function compose(previous) {
  clearTimeout(timer);
  epoch++;
  closeNav();
  run=null; tab='evidence';
  $('#question').value = previous?.question || '';
  $('#mode').value = previous?.mode || 'demo';
  $('#gate').checked = previous?.gate ?? true;
  for(const role of Object.keys(roles)) {
    const sel = $('#model-'+role);
    sel.value = previous?.models?.[role] || '';
    if(!sel.value || sel.selectedOptions[0]?.disabled) sel.value='';
  }
  updateCount(); selectionMode(); paint();
  window.scrollTo(0,0);
  $('#question').focus({preventScroll:true});
  refreshHistory().catch(error);
}
$('#menuToggle').onclick = () => {
  const open = $('#navigation').classList.toggle('open');
  $('#menuToggle').setAttribute('aria-expanded',String(open));
};
$('#example').onclick = () => {
  $('#question').value = config.demo_question;
  $('#mode').value = 'demo';
  updateCount(); selectionMode(); $('#question').focus();
};
$('#new').onclick = () => compose(null);
$('#duplicate').onclick = () => compose(run);
$('#models').onclick = () => $('#settings').showModal();
$('#mode').onchange = $('#gate').onchange = $('#routes').onchange = selectionMode;
$('#question').oninput = updateCount;
$('#question').onkeydown = e => {
  if((e.ctrlKey || e.metaKey) && e.key==='Enter' && !e.isComposing) {
    e.preventDefault();
    $('#composer').requestSubmit();
  }
};
$('#tabs').onclick = e => {
  const b = e.target.closest('[data-tab]');
  if(b) { tab = b.dataset.tab; content(); }
};
$('#search').oninput = $('#filter').onchange = content;
$('#selectAll').onchange = e => {
  for(const s of visibleSources()) {
    if(e.target.checked) choice.add(s.id); else choice.delete(s.id);
  }
  content();
};
$('#composer').onsubmit = async e => {
  e.preventDefault();
  if(mutation) return;
  mutation = true;
  $('#start').disabled = true;
  const seq = ++epoch;
  try {
    const models = {};
    for(const k of Object.keys(roles)) models[k] = $('#model-'+k).value;
    const x = await api('runs',{question:$('#question').value,mode:$('#mode').value,gate:$('#gate').checked,models});
    if(seq===epoch) await load(x.id,true);
    else await refreshHistory();
  } catch(err) { error(err); }
  finally { mutation=false; $('#start').disabled=false; }
};
if(offline) $('#storage').textContent = '仅保留至页面关闭或刷新';
else document.querySelectorAll('[data-live-only]').forEach(x=>x.hidden=false);
paint();
configUI();
api('config').then(x=>{config=x;configUI();}).catch(error);
refreshHistory().catch(error);
