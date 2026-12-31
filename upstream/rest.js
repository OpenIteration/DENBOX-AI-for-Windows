// “Do the rest”, inside the message that asked for it: one example, one question, one review. It shows and asks; rest.py decides what each file is called, and rest_files.py makes the copies.
const rest={v:null,apps:[],error:'',open:'',edit:'',goal:'',draft:'',last:'',name:{},tip:'',app:'com.apple.TextEdit',seen:'',learned:false,early:false}
const restAsk=(op,args={})=>new Promise((ok,no)=>{let id=dev.next++;dev.waiting.set(id,[ok,no]);post('rest',{op,id,args})})
const REST={ready:['check','Ready'],undecided:['circle-help','Needs your answer'],missing:['circle-alert','Left for you'],unclear:['circle-alert','Left for you'],conflict:['circle-alert','Two rules differ'],clash:['circle-alert','Name is taken'],invalid:['circle-alert','Name does not work'],duplicate:['copy','Same file'],skipped:['minus','Skipped'],unread:['circle-alert','Not readable'],waiting:['clock-3','Waiting']}
const restMac=!/Windows/.test(navigator.userAgent),restHere=restMac?'this Mac':'this PC'
async function restDo(op,args={},quiet){
 rest.error=rest.tip='';try{restTake(await restAsk(op,args));return true}catch(e){if(!quiet){rest.error=e.message;announceText(e.message)}restDraw();return false}
}
function restTake(v){
 if(v.busy!==undefined&&v.state===undefined){if(rest.v){rest.v.busy=v.busy;let n=$('restbusy');if(n&&v.busy)n.textContent=restBusy(v.busy);else restDraw()}return}
 let was=rest.v;if(v.apps)rest.apps=v.apps;if(v.dictate!==undefined)rest.dictate=v.dictate;if(v.no!==undefined)rest.no=v.no;if(v.error)rest.error=v.error;else if(!v.busy)rest.error=''
 if(!v.busy){if(v.error&&rest.last&&!rest.draft)rest.draft=rest.last;rest.last=''}   // what was not understood stays in the field
 rest.v=v;if(v.look)rest.open=v.look;if(was?.id!==v.id){rest.edit='';rest.name={};if(!v.id)rest.open=''}
 let says=v.error||(v.busy?'':v.question&&v.question.ask!==was?.question?.ask?v.question.ask+' '+v.question.because:v.note&&v.note!==was?.note?v.note:was&&v.changed&&JSON.stringify(v.changed)!==JSON.stringify(was.changed)?restSettled(v):was?.busy?.copying&&v.done?restDone(v):'');if(says)announceText(says)
 restDraw()
 if(v.question&&!was?.question&&comp.on)$('restask')?.focus({preventScroll:true})
}
const restBusy=b=>b.text+(b.of?' — '+b.n+' of '+b.of:'')+'…',restN=(n,one,many)=>n+' '+(n===1?one:many||one+'s')
const restSettled=v=>v.changed.length?restN(v.changed.length,'name')+' changed just now.':'No name changed.'
function restDone(v){let n=v.copies;return v.done.undo?n?restN(n,'copy','copies')+' stayed, because you changed '+(n===1?'it':'them')+' since. Your originals are as they were.':'The copies are gone. Your originals are as they were.':restN(n,'copy','copies')+(n===1?' is':' are')+' in “'+v.dest+'”, checked against the originals'+(v.index?', with '+v.index.name+' for all '+v.items.length+' files':'')+'.'+(v.done.state==='done'?'':' Not everything worked: see the list.')}
const restGone=v=>v.gone===1?'1 copy that DENBOX made is not in “'+v.dest+'” any more: the list shows which one.':v.gone+' copies that DENBOX made are not in “'+v.dest+'” any more: the list shows which ones.'
function restOpen(){restDraw();restAsk('view').then(restTake,e=>{rest.error=e.message;restDraw()})}
// The words of the owner: typed, or written down from speech. A command that only looks or changes the plan may follow at once; the copies always need the button.
function restSay(t,spoken){t=t.trim();if(!t)return;if(t.length>400)return restLong(400);if(!spoken)rest.draft='';let id=rest.open||rest.v?.focus;if(!rest.v?.id){rest.goal=t;return restDraw()}if(RESTEND.test(t)){post('voice',{op:'stop'});return restDo('stop')}
 if(rest.v.state==='show'&&RESTGO.test(t))return restShow();rest.last=t;restDo('say',{text:t,id}).then(ok=>{if(!ok){rest.draft=t;let n=$('restsay');if(n)n.value=t}})}
