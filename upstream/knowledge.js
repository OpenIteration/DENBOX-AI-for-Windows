// Knowledge: the owner's own documents. The Preferences page and the switch below the message box.
// knowledge.py reads and searches; studio.py adds files in a process of its own. This page shows and asks.
// In a legal case the same button shows the documents of the case.
let knowState={docs:[],adding:false,passages:0,bytes:0},knowLine='',knowLast=null
const askKnow=(op,args={})=>new Promise((ok,no)=>{let id=dev.next++;dev.waiting.set(id,[ok,no]);post('knowledge',{op,id,args})})
async function knowDo(op,args={}){
 let e=$('knowerror');if(e)e.hidden=true
 try{let v=await askKnow(op,args);if(v&&v.docs){knowState=v;knowDraw()}return v}
 catch(x){if(e&&modal.open&&settingsPage==='Knowledge'){e.textContent=x.message;e.hidden=false}else message(x.message);return null}
}
function knowShow(){
 let a=$('knowButton');if(!a)return;let on=prefs.knowledge==='1',legal=caseOf(current)
 a.hidden=false;a.querySelector('span').textContent=legal?'Documents':'Knowledge'
 if(legal)a.removeAttribute('aria-pressed');else a.setAttribute('aria-pressed',on)
 a.title=legal?'Documents of this case: say what each one is, or remove it':on?'Knowledge is on: answers come only from your documents, with sources. Click to switch it off.':'Answer only from your own documents, with sources'
 a.setAttribute('aria-label',a.title)
 if(typeof asstShow==='function')asstShow()
}
async function knowToggle(){
 if(caseOf(current))return caseDocs()
 let on=prefs.knowledge!=='1';setPref('knowledge',on?'1':'0');knowShow()
 if(on){let v=await knowDo('view');if(v&&!v.docs.length)message('Knowledge is on, but it has no documents yet.','Add files',()=>settings('Knowledge'))}
}
// The documents of a legal case. Their kind is only guessed when they are added.
async function caseDocs(op='case',args={}){
 let room=current,v;try{v=await askKnow(op,args)}catch(x){message(x.message);return op==='case'?null:caseDocs()}   // the list shows what is stored
 if(current!==room)return
 modalStart('Documents of this case')
 el(modal,'p',v.docs.length?'DENBOX only guessed what each document is. Correct it here. “Applicant declaration” means the applicant’s own words: a draft declaration is made from nothing else.':'There are no documents yet. Close this and press Attach to add the first one.','muted')
 if(op!=='case')el(modal,'p',op==='casekind'?'Changed. Files made earlier still show the old kind. Ask again to make new ones.':'Removed. Answers and files made earlier can still quote it.','note').setAttribute('role','status')
 for(let d of v.docs){
  let a=el(modal,'section','','linkcard'),t=el(a,'div'),r=el(a,'div','','row');el(t,'b',d.label+' · '+d.name)
  el(t,'small',[d.pages+(d.pages===1?' page':' pages'),'added '+new Date(d.added*1000).toLocaleDateString(),d.fixed?d.kind:'',d.note].filter(Boolean).join(' · '))
  if(!d.fixed){
   let s=el(r,'select');s.setAttribute('aria-label','What '+d.label+' is');for(let k of v.kinds.includes(d.kind)?v.kinds:[d.kind,...v.kinds])el(s,'option',k).value=k
   s.value=d.kind;s.onchange=()=>caseDocs('casekind',{doc:d.id,kind:s.value})
  }
  btn(r,'trash-2','Remove',()=>confirmBox('Remove “'+d.label+' · '+d.name+'” from this case?','Its text, the message that added it, and all results worked out for this case are deleted. The copy in the DENBOX data folder goes to the Trash; your own file is not touched. Answers and files made earlier stay and can still quote it.','Remove',()=>caseDocs('caseremove',{doc:d.id})),'Remove '+d.label+' from this case')
 }
 if(v.docs.length){let name=caseOf(room);command('trash-2','Delete this case…',()=>setTimeout(()=>confirmBox('Delete the case “'+name+'”?','All its documents, their text, the messages that added them, and all results worked out for it are deleted. The copies in the DENBOX data folder go to the Trash; your own files are not touched. The chats of this case, and answers and files made earlier, stay and can still quote it.','Delete this case',async()=>{try{await askKnow('casedelete',{name});message('The case “'+name+'” was deleted. Its chats are still there.')}catch(x){message(x.message)}}))).classList.add('danger')}
 command('x','Close',()=>{});icons()
}
// A new case with the name of one that is stored would open that one, with its documents. So it is said first.
async function caseNew(name){
 name=name.slice(0,40).trim();let has;if(!name)return
 try{has=await askKnow('casehas',{name})}catch(x){return message(x.message)}
 if(!has)return newChat('Case: '+name)
 modalStart('There is already a case “'+clearText(has.name)+'”')
 el(modal,'p','It holds '+has.docs+(has.docs===1?' document':' documents')+', the first added on '+new Date(has.added*1000).toLocaleDateString()+'. A chat with this name works with them. To delete the case, open it and press Documents below the message box.','muted')
 command('scale','Open this case',()=>newChat('Case: '+has.name)).className='primary';command('pencil','Use another name',()=>setTimeout(newCase));command('x','Cancel',()=>{});icons()
}
// The numbers of an answer from Knowledge open the passages they stand for. These were kept with the answer, so they are the words it was written from.
function knowCites(node,sources){
 let by=new Map(sources.map(s=>[s.n,s])),texts=[]
 const open=(s,words,where)=>{let b=el(where,'button',words,'cite');b.type='button';b.title='Show the passage in '+s.place;b.setAttribute('aria-label','Passage '+s.n+', '+s.place);b.onclick=()=>knowPassage(s);return b}
 for(let li of node.querySelectorAll('li')){let m=/^\[(\d{1,2})\] /.exec(li.textContent),s=m&&by.get(+m[1]);if(s&&li.parentElement.previousElementSibling?.textContent==='Sources'){let words=li.textContent;li.replaceChildren();open(s,words,li)}}
 for(let w=document.createTreeWalker(node,4),t;t=w.nextNode();)if(/\[\d{1,2}\]/.test(t.data)&&!t.parentElement.closest('pre,code,button,.katex'))texts.push(t)
 for(let t of texts){let box=document.createDocumentFragment();for(let part of t.data.split(/(\[\d{1,2}\])/)){let s=/^\[\d+\]$/.test(part)&&by.get(+part.slice(1,-1));if(s)open(s,part,box);else if(part)box.append(part)}t.replaceWith(box)}
}
async function knowPassage(s){
 modalStart('Passage ['+s.n+']');el(modal,'p',s.place)
 let text=el(modal,'blockquote',s.text,'passage');text.dir='auto';text.tabIndex=0
 let told=el(modal,'p','Looking for the document…','muted'),page=el(modal,'div','','passagepage'),row=el(modal,'div','','row');told.setAttribute('role','status');command('x','Close',()=>{});icons()
 let v;try{v=await askKnow('cited',{sha256:s.sha256})}catch(x){if(told.isConnected)told.textContent=x.message;return}
 if(!told.isConnected)return
 told.textContent={removed:'This document is no longer in Knowledge. These are the words the answer was written from.',missing:'The copy of this document in DENBOX is missing. These are the words the answer was written from. Add the file again to open it.',changed:'The copy of this document in DENBOX was changed after it was added, so it is not opened. These are the words the answer was written from. Add the file again to open it.'}[v.state]||'The document is unchanged since it was added.'
 if(v.newer.length)el(modal,'p','Added later under the same name: '+v.newer.map(([n,d])=>n+' ('+d+')').join(', ')+'. It may say something else.','note').after(row)
 if(v.state)return
 btn(row,'external-link','Open the file',()=>askKnow('open',{doc:v.doc}).catch(x=>{told.textContent=x.message}),'Open your copy of '+s.name);icons()
 if(s.ext!=='.pdf')return
 try{let src=await askKnow('page',{doc:v.doc,page:s.page});if(!page.isConnected)return;let i=el(page,'img');i.alt='Page '+s.page+' of '+s.name;i.src=src;el(page,'small','Page '+s.page+'. “Open the file” starts at the first page.','muted')}
 catch(x){if(page.isConnected)el(page,'small','Page '+s.page+' could not be shown. '+x.message,'muted')}
}
function knowReceive(v){
 if(v.progress){
  if(v.progress.status){knowLine=v.progress.status;let s=$('knowstatus');if(s)s.textContent=knowLine}
  return
 }
 if(v.view){
  knowState=v.view;knowLast={added:v.added||[],failed:v.failed||[],stopped:v.stopped,again:v.again};knowLine=''
  let words=(v.again&&v.added.length?'Read again: '+v.added.join(', ')+'.':v.added.length?'Added '+v.added.length+(v.added.length===1?' document':' documents')+' to Knowledge.':'')+(v.failed.length?' '+v.failed.length+(v.again?' could not be read again.':' could not be added.'):'')+(v.stopped?' Adding was stopped.':'')
  if(modal.open&&settingsPage==='Knowledge')knowDraw();else message(words.trim()||'Nothing was added.',v.failed.length?'Show why':'',()=>settings('Knowledge'))
 }
}
PAGES.Knowledge=()=>{
 el(pane,'p','Add your own documents. While Knowledge is switched on below the message box, answers come only from them, and every statement names the file and page it comes from. Files are copied into the DENBOX data folder and read on this Mac. Nothing is uploaded.','muted')
 let e=el(pane,'p','','toolerror');e.id='knowerror';e.hidden=true;e.setAttribute('role','alert')
 el(pane,'div','','toolbox').id='knowbox';knowDraw();knowDo('view')
}
function knowDraw(){
 let box=$('knowbox');if(!box||settingsPage!=='Knowledge')return;box.replaceChildren()
 let top=el(box,'div','','row')
 if(knowState.adding){btn(top,'square','Stop adding',()=>knowDo('stop'));let s=el(box,'p',knowLine||'Adding files…','muted');s.id='knowstatus';s.setAttribute('role','status')}
 else btn(top,'file-plus','Add files…',()=>knowDo('add')).className='primary'
 el(box,'small','PDF, Word, PowerPoint, Excel, text, Markdown, CSV, and pictures with text in them. Up to 200 MB each. Your originals are not changed.','muted')
 if(knowLast&&!knowState.adding){
  let r=el(box,'div','','note');r.setAttribute('role','status');let t=el(r,'div')
  el(t,'b',(knowLast.added.length?(knowLast.again?'Read again: ':'Added: ')+knowLast.added.join(', '):knowLast.again?'Nothing new was read':'Nothing new was added')+(knowLast.stopped?' · stopped before the end':''))
  for(let why of knowLast.failed)el(t,'small',why)
 }
 el(box,'h3',knowState.docs.length?knowState.docs.length+(knowState.docs.length===1?' document':' documents')+' · '+knowState.passages+' passages · '+bytes(knowState.bytes):'No documents yet')
 for(let d of knowState.docs){
  let a=el(box,'section','','linkcard'),t=el(a,'div');el(t,'b',d.name)
  el(t,'small',[d.ext==='.pdf'?d.pages+(d.pages===1?' page':' pages'):'',d.passages+(d.passages===1?' passage':' passages'),bytes(d.bytes),'added '+new Date(d.added*1000).toLocaleDateString()].filter(Boolean).join(' · '))
  if(d.note)el(t,'small',d.note)
  if(!d.meaning)el(t,'small','Found by its words only: the macOS language model was not available when it was added.')
  let r=el(a,'div','','row');btn(r,'external-link','Open',()=>knowDo('open',{doc:d.id}),'Open your copy of '+d.name)
  if(d.again&&!knowState.adding)btn(r,'refresh-cw','Read again',()=>knowDo('again',{doc:d.id,name:d.name}),'Read '+d.name+' again')
  btn(r,'trash-2','Remove',()=>confirmBox('Remove “'+d.name+'” from Knowledge?','Its copy in the DENBOX data folder goes to the Trash. Your original file is not touched. Answers that cite it keep the passages they were written from.','Remove',async()=>{await knowDo('remove',{doc:d.id});settings('Knowledge')}),'Remove '+d.name)
 }
 if(!knowState.docs.length)return icons()
 el(box,'h3','Try a search');el(box,'small','Shows the passages a question would be answered from.','muted')
 let r=el(box,'div','','row'),q_=el(r,'input'),list=el(box,'div','','actionlist');q_.placeholder='A question about your documents';q_.setAttribute('aria-label','Search your documents');q_.id='knowsearch'
 const go_=async()=>{if(!q_.value.trim())return;list.replaceChildren();el(list,'p','Searching…','muted');let v=await knowDo('search',{text:q_.value});list.replaceChildren();if(!v)return;if(!v.length)el(list,'p','Nothing found.','muted')
  for(let [k,p] of v.entries()){let n=el(list,'div','','note'),t=el(n,'div');el(t,'b','['+(k+1)+'] '+p.where);el(t,'small',p.text);el(t,'small',(p.words?p.words+(p.words===1?' searched word':' searched words')+' in it · ':'')+'meaning '+(p.close>=0.35?'close':p.close>=0.2?'somewhat close':'distant'))}}
 btn(r,'search','Search',go_);q_.onkeydown=e=>{if(e.key==='Enter')go_()}
 icons()
}
