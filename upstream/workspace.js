// Code workspace: files, editor, search, Git and terminals. All disk and process work happens in devspace.py.
const dev={on:false,chat:true,folder:null,recent:[],tabs:[],active:null,open:new Set(),cache:new Map(),status:null,list:'files',terms:[],term:null,showTerm:false,waiting:new Map(),next:1,ready:false,fresh:0,drafts:new Map()}   // drafts: folder → the commit message begun in it
const codepane=$('codepane'),devlist=$('devlist'),editorBox=$('editor'),termviews=$('termviews')
const askHost=(op,args={})=>new Promise((ok,no)=>{let id=dev.next++;dev.waiting.set(id,[ok,no]);post('dev',{op,id,root:dev.folder?.path,args})})
const tell=(op,v={})=>post('dev',{op,...v})
const fileName=p=>p.replace(/\/$/,'').split('/').pop(),folderOf=p=>p.includes('/')?p.slice(0,p.lastIndexOf('/')):''
function failure(e){if(e.message.length<90)return message(e.message,'OK',()=>{});modalStart('That did not work');let a=el(modal,'pre',e.message);a.style.cssText='white-space:pre-wrap;font:12px ui-monospace,monospace;max-height:40vh;overflow:auto';command('check','OK',()=>{}).focus();icons()}
const attempt=async(op,args)=>{try{return await askHost(op,args)??true}catch(e){failure(e);return null}}
const unsaved=()=>dev.tabs.filter(t=>t.dirty)
function choice(title,text,options){title=clearText(title);text=text&&clearText(text);modalStart(title);if(text)el(modal,'p',text,'muted');for(let [n,label,fn,style] of options){let a=command(n,label,fn);if(style)a.className=style}command('x','Cancel',()=>{});icons()}

async function codeMode(on=!dev.on){
 dev.on=on;codepane.hidden=!on;document.body.classList.toggle('code',on);$('codebutton').classList.toggle('selected',on)
 if(on){if(!right.hidden)workspace(false);dev.chat=dev.chat&&innerWidth>=1100;layout();if(!dev.ready){dev.ready=true;let v=await attempt('start');if(v)await entered(v)}else recheck();dev.active?.area?.focus();if(dev.on&&!modal.open&&(document.activeElement===document.body||!document.activeElement.getClientRects().length))[...codepane.querySelectorAll('button')].find(b=>b.getClientRects().length)?.focus()}   // without an open file the keyboard would stay in the hidden chat
 else{document.body.classList.remove('nochat');flow.panel($('agentpane'),false);lastAuto='';if(rows.length)draw();q.focus()}
}
function layout(){document.body.classList.toggle('nochat',dev.on&&(!dev.chat||agentUI.on));flow.panel($('agentpane'),dev.on&&agentUI.on);$('devterm').hidden=!dev.showTerm;for(let [id,on] of [['agentbutton',agentUI.on],['chatbutton',dev.chat&&!agentUI.on],['termbutton',dev.showTerm]]){$(id).classList.toggle('on',on);$(id).setAttribute('aria-pressed',!!on)}applyPrefs();$('devreveal').hidden=!side.hidden;fitTerminals()}
function remember(){clearTimeout(remember.t);let f=dev.folder?.path;remember.t=setTimeout(()=>{if(f&&f===dev.folder?.path)tell('remember',{state:{open:dev.tabs.filter(t=>t.path&&t.kind==='file').map(t=>t.path),active:dev.active?.path||'',folders:[...dev.open].slice(0,300),list:dev.list,height:document.body.style.getPropertyValue('--term')}})},400)}

// ---- folder
async function entered(v){
 dev.recent=v.recent;let was=dev.folder?.path,now=v.folder?.path,moved=now!==was;if(moved&&was)dev.drafts.set(was,devlist.querySelector('#commitbox')?.value??dev.message??'');dev.folder=v.folder
 // Nothing of the old folder stays: its list, its search results and its commit message would act on the new one.
 if(moved){dev.message=dev.drafts.get(now)||'';devlist.replaceChildren();for(let t of dev.tabs)t.box.remove();dev.tabs=[];dev.active=null;dev.cache.clear();dev.open.clear();dev.status=null;tally();editorBox.replaceChildren()}
 if(dev.folder&&moved){let s=dev.folder.state||{};dev.list=s.list||'files';dev.open=new Set(s.folders||[]);if(s.height)document.body.style.setProperty('--term',s.height);drawSide();await refreshList();for(let p of s.open||[]){if(dev.folder?.path!==now)return;await openFile(p,0,true)}if(dev.folder?.path!==now)return;let t=dev.tabs.find(t=>t.path===s.active)||dev.tabs[0];if(t)activate(t)}
 drawSide();drawTabs();if(!dev.tabs.length)welcome();if(moved){agentLoad();await refreshGit();drawSide()}   // Git may take minutes, for example during a push
}
function leaveFolder(then){let n=unsaved();if(!n.length)return then();choice('Save your changes first?',n.map(t=>t.name).join(', ')+(n.length===1?' has':' have')+' unsaved changes.',[['save','Save all and continue',async()=>{if(await saveAll())then()},'primary'],['trash-2','Discard changes and continue',then,'danger']])}   // the tabs and their changes go when another folder has really been entered (entered), not before
const chooseFolder=()=>leaveFolder(async()=>{if(!dev.on)await codeMode(true);let v=await attempt('choose');if(v&&v!==true)await entered(v)})
const openFolder=path=>leaveFolder(async()=>{let v=await attempt('open',{path});if(v)await entered(v)})
function folderMenu(e){menu(e,[['folder-open','Open another folder…',chooseFolder],...dev.recent.filter(r=>r[0]!==dev.folder?.path&&r[2]).slice(0,6).map(r=>['folder',r[1],()=>openFolder(r[0])]),dev.folder&&'-',dev.folder&&['external-link','Reveal in Finder',()=>attempt('reveal',{path:''})],dev.folder&&['copy','Copy path',()=>post('copy',{text:dev.folder.path})],dev.folder&&['folder-minus','Remove from list',()=>leaveFolder(async()=>{let v=await attempt('forget',{path:dev.folder.path});if(v){await entered(v);message('Removed from the list. The folder itself was not touched.','OK',()=>{})}})]])}
function trustBox(then){choice('Trust this folder?','DENBOX AI then uses Git in it, but runs no program that the folder names. Git in the terminal does run such programs. Trust it only if you made it or know where it came from. Without trust you can still view and edit files.',[['shield-check','Trust this folder',async()=>{let v=await attempt('trust');if(v){dev.folder=v.folder;await refreshGit();drawSide();then?.()}},'primary']])}
function welcome(){
 editorBox.replaceChildren();let a=el(editorBox,'div','','welcome');el(a,'h1',dev.folder?dev.folder.name:'Work on code');el(a,'p',dev.folder?'Pick a file on the left, or press ⌘P to find one by name.':'Open a folder to edit its files, search them, use Git and run a terminal. Your files stay on this Mac, unless you send them elsewhere with Git Push, a command or a cloud model.')
 if(!dev.folder){btn(a,'folder-open','Open folder',chooseFolder).className='primary';for(let [p,n,there] of dev.recent){let b=btn(a,'folder',n,()=>openFolder(p),p);b.className='old';b.disabled=!there;el(b,'small',there?p:'Not found')}}
 icons()
}

