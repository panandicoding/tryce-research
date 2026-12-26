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
 if(p.harness&&!newAuto)return drawStudy();
 if(!p.agent||newAuto){composeAgent();return}
 drawAgent();
 scheduleAgent();
}
function composeLegacy(){
 const cfg=config.agent;
 const available=config.models.filter(m=>m.ready&&!['retrieval','codex-cli'].includes(m.id));
 const defaultModel=model()?.id||available[0]?.id||(cfg.codex?'codex-cli':'retrieval');
 const engines=[...available.map(m=>[m.id,m.name+' · '+m.model]),...(cfg.codex?[['codex-cli','Codex · 当前登录账号']]:[]),['retrieval','轻量模式 · 文献检索基准']];
 $('#studyComposer').innerHTML=`<div class="autoGrid"><form class="panel stack composer" id="autoForm">
 <div class="line"><h2>教学沙箱</h2>${tag('NON_PUBLISHABLE','gold')}</div>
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
     p=await api('/api/agent',{track:'legacy_sandbox',topic:d.get('topic'),engine:engine.value,compute:node.value,expected:engineName(engine.value),
       csv,fresh:!!d.get('fresh')&&!csv,modelConsent:true,remoteConsent:!!d.get('remoteConsent'),synthetic:!!d.get('synthetic'),
       timeout:+d.get('timeout'),rounds:+d.get('rounds'),papers:+d.get('papers'),gates:d.getAll('gate')});
     projects.unshift({id:p.id,title:p.title});newAuto=false;section='P1';experimentId=currentFig='';go('agent');
   },ev.submitter);
 };
 const box=$('#recents');
 api('/api/agent').then(list=>{if(box.isConnected)box.innerHTML=jobList(list.slice(0,4))}).catch(failed);
}
function jobList(list){
 return list.map(j=>`<a class="jobLink" href="/?project=${j.id}#agent"><span>${esc(j.title)}</span><small>${esc(j.track==='legacy_sandbox'?states[j.status]+' · 教学 · '+config.agent.stages[j.stage]:studyStage(j.stage))} · ${dt(j.updated)}</small></a>`).join('')||'<p>尚未启动任务。</p>';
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
 <div class="line"><div class="row">${signalStatus(a)}<h2>${esc(p.title)}</h2>${tag('NON_PUBLISHABLE','gold')}</div><div class="actions">${controls(a)}</div></div>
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
 if(act.startsWith('study'))return studyAction(act,id);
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


const studyLabels=['立题锚定','基线锁定','预实验','全量矩阵','论文体检','红队终审','投稿包','止损归档'];
const studyTracks={mainstream_app:['主流应用','真实基准与外部基线','experiment'],pure_theory:['纯理论','证明与数值验证','idea'],legacy_sandbox:['教学沙箱','旧版自动研究','layers']};
const studyIndex=s=>config.agent.harness.stages.indexOf(s);
const studyStage=s=>s==='KILLED_ARCHIVED'?'已归档':s.slice(0,2)+' · '+studyLabels[studyIndex(s)];
function studyCaption(){
 const h=p.harness;
 return [studyTracks[h.track][0],h.venue,studyStage(h.current_stage),'版本 '+p.rev].join('  ·  ');
}
function studyNav(){
 return '<div class="railTitle">研究项目</div>'+button('Auto Research','go','agent','nav','agent')+
  (newAuto?'':[['idea','立题与锚点','studyTopic'],['experiment','基线与回执','studyData'],['layers','实验账本','studyLog'],['review','红队审查','studyReview']]
  .map(([ic,name,key])=>button(name,'studyJump',ic,'nav',key)).join(''))+
  '<div class="railTitle">工作台</div>'+button('切换项目','projects','folder','nav')+
  '<a class="nav" href="/literature">'+icon('source')+'文献检索</a>';
}
function studyChecks(state={}){
 return `<div class="gateSet studyChecks">${config.agent.harness.mandatory.map(k=>`<label class="check"><input checked disabled type="checkbox">${k} ${studyLabels[Number(k[1])]} · ${({invalid:'重签',signed:'已签'})[state[k]]||'必签'}</label>`).join('')}</div>`;
}
function composeAgent(){
 $('#body').innerHTML=`<div class="stack"><div class="trackPicker" role="radiogroup" aria-label="研究赛道">
 ${Object.entries(studyTracks).map(([id,[title,desc,ic]],i)=>`<label><input type="radio" name="track" value="${id}" ${i?'':'checked'}>
 ${icon(ic)}<span>${title}<small>${desc}</small></span></label>`).join('')}</div><div id="studyComposer"></div></div>`;
 function switchTrack(){
  const topic=$('#direction')?.value||'',track=$('input[name=track]:checked').value;
  if(track==='legacy_sandbox')composeLegacy();else composeStudy(track);
  $('#direction').value=topic;
 }
 for(const item of document.querySelectorAll('.trackPicker input'))item.onchange=switchTrack;
 switchTrack();
}
function composeStudy(track){
 const models=[['codex','Codex','codex'],['openai','OpenAI','gpt-6'],['google','Google','gemini-3-pro'],['anthropic','Anthropic','claude-4-opus'],
  ...config.models.filter(x=>x.ready).map(m=>['atlas:'+m.id,m.name+' · 本机配置',m.model])];
 function modelFields(role,label,selected){
  return `<div class="pair"><label>${label}<select name="${role}_provider">${models.map(([id,title])=>opt(id,title,selected)).join('')}</select></label>
   <label>模型 ID<input name="${role}_model" maxlength="160" required></label></div>`;
 }
 $('#studyComposer').innerHTML=`<div class="autoGrid"><form class="panel stack composer studyForm" id="studyForm">
 <div class="line"><h2>研究方向</h2>${tag('本机项目','green')}</div>
 <textarea name="topic" id="direction" rows="3" required maxlength="500" aria-label="研究方向" placeholder="描述要解决的问题、研究对象和预期贡献"></textarea>
 <div class="pair"><label>目标会议或期刊<select name="venue">${config.agent.harness.venues.map(v=>opt(v,v,'ACL')).join('')}</select></label>
 <label>投稿年份（可选）<input name="year" inputmode="numeric" maxlength="4" pattern="20[0-9]{2}" placeholder="YYYY"></label></div>
 <hr><h3>跨模型审查</h3>${modelFields('main','主研究模型','codex')}${modelFields('redteam','独立红队','google')}
 <small>请选择实际使用的主模型。红队必须来自另一模型家族，最多审查两轮。模型 ID 可修改，本机配置从「模型与设置」读取。</small>
 <div class="line"><small>创建仅写入本机，不发送材料。</small><button class="primary" type="submit">创建研究项目 ${icon('arrow')}</button></div></form>
 <div class="stack"><section class="panel studyGuide"><h2>阶段与人工签字</h2>
 ${[['01','立题与基线',track==='pure_theory'?'仅证明的课题留在 S0 人审。进入实验阶段需预注册数值验证。':'选取近期顶会论文，预注册主指标、预算与止损线。'],
 ['02','预实验与全量验证','锁定评估代码，核验回执和基线。留出集只提交一次。'],['03','写作与交付','从正式结果生成表格，编译匿名论文，交由异构模型独立审查。']]
 .map(([i,t,d])=>`<div><b>${i}</b><div><strong>${t}</strong><p>${d}</p></div></div>`).join('')}
 ${studyChecks()}<small>三个签字点已锁定。实验由本地终端发起，云端费用须单独确认。</small></section>
 <section class="panel"><div class="line"><h2>最近任务</h2>${button('全部','autoHistory','arrow','plain')}</div><div id="recents"></div></section></div></div>`;
 const f=$('#studyForm'),box=$('#recents');
 for(const role of ['main','redteam']){
   const select=f.elements[role+'_provider'],field=f.elements[role+'_model'];
   select.onchange=()=>{field.value=models.find(m=>m[0]===select.value)[2];field.readOnly=select.value.startsWith('atlas:')};
   select.onchange();
 }
 f.onsubmit=ev=>{
  ev.preventDefault();
  lock(async()=>{
   const {topic,venue,year,...providers}=Object.fromEntries(new FormData(f));
   p=await api('/api/agent',{track,topic:topic.trim().replace(/\s+/g,' '),venue:venue+year,providers});
   projects.unshift({id:p.id,title:p.title});section='P1';experimentId=currentFig='';go('agent');
  },ev.submitter);
 };
 api('/api/agent').then(list=>{if(box.isConnected)box.innerHTML=jobList(list.slice(0,4))}).catch(failed);
}


function studyTable(headers,rows,empty){
 return rows.length?`<div class="scroll"><table><thead><tr>${headers.map(x=>`<th>${esc(x)}</th>`).join('')}</tr></thead>
 <tbody>${rows.map(r=>`<tr>${r.map(x=>`<td>${esc(x)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`:`<p class="studyEmpty">${esc(empty)}</p>`;
}
const studyBtn=(label,key,cls='')=>button(label,'studyDo','',cls,key);
function studyControls(h,i){
 if(i>=6)return '';
 const key='S'+i,signed=h.approvals[key]==='signed';
 let items='';
 if(i===0)items+=button('填写立题契约','studyEdit','write',!h.topic.anchor_papers?.length?'primary':'')+button('JSON','studyJson');
 if(i===1&&!h.locked)items+=studyBtn('核验并锁定评估','lock-eval','primary');
 if(i===2&&!signed&&h.blocker!=='human approval required: S2')items+=studyBtn('提交预实验回执','submit','primary');
 if(i===3)items+=studyBtn('提交矩阵与留出集','submit','primary');
 if(i===4||i===5)items+=studyBtn('初始化模板','init-paper')+studyBtn('更新表格','render-tables')+studyBtn('论文体检','audit-paper');
 if(i===5&&h.review.rounds<2&&h.review.verdict!=='PASS'){
  items+=studyBtn('预览红队包','redteam');
  if(h.review.preview_sha256)items+=button('确认发送评审','studySend','review','primary');
 }
 if(h.artifact&&!signed&&(h.blocker?.includes('human approval')||h.approvals[key]==='invalid'||h.blocker?.includes('proof-only')))items+=button('人工签字 · Approve Stage','studySign','write',
   h.blocker?.includes('human approval')||h.approvals[key]==='invalid'?'primary':'');
 if(i!==3&&h.gate==='PASS')items+=studyBtn(i===5?'生成匿名投稿包':'进入下一阶段','transition','primary');
 return `<div class="actions">${items}</div>`;
}
function studyReceipt(r){
 if(r.gate!=='PASS')return `<p class="studyEmpty">${esc(r.blocker||'尚无正式运行回执')}</p>`;
 const percent=n=>(100*n/r.n_total).toFixed(1)+'%';
 return `<p>${esc(r.stage.slice(0,2))} · ${esc(r.run_id)} · ${esc(r.dtype)}</p><div class="receiptGrid">${[
  ['预检','通过'],['解析失败',percent(r.parse_fails)],['截断',percent(r.truncations)],
  ['收敛警告',r.convergence_warnings],['有效样本',r.n_effective+' / '+r.n_total],['独立集群',r.cluster_ci95.n_clusters]]
 .map(([k,v])=>`<div><small>${k}</small><strong>${esc(v)}</strong></div>`).join('')}</div>`;
}
const studyLine=value=>value.trim().replace(/\s+/g,' ');
const studyErrors={
 'possible credential in project data':'材料中疑似含有凭据，请移除后再保存。',
 'response only after first S5 review':'仅可在 S5 首轮红队阻断后保存答复。',
 'response requires a blocked review':'当前评审未被阻断，无需填写答复。',
 'missing point-by-point defect response':'请按顺序逐条答复所有阻断项，每项至少 10 个字符。',
 'revision and a new G4 audit required after BLOCK':'请修改稿件并重新通过论文体检，再预览第二轮评审包。',
 'missing reviews/response_r1.md':'请先在跨模型红队面板逐条答复。',
 'review preview changed':'评审材料或答复已更新，请重新生成预览。',
 'anchor_papers: need at least 3 entries':'还需登记至少 3 篇锚点论文。',
 'G0: need three distinct accepted anchors dated this or last calendar year':'请提供 3 篇本年度或上一年度正式发表的不同论文。',
 'red team must be a different model family':'主模型与红队同族，请改选其他模型家族。',
 'provider and model family disagree':'模型 ID 与所选提供方不符。',
 'G2: no qualifying pilot':'预实验尚未达到预注册的收益与成本要求。',
 'missing eval_lock.json':'请先在本机准备基线证据，然后锁定评估。',
 'Judge result changed or not submitted':'留出集尚未正式绑定。请在三份矩阵证据齐备后提交。',
 'no passing independent review':'需通过独立红队审查并完成最终签字。',
 'missing supported review provider credential':'该模型尚未配置凭据，请检查本机模型设置。',
 'approval declined':'签字确认文字与当前证据不一致。',
 'review dispatch declined':'评审包确认文字不匹配。'
};
function drawStudy(){
 const h=p.harness,i=studyIndex(h.current_stage),r=h.receipt,rev=h.review,models=rev.providers,t=h.topic;
 const steps=['补齐三篇近期顶会锚点、核心贡献和预注册计划，再提交给人类签字。','在项目目录准备 eval_harness 与 s1_baselines.json，核验至少两条强基线。',
 '只在开发集上迭代 method。提交回执后核对收益与成本，再决定是否冻结。','完成全量对比、消融和配对留出评估。首次提交会绑定留出集，即使失败也不能重提。',
 '先检索并核验引文，再初始化模板，编辑 paper/main.tex，生成表格并执行体检。','先预览再确认发送。收到阻断项后逐条答复，修订稿件并重新体检。',
 '匿名投稿包已生成，请在本机核对后自行提交。','项目已终止，保留全部记录。'];
 const waiting=h.blocker?.includes('human approval'),anchors=t.anchor_papers||[],base=h.baselines;
 const status=i===7?'已归档':i===6?'已交付':waiting?'等待签字':h.gate==='PASS'?'允许推进':h.gate==='IN_PROGRESS'?'迭代中':'待补齐';
 $('#body').innerHTML=`<div class="stack studyDetail"><section class="panel studyLead">
 <ol class="studyStages" aria-label="研究进度">${studyLabels.map((x,n)=>`<li class="${n===i?'current':n<i&&i!==7?'past':''}" ${n===i?'aria-current="step"':''}><b>${n===7?'×':'S'+n}</b>${x}</li>`).join('')}</ol>
 <div class="line"><div class="actions"><h2>${esc(studyStage(h.current_stage))}</h2>${tag(status,h.gate==='PASS'?'green':'gold')}</div>
 ${i<6?button('终止 · Kill & Archive','studyKill','','studyKill'):''}</div>
 <p>${esc(steps[i])} ${esc(h.reason||h.bundle||'')}</p>
 ${h.blocker?`<div class="studyBlock">${waiting?'请本人核对当前证据并签字。':esc(studyErrors[h.blocker]||h.blocker)}</div>`:''}
 ${studyControls(h,i)}${studyChecks(h.approvals)}
 <details><summary>本机目录与阶段任务 ${h.packet?'· 已生成 CURRENT_TASK.md':''}</summary>
 <p>${esc(p.question)}</p><code>${esc(h.root)}</code>
 <p>从 TryceResearch 目录运行以下命令查看状态。编辑证据后点击「刷新证据」。云端实验仅在终端逐次确认。</p>
 <code>python -m harness_core.cli status "${esc(h.root)}"</code>
 <div class="actions">${i<6?studyBtn('生成阶段任务','advance'):''}${h.locked&&i>=1&&i<=4?button('重置评估','studyReset'):''}</div></details></section>
 <section class="panel" id="studyTopic"><div class="line"><h2>立题锚点</h2><div class="actions">${tag(anchors.length+' 篇')}${button('查看契约','studyRead','source','plain')}</div></div>
 ${t.plain_pitch?.core_idea?`<p>${esc(t.plain_pitch.core_idea)}</p>`:''}
 <div class="anchorCards">${(anchors.length?anchors:[null,null,null]).map((a,j)=>a?
 `<article>${tag(a.venue+' '+a.year,'green')}<strong>${esc(a.title)}</strong><small>${esc(a.doi_or_arxiv)}</small><p>${esc([a.proposed_method,...a.baselines_used].filter(Boolean).join(' · '))}</p><small>${esc(a.benchmarks_used.join(' · '))}</small></article>`:
 `<article class="absent"><b>0${j+1}</b><span>${['近期正式论文','独立来源与基线','方法和基准依据'][j]}</span></article>`).join('')}</div></section>
 <div class="studySplit" id="studyData"><section class="panel"><div class="line"><h2>外部基线对比</h2>${tag(h.locked?'评估已锁定':'待锁定')}</div>
 ${studyTable(['方法','模型','基准',t.kill_criteria?.primary_metric||'主指标','有效 n',t.kill_criteria?.cost_budget_metric||'成本'],
 base.map(b=>[(b.best?'★ ':'')+b.method,b.model,b.benchmark,fmt(b.primary),b.n,fmt(b.cost)]),'等待 S1 正式结果。仅展示通过校验的基线。')}</section>
 <section class="panel"><div class="line"><h2>运行回执</h2><span class="receiptLamp ${r.gate}">${({PASS:'健康',FAIL:'异常',EMPTY:'未运行'})[r.gate]}</span></div>
 <small>run_receipt · 最近核验</small>${studyReceipt(r)}</section></div>
 <section class="panel" id="studyLog"><div class="line"><h2>实验账本</h2><small>experiments.tsv</small></div>
 ${studyTable(['时间','运行 ID','决策','主指标','增益','成本','方法 SHA256'],h.ledger.slice(1).map(line=>line.split('\t')),'提交实验后将在这里记录保留、回退和止损决策。')}</section>
 <section class="panel" id="studyReview"><div class="line"><h2>跨模型红队</h2>${tag((rev.verdict||'未出结论')+' · '+rev.rounds+' / 2',rev.verdict==='PASS'?'green':'gold')}</div>
 ${models?`<div class="actions">${tag(models.main_model)}${icon('arrow')}${tag(models.redteam_model)}<small>异构模型 · 无评分</small></div>`:''}
 ${rev.blocker?`<p class="studyBlock">${esc(studyErrors[rev.blocker]||rev.blocker)}</p>`:''}
 ${rev.reasons.map(x=>`<p><strong>${esc(x.dimension)}</strong> · ${esc(x.reason)} <small>${esc(x.evidence_ref)}</small></p>`).join('')}
 ${rev.defects.map(x=>`<div class="studyBlock">${esc(x.severity+' · '+x.location)}<p>${esc(x.issue)}</p>${esc(x.required_fix)}</div>`).join('')}
 ${i===5&&rev.rounds===1&&rev.verdict==='BLOCK'?`<div class="actions">${button('填写逐条答复','studyRespond','write','tinted')}<small>${rev.responses?'已保存答复。请确认修稿并重新体检，随后更新评审预览。':'保存每项修复说明，修稿后重新体检。'}</small></div>`:''}
 ${rev.rounds===2&&rev.verdict==='BLOCK'?'<p>轮次已用尽，请由人类处理或终止项目。</p>':''}</section></div>`;
}


async function studyRequest(action,fields={}){
 const path='/api/agent/'+p.id+'/';
 try{p=await api(path+action,{rev:p.rev,...fields})}
 catch(error){
  // A failed Judge submission or review may still have consumed its one-shot attempt.
  if(['submit','redteam','audit-paper'].includes(action)){
   try{p=await api(path+'status');render()}catch{ /* keep the original blocker */ }
  }
  throw error;
 }
 toast('证据已更新 · '+studyStage(p.harness.current_stage));
}
function studyAction(act,id){
 const h=p.harness,stage=h?.current_stage.slice(0,2);
 const confirm=(title,info,challenge,label,action,data,extra='')=>form(title,
   `<p>${esc(info)}</p>${extra}<div class="studyBlock">请本人核对材料并输入 <b>${esc(challenge)}</b></div>${input('confirmation','确认文字')}`,
   label,d=>{
    d.confirmation=d.confirmation.trim();
    for(const key of ['reason','note'])if(key in d)d[key]=studyLine(d[key]);
    return studyRequest(action,{...d,...data});
   });
 switch(act){
 case 'studyJump':rail(false);document.getElementById(id)?.scrollIntoView({block:'start'});return;
 case 'studyRefresh':return api('/api/agent/'+p.id+'/status').then(x=>{p=x;render();toast('已核对本机证据')});
 case 'studyDo':
  if(id==='submit'&&stage==='S3')return form('首次提交留出集','<p>此次提交将绑定留出集。即使未通过也无法重提。请先核对全量、消融和留出集结果。</p>','绑定并核验',()=>studyRequest(id));
  return studyRequest(id).then(render);
 case 'studyRead':return openDialog('S0 · 立题契约',`<pre>${esc(JSON.stringify(h.topic,null,2))}</pre>`,true);
 case 'studyEdit':return topicForm(h.topic);
 case 'studyJson':return form('导入立题契约',area('json','完整 S0_topic.json',JSON.stringify(h.topic,null,2),19,300000),'校验并保存',
  d=>studyRequest('save-topic',{topic:JSON.parse(d.json)}),true);
 case 'studyRespond':{
  const {defects,responses=[]}=h.review;
  return form('第 1 轮 · 逐条答复','<p>逐项说明在稿件何处做了哪些修正，每项至少 10 个字符。</p>'+
   defects.map((x,i)=>area('reply'+i,`[${i+1}] ${x.location} · ${x.issue}`,responses[i]||'',3,4000)).join(''),
   '保存答复',d=>studyRequest('save-response',{response:defects.map((_,i)=>`[${i+1}] ${studyLine(d['reply'+i])}`).join('\n')}),true);
 }
 case 'studySign':return confirm('人工签字 · '+stage,h.artifact.name+' · SHA256 '+h.artifact.sha256,
  'APPROVE '+stage+' '+h.artifact.sha256.slice(0,12),'本人签字','approve',{stage},
  `<p>请先在本机目录查阅签字文件。文件发生变化后签字自动失效。</p>${area('note','核验依据','',3,500)}`);
 case 'studySend':return confirm('发送独立红队审查','请先查阅 reviews/preview.json。将向 '+h.review.providers.redteam_provider+' / '+h.review.providers.redteam_model+' 发送匿名稿、引文、立题契约与五份结果包。可能计费，失败也占用本轮。',
  'REVIEW '+h.review.preview_sha256.slice(0,12),'确认发送','redteam',{dispatch:true});
 case 'studyKill':return confirm('终止并归档','此操作无法撤销。已在云端运行的任务需要单独停止。','KILL '+p.id.slice(0,8),'终止并归档','kill',{},area('reason','止损原因','',3,500));
 case 'studyReset':return form('重置评估','<p>回退到 S1，作废旧结果与 S2 签字，必须换用新的留出集。</p>'+area('reason','评估缺陷','',3,500),'确认重置',d=>studyRequest('unlock-eval',{reason:studyLine(d.reason)}));
 }
}
function baselineLabel(b,papers){
 const key=b.source_id.toLowerCase();
 const i=papers.findIndex(a=>[a.id,a.doi_or_arxiv].some(x=>x?.toLowerCase()===key));
 return b.name+' | '+(i<0?'':i+1);
}
function baselineRows(value,papers){
 return value.split(/\r?\n/).map(studyLine).filter(Boolean).map(row=>{
  const parts=row.split(/[|｜]/).map(studyLine);
  const [name,n]=parts;
  if(parts.length!==2||!name||!/^[1-9]\d*$/.test(n)||!papers[Number(n)-1])
   throw Error('每行填写「方法名 | 锚点序号」，请核对方法名和序号。');
  return {name,source_id:papers[Number(n)-1].id};
 });
}
function topicForm(t){
 const pitch=t.plain_pitch,app=t.track==='mainstream_app',k=t.kill_criteria||{};
 const list=v=>(v||[]).join(', '),split=v=>v.split(/[,，]/).map(x=>x.trim()).filter(Boolean);
 const papers=t.anchor_papers.length?t.anchor_papers:[{},{},{}];
 const fields=papers.map((a,i)=>{
  const key='p'+i;
  return `<fieldset class="anchorInput stack"><legend>锚点 ${i+1}</legend>${input(key+'title','标题',a.title,500)}
  <div class="pair">${input(key+'venue','正式会议',a.venue,30,'ACL')}${input(key+'year','年份',a.year,4,'YYYY')}</div>
  ${input(key+'ref','DOI 或 arXiv ID',a.doi_or_arxiv,240)}
  <div class="pair">${input(key+'models','使用模型',list(a.models_used),500,'',app)}${input(key+'bench','基准',list(a.benchmarks_used),500,'',app)}</div>
  <div class="pair">${input(key+'method','提出的方法（可选）',a.proposed_method,150,'',false)}${input(key+'base','使用的基线',list(a.baselines_used),500,'',false)}</div></fieldset>`;
 }).join('');
 const plan=t.kill_criteria?`<h3>预注册实验</h3><div class="pair">${input('models','计划模型',list(t.planned_models),1000)}${input('bench','计划基准',list(t.planned_benchmarks),1000)}</div>
 ${area('base','外部基线 · 每行写方法名和锚点序号，用 | 分隔',t.external_baselines.map(b=>baselineLabel(b,papers)).join('\n'),3,2000,'方法 A | 1\n方法 B | 2')}
 <div class="pair">${input('metric','主指标',k.primary_metric)}<label>优化方向<select name="direction">${opt('max','越大越好',k.direction)}${opt('min','越小越好',k.direction)}</select></label></div>
 <div class="pair">${input('gain','相对最强基线的最低增益',k.min_gain_over_best_baseline)}<label>成本单位<select name="cost">${['tokens','latency_ms','gpu_sec','usd'].map(x=>opt(x,x,k.cost_budget_metric)).join('')}</select></label></div>
 <div class="pair">${input('ratio','成本倍率上限',k.max_cost_overhead_ratio)}${input('rounds','预实验上限（3–12 轮）',k.max_pilot_rounds)}</div>`:'';
 form('S0 · 立题契约',`<small>填写三篇本年度或上一年度正式论文。多个模型、基准或方法用逗号分隔。更多锚点、审计类贡献或纯理论数值验证可用 JSON 导入。</small>
 ${area('who','服务对象和问题 · 20–600 字',pitch.who_cares,2,600)}${area('idea','核心想法 · 20–600 字',pitch.core_idea,2,600)}${area('table','预期主表结论 · 20–600 字',pitch.expected_table1,2,600)}
 ${fields}${plan}<h3>预判拒稿风险</h3>${t.premortem_rejects.map((r,i)=>`<div class="pair">${input('a'+i,'质疑 '+(i+1),r.attack,500)}${input('m'+i,'具体改进',r.mitigation,500)}</div>`).join('')}`,'校验并保存',d=>{
   for(const key of Object.keys(d))if(key!=='base')d[key]=studyLine(d[key]);
   const topic={...t,plain_pitch:{who_cares:d.who,core_idea:d.idea,expected_table1:d.table},
    premortem_rejects:t.premortem_rejects.map((_,i)=>({attack:d['a'+i],mitigation:d['m'+i]})),
    anchor_papers:papers.map((a,i)=>{
     const v=key=>d['p'+i+key];
     return {id:a.id||'A'+(i+1),title:v('title'),venue:v('venue'),year:+v('year'),doi_or_arxiv:v('ref'),models_used:split(v('models')),
      benchmarks_used:split(v('bench')),baselines_used:split(v('base')),...(v('method')?{proposed_method:v('method')}:{})};
    })};
   if(plan)Object.assign(topic,{planned_models:split(d.models),planned_benchmarks:split(d.bench),
    external_baselines:baselineRows(d.base,topic.anchor_papers),kill_criteria:{primary_metric:d.metric,direction:d.direction,min_gain_over_best_baseline:+d.gain,
       cost_budget_metric:d.cost,max_cost_overhead_ratio:+d.ratio,max_pilot_rounds:+d.rounds}});
   return studyRequest('save-topic',{topic});
 },true);
}
