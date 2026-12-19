'use strict';
const methods={train:'文本分类训练',csv:'分组统计',paired:'配对评测',sweep:'自动阈值搜索',script:'Python 批量实验'};
const draftScope='本节中英稿、术语、问题、目标刊会、假设、前 8 条文献摘录及矩阵、最近 4 个实验摘要和 6 幅图的标题和图注';
const survey=()=>p.route==='survey';
const active=()=>elBy(p.ideas,p.active);
function projectDialog(create){
 const v=create?{}:p;
 form(create?'开始一项研究':'项目设置',
 area('question','你想研究什么？',v.question,3,600,'输入一个方向或一个问题，例如，检索增强在什么条件下会降低回答质量？')+
 (create?`<label>研究类型<select name="route"><option value="study">实证研究 · 设计实验、分析数据、撰写论文</option><option value="survey">文献综述 · 筛选文献、对比研究、综合主题</option></select></label>`:'')+
 input('title','项目名称',v.title,90,'留空时取研究问题的前 48 字',false)+
 `<div class="pair">${input('venue','目标期刊或会议',v.venue,100,'可选',false)}<label>截止日期<input type="date" name="deadline" value="${esc(v.deadline)}"></label></div>`,
 create?'创建研究计划':'保存',async d=>{
   if(!create)return change('meta',d);
   p=await api('/api/projects',d);projects.unshift({id:p.id,title:p.title});section='P1';page='home';experimentId=currentFig='';window.scrollTo(0,0);
 });
}
function stages(){
 const pending=s=>/TODO|待补|待核实|待填写|待验证/i.test(s.zh+s.en);
 const written=p.sections.filter(s=>(s.zh||s.en)&&!pending(s)).length, paired=p.sections.filter(s=>s.zh&&s.en&&!pending(s)).length;
 const last=p.experiments.at(-1),plan=p.protocols.at(-1);
 const sources=['source','文献调研',p.sources.some(s=>s.quote),'检索论文，筛选与问题相关的原始研究，记录关键发现。'];
 const writing=['write','论文写作',written===7,`已有 ${written} / 7 节。可以先生成结构，或从 Markdown 导入现有稿件。`];
 const start=survey()?[sources,['matrix','研究比较',p.sources.some(s=>s.finding&&s.quote),'为纳入的论文记录问题、方法与局限，形成对照矩阵。']]:
 [['idea','选题假设',!!active()?.plan,'用对照设计向导明确要比较什么，或请模型提出可检验的预测。'],sources,
  ['design','实验设计',!!plan||!!last,'保存对照条件、评估指标和停止标准，或直接导入已有结果。'],
  ['experiment','运行分析',!!last&&(!plan||p.experiments.some(e=>e.protocol===plan.id)),plan?'执行 '+plan.id+' · '+plan.name:'训练文本分类器、批量运行脚本，或导入实际观测数据。'],
  ['figure','图表制作',!!last&&p.figures.some(f=>f.exp===last.id),'选择最近的实验，调整图形和图注，导出 SVG 或高清 PNG。']];
 return [...start,writing,['polish','双语精修',paired===7&&!p.checks.some(i=>i.page==='polish'),`${paired} / 7 节中英齐备。可批量翻译，逐项核对术语和数字。`],
 ['review','审稿交付',!p.checks.length,'处理修改意见和投稿前提醒，导出 Word、打印稿或项目资料。']];
}
function overview(){
 const steps=stages(),done=steps.filter(x=>x[2]).length,next=steps.find(x=>!x[2]);
 const f=p.figures.at(-1), e=f&&elBy(p.experiments,f.exp);
 const total=p.sections.reduce((n,s)=>n+s.zh.replace(/\s/g,'').length,0);
 const stage=next?.[0]||'review';
 const prompt={idea:'构思 Idea',source:'开始调研',matrix:'整理文献',design:'制定方案',experiment:'开始实验',figure:'制作图表',write:'继续写作',polish:'精修稿件',review:'查看交付'}[stage];
 const meta=[survey()?'文献综述':'实证研究',p.venue,p.deadline&&p.deadline+' 截止'].filter(Boolean);
 $('#body').innerHTML=`<section class="panel process">
 <div class="line"><div class="row"><h2>研究计划</h2>${meta.map(x=>tag(x)).join('')}</div><small>已完成 ${done} / ${steps.length} 个阶段</small></div>
 <div class="track">${steps.map(([k,title,complete],i)=>`<button class="milestone ${complete?'complete':stage===k?'now':''}" data-act="stage" data-arg="${k}"><span>${complete?icon('tick'):String(i+1).padStart(2,'0')}</span>${title}</button>`).join('')}</div>
 <div class="line focus"><div><h3>${next?'下一步 · '+next[1]:'稿件已通过本地规则检查'}</h3><p>${esc(next?.[3]||'请人工确认结论与投稿要求。')}</p></div>${button(prompt,'stage','arrow','primary',stage)}</div>
 </section><div class="grid cockpit"><div class="stack">
 ${f?`<div class="panel graph"><div class="line"><h2>${esc(f.title)}</h2>${button('编辑图表','fig','figure','plain',f.id)}</div>
 <div class="row meta">${tag(f.id)} ${esc(f.exp)} · ${esc(e.metric)} ${e.synthetic?tag('合成数据','gold'):''}</div>
 <img class="chart" src="${ep()}/${f.id}.svg" alt="${esc(f.title)}">
 <div class="chartFoot">${icon('layers')}<span>${esc(f.caption||e.name)}${f.errors?' · 误差线为 ±1 SD':''}</span></div></div>`:
 `<div class="panel stack"><h2>选择起点</h2>${shortcuts()}</div>`}
 ${p.experiments.length?`<div class="panel"><div class="line"><h2>近期实验</h2>${button('新建实验','measure','plus','plain')}</div>${expTable(p.experiments.slice(-4).reverse())}</div>`:''}
 ${active()?`<div class="panel"><div class="line"><h2>当前假设</h2>${button('比较 Idea','go','arrow','plain','idea')}</div><p>${esc(active().hypothesis)}</p></div>`:''}
 </div><div class="stack"><div class="panel"><div class="line"><h2>论文进度</h2>${button('全文起草','draftAll','write','plain')}</div>
 <p>中文 ${total.toLocaleString()} 字符　·　英文 ${p.sections.reduce((n,s)=>n+(s.en.match(/\S+/g)||[]).length,0).toLocaleString()} 词</p>
 ${p.sections.map(s=>`<button class="chapterRow" data-act="openChapter" data-arg="${s.id}">${esc(s.title)}<span>${/TODO|待补|待核实|待填写|待验证/i.test(s.zh+s.en)?tag('待补','gold'):s.zh&&s.en?tag('中 / EN','green'):s.zh?tag('中文'):s.en?tag('EN'):'待撰写'}</span>${icon('next')}</button>`).join('')}</div>
 ${taskPanel()}<div class="panel"><h2>项目资料</h2><div class="resourceList">${[['idea',p.ideas],['source',p.sources],['experiment',p.experiments],['figure',p.figures]].map(([k,v])=>button(pages[k]+'　'+v.length,'go',k,'tinted',k)).join('')}</div></div></div></div>`;
}
function shortcuts(){
 const items=survey()?[['source','检索论文','从研究问题开始筛选材料','go','source'],['layers','手动摘录','录入已有文献并整理研究矩阵','source','']]:
 [['idea','从一个 Idea 出发','定义变量和对照，生成可以修改的假设','guided',''],['experiment','开始做实验','运行训练、接入 Python 或分析已有数据','go','experiment']];
 items.push(['write','接着写已有论文','导入 Markdown 正文，开始写作或翻译','import','']);
 return items.map(([ic,t,d,act,arg])=>`<button class="quick" data-act="${act}" data-arg="${arg}"><span class="tile ${ic}">${icon(ic)}</span><span>${t}<small>${d}</small></span>${icon('next')}</button>`).join('');
}
function taskPanel(){
 return `<div class="panel"><div class="line"><h2>待办与返修</h2>${button('添加','task','plus','plain')}</div>${p.tasks.length?p.tasks.slice().sort((a,b)=>Number(a.done)-Number(b.done)).map(t=>`<div class="todo"><button aria-label="切换 ${t.id} 完成状态" class="square" data-act="toggle" data-arg="${t.id}">${t.done?icon('tick'):'○'}</button><button class="plain" data-act="go" data-arg="${t.target}">${t.done?'<s>'+esc(t.text)+'</s>':esc(t.text)}<small>${pages[t.target]}</small></button></div>`).join(''):'<p>添加补充实验、改稿或投稿任务，并关联到相应阶段。</p>'}</div>`;
}
function taskDialog(text='',target=''){
 form('添加研究任务',area('text','具体事项',text.slice(0,900),4,900,'比如，在新数据集上重复主实验')+
 `<label>关联环节<select name="target">${Object.keys(pages).filter(k=>!['home','agent'].includes(k)).map(k=>opt(k,pages[k],target||(page==='home'?'idea':page))).join('')}</select></label>`,'添加任务',d=>change('task',d));
}
function guided(){
 openDialog('对照设计向导',`<form class="stack" id="guide"><div class="note">${esc(p.question)}</div>
 <div class="pair">${input('base','基线条件','',55,'无检索')+input('compare','比较条件','',55,'加入检索')}</div>
 <div class="pair">${input('metric','主指标','',45,'准确率 (%)')}<label>预测方向<select name="direction"><option>高于</option><option>低于</option></select></label></div>
 ${input('controls','保持一致的条件','',200,'模型版本、测试集、解码参数')}
 <button class="primary">生成可编辑的 Idea</button></form>`);
 $('#guide').onsubmit=ev=>{
   ev.preventDefault();const {base,compare,metric,direction,controls}=Object.fromEntries(new FormData(ev.target));
   if(base.trim()===compare.trim())return toast('请填入两个不同的条件。',true);
   ideaDialog({title:compare+' vs '+base,hypothesis:`在相同的${controls}下，${compare}的${metric}${direction}${base}。`,
   alternative:'差异可能来自样本选择或运行波动。',plan:`固定${controls}，比较「${base}」与「${compare}」。逐次记录${metric}，若比较条件的均值未${direction}基线，则本次观察不支持上述方向。`,metric});
 };
}
function protocolDialog(prev={}){
 const idea=active();
 form('制定实验方案',`${idea?`<div class="note">${tag(idea.id)} ${esc(idea.hypothesis)}</div>`:''}
 <div class="pair">${input('name','实验名称',prev.name||idea?.title?.slice(0,100),100,'主实验')}
 <label>运行方式<select name="mode" id="modePlan">${Object.entries(methods).map(([k,t])=>opt(k,t,prev.mode||'csv')).join('')}</select></label></div>
 ${area('method','变量、控制与实验步骤',prev.method||idea?.plan,3)}
 ${input('data','数据或样本来源',prev.data,500,'数据集、版本、划分与排除标准')}
 <div class="pair">${area('conditions','实验条件 · 每行一个',prev.conditions?.join('\n')||'基线\n候选',3,1200)}
 <div class="stack">${input('metric','主指标',prev.metric||idea?.metric,45,'准确率 (%)')}<label id="repeatField">每组重复次数<input type="number" name="repeats" value="${prev.repeats||3}" min="1" max="20"></label></div></div>
 <small id="methodHelp"></small>${area('criterion','停止条件与判定标准',prev.criterion,2,500,'何时停止？哪些结果会让你放弃这一假设？')}`,'保存方案',async d=>{
   await change('protocol',{...d,repeats:d.mode==='script'?Number(d.repeats):1});page='design';window.scrollTo(0,0);
 },true);
 const sel=$('#modePlan'), metric=$('[name=metric]'), before=metric.value;
 sel.onchange=()=>{
   metric.readOnly=!['csv','script'].includes(sel.value);
   metric.value=metric.readOnly?'准确率 (%)':before;
   $('#repeatField').hidden=sel.value!=='script';
   $('#methodHelp').textContent=sel.value==='script'?'条件和重复次数将传入本机脚本。试用自带示例请将两行条件改为 mean 和 median，指标为绝对误差。':'实验条件用于记录预期设计。分析按照实际输入的数据与运行配置执行。';
 };sel.onchange();
}
function designs(){
 const plans=p.protocols.slice().reverse();
 $('#body').innerHTML=`<div class="stack">${plans.map(a=>{
   const records=p.experiments.filter(e=>e.protocol===a.id);
   return `<div class="panel"><div class="line"><h2>${tag(a.id)} ${esc(a.name)}</h2>${tag(methods[a.mode],'green')}</div>
   <dl>${[['原假设',a.idea.hypothesis],['步骤',a.method],['样本',a.data],['条件',a.conditions.join(' · ')+(a.mode==='script'?' × '+a.repeats:'')],['主指标',a.metric],['判定标准',a.criterion]].map(([k,v])=>v?`<dt>${k}</dt><dd>${esc(v)}</dd>`:'').join('')}</dl>
   <div class="line"><div class="actions">${records.map(e=>button(e.id+' 结果','exp','figure','tinted',e.id)).join('')||tag('待执行','gold')}</div><div class="actions">${button('派生方案','protocol','plus','',a.id)}${button(a.mode==='script'?'运行脚本说明':'运行方案','measure','arrow','primary',a.id)}</div></div></div>`;
 }).join('')||`<div class="panel">${empty('design','先定怎么做，再开始实验',active()?.hypothesis||'只有想法时也能保存方案。选定数据、变量、评价指标和停止条件。',button('制定方案','protocol','plus','primary')+button('已有结果，直接分析','measure','experiment'))}</div>${experimentStart()}`}</div>`;
}
function scriptHelp(a){
 const example=a.conditions.join(',')==='mean,median';
 const command=`python run_study.py ${p.id} ${a.id} ${example?'examples/trial_example.py --synthetic':'your_trial.py'}${location.port==='8765'?'':' --port '+location.port}${survey()?'':' --write'}`;
 openDialog('在本机执行 · '+a.id,`<div class="stack"><p>在项目根目录运行，保持服务打开。${example?'命令使用内置合成示例。':'请将 your_trial.py 替换为自己信任的脚本。'}每次以标准输入传入 JSON，标准输出只打印一行数值结果。</p>
 <code>${esc(JSON.stringify({condition:a.conditions[0],seed:0}))} → {"score": 0.83}</code>
 <div class="note">${a.conditions.length} 个条件 × ${a.repeats} 次，每次默认 300 秒。成功后自动保存实验和图表${survey()?'':'，并在结果节追加中英文段落（去掉 --write 即可跳过）'}。运行期间请勿修改项目。</div>
 ${area('command','终端命令',command,3)}<small>脚本具有当前用户权限。网页不会执行上传的代码。</small>${button('完成后刷新结果','refreshResults','arrow','primary')}</div>`);
}

