'use strict';
let agentTimer, newAuto=false;
const states={running:'运行中',pausing:'正在暂停',paused:'等待你确认',failed:'需要处理',complete:'已完成',stopped:'已停止'};
const waiting=a=>['paused','failed'].includes(a.status);
const working=a=>['running','pausing'].includes(a.status);
const engineName=k=>k==='retrieval'?'文献检索基准':k==='codex-cli'?'Codex CLI':config.models.find(m=>m.id===k)?.model;
const nodeBy=k=>elBy(config.agent.nodes,k);
function gateOptions(gates=[]){
 return `<div class="gateSet">${['search','idea','design','code','decide','write'].map(k=>`<label class="check"><input type="checkbox" name="gate" value="${k}" ${gates.includes(k)?'checked':''}>${config.agent.stages[k]}后</label>`).join('')}</div>`;
}
function signalStatus(a){
 return `<span class="runStatus ${a.status}"><i></i>${states[a.status]}</span>`;
}
function agentNotice(){
 const a=p.agent;
 const msg=working(a)?'任务运行时可以浏览项目。先暂停，再修改方案或文稿。':config.agent.stages[a.stage];
 $('#main').insertAdjacentHTML('afterbegin',`<div class="autoNotice line"><div class="actions">${signalStatus(a)}${esc(msg)}</div><div class="actions">
 ${a.status==='running'?button('暂停','pauseAuto'):''}${button('回到 Auto Research','go','arrow','tinted','agent')}</div></div>`);
 if(working(a)){
   for(const el of document.querySelectorAll('#body textarea,#body input,#body select'))el.disabled=true;
 }
}
function showAgent(){
 if(!p.agent||newAuto){composeAgent();return}
 drawAgent();
 scheduleAgent();
}
function composeAgent(){
 const cfg=config.agent;
 const available=config.models.filter(m=>m.ready&&!['retrieval','codex-cli'].includes(m.id));
 const defaultModel=model()?.id||available[0]?.id||(cfg.codex?'codex-cli':'retrieval');
 const engines=[...available.map(m=>[m.id,m.name+' · '+m.model]),...(cfg.codex?[['codex-cli','Codex · 当前登录账号']]:[]),['retrieval','轻量模式 · 文献检索基准']];
 $('#body').innerHTML=`<div class="autoGrid"><form class="panel stack composer" id="autoForm">
 <div class="line"><h2>你想研究什么？</h2>${tag('独立项目','green')}</div>
 <textarea id="direction" name="topic" rows="4" required maxlength="500" aria-label="研究方向" placeholder="例如，样本很少时，标签噪声对文本分类的影响"></textarea>
 <div class="actions topicExamples">${['长上下文中的检索偏差','标签噪声与少样本学习','时间序列预测的鲁棒性'].map(x=>button(x,'topicExample','','',x)).join('')}</div>
 <div class="pair"><label>研究模型<select name="engine">${engines.map(([k,n])=>opt(k,n,defaultModel)).join('')}</select></label>
 <label>计算节点<select name="compute">${cfg.nodes.map(n=>`<option value="${esc(n.id)}" ${n.ready||n.kind==='cpu'?'':'disabled'}>${esc(n.name)}${n.ready||n.kind==='cpu'?'':' · 未就绪'}</option>`).join('')}</select></label></div>
 <div id="autoInfo" class="autoInfo"></div>
 <details><summary>实验预算、数据和人工检查点</summary><div class="stack options">
 <div class="pair"><label>最大轮数（含基线）<input type="number" name="rounds" min="2" max="6" value="3" required></label><label>每轮执行上限（秒）<input type="number" name="timeout" min="30" max="1800" value="120" required></label></div>
 <label>文献上限<input type="number" name="papers" min="4" max="16" value="12" required></label>
 <div id="autoFile"><label>可选 · 自有数据 CSV<input type="file" name="file" accept=".csv,text/csv"></label>
 <small>UTF-8，最多 20 万字、5000 行。模型会收到列名、指标和异常类型，不直接发送原始表。远程计算会发送数据和代码。</small>
 <label class="check"><input type="checkbox" name="synthetic">上传的是模拟数据</label>${freshOption(false)}</div>
 <div><h3>在哪些阶段完成后暂停？</h3>${gateOptions()}</div></div></details>
 <div id="autoRemote" class="warning"></div><div class="line"><small id="runCost"></small><button id="autoLaunch" type="submit" class="primary">${icon('agent')}启动自主研究</button></div></form>
 <div class="stack"><section class="panel"><h2>任务将如何推进</h2>
 ${[['source','检索与选题','从索引获取论文，筛选摘要，提出可验证的假设。'],['experiment','写代码、运行、迭代','固定指标和种子，逐轮比较，记录负结果和失败原因。'],['figure','分析与绘图','展示各轮均值、波动与最佳方案。'],['polish','写作与精修','生成七节双语初稿，逐节修改并保留历史。']].map(([k,t,s])=>`<div class="phaseHelp">${icon(k)}<div><strong>${t}</strong><p>${s}</p></div></div>`).join('')}
 <small>随时暂停，检查代码、修改要求或接手写作。关闭页面后，本机服务会继续运行。</small></section>
 <section class="panel"><div class="line"><h2>最近任务</h2>${button('全部','autoHistory','arrow','plain')}</div><div id="recents"></div></section></div></div>`;
 const f=$('#autoForm'),engine=f.elements.engine,node=f.elements.compute;
 function sync(){
   const lite=engine.value==='retrieval';
   if(lite)node.value='cpu';
   node.disabled=lite;
   node.options[0].textContent=lite?'本机 CPU · 内置程序':nodeBy('cpu').name;
   const cfg=nodeBy(node.value),remote=['ssh','kaggle'].includes(cfg.kind);
   $('#autoFile').hidden=lite;
   $('#autoInfo').textContent=lite?'在该方向的真实论文上测试检索算法，自动比较词频、IDF 与词组配置。只回答文献匹配问题，不验证原领域假说。':
   '由模型提出假设并编写实验程序。没有自有数据时，使用公开摘要或明确标记的模拟数据。'+(cfg.kind==='cpu'?'代码在本机 WebAssembly 中执行。':cfg.kind==='kaggle'?'每次尝试创建一个私有 Kaggle T4 任务，失败重试也消耗额度。':'在带 CUDA 的隔离 Docker 容器中执行，需提前配置镜像。');
   $('#autoRemote').innerHTML=(remote?`<label class="check"><input type="checkbox" name="remoteConsent" required>允许向 ${esc(cfg.name)} 发送实验代码和输入数据并使用远程额度。${cfg.kind==='kaggle'?'停止调度后已提交的任务可能继续计费。':''}</label>`:'')+
   (!cfg.ready&&!lite?'<p class="warning">本机未安装执行环境。按文档安装 requirements-agent.txt，重启服务。</p>':'');
   $('#runCost').textContent=lite?'联网发送检索词，不调用模型。':'启动将向索引发送检索词，并向 '+engineName(engine.value)+' 发送课题、选定摘要、指导、代码和稿件。最多 '+config.agent.maxCalls+' 次请求，可能计费。';
   $('#autoLaunch').disabled=!lite&&!cfg.ready;
 }
 engine.onchange=node.onchange=sync;sync();
 f.onsubmit=ev=>{
   ev.preventDefault();lock(async()=>{
     const d=new FormData(f),file=d.get('file');
     let csv='';
     if(engine.value!=='retrieval'&&file?.size){
        if(file.size>800000)throw Error('CSV 过大。');
        csv=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());
     }
     p=await api('/api/agent',{topic:d.get('topic'),engine:engine.value,compute:node.value,expected:engineName(engine.value),
       csv,fresh:!!d.get('fresh')&&!csv,modelConsent:true,remoteConsent:!!d.get('remoteConsent'),synthetic:!!d.get('synthetic'),
       timeout:+d.get('timeout'),rounds:+d.get('rounds'),papers:+d.get('papers'),gates:d.getAll('gate')});
     projects.unshift({id:p.id,title:p.title});newAuto=false;section='P1';experimentId=currentFig='';go('agent');
   },ev.submitter);
 };
 const box=$('#recents');
 api('/api/agent').then(list=>{if(box.isConnected)box.innerHTML=jobList(list.slice(0,4))}).catch(failed);
}
function jobList(list){
 return list.map(j=>`<a class="jobLink" href="/?project=${j.id}#agent"><span>${esc(j.title)}</span><small>${states[j.status]} · ${config.agent.stages[j.stage]} · ${dt(j.updated)}</small></a>`).join('')||'<p>尚未启动任务。</p>';
}
function scheduleAgent(){
 clearTimeout(agentTimer);
 if(!working(p.agent))return;
 const id=p.id;
 agentTimer=setTimeout(async()=>{
   const fresh=()=>page==='agent'&&p.id===id&&!newAuto;
   if(!fresh())return;
   try{
     if(!busy&&!$('#modal').open){
       const data=await api(ep());
       if(!fresh())return;
       if(!busy&&!$('#modal').open&&data.rev>p.rev){
          p=data;drawAgent();
          const badge=$('#railnav .badge');if(badge)badge.textContent=p.checks.length;
       }
     }
   }catch{if(fresh())toast('连接中断。正在等待本机服务恢复。',true)}
   if(fresh())scheduleAgent();
 },1200);
}
function controls(a){
 if(a.status==='pausing')return '<small>正在等待当前调用结束…</small>';
 if(a.status==='running')return button('暂停并调整','pauseAuto','sliders','primary')+button('停止','stopAuto');
 if(waiting(a))return button('介入调整','adjustAuto','sliders')+button('只走一步','stepAuto','next')+
  button(a.status==='failed'?'重试本步':'继续运行','resumeAuto','arrow','primary')+button('停止','stopAuto');
 return button('打开论文','go','write','tinted','write')+button('导出','export','export','primary');
}
function runtimeInfo(t){
 if(!t)return '';
 const details=[t.device,t.torchVersion?'PyTorch '+t.torchVersion:'',t.cudaVersion?'CUDA '+t.cudaVersion:'',
     t.computeSeconds!==undefined?'计算 '+t.computeSeconds.toFixed(2)+' s':'',t.peakBytes?'显存峰值 '+(t.peakBytes/1048576).toFixed(0)+' MiB':''];
 return `<small>${esc(details.filter(Boolean).join(' · '))}${t.remote?`　<a href="https://www.kaggle.com/code/${esc(t.remote.id)}" target="_blank" rel="noopener">查看 Kaggle 任务</a>`:''}</small>`;
}
function pairedPanel(a){
 const v=a.verification;
 if(!v)return a.fresh&&a.dataKind==='simulation'&&working(a)?'<p class="note">开发后将冻结入选方法，用新种子和基线配对复验。如果基线最佳则跳过。</p>':'';
 const s=v.summary;
 return `<section class="panel paired"><div class="line"><h2>新种子配对复验</h2>${tag(s.n+' 对模拟观测','green')}</div>
 <p>复验仅比较冻结的 R1 和 R${v.round}，不再选优。</p>
 <div class="pairStats"><div><small>R1 · 基线</small><b>${fmt(s.baseline)}</b></div>
 <div><small>R${v.round} · 入选</small><b>${fmt(s.selected)}</b></div>
 <div><small>入选方法胜出</small><b>${s.wins} / ${s.n}</b></div></div>
 ${s.interval?`<p>平均配对相对改善 <b>${s.relative.toFixed(3)}%</b>，95% 自助法区间 ${s.interval.map(n=>n.toFixed(3)+'%').join(' 至 ')}。</p>`:''}
 ${v.figure?`<img class="chart" src="${ep()}/${v.figure}.svg" alt="新种子复验对比图">`:''}
 <div>${runtimeInfo(v)}</div>
 <details id="pairedRows"><summary>逐对查看</summary><div class="scroll"><table><thead><tr><th>种子</th><th>组内序号</th><th>R1</th><th>R${v.round}</th></tr></thead>
 <tbody>${v.seeds.map((seed,i)=>v.paired[0][i].map((x,j)=>`<tr><td>${seed}</td><td>${j}</td><td>${fmt(x)}</td><td>${fmt(v.paired[1][i][j])}</td></tr>`).join('')).join('')}</tbody></table></div></details></section>`;
}
function freshOption(checked){
 return `<label class="check"><input name="fresh" type="checkbox" ${checked?'checked':''}>模拟实验选优后用新种子配对复验（额外运行一次，远程节点会消耗额度）</label>`;
}
function drawAgent(){
 const a=p.agent,stages=config.agent.stages,ks=Object.keys(stages),idx=ks.indexOf(a.stage),last=a.trials.at(-1),best=a.trials.filter(t=>t.kept).at(-1);
 const files=[['source',p.sources.length+' 篇文献'],['idea',p.ideas.length+' 个假设'],['design',p.protocols.length+' 份方案'],['figure',p.figures.length+' 张图表'],['write',p.sections.filter(s=>s.zh||s.en).length+' / 7 节']];
 const opened=[...document.querySelectorAll('#body details[open]')].map(d=>d.id);
 const next=['code','run'].includes(a.stage)?' · R'+Math.min(a.trials.length+1,a.budget):['write','polish'].includes(a.stage)?' · '+p.sections[a.index].title:'';
 const progress=ks.filter(k=>k!=='done'&&(k!=='verify'||a.stage==='verify'||(a.fresh&&a.dataKind==='simulation')));
 $('#body').innerHTML=`<div class="stack"><section class="panel agentMain">
 <div class="line"><div class="row">${signalStatus(a)}<h2>${esc(p.title)}</h2></div><div class="actions">${controls(a)}</div></div>
 <div class="row meta">${esc(a.model)} · ${esc(a.nodeName)} · ${a.trials.length} / ${a.budget} 轮 · 已发出 ${a.calls.length} 次模型请求 · ${esc(dt(a.started))} 开始</div>
 <div class="strides">${progress.map(k=>`<div class="${ks.indexOf(k)<idx?'passed':ks.indexOf(k)===idx?'present':''}">${stages[k]}</div>`).join('')}</div>
 <div class="autoInfo"><strong>${stages[a.stage]}${esc(next)}</strong>　${esc(a.error||a.events.at(-1)?.text)}</div>
 ${a.remote?.state==='capacity'?`<p class="warning">Kaggle 等待空位。下次检查时间 ${esc(new Date(a.remote.retryAfter*1000).toLocaleTimeString())}，尚未占用 GPU。</p>`:''}
 ${a.remote?.id?`<p class="warning">${({queued:'等待 GPU',starting:'节点启动中',running:'GPU 正在计算',submitting:'正在核验提交',submitted:'已提交'})[a.remote.state]||'远程任务'} <a href="https://www.kaggle.com/code/${esc(a.remote.id)}" target="_blank" rel="noopener">${esc(a.remote.id)}</a> · 暂停或停止调度不会撤回已提交的运行。</p>`:''}
 ${a.status==='failed'&&a.remote?.state==='submitting'?button('核实未创建后重新提交','retryMissingAuto','arrow','tinted'):''}
 ${a.status==='complete'?`<p>初稿已生成，尚有 ${p.checks.length} 项检查提醒。请核对原始材料、实验和结论。${button('审稿与交付','go','arrow','plain','review')}</p>`:''}
 ${waiting(a)&&a.trials.length&&['code','run','decide'].includes(a.stage)&&!a.remote?button('按现有结果提前结束实验，转入绘图和写作','finishAuto','figure','plain'):''}
 </section><div class="autoGrid"><div class="stack">
 ${pairedPanel(a)}
 <section class="panel"><div class="line"><h2>实验迭代</h2>${best?tag('当前最佳 R'+best.round+' · '+fmt(best.mean),'green'):tag('每轮 3 个种子')}</div>
 <p>${a.plan?esc(a.plan.metric)+' · '+(a.plan.direction==='max'?'越高越好':'越低越好')+' · 同分保留先前方案':'先确定指标和基线，再逐轮比较。'} ${a.dataKind==='simulation'||a.synthetic?tag('模拟数据','gold'):''}</p>
 ${a.figure?`<img class="chart" src="${ep()}/${a.figure}.svg" alt="各轮结果图">`:''}
 ${last?`<div class="scroll"><table><thead><tr><th>轮次</th><th>均值 ± SD</th><th>任务总用时</th><th>决策</th><th>程序</th></tr></thead><tbody>
 ${a.trials.map(t=>`<tr><td>R${t.round}</td><td>${fmt(t.mean)} ± ${fmt(t.sd)}</td><td>${t.elapsed} s</td><td>${tag(t.round===1?'基线':t.kept?'保留':'淘汰',t.kept?'green':'')}</td><td>${button('查看代码','autoCode','layers','plain',t.round)}</td></tr>`).join('')}</tbody></table></div><p>${runtimeInfo(last)}</p><p>${esc(last.reason)}</p>`:''}
 ${a.candidate?`<div class="line entry"><b>下一轮 · ${esc(a.candidate.reason)}</b>${button('查看程序','autoCode','layers','tinted','next')}</div>`:''}
 ${a.errors.length?`<details id="errors"><summary>失败记录 · ${a.errors.length}</summary>${a.errors.map((x,i)=>`<p>R${x.round} · ${esc(x.error)}</p>${button('检查代码','autoCode','','plain','error'+i)}`).join('')}</details>`:''}
 </section>
 <section class="panel"><div class="line"><h2>研究内容</h2>${a.dataKind==='csv'?tag(a.rows+' 行自有数据'):''}</div>
 <p class="copy">${esc(p.question)}</p>${a.query?`<p>检索词　${esc(a.query)} · 纳入 ${a.selected.length} 篇</p>`:''}
 ${a.warnings?.length?`<small>${esc(a.warnings.join(' · '))}</small>`:''}
 ${a.focus?`<p>研究问题　${esc(a.focus)}</p>`:''}${a.gap?`<p>${esc(a.gap)} ${esc(a.basis?.join(' · '))}</p>`:''}
 ${active()?`<div class="note">${tag(p.active)} ${esc(active().hypothesis)}</div>`:''}
 ${a.plan?`<dl><dt>方法</dt><dd>${esc(a.plan.method)}</dd><dt>数据</dt><dd>${esc(a.dataNote||a.plan.data)}</dd><dt>判定标准</dt><dd>${esc(a.plan.criterion)}</dd></dl>`:''}
 <div class="actions">${files.map(([k,t])=>button(t,'go',k,'',k)).join('')}</div></section></div>
 <div class="stack"><div class="panel"><div class="line"><h2>运行日志</h2>${button('完整记录','allEvents','clock','plain')}</div>
 ${timeline(a.events.slice(-9))}</div><div class="panel"><h2>人工指导</h2>${a.notes.map(n=>`<p class="copy">${esc(n)}</p>`).join('')||'<p>暂停后可设置检查点，改检索词、研究方案或下一轮代码。已完成的轮次会保留。</p>'}
 <small>${a.gates.length?'检查点 · '+a.gates.map(k=>stages[k]).join('、'):'连续运行 · 没有预设检查点'}</small></div></div></div></div>`;
 for(const id of opened)if(id&&document.getElementById(id))document.getElementById(id).open=true;
}
function timeline(events){
 return `<ol class="timeline">${events.slice().reverse().map(x=>`<li><div class="line"><strong>${config.agent.stages[x.stage]}</strong><small>${esc(new Date(x.time).toLocaleTimeString('zh-CN',{hour12:false}))}</small></div><p>${esc(x.text)}</p></li>`).join('')}</ol>`;
}

