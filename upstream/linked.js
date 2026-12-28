// Projects with linked documents (Make something). The page shows what linked.py sends and asks for one change at a time; it works out no value itself.
const linkedUI=(()=>{
 const NAMES={invitation:'Invitation',budget:'Budget',slides:'Slides'},TABS=['Sources','Invitation','Budget','Slides','History'],HOW={per_head:'per person',once:'once'}
 // a kind of file is offered when the app says that it can make it
 const SAVE={invitation:[['invitation.docx','Save as Word'],['invitation.pdf','Save as PDF'],['invitation.html','Save as web page']],budget:[['budget.xlsx','Save as Excel'],['budget.pdf','Save as PDF']],slides:[['slides.pptx','Save as PowerPoint'],['slides.pdf','Save as PDF']]}
 let sentData=null,unsaved={},want=null,proofFrom=null,reviewFrom=null,chips=0,room=null,projects=[],v=null,shown=false,tab='Invitation',busy='',checks=[],pend={},answers={},review=null,compared=null,proof=null,changed=new Set,waiting=null,queue=[],from=null,showLine=null,was=null,turn=0
 let how={},barOpen=false,looksOpen=false,saving=null,saveNote=null,from3d=null   // how: the way a cost is paid, chosen and not reviewed yet. barOpen: the values are unfolded
 // Room for the look and the values beside the page; without it they are folded
 const roomy=()=>innerWidth>=1000&&innerHeight>=560
 const scrolled={}
 const box=$('linked'),bar=$('linkedbar')
 const send=(op,data,base,id=v?.project)=>post('linked',{op,...(id?{id}:{}),...(base?{base}:{}),...(data?{data:JSON.stringify(data)}:{})})
 // A change names the revision it was made for. The next one waits for the answer to the one before, so that it is not refused as out of date.
 function change(op,data){if(!v)return;if(waiting)return queue.push([op,data]);waiting=op;sentData=data;send(op,data,v.rev)}
 function answered(){waiting=null;while(queue.length&&!waiting){let next=queue.shift();typeof next==='function'?next():change(...next)}}
 const after=work=>waiting?queue.push(work):work()   // what needs the revision that the changes before it make
 // What the documents showed before, oldest first, each named by what changed in it: {title, project, rev, versions:[{name, rev, at, view}]}. Asked for when somebody looks at the history or the story.
 let before=null,asks=[],pastAt=null,pastKind='',stack=null
 const past=id=>new Promise(yes=>{asks.push({id,yes});send('versions',null,0,id)})
 function namedVersions(x){
  let list=x.list.map((r,i)=>{
   let old=x.list[i-1]?.view,f=old&&r.view.fields.find(f=>f.origin!=='computed'&&old.fields.some(o=>o.id===f.id&&o.text!==f.text)),look=old&&JSON.stringify(old.artifacts.map(a=>a.style))!==JSON.stringify(r.view.artifacts.map(a=>a.style))
   let name=r.label||(r.kind==='restore'?'Restored':f?f.label+' '+(f.text??'removed'):!old?r.kind==='create'?'First version':'Earlier':look?'New look':r.kind==='branch'?'New branch':'New words');return{name:name.length>26?name.slice(0,25).trimEnd()+'…':name,rev:r.rev,at:r.at,view:r.view}})
  return{title:x.title,project:x.project,rev:x.rev,branch:x.branch,sources:list.at(-1)?.view.sources.filter(s=>!s.removed)||[],versions:list}
 }
 const forget=()=>{waiting=null;before=null;pastAt=null;stack?.view.close();stack=null;queue=[];pend={};how={};answers={};unsaved={};saving=saveNote=from3d=null;barOpen=looksOpen=false;want=null;review=compared=proof=showLine=null;checks=[];changed=new Set;for(let k in scrolled)delete scrolled[k]}
 const fact=i=>v.fields.find(f=>f.id===i)

 // ---- the message box ----
 function attach(){
  bar.replaceChildren();let usable=staged.filter(c=>['text','office','pdf'].includes(c.kind))
  if(busy){icon(bar,'loader-circle');el(bar,'span',busy+'…','clip');btn(bar,null,'Stop',()=>send('stop',null,0,0))}
  else if(usable.length&&!caseOf(current)){let b=btn(bar,'wand-sparkles','Make something',()=>send('start',{request:q.value,staged:usable.map(c=>c.id)},0,0),'Make an invitation, a budget and slides from the attached files');b.id='linkedmake'
   // Pressed before every file is read, it would leave one out without a word
   let mine=preparing.filter(p=>p.room===current);if(mine.length){b.disabled=true;b.title=mine.some(p=>p.error)?'Remove or retry the attachment that could not be prepared':'Wait until every file is read'}}
  if(projects.length&&!caseOf(current)){let b=btn(bar,'files','Project',e=>projects.length===1?openProject(projects[0].id):menu(e,projects.map(p=>['files',p.title,()=>openProject(p.id)])),'Open the project of this chat');b.id='linkedopen'}
  bar.hidden=!bar.children.length;icons()
 }
 function openProject(id){send('open',null,0,id);openWant=id}
 let openWant=null,openTab=null,asking=null   // openTab: the document to show first. asking: words that the 3D workspace proposes, {words, yes}
 const NAMES_=kind=>TABS.includes(NAMES[kind])?NAMES[kind]:'Invitation'
 // For the 3D workspace, which stays open behind the project
 function openAt(id,kind){settled(false);openTab=NAMES_(kind);openProject(id)}
 // Words for lines of the documents, [{artifact, block, text}]. They go through the review like any other change. True when they were applied, false when not.
 function propose(id,words){settled(false);return new Promise(yes=>{asking={words,yes};openTab=NAMES_(words[0]?.artifact);openProject(id)})}
 function settled(ok){let a=asking;asking=null;a?.yes(ok);return!!a}
 // What has to change so that a line reads `text`. A value in the line that got another one is changed as a value, so that everything that follows from it follows.
 function worded({artifact,block,text}){
  let b=v.artifacts.find(a=>a.kind===artifact)?.blocks.find(b=>b.block===block);text=String(text).replace(/\s+/g,' ').trim()
  if(!b||!b.parts)throw Error('This line is no longer in the document.');if(b.pinned)throw Error('This line is pinned. Unpin it to change it.')
  let all=b.runs.map(r=>r.text).join('');if(all.trim()===text)return[]
  for(let i=0,at=0;i<b.runs.length;at+=b.runs[i++].text.length){let r=b.runs[i];if(!r.field)continue
   let before=all.slice(0,at).trimStart(),after=all.slice(at+r.text.length).trimEnd(),to=text.slice(before.length,text.length-after.length).trim();if(text.length<before.length+after.length||!text.startsWith(before)||!text.endsWith(after)||!to)continue
   let f=fact(r.field);if(!f||f.origin==='computed')throw Error('“'+(f?.label||r.text)+'” is worked out from other values. Change those.');return[{kind:'set',id:r.field,value:to}]}
  let parts=[],from=0;b.runs.forEach((r,n)=>{if(!r.field)return;let k=text.indexOf(r.text,from);if(k<0)throw Error('“'+r.text+'” in this line comes from the values of the project. Change it there, or keep it in the line.');if(k>from)parts.push({t:text.slice(from,k)});parts.push({f:r.field,as:b.parts[n].as});from=k+r.text.length});if(from<text.length)parts.push({t:text.slice(from)})
  return[{kind:'edit_block',block,parts}]
 }
 function roomIs(){if(current===room)return;room=current;close(false,true);v=null;forget();projects=[];openWant=openTab=null;settled(false);send('list',null,0,0)}

 // ---- what the app answers ----
 function receive(x){
  if(x.error&&!waiting){let a=asks;asks=[];for(let w of a)w.yes(null)}
  if(x.versions&&x.versions.room===current){let p=namedVersions(x.versions);asks=asks.filter(w=>w.id!==p.project||w.yes(p));if(p.project===v?.project&&p.rev===v.rev)before=p;if(!shown||tab!=='History'&&!compared)return}
  if(x.error){if(x.error.kind==='conflict')review=null;for(let c of sentData?.changes||[])if(waiting==='apply'&&c.kind==='edit_block')unsaved[c.block]=c.parts;let lost=queue.some(w=>typeof w==='function');if(!waiting&&saving&&Date.now()-saving.at<60000)saveNote={kind:saving.kind,text:x.error.message};saving=null;waiting=null;queue=[];message(x.error.message+(lost?' The file was not saved.':''));openWant=null;if(settled(false))close()}   // first: what waited was made for what is gone
  if('busy' in x){busy=x.busy||'';attach()}
  if(x.list&&x.list.room===current){projects=x.list.projects;if(v&&!projects.some(p=>p.id===v.project)){close();v=null;forget()}attach()}
  if(x.checkpoints&&x.checkpoints.project===v?.project)checks=x.checkpoints.list
  if(x.view&&x.view.room===current)take(x.view,x.started)
  if(x.preview&&x.preview.project===v?.project){review=Object.assign(x.preview,{changes:waitingChanges,only:waitingOnly,checked:new Set(x.preview.artifacts.map(a=>a.id).filter(i=>!waitingOnly||i===waitingOnly))});want='reviewhead';delete scrolled.review;announceText('Review before you apply.');answered()}
  if(x.evidence&&x.evidence.project===v?.project){proof=x.evidence;want='proofclose';announceText('Evidence for '+proof.label+'.')}
  if(x.compare&&x.compare.project===v?.project){compared=x.compare;delete scrolled.compare}
  if(shown)render()
  if(was&&shown&&!review){let old=was,at=[...changed].find(i=>fact(i)?.origin!=='computed'),find=k=>()=>box.querySelector('[data-k="'+k+'"]'),body=box.querySelector('.lbody'),chips_=[...body.querySelectorAll('.lchip.changed')],view=body.getBoundingClientRect(),inView=n=>{let r=n.getBoundingClientRect();return r.bottom>view.top&&r.top<view.bottom}
   if(chips_.length&&!chips_.some(inView))chips_[0].scrollIntoView({block:'center'})   // the change itself is what one wants to see
   if(flow.quiet())box.querySelector('.lbody').prepend(flow.changes(null,[...changed].map(i=>[fact(i).label,old.get(i),fact(i).text])))
   flow.wave(()=>{let f=find('fact'+at)();return f?.offsetParent?f:find('values')()},chips_.map(n=>({el:find(n.dataset.k),before:old.get(n.dataset.field)})))}
  was=null
 }
 function take(next,started){
  let same=v&&v.project===next.project
  if(!same&&!started&&next.project!==openWant)return
  if(!same){forget();tab='Invitation'}
  let wanted=next.project===openWant,before=same?new Map(v.fields.map(f=>[f.id,f.text])):null,moved=same&&(v.rev!==next.rev||v.branch!==next.branch)
  v=next;openWant=null;if(wanted&&openTab){tab=openTab;openTab=null}
  let applied=waiting==='apply'&&asking?.sent
  if(!projects.some(p=>p.id===v.project)){projects=[{id:v.project,title:v.title},...projects];attach()}
  if(moved){changed=new Set(v.fields.filter(f=>before.has(f.id)&&before.get(f.id)!==f.text).map(f=>f.id));was=changed.size?before:null;review=compared=proof=null
   saveNote=null;if(['restore','adopt'].includes(waiting)){pend={};how={};answers={};unsaved={}}
   if(waiting==='form')answers={}
   announceText(changed.size?changed.size+(changed.size===1?' value changed.':' values changed.'):'The project was updated.')
   before=null;if(tab==='History'){send('checkpoints');send('versions')}}
  // what was typed is let go only when the app has taken it
  if(['apply','form','branch'].includes(waiting))for(let c of sentData?.changes||[]){if(c.id){delete pend[c.id];delete how[c.id]}if(['edit_block','remove_block'].includes(c.kind))delete unsaved[c.block];if(c.kind==='add_block'&&c.parts[0].t===answers.newline?.trim())delete answers.newline;if(c.kind==='cost'&&!c.id)for(let k of['costname','costhow','costamount'])delete answers[k]}
  if(waiting==='restore')message('Restored.');if(waiting==='checkpoint')message('Checkpoint saved.')
  if(waiting&&waiting!=='preview')answered()
  if(applied){settled(true);close();return}
  if(!shown&&(started||wanted||!same))open_()
  if(wanted&&asking)try{let changes=asking.words.flatMap(worded);if(changes.length)look(changes);else{settled(true);close()}}catch(e){message(e.message);settled(false);close()}
 }

 // ---- the workspace ----
 const behind_=()=>['side','codepane','agentpane','right','scene'].map($).concat(document.querySelector('main'));let held_=[]
 function open_(){shown=true;from=document.activeElement;box.hidden=false;box.style.display='';held_=behind_().map(p=>[p,p.inert]);for(let [p] of held_)p.inert=true;let aim=want;render();flow.room(box,true,{from:door()});(aim&&box.querySelector('[data-k="'+aim+'"]')||box.querySelector('[role=tab][aria-selected=true]'))?.focus()}
 // Opened from the 3D workspace it comes out of what was pressed there
 const door=()=>from?.isConnected&&$('scene').contains(from)?from:$('linkedopen')
 // now: without the movement, when another chat is shown
 function close(back=true,now=false){if(!shown)return;commitLines();keepPlace();shown=false;flow.thread(null);box.hidden=true;box.style.setProperty('display','flex','important');flow.room(box,false,{from:door(),now,then:()=>{box.style.display='';box.replaceChildren()}});   // closed for the page at once; only its picture still goes
  for(let [p,was] of held_)p.inert=was;review=compared=proof=null;settled(false);if(!back)return;if(from?.isConnected&&!from.closest('[inert]'))from.focus();else if(!$('scene').hidden)sceneUI.focus();else q.focus()}
 const seat=()=>review?'review':compared?'compare':tab,keepPlace=()=>{let body=box.querySelector('.lbody');if(body)scrolled[body.dataset.seat]=body.scrollTop}
 function go_(name){keepPlace();commitLines();turn=Math.sign(TABS.indexOf(name)-TABS.indexOf(tab));tab=name;compared=proof=null;if(name==='History'){send('checkpoints');if(before?.rev!==v.rev)send('versions')}render();turn=0;box.querySelector('[role=tab][aria-selected=true]')?.focus()}
 // The place of the caret in a line, a value counting as one letter: the line is drawn anew when it was saved, and the writing goes on
 const long=n=>n.dataset?.as?1:n.textContent.length
 function caretIn(line){
  let s=getSelection();if(!s.rangeCount||!line.contains(s.anchorNode)||!line.contains(s.focusNode))return null
  const at=(node,off)=>{let n=0,all=[...line.childNodes];if(node===line)return all.slice(0,off).reduce((k,c)=>k+long(c),0);for(let c of all){if(c===node)return n+off;if(c.contains(node))return n;n+=long(c)}return n}
  return[at(s.anchorNode,s.anchorOffset),at(s.focusNode,s.focusOffset)]
 }
 function caretTo(line,place){
  const at=n=>{let all=[...line.childNodes];for(let i=0;i<all.length;i++){let c=all[i],m=long(c);if(c.dataset?.as){if(!n)return[line,i]}else if(n<=m)return[c.nodeType===3?c:line,c.nodeType===3?n:i];n-=m}return[line,all.length]}
  getSelection().setBaseAndExtent(...at(place[0]),...at(place[1]))
 }
 function key(node,k){node.dataset.k=k;return node}
 let drawnWide=null
 // One point of the file, in pixels of the page as it is shown. It is measured, because WebKit counts the zoom of the window twice in a font size that is made from cqw. Measured until it stays: a scroll bar can come or go with the size of the letters.
 const measure=page=>{for(let n=0,w=page.clientWidth,was=0;w&&w!==was&&n<3;n++,was=w,w=page.clientWidth)page.style.setProperty('--pt',w/(page.classList.contains('lslide')?960:595)+'px')},widths=new ResizeObserver(list=>{for(let {target} of list)if(target.isConnected)measure(target);else widths.unobserve(target)})
 function render(){
  if(!shown||!v)return
  drawnWide=roomy()
  // what has the keyboard keeps it, and a line that is being typed in stays as it is
  let at=document.activeElement,held=box.contains(at)?at.dataset.k:null,caret=held&&at.tagName==='INPUT'&&at.type==='text'?[at.selectionStart,at.selectionEnd]:null
  let line=held&&at.classList.contains('lline')&&JSON.stringify(partsOf(at))!==at.dataset.orig?at:null,sel=null,blur=line?.onblur,place=held&&!line&&at.isContentEditable?caretIn(at):null
  if(line)line.onblur=null   // taking it out of the page for a moment is not leaving it
  if(line){let s=getSelection();if(s.rangeCount)sel=[s.anchorNode,s.anchorOffset,s.focusNode,s.focusOffset]}
  keepPlace();let body
  let done=flow.keep(box);box.replaceChildren();chips=0
  let head=el(box,'header');el(head,'strong',v.title,'clip')
  if(v.branches.length>1){let s=key(el(head,'select'),'branch');s.setAttribute('aria-label','Branch');for(let b of v.branches)el(s,'option',b.name).value=b.id;s.value=v.branch;s.onchange=()=>{pend={};send('switch',{branch:+s.value})}}
  el(head,'div','','grow')
  key(btn(head,'git-branch','What if',whatIf,'Try other values on a branch of the project'),'whatif')
  if(sceneUI.offered())key(btn(head,'play','Play the story',()=>{commitLines();sceneUI.story(v.project)},'How this project came about, as a short film'),'story')
  key(btn(head,'undo-2','',undo,'Undo'),'undo').disabled=!v.canUndo&&!typedValues()
  key(btn(head,'redo-2','',()=>change('redo'),'Redo'),'redo').disabled=!v.canRedo
  key(btn(head,'x','',()=>close(),'Close the project'),'close')
  let tabs=el(box,'div','','ltabs');tabs.setAttribute('role','tablist')
  for(let name of TABS){let a=v.artifacts.find(a=>NAMES[a.kind]===name),b=key(btn(tabs,null,name+(a?.outOfDate?' · Out of date':''),()=>go_(name)),'tab'+name);b.setAttribute('role','tab');b.setAttribute('aria-selected',tab===name)
   b.onkeydown=e=>{let n={ArrowRight:1,ArrowLeft:-1}[e.key];if(n){e.preventDefault();go_(TABS[(TABS.indexOf(name)+n+TABS.length)%TABS.length])}}}
  let mid=el(box,'div','','lmid');body=el(mid,'div','','lbody');body.dataset.tab=tab;body.dataset.seat=seat();Object.assign(body.dataset,{fl:'body '+(review?'review':compared?'compare':tab),flin:'swap',fldir:turn,flat:'centre'});body.setAttribute('role','tabpanel');body.setAttribute('aria-label',tab)
  if(review)reviewPanel(body)
  else if(compared)comparePanel(body)
  else{if(v.form.length||v.needsCosts)formPanel(body)
   if(tab==='Sources')sourcesTab(body);else if(tab==='History')historyTab(body);else documentTab(body,v.artifacts.find(a=>NAMES[a.kind]===tab))}
  if(proof)proofPanel(mid)
  if(!review&&!compared&&tab!=='History')editBar(roomy()&&barOpen&&!proof?mid:box)
  mid.classList.toggle('proofed',!!proof);icons();for(let n=0;n<2;n++)for(let page of box.querySelectorAll('.llook')){measure(page);widths.observe(page)}body.scrollTop=scrolled[seat()]||0
  if(line){let fresh=box.querySelector('[data-k="'+held+'"]');if(fresh){fresh.replaceWith(line);line.focus();line.onblur=blur;if(sel)getSelection().setBaseAndExtent(...sel)}}
  else if(held){let again=box.querySelector('[data-k="'+held+'"]');if(again&&!again.disabled){again.focus();if(caret)again.setSelectionRange(...caret);if(place&&again.isContentEditable)caretTo(again,place)}else box.querySelector('[role=tab][aria-selected=true]')?.focus()}
  else if(!modal.open&&document.activeElement===document.body)box.querySelector('[role=tab][aria-selected=true]')?.focus()
  if(want){let w=box.querySelector('[data-k="'+want+'"]');want=null;if(w&&!w.disabled)w.focus();else box.querySelector('[role=tab][aria-selected=true]')?.focus()}
  if(showLine){box.querySelector('.lsource .lhit')?.scrollIntoView({block:'center'});showLine=null}
  let c=proof&&proofFrom;if(c)box.querySelector('.lbody [data-k="'+c+'"]')?.scrollIntoView({block:'nearest'})
  flow.ink(tabs,'linked');done();flow.thread(c&&innerWidth>900&&(()=>box.querySelector('.lbody [data-k="'+c+'"]')),()=>box.querySelector('.lproof .lfrom'))
 }
 function chip(p,i,text,gap){
  let f=fact(i),b=el(p,'button',text,'lchip'+(gap?' gap':'')+(STRONG.includes(f?.role)?' value':'')+(changed.has(i)&&text===f?.text?' changed':''));b.type='button';key(b,'chip'+i+'-'+chips++);b.contentEditable='false';b.dataset.field=i;b.title='Where “'+(f?.label||'this value')+'” comes from';b.onclick=e=>{e.preventDefault();commitLines();proofFrom=b.dataset.k;send('evidence',{id:i})};return b
 }
 const runs=(p,list)=>{for(let r of list)if(r.field)chip(p,r.field,r.text,r.gap);else p.append(r.text)}
 function partsOf(line){
  let out=[],text=t=>{t=t.replace(/[\r\n]+/g,' ');if(!t)return;let last=out.at(-1);if(last&&'t' in last)last.t+=t;else out.push({t})}
  for(let n of line.childNodes)if(n.dataset?.as)out.push({f:n.dataset.field,as:n.dataset.as});else text(n.textContent)
  return out
 }
 function commitLine(line){let parts=partsOf(line),now=JSON.stringify(parts);if(now===line.dataset.orig)return;line.dataset.orig=now;change('apply',{changes:[{kind:'edit_block',block:line.dataset.block,parts}],accept:[]})}
 function commitLines(){if(shown)for(let line of box.querySelectorAll('.lline[contenteditable]'))commitLine(line)}
 const RTL=/^[^\p{L}]*[\p{Script=Arabic}\p{Script=Hebrew}\p{Script=Syriac}\p{Script=Thaana}]/u
 // The title is one value of the project. In its own line it is typed like any other text
 const titled=b=>b.parts?.length===1&&b.parts[0].f&&fact(b.parts[0].f)?.role==='title'&&!b.runs[0].gap
 const removeLine=b=>{delete unsaved[b.block];change('apply',{changes:[{kind:'remove_block',block:b.block}],accept:[]})}
 function block(p,b){
  let row=el(p,'div','','lrow'),line=key(el(row,'div','','lline '+b.role),'line'+b.block);line.dataset.block=b.block
  let typed=unsaved[b.block]   // a line that was refused stays as it was typed
  if(typed)for(let part of typed){if('t' in part)line.append(part.t);else chip(line,part.f,fact(part.f)?.text??'…').dataset.as=part.as}
  else b.runs.forEach((r,n)=>{if(r.field&&!titled(b)){let c=chip(line,r.field,r.text,r.gap);c.dataset.as=b.parts[n].as}else line.append(r.text)})
  if(RTL.test(line.textContent))line.dir='rtl'
  let fixed=['title','heading'].includes(b.role)
  if(typed){let n=el(p,'div','','lunsaved');el(n,'span','This line is not saved.','lwarn');key(btn(n,'rotate-ccw','Put back',()=>{delete unsaved[b.block];want='line'+b.block;render()},'Show the line as it is saved'),'putback'+b.block);if(!fixed)key(btn(n,'x','Remove this line',()=>removeLine(b)),'dropline'+b.block)}
  line.dataset.orig=JSON.stringify(partsOf(line))
  if(!b.pinned){line.contentEditable='plaintext-only';line.setAttribute('role','textbox');line.setAttribute('aria-label',(b.role==='body'?'Slide':b.role)+' line');line.onblur=()=>commitLine(line);line.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();commitLine(line)}}}
  let pin=key(btn(row,b.pinned?'pin':'pin-off','',()=>{commitLines();change('apply',{changes:[{kind:'pin',block:b.block,pinned:!b.pinned}],accept:[]})},b.pinned?'Unpin this line':'Pin this line: no change is proposed to it'),'pin'+b.block);pin.classList.add('lpin');pin.setAttribute('aria-pressed',b.pinned)
  if(!fixed&&!b.pinned)key(btn(row,'x','',()=>removeLine(b),'Remove this line'),'cut'+b.block).classList.add('lpin','lcut')
 }
 // ---- the two looks: drawn here as linked_export.py draws them in the files ----
 const GOLD='FFDD8C',INK='14161C',STRONG=['price','surplus','min_tickets','total','revenue','per_head','fixed','cost'],LOOKS=[['serif','The table'],['sans','Every seat']]
 const ACCENTS=[['#7a3b2e','Rust'],['#f5b81f','Marigold'],['#2e6b4f','Forest'],['#0f5c66','Teal'],['#1f4fd8','Blue'],['#5b2e7a','Plum'],['#a01830','Crimson'],['#222222','Ink']]
 const parts3=c=>[0,2,4].map(i=>parseInt(c.slice(i,i+2),16)),mix=(a,b,t)=>{let y=parts3(b);return parts3(a).map((v,i)=>Math.round(v*(1-t)+y[i]*t).toString(16).padStart(2,'0')).join('').toUpperCase()}
 const light=c=>{let [r,g,b]=parts3(c).map(v=>(v/=255)<=.04045?v/12.92:((v+.055)/1.055)**2.4);return .2126*r+.7152*g+.0722*b},contrast=(a,b)=>{let x=light(a),y=light(b);return(Math.max(x,y)+.05)/(Math.min(x,y)+.05)}
 const until=(c,to,on)=>{for(let k=0;k<20;k++){let m=mix(c,to,k/20);if(contrast(m,on)>=4.5)return m}return to},onto=c=>contrast('FFFFFF',c)>=4.5?'FFFFFF':INK,bright=(c,on)=>contrast(c,on)>=4.5?c:GOLD
 const said=a=>a.blocks.map(b=>b.runs.filter(r=>!r.gap).map(r=>r.text).join('')).join(' '),amount=t=>{let m=/\d[\d,]*(?:\.\d+)?/.exec(t||'');return m?(/^\s*-/.test(t)?-1:1)*+m[0].replace(/,/g,''):null}
 const runOf=(blocks,role)=>{for(let b of blocks)for(let r of b.runs)if(r.field&&!r.gap&&fact(r.field)?.role===role)return r.text;return null}
 function evening(){
  let a=v.artifacts.find(a=>a.kind==='invitation');if(!a)return true
  let t=said(a).toLowerCase(),n=/(?:(बिहान|सबेरै|दिउँसो|दिउसो)|(साँझ|साझ|बेलुका|बेलुकी|राति))\s+[\d०-९:.]+\s*बजे/.exec(t);if(n)return!!n[2]
  let m=/\b(\d{1,2})(?:[:.]\d\d)?\s*([ap])\.?m\b/.exec(t);if(m){let h=m[1]%12+(m[2]==='p'?12:0);return h>=17||h<5}
  if(/evening|night|supper|dinner|sunset|moon|साँझ|राति|रात|बेलुका/.test(t))return true
  m=/\b(\d{1,2}):\d\d\b/.exec(t);if(m)return +m[1]>=17||+m[1]<5
  return!/morning|noon|breakfast|brunch|lunch|picnic|बिहान|दिउँसो/.test(t)
 }
 function draw(w,h,art,cls='lart'){
  const N='http://www.w3.org/2000/svg',make=(n,o,to)=>{let e=document.createElementNS(N,n);for(let k in o)e.setAttribute(k,o[k]);to?.append(e);return e},s=make('svg',{viewBox:`0 0 ${w} ${h}`,class:cls,'aria-hidden':'true'})
  for(let [kind,colour,x] of art){
   if(kind==='path')make('path',{fill:'#'+colour,d:x.map(p=>'M'+p.map(q=>q[0].toFixed(1)+' '+q[1].toFixed(1)).join('L')+'Z').join('')},s)
   else if(kind==='text'){let t=make('text',{x:x.x,y:x.y,fill:'#'+colour,'font-size':x.size,'font-weight':x.bold?700:400,'text-anchor':x.end?'end':'start'},s);t.textContent=x.text}
   else if(kind==='frame')make('rect',{x:x[0]+.75,y:x[1]+.75,width:Math.max(0,x[2]-1.5),height:x[3]-1.5,fill:'none',stroke:'#'+colour,'stroke-width':1.5},s)
   else for(let [cx,cy,r] of x)make('circle',kind==='rings'?{cx,cy,r:r*.965,fill:'none',stroke:'#'+colour,'stroke-width':r*.07}:{cx,cy,r,fill:'#'+colour},s)}
  return s
 }
 const ring=(x,y,a,b=a,n=72,from=0,to=360)=>Array.from({length:to-from===360?n:n+1},(_,k)=>{let t=(from+(to-from)*k/n)*Math.PI/180;return[x+a*Math.cos(t),y+b*Math.sin(t)]})
 function turned(p,x,base,s){
  let g=[p[0],...p,p.at(-1)],out=[]
  for(let i=1;i<g.length-2;i++){let [a,b,c,d]=g.slice(i-1,i+3);for(let t of[0,.25,.5,.75])out.push([0,1].map(j=>.5*(2*b[j]+(c[j]-a[j])*t+(2*a[j]-5*b[j]+4*c[j]-d[j])*t*t+(3*b[j]-a[j]-3*c[j]+d[j])*t**3)))}
  out.push(p.at(-1));return[...out.map(([r,y])=>[x+r*s,base-y*s]),...out.reverse().map(([r,y])=>[x-r*s,base-y*s])]
 }
 const THINGS={bottle:[[6,0],[6.4,1],[6.4,22],[6,27],[2.6,33],[2.2,36],[2.2,43],[2.7,43.4],[2.7,45],[0,45]],glass:[[5.4,0],[5,.7],[1,1.6],[.6,4],[.6,12],[1.2,14],[5.4,18],[6.6,23],[5.6,31],[0,31]],candle:[[6,0],[5.6,1.4],[1.7,3],[1.3,6],[2.3,9],[1.3,12],[1.2,17],[3.6,19],[3.6,20.4],[0,20.4]],fruit:[[5,0],[5,1.6],[4,2.6],[11,6],[15,12],[15.6,14],[0,14]],jug:[[6,0],[9,5],[9.6,12],[7,20],[4.2,26],[4.2,30],[5.6,34],[0,34]],cup:[[4,0],[6.4,2],[7.4,7],[7.6,13],[0,13]],flowers:[[4,0],[5.6,4],[5,11],[3,15],[3.6,18],[0,18]]}
 const SETTING='fruit 0 glass -24 glass 25 candle -37 candle 38 loaf -59 jug 57 bottle -80 glass 75 plates -98 plates 94 glass -115 candle 113 candle -128 loaf 134 glass -141 bottle 157 jug -158 candle -181 candle 178 plates -202 glass 194 glass -222 fruit 219 loaf -247 glass 244 candle -271 plates 266'.split(' '),DAY={glass:'cup',candle:'flowers',bottle:'jug'}
 function table(w,h,accent,night,guests=12,at=[.5,.4],r=0,s=1){
  let a=until(accent,'05080F','FFFFFF'),W='FFFFFF',D='14123A',c=night?{sky:mix(a,D,.74),far:mix(a,D,.5),mid:mix(a,D,.18),near:mix(a,GOLD,.34),star:mix(a,'FFF6E0',.72),disc:GOLD,roof:mix(a,D,.56),wire:mix(a,GOLD,.45),lamp:'FFF1C2',other:'FFF1C2',dark:mix(a,'05080F',.93)}
   :{sky:mix(a,W,.8),far:mix(a,W,.86),mid:mix(a,'FFFBEE',.92),near:'FFF3CF',star:W,disc:'F9C74F',roof:mix(a,W,.62),wire:mix(a,W,.25),lamp:a,other:'F2A93B',dark:mix(a,'05080F',.3)}
  r=r||Math.min(h*.27,w*.24);let mx=w*at[0],my=h*(1-at[1]),out=[],add=(colour,polys)=>polys.length&&out.push(['path',c[colour]||colour,polys])
  add('sky',[[[0,0],[w,0],[w,h],[0,h]]]);for(let [n,k] of[['far',2.4],['mid',1.82],['near',1.34]])add(n,[ring(mx,my,r*k,r*k,120)])
  let g=7,next=()=>(g=g*16807%2147483647)/2147483647,stars=[]
  if(night)for(let n=Math.floor(w*h/420/s**2.4);n--;){let i=next(),j=next(),k=next(),x=4*s+i*(w-8*s),y=4*s+j*h*.6,q=(.35+.5*k*k)*s
    if(Math.hypot(x-mx,y-my)>r*1.82+2&&stars.every(o=>Math.hypot(x-o[0][0],y-o[0][1])>9*s))stars.push([[x,y-2*q],[x+.5*q,y-.5*q],[x+2*q,y],[x+.5*q,y+.5*q],[x,y+2*q],[x-.5*q,y+.5*q],[x-2*q,y],[x-.5*q,y-.5*q]])}
  else for(let [x,y] of[[.13,.34],[.86,.27],[.7,.46]])for(let [dx,dy,q] of[[-9,1,8],[0,-2,11],[10,1,8]])stars.push(ring(w*x+dx*s,h*y+dy*s,q*s,q*s*.62))
  add('star',stars);add('disc',[ring(mx,my,r,r,120)])
  if(night)add('F3C263',[[-.36,-.4,.3,.22],[-.08,-.52,.22,.15],[.3,-.34,.2,.24],[.46,-.08,.15,.19],[-.5,.02,.22,.28],[-.22,.26,.17,.12],[.16,.44,.1,.08]].map(([i,j,x,y])=>ring(mx+i*r,my+j*r,x*r,y*r,40)))
  let roofs=[];for(let x=-6*s,k=0;x<w;k++){let bw=[15,22,12,17,26,13][k%6]*s,top=h-[17,26,21,33,15,23,29,18,36,22,14,27][k%12]*s
   roofs.push([[x,h],[x,top],...(k%4===1?[[x+bw/2,top-6*s]]:k%4===3?[[x+3*s,top],[x+3*s,top-5*s],[x+6*s,top-5*s],[x+6*s,top]]:[]),[x+bw,top],[x+bw,h]]);x+=bw}
  add('roof',roofs)
  let top=h*.055,sag=h*.13,y=t=>top+sag*(1-(2*((t*2)%1)-1)**2),b=Math.min(1,w/guests/(7*s))*s,line=Array.from({length:61},(_,k)=>[w*k/60,k===30||k===60?top:y(k/60)]),hang=Array.from({length:guests},(_,k)=>[w*(k+.5)/guests,y((k+.5)/guests)])
  add('wire',[[...line.map(([i,j])=>[i,j-.3*s]),...line.slice().reverse().map(([i,j])=>[i,j+.3*s])]])
  if(night){add('wire',hang.map(([x,q])=>[[x-.9*b,q],[x+.9*b,q],[x+.9*b,q+2.4*b],[x-.9*b,q+2.4*b]]));add('lamp',hang.map(([x,q])=>ring(x,q+4.4*b,2.3*b,2.6*b,28)))}
  else for(let n of[0,1])add(n?'other':'lamp',hang.filter((_,k)=>k%2===n).map(([x,q])=>[[x-3.1*b,q],[x+3.1*b,q],[x,q+7*b]]))
  let dark=[],shine=[],handle=(X,i,j,R1,R2,r1,r2)=>dark.push([...ring(0,0,R1,R2,24,-100,100).map(([p,q])=>[X+(i+p)*s,h-(j+q)*s]),...ring(0,0,r1,r2,24,-100,100).reverse().map(([p,q])=>[X+(i+p)*s,h-(j+q)*s])])
  for(let n=0;n<SETTING.length;n+=2){let kind=SETTING[n],X=w/2+SETTING[n+1]*s;if(X<=-20*s||X>=w+20*s)continue;if(!night)kind=DAY[kind]||kind
   if(THINGS[kind])dark.push(turned(THINGS[kind],X,h,s))
   if(kind==='jug')handle(X,6.5,21,8.4,9.4,6,7);if(kind==='cup')handle(X,7,7.5,4,4.4,2.4,2.8)
   if(kind==='candle'){dark.push([[X-1.7*s,h-20*s],[X-1.7*s,h-39*s],[X+1.7*s,h-39.6*s],[X+1.7*s,h-20*s]]);shine.push(turned([[0,40],[1.6,42],[2,44.4],[1,48],[0,51.5]],X,h,s))}
   if(kind==='flowers')for(let [i,j,q] of[[-5,25,3.4],[4.6,27,3.8],[0,33,4.2]]){dark.push([[X-.4*s,h-16*s],[X+(i-.4)*s,h-j*s],[X+(i+.4)*s,h-j*s],[X+.4*s,h-16*s]]);for(let t of[.3,1.557,2.813,4.07,5.327])shine.push(ring(X+(i+.62*q*Math.cos(t))*s,h-(j+.62*q*Math.sin(t))*s,.52*q*s,.52*q*s,20))}
   if(kind==='fruit')for(let [i,j,q] of[[-7.5,15.5,5],[7.4,15.4,5.2],[0,17.5,6]])dark.push(ring(X+i*s,h-j*s,q*s,q*s,36))
   if(kind==='loaf')dark.push([[X-17*s,h],[X-17*s,h-2*s],[X+17*s,h-2*s],[X+17*s,h]],ring(X,h-2.4*s,13.5*s,9.5*s,36,180,360))
   if(kind==='plates')for(let k=0;k<3;k++)dark.push([[-6,0],[-11.5,1.7],[-11.5,2.3],[11.5,2.3],[11.5,1.7],[6,0]].map(([i,j])=>[X+i*s,h-(k*2.2+j)*s]))}
  add('dark',dark);add(night?'lamp':'other',shine);return out
 }
 function seats(n,x,y,w,h,align='left',most=1e9){
  let best=null;for(let c=1;c<=n;c++){let p=Math.min(w/c,h/Math.ceil(n/c),most),score=p*(.65+.35*((n-1)%c+1)/c);if(!best||score>best[0]+1e-9)best=[score,c,p]}
  let [,c,p]=best;x+={left:-.06*p,center:(w-c*p)/2,right:w-c*p+.06*p}[align];return Array.from({length:n},(_,k)=>[x+(k%c+.5)*p,y+(Math.floor(k/c)+.5)*p-.06*p,.44*p])
 }
 const pen=document.createElement('canvas').getContext('2d')
 function rowsOf(text,size,box,font){pen.font=font.replace('$',size);let n=0;for(let part of text.split('\n')){n++;let at=0;for(let word of part.split(' ')){let w=pen.measureText(word).width;if(at&&at+w>box){n++;at=0}while(w>box){n++;w-=box}at+=w+size*.27}}return n}
 const fitted=(text,sizes,box,most,font)=>sizes.find(p=>rowsOf(text,p,box*.96,font)<=most(p)&&text.split(/\s/).every(w=>pen.measureText(w).width<=box*.96))||sizes.at(-1)
 const rowsWide=(text,size,font)=>{pen.font=font.replace('$',size);return pen.measureText(text).width}
 const wordFor=r=>{let f=v.fields.find(f=>f.role===r);return f.said||f.label},word=k=>v.words?.[k]??{budget:'Budget',amount:'Amount',per_head:'per person',once:'once'}[k]
 const nepali=t=>/[\u0900-\u097f]/.test(t),wordsOf=b=>b.runs.map(r=>r.text).join(''),guestsOf=a=>{let n=amount(runOf(a.blocks,'count'));return Number.isInteger(n)&&n>0?n:null}
 const accentOf=s=>/^#[0-9a-f]{6}$/i.test(s?.accent)?s.accent.slice(1).toUpperCase():'222222'
 // the sizes are points on the page; the page scales them with its own width
 function invitationPage(p,a){
  let poster=a.style.face==='sans',accent=accentOf(a.style),align=a.style.align,T=504.56,title=a.blocks.find(b=>b.role==='title'),t=title?wordsOf(title):'',tall=nepali(t)?1.4:poster?1.04:1.1,box=poster?T-56:T,font='bold $px '+(poster?'Arial':'Georgia'),n=guestsOf(a)
  let size=fitted(t,poster?[92,88,84,80,76,72,68,64,60,56,53,50,47,44,41,38,35,32,29,25]:[60,57,54,51,48,44,42,40,38,36,34,32,30,28,26,24],box,q=>poster?Math.floor(250/q/tall):q>48?1:Math.floor(150/q/tall),font),head=rowsOf(t,size,box,font)*size*tall,used=0
  for(let b of a.blocks)if(b.role!=='title'){let q=b.role==='when'?(poster?25:20):b.role==='pinned'?18:poster?17:15;used+=rowsOf(wordsOf(b),q,T,'$px '+(poster?'Arial':'Georgia'))*q*1.35+(poster?20:b.role==='pinned'?26:3)}
  let page=el(p,'div','','lpage llook '+(poster?'sans':'serif'));page.style.textAlign=align;page.style.setProperty('--paper-accent','#'+until(accent,'000000','FFFFFF'));page.style.setProperty('--field','#'+accent);page.style.setProperty('--on','#'+onto(accent));page.style.setProperty('--ink','#'+(poster?'111111':mix(accent,INK,.85)));page.style.setProperty('--title',size);page.style.setProperty('--tall',tall)
  let room=726-used-head
  if(poster){let field=el(page,'div','','lfield'),high=Math.max(90,Math.min(470,room-78)),on=onto(accent),yours=on==='FFFFFF'?GOLD:'FFFFFF',discs=n&&n<=120?seats(n,28,0,box,high,align):[[T/2+{left:-1,center:0,right:1}[align]*(box-high)/2,high/2,high/2]]
   high=Math.max(...discs.map(([,y,r])=>y+r));if(title)block(field,title);field.append(draw(T,high,[['discs',on,discs.slice(0,-1)],['discs',yours,discs.slice(-1)]]))}
  else{let high=Math.max(170,Math.min(500,room-34));page.append(draw(T,high,table(T,high,accent,evening(),n>=4&&n<=24?n:12,[.5,.4],0,Math.max(.62,Math.min(1,high/354))*2.835)));if(title)block(page,title)}
  for(let b of a.blocks)if(b!==title)block(page,b)
 }
 function slidesDeck(p,a){
  let deck=el(p,'div','','ldeck'),poster=a.style.face==='sans',accent=accentOf(a.style),dark=until(accent,'000000','FFFFFF'),guests=guestsOf(a),night=evening(),drawn=false
  a.slides.forEach((ids,n)=>{
   let blocks=ids.map(id=>a.blocks.find(b=>b.block===id)).filter(Boolean),head=blocks.filter(b=>b.role==='heading'),lines=blocks.filter(b=>b.role!=='heading'),strong=b=>b.runs.filter(r=>r.field&&STRONG.includes(fact(r.field)?.role)).length
   const text=r=>runOf(lines,r),called=r=>{for(let b of lines)if(b.runs[1]?.field&&fact(b.runs[1].field)?.role===r&&/:\s*$/.test(b.runs[0].text))return b.runs[0].text.replace(/[\s:]+$/,'');return wordFor(r)}
   let got=amount(text('revenue')),cost=amount(text('total')),least=amount(text('min_tickets')),kind=got>0&&cost>0&&!drawn?'bars':least>=1&&guests&&(least>60||guests<least)?'short':least>=1&&least<=60?'seats':poster&&n===0&&guests&&guests<=120?'guests':'';if(kind==='bars')drawn=true
   let c={bg:'FFFFFF',fg:mix(accent,INK,.85),head:dark,strong:dark,got:'F3C263',cost:dark,seat:dark},split=poster&&n===2&&kind==='seats',cover=!poster&&!kind&&lines.length<=2&&lines.map(wordsOf).join('').length<120,sky=cover?lines.length===2?270:316:190,art
   if(poster){let o=onto(accent);c={bg:'FFFFFF',fg:'111111',head:'111111',strong:'111111',got:accent,cost:'111111',seat:accent};if(n===0)c={...c,bg:accent,fg:o,head:o,strong:o,got:o,cost:o==='FFFFFF'?GOLD:'FFFFFF',seat:o};if(n===2)c={...c,bg:'111111',fg:'FFFFFF',head:'FFFFFF',strong:bright(accent,'111111'),got:bright(accent,'111111'),cost:'FFFFFF',seat:'FFFFFF'}
    art=split?[['path',accent,[[[600,0],[960,0],[960,540],[600,540]]]]]:[];if(split)c.seat=o}
   else art=[['g',0,table(960,sky,accent,night,guests>=4&&guests<=24?guests:12,cover?[.5,.4]:[[.16,.24],[.5,.42],[.84,.6]][n]||[.5,.42],cover?92:58,cover?2.3:1.6)]]
   let s=el(deck,'section','','lslide llook '+(poster?'sans':'serif'));s.setAttribute('aria-label','Slide '+(n+1));s.style.textAlign=a.style.align;for(let k of['bg','fg','head','strong'])s.style.setProperty('--'+k,'#'+c[k])
   if(!poster)s.append(draw(960,sky,art[0][2],'lsky'));art=poster?art:[]
   let title=head.map(wordsOf).join(' '),wide=split?520:poster?864:848,size=fitted(title,poster?[76,68,60,54,48,42,36,30,26,22]:[...(sky===316?[60,54,48]:[]),44,40,36,32,28,24,20],wide,q=>poster?Math.floor(170/q):q>36?1:2,'bold $px '+(poster?'Arial':'Georgia')),beside=kind&&!split&&a.style.align!=='left'&&[76,68,60,54,48,44,40,36,32].find(q=>{let font='bold $px '+(poster?'Arial':'Georgia');return q<=size&&title.split(/\s/).every(w=>rowsWide(w,q,font)<=438)&&rowsOf(title,q,438,font)<=(poster&&rowsOf(title,60,438,font)>1?2:1)});if(beside){size=beside;wide=456}
   let top=(poster?40:sky+20)+rowsOf(title,size,wide,'bold $px '+(poster?'Arial':'Georgia'))*size*(nepali(title)?1.4:1.08)+18
   s.style.setProperty('--title',size);s.style.setProperty('--tall',nepali(title)?1.4:1.08);s.style.setProperty('--sky',poster?40:sky+18);s.style.setProperty('--end',poster?44:28)
   let few=lines.length<=2&&lines.length&&lines.every(b=>strong(b)===1);s.style.setProperty('--body',few?24:lines.length>4?17:24);s.style.setProperty('--big',few?2.1:1.3)
   if(kind){let font=poster?'Arial':'Georgia',[x,y,w,h]=split?[644,44,272,452]:[560,poster&&beside?40:top+4,poster?352:344,540-(poster?44:28)-(poster&&beside?40:top+4)],fg=split?onto(accent):c.fg
    if(kind==='bars'||kind==='short'){let short=kind==='short',rest=short||!text('surplus')?'':(runOf(lines,'surplus_word')===v.words?.shortfall&&!/^-/.test(text('surplus'))?'-':'')+text('surplus'),[one,two]=short?[guests,least]:[got,cost],max=Math.max(one,two),step=Math.min(poster?118:86,(h-(rest?26:0))/2),thick=step-40;if(poster)y+=h-2*step-(rest?26:0)
     ;[[one,short?'count':'revenue',c.got],[two,short?'min_tickets':'total',c.cost]].forEach(([q,r,colour],k)=>{let t=y+k*step,said=text(r)||String(q),big=fitted(said,[20,17,14,11],w*.5,()=>1,'bold $px '+font),room=w-rowsWide(said,big,'bold $px '+font)-12;art.push(['text',fg,{x,y:t+17,size:fitted(called(r),[16,14,12,10,8],room,()=>1,'$px '+font),text:called(r)}],['text',fg,{x:x+w,y:t+17,size:big,bold:1,end:1,text:said}],['path',colour,[[[x,t+27],[x+q*w/max,t+27],[x+q*w/max,t+27+thick],[x,t+27+thick]]]])})
     if(one!==two){let low=Math.min(one,two)*w/max;art.push(['frame',fg,[x+low,y+(one>=two?step:0)+27,w-low,thick]])}
     if(rest)art.push(['text',c.strong,{x:x+w,y:y+2*step+10,size:15,bold:1,end:1,text:called('surplus')+': '+rest}])}
    else{let label=kind==='seats',full=label?least:guests,all=label&&guests<=60?Math.max(full,guests||0):full,d=seats(all,x,y+(label?28:0),w,h-(label?28:0),label?'left':'right',label?(poster?118:74):1e9);art.push(['discs',c.seat,d.slice(0,full)],['rings',c.seat,d.slice(full)]);if(label){let said=called('min_tickets')+': '+text('min_tickets');art.push(['text',fg,{x,y:y+14,size:fitted(said,[17,15,13,11,9],w,()=>1,'bold $px '+font),bold:1,text:said}])}}}
   if(art.length)s.append(draw(960,540,art,'lart'+(poster?' sans':' serif')))
   let into=el(s,'div','','lheads'+(split?' split':beside?' beside':''));for(let b of head)block(into,b);into=el(s,'div','','lwords'+(kind?' beside':''));for(let b of lines)block(into,b)
  })
  if(v.wording&&v.wording.slides.some(s=>!s))el(deck,'p','Some slide text is the plain template.','muted')
 }
 function budgetSheet(p,a){
  let style=v.artifacts.find(a=>a.kind==='invitation')?.style||{},poster=style.face==='sans',accent=accentOf(style),W='FFFFFF',ink=poster?'111111':mix(accent,INK,.85),head=poster?accent:mix(until(accent,'05080F',W),'14123A',.74),end=poster?'111111':'FDEBC2',cost=poster?'111111':until(accent,'000000',W),got=poster?accent:'F3C263'
  let sheet=el(p,'div','','lsheet '+(poster?'sans':'serif'));for(let [k,c] of Object.entries({ink,head,on:onto(head),end,endink:poster?W:ink,result:poster?bright(accent,end):until(accent,'000000',end),line:mix(accent,'C9C9C9',.85),soft:mix(ink,W,.25)}))sheet.style.setProperty('--'+k,'#'+c)
  let t=el(sheet,'table','','lbudget'),top=el(t,'tr','','lhead');el(top,'th',word('budget'));el(top,'td',word('amount')+(v.currency.code?' ('+v.currency.code+')':''))
  for(let b of a.blocks){let f=fact(b.block),tr=el(t,'tr','',{revenue:'sum',total:'sum',surplus:'end',min_tickets:'strong',cost:'sub'}[f?.role]||''),th=el(tr,'th',b.runs[0].text.replace(/: $/,''));if(f?.basis)el(th,'small',' '+word(f.basis));if(RTL.test(th.textContent))th.dir='rtl';if(f?.role==='cost')key(btn(th,'x','',()=>look([{kind:'cost',id:f.id,remove:true}]),'Remove '+f.label),'cutcost'+f.id).classList.add('lcut','lcostcut');if(f?.role==='surplus'&&amount(b.runs[1]?.text)<0)tr.classList.add('less');runs(el(tr,'td'),b.runs.slice(1))}
  // the drawings of the file, below the table: takings against cost, and guests against the tickets that are needed
  let said=r=>runOf(a.blocks,r),called=wordFor,num=r=>amount(said(r)),n=num('count'),least=num('min_tickets')
  let pair=(r,q)=>{let x=num(r),y=num(q),max=Math.max(x,y),art=[];[[r,x,got,0],[q,y,cost,73]].forEach(([k,z,c,t])=>art.push(['text',ink,{x:0,y:t+17,size:16,text:called(k)}],['text',ink,{x:505,y:t+17,size:20,bold:1,end:1,text:said(k)}],['path',c,[[[0,t+27],[z*505/max,t+27],[z*505/max,t+60],[0,t+60]]]]));if(x!==y){let low=Math.min(x,y)*505/max;art.push(['frame',ink,[low,(x>=y?73:0)+27,505-low,33]])}sheet.append(draw(505,136,art))}
  if(num('revenue')>0&&num('total')>0)pair('revenue','total')
  if(least>=1&&n>=1&&(least>60||n<least))pair('count','min_tickets')
  else if(least>=1){let all=n&&n<=60?Math.max(n,least):least,high=32+Math.ceil(all/20)*Math.min(34,505/Math.min(all,20)),d=seats(all,0,32,505,high-32),c=poster&&light(accent)<.6?accent:cost;sheet.append(draw(505,high,[['text',ink,{x:0,y:17,size:17,bold:1,text:called('min_tickets')+': '+said('min_tickets')}],['discs',c,d.slice(0,least)],['rings',c,d.slice(least)]]))}
 }
 // ---- choosing the look ----
 function restyle(style,only){commitLines();change('apply',{changes:v.artifacts.filter(a=>a.style&&(!only||a.id===only)).map(a=>({kind:'style',artifact:a.id,style})),accept:[]})}
 function styleBar(p,a){
  let now=a.style||v.artifacts.find(a=>a.kind==='invitation')?.style;if(!now)return
  let bar=el(p,'div','','lstyle'),group=name=>{let g=el(bar,'div','','lgroup');g.setAttribute('role','group');g.setAttribute('aria-label',name);el(g,'span',name,'lname').setAttribute('aria-hidden','true');return g},accent=accentOf(now),pressed=(b,on)=>{b.setAttribute('aria-pressed',on);return b}
  let g=group('Look');for(let [face,name] of LOOKS){let b=pressed(key(btn(g,null,name,()=>restyle({face})),'look'+face),now.face===face);b.classList.add('llookbtn');b.prepend(draw(48,34,face==='sans'?[['path',accent,[[[0,0],[48,0],[48,34],[0,34]]]],['discs',onto(accent),seats(7,4,5,40,26,'center')]]:table(48,34,accent,evening(),6,[.5,.42],10,.36)))}
  g=group('Colour');for(let [c,name] of ACCENTS){let b=pressed(key(btn(g,null,'',()=>restyle({accent:c}),name),'accent'+c.slice(1)),now.accent.toLowerCase()===c);b.classList.add('lswatch');b.style.setProperty('--dot',c)}
  let own=key(el(g,'input'),'accentown');own.type='color';own.value=now.accent.toLowerCase();own.title='Another colour';own.setAttribute('aria-label','Another colour');own.onchange=()=>restyle({accent:own.value})
  if(a.style){g=group('Alignment');for(let [align,sign,name] of[['left','align-left','Left'],['center','align-center','Centre'],['right','align-right','Right']]){pressed(key(btn(g,sign,'',()=>restyle({align},a.id),name),'align'+align),now.align===align)}}
  if('language' in v){g=group('Language');let s=key(el(g,'select'),'language');s.setAttribute('aria-label','Language of the documents');for(let [k,name] of[...(v.language?[]:[['','As in the brief']]),['en','English'],['ne','नेपाली']])el(s,'option',name).value=k;s.value=v.language||'';s.onchange=()=>{let language=s.value;s.value=v.language||'';if(language)look([{kind:'language',language}])}}
 }
 function documentTab(p,a){
  if(!a)return el(p,'p','This project has no such document.','muted')
  if(a.outOfDate){let note=el(p,'div','','lstale');el(note,'span','Out of date: it shows the values you last accepted.');key(btn(note,'refresh-cw','Refresh',()=>look([],a.id),'Show what a refresh would change'),'refresh')}
  let wide=roomy(),tools=el(p,'div','','ltools'),paper=el(p,'div','','lpaper');p.classList.toggle('ldoc',wide)
  if(!wide){let b=key(btn(tools,'palette','Look',()=>{looksOpen=!looksOpen;render()},'Look, colour, alignment and language'),'looks');b.setAttribute('aria-expanded',looksOpen)}
  if(wide||looksOpen)styleBar(tools,a)
  if(a.kind==='budget'){budgetSheet(paper,a);addCost(paper)}
  else if(a.kind==='slides')slidesDeck(paper,a)
  else{invitationPage(paper,a);addLine(paper,a);if(v.wording&&!v.wording.invitation)el(paper,'p','The invitation text is the plain template.','muted')}
  let foot=el(tools,'div','','lsave')
  for(let [format,label] of SAVE[a.kind].filter(([f])=>f in v.exports)){let why=v.exports[format],b=key(btn(foot,'download',label,()=>save(format,a.outOfDate)),format);b.disabled=!!why;if(why)b.title=why}
  if(a.kind==='budget'&&sceneUI.offered()){let b=key(btn(foot,'box','See this budget in 3D',()=>{let back={project:v.project,room};close(false);from3d=back;sceneUI.budget(v)}),'in3d');b.disabled=!v.fields.some(f=>f.role==='cost'&&f.value!=null);if(b.disabled)b.title='This budget has no costs yet.'}
  let why=v.exports[SAVE[a.kind][0][0]];if(why)el(foot,'p',why,'muted')
  if(saveNote?.kind===a.kind)el(foot,'p',saveNote.text,'lwarn')
  hints(wide?tools:paper)
 }
 // The budget in 3D was opened from here, so closing it leads back here
 let sceneSeen=false
 new MutationObserver(()=>{let open=!$('scene').hidden;if(open)sceneSeen=true;else if(sceneSeen){sceneSeen=false;let back=from3d;from3d=null;if(back&&!shown&&back.room===current&&v?.project===back.project){want='in3d';open_()}}}).observe($('scene'),{attributes:true,attributeFilter:['hidden']})
 // A cost that nobody thought of, through the review like any other change
 function addCost(p){
  let row=el(p,'div','','ladd'),input=(k,name)=>{let i=key(el(row,'input'),k);i.type='text';i.placeholder=name;i.setAttribute('aria-label',name+' of the new cost');i.value=answers[k]??'';i.oninput=()=>answers[k]=i.value;return i};row.setAttribute('role','group');row.setAttribute('aria-label','Add a cost');input('costname','Name');input('costamount','Amount')
  let s=key(el(row,'select'),'costhow');s.setAttribute('aria-label','How the new cost is paid');for(let [k,name] of[['','Paid…'],['per_head',HOW.per_head],['once',HOW.once]])el(s,'option',name).value=k;s.value=answers.costhow??'';s.onchange=()=>answers.costhow=s.value
  key(btn(row,'plus','Add a cost',()=>{let label=(answers.costname||'').trim(),value=(answers.costamount||'').trim(),basis=answers.costhow;if(!label||!basis||!value)return message('Give the cost a name and an amount, and say how it is paid.');look([{kind:'cost',label,basis,value}])}),'addcost')
 }
 function addLine(p,a){
  let row=el(p,'div','','ladd'),i=key(el(row,'input'),'newline'),add=text=>change('apply',{changes:[{kind:'add_block',artifact:a.id,parts:[{t:text}]}],accept:[]});i.type='text';i.dir='auto';i.placeholder='Another line';i.setAttribute('aria-label','Another line of the invitation');i.value=answers.newline??'';i.oninput=()=>answers.newline=i.value
  let go=()=>{let text=(answers.newline||'').trim();if(!text)return message('Write the line first.');commitLines();add(text)};i.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();go()}};key(btn(row,'plus','Add a line',go),'addline')
  if(!v.unread?.length)return
  let s=el(p,'section','','lunread');el(s,'h2','Lines of your brief that are not used');v.unread.forEach((u,n)=>{let r=el(s,'div','','lunused');el(r,'span',u.text).dir='auto';key(btn(r,'plus','Add',()=>{commitLines();add(u.text)},'Add “'+u.text+'” to the invitation'),'unread'+n)})
 }
 // Worth a look, and nothing waits for it
 function hints(p){
  if(!v.hints?.length)return;let s=el(p,'section','','lhints');el(s,'h2','Worth a look');for(let h of v.hints)key(btn(s,null,h.text,()=>openField(h.field)),'hint'+h.field)
 }
 function openField(id){commitLines();barOpen=true;proof=null;want='fact'+id;render()}
 function save(format,old){
  commitLines();let kind=v.artifacts.find(a=>SAVE[a.kind]?.some(([f])=>f===format))?.kind,go=()=>after(()=>{
   let a=v.artifacts.find(a=>a.kind===kind),b=a.blocks.find(b=>unsaved[b.block]);if(b)return message('The line “'+b.runs.map(r=>r.text).join('').slice(0,60)+'” has a change that is not saved. Put it back or correct it first.')
   saveNote=null;saving={kind,at:Date.now()};post('linkedSave',{id:v.project,base:v.rev,format})})
  if(!old)return go()
  modalStart('Save an out-of-date document?');el(modal,'p','This document is out of date. The file will have the values you last accepted, not the current ones.','muted');command('download','Save anyway',go).className='primary';command('x','Cancel',()=>{}).focus();icons()
 }

 // ---- changing values ----
 let waitingChanges=[],waitingOnly=null
 function look(changes,only=null){reviewFrom=document.activeElement?.dataset?.k;commitLines();waitingChanges=changes;waitingOnly=only;change('preview',{changes})}
 const edits=()=>[...new Set([...Object.keys(pend),...Object.keys(how)])].filter(fact).flatMap(id=>{let f=fact(id),value=pend[id],other=value!==undefined&&value!==(f.value??''),basis=how[id];return basis&&basis!==f.basis?[{kind:'cost',id,basis,...(other?{value}:{})}]:other?[{kind:'set',id,value}]:[]})
 const typedValues=()=>edits().length>0||Object.keys(unsaved).length>0
 // What is only typed goes first; a saved change is taken back by the next Undo
 function undo(){
  if(!typedValues()){commitLines();return change('undo')}
  let kept=[pend,how,unsaved];pend={};how={};unsaved={};render();message('Typed values cleared.','Bring back',()=>{[pend,how,unsaved]=kept;render()})
 }
 const EVENT=['title','date','time','place','count','price']
 function editBar(p){
  let e=el(p,'div','','ledit'+(barOpen?' open':'')),top=el(e,'div','','lactions lbar'),inputs=el(e,'div','','lfacts'),facts=v.fields.filter(f=>f.origin!=='computed'),odd=facts.filter(f=>['stale','source_missing','moved'].includes(f.status)),few=odd.length<=3&&roomy()
  let fold=key(btn(top,barOpen?'chevron-down':'chevron-up','Values',()=>{barOpen=!barOpen;want='values';render()},barOpen?'Fold the values':'Change the values of the project'),'values');fold.setAttribute('aria-expanded',barOpen);fold.classList.add('lfold')
  if(odd.length&&!few&&!barOpen)key(btn(top,'triangle-alert',odd.length===1?'1 value needs a look':odd.length+' values need a look',()=>openField(odd[0].id),'Their source has changed: '+odd.map(f=>f.label).join(', ')),'odd').classList.add('lwarn')
  el(top,'div','','grow');let go=key(btn(top,null,'Review changes',()=>look(edits())),'review'),no=key(btn(top,null,'Cancel',()=>{pend={};how={};render()}),'discard');go.className='primary'
  let rank=f=>{let n=EVENT.indexOf(f.role);return n<0?9:n}
  for(let [name,list] of[['Event',facts.filter(f=>f.role!=='cost').sort((a,b)=>rank(a)-rank(b))],['Costs',facts.filter(f=>f.role==='cost')]]){
   if(!list.length)continue;let g=el(inputs,'div','','lset');g.setAttribute('role','group');g.setAttribute('aria-label',name);if(barOpen)el(g,'span',name,'lname').setAttribute('aria-hidden','true')
   for(let f of list){let one=el(g,'div','','lone '+f.role);one.hidden=!barOpen&&!(few&&odd.includes(f));let row=el(one,'div','','lpair'),l=el(row,'label');el(l,'span',f.label);let i=key(el(l,'input'),'fact'+f.id);i.type='text';i.dir='auto';i.value=pend[f.id]??f.value??'';i.oninput=()=>{pend[f.id]=i.value;count()}
    i.onkeydown=ev=>{if(ev.key==='Enter'&&!ev.isComposing&&edits().length){ev.preventDefault();look(edits())}}
    if(f.role==='cost'){let s=key(el(row,'select'),'basis_'+f.id);s.setAttribute('aria-label','How '+f.label+' is paid');for(let [k,name] of[...(f.basis?[]:[['','Paid…']]),...Object.entries(HOW)])el(s,'option',name).value=k;s.value=how[f.id]??f.basis??'';s.onchange=()=>{how[f.id]=s.value;count()}}
    if(odd.includes(f)){el(one,'small',{stale:'Its source line has changed.',source_missing:'Its source was removed.',moved:'Its source line has moved.'}[f.status],'lwarn')
     if(f.status==='stale'){let now=f.lineNow??f.ref?.now;el(one,'small',now?'The file now says: “'+now+'”':'This line is no longer in the file.','muted')}
     let acts=el(one,'div','','lacts');if(f.offer)key(btn(acts,null,'Use '+f.offer.text,()=>look([{kind:'take',id:f.id}])),'offer'+f.id)
     key(btn(acts,null,'Keep this value',()=>change('apply',{changes:[{kind:'confirm',id:f.id}],accept:[]})),'keep'+f.id)}}}
  function count(){let n=edits().length,u=box.querySelector('[data-k=undo]');go.querySelector('span').textContent=n?'Review '+n+(n===1?' change':' changes'):'Review changes';go.setAttribute('aria-label',go.textContent);go.hidden=no.hidden=go.disabled=no.disabled=!n;if(u)u.disabled=!v.canUndo&&!typedValues()}
  count()
 }
 function whatIf(){commitLines();let changes=edits(),names=v.branches.map(b=>b.name.toLowerCase()),n=1,first='What if';while(names.includes(first.toLowerCase()))first='What if '+ ++n
  form('Name this branch',first,name=>{if(!name)return message('Give the branch a name.');change('branch',{name,...(changes.length?{changes}:{})})},false,0,'A branch is a copy of the plan to try things in. The main plan stays as it is.')}
 function differences(p,d,choose){
  let list=el(p,'ul');for(let f of d.fields)el(list,'li',f.label+': '+(f.beforeText??f.before??'not given')+' → '+(f.afterText??f.after??'not given'))
  if(!d.fields.length&&!d.artifacts.length)el(p,'p','Nothing differs.','muted')
  for(let a of d.artifacts){let s=el(p,'fieldset'),h=el(s,'legend')
   if(choose){let l=el(h,'label'),c=key(el(l,'input'),'take'+a.id);c.type='checkbox';c.checked=review.checked.has(a.id);c.onchange=()=>c.checked?review.checked.add(a.id):review.checked.delete(a.id);l.append(' '+NAMES[a.kind])}else h.textContent=NAMES[a.kind]
   for(let b of a.blocks){let row=el(s,'div','','ldiff');el(row,'del',b.before??'(no line)');el(row,'span',' → ');el(row,'ins',b.after??'(removed)')}}
 }
 function reviewPanel(p){
  key(el(p,'h2',review.changes.length?'Review the changes':'Review the refresh'),'reviewhead').tabIndex=-1
  el(p,'p','Documents that you leave unticked keep what they show now and are marked out of date.','muted')
  differences(p,review,true)
  let row=el(p,'div','','lactions')
  key(btn(row,'check','Apply',()=>{let {changes}=review,accept=[...review.checked];review=null;if(asking)asking.sent=true;change(changes.length?'apply':'refresh',changes.length?{changes,accept}:{accept});render()}),'apply').className='primary'
  key(btn(row,'x','Cancel',()=>{review=null;if(settled(false))return close();want=reviewFrom;render()}),'cancel')
 }
 function comparePanel(p){
  el(p,'h2',compared.branch?'This branch compared with '+(v.branches.find(b=>b.id===compared.branch)?.name||'another'):'Then compared with now')
  let [old,next]=compared.views||[],kinds=old?compared.artifacts.filter(a=>a.blocks.length).map(a=>a.kind):[]
  if(kinds.length){compared.pair??=[{name:compared.branch?v.branches.find(b=>b.id===v.branch)?.name||'This branch':'Then',view:old},{name:compared.branch?v.branches.find(b=>b.id===compared.branch)?.name||'The other':'Now',view:next}];sheetsOf(p,'Compare the two',compared.pair,kinds,1,null)}
  differences(p,compared,false);key(btn(el(p,'div','','lactions'),'x','Done',()=>{compared=null;render()}),'done')
 }
 function formPanel(p){
  let s=el(p,'form','','lform');el(s,'h2',v.form.length?v.form.length+(v.form.length===1?' thing to check':' things to check'):'Add the costs');s.onsubmit=e=>e.preventDefault()
  const input=(l,k,value)=>{let i=key(el(l,'input'),k);i.type='text';i.value=answers[k]??value;i.oninput=()=>answers[k]=i.value;return i}
  const select=(l,k,choices,name)=>{let a=key(el(l,'select'),k);a.setAttribute('aria-label',name);for(let [value,text] of choices)el(a,'option',text).value=value;a.value=answers[k]??'';a.onchange=()=>answers[k]=a.value;return a}
  const source=(p,r)=>el(p,'small',r&&!r.removed?r.name+', line '+r.line+': '+(r.now??r.quote):'not found in the files','muted')
  for(let f of v.form){let row=el(s,'fieldset');el(row,'legend',f.label)
   if(f.why==='conflict')for(let c of f.choices){let l=el(row,'label'),r=key(el(l,'input'),'choice'+f.id+'-'+c.index);r.type='radio';r.name='choice'+f.id;r.checked=answers['choice'+f.id]===c.index;r.onchange=()=>answers['choice'+f.id]=c.index;l.append(' '+c.text+' ');source(l,c.ref)}
   else if(f.why==='basis'||f.why==='total'){el(row,'p',(f.note?f.note+' ':'')+(f.text??'No amount')+(f.why==='total'?'. This looks like a total of other lines.':'. Is it paid per person or once?'));select(row,'basis'+f.id,[['','Choose…'],['remove','Leave this line out'],['per_head','Paid per person'],['once','Paid once']],'How '+f.label+' is paid');source(row,f.ref)}
   else{if(f.note)el(row,'p',f.note);input(row,'value'+f.id,f.value??'').setAttribute('aria-label',f.label);source(row,f.ref)
    if(f.role==='cost'){let l=el(row,'label'),c=key(el(l,'input'),'drop'+f.id);c.type='checkbox';c.checked=!!answers['drop'+f.id];c.onchange=()=>answers['drop'+f.id]=c.checked;l.append(' Leave this line out')}
    if(f.why==='suggested'){let l=el(row,'label'),c=key(el(l,'input'),'confirm'+f.id);c.type='checkbox';c.checked=!!answers['confirm'+f.id];c.onchange=()=>answers['confirm'+f.id]=c.checked;l.append(' Suggested by the model. This is right.')}}
  }
  if(v.needsCosts)for(let n=0;n<3;n++){let row=el(s,'fieldset','','lcost');el(row,'legend','Cost '+(n+1));input(row,'label'+n,'').setAttribute('aria-label','Name of cost '+(n+1));select(row,'how'+n,[['','Paid…'],['per_head','per person'],['once','once']],'How cost '+(n+1)+' is paid');input(row,'amount'+n,'').setAttribute('aria-label','Amount of cost '+(n+1))}
  key(btn(s,'check','Save these answers',()=>{
   let changes=[]
   for(let f of v.form){let t=answers['value'+f.id],b=answers['basis'+f.id],c=answers['choice'+f.id]
    if(f.why==='conflict'){if(c!==undefined)changes.push({kind:'choose',id:f.id,index:c})}
    else if(f.why==='basis'||f.why==='total'){if(b)changes.push(b==='remove'?{kind:'cost',id:f.id,remove:true}:{kind:'cost',id:f.id,basis:b})}
    else if(answers['drop'+f.id])changes.push({kind:'cost',id:f.id,remove:true})
    else if(t!==undefined&&t.trim()&&t!==f.value)changes.push({kind:'set',id:f.id,value:t})
    else if(answers['confirm'+f.id])changes.push({kind:'confirm',id:f.id})}
   if(v.needsCosts)for(let n=0;n<3;n++){let label=(answers['label'+n]||'').trim(),basis=answers['how'+n],value=answers['amount'+n]||'';if(label||value.trim()){if(!label||!basis)return message('Give each cost a name and say how it is paid.');changes.push({kind:'cost',label,basis,value})}}
   if(!changes.length)return message('Nothing was filled in.')
   change('form',{changes})
  }),'answers').className='primary'
 }

 // ---- evidence, sources, history ----
 function proofPanel(p){
  let e=proof,side=el(p,'aside','','lproof');Object.assign(side.dataset,{fl:'proof',flin:'right'});side.setAttribute('aria-label','Evidence')
  let top=el(side,'div','','lactions');el(top,'h2','Where this comes from');key(btn(top,'x','',()=>{proof=null;want=proofFrom;render()},'Close the evidence'),'proofclose')
  const one=f=>{let d=el(side,'div','','lfact');el(d,'strong',f.label+': '+(f.text??f.reason))
   if(f.words){el(d,'div',f.label+' = '+f.words);el(d,'div',(f.text??'?')+' = '+f.numbers,'muted')}
   if(f.origin==='supplied'&&f.original){let o=f.original.ref,same=v.sources.some(s=>s.name===o?.name&&!s.removed);el(d,'div','You set '+(f.text??'nothing')+'. '+(o?.earlier?'An earlier version of this file'+(o.name&&!same?' ('+o.name+')':''):'The '+(o?.name?'file '+o.name:'brief'))+' said '+f.original.text+'.');key(btn(d,'rotate-ccw','Revert',()=>{proof=null;look([{kind:'revert',id:f.id}])}),'revert'+f.id)}
   else if(f.origin==='supplied'&&!f.words)el(d,'div','You gave this value.','muted')
   if(f.suggested)el(d,'div','Suggested by the model; not confirmed.','lwarn')
   if(f===e&&f.origin!=='computed')key(btn(d,'pencil','Change',()=>openField(f.id)),'change'+f.id)
   let r=f.ref||f.original?.ref
   if(r){if(r.removed)el(d,'div','The source was removed. It said: '+r.quote,'muted')
    else{if(r.header)el(d,'code',r.header);el(d,'code',r.now??r.quote);el(d,'small',r.name+', line '+r.line+(r.status==='stale'?' (changed since it was read)':''),'muted');key(btn(d,'file-text','Show source',()=>{showLine=[r.source,r.line];proof=null;tab='Sources';render()}),'show'+f.id)}}}
  one(e);for(let f of e.inputs)one(f)
  side.querySelector('.lfact code:last-of-type,.lfact div:not(.muted)')?.classList.add('lfrom')
 }
 let hit=null
 function sourcesTab(p){
  if(showLine)hit=showLine
  for(let s of v.sources){let d=el(p,'section','','lsource'),top=el(d,'div','','lactions');el(top,'h2',s.removed?'Removed source':s.name)
   key(btn(top,'file-up','Replace…',()=>post('linkedSource',{id:v.project,base:v.rev,key:s.key}),'Read a newer file in place of this one'),'replace'+s.key)
   if(s.removed)continue
   key(btn(top,'trash-2','Remove',()=>confirmBox('Remove this source?','Values taken from it are marked. Its text stays in the history of the project until the project is deleted.','Remove',()=>change('removeSource',{key:s.key}))),'remove'+s.key)
   let lines=s.text.replace(/\r\n?/g,'\n').split('\n');while(lines.length&&/^\[(?:This file was not UTF-8\.|Some signs of this file are damaged)[^\n]*\]$/.test(lines[0]))lines.shift()
   let list=el(d,'ol');lines.forEach((t,n)=>el(list,'li',t,hit&&hit[0]===s.key&&hit[1]===n+1?'lhit':''))}
 }
 // A document as it was: the same drawing, with nothing in it that could be pressed or changed
 function asItWas(view,kind){
  let hold=el(document.createDocumentFragment(),'div','','lpast'),now=[v,changed,unsaved,chips];v={...v,...view};changed=new Set;unsaved={}
  try{let a=v.artifacts.find(a=>a.kind===kind);if(!a)el(hold,'p','This document was not there yet.','muted');else if(kind==='budget')budgetSheet(hold,a);else if(kind==='slides')slidesDeck(hold,a);else invitationPage(hold,a)}finally{[v,changed,unsaved,chips]=now}
  for(let n of hold.querySelectorAll('.lpin,.lcut,.lunsaved'))n.remove();for(let n of hold.querySelectorAll('.lline')){n.onblur=n.onkeydown=null;for(let a of['contenteditable','role','aria-label'])n.removeAttribute(a)}
  for(let n of hold.querySelectorAll('.lchip')){let s=el(document.createDocumentFragment(),'span',n.textContent,n.className);n.replaceWith(s)}for(let n of hold.querySelectorAll('[data-k]'))delete n.dataset.k
  return hold
 }
 const saidAt=t=>new Date(t*1000).toLocaleString([],{...(Date.now()-t*1000>72e6?{month:'short',day:'numeric'}:{}),hour:'numeric',minute:'2-digit'})
 // Versions of one document on each other, with the time under the hand. The same sheets stay while the page around them is drawn anew.
 // A page of a version is made smaller until all of it can be seen, down to three fifths; what is longer fades out below
 const fits=new ResizeObserver(l=>{for(let {target:face} of l){let n=face.firstElementChild,h=face.clientHeight,w=face.clientWidth;if(!n||!h)continue;n.style.zoom=n.style.height='';n.style.width=w+'px';let long=Math.max(n.scrollHeight,...[...n.children].map(c=>c.scrollHeight)),k=Math.max(.6,Math.min(1,h/long));n.style.height=long+'px';n.classList.toggle('longer',long*k>h+2);n.style.zoom=k;n.style.setProperty('margin','0 auto','important')}})
 function whole(n){queueMicrotask(()=>n.parentElement&&fits.observe(n.parentElement));return n}
 function sheetsOf(p,name,list,kinds,at,pick){
  if(!kinds.includes(pastKind))pastKind=kinds.includes('budget')?'budget':kinds[0]
  if(kinds.length>1){let g=el(p,'div','','lgroup lkinds');g.setAttribute('role','group');g.setAttribute('aria-label','Document');for(let k of kinds)key(btn(g,null,NAMES[k],()=>{pastKind=k;render()}),'past'+k).setAttribute('aria-pressed',k===pastKind)}
  if(stack?.list!==list||stack.kind!==pastKind){stack?.view.close();let hold=el(document.createDocumentFragment(),'div'),kind=pastKind;stack={list,kind,hold,view:flow.versions(hold,list.map(x=>({label:x.name,note:x.at?saidAt(x.at):'',node:()=>whole(asItWas(x.view,kind))})),{at,name,pick:i=>stack?.pick?.(i)})};key(hold.querySelector('input[type=range]'),'pasttime')}
  stack.pick=pick;p.append(stack.hold);return stack.view
 }
 function historyTab(p){
  let list=before?.versions||[]
  if(list.length>1){
   let last=list.length-1;pastAt=Math.min(pastAt??last,last);el(p,'h2','Versions')
   let row=el(document.createDocumentFragment(),'div','','lactions'),told=el(row,'span','','lpastname'),show=key(btn(row,null,'Compare with now',()=>send('compare',{rev:list[pastAt].rev})),'pastcompare'),back=key(btn(row,'rotate-ccw','Go back to this version',()=>change('restore',{rev:list[pastAt].rev})),'pastrestore')
   let pick=i=>{pastAt=i;told.textContent=i===last?'This is how it is now.':list[i].name+', '+saidAt(list[i].at);show.disabled=back.disabled=i===last};sheetsOf(p,'Versions of this project',list,v.artifacts.map(a=>a.kind),pastAt,pick);p.append(row);pick(pastAt);el(p,'h2','Checkpoints')
  }
  let row=el(p,'div','','lactions'),name=key(el(row,'input'),'checkname');name.type='text';name.placeholder='Name of a checkpoint';name.setAttribute('aria-label','Name of a checkpoint');name.value=answers.check||'';name.oninput=()=>answers.check=name.value
  key(btn(row,'bookmark','Save checkpoint',()=>{if(!name.value.trim())return message('Give the checkpoint a name.');change('checkpoint',{label:name.value.trim()});answers.check='';name.value=''}),'checkpoint')
  if(!checks.length)el(p,'p','No checkpoints yet.','muted')
  for(let c of checks){let d=el(p,'div','','lactions');el(d,'span',c.label);key(btn(d,null,'Compare',()=>send('compare',{rev:c.rev}),'Compare '+c.label+' with now'),'compare'+c.rev);key(btn(d,null,'Restore',()=>change('restore',{rev:c.rev}),'Restore '+c.label),'restore'+c.rev)}
  let others=v.branches.filter(b=>b.id!==v.branch)
  if(others.length){el(p,'h2','Branches');for(let b of others){let d=el(p,'div','','lactions');el(d,'span',b.name);key(btn(d,null,'Compare',()=>send('compare',{branch:b.id}),'Compare with the branch '+b.name),'branch'+b.id)
   key(btn(d,null,'Use this here',()=>change('adopt',{branch:b.id}),'Take over what the branch '+b.name+' shows. Undo takes it back'),'adopt'+b.id)
   key(btn(d,null,'Rename',()=>form('Rename this branch',b.name,name=>{if(!name)return message('Give the branch a name.');if(name!==b.name)change('renameBranch',{branch:b.id,name})},false,0,'Only the name changes.'),'Rename the branch '+b.name),'rename'+b.id)
   if(b.id!==v.main)key(btn(d,null,'Delete',()=>confirmBox('Delete the branch “'+b.name+'”?','This cannot be undone.','Delete',()=>change('deleteBranch',{branch:b.id})),'Delete the branch '+b.name),'dropbranch'+b.id)}}
  key(btn(el(p,'div','','lactions'),'trash-2','Delete project',()=>confirmBox('Delete this project?','The project, its history and its copies of the sources are erased. The chat and saved files stay.','Delete',()=>send('delete'))),'delete')
 }

 // A press on a button does not take the line that is being typed in: its answer would draw the page anew before the click ends. Each button saves the line itself.
 box.addEventListener('mousedown',e=>{if(e.target.closest('button'))e.preventDefault()})
 // The rest of a double click falls on what came in place of the button. It is not meant for that, whether it is a line of the document or a button of the chat.
 let spent=null
 for(let kind of['pointerdown','mousedown','click','dblclick'])document.addEventListener(kind,e=>{
  if(spent&&Date.now()<spent.until&&(e.clientX||e.clientY)&&Math.hypot(e.clientX-spent.x,e.clientY-spent.y)<16){e.preventDefault();e.stopImmediatePropagation();return}
  if(kind==='click'&&shown&&(e.clientX||e.clientY)&&(e.target.closest('dialog button')||e.target.closest('#linked button')?.matches('[data-k=apply],[data-k=cancel],[data-k=close],[data-k=review],[data-k=refresh],[data-k=done],[data-k=answers],[data-k=in3d],[data-k=proofclose],[data-k^=offer]')))spent={x:e.clientX,y:e.clientY,until:Date.now()+650}
 },true)
 addEventListener('resize',()=>{if(shown&&roomy()!==drawnWide)render()})
 document.addEventListener('keydown',e=>{
  if(!shown||modal.open||$('menu')||!$('story').hidden)return
  let k=e.key.toLowerCase(),typing=e.target.matches?.('input,textarea,[contenteditable]')
  if(e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();if(review&&settled(false))close()
   else if(proof||compared||review){want=proof?proofFrom:review?reviewFrom:null;proof=compared=review=null;render()}
   else if(typing&&box.contains(e.target))box.querySelector('[role=tab][aria-selected=true]')?.focus()   // the first Escape leaves the field
   else close()}
  else if(e.metaKey&&k==='s'){e.preventDefault();e.stopImmediatePropagation();commitLines()}
  else if(e.metaKey&&(k==='z'||k==='y')&&!typing){e.preventDefault();e.stopImmediatePropagation();if(k==='y'||e.shiftKey)change('redo');else undo()}
 },true)
 return{receive,attach,roomIs,openAt,propose,past}
})()