function experimentStart(){
 return `<div class="panel strip"><div class="line"><h2>选择实验方式</h2>${button('查看方案','go','design','plain','design')}</div><div class="launches">${Object.keys(methods).map((k,i)=>`<button class="launch" data-act="${k==='script'?'scriptPlan':'measure'}" data-arg="${k}"><strong>${methods[k]}</strong><small>${['原始文本 → 模型','观测 → 均值与 SD','预测 → 变化计数','开发集 → 留出集','参数 × 随机种子'][i]}</small></button>`).join('')}</div></div>`;
}
function measureDialog(id=''){
 const plan=elBy(p.protocols,id), a=plan?plan.idea:active();
 if(plan?.mode==='script')return scriptHelp(plan);
 const modes=plan?[plan.mode]:['csv','train','paired','sweep'];
 form(plan?'运行方案 · '+plan.id:'新建实验',`<div class="tabs">${modes.map(k=>`<button type="button" data-mode="${k}">${methods[k]}</button>`).join('')}</div>
 ${plan||a?.id?`<div class="note">${esc(plan?.method||a.title)}${plan?' · '+esc(plan.criterion):' · 保存当前假设快照'}</div>`:''}
 <div class="pair">${input('name','实验名称',plan?.name,100,'主实验 · 三种条件')}<div id="measureopts"></div></div>
 ${area('note','实验配置与数据出处',(plan?.data||a?.plan||'').slice(0,1500),2,1500,'数据划分、样本、模型、种子等',false)}
 <div id="pairs" hidden></div><div><div class="line"><h3>输入数据</h3>${button('填入合成示例','example','','plain')}</div><small id="format"></small></div>
 <input id="upload" aria-label="导入 CSV" type="file" accept=".csv,text/csv"><textarea id="raw" name="csv" rows="5" maxlength="1500000" required aria-label="CSV 数据"></textarea>
 <label class="check"><input type="checkbox" name="synthetic" ${p.demo?'checked disabled':''}>合成数据，仅用于演示</label>
 <div class="pair note"><label class="check"><input type="checkbox" name="plot" checked>自动生成图表</label>
 ${survey()?'':`<label class="check"><input type="checkbox" name="write" checked>在结果节追加双语段落</label>`}</div>`,'运行并保存',async d=>{
  await change('measure',{...d,mode:$('.chosen[data-mode]').dataset.mode,protocol:plan?.id,plot:!!d.plot,write:!!d.write,synthetic:!!d.synthetic,budget:Number(d.budget),tasks:d.mapping?.trim().split(/\r?\n/).map(l=>l.split(/[,，]/))});
  page='experiment';window.scrollTo(0,0);experimentId=p.experiments.at(-1).id;currentFig=d.plot?p.figures.at(-1).id:'';toast(p.events.at(-1).event);
 },true);
 const set=mode=>{
   const paired=mode==='paired',train=mode==='train';
   $('#pairs').hidden=!paired;
   $('#pairs').innerHTML=paired?area('mapping','逐行填写「任务名,真值列,基线预测列,对照预测列」','',2,3000,'分类,标准答案,原始,改进'):'';
   if(Object.values(templates).includes($('#raw').value)){
     $('#raw').value='';if(!p.demo)$('[name=synthetic]').checked=false;
     if(Object.values(methods).includes($('[name=name]').value))$('[name=name]').value='';
   }
   for(const b of document.querySelectorAll('[data-mode]'))b.classList.toggle('chosen',b.dataset.mode===mode);
   $('#measureopts').innerHTML=paired?'<p>配对准确率 (%)</p>':mode==='csv'?(plan?`<p>${esc(plan.metric)}</p>`:input('metric','纵轴指标',a?.metric||'',45,'例如 F1 (%)')):`<label>搜索预算<select name="budget">${(train?[3,6,9]:[5,9,19,39]).map(n=>opt(n,n+(train?' 个模型 + 多数类基线':' 个候选阈值'),train?6:9)).join('')}</select></label>`;
   $('#format').textContent={paired:'每行一个样本，按列名匹配。去除首尾空白后按文本判等。',train:'id,split,text,label · 按 train/dev/test 划分。仅从 train 学习字符 1–3 元频率，调整多项式朴素贝叶斯平滑参数。按开发集准确率选优，最后评估留出集。',sweep:'id,split,score,label · 分数 0–1，标签 0 或 1。开发集 dev 选择阈值，留出集 test 比较基线 0.5 和胜者。',csv:'首列为横轴，其余为数值系列。也支持 x,series,value 长表。相同条件按均值汇总，UTF-8，最大 1.5 MB。'}[mode];
   $('#raw').placeholder=templates[mode]||'id,split,text,label';
 };
 for(const b of document.querySelectorAll('[data-mode]'))b.onclick=()=>set(b.dataset.mode);
 set(modes.includes(id)?id:modes[0]);
 $('#upload').onchange=async ev=>{
   try{
    const file=ev.target.files[0];if(!file)return;
    if(file.size>1500000)throw Error();
    $('#raw').value=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());
    if(!p.demo)$('[name=synthetic]').checked=false;
    if(!$('[name=name]').value)$('[name=name]').value=file.name.replace(/\.csv$/i,'').slice(0,100);
   }catch{toast('读取失败，请用 UTF-8 CSV，最大 1.5 MB。',true)}
 };
}
async function fillExample(){
 const mode=$('.chosen[data-mode]').dataset.mode;
 if(mode==='train')templates.train=(await api(ep()+'/sample')).csv;
 $('#raw').value=templates[mode];$('[name=synthetic]').checked=true;
 if($('[name=mapping]'))$('[name=mapping]').value='分类,标准答案,原始,改进';
 if(!$('[name=name]').value)$('[name=name]').value=methods[mode];
 if($('[name=metric]')&&!$('[name=metric]').value)$('[name=metric]').value='准确率 (%)';
}
function trainingTable(e){
 const t=e.holdout;
 return `<h3>开发集选优 · 字符长度 / 平滑系数 α</h3>
 ${table(['配置','准确率 (%)','决策'],e.trials.map(row=>[row.config,fmt(row.accuracy),row.decision]))}
 <p>训练 ${t.train_n} 条 · 开发 ${t.dev_n} 条 · 留出 ${t.test_n} 条。majority 始终预测「${esc(t.majority)}」，得分相同保留先前配置。仅使用训练集词表，忽略未见字符片段。</p>
 <details><summary>留出集预测 · ${esc(t.winner)}</summary>${table(['ID','真值','预测'],e.predictions.slice(0,200).map(r=>[r.id,r.actual,r.predicted]))}<small>最多预览 200 行，完整结果见项目 JSON。</small></details>`;
}
function runOutputs(e){
 const f=p.figures.filter(x=>x.exp===e.id).at(-1);
 const plan=elBy(p.protocols,e.protocol);
 return `<div class="line outputs"><div class="actions">${plan?button(plan.id+' 方案','go','design','plain','design'):''}${f?button(f.id+' 编辑图表','fig','figure','plain',f.id):''}</div>
 ${button('派生实验','protocol','plus','',plan?.id)}</div>
 ${f?`<img class="chart resultChart" alt="${esc(f.title)}" src="${ep()}/${f.id}.svg">`:''}`;
}
function searchPanel(){
 return `<div class="panel strip"><h2>检索文献</h2><p>检索词发送至 Crossref、arXiv 和已配置的 OpenAlex。选中后可直接加入本项目，全程不调用模型。</p>
 <div class="lookup"><input id="keywords" aria-label="检索词" maxlength="600" value="${esc(p.question)}">${button('联网检索','search','search','primary')}</div><div id="hits"></div></div>`;
}
async function findLiterature(){
 const box=$('#hits'),query=$('#keywords').value.trim();
 if(query.length<4)throw Error('请输入至少四个字符的检索词。');
 const run=await api('/api/runs',{question:query,mode:'live',gate:true});
 box.dataset.run=run.id;
 const show=async()=>{
   if(!box.isConnected||box.dataset.run!==run.id)return;
   try{
     const r=await api('/api/runs/'+run.id);
     if(!box.isConnected||box.dataset.run!==run.id)return;
     const url=lit()+'&run='+r.id;
     if(r.status==='running'){
       box.innerHTML=`<p>正在检索… 可切换页面，之后从<a href="${url}">高级检索记录</a>继续。</p>`;
       setTimeout(show,900);
     }else if(r.status==='paused'){
       box.innerHTML=`<div class="meta">${r.sources.length} 篇候选 · ${esc(r.warnings.join(' · '))}</div><div class="scroll">${r.sources.map(s=>`<div class="hit"><label class="check"><input type="checkbox" name="hit" value="${s.id}"><b>${esc(s.title)}</b></label><small>${esc(s.year)} · ${esc(s.origin)} · ${esc(s.authors)}</small><details><summary>${s.abstract?'查看摘要':'仅题录'}</summary><p>${esc(s.abstract)}</p></details></div>`).join('')}</div>
       <div class="actions end"><a href="${url}">完整检索记录</a>${button('导入所选文献','importHits','plus','primary',r.id)}</div>`;
     }else box.innerHTML=`<p>${esc(r.events.at(-1)?.message)} <a href="${url}">查看记录</a></p>`;
   }catch(e){box.textContent=e.message}
 };
 await show();
}
async function importHits(id){
 const selected=[...document.querySelectorAll('[name=hit]:checked')].map(x=>x.value);
 if(!selected.length)throw Error('请先选择文献。');
 let r=await api('/api/runs/'+id+'/continue',{selected});
 for(let i=0;i<30&&r.status==='running';i++){
   await new Promise(ok=>setTimeout(ok,160));r=await api('/api/runs/'+id);
 }
 if(r.status!=='complete')throw Error('请在高级检索中查看进度，完成后可从历史导入。');
 await change('attach',{id});render();toast(p.events.at(-1).event);
}
function matrix(){
 if(!p.sources.length)return '';
 return `<div class="panel strip"><div class="line"><h2>研究比较矩阵</h2>${button('写入'+(survey()?'研究比较':'相关工作'),'synthesis','write','tinted')}</div>
 <div class="scroll"><table class="matrix"><thead><tr><th>文献</th><th>主题</th><th>方法</th><th>发现</th><th>局限</th><th></th></tr></thead>
 <tbody>${p.sources.map(s=>`<tr><td>${tag(s.id)} ${esc(s.title)}</td>${['theme','method','finding','limit'].map(k=>`<td>${esc(s[k]||'—')}</td>`).join('')}<td>${button('整理','annotate','write','plain',s.id)}</td></tr>`).join('')}</tbody></table></div></div>`;
}
function annotate(id){
 const s=elBy(p.sources,id);
 form('整理文献 · '+s.id,`<h3>${esc(s.title)}</h3>${s.quote?`<blockquote>${esc(s.quote)}</blockquote>`:area('manual','手动补录原文（只有题录时可填）','',3,3000,'请核对文献，保留原文措辞',false)+input('locator','页码或位置','',150,'第 3 页，表 1',false)}`+
 ['theme','method','finding','limit'].map((k,i)=>area(k,['主题','研究对象与方法','主要发现','局限与研究缺口'][i],s[k],2,1500,'',false)).join(''),'保存到矩阵',d=>change('annotation',{...d,id}),true);
}
function comparison(){
 const groups=new Map();
 for(const s of p.sources){
   const key=s.theme||'';
   if(!groups.has(key))groups.set(key,[]);
   groups.get(key).push([s.method,s.finding||s.note||s.title,s.limit].filter(Boolean).join('。')+` [${s.id}]`);
 }
 return [...groups].map(([k,v])=>[k,...v].filter(Boolean).join('\n')).join('\n\n');
}

