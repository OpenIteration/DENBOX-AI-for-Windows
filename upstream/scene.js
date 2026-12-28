// 3D scenes of a chat. The workspace itself is scene/ui.mjs; this opens it, and carries its scenes, files and questions to the app (scene_store.py, sceneact in studio.py).
// Its code and looks are in the page as data and are read when a scene is opened for the first time, so that a chat starts as fast as before.
const sceneUI=(()=>{
 // What answers each request. The app answers in the order in which it was asked, so an answer belongs to the first request that waits for its kind.
 const ANSWER={list:'list',rename:'list',delete:'list',create:'view',open:'view',restore:'view',save:'saved',revisions:'revisions',checkpoint:'revisions',ask:'reply',sceneImport:'imported',sceneSave:'file'}
 const HOW={create:'Made',save:'Saved',restore:'Went back'}
 const box=$('scene'),bar=$('scenebar'),SOON=1200   // so long the paper waits for the first picture; then the workspace comes in any case
 let parts=null,waits=[],room=null,scenes=[],projects=[],ui=null,grown=null,at=null,shown=false,from=null,note='',opening=false
 const drafts=new Map,sheets=new Map,asked=new Map   // room → changes that were not saved when its chat was left; project → its documents as shown last; project → who waits for them
 const none=(linked=null)=>({id:0,rev:0,linked,known:new Set})   // a scene that the app does not have yet
 const send=(op,v={},action='scene')=>toApp(action,{...(action==='scene'?{op}:{}),...v,...(v.data&&typeof v.data==='object'?{data:JSON.stringify(v.data)}:{})})
 const request=(op,v,action)=>new Promise((yes,no)=>{waits.push({op,yes,no});send(op,v,action)})
 const settle=(kind,value)=>{let i=waits.findIndex(w=>ANSWER[w.op]===kind);if(i<0)return;let [w]=waits.splice(i,1);w.yes(value)}
 const letGo=()=>{let all=waits;waits=[];for(let w of all)w.no(Error('This was stopped, because another chat was opened.'))}

 // ---- the message box ----
 const offered=()=>!!all.length&&!caseOf(current)&&!all.find(r=>r[0]===current)?.[7]   // a temporary chat and a legal case hold no scenes
 function attach(){
  bar.replaceChildren();bar.hidden=!offered()||!scenes.length&&$('linkedbar').hidden
  if(!bar.hidden){let b=btn(bar,'box',scenes.length?'3D workspace':'Open 3D workspace',open_,'Open 3D workspace');b.id='sceneopen';b.onpointerenter=b.onfocus=()=>{code().catch(()=>{})};icons()}
 }
 function roomIs(){
  if(current===room){if(drafts.size)fileTold();return}   // what waited for a chat that is gone waits no more
  if(ui?.unsaved()&&all.some(r=>r[0]===room)){drafts.set(room,{scene:ui.getScene(),at});message('The changes of the 3D scene are not saved. They wait in its chat until you quit.')}
  untell(true);letGo();close(false);room=current;scenes=[];projects=[];attach();send('list')
 }

 // ---- what the app answers ----
 function receive(x){
  if('busy' in x){note=x.busy||'';let n=box.querySelector('.scenenote');if(n)n.textContent=note?note+'…':''}
  if(x.error){
   let i=waits.findIndex(w=>w.op===x.error.op),w=i<0?null:waits.splice(i,1)[0]
   if(w)w.no(Object.assign(Error(x.error.message),{kind:x.error.kind,view:x.view}));else message(x.error.message)
   return
  }
  if(x.list&&x.list.room===current){scenes=x.list.scenes;attach();if(at)top();settle('list',x.list)}
  if(x.view)settle('view',x.view)
  if(x.saved)settle(x.saved.format?'file':'saved',x.saved)
  if(x.revisions)settle('revisions',x.revisions)
  if(x.imported)settle('imported',x.imported)
  if(typeof x.reply==='string')settle('reply',x.reply)
 }
 // The linked documents of this chat, whose pages can lie in a scene
 function linked(x){
  if(x.list&&x.list.room===current){
   projects=x.list.projects
   for(let a of [at,drafts.get(current)?.at])if(a?.linked&&!projects.some(p=>p.id===a.linked))a.linked=null   // its project was deleted
  }
  if(x.error)for(let [id,w] of asked){asked.delete(id);w.yes(null)}
  let v=x.view;if(v){
   let had=sheets.get(v.project);sheets.set(v.project,v);asked.get(v.project)?.yes(v);asked.delete(v.project)
   if(!projects.some(p=>p.id===v.project)&&v.room===current)projects=[{id:v.project,title:v.title},...projects]
   if(ui&&had&&(had.rev!==v.rev||had.branch!==v.branch))ui.refreshArtifacts()
  }
  attach()
 }
 function project(){
  let id=at?.linked||projects[0]?.id;if(!id)return Promise.resolve(null)
  if(sheets.has(id))return Promise.resolve(sheets.get(id))
  if(!asked.has(id)){let w={};w.done=new Promise(yes=>w.yes=yes);asked.set(id,w);toApp('linked',{op:'open',id})}
  return asked.get(id).done
 }

 // ---- a scene as the app keeps it, and as the workspace needs it ----
 // The files of a scene come beside it, by their SHA-256. One that is lost is left out, so that the rest can still be used.
 function whole(v){
  let s={...v.state,name:v.title,assets:{}},lost=new Set
  for(let [k,a] of Object.entries(v.state.assets))if(v.assets[a.sha256])s.assets[k]={...a,bytes:v.assets[a.sha256]};else lost.add(k)
  if(lost.size){
   // A combined shape without one of its two shapes is a group with what is left of them, and so is one that is made of it
   let gone=new Set(Object.keys(s.objects).filter(k=>lost.has(s.objects[k].source?.asset)))
   for(let k of gone){let up=s.objects[k].parent;if(s.objects[up]?.kind==='csg')gone.add(up)}
   s.materials=Object.fromEntries(Object.entries(s.materials).map(([k,m])=>[k,lost.has(m.map)?{...m,map:null}:m]))
   s.objects=Object.fromEntries(Object.entries(s.objects).map(([k,o])=>[k,gone.has(k)?{...o,kind:'group',source:{}}:o]))
   s.anim={...s.anim,tracks:s.anim.tracks.filter(t=>!gone.has(t.id)||!t.path.startsWith('source.'))}
   message(lost.size===1?'A file of this scene is missing. The scene is shown without it.':lost.size+' files of this scene are missing. The scene is shown without them.')
  }
  return parts.model.load(JSON.stringify(s))
 }
 const of=v=>({id:v.id,rev:v.rev,linked:v.linked,known:new Set(Object.keys(v.assets))})
 async function keep(scene){
  let mine=at,assets={},state={...scene,assets:Object.fromEntries(Object.entries(scene.assets).map(([k,{bytes,...a}])=>{if(!mine.known.has(a.sha256))assets[a.sha256]=bytes;return[k,a]}))}
  if(!mine.id){
   let linked=mine.linked??projects[0]?.id,v=await request('create',{data:{title:scene.name||'3D scene',state,assets,...(linked?{linked}:{})}});Object.assign(mine,of(v));send('list')
  }else{
   try{mine.rev=(await request('save',{id:mine.id,base:mine.rev,data:{state,kind:'save',assets}})).rev}
   catch(e){if(e.kind==='conflict'&&e.view)setTimeout(()=>which(mine,e.view));if(e.kind==='full')setTimeout(()=>anew(mine,e.message));throw e}
   if(scene.name!==scenes.find(s=>s.id===mine.id)?.title)await request('rename',{id:mine.id,data:{title:scene.name}})   // the name in the list is the name of the scene
  }
  for(let k in assets)mine.known.add(k)
  setTimeout(()=>{if(at===mine)top();fileTold()})
 }
 function which(mine,v){
  if(at!==mine)return
  modalStart('This scene was changed somewhere else');el(modal,'p','Both can be kept: the other one stays in the history.','muted')
  command('save','Save what is shown here',()=>{mine.rev=v.rev;ui.save()}).className='primary';command('folder-open','Show the other one',()=>show(whole(v),of(v)));command('x','Cancel',()=>{});icons()
 }
 // The files of earlier states fill the space of this scene. As a new scene it begins with those that it uses now.
 function anew(mine,why){
  if(at!==mine)return
  modalStart('Save this as a new scene?');el(modal,'p',why,'muted')
  command('save','Save as a new scene',()=>{if(at!==mine)return;at=none(mine.linked);top();ui.save()}).className='primary';command('x','Cancel',()=>{});icons()
 }
 // Files and questions are about a scene that the app has
 async function kept(){if(at.id)return;await ui.save();if(!at?.id)throw Error('The scene has to be saved first.')}
 // Runs something that leaves what is shown, after asking about changes
 function leaving(then){
  if(!ui?.unsaved())return then()
  modalStart('Save your changes?');el(modal,'p','This scene has changes that are not saved.','muted')
  command('save','Save',async()=>{if(await ui.save())then()}).className='primary';command('trash-2','Go on without saving',then);command('x','Cancel',()=>{});icons()
 }

 // ---- the story of a project, over whatever is open: it only shows, and leaves everything as it was ----
 const stage=$('story');let telling=null,told=null
 async function story(id=at?.linked||projects[0]?.id){
  if(telling||!id)return;told?.();let was=document.activeElement,home=was?.closest?.('#linked,#scene'),k=was?.dataset.k,mine=telling={get back(){return was?.isConnected?was:k&&home?.querySelector('[data-k="'+k+'"]')||was},inert:[...behind(),$('linked'),box].map(n=>[n,n.inert])};mine.from=()=>mine.back?.isConnected?mine.back:$('linkedopen')
  for(let [n] of mine.inert)n.inert=true;stage.replaceChildren();stage.hidden=stage.inert=false;stage.style.display='';stage.classList.toggle('night',document.body.classList.contains('dark'));let wait=el(stage,'div','','storywait');el(wait,'p','Opening the story…').setAttribute('role','status');btn(wait,null,'Cancel',untell).focus()
  flow.room(stage,true,{from:mine.from});window.addEventListener('keydown',leave,true)
  try{
   let [p]=await Promise.all([linkedUI.past(id),load()]);if(telling!==mine)return;if(!p)throw Error('The versions of this project could not be read.')
   mine.show=parts.story.openStory(stage,p,{tone:document.body.classList.contains('dark')?'night':'day',reduced:()=>flow.quiet()||detail()==='still',light:detail()==='light'||document.body.classList.contains('fl-lite'),over:untell});mine.show.focus();await mine.show.ready
  }catch(e){if(telling===mine){untell();message(e.message)}}
 }
 const leave=e=>{if(e.key==='Escape'&&telling){e.preventDefault();e.stopImmediatePropagation();untell()}}
 function untell(now=false){
  let mine=telling;if(!mine)return;telling=null;window.removeEventListener('keydown',leave,true);mine.show?.close();for(let [n,was] of mine.inert)n.inert=was
  if(mine.back?.isConnected&&mine.back!==document.body)mine.back.focus({preventScroll:true});else if(document.activeElement&&stage.contains(document.activeElement))document.activeElement.blur()
  let gone=told=()=>{if(told!==gone)return;told=null;mine.show?.dispose();if(!telling){stage.hidden=true;stage.style.display='';stage.replaceChildren()}}
  stage.hidden=true;stage.style.setProperty('display','block','important');flow.room(stage,false,{from:mine.from,now:now===true,then:gone})
 }
 stage.addEventListener('keydown',e=>e.stopPropagation())

 // ---- the workspace ----
 const behind=()=>['side','codepane','agentpane','right'].map($).concat(document.querySelector('main'))
 // The page of the project that is shown, and what the workspace opens out of
 const sheet=()=>$('linked').hidden?null:$('linked').querySelector('.lbody :is(.lpage,.lsheet,.lslide)'),door=()=>sheet()||(from?.isConnected?from:$('sceneopen'))
 // Unpacked as soon as somebody points at the button, so that a click finds it ready
 let text=null
 const code=()=>text??=new Response(new Blob([Uint8Array.from(atob($('sceneCode').textContent),c=>c.charCodeAt(0))]).stream().pipeThrough(new DecompressionStream('deflate'))).text()
 async function load(){
  if(parts)return
  let words=await code()
  if(parts)return
  el(document.head,'style',$('sceneLook').textContent)
  window.sceneLoaded=v=>{parts=v};el(document.head,'script',words).remove();delete window.sceneLoaded;text=null
  if(!parts)throw Error('The 3D workspace could not be started.')
 }
 // A click opens the only scene, asks which of several, or begins with the first example
 function open_(e){
  if(shown||opening)return
  if(!offered())return message('A legal case and a temporary chat cannot hold a 3D scene.')
  if(drafts.has(current))return begin(draft)
  if(scenes.length>1&&e?.currentTarget)return menu(e,[...scenes.map(s=>['box',s.title,()=>openScene(s.id)]),'-',['plus','New 3D scene',()=>begin(()=>show(null))]])
  if(scenes.length)openScene(scenes[0].id);else begin(()=>show(null))
 }
 const openScene=id=>begin(async()=>{let v=await request('open',{id});show(whole(v),of(v))})
 async function begin(work){
  if(opening)return;opening=true;getSelection()?.removeAllRanges();code().catch(()=>{})
  if(!shown){shown=true;from=document.activeElement;box.hidden=box.inert=false;box.style.display='';for(let p of behind())p.inert=true;box.replaceChildren();ground();el(box,'p','Opening the 3D workspace…','fl-said').setAttribute('role','status');let mine=room;grown=flow.grow(box,{from:door,paper:sheet});if(!await grown.done||room!==mine){opening=false;return}}   // drawn first: the first start takes a moment
  try{let mine=room;await load();if(room!==mine||!shown)return;await work()}catch(e){message(e.message);if(!ui)close()}finally{opening=false}
 }
 const DETAIL=['auto','high','light','still'],detail=()=>calm()?'still':DETAIL.includes(prefs['scene.quality'])?prefs['scene.quality']:'auto'
 matchMedia('(prefers-reduced-motion: reduce)').addEventListener('change',()=>ui?.setQuality(detail()))
 // Where the picture will be lies its own ground, in the colour of paper: the page of the project comes to lie on it, and the first picture appears there
 const ground=()=>{let n=el(box,'div','','fl-ground');n.setAttribute('aria-hidden','true');return n}
 function show(scene,mine=none()){
  ui?.close();ui=null;at=mine;box.replaceChildren();el(box,'header');top()
  let first=!!grown&&!grown.shown,mat=first&&ground(),hold=el(box,'div','',first?'scenehold fl-soon':'scenehold'),said=first&&el(box,'p','Opening the 3D workspace…','fl-said')
  const ready=()=>{if(!first)return;first=false;clearTimeout(late);said.remove();hold.classList.remove('fl-soon');Promise.resolve(grown?.ready()).then(()=>mat.remove())};let late=first&&setTimeout(ready,SOON);said&&said.setAttribute('role','status')
  ui=parts.ui.openScene(hold,{
   saved:!!mine.id,ready,changed:()=>setTimeout(fileTold),modal:on=>{let head=box.querySelector('header');if(head)head.inert=on},
   ...(scene?{scene}:{}),labels:{close:'Close the 3D workspace'},quality:detail(),onQuality:q=>{if(DETAIL.includes(q))setPref('scene.quality',q)},
   save:keep,close:()=>close(),
   // Another scene takes the place of this one: it has no record yet, so that saving it makes one and never writes over the scene that was open. Gives back what undoes that.
   fresh:()=>{let was=at;at=none();top();return()=>{at=was;top()}},
   budget:project,budgetScene:costs,
   // Words and values of a project change only in the project, after its own review
   openArtifact:name=>words(id=>linkedUI.openAt(id,name)),editArtifact:(artifact,block,text)=>words(id=>linkedUI.propose(id,[{artifact,block,text}])),editArtifacts:list=>words(id=>linkedUI.propose(id,list)),
   artifactTexture:async name=>{let v=await project();return v?.artifacts.some(a=>a.kind===name)?v:null},
   askModel:async({prompt},{signal})=>{
    await kept();if(signal.aborted)throw new DOMException('Stopped.','AbortError');let w=request('ask',{id:at.id,data:{prompt}})
    signal.addEventListener('abort',()=>{waits=waits.filter(x=>x.op!=='ask');send('stop')},{once:true});return w
   },
   exportFile:async file=>{await kept();let v=await request('sceneSave',{id:at.id,format:file.kind,data:parts.model.toBase64(file.bytes)},'sceneSave');return v.cancelled?null:{name:v.file}},
   importFile:async()=>{await kept();let v=await request('sceneImport',{id:at.id},'sceneImport');return v.cancelled?null:{name:v.name,bytes:parts.model.fromBase64(v.bytes)}}})
  ui.focus();setTimeout(fileTold)
 }
 async function words(work){let v=await project();if(!v)throw Error('This chat has no project with this document.');return work(v.project)}
 // The costs of a project as a scene, with the words and in the colour of its documents
 function costs(v){
  let c=parts.charts,w=v.words||{},cost=w.cost||'Cost',words=v.language==='ne'?{others:n=>`अन्य (${n})`,total:'जम्मा'}:{},table=c.budgetTable(v,null,{...words,cost}),title=[v.title,w.budget||'Budget'].filter(Boolean).join(' · ')
  let made=c.chartScene({...table,title},{words}),accent=v.artifacts?.find(a=>a.kind==='invitation')?.style?.accent
  if(/^#[0-9a-f]{6}$/i.test(accent||'')){let color=[1,3,5].map(i=>parseInt(accent.slice(i,i+2),16)/255);/* a colour as light as the wall would hide the bars */if(color[0]*.21+color[1]*.72+color[2]*.07<.8)return{...made,materials:Object.fromEntries(Object.entries(made.materials).map(([k,m])=>[k,m.name===cost?{...m,color}:m]))}}
  return made
 }
 // The costs of a project as a scene of their own, from the project
 function budget(v){
  if(!offered())return message('A legal case and a temporary chat cannot hold a 3D scene.')
  let make=()=>begin(()=>show(costs(v),none(v.project)))
  if(shown)leaving(make);else if(drafts.has(current))begin(draft).then(()=>{if(ui)leaving(make)});else make()
 }
 function draft(){let left=drafts.get(current);show(left.scene,left.at);ui.setScene(left.scene);drafts.delete(current)}
 function close(back=true){
  if(!shown)return
  let old=ui,g=grown,gone=()=>{box.hidden=true;box.style.display='';box.replaceChildren();g?.tidy()};ui=grown=at=null;shown=false;note=''
  // For the page it is closed at once; its picture still goes back to where it came from
  if(g&&back){box.hidden=true;box.style.setProperty('display','flex','important');box.inert=true;g.back().then(ok=>{old?.close();if(ok)gone()})}else{old?.close();gone()}
  for(let p of behind())p.inert=false;fileTold();
  if(back)[from,$('sceneopen'),q].find(n=>n?.isConnected&&n!==document.body&&!n.closest('[hidden],[inert]'))?.focus()   // the button that opened it can be gone with its page
 }
 function top(){
  let head=box.querySelector('header');if(!head)return
  let held=head.contains(document.activeElement)?document.activeElement.dataset.k:'',key=(node,k)=>{node.dataset.k=k;return node};head.replaceChildren();icon(head,'box')
  if(scenes.length>1&&at.id){let s=key(el(head,'select'),'scenes');s.setAttribute('aria-label','3D scenes of this chat');for(let v of scenes)el(s,'option',v.title).value=v.id;s.value=at.id;s.onchange=()=>{let id=+s.value;s.value=at.id;leaving(()=>openScene(id))}}
  else el(head,'strong','3D workspace','clip')
  el(head,'span',note?note+'…':'','scenenote muted').setAttribute('role','status');el(head,'div','','grow')
  if(projects.length)key(btn(head,'play','Play the story',()=>story(),'How this project came about, as a short film'),'story')
  key(btn(head,'history','History',past,'Earlier states of this scene'),'past').disabled=!at.id
  key(btn(head,'ellipsis','',e=>menu(e,[['plus','New 3D scene',()=>leaving(()=>begin(()=>show(null)))],...(at.id?['-',['trash-2','Delete this scene…',remove,true]]:[])]),'Options for this scene'),'more')
  icons();if(held)head.querySelector('[data-k='+held+']')?.focus()
 }
 const failed=e=>message(e.message)
 function remove(){confirmBox('Delete this scene?','The scene, its history and the files that were added to it are erased. The chat and files you exported stay.','Delete',async()=>{try{await request('delete',{id:at.id});close()}catch(e){failed(e)}})}
 async function past(){
  let mine=at,v;try{v=await request('revisions',{id:mine.id})}catch(e){return failed(e)}
  if(at!==mine||modal.open)return
  modalStart('History of the scene');let row=el(modal,'div','','row'),name=el(row,'input');name.placeholder='Name of a checkpoint';name.maxLength=80;name.setAttribute('aria-label','Name of a checkpoint')
  btn(row,'bookmark','Save checkpoint',async()=>{
   let label=name.value.trim();if(!label)return name.focus()
   try{if(ui.unsaved()&&!await ui.save())return;await request('checkpoint',{id:mine.id,base:mine.rev,data:{label}});modal.close();message('Checkpoint saved.')}catch(e){failed(e)}
  })
  let list=el(modal,'div','','scenepast')
  for(let r of v.list){
   let d=el(list,'div','','row'),t=el(d,'div');el(t,'b',r.label||HOW[r.kind]||r.kind);el(t,'small',new Date(r.at*1000).toLocaleString([],{dateStyle:'medium',timeStyle:'short'}))
   if(r.rev===mine.rev)el(d,'span','Now','muted');else btn(d,'rotate-ccw','Restore',()=>{modal.close();back(r.rev)},'Restore '+(r.label||'the state of '+t.lastChild.textContent))
  }
  icons()
 }
 // What is shown now is saved first, so that going back loses nothing
 async function back(rev){try{if(ui.unsaved()&&!await ui.save())return;let v=await request('restore',{id:at.id,base:at.rev,data:{rev}});show(whole(v),of(v));message('Restored.')}catch(e){failed(e)}}

 // Keys pressed in the workspace are for it alone, not for the chat behind it.
 // Those that mean the same everywhere in it also work from its header
 box.addEventListener('keydown',e=>{if(!e.target.closest('.scenehold'))ui?.key(e);if(!(e.metaKey&&['+','=','-','0',','].includes(e.key)))e.stopPropagation()})
 return{receive,linked,attach,roomIs,offered,open:open_,budget,story,focus:()=>ui?.focus(),unsaved:()=>{if(all.length)for(let id of drafts.keys())if(!all.some(r=>r[0]===id))drafts.delete(id);return drafts.size>0||!!ui?.unsaved()}}
})()
