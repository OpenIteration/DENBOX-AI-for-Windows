// “How this answer was made” (runview.py), the picture of a team at work, and the list of what DENBOX AI can do (toolindex.py). They show what the app recorded and change nothing.
async function runOpen(id){
 let room=current,v;try{v=await labAsk('made',{turn:id,room})}catch(e){return message(e.message)}if(room!==current)return
 modalStart('How this answer was made');modal.classList.add('wide');let b=el(modal,'div','','runbody')
 el(b,'p',v.asked?'A task on this Mac. The facts below were kept with it or are looked up now.':'The facts below were kept with this answer, measured, or are looked up now. What nobody recorded is called not known.','muted')
 if(v.run!=null&&v.mode==='Team'){let r=await agentTry('teamrun',{run:v.run});if(!modal.open||!b.isConnected)return;if(r){runMap(el(b,'div','','runmap'),r);teamShow(b,r)}}
 for(let g of v.groups){el(b,'h3',g.name);let l=el(b,'dl','','runfacts');for(let f of g.rows){el(l,'dt',f.name);let d=el(l,'dd');if(f.value===null)d.className='unknown';el(d,'span',f.value??'Not known.');el(d,'small',f.value===null?f.why:f.how)}}
 let work=el(b,'div','','runengine')
 el(b,'h3','Tools');if(!v.asked)el(b,'p','None. An ordinary answer runs no tool.');else if(!v.tools.length)el(b,'p',v.mode==='Team'?'Roles use no tools. Quotes and sums were checked by the program.':'No step was recorded.');else{let o=el(b,'ol','','runtools');for(let t of v.tools){let i=el(o,'li');el(i,'b',t.tool);if(t.target)i.append(' '+t.target);el(i,'small',' · '+t.state,'muted')}}
 if(v.sources.length){el(b,'h3','Sources');let o=el(b,'ul','','runtools');for(let s of v.sources)el(o,'li',(s.n?'['+s.n+'] ':'')+s.name+(s.place?', '+s.place:''))}
 engineMade(work,el(b,'div','','runengine'),id,room,v)
 let d=el(b,'details');el(d,'summary','What a language model does with a message');let o=el(d,'ol');for(let t of RUN_STEPS)el(o,'li',t)
 el(b,'p','This answer taught the model nothing. Its numbers change only in a training that you start in Model Lab, and then as a new version.','muted')
 labEnd(b,['x','Close',()=>modal.close()])
}
const RUN_STEPS=['The chat, the attached files and, if you asked for it, passages from Knowledge are put together as far as they fit.','They are cut into tokens: short pieces of text, each with a number.','The layers of the model turn those numbers into a score for each token that could come next. What was read already can be kept for the next step, so it is not read again.','One token is chosen, added to the text, and the same begins again until the answer ends, reaches its limit or you press Stop.','In a task the model can ask for a tool. DENBOX AI checks the request, asks you where it must, runs it and gives back the result. The model runs nothing itself.']
workAround('messageMenu',was=>(e,id,a,b,kind,stats)=>{let plain=menu;menu=(e,items)=>plain(e,[...items.slice(0,-2),['route','How this answer was made…',()=>runOpen(id)],...items.slice(-2)]);try{was(e,id,a,b,kind,stats)}finally{menu=plain}})
// ---- one model in the middle, its roles around it. The lit line leads to the role that has the model now. It moves only when the app reports another role: one short light, and then it is still.
function runMap(box,t){
 let n=t.roles.length;if(box.dataset.n!=n){
  box.dataset.n=n;box.replaceChildren();box.setAttribute('aria-hidden','true');let m=el(box,'div','','runmodel');icon(m,'cpu');el(m,'span',t.model?.name||'One model')
  let s=document.createElementNS('http://www.w3.org/2000/svg','svg');s.setAttribute('viewBox','0 0 100 40');s.setAttribute('preserveAspectRatio','none');box.append(s)
  t.roles.forEach((r,i)=>{let x=(i+.5)*100/n,p=document.createElementNS('http://www.w3.org/2000/svg','path');p.setAttribute('d','M50 0C50 22 '+x+' 18 '+x+' 40');s.append(p)})
  let row=el(box,'div','','runroles');for(let r of t.roles){let c=el(row,'div','','runrole');el(c,'b',r.role);el(c,'small');el(c,'span')}icons()
 }
 let paths=box.querySelectorAll(':scope>svg path'),cells=box.querySelectorAll('.runrole'),now=t.roles.findIndex(r=>r.state==='working'||r.state==='waiting'),was=box.dataset.now===undefined?-1:+box.dataset.now
 t.roles.forEach((r,i)=>{let c=cells[i];if(c.dataset.state!==r.state)c.dataset.state=paths[i].dataset.state=r.state;let word=(r.state==='done'?'✓ ':'')+(TEAM_STATE[r.state]||r.state),said=r.state==='done'||r.state==='failed'?r.said||'':'';if(c.children[1].textContent!==word)c.children[1].textContent=word;if(c.children[2].textContent!==said)c.children[2].textContent=said})
 if(now!==was){box.dataset.now=now;if(now>=0&&was>=0)runLight(box,paths[was],paths[now])}
}
const runStill=()=>calm()||document.hidden||!document.hasFocus()||document.body.classList.contains('fl-lite')||matchMedia('(prefers-contrast: more)').matches
function runLight(box,from,to){
 if(runStill()||!box.offsetWidth)return;let s=box.querySelector(':scope>svg')
 box.querySelector('.runlight')?.remove();let d=el(box,'i','','runlight'),r=s.getBoundingClientRect(),o=box.getBoundingClientRect(),w=r.width/100,h=r.height/40;d.style.left=r.left-o.left-4+'px';d.style.top=r.top-o.top-4+'px'
 let pts=[1,.75,.5,.25,0].map(f=>from.getPointAtLength(from.getTotalLength()*f)).concat([.25,.5,.75,1].map(f=>to.getPointAtLength(to.getTotalLength()*f)))
 d.animate(pts.map(q=>({transform:'translate('+q.x*w+'px,'+q.y*h+'px)'})),{duration:240,easing:'cubic-bezier(.2,.7,.2,1)'}).onfinish=()=>d.remove()
}
workAround('teamRoles',was=>(line,t)=>{
 was(line,t);let map=line.parentElement?.querySelector('.runmap'),b=line.parentElement?.querySelector('.runtoggle');if(!line.parentElement)return
 if(!b){b=btn(line.parentElement,'route','View run',()=>{teamUI.map=!teamUI.map;teamRoles(line,line.runLast)});b.classList.add('runtoggle');line.before(b);icons()}
 line.runLast=t;b.setAttribute('aria-expanded',!!teamUI.map);if(teamUI.map){if(!map)map=el(line.parentElement,'div','','runmap');runMap(map,t)}else map?.remove()
})
// ---- what DENBOX AI can do. A list to look things up in: nothing is run from here
async function runTools(){
 let b=labStart('What DENBOX AI can do',true);el(b,'p','The tools a model can ask for in a task, and the places of this app. Looking here runs nothing and allows nothing.','muted')
 let i=el(b,'input');i.type='search';i.placeholder='For example: read a file';i.setAttribute('aria-label','Look for a tool or a place');let out=el(b,'div','','runfound');out.setAttribute('role','status');let last=0
 let look=async()=>{let n=++last,v;try{v=await labAsk('tools',{text:i.value})}catch(e){return labSay(e.message)}if(n!==last||!out.isConnected)return;out.replaceChildren();if(!v.found.length)return void el(out,'p',i.value.trim()?'Nothing fits these words.':v.count+' entries. Write what you look for.','muted')
  for(let t of v.found){let d=el(out,'details'),s=el(d,'summary');el(s,'b',t.kind==='tool'?t.id:t.name);s.append(' '+t.about);let l=el(d,'dl','','runfacts');for(let [k,x] of [['Used in',t.kind==='tool'?t.modes.join(', ')||'any task':'this app, by you'],['Inputs',t.kind==='tool'?t.inputs.join(', ')||'none':null],['Does',t.effect],['Internet',t.network],['Needs',t.grant||'nothing more'],['Now',t.why||'can be used']])if(x!==null){el(l,'dt',k);el(l,'dd',x==='none'?(k==='Does'?'reads only':'none'):x)}}}
 i.oninput=()=>{clearTimeout(i.wait);i.wait=setTimeout(look,150)};icons();await look();i.focus()
}
workAround('labHome',was=>v=>{was(v);let b=modal.querySelector('.labbody');if(b){let r=el(b,'div','','row');btn(r,'wrench','What DENBOX AI can do',()=>runTools());let end=b.querySelector('.computefoot');if(end)end.before(r);icons()}})
workAround('extraCommands',was=>()=>{command('wrench','What DENBOX AI can do: tools and places',()=>setTimeout(runTools));was()})