function skeleton(){
 const a=active(), intro=[p.question,a?.hypothesis?'研究假设（需检验） · '+a.hypothesis:''].filter(Boolean).join('\n');
 const written=p.experiments.map(e=>{
   const f=p.figures.filter(x=>x.exp===e.id).at(-1);
   const ref=f?' ['+f.id+']':'';
   return [e.zh+ref,e.en+ref];
 });
 const methodsText=p.experiments.map(e=>{
   const plan=elBy(p.protocols,e.protocol);
   return [plan?.method||e.idea.plan,plan?.data,plan?.data===e.note?'':e.note,`${e.name} · ${e.rows} 行 [${e.id}]`].filter(Boolean).join('\n');
 }).join('\n\n');
 const findings=p.sources.filter(s=>s.finding).map(s=>(s.theme?s.theme+' · ':'')+s.finding+' ['+s.id+']').join('\n');
 const gaps=p.sources.filter(s=>s.limit).map(s=>s.limit+' ['+s.id+']').join('\n');
 const zh=survey()?[p.question+'\n[待补] 综述范围与综合结论',p.question+'\n[待补] 选题动机','[待补] 数据库、检索时间、检索式、纳入与排除条件',comparison()||'[待补] 整理文献比较矩阵',findings||'[待补] 综合主题与分歧','[待补] 解释研究之间的差异',gaps||'[待补] 覆盖范围与研究缺口']:
 [intro+'\n[待补] 主要结果与适用范围',intro+'\n[待补] 研究动机与贡献',comparison()||'[待补] 相关工作与研究缺口',
 methodsText||[a?.plan,'[待补] 执行细节与评估协议'].filter(Boolean).join('\n'),written.map(x=>x[0]).join('\n\n')||'[待补] 完成实验',
 [a?.alternative,'[待补] 对照预测和观察，解释差异'].filter(Boolean).join('\n'),gaps||'[待补] 局限与后续研究'];
 return p.sections.filter(s=>!s.zh&&!s.en).map(s=>({id:s.id,zh:zh[p.sections.indexOf(s)],en:s.id==='P5'&&!survey()?written.map(x=>x[1]).join('\n\n'):''}));
}
function batchDialog(entries,reason){
 if(!entries.length)throw Error('没有待更新的章节。');
 const limited=entries.filter(e=>e.zh.length>30000||e.en.length>30000);
 if(limited.length)throw Error('下列章节超过 3 万字，请分节整理 '+limited.map(x=>x.id).join('、'));
 form(reason,`<small>只保存勾选的章节。点击标题可编辑建议稿或查看原稿。采纳后可分节恢复。</small>${entries.map(e=>{
   const s=elBy(p.sections,e.id);
   return `<div class="patch"><label class="check"><input name="use${e.id}" type="checkbox" ${(s.zh||s.en)&&reason==='导入 Markdown'?'':'checked'}>${esc(s.title)}　${s.zh||s.en?tag('已有原稿','gold'):tag('空白','green')}</label>
   <details><summary>${esc((e.zh||e.en).slice(0,64))}…</summary>${s.zh||s.en?`<p class="copy">${esc(s.zh)}\n${esc(s.en)}</p>`:''}
   <div class="pair">${area('zh'+s.id,'中文',e.zh,6,30000,'',false)}${area('en'+s.id,'English',e.en,6,30000,'',false)}</div></details></div>`;
 }).join('')}`,'采纳所选章节',async d=>{
   const rows=entries.filter(e=>d['use'+e.id]).map(e=>({id:e.id,zh:d['zh'+e.id],en:d['en'+e.id]}));
   await change('batch',{entries:rows,reason});section=rows[0].id;page=reason.includes('精修')||reason.includes('翻译')?'polish':'write';window.scrollTo(0,0);
 },true);
}
function draftAll(polish=false){
 const count=p.sections.filter(s=>!s.zh&&!s.en).length;
 openDialog(polish?'全文精修':'全文起草',`<div class="stack">
 ${polish?`<p>逐节检查已有文本。仅翻译缺失的一侧，保留已写好的译文。模型精修会给出两侧的修改建议。</p>
 ${button('本地规则精简全文','localPolish','polish','tinted')}`:
 `<p>${count} 个空白章节。根据当前假设、文献矩阵、已执行的实验和图表起草，保留已写内容。缺少的信息会标出待补。</p>${button('从项目材料组装全文','localDraft','layers','primary')}`}
 ${model()?`<h3>${esc(model().name)} · ${esc(model().model)}</h3><small>${polish?'每次发送该节中英稿和术语表。':'每次发送'+draftScope+'。'}按章节逐次请求，最多 7 次，可能计费。返回后先预览，关闭窗口可停止后续请求。</small>
 ${polish?button('翻译缺失的段落','batchAI','ai','','translate')+button('逐节精修全文','batchAI','ai','','polish'):button('用模型起草空白章节','batchAI','ai','','draft')}`:button('配置模型','settings','sliders')}
 <div id="batchProgress" role="status"></div></div>`);
}
async function batchAI(mode){
 const entries=[], m=model(),box=$('#batchProgress');
 const selected=p.sections.filter(s=>mode==='draft'?!(s.zh||s.en):mode==='translate'?!!s.zh!==!!s.en:s.zh||s.en);
 if(!selected.length)throw Error('没有符合条件的章节。');
 let failure=false;
 for(const s of selected){
   if(!$('#modal').open||!box.isConnected)return;
   box.textContent=`处理 ${s.title} · ${entries.length+1} / ${selected.length} · 按 Esc 可停止后续请求`;
   try{
     const data=await api(ep()+'/suggest',{task:mode==='translate'?(s.zh?'en':'zh'):mode,section:s.id,profile:m.id,model:m.model,rev:p.rev});
     entries.push({...data,id:s.id});
   }catch(err){if(!entries.length)throw err;failure=true;break}
 }
 if(!$('#modal').open||!box.isConnected)return;
 batchDialog(entries,(failure?'请求中断，已完成部分 · ':'')+({draft:'AI 全文起草',polish:'AI 全文精修',translate:'补齐翻译'})[mode]);
}
function importManuscript(){
 openDialog('导入 Markdown',`<form class="stack" id="importPaper"><p>使用 ## 二级标题分章。可识别当前项目的中英文节名，导入前可选择保留或替换。</p>
 <label>稿件语言<select name="lang"><option value="zh">中文</option><option value="en">English</option></select></label>
 <input aria-label="选择 Markdown" type="file" id="mdfile" accept=".md,.txt">
 ${area('text','粘贴稿件','',10,220000,'## 摘要\n\n…\n\n## 引言\n\n…')}<button class="primary">预览章节</button></form>`);
 $('#mdfile').onchange=async ev=>{
   const f=ev.target.files[0];if(!f)return;
   if(f.size>900000)return toast('文件过大，请分批导入。',true);
   $('#importPaper [name=text]').value=await f.text();
 };
 $('#importPaper').onsubmit=ev=>{
   ev.preventDefault();const {text,lang}=Object.fromEntries(new FormData(ev.target));
   const names=['abstract','introduction',...(survey()?['eligibility criteria','study comparison','thematic synthesis']:['related work','methods','results']),'discussion','limitations and future work'];
   const entries=[],skipped=[];
   for(const part of text.split(/^##\s+/m).slice(1)){
     const [title,...body]=part.split('\n');
     const head=title.trim().replace(/^[\d.]+\s*/,'').toLowerCase();
     const i=p.sections.findIndex((s,i)=>s.title===head||names[i]===head);
     if(i<0){skipped.push(title);continue}
     const s=p.sections[i];
     if(entries.some(e=>e.id===s.id))return toast('章节名重复，请合并后导入。',true);
     if(body.join('').trim())entries.push({id:s.id,zh:s.zh,en:s.en,[lang]:body.join('\n').trim()});
   }
   try{batchDialog(entries,'导入 Markdown');if(skipped.length)toast('已忽略未匹配标题 '+skipped.join('、'),true)}catch(e){failed(e)}
 };
}
function critique(data){
 openDialog('审稿建议',`<div class="stack">${[['issue','主要问题','write'],['revision','修改建议','write'],['test','后续研究',survey()?'source':'design']].map(([k,t,target])=>
 `<div class="patch"><h3>${t}</h3><p>${esc(data[k])}</p>${button('转为返修任务','fromCritique','plus','plain',target)}</div>`).join('')}</div>`);
 document.querySelectorAll('[data-act=fromCritique]').forEach(b=>b.onclick=ev=>{ev.stopPropagation();taskDialog(b.closest('.patch').querySelector('p').textContent,b.dataset.arg)});
}
function deliver(){
 return `<h3>论文正文</h3><p>仅含当前正文、引用的图表和参考文献。分享前请确认保留的编号和演示标识。</p>
 <div class="stack">${[['both','双语对照'],['zh','中文'],['en','English']].map(([k,t])=>`<div class="line"><strong>${t}</strong><div class="actions">
 <a class="btn" href="${ep()}/paper.${k}" target="_blank" rel="noopener">预览 / 打印</a>${button('Word','docx','export','primary',k)}</div></div>`).join('')}</div><hr>`;
}
async function wordExport(lang){
 if(!p.sections.some(s=>lang==='both'?s.zh||s.en:s[lang]))throw Error('请先撰写对应语言的正文。');
 const images={};
 for(const f of p.figures){
   if(!p.sections.some(s=>(lang==='both'?s.zh+' '+s.en:s[lang]).includes('['+f.id+']')))continue;
   const img=new Image();img.src=ep()+'/'+f.id+'.svg';await img.decode();
   const canvas=document.createElement('canvas');canvas.width=img.width*2;canvas.height=img.height*2;
   canvas.getContext('2d').drawImage(img,0,0,canvas.width,canvas.height);
   images[f.id]=canvas.toDataURL('image/png').split(',')[1];
 }
 const res=await fetch(ep()+'/docx',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({rev:p.rev,lang,images})});
 if(!res.ok)throw Error((await res.json()).error);
 download(await res.blob(),p.title.replace(/[\\/:*?"<>|]/g,'-')+'-'+lang+'.docx');
}
async function flowAction(act,id){
 switch(act){
 case 'stage':
   if(id==='design'&&!p.protocols.length)return protocolDialog();
   if(id==='matrix'&&p.sources.length)return annotate((p.sources.find(s=>!s.finding||!s.quote)||p.sources[0]).id);
   if(id==='experiment'&&p.protocols.length&&!p.experiments.some(e=>e.protocol===p.protocols.at(-1).id))return measureDialog(p.protocols.at(-1).id);
   if(id==='figure')return go(id,p.experiments.at(-1)?.id);
   if(id==='write')return go(id,p.sections.find(s=>!s.zh&&!s.en||/TODO|待补|待核实|待填写|待验证/i.test(s.zh+s.en))?.id);
   if(id==='polish')return go(id,p.checks.find(i=>i.page==='polish'&&i.id)?.id);
   return go(id);
 case 'openChapter':return go('write',id);
 case 'guided':return guided();
 case 'task':return taskDialog();
 case 'toggle':await change('toggle',{id});return render();
 case 'scriptPlan':return protocolDialog({mode:'script',conditions:['mean','median'],name:'离群值对平均数和中位数的影响',data:'合成正态观测，加入 1 个离群值',method:'对同一批样本分别估计中心，与 0 比较。',metric:'绝对误差',criterion:'每个条件运行相同种子，按平均绝对误差比较。'});
 case 'protocol':return protocolDialog(elBy(p.protocols,id));
 case 'refreshResults':p=await api(ep());$('#modal').close();return go('experiment',p.experiments.at(-1)?.id);
 case 'search':return findLiterature();
 case 'importHits':return importHits(id);
 case 'annotate':return annotate(id);
 case 'synthesis':{
   const s=elBy(p.sections,survey()?'P4':'P3');
   return suggestion({zh:appendText(s.zh,comparison()),en:s.en},'按研究主题追加文献笔记与来源编号，请核对摘录与自己的理解。',s.id);
 }
 case 'import':return importManuscript();
 case 'draftAll':return draftAll();
 case 'batchPolish':return draftAll(true);
 case 'batchAI':return batchAI(id);
 case 'localDraft':return batchDialog(skeleton(),'从项目材料组装全文');
 case 'localPolish':{
   const entries=[];
   for(const s of p.sections){
     const item={id:s.id,zh:s.zh,en:s.en};
     for(const [k,re,replace] of rules)item[k]=item[k].replace(re,replace);
     if(s.zh!==item.zh||s.en!==item.en)entries.push(item);
   }
   if(!entries.length)throw Error('未找到可应用的精简规则。');
   return batchDialog(entries,'本地规则 · 全文精修');
 }
 case 'docx':return wordExport(id);
 default:return editAction(act,id);
 }
}