async function agentControl(action,extra={}){
 const result=await api('/api/agent/'+p.id+'/'+action,{rev:p.rev,...extra});
 p=result;newAuto=false;page='agent';
}
function intervention(){
 const a=p.agent,canCode=['code','run'].includes(a.stage)&&!a.remote;
 const canSwitch=!a.trials.length&&!a.remote&&a.engine!=='retrieval';
 const modifyPlan=canCode&&!a.trials.length&&a.engine!=='retrieval';
 const select=['idea','design','code','run'].includes(a.stage)&&!a.trials.length&&!a.remote;
 form('介入研究 · '+config.agent.stages[a.stage],`<p>修改后保持暂停，可单步检查或继续。直接打开项目也可以编辑假设和章节，人工改写的正文将保留。</p>
 ${a.engine==='retrieval'?'<div class="note">轻量模式按固定检索指标比较，可调整查询、文献和轮数。自由编程请选择完整模型。</div>':
 area('note','给后续步骤的指导','',3,1800,'例如，下一轮只改变温度参数，保留相同的评估集。',false)}
 ${['scope','search','idea'].includes(a.stage)?input('query','指定检索词 · 修改后重新检索',a.query,160,'英文关键词',false):''}
 ${canSwitch?`<label>计算节点 · 更换后重新设计实验<select name="compute">${config.agent.nodes.filter(n=>n.ready||n.id===a.compute).map(n=>opt(n.id,n.name,a.compute)).join('')}</select></label><div id="changeNotice"></div>`:''}
 ${select?`<details><summary>参与后续研究的文献</summary>${p.sources.map(s=>`<label class="check entry"><input name="selected" type="checkbox" value="${s.id}" ${a.selected.includes(s.id)?'checked':''} ${s.quote?'':'disabled'}>${s.id} · ${esc(s.title)}</label>`).join('')}</details>`:''}
 ${modifyPlan?`<details><summary>编辑设计并重新生成程序</summary>${input('metric','主指标',a.plan.metric,45)}${area('data','数据来源',a.plan.data,3,500)}${area('method','方法',a.plan.method,3,2000)}${area('criterion','判定标准',a.plan.criterion,2,500)}</details>`:''}
 ${canCode&&a.engine!=='retrieval'?`<details><summary>下一轮 Python 程序</summary>${area('code','编辑 predict 与 evaluate（首轮后锁定评估函数）',a.candidate?.code||'',10,30000,'',false)}<label class="check"><input type="checkbox" name="regenerate">丢弃候选程序，根据指导重新生成</label></details>`:''}
 ${a.dataKind==='simulation'&&!['write','plot','polish'].includes(a.stage)&&!a.remote?freshOption(a.fresh):''}
 ${a.trials.length&&['code','run','decide','verify','plot'].includes(a.stage)?area('dataNote','实际数据说明（保留原方案）',a.dataNote||'',3,700,'',false):''}
 ${!['write','plot','polish','verify'].includes(a.stage)?`<label>最大轮数<input name="rounds" type="number" min="${Math.max(2,a.trials.length)}" max="6" value="${a.budget}"></label>`:''}
 <div>人工检查点${gateOptions(a.gates)}</div>`,'保存调整',async d=>{
    const data=new FormData($('#actionForm'));
    const args={note:d.note,query:d.query,gates:data.getAll('gate'),regenerate:!!d.regenerate};
    if(d.compute&&d.compute!==a.compute){
       args.compute=d.compute;args.remoteConsent=!!d.remoteConsent;
    }
    if($('#actionForm').elements.fresh)args.fresh=!!d.fresh;
    if(d.dataNote?.trim())args.dataNote=d.dataNote;
    if(d.rounds)args.rounds=Number(d.rounds);
    if(select)args.selected=data.getAll('selected');
    if(d.code?.trim())args.code=d.code;
    if(modifyPlan&&(d.method!==a.plan.method||d.criterion!==a.plan.criterion||d.metric!==a.plan.metric||d.data!==a.plan.data))args.plan={method:d.method,criterion:d.criterion,metric:d.metric,data:d.data};
    await agentControl('apply',args);
 },true);
 if(canSwitch){
   const node=$('#actionForm').elements.compute;
   node.onchange=()=>{
     const remote=['ssh','kaggle'].includes(nodeBy(node.value).kind);
     $('#changeNotice').innerHTML=node.value===a.compute?'':'<p>更换节点会丢弃待运行代码及本次方案修改。</p>'+(remote?'<label class="check"><input type="checkbox" required name="remoteConsent">允许将代码和数据发送到所选节点并使用远程额度。已提交的任务可能继续运行。</label>':'');
   };
 }
}
async function autoAction(act,id){
 switch(act){
 case 'newAuto':newAuto=true;return render();
 case 'topicExample':$('#direction').value=id;return $('#direction').focus();
 case 'autoHistory':return openDialog('Auto Research · 任务记录',jobList(await api('/api/agent')));
 case 'pauseAuto':await agentControl('pause');return render();
 case 'stepAuto':case 'resumeAuto':case 'finishAuto':
    await agentControl(act.replace('Auto',''));return render();
 case 'adjustAuto':return intervention();
 case 'retryMissingAuto':return form('核验远端任务','<p>先在 Kaggle 检查原编号。提交至少 90 秒后，若平台未列出该任务且通过账号与历史提交核验，将重新提交一次并消耗 GPU 额度。已有回执的任务只允许继续查询。</p>','核验并重试',()=>agentControl('resume',{retryMissing:true}));
 case 'stopAuto':return form('停止研究任务','<p>保留已保存的文献、代码、结果与稿件。停止后不能从这里恢复。已发出的请求或已提交的云端任务仍可能产生费用。</p>','停止调度',()=>agentControl('stop'));
 case 'allEvents':return openDialog('完整运行记录',timeline(p.agent.events));
 case 'autoCode':{
    const a=p.agent,t=id==='next'?a.candidate:id.startsWith('error')?a.errors[Number(id.slice(5))]:a.trials[Number(id)-1];
    return openDialog('实验程序 · '+(t.round?'R'+t.round:'待运行'),`<p class="copy">${esc(t.reason||t.error)}</p>
    ${t.scores?`<small>${esc(t.device)} · ${t.scores.map((v,i)=>config.agent.seeds[i]+' → '+fmt(v)).join('　')}</small>`:''}
    ${t.scores?runtimeInfo(t):''}
    <pre class="autoCode">${esc(t.code)}</pre>
    <small>${t.sha256?'SHA-256 · '+esc(t.sha256):''} 完整复查包包含已运行的程序与输入数据，执行前请检查代码。</small>`,true);
 }
 default:return flowAction(act,id);
 }
}
