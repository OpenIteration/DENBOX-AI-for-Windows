// The question before every answer of a cloud model, or of Ollama or LM Studio on another computer: the exact text, where it goes, and a decision for each thing that looks like a secret.
// Nothing has been sent when it appears. Closing it in any way means no. The app checks the answer again (outgoing.py).
function cloudQuestion(v){
 let a=v.cloudAsk,decided=false,ready=true,texts=[],ticks=()=>{send.disabled=!ready||!boxes.every(b=>b.checked)},beside=false,boxes=[],send   // beside: something new is typed already, so the text comes back only after a no
 // What was typed goes back into the message box, so a no loses nothing.
 if(v.keep!==undefined){submitting=false;if(q.value)beside=true;else if(v.retryRoom==null||v.retryRoom===current){if(v.retryEdit&&rows.some(r=>r[0]===v.retryEdit))setEditing(v.retryEdit,v.keep);else fill(v.keep);if(v.skill)pickSkill(v.skill)}if(v.retryModel)routeOnce=v.retryModel;computeBack(v.retryCompute,v.retryRoom??current);composer()}
 notice.hidden=true;modalStart(a.program?'Send this to another computer?':'Send this to the cloud?')
 el(modal,'p','For this one answer, the text below goes to this model. Nothing has been sent yet.');askedFacts(modal,[['Model',a.model],[a.program?'Program':'Provider',a.provider]])
 for(let p of a.parts){let d=el(modal,'details','','cloudpart');d.open=!p.known;el(d,'summary',p.title+' · '+p.text.length.toLocaleString()+' characters');let t=askedText(d,p.text,p.title);if(!p.known)texts.push(t)}   // known: agreed to before, for the same model in this chat
 let more=el(modal,'div')
 for(let t of a.left)el(modal,'p',t,'muted')
 if(a.secrets.length){let w=el(modal,'p',a.secrets.length===1?'This looks like a secret. Tick it only if you want to send it, or cancel and take it out.':'These look like secrets. Tick each one only if you want to send it, or cancel and take them out.','toolerror');w.setAttribute('role','alert')
  for(let s of a.secrets){let row=el(modal,'label','','removepick'),c=el(row,'input');c.type='checkbox';c.value=s.id;el(row,'span','Send the '+s.kind+' in '+s.where+' ('+s.hint+')');boxes.push(c);c.onchange=ticks}}
 send=command(a.program?'send':'cloud',a.program?'Send to '+a.program:'Send to the cloud',()=>{decided=true;if(v.retryCompute){computeOnce.delete(v.retryRoom??current);computeChip()}
  if(v.keep!==undefined&&v.retryRoom===current&&q.value===v.keep){clearTimeout(draftTimer);draftSave=null;setEditing(0);q.value='';q.style.height='auto';staged=[];routeOnce='';pickSkill('');submitting=true;clearTimeout(submitTimer);submitTimer=setTimeout(()=>{if(submitting){submitting=false;composer()}},15000);drawAttach()}
  post('cloudYes',{mark:a.mark,secrets:boxes.map(b=>b.value)})
  if(beside&&v.retryRoom===current&&q.value)q.oninput()})   // the app takes the message box for sent: what else is typed there is saved again
 send.className='primary';ticks();askedGate(more,texts,v=>{ready=v;ticks()})
 command('x','Cancel',()=>{}).focus()
 modal.addEventListener('close',()=>{if(!decided){post('cloudNo',{mark:a.mark});if(beside&&(v.retryRoom==null||v.retryRoom===current))giveBack(v.keep,v.skill)}},{once:true});icons()
}
