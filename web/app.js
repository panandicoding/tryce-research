'use strict';
const $ = s => document.querySelector(s);
const offline = $('#envtag').textContent.includes('OFFLINE');
const params = offline ? null : new URLSearchParams(location.search);
const projectId = !offline && /^[a-f0-9]{32}$/.test(params.get('project')) ? params.get('project') : '';
if(projectId) $('#backProject').href='/?project='+projectId+'#source';
const statuses = {queued:'排队中',running:'进行中',paused:'等待确认',complete:'已完成',stopped:'已停止',failed:'需要检查',interrupted:'已中断'};
const stages = [
  ['研究规划','明确问题与检索式'],['文献检索','汇集并去重文献记录'],
  ['证据筛选','核对来源与摘要'],['证据综合','逐字匹配引文与摘要'],
  ['反方审查','检查反例与适用范围'],['报告归档','保留报告与运行轨迹']
];
const caseStages = [
  ['案例问题','核对结论的适用范围'],['论文节选','读取已保存的公开摘要'],
  ['证据筛选','核对来源与缺口'],['初稿回放','检查预设主张和原文'],
  ['审查回放','对照评语与修订稿'],['报告归档','导出可复查记录']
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
let copiedRoutes = {}, changedModels = {};
function selectionMode() {
  const live = $('#mode').value === 'live';
  $('#routes').hidden = !live;
  if(!live) {
    $('#privacy').textContent = '演示只展示固定示例，不会回答你输入的问题。合成材料不可引用。';
  } else {
    const gate = $('#gate').checked;
    const missing = Object.keys(roles).filter(k=>copiedRoutes[k] && !$('#model-'+k)?.value);
    const notice = missing.map(k=>roles[k]+(changedModels[k] || '未沿用')+'，当前为内置方式。请重新选择。').join('');
    $('#privacy').textContent = notice + '问题或检索式将发送至学术索引。所选模型可能接收问题和摘要。' +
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
// Only the server's saved reviewer checkpoint can authorize a scoped retry.
// A historical warning or an attempted call alone doesn't imply eligibility.
function reviewRecovery(record) {
  const r=record?.review_retry;
  if(!r || record.mode!=='live' ||
      !['complete','interrupted','failed','stopped'].includes(record.status)) return null;
  const unknown=r.reason==='unknown';
  const title=unknown?'上次评审结果未知':r.reason==='incompatible'?'评审结果格式不符':'上次评审调用失败';
  const risk=unknown?'无法确认服务端是否已处理上次请求。重试可能重复计费。':
    '重试将发起新的模型调用，评审与后续修订可能产生费用。';
  const valid=['unknown','incompatible','failed'].includes(r.reason) &&
    typeof r.call_id==='string' && /^C[1-9]\d*$/.test(r.call_id);
  const blocked=!valid?'缺少有效的评审检查点，不能重试。':
    record.usage?.length>=12?'已达到本次研究的模型调用上限，不能重试。':'';
  return {id:record.id,call:r.call_id,title:valid?title:'评审检查点不完整',risk,blocked,
    route:[r.call_id,r.profile,r.model].filter(Boolean).join(' · ')};
}
function showRecovery(retry) {
  const panel=$('#recovery');
  panel.hidden=!retry;
  panel.replaceChildren();
  if(!retry) return;
  const title=el('h3','',retry.title);
  title.id='recoveryTitle';
  const detail=append(el('div','retry-detail'),title,el('p','retry-model',retry.route));
  detail.append(el('p','',run.provenance?.review?.origin==='checklist'
    ? '初稿已保留。当前意见来自内置清单，不是模型评审。'
    : '初稿已保留。不会自动重发评审请求。'));
  detail.append(el('p','retry-risk',retry.blocked || retry.risk));
  panel.append(detail);
  if(retry.blocked) return;
  const open=button('重试评审…',()=>{
    if(mutation) return;
    const dialog=$('#retryDialog');
    $('#retryModel').textContent='上次调用：'+retry.route;
    $('#retryRisk').textContent=retry.risk;
    $('#retryCancel').onclick=()=>dialog.close();
    $('#retrySend').onclick=async()=>{
      dialog.close();
      const current=reviewRecovery(run);
      if(mutation || !current || current.blocked || current.id!==retry.id || current.call!==retry.call) {
        error(Error('研究记录已更新，请重新核对评审状态。'));
        return;
      }
      const seq=epoch, restore=document.activeElement===open;
      open.disabled=true;
      open.textContent='正在提交…';
      await change('resume',{retry_review:retry.call});
      if(open.isConnected) { open.disabled=false; open.textContent='重试评审…'; }
      // A rejected retry refreshes the checkpoint, replacing the disabled trigger.
      // Restore only the same action, never override navigation or a new focus.
      const saved=reviewRecovery(run);
      if(restore && seq===epoch && document.activeElement===document.body &&
         saved && !saved.blocked && saved.id===retry.id && saved.call===retry.call) {
        $('#recovery button')?.focus();
      }
    };
    dialog.showModal();
  },'secondary');
  open.setAttribute('aria-haspopup','dialog');
  panel.append(open);
}
function exportInfo(mode,state) {
  const complete=state==='complete';
  if(!complete && (mode==='case' || !['failed','stopped','interrupted'].includes(state))) return null;
  if(mode==='live') return {
    md:complete?'阅读报告 · Markdown':'未完成报告 · Markdown',
    json:'完整记录 · JSON',
    note:'转发前请检查：两种文件都可能包含检索式、旧稿、评审意见和模型调用记录。JSON 还可能包含未选来源的摘要。'
  };
  return mode==='case'?{md:'给同事读 · Markdown',json:'完整记录 · JSON'}:{md:'MD',json:'JSON'};
}
function completedComparison(record) {
  const p=record.provenance, versions=p?.versions;
  return record.mode==='live' && record.status==='complete' && !!record.report &&
    p?.current==='v2' && p.revision?.status==='applied' && Array.isArray(versions) &&
    versions.length===2 && versions[0]?.id==='v1' && versions[0].kind==='draft' &&
    !!versions[0].report && versions[1]?.id==='v2' && versions[1].kind==='revision' && !!versions[1].report;
}
function paint(preserveHistoryFocus=true) {
  const state = run?.status || 'idle';
  const demo = run?.mode === 'demo';
  const paperCase = run?.mode === 'case';
  $('#composer').hidden = !!run;
  $('#output').hidden = !run;
  $('#duplicate').hidden = !run || paperCase;
  $('#sendProject').hidden = !projectId || run?.status!=='complete' || run.mode==='demo';
  if(!$('#sendProject').hidden) $('#sendProject').href='/?project='+projectId+'&attach='+run.id+'#source';
  $('#contours').toggleAttribute('hidden',!!run);
  const retry=offline?null:reviewRecovery(run);
  $('#status').textContent = retry && state==='complete'?'已归档 · 内置核对':statuses[state] || '待启动';
  $('#status').dataset.state = state;
  $('#crumb').textContent = run ? (paperCase?'公开论文案例':demo?'演示记录':'正式记录') : '新建研究';
  $('#subtitle').textContent = run ? (paperCase?'PAPER CASE / 公开论文案例':demo?'DEMO / 合成示例':'LITERATURE REVIEW') : 'RESEARCH WORKSPACE';
  $('#title').textContent = run?.question || '新建文献研究';
  $('#byline').textContent = !run ? '提出一个可检验的问题，从文献摘要追溯每条结论。' : [
    offline ? '预览记录' : dateLabel(run.created), run.gate?'人工筛选':'自动纳入',
    run.sources.length+' 条来源', (run.report?.claims?.length ?? 0)+' 条主张'
  ].join('　·　');
  $('#steps').replaceChildren(...(paperCase?caseStages:stages).map(([title,detail],i) => {
    const done = run && i < run.stage;
    const current = run && i === run.stage;
    const li = append(el('li',done?'done':current?'current':''),
      el('span','stepnumber',done?'✓':String(i+1).padStart(2,'0')),el('b','',title),el('small','',detail));
    if(current) li.setAttribute('aria-current','step');
    return li;
  }));
  renderHistory(preserveHistoryFocus);
  const ops = $('#ops');
  ops.replaceChildren();
  $('#exports').replaceChildren();
  $('#warnings').replaceChildren();
  showRecovery(retry);
  if(!run) return;
  if(state === 'paused') {
    const confirm = button('',()=>change('continue',{selected:[...choice]}),'primary');
    confirm.id = 'confirm';
    ops.append(el('p','',paperCase?'核对 S1，确认后对照初稿与修订稿。':demo?'勾选要纳入报告的示例，然后继续。':'请核对文献。仅所选来源会进入综合环节。'));
    if(paperCase && run.case_id==='lost-in-the-middle-v1') {
      const source=run.sources.find(s=>s.id==='S1' && s.abstract);
      if(source) {
        const preview=button('查看 S1 摘要节选',()=>showSource(source),'secondary');
        preview.setAttribute('aria-haspopup','dialog');
        preview.setAttribute('aria-controls','sourceDetail');
        ops.append(preview);
      }
    }
    const draftNote = el('p','','选择尚未确认，仅暂存于当前标签页。刷新或停止任务会丢失更改。');
    draftNote.id = 'selectionDraft';
    draftNote.setAttribute('role','status');
    ops.append(draftNote,confirm);
  }
  if(['paused','running'].includes(state)) {
    const stop = button(run.stopped?'正在停止…':'停止任务',()=>change('stop'));
    stop.disabled = run.stopped;
    ops.append(stop);
  }
  if(!retry && ['failed','stopped','interrupted'].includes(state)) {
    if(run.mode==='live' && run.gate && run.stage===2 && state==='stopped') {
      ops.append(el('p','','来源尚未确认。页面和导出文件显示的是服务器保存的预选项，不含停止前的临时勾选。恢复后可重新筛选。'));
    }
    ops.append(button('从检查点恢复',()=>change('resume'),'secondary'));
  }
  const files=exportInfo(run.mode,state);
  if(files) {
    for(const format of ['md','json']) {
      const label=files[format];
      const primary=format==='md' && (paperCase || (run.mode==='live' && state==='complete'));
      const a = el('a',primary?'primary':'secondary',label+' ↓');
      if(files.note) a.setAttribute('aria-describedby','exportScope');
      a.href='/api/runs/'+run.id+'/'+format;
      a.setAttribute('aria-label','下载 '+label+' 文件');
      $('#exports').append(a);
    }
  }
  if(files?.note) {
    const note=el('p','note',files.note);
    note.id='exportScope';
    $('#warnings').append(note);
  }
  if(paperCase) $('#warnings').append(el('p','note','公开论文摘要节选 · 初稿、评审与修订为预设回放。未实时检索、调用模型或复现实验。'));
  if(demo) $('#warnings').append(el('p','note warn','演示材料为合成示例，不是真实论文或实验结果，不可引用。'));
  for(const w of new Set(run.warnings || [])) $('#warnings').append(el('p','note warn',w));
  $('#sourceCount').textContent = run.sources.length;
  content();
}
// Display coverage within the evidence and report views, not as a fifth tab.
// One disclosure is shared by two views. Keep each view's choice only
// while comparing the same loaded record and coverage mapping.
let coverageState=null;
// A proposed contrast, never a search hit. Late config must not rebuild
// the panel and remove focus from a source link the reader is using.
function fillCaseGap() {
  const note=$('#coverageBody .case-gap-check');
  if(!note || typeof config.case_gap_check!=='string' || !config.case_gap_check.trim()) return;
  note.replaceChildren(el('strong','','什么证据能回答 Q2？'),el('span','',config.case_gap_check));
  note.hidden=false;
}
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
// Keep the allowlist in sync with coverage_markdown; never display raw warnings here.
const retrievalFailure=new RegExp('^(?:Crossref|arXiv|OpenAlex): (?:HTTP [345][0-9]{2}|TimeoutError|URLError|'+
  'OSError|gaierror|herror|RemoteDisconnected|ConnectionError|ConnectionResetError|ConnectionRefusedError|'+
  'ConnectionAbortedError|BrokenPipeError|SSLError|SSLCertVerificationError|ValueError|JSONDecodeError|'+
  'UnicodeDecodeError|KeyError|IndexError|TypeError)$');

function coveragePanel() {
  const panel=$('#coverage');
  const data=coverageProjection(run,choice);
  const legacy=!run.coverage && run.status==='complete';
  panel.hidden=!['evidence','report'].includes(tab) || (!data && !legacy && !run.coverage);
  if(panel.hidden) return;
  if(coverageState?.record!==run || coverageState.mapping!==run.coverage ||
     coverageState.status!==run.status) {
    coverageState={record:run,mapping:run.coverage,status:run.status,open:{}};
  }
  if(coverageState.view!==tab) {
    if(coverageState.view) coverageState.open[coverageState.view]=panel.open;
    panel.open=coverageState.open[tab] ??
      ((tab==='evidence' || run.mode==='case') && !!data?.rows?.length);
    coverageState.view=tab;
  }
  $('#coverage summary b').textContent=run.mode==='case'?'案例覆盖':'检索覆盖';
  const body=$('#coverageBody'), count=$('#coverageCount'), gaps=$('#coverageGaps');
  body.replaceChildren();
  if(run.mode==='live' && Array.isArray(run.warnings) &&
     run.warnings.some(w=>typeof w==='string' && w===w.trimEnd() && retrievalFailure.test(w))) {
    body.append(el('p','note warn','曾有检索请求失败；不能据此认定检索已完整执行。'));
  }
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
  body.append(el('p','coverage-info',run.mode==='case'?'只核对本案例收录的节选。缺口不代表没有相关研究。点 S1 看原文。':'缺口指保留结果中没有已选摘要。命中不代表相关或支持结论。点编号查看来源。'));
  for(const row of rows) {
    const item=el('div','coverage-row');
    const heading=append(el('div','coverage-question'),el('span','query-id',row.id),el('span','',row.query));
    item.append(heading);
    const links=el('div','coverage-links');
    if(row.abstract_ids.length) links.append(coverageRefs(row.abstract_ids,'已选摘要','included'));
    if(row.metadata_ids.length) links.append(coverageRefs(row.metadata_ids,'已选元数据','metadata'));
    if(row.excluded_ids.length) links.append(coverageRefs(row.excluded_ids,'已排除','excluded'));
    if(row.status!=='available') links.append(el('span','coverage-gap',run.mode==='case' && row.status==='no_match'?'本案例未覆盖':coverageLabels[row.status]));
    item.append(links);
    if(run.mode==='case' && run.case_id==='lost-in-the-middle-v1' &&
       row.id==='Q2' && row.status==='no_match') {
      const note=el('p','case-gap-check');
      note.hidden=true;
      item.append(note);
    }
    body.append(item);
  }
  fillCaseGap();
  if(data.unmapped_ids?.length) body.append(coverageRefs(data.unmapped_ids,'归属不明','unmapped'));
}
function visibleSources() {
  const query = $('#search').value.trim().toLowerCase();
  const filter = $('#filter').value;
  const citation = /^\[(s[1-9][0-9]*)\]$/.exec(query);
  return run.sources.filter(s => {
    if(filter === 'selected' && !choice.has(s.id)) return false;
    if(filter === 'abstract' && !s.abstract) return false;
    if(filter === 'metadata' && s.abstract) return false;
    if(citation) return s.id.toLowerCase()===citation[1];
    return [s.id,s.title,s.authors,s.abstract,s.doi,s.origin,s.year,s.venue].join(' ').toLowerCase().includes(query);
  });
}
// Tab-local only. A reused source ID must not carry an old choice into a
// different result set; events also distinguish same-second stop/resume.
const selectionDrafts = new Map();
function selectionSnapshot(record) {
  return JSON.stringify([record.updated,record.events,record.sources,record.selected]);
}
function rememberSelection(record,ids) {
  if(record.status!=='paused' || (record.selected.length===ids.size && record.selected.every(id=>ids.has(id)))) {
    selectionDrafts.delete(record.id);
    return;
  }
  selectionDrafts.set(record.id,{snapshot:selectionSnapshot(record),ids:[...ids]});
}
function selectionFor(record) {
  const draft=selectionDrafts.get(record.id);
  if(draft && record.status==='paused' && draft.snapshot===selectionSnapshot(record)) return new Set(draft.ids);
  selectionDrafts.delete(record.id);
  return new Set(record.selected);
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
  $('#selectionDraft').hidden = !selectionDrafts.has(run.id);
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
// Metadata is visible beside the controls, but absent from their accessible names.
// Check the full run so filtering never changes the identity of a focused control.
function identifySource(node,s,label) {
  if(run.mode==='live' && s.doi && run.sources.some(other=>
      other.title===s.title && other.doi && other.doi!==s.doi)) {
    node.setAttribute('aria-label',label+' DOI '+s.doi);
  }
}
function showSource(s,quote='',claim=null) {
  const body = $('#sourceBody');
  const title = el('h2','',s.title);
  title.id = 'detailTitle';
  identifySource(title,s,s.title);
  body.replaceChildren(el('div','eyebrow',s.id+' / '+s.origin),title,el('div','meta',metadata(s)));
  if(run.mode === 'case') {
    const license=el('a','text','CC BY 4.0 ↗');
    license.href='https://creativecommons.org/licenses/by/4.0/';
    license.target='_blank';license.rel='noopener noreferrer';
    body.append(append(el('p','note',(s.locator || '摘要节选')+' · 非全文　'),license));
  }
  if(run.mode === 'demo') body.append(el('p','note warn','合成示例，不可引用。'));
  const value = s.abstract || '';
  const check = claim && run.mode==='live';
  const index = quote && (!check || !blankSavedQuoteText(quote)) ? value.indexOf(quote) : -1;
  if(claim) {
    let note='逐字匹配不代表主张已被验证。';
    if(check && index<0) {
      if(blankSavedQuoteText(value)) note='本次记录没有可核对的摘要，无法核实引文。';
      else if(blankSavedQuoteText(quote)) note='本次记录缺少引文，无法逐字核对。';
      else note='本次保存的摘要中未找到这段引文，请核对来源。';
    }
    const heading=append(el('div','citation-heading'),el('strong','','待核对的主张'),
      el('span','citation-status',claim.status));
    body.append(append(el('section','citation-context'),heading,
      el('div','citation-statement',claim.statement),
      el('div','citation-note',note)));
  }
  const abstract = el('p',claim?'citation-abstract':'');
  if(index >= 0) {
    abstract.append(value.slice(0,index),el('mark','',quote),value.slice(index+quote.length));
  } else if(check && blankSavedQuoteText(value)) abstract.hidden=true;
  else abstract.textContent = value || '索引未提供摘要。仅凭元数据，不能核实内容。';
  body.append(abstract);
  if(s.queries?.length) body.append(el('p','meta',(run.mode==='case'?'案例问题：':'检索式：')+s.queries.join('；')));
  const link = original(s);
  if(link) body.append(link);
  $('#sourceDetail').showModal();
  $('#sourceDetail').scrollTop = 0;
  // Keep the claim in view even when the match is at the end of a long abstract.
  const mark=abstract.querySelector('mark');
  if(claim && abstract.scrollHeight>abstract.clientHeight) {
    abstract.tabIndex=0;
    abstract.setAttribute('aria-label','摘要，可滚动查看上下文');
    if(mark) abstract.scrollTop=mark.getBoundingClientRect().top-abstract.getBoundingClientRect().top-12;
  }
  if(mark && (!claim || mark.getBoundingClientRect().height<abstract.clientHeight)) {
    mark.scrollIntoView({block:'nearest'});
  } else if(mark) {
    // A tall match is already aligned inside the abstract. Reveal that viewport, not its end.
    abstract.scrollIntoView({block:'nearest'});
  }
}
function sourceCard(s) {
  const editable = run.status === 'paused';
  const head = el('div','source-head');
  const heading = el('h3');
  if(editable) {
    const ck = el('input');
    ck.type='checkbox';
    ck.id = 'source-'+s.id;
    identifySource(ck,s,s.title);
    ck.checked = choice.has(s.id);
    const label = el('label','',s.title);
    label.htmlFor = ck.id;
    heading.append(label);
    ck.onchange = () => {
      if(ck.checked) choice.add(s.id); else choice.delete(s.id);
      rememberSelection(run,choice);
      if($('#filter').value === 'selected') {
        // Removing a selected-only row destroys its checkbox. Keep the same
        // visible position, or move back one if this was the last row.
        const boxes = () => $('#content').querySelectorAll('.source input[type=checkbox]');
        const index = document.activeElement === ck ? [...boxes()].indexOf(ck) : -1;
        content();
        if(index >= 0) {
          const remaining = boxes();
          (remaining[index] || remaining[index-1] || $('#filter')).focus();
        }
      } else { updateSelection(); coveragePanel(); }
    };
    head.append(ck);
  } else heading.textContent = s.title;
  head.append(el('span','ref',s.id),heading);
  const card = append(el('article','card source'),head);
  if(metadata(s) && run.mode !== 'demo') card.append(el('div','meta',metadata(s)));
  if(s.abstract) card.append(el('p','excerpt',s.abstract));
  const flags = run.mode==='case'?[s.origin]:[s.origin,s.kind!=='demo' && s.kind,s.abstract?'含摘要':'仅元数据'].filter(Boolean);
  const tags = append(el('div','tags'),...flags.map(v=>el('span','tag',v)));
  if(!editable && run.stage>=3 && choice.has(s.id)) tags.append(el('span','chip','已纳入'));
  const detail = button(s.abstract?'查看摘要':'查看详情',()=>showSource(s));
  identifySource(detail,s,detail.textContent);
  const actions = append(el('div','actions'),detail);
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
  if(review.origin==='editorial') return '预设审查意见 · 未调用模型';
  if(review.origin==='demo') return '固定演示 · 未调用模型';
  if(review.origin==='checklist') return '内置核对清单';
  return review.origin==='model' ? '模型评审' : '未记录评审来源';
}
// Match the server's Python str.strip(), where U+FEFF is not whitespace.
const blankSavedQuoteText=text=>typeof text!=='string' || !/[^\p{White_Space}\x1c-\x1f]/u.test(text);
// Match quote_issue in atlas.py: a saved citation is not evidence by itself.
function liveQuoteIssue(e) {
  if(typeof e?.id!=='string' || !/^S[1-9][0-9]*$/.test(e.id)) return '来源编号无效';
  if(!Array.isArray(run.selected) || !run.selected.includes(e.id)) return '未选中该来源';
  const rows=run.sources.filter(item=>item.id===e.id);
  if(!rows.length) return '缺少来源记录';
  if(rows.length!==1) return '来源编号重复';
  if(blankSavedQuoteText(rows[0].abstract)) return '缺少摘要';
  if(blankSavedQuoteText(e.quote)) return '缺少引文';
  return rows[0].abstract.includes(e.quote)?'':'保存的摘要中未找到这段文字';
}
function citation(e,context,claim) {
  if(run.mode==='live') {
    const issue=liveQuoteIssue(e);
    if(issue) {
      const label=issue==='来源编号无效'?'编号无效':e.id;
      return el('p','note warn','['+label+'] 引文待核对：'+issue+'。');
    }
  }
  const source = run.sources.find(item=>item.id===e.id);
  const ref = source ? button('['+e.id+']',()=>showSource(source,e.quote,claim)) : el('span','',e.id+' ');
  if(source) {
    ref.setAttribute('aria-label',context+'核对 '+e.id+' 引文');
    ref.title = source.title;
  }
  return append(el('blockquote'),ref,e.quote);
}
function claimView(claim,context,status) {
  const referring={statement:claim.statement,status};
  const card = append(el('article','card'),el('h3','',claim.statement));
  for(const e of claim.evidence || []) card.append(citation(e,context,referring));
  if(claim.caveat) card.append(el('p','',claim.caveat));
  return card;
}
function reviewStatus(prov) {
  if(run.review_retry?.reason==='unknown') return '上次评审结果未知';
  const status = prov.revision?.status;
  return revisionStates[status] || (prov.review?'尚无修订结果':'等待评审');
}
function traceSummary(c) {
  const prov=run.provenance;
  if(!prov?.versions?.length) {
    if(run.status==='complete') c.append(el('p','note','旧记录无版本溯源，无法还原各版主张或确认评审意见来源。'));
    return;
  }
  const b=button(run.mode==='case'?'为什么修订？ →':'查看评审与版本 →',()=>{
    const target=$('[data-tab=review]');
    target.click();
    target.focus();
  });
  c.append(append(el('div','review-link'),
    el('span','',[reviewLabel(prov.review),reviewStatus(prov)].join('　·　')),b));
}
// A loaded snapshot survives tab changes only. Do not carry review position
// into another run or a reloaded revision, even if the version IDs match.
const reviewPositions=new WeakMap();
function unfinishedLive() {
  return run.mode==='live' && run.status!=='complete';
}
function snapshot(version,active) {
  const panel=el('section','snapshot'+(active?' published':''));
  const tag=version.id.toUpperCase();
  const label=version.kind==='draft'?'初稿':'修订稿';
  const saved=unfinishedLive()?(active?'最新保存稿':'较早保存稿'):'';
  const status=[label,version.id,saved?saved+'（未完成）':active?'当前版本':'非当前版本'].join(' · ');
  const head=append(el('div','snapshot-head'),el('h3','',tag+'　'+label));
  if(active || saved) head.append(el('span','chip',saved?saved+'（未完成）':'当前版本'));
  const source = version.origin==='editorial'?'预设案例文本 · 未调用模型':version.origin==='demo'?'固定演示 · 未调用模型':
    version.origin==='extractive'?'摘要摘录 · 非模型综合':actorLabel(version.actor);
  panel.append(head,el('p','snapshot-source',source));
  const report=version.report;
  const claims=report.claims || [];
  const claimBox=el('div','snapshot-claims');
  if(!claims.length) claimBox.append(el('p','meta','本版没有通过引文检查的主张。'));
  else if(claims.length===1) claimBox.append(claimView(claims[0],label+' · ',status));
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
        if(selected==='all'||Number(selected)===i) claimBox.append(claimView(item,label+' · 主张 '+(i+1)+' · ',status));
      }
    };
    const previous=reviewPositions.get(version);
    if(previous && previous.claims===claims && previous.count===claims.length &&
       (previous.value==='all'||claims[previous.value]===previous.item) &&
       [...picker.options].some(option=>option.value===previous.value)) {
      picker.value=previous.value;
    }
    picker.onchange=()=>{
      reviewPositions.set(version,{claims,count:claims.length,value:picker.value,item:claims[picker.value]});
      refresh();
    };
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
  if(review && !['editorial','demo'].includes(review.origin)) who.append('　'+actorLabel(review.actor));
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
  if(run.review_history?.length) {
    const prior=append(el('details','snapshot-note'),
      el('summary','','重试前的内置核对记录（'+run.review_history.length+'）'));
    for(const entry of run.review_history) {
      prior.append(el('p','reviewer',actorLabel(entry.review?.actor)));
      for(const item of entry.review?.issues || []) prior.append(el('p','issue',item.text));
    }
    top.append(prior);
  }
  c.append(top);
  const multiple=versions.length>1;
  c.append(el('h3','snapshot-title',multiple?'版本对照':'已保存的版本'));
  if(multiple && run.mode!=='case') c.append(el('p','snapshot-help','分别浏览各版主张。编号只表示版内顺序，不代表两版主张或评审意见一一对应。'));
  c.append(el('p','snapshot-help','点来源编号查看摘要原文。引文逐字匹配不代表内容支持主张。'));
  const grid=el('div','snapshots'+(multiple?'':' single'));
  for(const v of versions) grid.append(snapshot(v,v.id===prov.current));
  c.append(grid);
  // Let readers hand off the reviewed case without tabbing back past both versions.
  if(run.mode==='case' && run.case_id==='lost-in-the-middle-v1' && run.status==='complete') {
    const handoff=$('#exports a.primary');
    if(handoff) c.append(append(el('div','actions'),handoff.cloneNode(true)));
  }
  if(run.mode==='live' && run.status==='complete' && run.report) {
    c.append(button('返回研究报告',()=>{
      $('[data-tab=report]').click();
      const target=$('#content article h3') || $('#content .note');
      target.tabIndex=-1;
      target.focus({preventScroll:true});
      target.scrollIntoView({block:'start',inline:'nearest'});
    },'secondary'));
    if(completedComparison(run)) {
      const link=$('#exports a.primary');
      if(link) c.append(el('p','meta','转发前请检查报告中的检索式、旧稿、评审意见和模型调用记录。'),
        append(el('div','actions'),link.cloneNode(true)));
    }
  }
}
function report(c) {
  if(!run.report) {
    c.append(el('p','empty',run.status==='paused'?'先确认来源，再生成研究报告。':'尚未生成研究报告。'));
    return;
  }
  if(unfinishedLive()) c.append(el('p','note warn','阶段记录 · 任务尚未完成，以下内容不是最终结论。'));
  const scope = run.synthesis==='extractive'?'这是原文摘录，不是模型综合。':'点击来源编号可在摘要中核对引文。逐字匹配不代表主张已被验证。';
  c.append(el('p','note',scope+(run.provenance?.revision?.status==='applied'?' 审查后已修订一次。':'')+
    (run.report.dropped_claims?' 未通过引文检查的主张：'+run.report.dropped_claims+'。':'')));
  const casePath=run.mode==='case' && run.case_id==='lost-in-the-middle-v1' &&
    run.status==='complete' && run.report.claims.length;
  if(!casePath) traceSummary(c);
  if(!run.report.claims.length) c.append(el('p','empty','没有可核查的主张。'));
  const status=[unfinishedLive()?'阶段记录（未完成）':'当前报告',run.provenance?.current].filter(Boolean).join(' · ');
  for(const claim of run.report.claims) c.append(claimView(claim,'',status));
  // Keep the one interactive coverage panel in reading and keyboard order.
  if(casePath) {
    c.append($('#coverage'));
    // Forward tab order: claim → evidence gap → reason for revision.
    traceSummary(c);
  }
  for(const [label,items] of [['局限',run.report.limitations],['下一步',run.report.next_steps],['反方审查',run.review]]) {
    if(items?.length) c.append(append(el('div','card'),el('h3','',label),append(el('ul'),...items.map(v=>el('li','',v)))));
  }
}
function audit(c) {
  if(run.plan) c.append(append(el('div','card'),el('h3','',run.mode==='case'?'案例问题':'检索计划'),el('p','',run.plan.focus),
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
  // Restore the same <details> before clearing a report or changing views.
  const coverage=$('#coverage');
  if(coverage.parentElement===c) $('#filters').before(coverage);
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
function renderHistory(preserveFocus=true) {
  const list = $('#history');
  // A poll can rebuild this list while someone is tabbing between runs.
  const active = document.activeElement;
  const keep = preserveFocus && active?.parentElement===list ? active.dataset.runId : null;
  let nextFocus;
  $('#historyCount').textContent = records.length;
  list.replaceChildren(...records.map(x=>{
    const b = button('',()=>load(x.id,true),x.id===run?.id?'active':'');
    b.dataset.runId = x.id;
    if(keep && keep===x.id) nextFocus=b;
    b.title = x.question;
    if(x.id===run?.id) b.setAttribute('aria-current','page');
    return append(b,el('b','',x.question),el('small','',[
      x.mode==='case'?'公开论文案例':x.mode==='demo'?'演示':'正式',statuses[x.status],!offline && dateLabel(x.updated)
    ].filter(Boolean).join(' · ')));
  }));
  if(nextFocus && document.activeElement===document.body && nextFocus.getClientRects().length) {
    nextFocus.focus({preventScroll:true});
  }
  if(!records.length) list.append(el('p','','启动研究后，可在这里继续任务或查看报告。'));
}
async function refreshHistory() {
  const version = ++historyVersion;
  const data = await api('runs');
  if(version!==historyVersion) return;
  records = data;
  for(const item of records) {
    if(item.status!=='paused') selectionDrafts.delete(item.id);
  }
  renderHistory();
}
function closeNav() {
  $('#navigation').classList.remove('open');
  $('#menuToggle').setAttribute('aria-expanded','false');
}
// Rebuilding unchanged evidence or a draft detaches the source dialog opener.
// Keep the original DOM through idle review polls; changed data always wins.
function keepDraftView(current,next,view,go) {
  return !go && current?.mode==='live' && current.status==='running' &&
    ((view==='report' && !!current.report) || (view==='evidence' && !!current.sources?.length)) &&
    JSON.stringify(current)===JSON.stringify(next);
}
async function load(id,go=false,reconcileSelection=false) {
  if(go) { epoch++; clearTimeout(timer); closeNav(); }
  const seq = epoch;
  try {
    const next = await api('runs/'+id);
    if(seq!==epoch) return;
    // Keep focus and the local draft when confirmation never reached the server.
    if(reconcileSelection && next.status==='paused' && JSON.stringify(next)===JSON.stringify(run)) return;
    if(keepDraftView(run,next,tab,go)) {
      timer=setTimeout(()=>load(id),1150);
      return;
    }
    const different = run?.id !== id;
    choice = selectionFor(next);
    if(different || run?.status!==next.status) {
      if(reviewRecovery(next)) tab='review';
      else if(next.status==='complete') tab='report';
      else if(next.status==='paused' || go) tab='evidence';
    }
    if(different) { $('#search').value=''; $('#filter').value='all'; }
    run = next;
    paint(!go);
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
    selectionDrafts.delete(id);
    if(seq===epoch) await load(id,true);
    else await refreshHistory();
  } catch(e) {
    // A failed response is never a reason to POST twice. Re-read the saved
    // state in case a concurrent tab or an interrupted response advanced it.
    if(action==='continue') {
      if(seq!==epoch || run?.id!==id) return;
      await load(id,false,true);
      if(seq!==epoch || run?.id!==id) return;
      if(run.status!=='paused') {
        error('已重新读取任务状态，请以服务器保存的来源为准。');
        return;
      }
    } else if(d.retry_review && seq===epoch) await load(id);
    error(e);
  }
  finally { mutation=false; }
}
function updateCount() { $('#count').textContent = $('#question').value.length; }
function compose(previous) {
  clearTimeout(timer);
  epoch++;
  closeNav();
  run=null; tab='evidence';
  copiedRoutes = previous?.mode==='live' ? {...previous.models} : {};
  changedModels = {};
  $('#question').value = previous?.question || '';
  $('#mode').value = previous?.mode || 'demo';
  $('#gate').checked = previous?.gate ?? true;
  for(const role of Object.keys(roles)) {
    const sel = $('#model-'+role);
    sel.value = previous?.models?.[role] || '';
    const prior = previous?.model_labels?.[role];
    const current = config.models.find(x=>x.id===sel.value);
    if(current && prior && prior!==current.model){
      changedModels[role]='同名配置已从 '+prior+' 更换为 '+current.model;
      sel.value='';
    }
    if(!sel.value || sel.selectedOptions[0]?.disabled) sel.value='';
  }
  updateCount(); selectionMode(); paint(false);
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
  const focused = document.activeElement === e.target;
  for(const s of visibleSources()) {
    if(e.target.checked) choice.add(s.id); else choice.delete(s.id);
  }
  rememberSelection(run,choice);
  content();
  if(focused && e.target.disabled) $('#filter').focus();
};
async function createRun(payload) {
  if(mutation) return;
  mutation = true;
  $('#openCase').disabled = $('#start').disabled = true;
  const seq = ++epoch;
  try {
    const x = await api('runs',payload);
    if(seq===epoch) await load(x.id,true);
    else await refreshHistory();
  } catch(err) { error(err); }
  finally { mutation=false; $('#openCase').disabled=$('#start').disabled=false; }
}
$('#openCase').onclick = () => createRun({mode:'case',gate:true});
$('#composer').onsubmit = e => {
  e.preventDefault();
  const models = {};
  for(const k of Object.keys(roles)) models[k] = $('#model-'+k).value;
  const expected_models=Object.fromEntries(Object.entries(models).map(([k,v])=>[k,config.models.find(m=>m.id===v)?.model]));
  return createRun({question:$('#question').value,mode:$('#mode').value,gate:$('#gate').checked,models,expected_models});
};
if(offline) $('#storage').textContent = '仅保留至页面关闭或刷新';
else document.querySelectorAll('[data-live-only]').forEach(x=>x.hidden=false);
paint();
configUI();
api('config').then(async x=>{
  config=x;configUI();fillCaseGap();
  if(offline) return;
  if(/^[a-f0-9]{32}$/.test(params.get('run'))) return load(params.get('run'),true);
  if(projectId){
    const project=await api('projects/'+projectId);
    if(!run && !$('#question').value) compose({question:project.question,mode:'live'});
  }
}).catch(error);
refreshHistory().catch(error);
// Keep controls inert and out of view until the workbench has initialized.
const startupGate = $('#startupGate');
if (startupGate) {
  startupGate.replaceWith(...startupGate.childNodes);
  $('#sourceStartup').remove();
}