// ---- side list
async function refreshList(){
 // The old listing stays visible until the new one is complete.
 let fresh=new Map(),path=dev.folder?.path,want=['',...[...dev.open].sort()]
 for(let d of want){if(d&&!fresh.has(folderOf(d)))continue;try{fresh.set(d,await askHost('tree',{rel:d}))}catch(e){if(path!==dev.folder?.path)return;dev.open.delete(d);if(!d)failure(e)}if(path!==dev.folder?.path)return}
 for(let [d,v] of dev.cache)if(dev.open.has(d)&&!want.includes(d))fresh.set(d,v)
 dev.cache=fresh
}
async function refresh(){await refreshList();if(dev.list==='files')drawSide();await refreshGit()}
async function refreshGit(){if(!dev.folder)return;let path=dev.folder.path,s;try{s=await askHost('status')}catch(e){s={trusted:true,repo:true,error:e.message,staged:[],changed:[],conflicts:[]}}if(path===dev.folder?.path)dev.status=s}
const refreshAll=async()=>{if(!dev.folder)return;await refresh();drawSide()}
function gitMarks(){let s=dev.status,m=new Map();if(s?.repo)for(let [k,l] of [['staged',s.staged],['changed',s.changed],['conflicts',s.conflicts]])for(let [p,c] of l)if(p.startsWith(s.prefix||''))m.set(p.slice((s.prefix||'').length),c);return m}
function leaf(root,n,name,fn,depth=0,title){let a=el(root,'div','','leaf'),b=btn(a,n,name,fn,title||name);b.style.paddingLeft=6+depth*13+'px';return a}
// A list that is drawn again, for one after a command in the terminal has printed, gives the keyboard back to where it was.
const sideKey=b=>{if(b.id)return b.id;let a=b.closest('.leaf'),g=a;if(a?.dataset.commit)return a.dataset.commit;while(g&&!g.classList.contains('label'))g=g.previousElementSibling;return[a?.dataset.path??'',g?.textContent||'',b.title].join('\n')}
function sideFocus(){
 let b=document.activeElement;if(b===devlist||!devlist.contains(b))return;let key=sideKey(b),at=b.id==='commitbox'&&[b.selectionStart,b.selectionEnd,b.scrollTop]
 let until=Date.now()+3000   // the history arrives a moment after the rest
 sideFocus.back=()=>{if(document.activeElement!==document.body||Date.now()>until)return;let n=[...devlist.querySelectorAll('button,textarea,input')].find(x=>sideKey(x)===key);if(!n)return
  if(n.classList.contains('act'))n.closest('.leaf').querySelector('button').focus({preventScroll:true});n.focus({preventScroll:true});if(at){n.setSelectionRange(at[0],at[1]);n.scrollTop=at[2]}}
}
function drawSide(){
 let f=dev.folder;$('foldername').textContent=f?f.name:'No folder';$('folderbutton').title=f?f.shown:'Open a folder'
 for(let [k,id] of [['files','tabfiles'],['search','tabsearch'],['git','tabgit']]){$(id).classList.toggle('on',dev.list===k);$(id).setAttribute('aria-pressed',dev.list===k)}
 let n=dev.status?.repo?dev.status.changed.length+dev.status.staged.length+dev.status.conflicts.length:0;$('tabgit').lastChild.textContent='Git'+(n?' '+n:'')
 if(dev.list==='search'&&devlist.querySelector('#devfind')&&f)return
 let top=devlist.scrollTop,message_=devlist.querySelector('#commitbox')?.value||dev.message||'';dev.message=message_;sideFocus();devlist.replaceChildren();if(!f)return
 ;({files:drawTree,search:drawSearch,git:drawGit})[dev.list]();icons();devlist.scrollTop=top;sideFocus.back?.()
}
function showList(k){dev.list=k;devlist.replaceChildren();if(agentUI.on&&!devlist.offsetParent){agentUI.on=false;layout()}drawSide();remember();if(k==='search')devlist.querySelector('input')?.focus();if(k==='git')refreshGit().then(drawSide)}
function drawTree(){
 let marks=gitMarks(),row=el(devlist,'div','','gitrow');btn(row,'file-plus','',()=>make('',false),'New file');btn(row,'folder-plus','',()=>make('',true),'New folder');btn(row,'refresh-cw','',refreshAll,'Refresh');btn(row,'text-search','',quickOpen,'Find file by name (⌘P)')
 const level=(dir,depth)=>{let v=dev.cache.get(dir);if(!v)return
  for(let [name,folder,link] of v.entries){let path=dir?dir+'/'+name:name,open=dev.open.has(path)
   let a=leaf(devlist,folder?(open?'folder-open':'folder'):link?'link':'file',name,async()=>{if(!folder)return openFile(path);if(open)dev.open.delete(path);else{dev.open.add(path);if(!dev.cache.has(path)){let v=await attempt('tree',{rel:path});if(v)dev.cache.set(path,v);else dev.open.delete(path)}}remember();drawSide()},depth,path)
   a.dataset.path=path;a.classList.toggle('on',dev.active?.path===path);if(dev.active?.path===path)a.firstChild.setAttribute('aria-current','true');a.oncontextmenu=e=>fileMenu(e,path,folder);
   // what the right button offers, also without one: a button in the row, and Shift-F10
   btn(a,'ellipsis','',e=>fileMenu(e,path,folder),'Options for '+name).classList.add('opts');a.onkeydown=e=>{if(e.key==='F10'&&e.shiftKey)fileMenu(e,path,folder)};if(folder)a.firstChild.setAttribute('aria-expanded',open)
   let m=marks.get(path)||(folder&&[...marks.keys()].some(k=>k.startsWith(path+'/'))?'•':'');if(m)el(a,'em',m==='?'?'N':m,'g'+(m==='?'?'q':m==='•'?'M':m))
   if(folder&&open)level(path,depth+1)
  }
  if(v.more)el(devlist,'p',v.more+' more items are not shown.','muted')}
 level('',0);if(dev.cache.has('')&&!dev.cache.get('').entries.length)el(devlist,'p','This folder is empty.','muted')
}
function fileMenu(e,path,folder){menu(e,[folder&&['file-plus','New file here',()=>make(path,false)],folder&&['folder-plus','New folder here',()=>make(path,true)],['pencil','Rename or move',()=>form('New path inside '+dev.folder.name,path,async to=>{if(!to||to===path)return;let v=await attempt('move',{path,to});if(!v)return;for(let t of dev.tabs)if(t.path===path||t.path?.startsWith(path+'/')){t.path=v.path+t.path.slice(path.length);t.name=fileName(t.path)}dev.open=new Set([...dev.open].map(d=>d===path||d.startsWith(path+'/')?v.path+d.slice(path.length):d));remember();drawTabs();refreshAll()})],['external-link','Reveal in Finder',()=>attempt('reveal',{path})],['copy','Copy path',()=>post('copy',{text:dev.folder.path+'/'+path})],'-',['trash-2','Move to Trash',()=>confirmBox('Move “'+fileName(path)+'” to the Trash?',(folder?'The folder and everything in it go':'It goes')+' to the macOS Trash, where you can get it back.','Move to Trash',async()=>{if(await attempt('delete',{path})){dev.open.delete(path);await recheck();refreshAll()}}),true]])}
const make=(dir,folder)=>form(folder?'New folder':'New file','',async name=>{if(!name)return;let v=await attempt('create',{folder:dir,name,directory:folder});if(!v)return;if(dir)dev.open.add(dir);await refreshAll();if(!folder)openFile(v.path)})
function quickOpen(){
 if(!dev.folder)return message('Open a folder first');modalStart('Go to file');let input=el(modal,'input'),box=el(modal,'div');input.placeholder='Type part of a name…';input.setAttribute('aria-label','File name');let turn=0
 const look=async()=>{let n=++turn,v=await attempt('names',{term:input.value.trim()});if(!v||n!==turn||!modal.open)return;box.replaceChildren();for(let p of v.files.slice(0,12))btn(box,'file',p,()=>{modal.close();openFile(p)});if(!v.files.length)el(box,'p',v.cut?'No match so far, but this folder is so large that not every file was looked at.':'No file has that name.','muted');if(v.left)el(box,'p','Not looked into: '+v.left.join(', '),'muted');icons()}
 input.oninput=look;input.onkeydown=e=>{if(e.key==='Enter')box.querySelector('button')?.click()};look();input.focus()
}
function drawSearch(){
 let input=el(devlist,'input');input.id='devfind';input.placeholder='Search in all files';input.setAttribute('aria-label','Search in all files');let row=el(devlist,'label','','muted'),box=el(row,'input');box.type='checkbox';box.style.cssText='width:auto;margin:8px 6px';row.append('Match capitals');let out=el(devlist,'div'),turn=0,timer
 const go_=async()=>{let n=++turn,term=input.value;out.replaceChildren();if(term.length<2)return;el(out,'p','Searching…','muted');let v;try{v=await askHost('search',{term,case:box.checked})}catch(e){out.replaceChildren();return failure(e)}if(n!==turn)return
  out.replaceChildren();el(out,'p',v.hits.length?v.hits.length+(v.cut?' shown, search cut short':v.hits.length===1?' line':' lines')+' in '+v.files+(v.files===1?' file':' files'):v.cut?'Nothing found before the time limit.':'Nothing found.','muted');if(v.left)el(out,'p','Not searched: '+v.left.join(', '),'muted');let last=''
  for(let [p,line,at,text] of v.hits){if(p!==last){leaf(out,'file',fileName(p),()=>openFile(p),0,p);last=p}let b=el(out,'button',line+'  '+text,'snippet');b.title=p+', line '+line;b.onclick=()=>openFile(p,line)}icons()}
 input.oninput=()=>{clearTimeout(timer);timer=setTimeout(go_,250)};input.onkeydown=e=>{if(e.key==='Enter'){clearTimeout(timer);go_()}};box.onchange=go_
}
// A step of Git that takes longer than a second says so.
function gitWaits(){if(gitWaits.on&&gitWaits.slow&&dev.list==='git'&&!$('gitwait')){let p=document.createElement('p');p.id='gitwait';p.className='muted';p.textContent='Git is working…';p.setAttribute('role','status');devlist.prepend(p)}}
async function gitRun(op,args){gitWaits.on=(gitWaits.on||0)+1;let t=setTimeout(()=>{gitWaits.slow=true;gitWaits()},1000);try{return await attempt(op,args)}finally{clearTimeout(t);if(!--gitWaits.on){gitWaits.slow=false;$('gitwait')?.remove()}}}
async function gitDo(op,args){let v=await gitRun(op,args);await refreshGit();drawSide();if(dev.active?.kind==='diff'&&!dev.active.commit)reloadDiff(dev.active);return v}
function drawGit(){
 let s=dev.status;if(!s)return
 if(!s.trusted){el(devlist,'p','Git is off until you trust this folder.','muted');btn(devlist,'shield-check','Trust this folder',()=>trustBox()).className='primary';return}
 gitWaits();if(s.tools===false){el(devlist,'p',"Git needs Apple's free command line tools, and they are not on this Mac yet.",'muted');btn(devlist,'download',"Install Apple's tools",async()=>{let v=await attempt('tools');if(v?.said)message(v.said)}).className='primary';return}
 if(!s.repo){el(devlist,'p','This folder has no Git history yet.','muted');btn(devlist,'git-branch','Start tracking with Git',()=>gitDo('init')).className='primary';return}
 if(s.error){el(devlist,'p',s.error,'muted');return}
 let row=el(devlist,'div','','gitrow'),branch=btn(row,'git-branch',s.branch,branchMenu,'Switch branch');branch.classList.add('branch');branch.setAttribute('aria-label','Branch '+s.branch+', switch branch')
 const count_=(b,word,n)=>{if(n)b.setAttribute('aria-label',word+', '+n+(n===1?' commit':' commits'))}
 let pull=btn(row,'arrow-down',s.behind?String(s.behind):'',async()=>{let v=await gitDo('pull');if(v){message(v.said.split('\n').pop()||'Up to date');recheck();refreshAll()}},'Pull');pull.disabled=!s.upstream;count_(pull,'Pull',s.behind)
 count_(btn(row,'arrow-up',s.ahead?String(s.ahead):'',pushBox,'Push'),'Push',s.ahead)
 let box=el(devlist,'textarea');box.id='commitbox';box.rows=2;box.placeholder='Commit message';box.setAttribute('aria-label','Commit message');box.value=dev.message;let count=s.staged.length+(s.stagedMore||0),running=false;const send=async()=>{running=true;ready();let v=await gitRun('commit',{text:box.value});if(v){box.value=dev.message='';message('Committed '+v.commit)}await refreshGit();drawSide()},save=btn(devlist,'check',count?'Commit '+count+(count===1?' file':' files'):'Commit',()=>s.who?.known===false?whoBox(s.who,send):send());save.className='primary';save.style.width='100%'
 const ready=()=>save.disabled=running||!count||!box.value.trim();box.oninput=()=>{dev.message=box.value;ready()};ready();if(!s.staged.length&&s.changed.length)el(devlist,'p','Press + to choose what goes in the commit.','muted');if(unsaved().length)el(devlist,'p',unsaved().length+' open file(s) have unsaved changes that Git cannot see yet.','muted')
 const inside=p=>p.startsWith(s.prefix||''),group=(name,items,kind,more,whole)=>{if(!items.length)return;let l=el(devlist,'div','','label');el(l,'span',name);if(kind==='changed')btn(l,'plus','',()=>gitDo('stage',{paths:items.map(i=>i[0])}),'Stage all shown');if(kind==='staged')btn(l,'minus','',()=>gitDo('unstage',{paths:items.flatMap(i=>i[2]?[i[0],i[2]]:[i[0]])}),'Unstage all shown')
  for(let [p,c,old] of items){let a=leaf(devlist,'file',whole?p:fileName(p),()=>openDiff(p,kind==='staged',c==='?'),0,old?old+' → '+p:p);a.dataset.path=p
   if(kind!=='staged'){if(kind==='changed'&&!p.endsWith('/'))btn(a,'undo-2','',()=>confirmBox('Discard changes to “'+fileName(p)+'”?','Your current version goes to the macOS Trash first, so you can still get it back.'+(dev.tabs.some(t=>t.dirty&&(s.prefix||'')+t.path===p)?' Unsaved edits in the open tab stay in the tab.':''),'Discard changes',async()=>{await gitDo('discard',{path:p});recheck();refreshAll()}),'Discard changes').classList.add('act');btn(a,'plus','',()=>gitDo('stage',{paths:[p]}),kind==='conflicts'?'Mark as resolved':'Stage').classList.add('act')}
   else btn(a,'minus','',()=>gitDo('unstage',{paths:old?[p,old]:[p]}),'Unstage').classList.add('act')
   el(a,'em',c==='?'?'N':c,'g'+(c==='?'?'q':c))}
  if(more)el(devlist,'p',more+' more are not shown.','muted')}
 // Git works on the whole project, also when only a folder of it is open. What lies outside that folder is named with its whole place.
 const both=(name,items,kind,more)=>{let here=items.filter(i=>inside(i[0])),out=items.filter(i=>!inside(i[0]));group(name,here,kind,out.length?0:more);group(name+', outside this folder',out,kind,more,true)}
 both('Conflicts',s.conflicts,'conflicts');both('In this commit',s.staged,'staged',s.stagedMore);group('Changes',s.changed,'changed',s.changedMore);if(!s.staged.length&&!s.changed.length&&!s.conflicts.length)el(devlist,'p','Nothing has changed since the last commit.','muted')
 if(s.inner?.length)el(devlist,'p',s.inner.length===1?'Not part of these commits, because it is a project of its own: '+s.inner[0]+'. Open that folder to work with it.':'Not part of these commits, because they are projects of their own: '+s.inner.join(', ')+'. Open such a folder to work with it.','muted')
 let l=el(devlist,'div','','label');el(l,'span','History');let h=el(devlist,'div');askHost('log').then(v=>{if(!h.isConnected)return;for(let [id,text,who,when] of v.log){let a=leaf(h,'git-commit-horizontal',text,()=>openCommit(id),0,id+' · '+who+' · '+when);a.dataset.commit=id;a.firstChild.setAttribute('aria-label',[text,id,who,when].join(', '))}if(!v.log.length)el(h,'p','No commits yet.','muted');icons();sideFocus.back?.()}).catch(()=>{})
}
// Asked once, before the first commit in a project for which Git knows no name.
function whoBox(who,then){
 modalStart('Who makes these commits?');el(modal,'p','Git writes a name and an address into every commit, and everyone who gets a copy of the project can read them.')
 let field=(label,value)=>{el(modal,'label',label);let i=el(modal,'input');i.value=value||'';i.maxLength=100;i.setAttribute('aria-label',label);return i},name=field('Name',who.name),mail=field('Email address (may stay empty)',who.email)
 let row=el(modal,'div','','row'),save=btn(row,'check','Save and commit',async()=>{save.disabled=true;let v=await attempt('identify',{name:name.value.trim(),email:mail.value.trim()});if(!v)return ready();modal.close();then()});save.className='primary';btn(row,'x','Cancel',()=>modal.close())
 const ready=()=>save.disabled=!name.value.trim();name.oninput=ready;name.onkeydown=mail.onkeydown=e=>{if(e.key==='Enter'&&!save.disabled)save.click()};ready();icons();name.focus()
}
async function branchMenu(e){let at={clientX:e.clientX,clientY:e.clientY,preventDefault(){},stopPropagation(){},currentTarget:e.currentTarget},v=await attempt('branches');if(!v)return;const to=(name,create)=>{if(unsaved().length)return message('Save or close your unsaved files first','OK',()=>{});gitDo('switch',{name,create}).then(v=>{if(v){message('Now on '+name+(v.said||''));recheck();refreshAll()}})};menu(at,[...v.branches.slice(0,15).map(b=>[b===dev.status.branch?'check':'git-branch',b,()=>b!==dev.status.branch&&to(b,false),false,b===dev.status.branch]),'-',['plus','New branch…',()=>form('New branch name','',n=>n&&to(n,true))]])}
async function pushBox(){let v=await attempt('remotes');if(!v)return;if(!v.remotes.length)return message('This repository has no remote to push to.','OK',()=>{});choice('Push “'+dev.status.branch+'”?','This uploads your commits. Anyone who can read the destination will see them.',v.remotes.map(([n,url])=>['arrow-up',n+' · '+url,async()=>{message('Pushing…');let r=await gitDo('push',{remote:n});if(r)message(r.said)},'primary']))}

