
'use strict';
const $ = s=>document.querySelector(s);
const esc = v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const paths = {
 home:'M3 3h7v9H3zM14 3h7v5h-7zM14 12h7v9h-7zM3 16h7v5H3z',
 idea:'M9 17c0-4-4-4-4-9a7 7 0 1 1 14 0c0 5-4 5-4 9zM10 21h4',
 source:'M12 6C9 4 6 4 2 5v14q5-2 10 1 5-3 10-1V5q-5-1-10 1v14',
 experiment:'M8 3h8m-6 0v7L4 19q-1 2 2 2h12q3 0 2-2l-6-9V3M8 14h8',
 figure:'M3 3v18h18M7 15l4-5 4 2 6-8',
 write:'M4 20l4-1L21 6l-3-3L5 16zM15 6l3 3M12 20h9',
 polish:'M2 5h11M7 2v3M11 5q-1 8-9 11M4 9l7 6M12 21l5-12 5 12M14 17h6',
 review:'M6 4H4v17h16V4h-3M8 2h8v4H8zM8 13l3 3 5-6',
 plus:'M5 12h14M12 5v14',down:'M6 9l6 6 6-6',next:'M9 6l6 6-6 6',
 layers:'M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5',
 arrow:'M4 12h16m-6-6 6 6-6 6',close:'M6 6l12 12M6 18L18 6',
 tick:'M4 12l5 5L20 6',export:'M12 3v12M7 10l5 5 5-5M4 15v6h16v-6',
 menu:'M3 6h18M3 12h18M3 18h18',link:'M14 4h6v6M20 4L10 14M10 5H4v15h15v-6',
 folder:'M2 5h7l3 3h10v12H2z',search:'M18 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0zm-2 5 5 6',
 ai:'M11 3l2.4 6.6L20 12l-6.6 2.4L11 21l-2.4-6.6L2 12l6.6-2.4zM19 1v5m-2.5-2.5h5',
 save:'M12 2l8 3v6q0 7-8 11-8-4-8-11V5zM8 11l3 3 5-5',
 clock:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0zM12 7v5l3 2',
 sliders:'M3 7h4m4 0h10M3 17h10m4 0h4M7 4h4v6H7zM13 14h4v6h-4z'
};
const icon = name=>`<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[name]}"/></svg>`;
const pages = {home:'项目概览',idea:'选题与假设',source:'文献与证据',experiment:'实验管理',figure:'图表工作室',write:'论文写作',polish:'双语精修',review:'复查与导出'};
const sub = {
 idea:'比较竞争解释，确定哪些观测能推翻当前假设。',source:'从检索记录中选取原文，或补充自己的论文摘录。',
 experiment:'导入观测结果，或用标注数据在本机搜索最佳分类阈值。',figure:'选择已保存的实验，调整图形并导出矢量图。',
 write:'按章节撰写论文，在正文中引用可复查的证据。', polish:'对照中英文，逐条审核修改建议。两侧内容与论文写作同步。',
 review:'逐项检查证据、引用和语言差异。自动检查无法判断结论是否成立。'
};
const button=(label,act,ic='',cls='',arg='')=>`<button type="button" data-act="${act}" data-arg="${esc(arg)}" class="${cls}">${ic?icon(ic):''}${esc(label)}</button>`;
const tag=(s,c='')=>`<span class="tag ${c}">${esc(s)}</span>`;
const opt=(v,name,current)=>`<option value="${esc(v)}" ${v===current?'selected':''}>${esc(name)}</option>`;
const input=(name,label,value='',max=100,ph='',required=true)=>`<label>${esc(label)}<input name="${name}" value="${esc(value)}" maxlength="${max}" placeholder="${esc(ph)}" ${required?'required':''}></label>`;
const area=(name,label,value='',rows=3,max=2000,ph='',required=true)=>`<label>${esc(label)}<textarea rows="${rows}" name="${name}" maxlength="${max}" placeholder="${esc(ph)}" ${required?'required':''}>${esc(value)}</textarea></label>`;
const elBy=(a,id)=>a.find(x=>x.id===id);
const lit=()=>'/literature?project='+p.id;
const ep=()=>'/api/projects/'+p.id;
const fmt=n=>Number(n.toPrecision(6)).toString();
const dt=t=>new Date(t).toLocaleString('zh-CN',{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'});
let p, projects, config, page='home', section='P1', experimentId='', currentFig='', busy=false, toastTimer;
let modelId='', dirty=false, chartSeq=0, saveTimer;
const model=()=>config.models.find(m=>m.id===modelId&&m.ready);
const url = new URL(location.href);
async function api(path, data) {
 const res=await fetch(path,data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
 const json=await res.json();
 if(!res.ok) throw Error(json.error||'操作失败');
 return json;
}
function toast(text,error=false){
 if(error&&$('#modal').open){
  let box=$('#modal .formError');
  if(!box){box=document.createElement('div');box.className='formError';box.setAttribute('role','alert');$('#modal').append(box)}
  box.textContent=text;box.scrollIntoView({block:'nearest'});return;
 }
 clearTimeout(toastTimer);const t=$('#toast');
 t.textContent=text;t.classList.toggle('error',error);t.hidden=false;
 toastTimer=setTimeout(()=>t.hidden=true,error?7500:3200);
}
function failed(err){toast(err.message||String(err),true)}
async function change(action,data){
 p=await api(ep()+'/'+action,{...data,rev:p.rev});
 const a=elBy(projects,p.id); if(a) a.title=p.title;
}
function openDialog(title,html,wide=false){
 const modal=$('#modal');
 modal.classList.toggle('wide',wide);
 modal.innerHTML=`<div class="line"><h2 id="dialogTitle">${esc(title)}</h2><button type="button" class="plain square" data-act="close" aria-label="关闭">${icon('close')}</button></div>${html}`;
 if(!modal.open)modal.showModal();
 modal.scrollTop=0;
}
function form(title,content,confirm,fn,wide=false){
 openDialog(title,`<form id="actionForm" class="stack">${content}<div class="actions end">${button('取消','close')}<button type="submit" class="primary">${esc(confirm)}</button></div></form>`,wide);
 $('#actionForm').onsubmit=e=>{
   e.preventDefault();
   lock(async()=>{
     const data=Object.fromEntries(new FormData(e.target));
     await fn(data);
     $('#modal').close();
     render();
   },e.submitter);
 };
}
async function lock(fn,target){
 if(busy)return;
 busy=true;
 if(target)target.disabled=true;
 try{await fn()}catch(e){failed(e)}finally{busy=false;if(target)target.disabled=false}
}
function go(where,id){
 if(id?.startsWith('P'))section=id;
 if(id?.startsWith('E')){experimentId=id;currentFig=''}
 if(id?.startsWith('F'))currentFig=id;
 page=Object.hasOwn(pages,where)?where:'home';
 render();window.scrollTo(0,0);$('#main').focus({preventScroll:true});
}
function rail(show){
 $('#rail').classList.toggle('open',show);$('#shade').hidden=!show;
}
function render(){
 rail(false);
 history.replaceState(null,'','/?project='+p.id+'#'+page);
 document.title=pages[page]+' · '+p.title+' · Tryce Research';
 $('#projectBox').innerHTML=`<div class="railTitle">当前项目</div><button class="switch" data-act="projects">${icon('folder')}<span>${esc(p.title)}</span>${icon('down')}</button>
 ${button('新建项目','new','plus','new')}`;
 $('#railnav').innerHTML=Object.keys(pages).map(k=>
    (k==='home'?'<div class="railTitle">研究空间</div>':k==='write'?'<div class="railTitle">撰写与交付</div>':'')+
    `<button class="nav" data-act="go" data-arg="${k}" ${k===page?'aria-current="page"':''}>${icon(k)}${pages[k]}${k==='review'&&p.checks.length?`<span class="badge">${p.checks.length}</span>`:''}</button>`).join('');
 $('#bottom').innerHTML=`${button('模型与设置','settings','sliders','nav')}<div class="local">${icon('save')}本机存储 <small>v0.68</small></div>`;
 $('#top').innerHTML=`<div class="row crumb"><button id="menu" data-act="menu" aria-label="打开菜单">${icon('menu')}</button><span>科研工作台</span>${icon('next')}<b>${pages[page]}</b></div>
 <div class="actions"><span class="saved" id="saved"><i></i>已保存到本机</span>${button('导出','export','export','')}</div>`;
 const actions={
  home:button('新建实验','measure','plus','primary'),
  idea:button('AI 构思','aiIdea','ai')+button('添加 Idea','idea','plus','primary'),
  source:button('手动摘录','source','plus')+`<a class="btn primary" href="${lit()}">${icon('search')}检索文献</a>`,
  experiment:`<a class="btn" href="/lab?project=${p.id}">${icon('experiment')}合成实验室</a>`+button('新建实验','measure','plus','primary'),
  figure:button('新建图表','newFig','plus'),review:button('导出复查包','export','export','primary')
 };
 $('#main').innerHTML=`<div class="intro"><div><div class="headline"><h1>${esc(page==='home'?p.title:pages[page])}</h1>${page==='home'?`<button data-act="meta" aria-label="编辑项目" class="square plain">${icon('write')}</button>${p.demo?tag('演示项目','gold'):''}`:''}</div><p>${esc(page==='home'?p.question:sub[page])}</p></div><div class="actions">${actions[page]||''}</div></div><div id="body"></div>`;
 const draw={home:overview,idea:ideas,source:sources,experiment:experiments,figure:figures,write:editor,polish:editor,review:review};
 draw[page]();
}
function empty(ic,title,desc,btn){
 return `<div class="empty">${icon(ic)}<h3>${esc(title)}</h3><p>${esc(desc)}</p><div class="actions">${btn}</div></div>`;
}
function expTable(list){
 return `<div class="scroll"><table><thead><tr><th>实验名称</th><th>方法</th><th>数据行</th><th>指标</th><th></th></tr></thead><tbody>${list.map(e=>`<tr><td><button type="button" class="plain" data-act="exp" data-arg="${e.id}">${tag(e.id)}${esc(e.name)}</button></td><td>${({csv:'分组统计',sweep:'阈值搜索',paired:'配对评测'})[e.mode]}</td><td>${e.rows}</td><td>${esc(e.metric)}</td><td>${button('查看','exp','','plain',e.id)}</td></tr>`).join('')}</tbody></table></div>`;
}
function overview(){
 const f=p.figures.at(-1), e=f&&elBy(p.experiments,f.exp), a=elBy(p.ideas,p.active);
 const written=p.sections.filter(s=>s.zh||s.en).length;
 const stats=[['idea','研究想法',p.ideas.length],['source','文献证据',p.sources.length],['experiment','实验记录',p.experiments.length],['figure','已存图表',p.figures.length]];
 const tasks=[['idea','确定研究假设',!!a?.plan],['source','收集文献证据',p.sources.some(s=>s.quote)],['experiment','分析实验数据',p.experiments.length>0],['figure','生成结果图表',!!f],['write','撰写论文章节',written===p.sections.length],['polish','核对中英文稿',written===7&&!p.checks.some(i=>i.page==='polish')],['review','复查与导出',!p.checks.length]];
 const next=tasks.find(t=>!t[2]);
 const done=tasks.filter(t=>t[2]).length;
 $('#body').innerHTML=`<div class="stats panel">${stats.map(([k,n,v])=>`<button data-act="go" data-arg="${k}" class="stat"><span class="tile ${k}">${icon(k)}</span><span><small>${n}</small><strong>${v}</strong></span>${icon('next')}</button>`).join('')}</div>
 <div class="grid overview">
 <div class="panel graph">${f?`<div class="line"><h2>${esc(f.title)}</h2>${button('编辑图表','fig','figure','plain',f.id)}</div>
 <div class="row meta">${tag(f.id)} ${esc(f.exp)} · ${esc(e.metric)} ${e.synthetic?tag('合成数据','gold'):''}</div>
 <img class="chart" src="${ep()}/${f.id}.svg" alt="${esc(f.title)}">
 <div class="chartFoot">${icon('layers')}<span>${esc(f.caption||e.name)}${f.errors?' · 误差线为 ±1 SD':''}</span></div>`:empty('figure','从实验数据生成图表',p.experiments.length?'已有实验可以绘制。':'导入 CSV 后，可按分组计算均值、绘制误差线。',p.experiments.length?button('去绘图','go','figure','primary','figure'):button('新建实验','measure','plus'))}</div>
 <div class="panel roadmap"><div class="line"><h2>研究进度</h2><span class="small">${done} / 7</span></div><progress max="7" value="${done}"></progress>
 ${tasks.map(t=>`<button class="step ${t===next?'current':''}" data-act="go" data-arg="${t[0]}"><span class="dot ${t[2]?'done':''}">${t[2]?icon('tick'):''}</span>${t[1]}${t[0]==='write'?`<small>${written}/7</small>`:''}${icon('next')}</button>`).join('')}
 ${button(next?'继续'+next[1]:'查看复查包','go','arrow','tinted wideBtn',next?.[0]||'review')}</div></div>
 <div class="panel bottomPanel"><div class="line"><h2>最近实验</h2>${button('查看全部','go','arrow','plain','experiment')}</div>${p.experiments.length?expTable(p.experiments.slice(-4).reverse()):'<p>新建实验后，分析记录会出现在这里。</p>'}</div>
 ${a?`<div class="panel bottomPanel"><div class="line"><h2>当前假设</h2>${button('查看方案','go','arrow','plain','idea')}</div><p>${esc(a.hypothesis)}</p></div>`:''}`;
}
function projectDialog(create){
 form(create?'新建研究项目':'编辑项目',input('title','项目名称',create?'':p.title,90,'例如，错误线索对记忆提取的影响')+area('question','研究问题',create?'':p.question,4,600,'你希望区分哪两种解释？'),create?'创建项目':'保存',async data=>{
   if(!create)return change('meta',data);
   p=await api('/api/projects',data);projects.unshift({id:p.id,title:p.title});section='P1';page='idea';experimentId=currentFig='';
 });
}
function ideaDialog(a={}){
 form(a.id?'编辑假设':'添加研究想法',input('title','Idea 标题',a.title,120)+area('hypothesis','可检验的预测',a.hypothesis,2,1500)+area('alternative','竞争解释',a.alternative,2,1000,'还有什么机制能产生同样的结果？',false)+area('plan','实验设计与否证条件',a.plan,3,2000,'记录对照、变量、预算和停止条件',false)+input('metric','主指标',a.metric,45,'例如，准确率 (%)',false),'保存并采用',async d=>{await change('idea',{...d,id:a.id});page='idea'});
}
function ideas(){
 $('#body').innerHTML=`<div class="stack">${p.ideas.length?p.ideas.map(a=>`<article class="panel"><div class="line"><h2>${tag(a.id)} ${esc(a.title)}</h2>${p.active===a.id?tag('当前假设','green'):button('采用假设','activate','','',a.id)}</div>
 <dl>${[['预测',a.hypothesis],['竞争解释',a.alternative],['验证方案',a.plan],['主指标',a.metric]].map(([k,v])=>`<dt>${k}</dt><dd>${esc(v||'待补充')}</dd>`).join('')}</dl>
 <div class="actions end">${button('编辑','idea','write','',a.id)}${p.active===a.id?button('设计实验','measure','experiment','primary'):''}</div></article>`).join(''): `<div class="panel">${empty('idea','从一个可检验的想法开始',p.question,button('添加 Idea','idea','plus','primary')+button('AI 构思','aiIdea','ai'))}</div>`}</div>`;
}
function sources(){
 $('#body').innerHTML=`<div class="panel line strip"><div><h3>文献研究记录</h3><p>已完成的检索可以导入已选摘要、引文和当前主张。</p></div>${button('从历史导入','runs','clock')}</div><div class="stack">
 ${p.sources.length?p.sources.map(s=>`<article class="panel"><div class="line"><h2>${tag(s.id)} ${esc(s.title)}</h2>${s.url?`<a class="btn" target="_blank" rel="noreferrer" href="${esc(s.url)}">原文 ${icon('link')}</a>`:''}</div>
 <p class="meta">${esc([s.authors,s.year,s.doi].filter(Boolean).join(' · '))}</p>
 <blockquote>${esc(s.quote||'仅有题录，未获取摘要。')}</blockquote>
 <p>${esc(s.note)}</p><div class="line"><small>${esc(s.origin)} ${esc(s.locator)}</small>
 <div class="actions">${s.run?`<a href="${lit()}&run=${s.run}">回看评审 ${icon('link')}</a>`:''}${button('引用到正文','cite','','',s.id)}</div></div></article>`).join(''):
 `<div class="panel">${empty('source','尚无文献证据','正式检索会将检索词发送给外部学术索引。',`<a class="btn primary" href="${lit()}">进入文献研究</a>`)}</div>`}</div>`;
}
function sourceDialog(){
 form('添加文献摘录',input('title','文献标题','',400)+`<div class="pair">${input('authors','作者','',300,'',false)}${input('year','年份','',10,'',false)}</div>`+input('url','原文链接','',1500,'https://…',false)+input('doi','DOI','',180,'',false)+area('quote','原文摘录','',4,3000)+area('note','支持或质疑哪条主张？','',2,1500,'记录适用条件和局限',false),'保存证据',d=>change('source',d));
}
async function runs(id){
 const list=(await api('/api/runs')).filter(r=>r.status==='complete'&&r.mode!=='demo');
 if(!list.length)return openDialog('导入文献记录',`<p>没有已完成的正式检索或公开案例。</p><a class="btn" href="${lit()}">前往文献研究</a>`);
 form('导入已选证据',`<label>研究记录<select name="id">${list.map(r=>opt(r.id,dt(r.updated)+' · '+r.question,id)).join('')}</select></label><p>导入当前主张和匹配的原文。没有对应主张时保留摘要前 500 字或题录。相同摘录自动跳过。</p>`,'导入本项目',d=>change('attach',d));
}

const templates={
 paired:"编号,标准答案,原始,改进\n1,A,A,A\n2,B,A,B\n3,C,C,C\n4,D,A,C",
 csv:"轮次,基线,候选\n1,72,78\n1,74,80\n2,78,83\n2,76,85\n3,80,88\n3,78,86",
 sweep:"id,split,score,label\na,dev,0.3,0\nb,dev,0.4,1\nc,dev,0.7,1\nd,dev,0.2,0\ne,test,0.45,1\nf,test,0.37,0\ng,test,0.6,1\nh,test,0.15,0"
};
function measureDialog(){
 const a=elBy(p.ideas,p.active);
 form('新建实验',`<div class="tabs"><button type="button" data-mode="csv" class="chosen">CSV 分组统计</button><button type="button" data-mode="paired">配对评测</button><button type="button" data-mode="sweep">自动阈值搜索</button></div>
 ${a?`<div class="note">${tag(a.id)} ${esc(a.title)} · 保存当前假设快照</div>`:''}
 <div class="pair">${input('name','实验名称','',100,'例如，主实验 · 三种条件')}<div id="measureopts"></div></div>
 ${area('note','实验配置与数据出处',a?.plan,2,1500,'模型、数据集、划分、随机种子、环境等',false)}
 <div id="pairs" hidden></div><div><div class="line"><h3>观测数据</h3>${button('填入合成示例','example','','plain')}</div><p class="meta" id="format"></p></div>
 <input id="upload" aria-label="导入 CSV" type="file" accept=".csv,text/csv"><textarea id="raw" name="csv" rows="6" maxlength="1500000" required aria-label="CSV 数据"></textarea>
 <label class="check"><input type="checkbox" name="synthetic" ${p.demo?'checked disabled':''}>合成数据，仅用于演示</label>`,'运行并保存',async d=>{
   await change('measure',{...d,mode:$('.chosen[data-mode]').dataset.mode,synthetic:!!d.synthetic,budget:Number(d.budget),tasks:d.mapping?.trim().split(/\r?\n/).map(l=>l.split(/[,，]/))});
   page='experiment';experimentId=p.experiments.at(-1).id;currentFig='';
 },true);
 const set=mode=>{
   const auto=mode==='sweep',paired=mode==='paired';
   $('#pairs').hidden=!paired;
   $('#pairs').innerHTML=paired?area('mapping','逐行填写「任务名,真值列,基线预测列,对照预测列」','',2,3000,'分类,标准答案,原始,改进'):'';
   if(Object.values(templates).includes($('#raw').value))$('#raw').value='';
   for(const b of document.querySelectorAll('[data-mode]'))b.classList.toggle('chosen',b.dataset.mode===mode);
   $('#measureopts').innerHTML=paired?'<p>指标 · 配对准确率 (%)</p>':auto?`<label>预算（含基线）<select name="budget">${[5,9,19,39].map(n=>opt(n,n+' 个候选阈值',9)).join('')}</select></label>`:input('metric','纵轴指标',a?.metric||'',45,'例如，F1 (%)');
   $('#format').textContent=paired?'每行一个样本，按列名匹配。去除首尾空白后按文本严格判等，区分大小写。只报配对计数，不假定各行独立。':auto?'id,split,score,label 四列。用 dev 的准确率选阈值，再评估 test。每行唯一 ID，分数 0–1，标签 0 或 1。基线 0.5，平局保留较早方案。':'第一列为横轴，其余为数值系列。也支持 x,series,value 长表。相同条件按均值汇总，不填补缺失值。UTF-8，最大 1.5 MB。';
   $('#raw').placeholder=templates[mode];
 };
 for(const b of document.querySelectorAll('[data-mode]'))b.onclick=()=>set(b.dataset.mode);
 set('csv');
 $('#upload').onchange=async ev=>{
   try{
    const file=ev.target.files[0];if(!file)return;
    if(file.size>1500000)throw Error('请选择 1.5 MB 以内的数据');
    $('#raw').value=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());
    if(!p.demo)$('[name=synthetic]').checked=false;
    if(!$('[name=name]').value)$('[name=name]').value=file.name.replace(/\.csv$/i,'').slice(0,100);
   }catch{toast('读取失败，请用 UTF-8 CSV，最大 1.5 MB。',true)}
 };
}
function table(head,rows){
 return `<div class="scroll"><table><thead><tr>${head.map(c=>`<th>${esc(c)}</th>`).join('')}</tr></thead><tbody>${rows.map(r=>`<tr>${r.map(v=>`<td>${esc(v)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
}
function values(e){
 return table([e.axis,...e.series],e.points.map(pt=>[pt.x,...pt.cells.map(c=>fmt(c.mean)+(c.sd===null?'':` ± ${fmt(c.sd)}`)+` (n=${c.n})`)]));
}
function experiments(){
 const list=p.experiments.slice().reverse(), e=elBy(list,experimentId)||list[0];
 if(!e){$('#body').innerHTML=`<div class="panel">${empty('experiment','首次实验','可以直接粘贴数据，也可以先试跑内置模板。',button('新建实验','measure','plus','primary'))}</div>`;return}
 experimentId=e.id;
 $('#body').innerHTML=`<div class="stack"><div class="panel"><div class="line"><h2>${tag(e.id)} ${esc(e.name)} ${e.synthetic?tag('合成数据','gold'):''}</h2>
 <div class="actions"><a class="btn" href="${ep()}/${e.id}.csv">CSV ${icon('export')}</a>${button('绘图','plot','figure','',e.id)}${button('写入结果','results','write','primary',e.id)}</div></div>
 <p class="meta">${esc(dt(e.created))} · ${e.rows} 行 · ${esc(e.metric)} ${e.idea.title?' · '+esc(e.idea.title):''}</p>
 <div class="note">${esc(e.zh)}</div>
 ${e.pairs?`<h3>同一批样本的两次预测</h3>${table(['任务','均正确','正确 → 错误','错误 → 正确','均错误'],e.pairs.map(t=>[t.name,t.both,t.lost,t.gained,t.neither]))}${values(e)}<p>逐行计数。重复观测不能视为独立样本。</p>`:e.test?`<h3>开发集搜索轨迹 · ${e.budget} 轮</h3>${table(['阈值','准确率 (%)','决策'],e.trace.map(t=>[t.threshold,fmt(t.accuracy),t.decision]))}<p>仅在开发集选择配置。留出集仅用于比较所选配置与基线，继续调参需另备独立数据。</p>`:`<h3>分组统计 · 均值与样本标准差</h3>${values(e)}`}
 <details><summary>配置、方案与数据指纹</summary><p class="copy">${esc(e.note||'未记录配置')}</p><p>${esc(e.idea.hypothesis)} ${esc(e.idea.plan)}</p>${e.pairs?table(['任务','真值列','基线列','对照列'],e.pairs.map(t=>[t.name,...t.columns])):''}<code>SHA-256 · ${e.sha256}</code></details></div>
 <div class="panel"><h2>全部实验</h2>${expTable(list)}</div></div>`;
}
function figures(){
 const list=p.experiments.slice().reverse();
 if(!list.length){$('#body').innerHTML=`<div class="panel">${empty('figure','请先添加一组数据','分组统计和阈值搜索都可以绘图。',button('新建实验','measure','plus','primary'))}</div>`;return}
 const f=elBy(p.figures,currentFig)||(!experimentId&&p.figures.at(-1));
 const e=elBy(list,f?.exp||experimentId)||list[0];
 $('#body').innerHTML=`<div class="grid figgrid"><div class="panel">
 <div class="line"><h2 id="chartName">图表预览</h2><div class="actions">${button('SVG','svg','export')}${button('PNG','png','export')}</div></div>
 <div id="plot"></div><p id="caption" class="copy"></p><div id="figureMore"></div>
 </div><form id="figForm" class="panel stack">
 <label>数据来源<select name="exp">${list.map(a=>opt(a.id,a.id+' · '+a.name,e.id)).join('')}</select></label>
 ${input('title','图题',f?.title||e.name,100)}
 <label>图形<select name="kind">${[['line','折线图'],['bar','分组柱状图'],['dot','点图']].map(a=>opt(...a,f?.kind||(e.pairs?'bar':'line'))).join('')}</select></label>
 <div class="pair">${input('axis','横轴',f?.axis||e.axis,55)}${input('metric','纵轴',f?.metric||e.metric,45)}</div>
 <label class="check"><input type="checkbox" name="errors" ${f?.errors?'checked':''}>误差线 ±1 SD（n ≥ 2）</label>
 <label class="check"><input type="checkbox" name="zero" ${f?.zero?'checked':''}>纵轴包含零点（柱状图默认开启）</label>
 ${area('caption','图注',f?.caption||'',2,800,'写明条件、样本量和误差含义',false)}
 <button class="primary">${f?'另存为新图':'保存图表'}</button></form></div>
 <div class="panel bottomPanel"><h2>已存图表</h2>${p.figures.slice().reverse().map(x=>`<div class="line entry"><button class="plain" data-act="fig" data-arg="${x.id}">${tag(x.id)}${esc(x.title)} · ${x.exp}</button><div class="actions"><a class="btn" href="${ep()}/${x.id}.svg">SVG ${icon('export')}</a>${button('插入论文','cite','','',x.id)}</div></div>`).join('')||'<p>保存后可作为图号插入论文。</p>'}</div>`;
 const form=$('#figForm');
 form.oninput=ev=>{
   const e=elBy(list,form.elements.exp.value);
   if(ev.target.name==='exp'){
    for(const [k,v] of Object.entries({axis:e.axis,metric:e.metric,title:e.name,caption:''}))form.elements[k].value=v;
   }
   chartSeq++;$('#plot').replaceChildren();
   clearTimeout(saveTimer);saveTimer=setTimeout(()=>preview().catch(failed),180);
 };
 form.onsubmit=ev=>{ev.preventDefault();lock(async()=>{
   await change('figure',figureData());currentFig=p.figures.at(-1).id;render();toast(currentFig+' 已保存，可插入论文');
 },ev.submitter)};
 preview().catch(failed);
}
function figureData(){
 const d=Object.fromEntries(new FormData($('#figForm')));
 return {...d,zero:!!d.zero,errors:!!d.errors};
}
async function preview(){
 const form=$('#figForm');
 if(!form?.checkValidity())return;
 const seq=++chartSeq,d=figureData(),e=elBy(p.experiments,d.exp);
 const {svg}=await api(ep()+'/preview',d);
 if(seq!==chartSeq||$('#figForm')!==form)return;
 $('#chartName').textContent=d.title;
 $('#plot').innerHTML=svg;
 $('#caption').textContent=d.caption;
 $('#figureMore').innerHTML=`<div class="row meta">${tag(e.id)}${esc(e.name)} ${e.synthetic?tag('合成数据','gold'):''}</div><details><summary>核对图中数据 · ${e.test?'开发集准确率':'均值、标准差与样本量'}</summary>${values(e)}</details>`;
 return svg;
}
function download(blob,name){
 const a=document.createElement('a');
 a.href=URL.createObjectURL(blob);a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000);
}
async function exportChart(kind){
 if(!$('#figForm').reportValidity())return;
 const svg=await preview();if(!svg)return;
 if(kind==='svg')return download(new Blob([svg],{type:'image/svg+xml'}),'tryce.svg');
 const img=new Image();img.src='data:image/svg+xml;charset=utf-8,'+encodeURIComponent(svg);
 await img.decode();
 const c=document.createElement('canvas');c.width=img.width*3;c.height=img.height*3;
 c.getContext('2d').drawImage(img,0,0,c.width,c.height);
 c.toBlob(b=>download(b,'tryce.png'));
}
function review(){
 $('#body').innerHTML=`<div class="grid"><div class="panel"><div class="line"><h2>投稿前检查</h2>${tag(p.checks.length+' 项提醒',p.checks.length?'gold':'green')}</div>
 ${p.checks.map(i=>`<button class="issue" data-act="issue" data-arg="${i.page},${i.id}">${icon(i.page)}<span>${esc(i.text)}</span>${icon('next')}</button>`).join('')||'<p>未发现预设规则中的问题。仍需人工确认来源、统计与匿名要求。</p>'}</div>
 <div class="stack"><div class="panel"><div class="line"><h2>复查意见</h2>${button('记录','review','plus')}</div>${p.reviews.slice().reverse().map(n=>`<p class="copy">${esc(n.note)}</p><small>${dt(n.time)}</small>`).join('')||'<p>写下修改理由、反例和需要补做的实验。</p>'}</div>
 <div class="panel"><h2>项目动态</h2>${p.events.slice(-12).reverse().map(i=>`<div class="line entry">${esc(i.event)}<small>${dt(i.time)}</small></div>`).join('')||'<p>暂无新增记录。</p>'}</div></div></div>`;
}
function exportDialog(){
 openDialog('导出项目',`<p>${p.checks.length} 项复查提醒。${p.demo?'当前为演示项目。':''}下载仅保存至本机。</p><div class="stack">
 <a class="btn" target="_blank" rel="noopener" href="${ep()}/reader">${icon('source')}打开图文复查稿 · 可打印为 PDF</a>
 <a class="btn primary" download href="${ep()}/zip">${icon('export')}完整复查包 · ZIP</a>
 ${button('另存到本机 exports 文件夹','archive','folder')}<div id="archivePath" hidden class="note"></div>
 <small>含中英稿件、图文复查稿、图表、原始 CSV、BibTeX、术语表、复查意见、项目 JSON 与关联文献报告。含历史稿、实验备注和原始数据，请检查后再分享。</small>
 ${['both','zh','en'].map((k,i)=>`<a class="btn" download href="${ep()}/${k}">${icon('write')}${['双语对照','中文','English'][i]} · Markdown</a>`).join('')}</div>`);
}

function settings(){
 openDialog('模型与设置',`<div class="stack"><p>项目保存在本机 SQLite。选定模型后，只有你确认请求才会发送相应内容。云端模型可能收费。</p>
 <label>项目辅助模型<select id="modelChoice">${opt('','仅使用本地规则',modelId)}${config.models.filter(m=>m.ready).map(m=>opt(m.id,m.name+' · '+m.model,modelId)).join('')}</select></label>
 <p>文献研究可以分别指定规划、综合和评审模型。${config.models.length?'':'尚未配置模型。'}</p>
 ${config.models.map(m=>`<div class="line">${esc(m.name)} · ${esc(m.model)} ${tag(m.ready?'可用':'缺少密钥')}</div>`).join('')}
 <details open><summary>接入本地或兼容模型</summary><p>参考项目中的 models.example.json，将模型列表写入 local-models.json，使用启动器重新启动。也可以直接设置 ATLAS_MODELS 环境变量。只写密钥环境变量名，不要粘贴密钥。</p></details>
 <div class="line"><a href="${lit()}">文献研究 ${icon('link')}</a><a href="/lab?project=${p.id}">合成实验室 ${icon('link')}</a></div>${button('完成','close','','primary')}</div>`);
 $('#modelChoice').onchange=e=>{modelId=e.target.value};
}
async function ai(task){
 const m=model();
 if(!m){settings();return}
 const scope=task==='idea'?'研究问题和前 6 条文献笔记':task==='draft'?'当前章节、术语、问题、假设、前 8 条来源的摘录和最近 4 个实验的结果摘要':'当前章节的中英文文本与术语表';
 openDialog('确认模型请求',`<p>将把${scope}发给 ${esc(m.provider)} 的 ${esc(m.model)}。仅请求一次，可能产生费用。返回内容经你确认才会写入。</p><div class="actions end">${button('取消','close')}${button('发送一次','sendAI','ai','primary',task)}</div>`);
}
async function performAI(task){
 const m=model();
 const dlg=$('#modal');
 const target=$('[data-act=sendAI]'); target.textContent='请求中…';
 let data;
 try{data=await api(ep()+'/suggest',{task,profile:m.id,model:m.model,rev:p.rev,section})}
 finally{target.textContent='发送一次'}
 if(!dlg.open)return;
 if(task==='idea')ideaDialog(data);
 else await suggestion(data,('模型 '+m.model+' · '+data.reason).slice(0,250));
}
async function dispatch(act,id){
 if(!['close','menu','save','autoSave','example','applyRule','sendAI'].includes(act))await saveText();
 switch(act){
 case 'go':return go(id);
 case 'menu':return rail(true);
 case 'close':return $('#modal').close();
 case 'new':return projectDialog(true);
 case 'meta':return projectDialog(false);
 case 'projects':
    projects=await api('/api/projects');
    return openDialog('切换项目',`<div class="stack">${projects.map(x=>`<a class="pick" href="/?project=${x.id}">${icon('folder')}<span>${esc(x.title)}</span>${x.demo?tag('演示','gold'):''}${x.id===p.id?icon('tick'):''}</a>`).join('')}${button('新建项目','new','plus','primary')}</div>`);
 case 'settings':return settings();
 case 'export':return exportDialog();
 case 'archive':{
   const {path}=await api(ep()+'/archive',{rev:p.rev});
   if($('#archivePath')){$('#archivePath').textContent='已保存至 '+path;$('#archivePath').hidden=false}
   return;
 }
 case 'aiIdea':return ai('idea');
 case 'sendAI':return performAI(id);
 case 'ai':return ai(id);
 case 'idea':return ideaDialog(elBy(p.ideas,id));
 case 'activate':await change('activate',{id});return render();
 case 'source':return sourceDialog();
 case 'runs':return runs('');
 case 'measure':return measureDialog();
 case 'example':
    $('#raw').value=templates[$('.chosen[data-mode]').dataset.mode];$('[name=synthetic]').checked=true;
    if($('[name=mapping]'))$('[name=mapping]').value='分类,标准答案,原始,改进';
    if(!$('[name=name]').value)$('[name=name]').value=({csv:'分组统计示例',sweep:'分类阈值搜索',paired:'配对评测示例'})[$('.chosen[data-mode]').dataset.mode];
    if($('[name=metric]')&&!$('[name=metric]').value)$('[name=metric]').value='准确率 (%)';
    return;
 case 'plot':return go('figure',id);
 case 'exp':return go('experiment',id);
 case 'fig':return go('figure',id);
 case 'newFig':currentFig='';experimentId=p.experiments.at(-1)?.id||'';return go('figure');
 case 'svg':case 'png':return exportChart(act);
 case 'results':return insertResult(elBy(p.experiments,id));
 case 'cite':return cite(id);
 case 'issue':return go(...id.split(','));
 case 'review':return form('保存复查意见',area('note','指出问题、修改理由或后续实验','',6,4000),'记录意见',d=>change('review',d));
 default:return editAction(act,id);
 }
}
document.addEventListener('click',ev=>{
 const b=ev.target.closest('[data-act]');
 if(!b)return;
 ev.preventDefault();
 lock(()=>dispatch(b.dataset.act,b.dataset.arg),b);
});
$('#shade').onclick=()=>rail(false);
window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue=''}});
document.addEventListener('keydown',e=>{
 if(e.key==='Escape')rail(false);
 if((e.ctrlKey||e.metaKey)&&e.key==='s'&&$('#zh')&&!$('#modal').open){
   e.preventDefault();lock(()=>editAction('save'));
 }
});
async function init(){
 [projects,config]=await Promise.all([api('/api/projects'),api('/api/config')]);
 const id=url.searchParams.get('project')||projects[0].id;
 if(!elBy(projects,id))throw Error('未找到项目，请从左上角返回首页。');
 p=await api('/api/projects/'+id);
 go(url.hash.slice(1));
 const attach=url.searchParams.get('attach');
 if(attach&&page==='source')await runs(attach);
}
init().catch(failed);