const RESTGO=/^(ok(ay)?,? )?(now )?(please )?do the rest\W*$/i,RESTEND=/^(please,? )?stop(,? (please|now|it|that))*\W*$/i,restNow=v=>v?.items?.find(x=>x.id===v.focus)||v?.items?.[0]
function restLong(n){rest.tip='That is longer than '+n+' characters. Please shorten it first.';restDraw();announceText(rest.tip)}
// Spoken words go into the field that is on the screen, behind what is typed there. Nothing is done with them.
function restKeep(t){
 let v=rest.v,x=v?.id&&v.state==='show'&&restNow(v),add=was=>{was=(was||'').trimEnd();return was?was+' '+t:t}
 if(x){t=t.replace(/[.。]$/,'');rest.name[x.id]=add(rest.name[x.id])}else if(v?.id)rest.draft=add(rest.draft);else rest.goal=add(rest.goal);restDraw()
}
// A whole sentence that stands alone is an order for the batch, as before. Beside typed words, or while something else is done, it waits in the field for the button.
function restHeard(text){
 let t=text.trim(),v=rest.v,show=v?.state==='show';if(!t)return
 if(v?.id&&!v.busy&&(RESTEND.test(t)||(show?RESTGO.test(t):!rest.draft.trim()&&t.length<=400)))return restSay(t,true)
 if(v?.id&&v.busy&&RESTEND.test(t))return restSay(t,true)
 if(v?.id&&!show)rest.tip=v.busy?'Your words wait here until this is done: “'+t+'”':'Your spoken words stand behind what you typed. Press Change to use them.'
 restKeep(t);if(rest.tip)announceText(rest.tip)
}
function restShow(){let v=rest.v,i=v.focus,n=(rest.name[i]??'').trim();if(!n)return $('restname')?.focus();if(n.length>300)return restLong(300);restDo('show',{id:i,name:n})}
function restDraw(){
 if(!comp.on)return;let box=compBox(),at=document.activeElement,inside=at?.closest?.('#comp'),back=inside&&[at.id,at.dataset.key,at.selectionStart,at.selectionEnd],top=box.scrollTop,list=box.querySelector('.restlist')?.scrollTop
 box.replaceChildren();box.dataset.shape='rest';compHead(box,rest.v?.busy?'Working':rest.v?.question?'One question':rest.v?.state==='review'?'Review':rest.v?.state==='show'?'Show one':'Ready')
 let v=rest.v;if(!v)el(box,'p','Loading…','compsmall');else{if(rest.error){let n=el(box,'p',rest.error,'toolerror');n.setAttribute('role','alert')}
  if(rest.tip)el(box,'p',rest.tip,'compnote').id='resttip'
  if(rest.no)el(box,'p',rest.no,'compnote');if(!v.id)restStart(box,v);else restBatch(box,v)}
 icons();box.scrollTop=top;let l=box.querySelector('.restlist');if(l&&list)l.scrollTop=list
 if(back){let n=back[0]&&$(back[0])||back[1]&&box.querySelector('[data-key="'+CSS.escape(back[1])+'"]');if(n&&!n.disabled){n.focus({preventScroll:true});if(back[2]!=null&&n.setSelectionRange)try{n.setSelectionRange(back[2],back[3])}catch(e){}}else box.querySelector('#restask,#restname,.compacts button:not(:disabled)')?.focus({preventScroll:true})}
}
function restMic(acts){if(!rest.dictate)return;let d=btn(acts,comp.hear?'mic-off':'mic',comp.hear?({hearing:'Done talking',writing:'Writing…'})[comp.hear]||'Stop listening':'Speak',compDictate);d.id='restmic';d.disabled=comp.hear==='writing';d.setAttribute('aria-pressed',!!comp.hear)}
function restHear(box){if(!comp.hear)return;el(box,'p',({starting:'Starting the microphone…',asking:(restMac?'macOS':'Windows')+' is asking for microphone access.',listening:'The microphone is on. Say it in a few words.',hearing:'Hearing you…',writing:'Writing down what you said…',mute:'The microphone is sending no sound.'})[comp.hear]||'','compsmall').setAttribute('role','status');let w=el(box,'p',comp.words,'compwords');w.id='compwords'}
function restStart(box,v){
 el(box,'p','Give one file a better name. DENBOX finds the point where it could misunderstand you, asks that one question, and names the others the same way. Your files stay as they are: you get copies.')
 let l=el(box,'label','','restfield');el(l,'small','What should be done');let g=el(l,'input');g.id='restgoal';g.value=rest.goal;g.placeholder='Name these like this one';g.maxLength=400;g.oninput=()=>rest.goal=g.value;restHear(box)
 let acts=el(box,'div','','row compacts'),c=btn(acts,'files',v.busy?restBusy(v.busy):'Choose files…',()=>g.value.trim().length>400?restLong(400):restDo('choose',{text:g.value.trim()||g.placeholder}));c.className='primary';c.id='restchoose';c.disabled=!!v.busy||!!rest.no;if(v.busy){c.querySelector('span')&&(c.querySelector('span').id='restbusy');restStop(acts)}else restMic(acts)
 if(v.earlier?.length){let d=el(box,'details','','restmore');d.open=rest.early;d.ontoggle=()=>rest.early=d.open;el(d,'summary','Earlier batches');for(let e of v.earlier){let r=el(d,'div','','restrow');el(r,'span',e.at.slice(0,4)+'-'+e.at.slice(4,6)+'-'+e.at.slice(6)+' · '+restN(e.files,'file')+' · '+(e.open?'was interrupted':restN(e.copies,'copy','copies')));btn(r,'folder-open','Open',()=>restDo('resume',{id:e.id}).then(()=>restDo('view')));if(!e.open){let sure=rest.gone===e.id,b=btn(r,'trash-2',sure?'Forget it now':'Forget',()=>{if(sure){rest.gone='';restDo('discard',{id:e.id})}else{rest.gone=e.id;restDraw()}});b.dataset.key='gone'+e.id;b.title='The copies and originals stay. DENBOX can no longer undo or explain this batch.';if(sure)el(r,'small','The copies stay, but Undo and “Why this?” end for this batch.')}}}
 restLearned(box,v)
}
function restStop(acts){let s=btn(acts,'square','Stop',()=>restDo('stop'));s.className='danger';s.id='reststop'}
function restLearned(box,v){
 let d=el(box,'details','','restmore');d.open=rest.learned;d.ontoggle=()=>rest.learned=d.open;el(d,'summary','What DENBOX learned'+(v.learned?.length?' ('+v.learned.length+')':''))
 if(!v.learned?.length)el(d,'p','Nothing yet. After a batch, “Remember for next time” keeps the rule here, with small made-up tests and without your files.','compsmall')
 for(let r of v.learned||[]){let s=el(d,'section','','restrule');el(s,'b',r.name);if(r.why)el(s,'p',r.why,'toolerror');for(let t of r.tests){el(s,'p',t.say,'compsmall');let ul=el(s,'ul');for(let c of t.cases){let li=el(ul,'li');el(li,'span',Object.entries(c.values).map(([k,x])=>k+' '+x).join(', '));el(li,'span',' → ');el(li,'code',c.want)}}
  if(!r.why)el(s,'p','Tried again just now: '+restN(r.tests.reduce((n,t)=>n+t.cases.length,0),'test')+' passed.','compsmall')
  let a=el(s,'div','','row');if(v.id&&!v.copies&&!r.why)btn(a,'wand-2','Use for these files',()=>restDo('rule',{rule:r.file}));btn(a,'folder','Show the rule file',()=>restDo('rulefile',{rule:r.file})).title='To take it to another computer. It holds the rule and its made-up tests, none of your files.';btn(a,'trash-2','Forget',()=>restDo('forget',{rule:r.file}))}
 btn(el(d,'div','','row'),'file-up','Add a rule file…',()=>restDo('bring'))
}
function restSource(p,s){if(s)el(p,'q',s.quote,'restquote').title=s.where+(s.line?', line '+s.line:'');if(s)el(p,'small',s.where+(s.line?', line '+s.line:''))}
function restBatch(box,v){
 if(v.busy){let b=el(box,'p',restBusy(v.busy),'compnote');b.id='restbusy';b.setAttribute('role','status');let a=el(box,'div','','row compacts');restStop(a);if(v.busy.model)el(a,'small',v.busy.model+', on '+restHere);return}
 if(v.open){let n=el(box,'div','','compnote');el(n,'span','The last run was interrupted. Nothing is lost: finish it, or undo it.')}
 if(v.gone&&!v.open)el(box,'p',restGone(v)+' The button below makes '+(v.gone===1?'it':'them')+' again.','compnote').id='restgone'
 if(v.note)el(box,'p',v.note,'compnote')
 if(v.state==='show')return restExample(box,v)
 if(v.done&&!v.open&&(!v.pending||v.done.undo))restResult(box,v)
 if(v.maybe)restMaybe(box,v);else if(v.question)restQuestion(box,v)
 if(!v.maybe&&!v.question&&v.changed.length&&!v.done)restDiff(box,v.changed,restSettled(v),v.last?.kind==='answer'?'That one answer settled '+restN(v.changed.length,'file')+'.':v.last?.kind==='correction'?v.last.text+'.':'')
 restList(box,v)
 for(let c of v.corrections){let r=el(box,'div','','restrow');icon(r,'corner-down-right');el(r,'span',c.text+' · '+({item:'this item',matching:'matching items',batch:'this batch'})[c.scope]);btn(r,'x','Remove',()=>restDo('drop',{n:c.n})).dataset.key='drop'+c.n}
 let s=el(box,'div','','restsayrow'),t=el(s,'input');t.id='restsay';t.value=rest.draft;t.maxLength=400;t.placeholder=v.question?'Or say it: “Paid date”':'“Use the issue date for reimbursements”';t.setAttribute('aria-label','Tell DENBOX what to change');t.oninput=()=>rest.draft=t.value;t.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();restSay(t.value)}}
 btn(s,'corner-down-left','Change',()=>restSay(t.value));restMic(s);restHear(box)
 let acts=el(box,'div','','row compacts'),names=Object.fromEntries(v.items.filter(x=>x.state==='ready').map(x=>[x.id,x.name])),g=btn(acts,'copy-check',v.gone&&!v.open?'Make the missing '+(v.gone===1?'copy':'copies')+' again':v.copies||v.open?'Apply to the copies':'Make '+restN(v.ready,'copy','copies')+(v.question?' already':''),()=>restDo('make',{names}));if(!v.question)g.className='primary';g.id='restmake';g.disabled=!v.ready||v.copies>0&&!v.pending&&!v.open
 if(v.back)btn(acts,'undo-2','Take back',()=>restDo('back')).id='restback'
 if(v.copies||v.gone||v.open)btn(acts,'rotate-ccw','Undo the copies',()=>restDo('undo')).id='restundo'
 btn(acts,'plus','Add files…',()=>restDo('more'));btn(acts,'x','Close batch',()=>restDo('close')).id='restclose'
 let p=el(box,'p','','compsmall');p.append(v.copies?'The copies are in “'+v.dest+'”. ':'Copies go to “'+v.dest+'”, never over a file that is there. ');if(!v.copies)btn(p,'folder','Another place…',()=>restDo('place'))
 if(!v.question&&v.ready){let r=el(box,'div','','restsayrow'),n=el(r,'input');n.id='restrule';n.placeholder='Name for this rule, such as Receipts';n.setAttribute('aria-label','Name for the rule');n.value=rest.rule||'';n.oninput=()=>rest.rule=n.value;btn(r,'bookmark','Remember for next time',()=>restDo('remember',{name:n.value.trim()||'My rule'}))}
 restLearned(box,v)
}
function restExample(box,v){
 let x=restNow(v),l=el(box,'label','','restfield');el(l,'small','Example');let s=el(l,'select');s.id='restfocus';for(let i of v.items)if(i.state!=='unread')el(s,'option',i.source).value=i.id;s.value=x.id;s.onchange=()=>restDo('focus',{id:s.value})
 let f=el(box,'label','','restfield');el(f,'small','A better name for it');let n=el(f,'input');n.id='restname';n.maxLength=300;n.value=rest.name[x.id]??'';n.placeholder=x.source;n.oninput=()=>{rest.name[x.id]=n.value;go.disabled=!n.value.trim()};n.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();restShow()}}
 let p=el(box,'div','','restparts');p.setAttribute('role','group');p.setAttribute('aria-label','What DENBOX reads in this file. Press one to put it into the name.')
 for(let k of v.fields){if(k.raw.length>60)continue;let b=btn(p,'plus',k.label+': '+k.raw,()=>{let a=n.selectionStart??n.value.length,z=n.selectionEnd??a,t=k.raw;n.value=n.value.slice(0,a)+t+n.value.slice(z);rest.name[x.id]=n.value;go.disabled=false;n.focus();n.setSelectionRange(a+t.length,a+t.length)});b.title=k.source?k.source.where+': '+k.source.quote:''}
 restHear(box);let acts=el(box,'div','','row compacts'),go=btn(acts,'wand-2','Do the rest',restShow);go.className='primary';go.id='restgo';go.disabled=!n.value.trim()
 let b=btn(acts,'history','Learn from files I named before…',()=>restDo('learn'));b.id='restlearn';b.title='No example needed: DENBOX reads how you named earlier files';restMic(acts);btn(acts,'x','Close batch',()=>restDo('close'))
 el(box,'p',v.route?.why||'“'+v.route?.name+'”, on '+restHere+', helps if a file does not say what its values are. Nothing is written yet.','compsmall');restLearned(box,v)
}
function restQuestion(box,v){
 let q=v.question,a=el(box,'section','','restask');a.id='restask';a.tabIndex=-1;a.setAttribute('aria-labelledby','restq');let h=el(a,'h3',q.ask);h.id='restq';if(!q.real)el(a,'p','No file here shows the difference, so this example is made up. It is not copied.','compnote');el(a,'p',q.because)
 let o=el(a,'div','','restopts');q.options.forEach((x,n)=>{let b=el(o,'button');b.type='button';b.dataset.key='opt'+n;el(b,'b',x.label);el(b,'span',x.name);b.onclick=()=>restDo('answer',{n})})
 if(rest.seen===q.id){let d=el(a,'div','','restsrc');for(let x of q.options){let p=el(d,'p');el(p,'b',x.label+': ');restSource(p,x.source)}el(d,'small','From “'+q.source+'”')}
 let r=el(a,'div','','row');btn(r,'text-search',rest.seen===q.id?'Hide the source':'Show where '+(/date/.test(q.ask)?'the dates':'these')+' came from',()=>{rest.seen=rest.seen===q.id?'':q.id;restDraw()}).dataset.key='src'
 if(q.real){btn(r,'pencil','Neither',()=>{rest.edit=rest.edit==='q'?'':'q';restDraw();$('restneither')?.focus()}).dataset.key='neither';btn(r,'skip-forward','Skip this one',()=>restDo('later',{id:q.id})).dataset.key='later';btn(r,'history','Look at files I named before…',()=>restDo('learn')).dataset.key='learn'}
 if(rest.edit==='q'&&q.real)restType(a,'restneither',q.options[0].name,t=>{rest.edit='';restDo('neither',{name:t})})
 if(q.settles.length>1)el(a,'small','Your answer settles '+restN(q.settles.length,'file')+'.')
}
function restType(box,id,value,done){let r=el(box,'div','','restsayrow'),n=el(r,'input');n.id=id;n.value=value;n.maxLength=300;n.setAttribute('aria-label','New name');n.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();done(n.value)}if(e.key==='Escape'){e.stopPropagation();rest.edit='';restDraw()}};btn(r,'lock','Keep this name',()=>done(n.value));return n}
function restDiff(box,rows,title,why){let s=el(box,'section','','restdiff');s.setAttribute('aria-label','What changed');el(s,'b',title);if(why)el(s,'p',why,'compsmall');let t=el(s,'table'),h=el(el(t,'thead'),'tr');for(let c of ['File','Before','After'])el(h,'th',c).scope='col';let b=el(t,'tbody');for(let x of rows.slice(0,30)){let r=el(b,'tr');el(r,'td',x.source);el(r,'td',x.before||REST[x.was]?.[1]||'—');el(r,'td',x.after||REST[x.now]?.[1]||'—')}if(rows.length>30)el(s,'small','and '+(rows.length-30)+' more')}
function restMaybe(box,v){let m=v.maybe;restDiff(box,m.diff,m.diff.length?'This would change '+restN(m.diff.length,'name')+'.':'This would change nothing.',m.text+'. Only a look: nothing has changed yet.');let r=el(box,'div','','row');let u=btn(r,'check','Use it',()=>restDo('use'));u.className='primary';u.dataset.key='use';btn(r,'x','Leave it',()=>restDo('leave')).dataset.key='leave'}
function restList(box,v){
 let c=v.counts,need=v.items.filter(x=>!['ready','duplicate','skipped'].includes(x.state)).length,h=el(box,'div','','restrow');el(h,'b',restN(c.ready||0,'file')+' of '+v.items.length+' '+((c.ready||0)===1?'has a name':'have names')+(need?', '+need+(need===1?' needs you':' need you'):''));if(v.check&&!v.question)btn(h,'scan-search','What should I check first?',()=>{rest.open=v.check;restDraw();box.querySelector('[data-row="'+CSS.escape(v.check)+'"]')?.scrollIntoView({block:'nearest'})}).dataset.key='check'
 let l=el(box,'ul','','restlist');for(let x of v.items){
  let li=el(l,'li');li.dataset.row=x.id;li.dataset.is=x.state;let changed=v.changed.some(y=>y.id===x.id);if(changed)li.classList.add('new');let b=el(li,'button','','restitem');b.type='button';b.dataset.key='row'+x.id;b.setAttribute('aria-expanded',rest.open===x.id);b.onclick=()=>{rest.open=rest.open===x.id?'':x.id;rest.edit='';restDraw()}
  icon(b,x.lock?'lock':REST[x.state][0]);el(b,'span',x.source,'restold');el(b,'span',x.name||REST[x.state][1]+(x.of?' as “'+x.of+'”':x.lacks?': “'+x.lacks+'”':''),x.name?'restnew':'restopen');if(x.lock)el(b,'small','kept');else if(x.found)el(b,'small','found by the model');if(x.there==='edited')el(b,'small','copy changed by you');if(x.there==='missing')el(b,'small','copy is gone')
  if(rest.open===x.id)restWhy(li,x,v)}
}
function restWhy(li,x,v){
 let d=el(li,'div','','restwhy');for(let w of x.why){let p=el(d,'p');el(p,'span',w.text+' ');restSource(p,w.source)}for(let n of x.notes)if(!x.why.some(w=>w.text.startsWith(n)))el(d,'p',n);if(x.partly)el(d,'p',x.partly,'compsmall');let got=v.done?.items?.[x.id];if(got?.why)el(d,'p',got.why)
 let r=el(d,'div','','row');if(rest.edit===x.id){let n=restType(d,'restedit',x.name||x.source,t=>{rest.edit='';restDo('name',{id:x.id,name:t})});setTimeout(()=>{if(document.activeElement?.closest?.('#comp')&&document.activeElement!==n&&rest.edit===x.id)n.focus()},0)}
 else if(x.state!=='skipped')btn(r,'pencil',x.name?'Change the name':'Name it myself',()=>{rest.edit=x.id;restDraw();$('restedit')?.focus()}).dataset.key='edit'+x.id
 if(x.lock)btn(r,'lock-open','Unlock',()=>restDo('unlock',{id:x.id})).dataset.key='unlock'+x.id;else if(x.state==='ready')btn(r,'lock','Keep mine',()=>restDo('keep',{id:x.id})).dataset.key='keep'+x.id
 if(x.state==='clash')btn(r,'list-ordered','Add a number',()=>restDo('number',{id:x.id}));if(x.state==='skipped')btn(r,'undo-2','Do not skip',()=>restDo('unskip',{id:x.id}));else if(x.state!=='duplicate')btn(r,'skip-forward','Skip',()=>restDo('skip',{id:x.id})).dataset.key='skip'+x.id
 if(x.there==='edited')btn(r,'copy-plus','Copy the original again beside it',()=>restDo('rescue',{id:x.id}))
}
function restResult(box,v){
 let s=el(box,'section','','compnote');s.tabIndex=-1;el(s,'span',restDone(v));if(v.copies||!v.done.undo)btn(s,'folder-open',restMac?'Show in Finder':'Show in the folder',()=>restDo('reveal'));if(v.done.undo||!v.index||v.index.there!=='same')return
 let r=el(box,'div','','restsayrow'),a=el(r,'select');a.id='restapp';a.setAttribute('aria-label','App to open the index in');for(let x of rest.apps)el(a,'option',x.name).value=x.bundle;if(![...a.options].some(o=>o.value===rest.app))rest.app=a.options[0]?.value||'';a.value=rest.app;a.onchange=()=>rest.app=a.value
 let w=el(r,'select');w.id='restrowpick';w.setAttribute('aria-label','File to look up in the index');let had=v.items.filter(x=>x.copy);for(let x of had)el(w,'option',x.source).value=x.id;let pick=had.find(x=>x.id===rest.open)||had.find(x=>x.uses.length)||had[0];if(pick)w.value=rest.look&&had.some(x=>x.id===rest.look)?rest.look:pick.id;w.onchange=()=>rest.look=w.value
 btn(r,'app-window','Open the index and check this line',()=>restDo('verify',{id:w.value,app:a.value})).id='restverify'
 let g=v.report;if(g){let p=el(box,'p',g.seen?g.app+' shows it: “'+g.source+'” is “'+g.name+'”. DENBOX read that from its window just now.':g.app+' is open, but its window does not show that line, so this is not confirmed.','compnote');p.setAttribute('role','status')}
}
