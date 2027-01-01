// Assistants: saved helpers with a name, the owner's instructions and, optionally, documents from Knowledge.
// store.py keeps them (table assistants; rooms.assistant links a chat). studio.py adds their instructions to every
// answer in their chats and, when they have documents, searches only those. This file is the page and the controls.
let assistants=[],asstEditing=null,asstError=''
const asstOf=id=>{let a=all.find(r=>r[0]===id)?.[12];return a?assistants.find(x=>x[0]===a):null}
const asstDocs=a=>a[3].filter(d=>knowState.docs.some(k=>k.id===d))
function asstLine(a){
 let n=a[3].length
 return 'Your assistant. It follows the instructions you gave it'+(n?', and answers only from its '+(n===1?'document':n+' documents')+', with sources.':'.')
}
function asstShow(){
 let chip=$('asstChip');if(!chip)return;let a=asstOf(current)
 chip.hidden=!a;if(!a)return
 chip.querySelector('span').textContent=a[1]
 chip.title=a[1]+(caseOf(current)?': answers from the documents of a legal case follow neither its instructions nor its own documents. Other messages here follow its instructions.':a[3].length?': answers only from its '+(a[3].length===1?'document':a[3].length+' documents')+', with sources.':': follows your instructions.')+' Click to change it.'
 chip.setAttribute('aria-label',chip.title)
 if(a[3].length)$('knowButton').hidden=true   // its own documents are always used, so the switch does not apply here
}
function asstReceive(v){
 if(v.assistantError!==undefined&&v.assistantError!==null){asstError=v.assistantError;let e=$('assterror');if(e){e.textContent=asstError;e.hidden=false}return true}
 if(v.assistantSaved!==undefined){asstEditing=null;asstError='';if(modal.open&&settingsPage==='Assistants')setTimeout(()=>settings('Assistants'))}
 return false
}
function asstNewChat(id){modal.close();newChat('',false,id)}
function asstMenu(e){
 menu(e,[...charAll().map(w=>['package-open','New chat with '+CHARS.list[w].name,()=>charNew(w)]),['users-round','Characters…',()=>charOpen()],'-',...assistants.map(a=>['bot','New chat with '+a[1],()=>newChat('',false,a[0])]),...(assistants.length?['-']:[]),['settings-2',assistants.length?'Manage assistants…':'Make an assistant…',()=>settings('Assistants')]])
}
function asstEdit(id){asstEditing=id===undefined?'new':id;asstError='';settings('Assistants')}
PAGES.Assistants=()=>{
 if(asstEditing!==null)return asstForm()
 el(pane,'p','An assistant is a helper you set up once: a name, your instructions, and if you like, documents from Knowledge to answer from. Each one starts chats of its own. All of it stays on this Mac, unless you choose a cloud model or a program on another computer; then you see the text before it is sent.','muted')
 let top=el(el(pane,'div'),'div','','row');btn(top,'plus','New assistant',()=>asstEdit()).className='primary'
 if(!assistants.length){el(pane,'p','No assistants yet. For example: a “Contract reviewer” that answers only from your contracts, or a “Plain English” helper that rewrites text simply.','muted');return icons()}
 for(let a of assistants){
  let c=el(pane,'section','','linkcard'),t=el(c,'div');el(t,'b',a[1])
  el(t,'small',a[2]?(a[2].length>160?a[2].slice(0,160)+'…':a[2]):'No instructions')
  el(t,'small',a[4]?'Its list of documents could not be read. Edit it, choose its documents and save.':a[3].length?'Answers only from '+(a[3].length===1?'1 document':a[3].length+' documents'):'Answers like an ordinary chat, with your instructions')
  let r=el(c,'div','','row')
  btn(r,'message-square-plus','New chat',()=>asstNewChat(a[0]),'New chat with '+a[1])
  btn(r,'pencil','Edit',()=>asstEdit(a[0]),'Edit '+a[1])
  btn(r,'trash-2','Delete',()=>confirmBox('Delete the assistant “'+a[1]+'”?','Its chats stay, with all their messages, as ordinary chats. Its documents stay in Knowledge.','Delete',()=>{post('assistantDelete',{id:a[0]});setTimeout(()=>settings('Assistants'),150)}),'Delete '+a[1])
 }
 icons()
}
async function asstForm(){
 let a=asstEditing==='new'?null:assistants.find(x=>x[0]===asstEditing)
 if(asstEditing!=='new'&&!a){asstEditing=null;return PAGES.Assistants()}
 el(pane,'h3',a?'Edit “'+a[1]+'”':'New assistant')
 let e=el(pane,'p',asstError,'toolerror');e.id='assterror';e.hidden=!asstError;e.setAttribute('role','alert')
 el(pane,'label','Name').htmlFor='asstname';let name=el(pane,'input');name.id='asstname';name.maxLength=60;name.value=a?a[1]:'';name.placeholder='For example: Contract reviewer'
 el(pane,'label','Instructions').htmlFor='asstinstr';let text=el(pane,'textarea');text.id='asstinstr';text.rows=8;text.value=a?a[2]:''
 text.placeholder='What it does and how it answers. For example: Review contract clauses. Point out risks for me as the buyer. Answer in short bullet points.'
 el(pane,'h3','Documents it answers from')
 el(pane,'small','With documents chosen, it answers only from them, names the file and page, and says when they do not cover a question. With none, it answers like an ordinary chat.','muted')
 let box=el(pane,'div','','actionlist');el(box,'p','Loading your documents…','muted')
 let row=el(el(pane,'div'),'div','','row')
 let save=btn(row,'check','Save',()=>{
  let docs=[...box.querySelectorAll('input:checked')].map(c=>+c.value).concat(gone)
  if(!name.value.trim()){e.textContent='Give the assistant a name.';e.hidden=false;return name.focus()}
  post('assistantSave',{id:a?a[0]:null,name:name.value.trim(),instructions:text.value.trim(),docs})
 });save.className='primary';fitsIn(text,4000,save,true)
 btn(row,'x','Cancel',()=>{asstEditing=null;settings('Assistants')})
 icons();name.focus()
 let gone=[]
 await knowDo('view');if(settingsPage!=='Assistants'||!box.isConnected)return
 box.replaceChildren()
 let chosen=new Set(a?a[3]:[]);gone=[...chosen].filter(d=>!knowState.docs.some(k=>k.id===d))
 if(gone.length){el(box,'small',(gone.length===1?'1 chosen document was':gone.length+' chosen documents were')+' removed from Knowledge. ','muted');btn(box,'eraser','Forget them',()=>{gone=[];box.firstChild.remove();box.firstChild.remove()})}
 if(!knowState.docs.length){el(box,'p','Knowledge has no documents yet.','muted');btn(box,'file-plus','Add files in Knowledge',()=>{asstEditing=null;settings('Knowledge')});return icons()}
 for(let d of knowState.docs){
  let l=el(box,'label','','check'),c=el(l,'input');c.type='checkbox';c.value=d.id;c.checked=chosen.has(d.id);el(l,'span',d.name)
 }
 icons()
}
