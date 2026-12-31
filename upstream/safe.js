// The Secure Folder in Preferences, Privacy (folder.py): off until its owner switches it on, closed until macOS knows who is there, and never part of a chat, a search, an export or a backup.
let safeLook=null   // of the page that is open: looks whether the folder has closed
workAround('agentData',was=>v=>v.folder==='closed'?void safeLook?.():was(v))
const safeAsk=what=>healthAsk('folder',what)
function safePrivacy(){
 const box=el(pane,'section','','linkcard safebox');box.id='safebox';box.tabIndex=-1;el(box,'h3','Secure Folder');const body=el(box,'div'),said=el(box,'p');said.setAttribute('role','status')
 let fields={},kept={},typed={},timer=0   // typed: what was typed and is not saved yet. It is in this page only, and gone when the page closes
 const mine=()=>{for(let [k,i] of Object.entries(fields)){if(i.value===(kept[k]||''))delete typed[k];else typed[k]=i.value}}
 const watch=left=>{clearTimeout(timer);timer=setTimeout(look,Math.min(left*1000+200,5000))},look=safeLook=async()=>{if(!box.isConnected)return;let v=await safeAsk({do:'still'}).catch(()=>null);if(!box.isConnected||!body.querySelector('.safelist'))return;if(!v||v.state==='open')return watch(v?v.left:5);mine();draw(v);said.textContent=Object.keys(typed).length?'It has closed by itself. What you typed and did not save is there again when you open it.':'It has closed by itself.'}
 const go=async what=>{said.textContent=what.do==='open'?'macOS asks who is there…':'';if(what.do==='close')typed={};else mine()
  try{let v=await safeAsk(what);if(!box.isConnected)return;if(what.do==='keep'||what.do==='wipe')typed={};draw(v);said.textContent=v.notice||(what.do==='keep'?'Saved.':'')}
  catch(e){if(!box.isConnected)return;let v=await safeAsk({do:'still'}).catch(()=>null);if(v?.state==='open'&&!body.querySelector('.safelist'))v=await safeAsk({}).catch(()=>null);else if(v?.state==='open')v=null;if(!box.isConnected)return;if(v)draw(v);said.textContent=e.message+(v?.state==='closed'&&Object.keys(typed).length?' What you typed is there again when you open it.':'')}}   // what was typed stays in its fields
 const draw=v=>{
  clearTimeout(timer);body.replaceChildren();fields={};let acts
  if(v.state==='off'){el(body,'p','A place for what forms ask again and again: your name, address and phone number, and receipts. It is one encrypted file on this Mac. Its key is in your Keychain, and it opens with Touch ID or your password.','muted');el(body,'p','DENBOX never puts card numbers, security codes, PINs or passwords in it, and never gives it to a model, a search, an export or a backup.','muted');btn(el(body,'div','','healthacts'),'lock-keyhole','Switch on the Secure Folder',()=>go({do:'on'}));return icons()}
  if(v.state==='closed'){el(body,'p','It is closed.');acts=el(body,'div','','healthacts');btn(acts,'lock-keyhole-open','Open',()=>go({do:'open'}));btn(acts,'trash-2','Remove…',away);return icons()}
  el(body,'p','It is open, and closes by itself after five minutes without use.','muted');el(body,'label','Details for forms');let list=el(body,'div','','safelist');kept=v.details;watch(v.left)
  for(let [k,name] of Object.entries(v.names)){let r=el(list,'label'),i;el(r,'span',name);i=el(r,'input');i.value=typed[k]??v.details[k]??'';i.maxLength=200;i.autocomplete='off';fields[k]=i}
  acts=el(body,'div','','healthacts');btn(acts,'save','Save',()=>go({do:'keep',values:Object.fromEntries(Object.entries(fields).map(([k,i])=>[k,i.value]))}))
  el(body,'label','Ways to pay');if(!v.methods.length)el(body,'p','None. A shop or bank has to give out a reference for that, and no service that DENBOX works with does so yet. You pay on the page of the shop, and DENBOX does not see it.','muted');for(let m of v.methods){let r=el(body,'div','','shortcut');el(r,'span',m.text);btn(r,'trash-2','',()=>go({do:'forget',kind:'methods',which:m.id}),'Remove '+m.text)}
  el(body,'label','Receipts');if(!v.receipts.length)el(body,'p','None yet. After a form was sent and the page confirmed it, the confirmation is kept here while the folder is open.','muted');for(let x of v.receipts.slice(0,100)){let r=el(body,'div','','shortcut'),t=el(r,'span',x.host+(x.number?' · '+x.number:'')+(x.total?' · '+x.total:''));el(t,'small',new Date(x.at*1000).toLocaleDateString()+' · '+x.line);btn(r,'trash-2','',()=>go({do:'forget',kind:'receipts',which:x.id}),'Remove this receipt')}
  acts=el(body,'div','','healthacts');btn(acts,'lock-keyhole','Close now',()=>go({do:'close'}));btn(acts,'trash-2','Remove…',away);icons()
 }
 const away=()=>confirmBox('Remove the Secure Folder?','The file and its key are deleted from this Mac. It cannot be undone, and there is no copy in a backup. What a shop or a website already has stays there.','Remove it',async()=>{try{await safeAsk({do:'wipe'})}catch(e){message(e.message)}settings('Privacy');safeShow()})
 safeAsk({}).then(v=>box.isConnected&&draw(v)).catch(e=>{said.textContent=e.message})
}
// “Open my Secure Folder”, as a message, or from the commands.
function safeShow(){settings('Privacy');let b=$('safebox');b?.scrollIntoView?.({block:'start'});b?.focus({preventScroll:true})}
SETTINGS_INDEX.Privacy+=' secure folder vault address name phone form details receipt payment card touch id lock encrypted'
{const old=PAGES.Privacy;PAGES.Privacy=()=>{old();let mark=pane.querySelector('#stored')?.previousElementSibling;safePrivacy();if(mark)pane.insertBefore($('safebox'),mark)}}
{const old=extraCommands;extraCommands=()=>{command('lock-keyhole','Open the Secure Folder',safeShow);old()}}
