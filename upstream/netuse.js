// The sign beside the plane: how fast DENBOX is using the internet now, and in the corner the address it is connected with, as a browser shows it (netuse.py). Nothing here goes online.
let net={on:[],down:null,up:null,total:[0,0],before:[]},netCard=null
const NET_IDLE=new Set(['D8','D11','D14','D25']),NET_WHAT={D1:'Cloud model',D2:'Model catalogue',D3:'Model download',D4:'Web search',D5:'Web page',D6:'Law lookup',D8:'DENBOX browser',D11:'Connected program',D12:'Connected web service',D13:'Git',D14:'Terminal',D25:'Program that makes media',D30:'Model service',D31:'Your search service',D35:'Claude Code'}
// Bits per second, as the providers of internet connections count.
const netSpeed=n=>n==null?'':n<1e3?'0 kbps':n<1e6?Math.round(n/1e3)+' kbps':n<1e9?(n/1e6).toFixed(n<1e7?1:0)+' Mbps':(n/1e9).toFixed(1)+' Gbps'
const netSize=n=>n<1e3?n+' bytes':n<1e6?Math.round(n/1e3)+' KB':n<1e9?(n/1e6).toFixed(1)+' MB':(n/1e9).toFixed(2)+' GB'
const netTo=u=>u.replace(/^https?:\/\/(www\.)?/,'').replace(/\/$/,'')
// A browser or terminal that is only open counts as busy while bytes move.
const netBusy=()=>net.on.some(v=>!NET_IDLE.has(v.way))||(net.down||0)+(net.up||0)>=1e3
function netShow(){
 let b=$('netButton'),w=$('netWhere');if(!b)return
 let off=!navigator.onLine||flight?.on,busy=!off&&netBusy(),down=net.down||0,up=net.up||0,most=up>down*2?'↑ '+netSpeed(up):'↓ '+netSpeed(down),say=!busy?'':net.down==null?'Online':most,sign=off?'wifi-off':'wifi'
 b.hidden=false;if(b.dataset.sign!==sign){b.dataset.sign=sign;b.querySelector('i,svg').replaceWith(Object.assign(document.createElement('i')));b.querySelector('i').dataset.lucide=sign;icons()}
 b.classList.toggle('on',busy);b.querySelector('span').textContent=say
 let now=net.on.at(-1),what=!navigator.onLine?'No internet connection':flight?.on?'Flight mode is on: DENBOX is not using the internet':busy?'DENBOX is using the internet'+(net.down!=null?': '+netSpeed(net.down)+' down, '+netSpeed(net.up)+' up':''):'DENBOX is not using the internet now'
 b.setAttribute('aria-label',what);b.title=what+'. Click to see with whom.'
 let to=!off&&busy&&net.on.filter(v=>v.to).at(-1),text=to?netTo(to.to)+(net.on.length>1?'  +'+(net.on.length-1):''):busy&&now?NET_WHAT[now.way]||'':'';w.hidden=!text;w.textContent=text;w.title=to?to.to:'';netPlace()
 if(netCard)netDraw()
}
// It takes the room that is free on the right; in a narrow window it has a line of its own.
function netPlace(){
 let w=$('netWhere');if(!w||w.hidden)return;let room=document.querySelector('main').getBoundingClientRect().right-$('netButton').getBoundingClientRect().right-24;w.classList.toggle('below',room<130);w.style.maxWidth=room<130?'':Math.min(360,room)+'px'
}
addEventListener('resize',netPlace)
function netTake(v){net=v;netShow()}
function netDraw(){
 let c=netCard,at=c.contains(document.activeElement);c.replaceChildren();let h=el(c,'div','','row');el(h,'b',$('netButton').getAttribute('aria-label'),'grow');let x=btn(h,'x','',netClose,'Close')
 let row=(v,t)=>{let r=el(c,'div','','netrow');el(r,'span',v.to?netTo(v.to):NET_WHAT[v.way]||'').title=v.to||'';el(r,'small',t)}
 for(let v of net.on)row(v,(NET_WHAT[v.way]||'')+(NET_IDLE.has(v.way)&&!netBusy()?', open':', now'))
 let old=net.before.filter(b=>!net.on.some(v=>v.to===b.to)).slice(0,8);if(old.length){el(c,'small','Before','nethead');for(let b of old)row(b,(NET_WHAT[b.way]||'')+', '+new Date(b.at*1000).toLocaleTimeString([],{hour:'numeric',minute:'2-digit'}))}
 el(c,'small',(net.total[0]+net.total[1]?'Measured since DENBOX was opened: '+netSize(net.total[0])+' received, '+netSize(net.total[1])+' sent. ':'')+'Only DENBOX, its browser and the programs it started. Very short connections can be missing in the figures. Addresses are forgotten when you quit.','muted')
 icons();if(at)x.focus({preventScroll:true})
}
function netClose(){netCard?.remove();netCard=null;$('netButton').setAttribute('aria-expanded',false);$('netButton').focus({preventScroll:true})}
function netPress(){
 if(netCard)return netClose();netCard=document.createElement('div');netCard.id='netCard';netCard.setAttribute('role','dialog');netCard.setAttribute('aria-label','Internet use');$('netButton').closest('footer').append(netCard);$('netButton').setAttribute('aria-expanded',true);netDraw();netCard.querySelector('button').focus({preventScroll:true})
}
addEventListener('keydown',e=>{if(e.key==='Escape'&&netCard){e.stopPropagation();netClose()}},true)
addEventListener('pointerdown',e=>{if(netCard&&!netCard.contains(e.target)&&!$('netButton').contains(e.target)){netCard.remove();netCard=null;$('netButton').setAttribute('aria-expanded',false)}})
addEventListener('online',netShow);addEventListener('offline',netShow)
{const was=flightShow;flightShow=function(){was();netShow()}}
post('net')
