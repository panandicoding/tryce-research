
'use strict';
const sec=()=>elBy(p.sections,section);
const bodyText=()=>({zh:$('#zh').value,en:$('#en').value});
function editor(){
 const s=sec(),polish=page==='polish';
 $('#body').innerHTML=`<div class="stack"><div class="chapters">${p.sections.map(t=>`<button class="${s===t?'chosen':''}" data-act="chapter" data-arg="${t.id}">${esc(t.title)}${t.zh||t.en?'<i></i>':''}</button>`).join('')}</div>
 <div class="panel stack">
 <div class="line"><h2>${esc(s.title)}</h2><div class="actions">${button('版本记录 '+s.history.length,'versions','clock')}${button('保存本节','save','tick','primary')}</div></div>
 <div class="actions tools">${polish?button('中文 → 英文','ai','','','en')+button('英文 → 中文','ai','','','zh')+button('双语精修','ai','ai','','polish')+button('术语表','terms','source')+button('本地检查','check','review','tinted'):
 button('从记录起草','outline','layers')+button('引用证据','insert','source')+button('AI 起草','ai','ai','','draft')+button('双语精修','go','polish','tinted','polish')}</div>
 <div class="pair textpair">${['zh','en'].map((k,i)=>`<label><span class="line">${i?'English':'中文'}<small id="${k}Count"></small></span><textarea id="${k}" lang="${i?'en':'zh-CN'}" maxlength="30000" rows="11" placeholder="${i?'Enter the English version…':'从这里撰写本节，或插入来源、实验与图表…'}">${esc(s[k])}</textarea></label>`).join('')}</div>
 <div class="line"><small>输入后自动保存 · Ctrl / ⌘ + S</small>${button(model()?.model||'配置 AI 模型','settings','sliders','plain')}</div></div>
 <div id="advice" class="panel"></div>
 <div class="panel"><div class="line"><h2>本节证据</h2>${button('插入引用','insert','plus')}</div><div id="refs"></div></div></div>`;
 for(const k of ['zh','en'])$('#'+k).oninput=()=>{
   dirty=true;
   $('#saved').textContent='待保存';
   updateEditor();
   clearTimeout(saveTimer);
   saveTimer=setTimeout(autoSave,1800);
 };
 updateEditor();
}
async function autoSave(){
 if(!dirty||!$('#zh'))return;
 if(busy){saveTimer=setTimeout(autoSave,400);return}
 await lock(saveText);
}
async function saveText(){
 if(!dirty||!$('#zh'))return;
 const values=bodyText();
 $('#saved').textContent='保存中…';
 try{
  await change('section',{...values,id:section,reason:'手动编辑'});
  dirty=['zh','en'].some(k=>values[k]!==$('#'+k).value);
  $('#saved').textContent=dirty?'待保存':'已保存到本机';
  if(dirty)throw Error('内容正在编辑，请稍后重试。');
  const b=$('[data-act=versions]');b.lastChild.textContent='版本记录 '+sec().history.length;
  updateEditor();
 }catch(e){$('#saved').textContent='未保存';throw e}
}
function referenceList(){
 return [...p.sources,...p.experiments,...p.figures];
}
const rules=[
 ['zh',/我们可以发现[，,]?/g,'','删除冗余引导语'],
 ['zh',/在本研究当中/g,'本研究中','精简表达'],
 ['zh',/进行了分析/g,'作了分析','精简谓语'],
 ['zh',/[^，。！？\s]([,;])(?=[\u4e00-\u9fff])/g,s=>s[0]+(s[1]===','?'，':'；'),'统一中文标点'],
 ['en',/\bin order to\b/gi,s=>s[0]==='I'?'To':'to','简化目的状语'],
 ['en',/\bdue to the fact that\b/gi,s=>s[0]==='D'?'Because':'because','简化因果表达'],
 ['en',/\ba total of (?=\d)/gi,'','保留数量，减少赘词'],
 ['en',/\b(utilize|utilizes|utilized|utilizing)\b/gi,s=>s.replace(/utiliz/i,s[0]==='U'?'Us':'us'),'改用更常见的动词'],
 ['en',/ {2,}/g,' ','清除重复空格']
];
let adviceSeq=0;
async function updateEditor(){
 const v=bodyText(),seq=++adviceSeq;
 $('#zhCount').textContent=v.zh.replace(/\s/g,'').length+' 字符';
 $('#enCount').textContent=(v.en.match(/\S+/g)||[]).length+' words';
 const ids=[...new Set((v.zh+v.en).match(/\[[SEF]\d+\]/g)||[])];
 $('#refs').innerHTML=ids.map(t=>{
   const a=elBy(referenceList(),t.slice(1,-1));
   if(!a)return `<p class="warning">${esc(t)} 未找到对应记录</p>`;
   return `<details><summary>${t} ${esc(a.title||a.name)}</summary><p class="copy">${esc(a.quote||a.zh||a.caption||'未提供摘录')}</p>
   ${a.exp?`<img class="chart" alt="${esc(a.title)}" src="${ep()}/${a.id}.svg">`:''}</details>`;
 }).join('')||'<p>正文中的 [S1]、[E1] 和 [F1] 会自动关联到这里。</p>';
 if(page!=='polish'){
  $('#advice').hidden=true;return;
 }
 const matches=rules.map(([k,r,repl,desc],i)=>{
   const m=v[k].match(r);
   if(!m)return '';
   return `<div class="line entry"><div><small>${desc}</small><p><del>${esc(m[0])}</del> → <ins>${esc((typeof repl==='function'?repl(m[0]):repl)||'删除')}</ins> · ${m.length} 处</p></div>${button('对照修改','rule','','',i)}</div>`;
 }).join('');
 try{
   const issues=await api(ep()+'/check',v);
   if(seq!==adviceSeq||!$('#advice'))return;
   $('#advice').innerHTML=`<div class="line"><h2>本地检查</h2>${tag('规则检查 · 无模型调用')}</div>
   ${issues.map(x=>`<p class="warning">${esc(x)}</p>`).join('')||'<p>暂未发现数字、引用、限定词或术语差异。请人工核对语义。</p>'}${matches}`;
 }catch(e){if(seq===adviceSeq)failed(e)}
}
function appendText(a,b){
 return [a,b].filter(Boolean).join('\n\n');
}
async function suggestion(v,reason,id=section){
 const s=elBy(p.sections,id);
 const warnings=await api(ep()+'/check',{zh:v.zh,en:v.en});
 form('对照修订 · '+s.title,`<div class="note">${esc(reason)}</div>
 ${warnings.map(x=>`<div class="warning">${esc(x)}</div>`).join('')}
 ${['zh','en'].map(k=>s[k]===v[k]?'':`<details><summary>查看${k==='zh'?'中文':'英文'}原稿</summary><p class="copy">${esc(s[k]||'原稿为空')}</p></details>`).join('')}
 <div class="pair">${area('zh','中文建议稿',v.zh,10,30000,'',false)}${area('en','English',v.en,10,30000,'',false)}</div>
 <small>可继续编辑建议。取消会保留原稿，采纳后可从版本记录恢复。</small>`,'采纳并保存',async d=>{
    await change('section',{...d,id,reason});section=id;
    if(page!=='polish')page='write';
 },true);
}
function insertResult(e){
 const s=elBy(p.sections,'P5');
 return suggestion({zh:appendText(s.zh,e.zh),en:appendText(s.en,e.en)},'追加实验 '+e.id+' 的描述统计，请复核术语和适用范围。','P5');
}
function cite(id){
 const item=elBy(referenceList(),id);
 const refs=item.exp?`[${item.exp}] [${id}]`:`[${id}]`;
 form('插入引用',`<p>${esc(item.title||item.name)} ${refs}</p><p class="copy">${esc(item.quote||item.zh||item.caption)}</p>
 <label>章节<select name="section">${p.sections.map(s=>opt(s.id,s.title,page==='write'||page==='polish'?section:id[0]==='S'?'P3':'P5')).join('')}</select></label>
 <label>添加到段末<select name="lang"><option value="both">中英两侧</option><option value="zh">中文</option><option value="en">English</option></select></label>`,'插入编号',async d=>{
   const s=elBy(p.sections,d.section);
   const v={zh:s.zh,en:s.en};
   for(const k of Object.keys(v))if(d.lang===k||d.lang==='both')v[k]=(v[k]+' '+refs).trim();
   await change('section',{id:s.id,...v,reason:'插入 '+refs});section=s.id;page='write';
 });
}
function outline(){
 const a=elBy(p.ideas,p.active), e=p.experiments.at(-1), s=sec();
 if(survey()){
   const pieces=[p.question,p.question,'[待补] 检索策略、纳入与排除标准',comparison(),p.sources.filter(x=>x.finding).map(x=>x.finding+' ['+x.id+']').join('\n'), '[待补] 比较研究之间的分歧',p.sources.filter(x=>x.limit).map(x=>x.limit+' ['+x.id+']').join('\n')];
   return suggestion({zh:appendText(s.zh,pieces[p.sections.indexOf(s)]||'[待补] 整理研究矩阵'),en:s.en},'从文献矩阵追加综述框架。');
 }
 const text={
   P1:[p.question,a?.hypothesis?'待验证的假设：'+a.hypothesis:'',e?.zh,'[待补] 结论和范围'],
   P2:[p.question,a?.alternative,'[待补] 研究缺口与贡献'],
   P3:[comparison(),'[待补] 比较方法和证据边界'],
   P4:[a?.plan,e?.note,e?`数据记录 [${e.id}]`:'','[待补] 随机种子与评估协议'],
   P5:[e?.zh||'[待补] 先运行实验'],
   P6:[a?.alternative,'[待补] 比较预测和实际观察，列出其他解释'],
   P7:['[待补] 哪些数据、模型或条件尚未覆盖？',a?.alternative]
 };
 return suggestion({zh:appendText(s.zh,text[s.id].filter(Boolean).join('\n\n')),en:s.en},'从当前项目记录追加中文框架。方括号中的待补内容需要人工完成。');
}
async function editAction(act,id){
 switch(act){
 case 'save':await saveText();return toast('已保存本节');
 case 'chapter':return go(page,id);
 case 'check':await updateEditor();return $('#advice').scrollIntoView({block:'center'});
 case 'outline':return outline();
 case 'insert':return openDialog('引用项目证据',`<div class="stack">${referenceList().map(a=>button(a.id+' · '+(a.title||a.name),'cite','','pick',a.id)).join('')||'<p>请先在文献或实验页添加证据。</p>'}</div>`);
 case 'terms':return form('项目术语表',area('terms','每行一组，中英文用 = 分隔',p.terms,8,4000,'准确率 = accuracy',false),'保存术语',d=>change('terms',d));
 case 'versions':return openDialog('版本记录 · '+sec().title,sec().history.map((v,i)=>`<details><summary>${dt(v.time)} · ${esc(v.reason)} 前</summary><p class="copy">${esc(v.zh)}</p><p class="copy">${esc(v.en)}</p>${button('对照并恢复','restore','clock','',i)}</details>`).reverse().join('')||'<p>首次编辑保存后可在这里找回原稿。</p>');
 case 'restore':return suggestion(sec().history[Number(id)],'恢复历史稿 · 版本 '+(Number(id)+1));
 case 'rule':{
   const [k,r,repl,desc]=rules[Number(id)],v=bodyText();
   v[k]=v[k].replace(r,repl);
   return suggestion(v,'本地规则 · '+desc);
 }
 }
}
