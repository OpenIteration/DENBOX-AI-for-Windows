// Live voice bar. release.py owns the session; this shows its state.
const talk={on:false,state:'',level:0,voices:[]}
const TALK={starting:'Starting the microphone…',asking:'macOS is asking for microphone access',listening:'Listening. Just start talking. Begin with “Computer,” or “Browser,” for a task.',mute:'The microphone is sending no sound. Check System Settings, Sound, Input.',hearing:'Hearing you…',writing:'Writing down what you said…',thinking:'Thinking…',speaking:'Reading the answer aloud'}
const TALKEND={nospeech:'macOS cannot write down speech by itself in the language of this Mac. Type the task, or use the dictation of macOS (System Settings, Keyboard).',speechdenied:'Speech recognition is off for DENBOX Microphone. Turn it on in System Settings, Privacy & Security, Speech Recognition.',nothing:'Nothing was heard. Please say it again.',voicechat:'End voice chat first.',busy:'A task is using the model. Wait for it to finish, or stop it.',denied:'Microphone access is off. Turn it on in System Settings, Privacy & Security, Microphone.',restricted:'This Mac does not allow microphone access.',nodevice:'No microphone was found.',changed:'The microphone changed. Start voice chat again.',quiet:'Voice chat ended after five quiet minutes.',nohelper:'The microphone helper did not start.',broken:'Voice chat stopped because of an error.',lost:'The microphone helper stopped.',moved:'Voice chat ended because you left that chat.',said:'Voice chat has ended, as you said.'}
function talkToggle(){post('talk',{op:talk.on?'stop':'start'})}
// A spoken task never touches what is already typed in the message box.
async function talkTask(t){
 if(!t.send){pickAgent(t.mode);return fill((q.value.trim()?q.value.trim()+' ':'')+t.text,1)}
 if(editing){setEditing.aside=[(setEditing.aside||'').trimEnd(),t.text].filter(Boolean).join('\n\n');return message('Finish or cancel the edit first. After that, your spoken words stand in the message box.','OK',()=>{})}   // the box holds the edited message now
 if(await agentStart('start',{task:t.text,mode:t.mode,think:prefs.depth==='Deep'})){if(q.value.trim())q.oninput();return}
 if(!q.value.trim())pickAgent(t.mode);fill(t.text);message('The task did not begin. Your spoken words are in the message box.','OK',()=>{})
}
function talkData(v){
 if(compHeard(v))return
 if(v.voices){talk.voices=v.voices;let a=$('voicepick');if(a)fillVoices(a);charVoices()}
 if(v.level!==undefined){talk.level=v.level;let b=$('talklevel');if(b)b.style.transform='scaleX('+v.level+')';return}
 if(v.missed)message('I could not make that out. Please say it again.')
 if(v.task)talkTask(v.task)
 if(v.draft!==undefined)fill((q.value.trim()?q.value.trim()+' ':'')+v.draft,1)
 if(v.state){let fresh=!talk.on;talk.on=true;if(v.state!==talk.state||fresh){talk.state=v.state;drawTalk()}}
 if(v.ended){talk.on=false;talk.state='';drawTalk();if(TALKEND[v.ended])message(TALKEND[v.ended],'OK',()=>{})}
}
function drawTalk(){
 let bar=$('talkbar'),b=$('talkbutton');b.classList.toggle('on',talk.on);b.title=talk.on?'End voice chat':'Voice chat';b.setAttribute('aria-pressed',talk.on);bar.hidden=!talk.on;bar.replaceChildren();charShow();if(!talk.on)return
 icon(bar,{speaking:'volume-2',thinking:'brain',writing:'pencil'}[talk.state]||'mic');el(bar,'span',TALK[talk.state]||'','clip');if(['listening','hearing'].includes(talk.state)){let m=el(bar,'div','','meter');m.setAttribute('aria-hidden','true');el(m,'i').id='talklevel'}
 if(talk.state==='hearing')btn(bar,'check','Done talking',()=>post('talk',{op:'done'}));if(talk.state==='speaking')btn(bar,'hand','Interrupt',()=>post('talk',{op:'interrupt'}));btn(bar,'mic-off','End',()=>post('talk',{op:'stop'}));icons()
}
function fillVoices(a){a.replaceChildren();el(a,'option','System voice').value='';for(let [n,l] of [...talk.voices].sort((a,b)=>a[1].localeCompare(b[1])||a[0].localeCompare(b[0])))el(a,'option',n+' · '+l.replace('_','-')).value=n;a.value=prefs.voice||''}
PAGES.Voice=()=>{
 el(pane,'p','Voice chat listens through your Mac’s current microphone and writes your words down with Whisper, on this Mac. The sound is not saved. It does not listen while an answer is prepared or read aloud.','muted')
 el(pane,'label','Voice for reading aloud');let a=el(pane,'select');a.id='voicepick';a.setAttribute('aria-label','Voice for reading aloud');fillVoices(a);a.onchange=()=>setPref('voice',a.value)
 paneDropdown('Speed','pace',['Normal','Slower','Faster']);paneDropdown('When you stop talking','talksend',['Send right away','Let me check first']);btn(pane,'play','Hear a sample',()=>post('talk',{op:'sample'}));el(pane,'p','More natural voices can be added in System Settings, Accessibility, Spoken Content.','muted');post('talk',{op:'voices'})
}
