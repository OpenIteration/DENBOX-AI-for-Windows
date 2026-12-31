// Team: one AI model in two to four roles, one after the other (team.py). It is chosen like the other tasks and runs in their place, so Stop, Pause, the steps and the report are theirs.
// Nothing is worked out here: what a team may do, its roles, budget and evidence come from the app, and what is drawn while it works are the states it reports.
AGENT_FOR.Team=['users','Team','What should the team do?','One AI model works in several roles on this Mac, one after the other. It only reads. You see the plan before it starts.'];AWAY.push('Team')
Object.assign(STEP,{team_plan:['list-checks','Planner: made the plan','Planner: planning'],team_find:['text-search','Researcher: looked for evidence','Researcher: looking for evidence'],team_write:['pen-line','Writer: wrote a draft','Writer: writing'],team_repair:['wrench','Writer: repaired the draft','Writer: repairing the draft'],team_check:['clipboard-check','Reviewer: checked the draft','Reviewer: checking the draft'],team_end:['clipboard-list','Kept the record','Keeping the record']})
const TEAM_ABOUT={Planner:'splits the task into a few steps',Researcher:'copies evidence from your sources',Writer:'writes the answer from that evidence',Reviewer:'checks it, and the program recalculates the sums'},TEAM_SIZES=[[4,'4 roles: Planner, Researcher, Writer, Reviewer'],[3,'3 roles: Researcher, Writer, Reviewer'],[2,'2 roles: Writer, who also plans, and Reviewer']]
const TEAM_STATE={queued:'queued',working:'working',waiting:'waiting for approval',done:'complete',stopped:'stopped',failed:'failed'},TEAM_END={partial:'not everything is settled',stopped:'stopped',failed:'could not finish',interrupted:'interrupted'},teamUI={seats:4,knowledge:false,said:'',room:null}
const teamPick=()=>pickAgent('Team'),teamCount=(n,one)=>n.toLocaleString('en-US')+' '+one+(n===1?'':'s')
workAround('agentMenu',was=>e=>{let plain=menu;menu=(e,items)=>plain(e,[...items.slice(0,2),['users','Team',teamPick],...items.slice(2)]);try{was(e)}finally{menu=plain}})
workAround('extraCommands',was=>()=>{command('users','Team: one model in several roles',()=>setTimeout(teamPick));was()})
workAround('pickAgent',was=>mode=>{
 was(mode);if(agentFor!=='Team')return;if(teamUI.room!==current)Object.assign(teamUI,{room:current,seats:4,knowledge:false});let a=$('agentfor'),r=route?.coding;for(let n of a.querySelectorAll('.farnote'))n.remove();if(r?.why)el(a.querySelector('span'),'span',' '+r.name+' cannot do this now: '+r.why,'farnote')
 let row=document.createElement('div');row.className='teamset';let s=el(row,'select');s.setAttribute('aria-label','Size of the team');for(let [n,t] of TEAM_SIZES)el(s,'option',t).value=n;s.value=teamUI.seats;s.onchange=()=>teamUI.seats=+s.value
 let l=el(row,'label'),c=el(l,'input');c.type='checkbox';c.checked=teamUI.knowledge;c.onchange=()=>teamUI.knowledge=c.checked;l.append(' Use Knowledge');a.querySelector('button:last-child').before(row)
})
workAround('agentSend',was=>async()=>{if(agentFor!=='Team')return was();let text=q.value.trim();if(!text)return message('Write what the team should do');if(await workModel())return;teamAsk(text)})
// The card before a team starts. Whatever changes afterwards makes the app refuse the start, so what stands here is what happens.
async function teamAsk(task){
 let room=current,v;try{v=await askAgent('teamview',{task,seats:teamUI.seats,knowledge:teamUI.knowledge,room})}catch(e){return failure(e)}
 if(room!==current||agentFor!=='Team')return
 modalStart('Start this team?');modal.classList.add('wide');let b=el(modal,'div','','teamcard');el(b,'p',v.task,'teamtask')
 let part=(name,...lines)=>{el(b,'h3',name);for(let l of lines)el(b,'p',l)}
 part('One model for all roles',v.model.name+(v.model.edition?' · edition '+String(v.model.edition).slice(0,12):'')+'. It is loaded once. The roles take turns, so this is not faster than one answer.')
 el(b,'h3','Roles');let list=el(b,'ol','','teamroles');for(let r of v.roles){let i=el(list,'li');el(i,'b',r.role);i.append(' '+TEAM_ABOUT[r.role]+'. ');el(i,'small','At most '+teamCount(r.share,'token'),'muted')}
 part('What they may read','Your task'+(v.files.length?', '+v.files.map(f=>'“'+f.name+'”').join(', '):'')+(v.knowledge?', and what Knowledge finds for it in your '+teamCount(v.docs,'document'):'')+'.'+(teamUI.knowledge&&!v.docs?' Knowledge has no documents.':''))
 part('What they cannot do','Go on the web, change files, run programs, send anything or start other roles. The calculator belongs to the program, not to a role.')
 part('Limits','At most '+v.limits.calls+' requests, '+teamCount(v.limits.made,'token')+' written, '+teamCount(v.limits.read,'token')+' read and '+v.limits.seconds/60+' minutes. The draft is repaired once at most. Stop ends everything at once.')
 el(b,'p','The reviewer is the same AI model as the writer, so its yes is no proof. Quotes and sums are checked by the program.','muted')
 if(v.why){let p=el(b,'p',v.why,'toolerror');p.setAttribute('role','alert')}
 let end=el(b,'div','','row computefoot');el(end,'div','','grow');btn(end,null,'Cancel',()=>modal.close());let go_=btn(end,'play','Start the team',async()=>{
  go_.disabled=true;modal.close();if(await agentStart('start',{task,mode:'Team',seats:v.seats,knowledge:v.knowledge,mark:v.mark})){clearTimeout(draftTimer);draftSave=null;pickAgent('');if(q.value.trim()===task){q.value='';q.style.height='auto'}composer()}
 });go_.className='primary';go_.disabled=!!v.why;icons();(go_.disabled?end.querySelector('button'):go_).focus()
}
// ---- while it works: one line with the roles. A role changes its look only when the app reports another state for it
workAround('guardInto',was=>(box,v)=>{
 if(v?.mode!=='Team'){if(box.classList.contains('team')){box.classList.remove('team');box.replaceChildren();box.dataset.is=''}return was(box,v)}
 let t=v.team,is='team'+v.id+(v.paused?'paused':'on'),says=(v.paused?'Paused. Nothing goes on until you press Continue.':'Team · '+t.used.calls+' of at most '+t.limits.calls+' requests');box.hidden=false
 if(box.dataset.is!==is){
  let had=box.contains(document.activeElement);box.dataset.is=is;box.classList.add('team');box.replaceChildren();icon(box,v.paused?'circle-pause':'users');el(box,'span','','grow');let b=btn(box,v.paused?'play':'pause',v.paused?'Continue':'Pause',()=>agentTry('pause',{on:!v.paused}));teamRoles(el(box,'div','','teamline'),t);icons();if(had)b.focus({preventScroll:true})
 }else teamRoles(box.querySelector('.teamline'),t)
 let s=box.querySelector('.grow');if(s.textContent!==says)s.textContent=says
})
function teamRoles(line,t){
 line.setAttribute('role','list');line.setAttribute('aria-label','Roles');t.roles.forEach((r,i)=>{
  let c=line.children[i];if(!c){c=el(line,'span','','teamrole');c.setAttribute('role','listitem');el(c,'b',r.role);el(c,'small')}
  let word=TEAM_STATE[r.state]||r.state;if(c.dataset.state!==r.state){c.dataset.state=r.state;c.lastChild.textContent=' '+word}c.title=r.said||TEAM_ABOUT[r.role]
 })
}
workAround('chatLive',was=>()=>{was();let v=agentUI.live;if(v?.turn&&v.mode==='Team'){let t=modelLabel(),n=$('statusText');if(n.textContent!==t)n.textContent=t;let says=v.paused?'Paused':v.status;if(teamUI.said!==says){teamUI.said=says;announceText(says)}}})
// ---- afterwards: who did what, with which evidence and what it took
workAround('agentTurn',was=>(section,answer,stats)=>{
 let info=null;try{info=JSON.parse(stats)}catch{}
 if(info?.mode!=='Team')return was(section,answer,stats);if(answer===null||!info.state)return
 let state=info.state==='partly'?'partial':info.state,d=el(section,'details','','agentsteps teamdone');el(d,'summary','Team'+(TEAM_END[state]?' · '+TEAM_END[state]:' · complete')+' · roles, sources and what it took')
 d.ontoggle=async()=>{if(!d.open||d.dataset.done)return;d.dataset.done=1;let r=await agentTry('teamrun',{run:info.run});if(!r){let old=await agentTry('run',{run:info.run});if(!old)return void el(d,'p','The record of this team is no longer there.','muted');agentSteps(d,old.steps,true);return icons()}teamShow(d,r);icons()}
 if(['stopped','failed','interrupted'].includes(info.state)){let row=el(section,'div','','teammore');btn(row,'step-forward','Continue this task',async()=>{if(busy)return message('Finish or stop the current task first');await agentStart('start',{task:'',mode:'Team',resume:info.run})},'Goes on where it ended, with the same model only');let tools=section.querySelector(':scope>.tools');if(tools)tools.before(row)}
})
function teamShow(box,r){
 let b=el(box,'div','','teamrecord'),u=r.used;el(b,'p',r.model.name+' in '+r.roles.length+' roles · '+u.calls+' of '+r.limits.calls+' requests · '+teamCount(u.read,'token')+' read, '+teamCount(u.made,'token')+' written · '+Math.round(u.seconds)+' s'+(u.loads?' · loaded '+(u.loads===1?'once':u.loads+' times'):''))
 for(let o of r.roles){let d=el(b,'details'),h=el(d,'summary');el(h,'b',o.role);h.append(' '+(TEAM_STATE[o.state]||o.state)+' · '+o.took+' s');el(d,'p',o.said||'Did not get its turn.');el(d,'small',teamCount(o.read,'token')+' read, '+teamCount(o.made,'token')+' of at most '+o.share.toLocaleString('en-US')+' written','muted');let t=r.tasks.filter(t=>t.role===o.role);for(let x of t)el(d,'small',x.id+': '+x.makes+(x.needs.length?' (after '+x.needs.join(', ')+')':''),'muted')}
 if(r.quotes.length){let d=el(b,'details');el(d,'summary','Evidence · '+teamCount(r.quotes.length,'quote'));for(let e of r.quotes){let p=el(d,'p');el(p,'b',e.id+' ');p.append('“'+e.quote+'” ');el(p,'small',e.source,'muted')}}
 let sums=r.receipts.filter(x=>x.action==='calculate');if(sums.length){let d=el(b,'details');el(d,'summary','Calculated by the program · '+teamCount(sums.length,'sum'));for(let s of sums)el(d,'p',s.how+' = '+s.value+(s.said===s.value?'':' · the draft said '+s.said))}
 el(b,'small',r.by==='the Planner'?'The plan is the Planner’s. The program checked it before anything was done.':'The usual order was used: '+r.tasks.map(t=>t.role).join(', ')+'.','muted')
}