// ---- tabs and editor
function drawTabs(){
 let box=$('devtabs');box.replaceChildren();for(let t of dev.tabs){let a=el(box,'div','','tab'+(t===dev.active?' on':'')+(t.dirty?' dirty':''));let b=btn(a,null,t.name,()=>activate(t),t.path||t.name);if(t===dev.active)b.setAttribute('aria-current','true');btn(a,'x','',()=>closeTab(t),'Close '+t.name).className='x';t.handle=a;tabName(t)}
 icons();dev.active?.handle?.scrollIntoView({block:'nearest',inline:'nearest'})
}
function activate(t){
 dev.active=t;for(let o of dev.tabs)o.box.hidden=o!==t;if(!t){welcome();drawTabs();return drawStatus()}
 editorBox.querySelector('.welcome')?.remove();if(!t.box.isConnected)editorBox.append(t.box);drawTabs();for(let a of devlist.querySelectorAll('.leaf'))if(dev.list==='files'){let on=a.dataset.path===t.path;a.classList.toggle('on',on);on?a.firstChild.setAttribute('aria-current','true'):a.firstChild.removeAttribute('aria-current')}t.area?.focus();drawStatus();remember()
}
function closeTab(t=dev.active){
 if(!t)return;const shut=()=>{t.dirty=false;let i=dev.tabs.indexOf(t);if(i<0)return;dev.tabs.splice(i,1);t.box.remove();tally();activate(dev.active===t?dev.tabs[Math.min(i,dev.tabs.length-1)]||null:dev.active);remember()}
 if(!t.dirty)return shut();choice('Save changes to “'+t.name+'”?','',[['save','Save',async()=>{if(await save(t))shut()},'primary'],['trash-2','Don’t save',shut,'danger']])
}
function tally(){let n=unsaved().length;if(n!==tally.n)tell('unsaved',{n});tally.n=n}
const language=name=>{let n=fileName(name).toLowerCase(),x=n.includes('.')?n.split('.').pop():n;return hljs.getLanguage(x)?x:null}
async function openFile(path,line=0,quiet=false){
 let root=dev.folder?.path,t=dev.tabs.find(t=>t.path===path&&t.kind!=='diff')
 if(!t){let v;try{v=await askHost('read',{path})}catch(e){return quiet?null:failure(e)}if(root!==dev.folder?.path)return null;t=dev.tabs.find(t=>t.path===path&&t.kind!=='diff')||addTab(v.image?{kind:'image',path,name:fileName(path),image:v.image}:{kind:'file',path,name:fileName(path),saved:v.text,text:v.text,hash:v.hash,ends:v.ends,readonly:v.readonly})}
 activate(t);if(line)goLine(t,line);return t
}
function addTab(t){
 t.box=document.createElement('div');t.box.className=t.kind==='file'?'editbox':t.kind==='image'?'picture':'difftext';if(t.kind==='image'){let i=el(t.box,'img');i.src=t.image;i.alt=t.name}if(t.kind==='file')makeEditor(t);dev.tabs.push(t);return t
}
function newTab(text='',ext='txt'){if(!dev.folder)return message('Open a folder first');let t=addTab({kind:'file',path:null,name:'untitled-'+ ++dev.fresh+'.'+ext,saved:'',text,hash:null,ends:'lf'});changed(t);activate(t);return t}
function makeEditor(t){
 let gutter=el(t.box,'pre','','gutter'),code=el(t.box,'div','','codearea'),paintBox=el(el(code,'pre'),'code'),area=el(code,'textarea');t.area=area;t.gutter=gutter;t.paint=paintBox;t.code=code;area.spellcheck=false;area.wrap='off';area.setAttribute('autocorrect','off');area.setAttribute('autocapitalize','off');area.setAttribute('aria-label','Contents of '+t.name);area.value=t.text;area.readOnly=!!t.readonly;repaint(t)
 gutter.setAttribute('aria-hidden','true');paintBox.parentNode.setAttribute('aria-hidden','true')   // the numbers and the coloured copy are only seen: VoiceOver reads the text once
 if(!t.readonly)area.setAttribute('aria-description','Tab indents. Press Escape, then Tab, to leave the editor.')
 area.onscroll=()=>{gutter.style.transform='translateY('+-area.scrollTop+'px)';paintBox.parentNode.style.transform='translate('+-area.scrollLeft+'px,'+-area.scrollTop+'px)'}
 area.oninput=()=>{t.text=area.value;changed(t);repaint(t)};area.onkeyup=area.onclick=drawStatus;area.onkeydown=e=>editKey(t,e)
}
function changed(t){let was=t.dirty;t.dirty=t.text!==t.saved||!!t.gone||!t.path;if(was!==t.dirty){t.handle?.classList.toggle('dirty',t.dirty);tabName(t);tally()}}
// The dot on a tab is only seen: its name says it too.
function tabName(t){let b=t.handle?.firstChild;b?.setAttribute('aria-label',(t.path||t.name)+(t.dirty?', unsaved changes':''))}
function repaint(t){
 let lines=t.text.split('\n').length;if(lines!==t.lines){t.lines=lines;t.gutter.textContent=Array.from({length:lines},(_,i)=>i+1).join('\n')}
 // Colour follows every keystroke, so very large files are shown without it.
 let lang=language(t.name),plain=t.text.length>120000||!lang;t.code.classList.toggle('plain',plain);if(!plain)t.paint.innerHTML=hljs.highlight(t.text,{language:lang,ignoreIllegals:true}).value+'\n'
}
function replace_(area,from,to,text,a,b){if(a!==undefined)area.blur();area.focus();area.setSelectionRange(from,to);document.execCommand(text?'insertText':'delete',false,text||undefined);if(a!==undefined)area.setSelectionRange(a,b??a)}
const comments={py:'#',sh:'#',bash:'#',zsh:'#',rb:'#',yml:'#',yaml:'#',toml:'#',makefile:'#',dockerfile:'#',pl:'#',r:'#',js:'//',mjs:'//',ts:'//',tsx:'//',jsx:'//',swift:'//',c:'//',h:'//',cpp:'//',java:'//',go:'//',rs:'//',kt:'//',cs:'//',php:'//',scss:'//',sql:'--',lua:'--'}
function editKey(t,e){
 if(e.isComposing)return;let a=t.area,v=a.value,s=a.selectionStart,f=a.selectionEnd
 if(t.readonly)return
 // Tab indents here, so Escape frees the next Tab or Shift-Tab to move on, as in other code editors.
 if(e.key==='Escape'){e.preventDefault();e.stopPropagation();a.dataset.leave=1;return}
 let leave=a.dataset.leave;if(e.key!=='Shift')delete a.dataset.leave
 if(leave&&e.key==='Tab')return
 const unit=/^\t/m.test(v)?'\t':/^ {2}\S/m.test(v)&&!/^ {4}\S/m.test(v)?'  ':/\.(js|ts|tsx|jsx|json|html|css|ya?ml)$/.test(t.name)&&!/^ {4}\S/m.test(v)?'  ':'    '
 const block=fn=>{let from=v.lastIndexOf('\n',s-1)+1,last=f>s&&v[f-1]==='\n'?f-1:f,to=v.indexOf('\n',last);if(to<0)to=v.length;let out=fn(v.slice(from,to).split('\n')).join('\n');e.preventDefault();replace_(a,from,to,out,from,from+out.length)}
 if(e.key==='Tab'&&!e.metaKey&&!e.ctrlKey&&!e.altKey){if(e.shiftKey)return block(l=>l.map(x=>x.startsWith('\t')?x.slice(1):x.replace(new RegExp('^ {1,'+unit.length+'}'),'')));if(v.slice(s,f).includes('\n'))return block(l=>l.map(x=>x?unit+x:x));e.preventDefault();return replace_(a,s,f,unit)}
 if(e.key==='Enter'&&!e.metaKey&&!e.ctrlKey){let head=v.slice(v.lastIndexOf('\n',s-1)+1,s),pad=head.match(/^[ \t]*/)[0]+(/[{[(:]\s*$/.test(head)?unit:'');e.preventDefault();return replace_(a,s,f,'\n'+pad)}
 if(e.metaKey&&e.key==='/'){let c=comments[language(t.name)];if(!c)return message('No line comments in this kind of file');block(l=>{let full=l.filter(x=>x.trim()),on=full.length&&full.every(x=>x.trimStart().startsWith(c));return l.map(x=>!x.trim()?x:on?x.replace(new RegExp('^(\\s*)'+c.replace(/[/]/g,'\\/')+' ?'),'$1'):x.replace(/^(\s*)/,'$1'+c+' '))})}
}
function goLine(t,line){let l=t.text.split('\n');line=Math.max(1,Math.min(l.length,line));let at=l.slice(0,line-1).reduce((n,x)=>n+x.length+1,0);t.area.focus();t.area.setSelectionRange(at,at+l[line-1].length);t.area.scrollTop=Math.max(0,(line-1)*20-t.area.clientHeight/2);t.area.scrollLeft=0;drawStatus()}
const askLine=()=>dev.active?.area&&form('Go to line','',v=>+v&&goLine(dev.active,+v))
function drawStatus(){
 let bar=$('devstatus'),t=dev.active;bar.replaceChildren();bar.hidden=!t;if(!t)return;el(bar,'span',(t.path||t.name)+(t.gone?' · deleted on disk':t.readonly?' · read-only':''),'clip').title=t.path||''
 if(t.area){let head=t.area.value.slice(0,t.area.selectionStart),n=head.split('\n');btn(bar,null,n.length+':'+(n.at(-1).length+1),askLine,'Line '+n.length+', column '+(n.at(-1).length+1)+'. Go to line');if(t.ends==='crlf')el(bar,'span','Windows line endings');btn(bar,'message-square',t.area.selectionStart===t.area.selectionEnd?'Ask about file':'Ask about selection',askCode).classList.add('clip');if(!t.readonly)btn(bar,'save','Save',()=>save(t),'Save (⌘S)').disabled=!t.dirty}
 icons()
}
function askAbout(where,lang,text){let cut=text.length>9500;if(!dev.chat||agentUI.on){dev.chat=true;agentUI.on=false;layout()}fill(where+(cut?' (first part only)':'')+':\n```'+lang+'\n'+text.slice(0,9500)+'\n```\n\n');if(cut)message('Only the first 9,500 characters were added','OK',()=>{})}
function askCode(){let t=dev.active,a=t.area,s=a.selectionStart,f=a.selectionEnd,all=s===f;askAbout('From `'+t.name+'`'+(all?'':', line '+a.value.slice(0,s).split('\n').length),language(t.name)||'',all?a.value:a.value.slice(s,f))}
async function save(t=dev.active,force=false){
 if(!t||t.kind!=='file')return false;if(t.readonly){message('This file is read-only here','OK',()=>{});return false}
 if(!t.path)return new Promise(done=>{form('Save as, inside '+dev.folder.name,t.name,async p=>{if(!p)return done(false);let text=t.text,v=await attempt('write',{path:p,text});if(!v)return done(false);if(v.conflict){message('“'+p+'” already exists. Choose another name.','OK',()=>{});return done(false)}Object.assign(t,{path:p,name:fileName(p),saved:text,hash:v.hash});changed(t);repaint(t);drawTabs();drawStatus();remember();refreshAll();done(true)});modal.addEventListener('close',()=>setTimeout(()=>done(false),4000),{once:true})})
 if(t.saving)return t.saving
 let text=t.text
 t.saving=(async()=>{let v=await attempt('write',{path:t.path,text,hash:t.hash,ends:t.ends,force})
  if(!v)return false
  if(v.conflict){choice('“'+t.name+'” '+(v.conflict==='gone'?'was deleted on disk':'changed on disk'),v.conflict==='gone'?'Another program removed it after you opened it.':'Another program saved a different version after you opened it. Nothing has been written yet.',[['save',v.conflict==='gone'?'Save it again':'Replace it with mine',()=>save(t,true),'danger'],...(v.conflict==='gone'?[]:[['file-down','Load the version on disk, drop my edits',()=>reload(t)]])]);return false}
  t.saved=text;t.hash=v.hash;t.gone=false;changed(t);drawStatus();refreshGit().then(drawSide);return true})()
 try{return await t.saving}finally{t.saving=null}
}
async function saveAll(){for(let t of unsaved()){if(!await save(t))return false}return true}
async function reload(t){let v=await attempt('read',{path:t.path});if(!v||v.image)return;let top=t.area.scrollTop,at=t.area.selectionStart;Object.assign(t,{text:v.text,saved:v.text,hash:v.hash,ends:v.ends,readonly:v.readonly,gone:false});t.area.value=v.text;t.area.readOnly=!!v.readonly;t.area.setSelectionRange(at,at);t.area.scrollTop=top;changed(t);repaint(t);drawStatus()}
async function recheck(){
 if(!dev.folder||recheck.busy)return;let path=dev.folder.path;recheck.busy=true
 try{let files=dev.tabs.filter(t=>t.kind==='file'&&t.path&&!t.saving),v=files.length?await askHost('state',{paths:files.map(t=>t.path)}):{};if(path!==dev.folder?.path)return
  for(let t of files){if(t.saving||!(t.path in v)||v[t.path]===t.hash){if(t.gone&&v[t.path]){t.gone=false;changed(t)}continue}if(v[t.path]===null){if(!t.gone){t.gone=true;changed(t)}}else if(!t.dirty||t.gone&&t.text===t.saved)await reload(t)}
  await refreshGit();drawSide();drawStatus()}catch{}finally{recheck.busy=false}
}
// ---- find in file
function findIn(){
 let t=dev.active;if(!t?.area)return;let old=$('findbar');if(old){let i=old.querySelector('input');i.focus();i.select();return}
 let bar=document.createElement('div');bar.id='findbar';bar.className='findbar';editorBox.prepend(bar);let input=el(bar,'input'),count=el(bar,'small','','muted'),now=()=>dev.active,a=()=>now()?.area;input.placeholder='Find';input.setAttribute('aria-label','Find in file');input.value=a().value.slice(a().selectionStart,a().selectionEnd).split('\n')[0]
 // Matching is done on the text as it is: a lower-case copy can be longer than the text (the Turkish capital İ), and its places would be wrong.
 const sought=()=>input.value.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'),spots=()=>{let out=[];if(input.value)for(let m of (a()?.value||'').matchAll(new RegExp(sought(),'giu'))){out.push(m.index);if(out.length>=20000)break}return out}
 const step=(d,keep)=>{if(!a())return;let s=spots(),at=a().selectionStart;if(!s.length){count.textContent=input.value?'None':'';return}let i=d>0?s.findIndex(p=>keep?p>=at:p>at):s.findLastIndex(p=>p<at);if(i<0)i=d>0?0:s.length-1;a().setSelectionRange(s[i],s[i]+input.value.length);let line=a().value.slice(0,s[i]).split('\n').length;a().scrollTop=Math.max(0,(line-1)*20-a().clientHeight/2);count.textContent=(i+1)+' of '+s.length;drawStatus()}
 const shut=()=>{bar.remove();a()?.focus()}
 input.oninput=()=>step(1,true);btn(bar,'chevron-up','',()=>step(-1),'Previous match');btn(bar,'chevron-down','',()=>step(1),'Next match')
 let other=el(bar,'input');other.placeholder='Replace with';other.setAttribute('aria-label','Replace with');btn(bar,null,'Replace',()=>{let x=a(),s=x?.selectionStart;if(!x||x.readOnly)return;if(input.value&&new RegExp('^'+sought()+'$','iu').test(x.value.slice(s,x.selectionEnd)))replace_(x,s,x.selectionEnd,other.value);step(1,true)})
 btn(bar,null,'All',()=>{let x=a(),s=spots();if(!x||x.readOnly||!s.length)return;let out='',at=0;for(let i of s){out+=x.value.slice(at,i)+other.value;at=i+input.value.length}replace_(x,0,x.value.length,out+x.value.slice(at),0);message(s.length+' replaced. ⌘Z undoes it.')},'Replace all');btn(bar,'x','',shut,'Close find')
 bar.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();step(e.shiftKey?-1:1)}if(e.key==='Escape'){e.stopPropagation();shut()}};icons();input.focus();input.select();if(input.value)step(1,true)
}
// ---- diffs
async function openDiff(path,staged,fresh){let id='diff:'+path+staged,t=dev.tabs.find(t=>t.diff===id)||addTab({kind:'diff',diff:id,target:{path,staged,new:fresh},name:fileName(path)+(staged?' (in commit)':' (changes)')});t.target.new=fresh;await reloadDiff(t);activate(t)}
async function openCommit(id){let v=await attempt('show',{commit:id});if(!v)return;let t=dev.tabs.find(t=>t.diff===id)||addTab({kind:'diff',diff:id,commit:true,name:id});paintDiff(t,v);activate(t)}
async function reloadDiff(t){try{paintDiff(t,await askHost('diff',t.target))}catch(e){paintDiff(t,{text:e.message})}}
function paintDiff(t,v){t.box.replaceChildren();let body=!!t.commit&&false;for(let l of v.text.split('\n')){let hunk=l.startsWith('@@');if(hunk)body=true;if(l.startsWith('diff '))body=false;el(t.box,'div',l||' ',hunk?'hunk':!body?'meta':l[0]==='+'?'add':l[0]==='-'?'del':'')}if(!v.text.trim())t.box.replaceChildren(),el(t.box,'div','No differences to show.','meta');if(v.cut)el(t.box,'div','Cut short: this change is very large.','meta')}

// ---- terminals
class TermView{
 constructor(id,name){this.id=id;this.name=name;this.root=el(termviews,'div','','term');this.root.tabIndex=-1;this.back=el(this.root,'div');this.live=el(this.root,'div');this.keys=el(this.root,'textarea','','keys');this.keys.setAttribute('aria-label','Terminal input');this.keys.spellcheck=false;this.drawn=0;this.screen=new Screen(80,24,s=>this.send(s));this.cursor=0
  this.root.onmouseup=()=>{if(!String(getSelection()))this.keys.focus({preventScroll:true})}
  this.root.onkeydown=e=>{if(e.target!==this.keys&&!e.metaKey)this.keys.focus({preventScroll:true});this.key(e)}
  this.keys.oninput=e=>{if(!e.isComposing){this.send(this.keys.value);this.keys.value=''}};this.keys.addEventListener('compositionend',()=>setTimeout(()=>{if(this.keys.value){this.send(this.keys.value);this.keys.value=''}}))
  this.keys.onpaste=e=>{e.preventDefault();e.stopPropagation();this.pasted(e.clipboardData.getData('text/plain'))}
  this.root.oncontextmenu=e=>{let s=String(getSelection());menu(e,[s&&['copy','Copy',()=>post('copy',{text:s})],s&&['message-square','Ask about selection',()=>askAbout('From the terminal','',s)],['eraser','Clear',()=>{this.write('\x1b[3J');this.send('\x0c')}],['x','Close terminal',()=>closeTerm(this)]])}
 }
 send(data){if(data&&!this.ended)tell('keys',{term:this.id,data});this.follow=true}
 key(e){if(e.isComposing||e.keyCode===229)return;let b=keyBytes(e,this.screen.appKeys);if(b!==null){e.preventDefault();e.stopPropagation();this.send(b)}}
 pasted(t){if(!t)return;const go_=()=>{this.send(pasteBytes(t,this.screen.paste));this.keys.focus()};if(this.screen.paste||!/[\r\n]./s.test(t))return go_();let shown=t.replace(/\r\n?/g,'\n'),n=shown.trimEnd().split('\n').length;modalStart('Paste '+n+' lines?');el(modal,'p','This program runs each line as soon as it arrives.','muted');let text=askedText(modal,shown,'What is pasted'),gate=el(modal,'div'),yes=command('clipboard-paste','Paste',go_);yes.className='primary';command('x','Cancel',()=>{}).focus();askedGate(gate,[text],ready=>{yes.disabled=!ready});icons()}
 write(t){this.screen.write(t);this.later()}
 later(){if(!this.timer)this.timer=setTimeout(()=>{this.timer=0;this.render()},16)}
 row(node,l,cursor=-1){
  node.replaceChildren();let end=l.length;while(end&&l[end-1][0]===' '&&l[end-1][1]===PLAIN&&end-1!==cursor)end--
  for(let i=0;i<end;){let [c,s]=l[i],wide=l[i+1]?.[0]==='',cur=i===cursor||wide&&i+1===cursor,text=c,j=i+(wide?2:1);if(!wide&&!cur)while(j<end&&l[j][1]===s&&j!==cursor&&l[j+1]?.[0]!==''&&l[j][0]!=='')text+=l[j++][0]
   if(s===PLAIN&&!cur&&!wide)node.append(text);else{let a=el(node,'span',text,(cur?'cur ':'')+(wide?'w':'')),colour=v=>typeof v==='number'?'var(--t'+v+')':v,f=s.f!==undefined?colour(s.f):'',b=s.b!==undefined?colour(s.b):'';if(s.swap)[f,b]=[b||'var(--side)',f||'var(--text)'];if(f)a.style.color=f;if(b&&!cur)a.style.background=b;if(s.bold)a.style.fontWeight=650;if(s.dim)a.style.opacity=.65;if(s.italic)a.style.fontStyle='italic';if(s.hide)a.style.visibility='hidden';if(s.under||s.strike)a.style.textDecoration=(s.under?'underline ':'')+(s.strike?'line-through':'')}
   i=j}
 }
 render(){
  let s=this.screen,r=this.root,stick=this.follow||r.scrollTop+r.clientHeight>=r.scrollHeight-6;this.follow=false
  let total=s.trimmed+s.history.length,bits=document.createDocumentFragment();for(let i=Math.max(this.drawn,s.trimmed);i<total;i++)this.row(el(bits,'div','','ln'),s.history[i-s.trimmed]);this.back.append(bits);this.drawn=total;while(this.back.childElementCount>s.history.length)this.back.firstChild.remove()
  while(this.live.childElementCount<s.rows)el(this.live,'div','','ln');while(this.live.childElementCount>s.rows)this.live.lastChild.remove()
  let mark=new Set([...s.dirty,this.cursor,s.y]);for(let y=0;y<s.rows;y++)if(s.all||mark.has(y))this.row(this.live.children[y],s.grid[y],y===s.y&&!s.hidden&&!this.ended?s.x:-1)
  this.cursor=s.y;s.dirty.clear();s.all=false;let line=this.live.children[s.y];this.keys.style.top=line.offsetTop+'px';this.keys.style.left=12+s.x*(this.cell||7.5)+'px';if(stick)r.scrollTop=r.scrollHeight
 }
 size(){let r=this.root;if(!r.clientWidth||r.hidden)return null;let p=el(r,'span','0'.repeat(50));p.style.cssText='position:absolute;visibility:hidden';this.cell=p.getBoundingClientRect().width/50;p.remove();return[Math.max(20,Math.floor((r.clientWidth-26)/this.cell)),Math.max(3,Math.floor((r.clientHeight-8)/17))]}
 fit(){let v=this.size();if(v&&(v[0]!==this.screen.cols||v[1]!==this.screen.rows)){this.screen.resize(...v);tell('size',{term:this.id,cols:v[0],rows:v[1]});this.render();this.root.scrollTop=this.root.scrollHeight}}
}
function fitTerminals(){clearTimeout(fitTerminals.t);fitTerminals.t=setTimeout(()=>dev.term?.fit(),60)}
new ResizeObserver(fitTerminals).observe(termviews)
async function newTerm(){dev.showTerm=true;layout();let v=await attempt('terminal',{cols:80,rows:24});if(!v)return;let t=new TermView(v.term,(dev.folder?.name||'Home'));for(let d of dev.early?.filter(x=>x.id===t.id)||[])termData(d,t);dev.early=[];dev.terms.push(t);useTerm(t);return t}
function useTerm(t){dev.term=t;for(let o of dev.terms)o.root.hidden=o!==t;drawTerms();if(t){t.fit();t.render();t.keys.focus({preventScroll:true})}}
function drawTerms(){let box=$('termtabs');box.replaceChildren();dev.terms.forEach((t,i)=>{let a=el(box,'div','','tab'+(t===dev.term?' on':''));btn(a,null,t.name+' '+(i+1)+(t.ended?' · ended':''),()=>useTerm(t));btn(a,'x','',()=>closeTerm(t),'Close terminal '+(i+1)).className='x'});icons()}
async function closeTerm(t){const shut=()=>{tell('endterm',{term:t.id});let i=dev.terms.indexOf(t);if(i<0)return;dev.terms.splice(i,1);t.root.remove();if(dev.term===t)useTerm(dev.terms[Math.min(i,dev.terms.length-1)]||null);else drawTerms();if(!dev.terms.length){dev.showTerm=false;layout()}};if(!t.ended&&await attempt('busyterm',{term:t.id})===true)return confirmBox('Stop the running command?','Closing this terminal ends the command running in it.','Stop and close',shut);shut()}
function toggleTerm(){if(dev.showTerm){dev.showTerm=false;layout();dev.active?.area?.focus()}else if(dev.terms.length){dev.showTerm=true;layout();useTerm(dev.term||dev.terms[0])}else newTerm()}
function termData(v,t=dev.terms.find(t=>t.id===v.id)){
 if(!t){(dev.early??=[]).push(v);return}
 if(v.data!==undefined){t.write(v.data);tell('ack',{term:v.id,n:[...v.data].length});clearTimeout(termData.t);termData.t=setTimeout(()=>{if(dev.on&&dev.folder?.trusted)recheck()},1200)}
 if('exit' in v){t.ended=true;t.write('\r\n\x1b[2mThis terminal has ended'+(v.exit?' (code '+v.exit+')':'')+'.\x1b[0m\r\n');drawTerms()}
}
$('termgrip').onpointerdown=e=>{let g=$('termgrip');g.setPointerCapture(e.pointerId);g.onpointermove=e=>{let box=codepane.getBoundingClientRect();document.body.style.setProperty('--term',Math.round(Math.max(90,Math.min(box.height*.75,box.bottom-e.clientY)))+'px')};g.onpointerup=()=>{g.onpointermove=null;remember();fitTerminals()}}
// ---- keys and messages
function closeFront(){if(dev.on&&!modal.open){if(dev.term&&dev.term.root.contains(document.activeElement))return closeTerm(dev.term);if(dev.active)return closeTab()}post('close')}
function devReceive(v){
 if(v.dev){let w=dev.waiting.get(v.dev.id);dev.waiting.delete(v.dev.id);if(w)v.dev.error!==undefined?w[1](Error(v.dev.error)):w[0](v.dev.ok);return true}
 if(v.tty){termData(v.tty);return true}
 if(v.agent){agentData(v.agent);return true}
 if(v.focus){if(dev.on)recheck();return true}
 return false
}
function codeBlocks(node){for(let pre of node.querySelectorAll('pre')){let c=pre.querySelector('code');if(!c)continue;let text=c.textContent.replace(/\n$/,''),lang=(c.className.match(/language-([\w+#-]+)/)||[])[1]||'',bar=el(pre,'div','','codebar');btn(bar,'copy','',()=>post('copy',{text}),'Copy code');btn(bar,'file-plus','',async()=>{if(!dev.on)await codeMode(true);let ext={python:'py',javascript:'js',typescript:'ts',bash:'sh',shell:'sh',zsh:'sh',markdown:'md',ruby:'rb',rust:'rs',html:'html',css:'css',json:'json',swift:'swift',yaml:'yml',sql:'sql',c:'c',cpp:'cpp',go:'go',java:'java'}[lang]||(/^[a-z]{1,4}$/.test(lang)&&hljs.getLanguage(lang)?lang:'txt');newTab(text+'\n',ext)},'Open as a new file in Code')}}
