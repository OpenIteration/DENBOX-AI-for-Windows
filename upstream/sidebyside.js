// Comparing models: "Answer again with another model…" asks one other model on this Mac for a new version of an answer,
// without changing the model chosen in Preferences. "Side by side" shows every version of an answer with the model
// that wrote it and how long it took. studio.py runs the request (HARBOR_MODEL); store.py lists the versions.
// Two models can have one name. Then the one who published each is named too.
const modelNamed=(m,list)=>modelName(m)+(list.some(o=>o.key!==m.key&&modelName(o)===modelName(m))?' · '+((m.repo||'').includes('/')?m.repo.split('/')[0]:m.runtime):'')
async function answerWith(id,q,now,key){
 let v;try{v=await hubRefresh()}catch(e){return message(e.message)}
 let can=(v.installed||[]).filter(m=>m.state==='READY'&&m.runtime!=='cloud'),named=can.filter(m=>modelName(m)===now)
 let others=can.filter(m=>key?m.key!==key:named.length>1||modelName(m)!==now)   // an older answer knows only the name: when several have it, none is left out
 if(!others.length)return message('No other model on this Mac is ready to answer. Add one in Preferences, Models: download one, or use a model folder already on this Mac.','Open Models',()=>settings('Model'))
 modalStart('Answer again with')
 el(modal,'p','A new version of this answer, written by the model you pick. The model chosen in Preferences stays as it is; trying this version again asks the same model. You can see the versions side by side afterwards.','muted')
 for(let m of others){
  let b=command(m.kind==='vision'?'image':'cpu',modelNamed(m,can),free(()=>goBack(id,()=>post('ask',{q,replace:id,model:m.key,shown:m.key}))))
  el(b,'small',[gb(m.size),m.runtime==='omlx'?'your installed checkpoint':m.imported?'a folder on this Mac':'downloaded'].join(' · '))
 }
 command('x','Cancel',()=>{});icons()
}
const statLine=s=>[s.first!=null&&'first word after '+s.first+' s',s.tokens!=null&&s.tokens+' tokens',s.speed!=null&&s.speed+' per second',s.read!=null&&'read '+s.read,s.load>0&&'model loaded in '+s.load+' s',s.memory!=null&&'up to '+s.memory+' GB of memory',s.cited&&'cites '+s.cited[1]+' of '+s.cited[0]+' passages'+(s.cited[2]?', '+s.cited[2]+' not as cited':'')].filter(Boolean).join(' · ')
function sideBySide(id){post('versions',{id})}
function sideReceive(v){
 if(!v.answers.length)return message('This answer is no longer there.')
 modalStart('Side by side');modal.classList.add('wide','sidebyside')
 el(modal,'p',v.answers.length+' versions of this answer, oldest first.','muted')
 let grid=el(modal,'div','','sidegrid');grid.style.gridTemplateColumns='repeat('+Math.min(v.answers.length,3)+',minmax(0,1fr))'
 for(let [k,[i,text,s]] of v.answers.entries()){
  let col=el(grid,'section','','sidecol');el(col,'b',(s.model||'Model not recorded')+' · version '+(k+1))
  let line=statLine(s);if(line)el(col,'small',line,'muted')
  let body=el(col,'div','','assistant');renderText(body,text);if(s.sources)knowCites(body,s.sources)
  btn(col,'check','Use this version',free(()=>{modal.close();showVersion(v.id,i)}),'Make version '+(k+1)+' the one shown in the chat')
 }
 command('x','Close',()=>{});icons()
}
// Measuring two models: the same question for both, in turns (bench.py). The page shows the numbers and what disturbed them. It names no winner.
let benchText=''
async function benchOpen(note){
 let v,h;try{h=await hubRefresh();v=await hubAsk('measured')}catch(e){return message(e.message)}
 let can=(h.installed||[]).filter(m=>m.state==='READY'&&['bundled','llama'].includes(m.runtime));benchText=v.running||''
 modalStart('Measure two models');modal.classList.add('wide','sidebyside');modal.dataset.bench=1
 el(modal,'p','Both models get the same question with the same limits, one answer at a time, and take turns in beginning. This measures speed and memory on this Mac, and in one more question whether each statement is given with the right passage. It does not judge the answers otherwise.','muted')
 if(note){let n=el(modal,'p',note,'toolerror');n.setAttribute('role','alert')}
 if(v.running){
  let s=el(modal,'p',v.running,'muted');s.id='benchnow';s.setAttribute('role','status');el(modal,'p','Leave this Mac alone meanwhile: other work disturbs the numbers. No model answers in a chat until it has finished. You can close this window.','muted')
  command('square','Stop measuring',async()=>{try{await hubAsk('measureStop')}catch(e){message(e.message)}})
 }else if(can.length<2)el(modal,'p','This needs two models that are ready and that DENBOX AI runs itself. Models of oMLX, Ollama, LM Studio and cloud providers cannot be measured here.','muted')
 else{
  let row=el(modal,'div','','row'),pick=(label,n)=>{let l=el(row,'label',label+' '),s=el(l,'select');for(let m of can)el(s,'option',modelNamed(m,can)).value=m.key;s.selectedIndex=n;return s},a=pick('First',0),b=pick('Second',1),err=el(modal,'p','','toolerror');err.hidden=true;err.setAttribute('role','alert')
  const start=async quick=>{err.hidden=true;try{await hubAsk('measure',{keys:[a.value,b.value],quick});benchOpen()}catch(e){err.textContent=e.message;err.hidden=false}}
  let go=el(modal,'div','','row');btn(go,'gauge','Measure, 6 rounds',()=>start(false));btn(go,'timer','Quick look, 2 rounds',()=>start(true))
  el(modal,'p','6 rounds take about 15 to 30 minutes, longer with large models, with a pause after every answer. A quick look takes a few minutes and has too few runs for a comparison. It lists the single runs.','muted')
 }
 for(let [n,r] of v.rows.entries())benchShow(n?el(modal,'details','','benchold'):el(modal,'section','','bench'),r,n)
 command('x','Close',()=>{});icons()
}
function benchShow(box,r,n){
 el(box,n?'summary':'h3',r.names.join(' and ')+' · '+r.at.replace('T',' ').replace('Z',' UTC'))
 el(box,'p',r.verdict).dataset.ok=r.ok
 const table=(title,rows)=>{let t=el(box,'table','','benchtable'),h=el(t,'tr');for(let c of [title,...r.names])el(h,'th',c).scope='col';for(let line of rows){let tr=el(t,'tr');for(let [i,c] of line.entries()){let d=el(tr,i?'td':'th',c);if(!i)d.scope='row'}}}
 const answers=(title,texts)=>{let both=el(box,'details');el(both,'summary',title);let grid=el(both,'div','','sidegrid');grid.style.gridTemplateColumns='repeat(2,minmax(0,1fr))';for(let i of [0,1]){let col=el(grid,'section','','sidecol');el(col,'b',r.names[i]);renderText(el(col,'div','','assistant'),texts[i])}}
 if(r.table.length)table('Middle value (lowest to highest)',r.table)
 if(r.given){table('Answering from given passages',r.given.table);el(box,'p',r.given.about,'muted')}
 for(let l of r.lines)el(box,'p',l,'muted')
 let runs=el(box,'details'),list=(el(runs,'summary','All '+r.runs.length+' runs, in order'),el(runs,'ol'));for(let x of r.runs)el(list,'li',[x.name+', '+x.kind,x.numbers,x.marks].filter(Boolean).join(' · ')).dataset.marked=!!x.marks
 answers('The first answer of each',r.texts);if(r.given)answers('The answers from given passages',r.given.texts)
}
function benchReceive(v){
 let open=modal.open&&modal.dataset.bench
 if(v.text){benchText=v.text;let s=document.getElementById('benchnow');if(s)s.textContent=v.text;return}
 benchText='';if(open)benchOpen(v.error);else message(v.error?'Measuring two models: '+v.error:'The measurement of two models has finished.','Show it',()=>benchOpen(v.error))
}
function showVersion(id,target){post('version',{id:target,target})}   // the store checks it answers a message in the open chat
