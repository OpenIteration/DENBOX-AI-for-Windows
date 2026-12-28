// How things move on the desktop page: a source that lands, the line from a claim to its source, the wave through what changed, versions under the hand, a page that becomes the 3D workspace, panels and dialogs.
// One clock drives all of it and stops when nothing moves. Whatever moves can be turned round at any moment and keeps its speed. Reduced motion, Quiet mode and a hidden window go straight to the end.
// flow draws what it is told and knows no project: linked.js, scene.js and studio.html say what happened. Styles are in flow.css; every class begins with fl-.
const flow=(()=>{
 const PACE={feedback:140,spatial:300,room:360}
 const calmed=matchMedia('(prefers-reduced-motion:reduce)'),quiet=()=>calmed.matches||document.body.classList.contains('reduce')
 const clamp=(x,a=0,b=1)=>Math.min(b,Math.max(a,x)),mix=(a,b,k)=>a+(b-a)*k,ramp=(k,a,b)=>{let s=clamp((k-a)/(b-a));return s*s*(3-2*s)},hump=k=>Math.sin(Math.PI*clamp(k))
 const make=(p,tag,cls,text)=>{let n=document.createElement(tag);if(cls)n.className=cls;if(text!=null)n.textContent=text;p?.append(n);return n}
 const SVG='http://www.w3.org/2000/svg',draw=(p,tag,a={})=>{let n=document.createElementNS(SVG,tag);for(let k in a)n.setAttribute(k,a[k]);p?.append(n);return n}
 const given=x=>typeof x==='function'?x():x,rectOf=x=>{x=given(x);if(!x)return null;if(x.getBoundingClientRect)x=x.getBoundingClientRect();let w=x.width||0,h=x.height||0,l=x.left??x.x??0,t=x.top??x.y??0;return{left:l,top:t,width:w,height:h,right:l+w,bottom:t+h,x:l+w/2,y:t+h/2}}
 const seen=r=>!!r&&(r.width>0||r.height>0)

 // ---- the clock ----
 const live=new Set,led=new Set   // what moves; what follows it, once per frame
 let frame=0,last=null,late=0
 // Five frames in a row or so that took twice their time: from here on no blur, no soft shadows and no halo (fl-lite in flow.css). The host may set the class itself, to save power.
 const lite=()=>document.body.classList.contains('fl-lite'),strain=gap=>{if(gap>250)return;late=Math.max(0,late+(gap>34?1:-.25));if(late>=5&&!lite())document.body.classList.add('fl-lite')}
 function tick(now){
  if(last!==null)strain(now-last)
  frame=0;let dt=last===null?.008:clamp((now-last)/1000,0,.05);last=now   // after a stall it goes on from where it was instead of leaping
  if(quiet())settle();else for(let m of [...live])m.step(dt)
  for(let f of [...led])f()
  if(live.size)frame=requestAnimationFrame(tick);else last=null
 }
 const wake=()=>{if(!frame)frame=requestAnimationFrame(tick)}
 function settle(){for(let n=0;live.size&&n<20;n++)for(let m of [...live])m.finish()}
 document.addEventListener('visibilitychange',()=>{if(document.hidden){settle();for(let f of [...led])f()}})
 // Numbers on their way. The speed is (1-s)³(V+ks): it begins with the speed there is, ends with none, and never passes the end. (The same curve as play() in scene/motion.mjs.)
 function motion(show,from){
  let x=[...from],v=x.map(()=>0),goal=[...x],reach=x.map(()=>0),leg=null,over=null,held=null
  const m={
   get value(){return x},get goal(){return goal},get moving(){return !!leg},get speed(){return leg?[...v]:x.map(()=>0)},
   to(next,{ms=PACE.spatial,wait=0,by=ms*1.6+120}={}){   // by: after so many ms it is over, however few frames there were. A way out gets no more than its time.
    held=null;if(leg&&next.every((g,i)=>g===goal[i]))return leg.done
    over?.(false);over=null;goal=[...next];let d=goal.map((g,i)=>g-x[i]),far=0
    d.forEach((e,i)=>{reach[i]=Math.max(reach[i],Math.abs(e));if(reach[i])far=Math.max(far,Math.abs(e)/reach[i])})
    if(quiet()||document.hidden||!(ms>0)||!d.some(Boolean)&&!v.some(Boolean)){x=[...goal];v=x.map(()=>0);leg=null;live.delete(m);show(x,false);return Promise.resolve(true)}
    let T=ms/1000*clamp(Math.sqrt(far),.5,1);d.forEach((e,i)=>{if(v[i]*e>0)T=Math.min(T,5*e/v[i])});T=Math.max(T,.03)
    leg={x0:[...x],V:v.map((a,i)=>a*d[i]>0?Math.min(Math.abs(a*T),5*Math.abs(d[i]))*Math.sign(a):a*T),d,T,at:-wait/1000};leg.done=new Promise(f=>over=f);let mine=leg;setTimeout(()=>{if(leg===mine)m.finish()},wait+by);live.add(m);wake();return leg.done
   },
   step(dt){
    if(!leg)return live.delete(m);leg.at+=dt;if(leg.at<0)return;let s=leg.at/leg.T;if(s>=1)return m.finish()
    let u=1-s,{x0,V,d,T}=leg;x=x0.map((a,i)=>{let k=20*d[i]-5*V[i];v[i]=u**3*(V[i]+k*s)/T;return a+(V[i]+k)*(1-u**4)/4-k*(1-u**5)/5});show(x,true)
   },
   // Puts it somewhere else without losing its speed, for when the page was laid out anew under it
   shift(at,speed){let was=over,g=goal;if(speed)v=[...speed];x=[...at];leg=null;over=null;was?.(false);goal=g;return m},
   // A hand leads it; to() then goes on with the speed of the hand
   hold(at){let now=performance.now();if(leg){leg=null;live.delete(m);over?.(false);over=null}
    if(held&&now>held.now)v=at.map((a,i)=>mix(v[i],(a-held.x[i])/(now-held.now)*1000,.5));else if(!held)v=x.map(()=>0);held={x:[...at],now};x=[...at];goal=[...at];show(x,true);return m},
   rested(){if(!held||performance.now()-held.now>80)v=x.map(()=>0);return v},
   finish(){if(!leg)return live.delete(m);x=[...goal];v=x.map(()=>0);leg=null;live.delete(m);let f=over;over=null;show(x,false);f?.(true)},
   stop(){leg=null;v=x.map(()=>0);live.delete(m);let f=over;over=null;f?.(false)}}
  return m
 }

 // ---- the layer over the page, there only while something is in the air ----
 let layer=null
 const air=()=>{if(!layer?.isConnected){layer=make(document.body,'div','fl-layer');layer.setAttribute('aria-hidden','true')}return layer}
 const land_=n=>{n.remove();if(layer&&!layer.childElementCount)layer.remove()}
 const TAKE=['display','position','box-sizing','width','height','margin','padding','border','border-radius','background-color','color','font','letter-spacing','line-height','text-align','text-decoration','white-space','overflow-wrap','flex','align-items','gap','opacity','border-collapse','vertical-align','overflow']
 const bare=n=>{for(let e of [n,...n.querySelectorAll('*')])if(!e.ownerSVGElement)for(let a of ['id','data-k','data-fl','data-field','contenteditable','role','tabindex','aria-live'])e.removeAttribute(a);n.inert=true;n.setAttribute('aria-hidden','true');return n}
 // A picture of a part of the page that looks the same wherever it is put
 function still(node){
  // Its classes still draw it; what they cannot say out of its place is written down. The drawings inside need nothing.
  let copy=node.cloneNode(true),all=n=>[n,...n.querySelectorAll('*')].filter(e=>!e.ownerSVGElement),a=all(node),b=all(copy)
  if(a.length<=600)a.forEach((n,i)=>{let s=getComputedStyle(n);b[i].style.cssText+=';'+TAKE.map(p=>p+':'+s.getPropertyValue(p)).join(';')+';animation:none;transition:none'})
  bare(copy);let r=node.getBoundingClientRect();Object.assign(copy.style,{position:'absolute',inset:'0 auto auto 0',margin:0,width:r.width+'px',height:r.height+'px',transform:'none',opacity:1});return copy
 }

 // ---- a source: a small page that shows how far the reading is ----
 const SHAPE=(kind,name='')=>/\.(csv|tsv|xlsx?|ods|numbers)$/i.test(name)?'table':kind==='sound'?'sound':kind==='image'?'image':'text'
 function page(state='ready',{kind,name}={}){
  let p=make(null,'span','fl-page fl-'+SHAPE(kind,name));p.dataset.state=state;p.setAttribute('aria-hidden','true');let s=make(p,'span','fl-paper')
  for(let i=0;i<(p.classList.contains('fl-table')?12:5);i++)make(s,'i');make(s,'span','fl-scan')
  let mark=draw(p,'svg',{viewBox:'0 0 12 12',class:'fl-mark'});draw(mark,'circle',{cx:6,cy:6,r:6});draw(mark,'path',{d:'M3.2 6.2 5.2 8.1 8.8 4.2',class:'fl-yes',pathLength:1});draw(mark,'path',{d:'M6 3v3.6M6 8.9v.1',class:'fl-no'});return p
 }
 function say(at,state){let p=at?.classList.contains('fl-page')?at:at?.querySelector('.fl-page');if(!p||p.dataset.state===state)return;p.dataset.state=state;p.classList.toggle('fl-just',state!=='reading')}
 // A page flies from one place to another. `to` is asked again in every frame, so it can move or be drawn anew meanwhile. → {done, back()}
 function fly(from,to,{state='reading',kind,name,ms=PACE.spatial+40,wait=0,from:_,...more}={}){
  let held=(from?.size??.35)>.5,a=rectOf(from),b=rectOf(to);if(quiet()||!a||!seen(b))return{done:Promise.resolve(true),back(){}}
  let hold=make(air(),'div','fl-fly'),shade=make(hold,'div','fl-shade'),p=page(state,{kind,name});hold.append(p);let big=more.size||4,w=24*big,h=30*big,gone=false
  let side=a.x<b.x?-1:1,far=Math.hypot(b.x-a.x,b.y-a.y),lift=Math.min(46,far*.14),turn=side*Math.min(9,3+far/90)
  p.style.setProperty('--u',big+'px');hold.style.cssText='width:'+w+'px;height:'+h+'px'
  let m=motion(([k,o])=>{
   let r=rectOf(to);if(seen(r))b=r;let up=hump(k)*lift,s=mix(held?.92:.35,b.width/w,k),x=mix(a.x,b.x,k),y=mix(a.y,b.y,k)-up
   hold.style.transform='translate('+(x-w/2)+'px,'+(y-h/2)+'px)';hold.style.opacity=o;p.style.transform='perspective(700px) rotateZ('+turn*(1-k)+'deg) rotateX('+24*hump(k)+'deg) scale('+s+')'
   shade.style.transform='translate('+3*(1-k)+'px,'+(up*.35+7*(1-k))+'px) rotateZ('+turn*(1-k)+'deg) scale('+s*(1+up/400)+')';shade.style.opacity=.9*(1-k)
  },[0,held?1:0])
  m.to(m.value,{ms:0});let go=async()=>{let ok=await m.to([1,1],{ms,wait});if(ok&&!gone)land_(hold);return ok}
  let done=go();return{done,get moving(){return m.moving},back(){if(gone)return;gone=true;m.to([Math.max(0,m.value[0]-.25),0],{ms:PACE.feedback+40}).then(()=>land_(hold))}}
 }
 let origin=null   // where the next sources come from: the place of a drop, or the button that was used
 const from=x=>{let r=x?.clientX!=null?{left:x.clientX,top:x.clientY}:rectOf(x);origin=r&&{...rectOf(r),until:Date.now()+60000,used:false,size:x?.clientX!=null?.92:.35}}

 // ---- a part of the page that is drawn anew ----
 // let done=flow.keep(box); …draw…; done(). Parts are known by data-fl. One that is still there glides from its old place to its new one; data-flin says how one comes and goes:
 // land (a source, with a .fl-page in it), right, left, up, fade, swap (only comes; data-fldir=-1|1 is the side). data-flat=centre: what counts is its middle. room: the height of the box follows too.
 const books=new WeakMap
 const AWAY={right:r=>[r.width+24,0,1],left:r=>[-r.width-24,0,1],up:()=>[0,16,0],fade:()=>[0,0,0],land:()=>[0,-5,0],swap:(r,n)=>[18*(+n.dataset.fldir||0),+n.dataset.fldir?0:6,0]}
 const parts=box=>{let count=new Map,out=new Map;for(let n of box.querySelectorAll('[data-fl]')){let k=n.dataset.fl,c=(count.get(k)||0)+1;count.set(k,c);out.set(c>1?k+'#'+c:k,n)}return out}
 function keep(box,{into=box,room=false}={}){
  let book=books.get(box);if(!book)books.set(box,book=new Map)
  let old=new Map,high=box.hidden?0:box.getBoundingClientRect().height
  for(let [k,n] of parts(box)){let r=rectOf(n);if(seen(r))old.set(k,{node:n,rect:r,mode:n.dataset.flin,top:n.scrollTop,state:n.querySelector('.fl-page')?.dataset.state})}
  return()=>{
   doors.get(box)?.lay?.()   // a room that is still opening holds what was drawn anew as it held the old
   let now=parts(box),wait=0,side=0,room_=Infinity,gap=Math.min(50,220/Math.max(1,[...now.keys()].filter(k=>!old.has(k)).length))   // many together do not queue
   const rec=k=>{let r=book.get(k);if(!r){r={key:k};r.m=motion(([x,y,o],moving)=>{let s=r.node.style;s.transform=x||y?'translate('+x+'px,'+y+'px)':'';s.opacity=o<1?o:'';r.node.classList.toggle('fl-moving',moving);if(!moving&&!r.fly?.moving)rest(r)},[0,0,1]);book.set(k,r)}return r}
   const rest=r=>{if(r.ghost){r.ghost=false;r.node.remove();if(book.get(r.key)===r)book.delete(r.key)}else if(!r.fly?.moving)book.delete(r.key)}
   for(let [k,n] of now){
    let was=old.get(k),r=book.get(k),mode=n.dataset.flin,slot=n.querySelector('.fl-page');n.style.transform=n.style.opacity='';let at=rectOf(n);if(!seen(at))continue
    if(was||r?.ghost){
     let p=was?.rect||rectOf(r.node),mid=n.dataset.flat==='centre',dx=mid?p.x-at.x:p.left-at.left,dy=p.top-at.top,o=r?r.m.value[2]:1
     if(r?.ghost){r.node.remove();r.ghost=false}
     if(was&&slot&&was.state&&was.state!==slot.dataset.state)slot.classList.add('fl-just')
     if(r?.moving||r?.m.moving||r?.fly?.moving||Math.abs(dx)+Math.abs(dy)>.5||o<1){r=rec(k);r.node=n;if(quiet()){r.m.finish();continue}r.m.shift([dx,dy,o]);place(r);r.m.to([0,0,1],{ms:mode==='right'||mode==='left'||mid?PACE.spatial:240})}
    }else if(mode&&AWAY[mode]&&!quiet()){
     if(mode==='swap'){side=+n.dataset.fldir||0;room_=at.height}
     r=rec(k);r.node=n;r.m.shift(AWAY[mode](at,n));place(r);r.m.to([0,0,1],{ms:mode==='right'||mode==='left'?PACE.spatial:mode==='land'?200:220,wait:mode==='land'?wait+(high?0:70):0})
     if(mode==='land'&&slot&&origin&&Date.now()<origin.until){
      if(!origin.used){origin.used=true;origin.until=Date.now()+400}   // those that come together; not what another chat brings later
      r.fly=fly({left:origin.x+wait*.3,top:origin.y+wait*.12,size:origin.size},()=>r.node.querySelector('.fl-page'),{state:slot.dataset.state,kind:n.dataset.flkind,name:k,wait})
      r.fly.done.then(()=>{let s=r.node.querySelector('.fl-page');if(s)s.style.visibility='';r.fly=null;if(!r.m.moving)rest(r)})
     }
     wait+=gap
    }
    if(r?.fly?.moving&&slot)slot.style.visibility='hidden'
   }
   for(let [k,p] of old)if(!now.has(k)&&p.mode&&AWAY[p.mode]&&!quiet()){
    if(p.mode==='swap'&&(lite()||p.node.getElementsByTagName('*').length>900))continue   // a very long page goes at once instead of being laid out a second time
    let r=rec(k),n=p.node,x=r.m.value;r.node=n;r.ghost=true;bare(n).classList.add('fl-ghost');r.fly?.back();r.fly=null
    Object.assign(n.style,{left:p.rect.left-x[0]+'px',top:p.rect.top-x[1]+'px',width:p.rect.width+'px',height:(p.mode==='swap'?Math.min(room_,p.rect.height):p.rect.height)+'px'});place(r)
    r.top=p.top;r.m.to(p.mode==='swap'?[-18*side,0,0]:AWAY[p.mode](p.rect,n),{ms:p.mode==='right'||p.mode==='left'?PACE.spatial-40:p.mode==='swap'?130:110})
   }
   tide?.look()
   for(let r of book.values())if(r.ghost&&!r.node.isConnected){into.append(r.node);if(r.top)r.node.scrollTop=r.top}   // drawing anew has thrown them out
   if(room)height(box,high)
  }
 }
 const place=r=>{let [x,y,o]=r.m.value;r.node.style.transform=x||y?'translate('+x+'px,'+y+'px)':'';r.node.style.opacity=o<1?o:''}
 const tall=new WeakMap
 function height(box,was){
  let m=tall.get(box),s=box.style;s.height=s.paddingBlock='';let gone=box.hidden||box.dataset.flGone==='1'&&!box.childElementCount,want=gone?0:box.getBoundingClientRect().height
  if(quiet()||Math.abs(was-want)<1&&!m?.moving){delete box.dataset.flGone;return}
  if(!m)tall.set(box,m=motion(([h],moving)=>{if(moving){s.height=h+'px';if(box.dataset.flGone)s.paddingBlock='0'}else{s.height=s.paddingBlock='';if(box.dataset.flGone){delete box.dataset.flGone;box.hidden=true}}},[was]))
  if(gone){box.dataset.flGone='1';box.hidden=false;s.paddingBlock='0'}else delete box.dataset.flGone
  m.shift([was]);s.height=was+'px';m.to([want],{ms:220,wait:gone?60:0})
 }
 // The line under the selected tab glides to the next one, also when the tabs are drawn anew
 const inks=new Map
 function ink(bar,name='tabs'){
  let on=bar?.querySelector('[aria-selected=true]'),r=inks.get(name);if(!on)return;bar.classList.add('fl-inkbar');let line=make(bar,'span','fl-ink'),to=[on.offsetLeft,on.offsetWidth]
  if(!r)inks.set(name,r={m:motion(([x,w])=>{r.line.style.transform='translateX('+x+'px) scaleX('+w/100+')'},to)});let fresh=!r.line;if(r.line!==line)r.line?.remove();r.line=line
  if(fresh)r.m.shift(to);r.m.to(to,{ms:220});let [x,w]=r.m.value;line.style.transform='translateX('+x+'px) scaleX('+w/100+')'
 }

 // ---- the soft line between a claim and its source ----
 // thread(claim, source): nodes, or functions that find them after the page was drawn anew. The same call again keeps it; another claim or source leads it over; thread(null) takes it back.
 let line=null
 const scroller=n=>{for(let p=n?.parentElement;p&&p!==document.body;p=p.parentElement)if(/auto|scroll/.test(getComputedStyle(p).overflowY))return p;return null}
 function ends(){
  let a=given(line.claim),b=given(line.source);if(!a?.isConnected||!b?.isConnected){if(!line.leaving||!line.bare)return null;let [,,,x,y]=line.bare,A=a?.isConnected&&rectOf([...a.getClientRects()].at(-1)||a);return{at:A&&line.dir>0?[A.left,A.right,A.bottom+1.5,x,y]:line.bare,dir:line.dir,dim:1}}
  if(line.a!==a||line.b!==b){line.a?.classList.remove('fl-claim');line.b?.classList.remove('fl-source');a.classList.add('fl-claim');b.classList.add('fl-source');line.a=a;line.b=b;line.sa=scroller(a);line.sb=scroller(b)}
  let A=rectOf([...a.getClientRects()].at(-1)||a),B=rectOf(b),dim=1
  const inside=(y,s)=>{if(!s)return y;let r=s.getBoundingClientRect(),c=clamp(y,r.top+3,r.bottom-3);if(Math.abs(c-y)>1)dim=Math.min(dim,.35);return c}
  // What lies over the claim lies over the line too: a panel or a dialog that covers it, but not the source
  let top=document.elementFromPoint(clamp(A.x,0,innerWidth-1),clamp(A.y,0,innerHeight-1));if(top&&!a.contains(top)&&!top.contains(a)&&!b.contains(top)&&!top.contains(b)&&!top.closest('.fl-layer')&&A.y>0&&A.y<innerHeight&&(!line.sa||!line.sa.contains(top)))dim=0
  let ay=inside(A.bottom+1.5,line.sa),by=inside(clamp(ay,B.top+Math.min(12,B.height/2),B.bottom-Math.min(12,B.height/2)),line.sb)
  if(B.left>=A.right)return{at:[A.left,A.right,ay,B.left-5,by],dir:1,dim};if(B.right<=A.left)return{at:[A.right,A.left,ay,B.right+5,by],dir:-1,dim}
  return{at:[A.left,A.right,ay,clamp(A.x,B.left+14,B.right-14),inside(B.top>A.bottom?B.top-4:B.bottom+4,line.sb)],dir:0,dim}
 }
 function trace(){
  if(!line)return;let e=ends();if(!e||line.leaving&&!line.m.moving)return unthread(true);line.bare=e.at;line.dir=e.dir
  let [k,...off]=line.m.value,[a0,a1,ay,bx,by]=line.at=e.at.map((v,i)=>v+(off[i]||0)),bend=Math.max(28,Math.abs(bx-a1)*.5)
  let d='M'+a0+' '+ay+'L'+a1+' '+ay+(e.dir?'C'+(a1+e.dir*bend)+' '+ay+' '+(bx-e.dir*bend)+' '+by+' '+bx+' '+by:'C'+(a1+26)+' '+ay+' '+bx+' '+mix(ay,by,.4)+' '+bx+' '+by)
  for(let p of line.paths){p.setAttribute('d',d);p.setAttribute('stroke-dasharray',k>=1?'none':clamp(k,.0001)+' 2')}
  line.grad.setAttribute('x1',a0);line.grad.setAttribute('y1',ay);line.grad.setAttribute('x2',bx);line.grad.setAttribute('y2',by+.01)
  line.dot.setAttribute('cx',bx);line.dot.setAttribute('cy',by);line.dot.setAttribute('r',3.2*ramp(k,.86,1));line.svg.style.opacity=e.dim*ramp(k,0,.08)
  line.b.style.setProperty('--fl-lit',ramp(k,.7,1));line.a.style.setProperty('--fl-lit',ramp(k,0,.3))
 }
 const follow=()=>{if(line&&!frame)frame=requestAnimationFrame(tick)}
 function unthread(now){
  let l=line;if(!l)return;const end=()=>{if(line!==l)return;line=null;led.delete(trace);removeEventListener('scroll',follow,true);removeEventListener('resize',follow);l.watch.disconnect();l.a?.classList.remove('fl-claim');l.b?.classList.remove('fl-source');land_(l.svg)}
  if(now||quiet())return end();l.leaving=true;l.m.to([0,0,0,0,0,0],{ms:PACE.feedback+40}).then(ok=>{if(ok&&l.leaving)end()})
 }
 function thread(claim,source){
  if(!claim||!source||!given(claim)||!given(source))return unthread()
  let before=line?.at,a=given(claim),s=scroller(a),same=line&&!line.leaving&&line.a===a&&line.b===given(source)
  if(!same&&s){let r=a.getBoundingClientRect(),v=s.getBoundingClientRect();if(r.top<v.top+8||r.bottom>v.bottom-8)s.scrollTop+=r.y+r.height/2-v.y-v.height/2}   // the sentence stays in view
  if(!line){
   let svg=draw(air(),'svg',{class:'fl-threads'}),grad=draw(draw(svg,'defs'),'linearGradient',{id:'fl-grad',gradientUnits:'userSpaceOnUse'});draw(grad,'stop',{offset:0,class:'fl-g0'});draw(grad,'stop',{offset:1,class:'fl-g1'})
   line={svg,grad,paths:['fl-halo','fl-line'].map(c=>draw(svg,'path',{class:c,pathLength:1,stroke:'url(#fl-grad)'})),dot:draw(svg,'circle',{class:'fl-dot'}),watch:new ResizeObserver(follow)}
   line.m=motion(()=>{},[0,0,0,0,0,0]);led.add(trace);addEventListener('scroll',follow,true);addEventListener('resize',follow)
  }
  Object.assign(line,{claim,source,leaving:false});let e=ends();line.watch.disconnect();line.watch.observe(line.a);line.watch.observe(line.b)
  if(before&&!same&&e)line.m.shift([line.m.value[0],...e.at.map((v,i)=>before[i]-v)])
  line.m.to([1,0,0,0,0,0],{ms:before&&line.m.value[0]>.5?PACE.spatial:PACE.room});trace();follow()
 }

 // ---- the wave that reaches only what changed ----
 // wave(where, [{el, before, after?}]): a light runs from the changed fact to each value; there the old one steps aside, struck through, and the new one takes its place.
 // Both stay together for `hold` ms, and after that whenever the value is pointed at or focused. Values out of view are told of at the edge they are beyond. el may be a function, so a page drawn anew keeps the old values. → {done, clear()}
 let tide=null
 const ground=n=>{for(;n;n=n.parentElement){let c=getComputedStyle(n).backgroundColor;if(c&&c!=='transparent'&&!/, 0\)$/.test(c))return c}return 'var(--card)'}   // the old value stands on the colour of its page
 function wave(where,items,{hold=2600,spread=140}={}){
  tide?.clear();let o=rectOf(where),list=items.map(i=>({...i,node:given(i.el)})).filter(i=>i.node&&i.before!=null&&i.before!==(i.after??i.node.textContent)),done=[],tables=new Map,timer=0,svg=null,over=false,more=[]
  const undress=i=>{if(i.node.isConnected&&i.now){i.node.replaceChildren(i.after);i.node.classList.remove('fl-value','fl-told');i.node.style.removeProperty('--fl-lit')}}
  let t={clear(){if(over)return;over=true;clearTimeout(timer);for(let i of list){i.m?.stop();undress(i)}for(let x of more){x.m.stop();land_(x.node)}if(svg)land_(svg);if(tide===t)tide=null},get list(){return list.map(i=>[i.before,i.after])},here:()=>list.some(i=>i.node.isConnected&&i.node.offsetParent)}
  t.drop=()=>{for(let x of more.splice(0))x.m.to([0],{ms:PACE.feedback}).then(()=>land_(x.node))}
  // The page was drawn anew: the old values go on beside the new ones, if these are still there
  t.look=()=>{if(over)return;let gone=0,some=[];for(let i of list)if(!i.node.isConnected){let n=mine(i);if(n){i.node=n;some.push(i)}else gone++}dress(some);for(let i of some){show(i,i.m?i.m.value[0]:1);i.node.classList.toggle('fl-told',!!t.told)}if(gone)t.drop()}
  const mine=i=>{let n=given(i.el);return n?.isConnected&&n.textContent===i.after?n:null}
  tide=t
  // First all of it is written, then all of it is measured: a long table is laid out once
  function dress(some){
   for(let i of some){let n=i.node;i.after??=n.textContent;n.classList.add('fl-value');n.replaceChildren();i.was=make(n,'span','fl-was',i.before);i.was.setAttribute('aria-hidden','true');i.now=make(n,'span','fl-now',i.after)}
   for(let i of some){
    let n=i.node,w=i.was.offsetWidth,words=w-(i.pad??=parseFloat(getComputedStyle(i.was).paddingLeft)*2),m=i.now.offsetWidth,h=i.now.offsetHeight||18,c=n.closest('td'),r=rectOf(n),wide=w*.78+14,table=c?.closest('table')||n.parentElement,g=tables.get(table)
    if(!g)tables.set(table,g={paper:ground(n.parentElement),left:true,right:true})
    i.g=g;i.fit=Math.min(1,(m+6)/Math.max(1,words));i.up=h*.84;i.aside=m/2+w*.39+13
    if(!c)g.left=g.right=false;else if(!g.set){let page=rectOf(c.closest('.lsheet,.lpage,.lslide')||table);g.left&&=r.left-rectOf(c).left>wide;g.right&&=page.right-r.right>wide+6}
   }
   for(let i of some){i.g.set=true;i.was.style.setProperty('--fl-ground',i.g.paper);let side=i.g.left?-1:i.g.right?1:0;i.x=side*i.aside;i.y=side?0:-i.up;i.small=side?.78:.7}   // in a table all of them stand on one side of their new values; in a sentence above
  }
  function show(i,k){
   if(!i.node.isConnected){let n=mine(i);if(!n)return;i.node=n;dress([i])}
   let up=ramp(k,.02,.62),s=mix(i.fit,i.small,up);i.was.style.transform='translate(-50%,-50%) translate('+i.x*up+'px,'+i.y*up+'px) scale('+s+')';i.was.style.setProperty('--fl-cut',ramp(k,.4,.95));i.was.style.setProperty('--fl-pill',ramp(k,.25,.7))
   let on=ramp(k,.3,.82);i.now.style.transform=on<1?'translateY('+(1-on)*.45+'em)':'';i.now.style.opacity=on<1?on:'';i.node.style.setProperty('--fl-lit',ramp(k,.1,.45))
  }
  dress(list)
  let shown=[],far=1,off=[[],[]],view=null
  for(let i of list){let r=i.r=rectOf(i.node),s=i.s=scroller(i.node),v=s?.getBoundingClientRect(),top=Math.max(0,v?.top??0),end=Math.min(innerHeight,v?.bottom??innerHeight);if(!seen(r))continue
   if(r.y<top||r.y>end){off[+(r.y>end)].push(i);view??={top,end,x:v?v.left+v.width/2:innerWidth/2};continue}
   shown.push(i);i.far=o?Math.hypot(r.x-o.x,r.y-o.y):0;far=Math.max(far,i.far)}
  spread=Math.min(spread,35*shown.length)
  if(!quiet()&&o&&(shown.length||view)&&shown.length<=16)svg=draw(air(),'svg',{class:'fl-threads fl-wave'})
  // A light from the fact to the place r
  function light(r,late){
   let mid=(o.x+r.x)/2,up=o.y>r.y,d='M'+o.x+' '+(up?o.top:o.bottom)+'C'+o.x+' '+mix(o.y,r.y,.55)+' '+mix(mid,r.x,.8)+' '+mix(o.y,r.y,.6)+' '+r.x+' '+(up?r.bottom+1:r.top-1),lights=['fl-tail','fl-tail2','fl-head'].map(c=>draw(svg,'path',{class:c,d,pathLength:1}))
   let run=motion(([k])=>{let on=ramp(k,0,.12)*(1-ramp(k,.82,1));lights.forEach((p,n)=>{let long=[.42,.22,.07][n];p.setAttribute('stroke-dasharray',long+' 3');p.setAttribute('stroke-dashoffset',long-k*(1+long*.15));p.style.opacity=on})},[0]);run.to([0]);done.push(run.to([1],{ms:late*1.5}).then(()=>{for(let p of lights)p.remove()}))
  }
  for(let i of list){
   if(!shown.includes(i)){show(i,1);continue}   // out of view nothing has to move
   let late=svg?120+i.far/far*spread:0;show(i,0);if(svg&&i.far>30)light(i.r,late)
   i.m=motion(([k])=>show(i,k),[0]);done.push(i.m.to([1],{ms:260,wait:late*.76}))
  }
  let s0=[...off[0],...off[1]][0]?.s,at0=s0?.scrollTop,moved=()=>{if(Math.abs(s0.scrollTop-at0)<24)return;s0.removeEventListener('scroll',moved);t.drop()};if(s0&&!quiet())s0.addEventListener('scroll',moved,{passive:true})
  if(!quiet())off.forEach((l,below)=>{
   if(!l.length)return;let n=make(air(),'button','fl-more',l.length+(shown.length?' more ':' ')+(l.length>1?'changes ':'change ')+(below?'below':'above'));n.type='button';n.tabIndex=-1;Object.assign(n.style,{left:view.x+'px',top:(below?view.end-44:view.top+12)+'px'})
   n.onclick=()=>{let i=l[below?0:l.length-1],s=i.s,r=rectOf(i.node),v=rectOf(s||document.body);(s||document.documentElement).scrollBy({top:r.y-v.y,behavior:'smooth'});t.drop()}
   let x={node:n,m:motion(([k])=>{n.style.opacity=k;n.style.transform='translate(-50%,'+(1-k)*(below?10:-10)+'px)'},[0])};more.push(x);x.m.to([0]);if(svg)light(rectOf(n),220);x.m.to([1],{ms:200,wait:svg?200:0})
  })
  t.done=Promise.all(done).then(()=>{if(over)return;if(svg)land_(svg);svg=null;timer=setTimeout(()=>{if(over)return;t.told=true;for(let i of list)i.node.classList.add('fl-told');t.drop()},more.length?hold*2:hold)});return t
 }
 // The same as words, for Quiet mode and for reading: a numbered list. rows: [[label, before, after]]
 function changes(box,rows){let l=make(box,'ol','fl-changes');for(let [label,a,b] of rows){let r=make(l,'li');make(r,'span','',label);make(r,'del','',a??'not given');make(r,'span','fl-to','→').setAttribute('aria-hidden','true');make(r,'ins','',b??'not given')}return l}

 // ---- versions that separate under the hand ----
 // versions(box, [{label, note, node}], {at, pick(i), move(i)}): oldest first. A hand on the timeline (or on the sheets) pulls them apart and leads through them; let go, the nearest one comes to rest, flat and sharp.
 // node may be a function: it is asked when the version is first seen. → {at, to(i), fill(i, node), close()}. In Quiet mode the chosen version and the newest stand side by side.
 function versions(box,sheets,{at=sheets.length-1,pick,move,name='Versions'}={}){
  let last=sheets.length-1,root=make(box,'div','fl-versions'),stack=make(root,'div','fl-stack'),bar=make(root,'div','fl-time'),rail=make(bar,'div','fl-rail'),range=make(bar,'input'),now=clamp(Math.round(at),0,last),lead=null,said=now
  Object.assign(range,{type:'range',min:0,max:last,step:1,value:now});range.setAttribute('aria-label',name)
  let marks=sheets.map((s,i)=>{let t=make(rail,'span','fl-tickmark');t.style.left=(last?i/last*100:50)+'%';make(t,'i');make(t,'b','',s.label);if(s.note)make(t,'small','',s.note);return t}),knob=make(rail,'span','fl-knob')
  let nodes=sheets.map((s,i)=>{let n=make(stack,'div','fl-sheet'),c=make(n,'div','fl-face');n.inert=true;n.style.visibility='hidden';make(n,'span','fl-veil');make(n,'span','fl-tag',s.label);return n})
  const have=i=>{let s=sheets[i];if(s.node){nodes[i].firstChild.append(given(s.node));s.node=null}}
  sheets=sheets.map(s=>({...s}))
  // Of many versions every second, third, … name is written, as many as have room, and always the name of the one that is shown
  let wides=null
  function names(again){let w=rail.clientWidth;if(!w)return;if(!wides||again===true)wides=marks.map(t=>Math.max(t.children[1].offsetWidth,t.children[2]?.offsetWidth||0));let one=last?w/last:w,far=(a,b)=>Math.abs(a-b)*one>=(wides[a]+wides[b])/2+12,every=Math.max(1,Math.ceil((Math.max(...wides)+12)/one))
   marks.forEach((t,i)=>t.toggleAttribute('data-bare',!(i===said||(i===last||i%every===0&&far(i,last))&&far(i,said))))
   rail.style.setProperty('--fl-dot',clamp(one-4,3,8)+'px')}
  function show(p,open,q=p){
   nodes.forEach((n,i)=>{
    let d=i-p,back=Math.max(0,-d),front=Math.max(0,d),o=front?1-ramp(front,.55,.85):1-ramp(back,3.2,4.4);if(o<.01){if(n.style.visibility!=='hidden'){n.style.visibility='hidden';n.inert=true}return}
    have(i);let z=-back*mix(26,150,open)+front*mix(40,120,open),x=back*mix(5,92,open)-front*760,y=-back*mix(7,40,open)+front*mix(12,30,open)
    n.style.zIndex=i;n.style.visibility='';n.style.opacity=o<1?o:'';n.style.transform=!open&&Math.abs(d)<.001?'none':'translate3d('+x+'px,'+y+'px,'+z+'px) rotateY('+(-16-front*26)*open+'deg) rotateX('+3*open+'deg)'
    n.style.setProperty('--fl-veil',clamp(back*mix(.16,.2,open),0,.6));n.style.setProperty('--fl-tag',open*(1-ramp(Math.abs(d),2.4,3.6)));let near=Math.round(p)===i;if(n.inert===near)n.inert=!near
   })
   knob.style.left=(last?q/last*100:50)+'%';let n=clamp(Math.round(p),0,last);if(lead&&n!==said){said=n;marks.forEach((t,i)=>t.toggleAttribute('data-on',i===n));names();move?.(n)}
  }
  // where in time, how far apart, where the knob is; and, when no hand leads, how far a step has come: on its way the sheets come apart and close again
  const apart=([,open,,way])=>way%1?clamp(open+.55*hump(way),0,1):clamp(open,0,1),m=motion(x=>{if(!quiet())show(x[0],apart(x),x[2])},[now,0,now,0])
  const go=(p,open,ms,step=0)=>{let x=m.value;if(x[3])m.shift([x[0],apart(x),x[2],0]);return m.to([p,open,p,step],{ms})}
  function side(){root.classList.toggle('fl-flat',quiet());if(quiet())nodes.forEach((n,i)=>{n.hidden=i!==now&&i!==last;n.removeAttribute('style');n.inert=false;if(!n.hidden)have(i)});else nodes.forEach(n=>n.hidden=false)}
  // A long way through many versions leads past the last few of them only: more could not be seen, and would flicker
  const near=()=>{let p=m.value[0];if(Math.abs(now-p)>5)m.shift([now+5*Math.sign(p-now),...m.value.slice(1)])}
  function rest(told=true){now=clamp(now,0,last);range.value=now;range.setAttribute('aria-valuetext',sheets[now].label+(sheets[now].note?', '+sheets[now].note:''));said=now;marks.forEach((t,i)=>t.toggleAttribute('data-on',i===now));names();side();if(quiet())knob.style.left=(last?now/last*100:50)+'%';if(told)pick?.(now)}
  function to(i){let was=now;now=clamp(Math.round(i),0,last);rest(now!==was);if(quiet())return Promise.resolve(true);near();return go(now,0,PACE.room,1)}
  range.onkeydown=()=>root.classList.remove('fl-hand');range.oninput=()=>{if(!lead)to(+range.value)}
  // The hand: on the timeline it goes where the hand is; on the sheets a pull to the left or right leads through time.
  const free=(p)=>p<0?p*.25:p>last?last+(p-last)*.25:p
  function down(e){if(e.button||quiet()&&e.currentTarget===stack||last<1||e.target.closest('button,a,input:not([type=range]),[contenteditable]'))return
   let r=rail.getBoundingClientRect(),on=e.currentTarget===bar;lead={id:e.pointerId,on,x:e.clientX,from:m.value[0],wide:on?r.width/last:Math.max(90,r.width/last*.6),r,moved:false,goal:0};root.classList.add('fl-hand');if(on){e.preventDefault();range.focus({preventScroll:true})}e.currentTarget.setPointerCapture(e.pointerId);if(on)lead1(e)}
  function lead1(e){let p=lead.on?(e.clientX-lead.r.left)/lead.wide:lead.from-(e.clientX-lead.x)/lead.wide;if(!lead.on&&!lead.moved&&Math.abs(e.clientX-lead.x)<4)return
   lead.moved=true;root.classList.add('fl-held');p=clamp(free(p),-.2,last+.2);lead.at=p;if(quiet()){now=clamp(Math.round(p),0,last);rest(false);return}go(p,1,p===m.goal[0]?PACE.spatial:lead.near?70:220);lead.near=Math.abs(m.value[0]-p)<.4&&m.value[1]>.6}
  function up(e){if(!lead||e.pointerId!==lead.id)return;let l=lead;lead=null;root.classList.remove('fl-held');if(!l.moved)return;now=clamp(Math.round(l.at),0,last);rest();go(now,0,PACE.room)}
  for(let n of [bar,stack]){n.addEventListener('pointerdown',down);n.addEventListener('pointermove',e=>lead?.id===e.pointerId&&lead1(e));n.addEventListener('pointerup',up);n.addEventListener('pointercancel',up)}
  rest(false);if(!quiet())show(now,0);let wide=new ResizeObserver(()=>names(true));wide.observe(rail)
  return{get at(){return now},to,root,fill(i,node){sheets[i].node=null;nodes[i].firstChild.replaceChildren(node)},close(){wide.disconnect();m.stop();root.remove()}}
 }

 // ---- a page that becomes the 3D workspace, and back ----
 // grow(box, {from, paper}): box fills the window and is already shown. It opens out of `from`; `paper`, a page of the project, rises, turns and lies down where the scene will be.
 // → {done, ready(): what is shown under the header is there now, and the paper goes over into it; call it right after drawing, back({from}): the way back from wherever it is now}. from may be a function: the way back ends where the page is then.
 let grown=null,rim=null
 // The window opens from the place a: its edges go out to those of the window. What is in it hangs from its upper edge and comes along, so it is never an empty box.
 function unfold(box,a,k,back=false){
  let L=mix(a.left,0,k),T=mix(a.top,0,k),w=mix(a.width,innerWidth,k),h=mix(a.height,innerHeight,k),s=mix(.9,1,k),on=back?1:ramp(k,.1,.55),round=mix(13,17*(1-k),ramp(k,.6,1)),kids=[...box.children].filter(c=>!c.classList.contains('fl-ghost')),tops=kids.map(c=>c.offsetTop)
  kids.forEach((c,i)=>{c.style.opacity=on<1?on:'';c.style.transform=k<1?'translate('+(L+w/2-innerWidth/2)+'px,'+(T+tops[i]*(s-1))+'px) scale('+s+')':''})
  if(k<1&&!quiet()){rim??=make(null,'div','fl-rim');if(!rim.isConnected)air().prepend(rim);Object.assign(rim.style,{left:L+'px',top:T+'px',width:w+'px',height:h+'px',borderRadius:round+'px',opacity:ramp(k,0,.12)*(1-ramp(k,.75,1))})}
  box.style.clipPath=k>=1?'':'inset('+T+'px '+(innerWidth-L-w)+'px '+(innerHeight-T-h)+'px '+L+'px round '+round+'px)'
 }
 const folded=box=>{if(rim){land_(rim);rim=null}box.style.opacity='';for(let c of box.children)c.style.opacity=c.style.transform='';box.style.clipPath='';box.classList.remove('fl-room')}
 function grow(box,{from:start,paper=null,rest={}}={}){
  tide?.drop();let fresh=grown?.box!==box||!grown.alive,on=!fresh&&grown.way();if(!fresh)grown.end()   // opened again while it closes: it turns round where it is, with the speed it has
  let src=given(paper),view=null,copy=null,shade=null,quick=false,late=0,hid=null,under=null,back=false,g
  let off=0;const seat=()=>{let r=rectOf(start);if(!seen(r))r=rectOf({left:innerWidth/2-150,top:innerHeight-120,width:300,height:60});let s=src?.isConnected&&scroller(src);if(s){let v=s.getBoundingClientRect(),t=Math.max(r.top,v.top),b=Math.min(r.bottom,v.bottom);if(b-t>20)view={...rectOf({left:r.left,top:t,width:r.width,height:b-t})};else view=r}else view=r;off=0;if(s&&r.height>innerHeight&&view!==r){off=view.top-r.top;return view}return r}   // of a page longer than the window only the part in view is lifted
  // The room that the page lies in may have been closed just now, because this window takes its place: then it stays as it is and goes when it is covered; turned round before that, the page comes back to it first, and then it closes
  let door=src&&[...rooms].find(r=>!r.open&&r.box!==box&&r.box.contains(src));if(door&&door.m.value[0]>.9&&!quiet()){under=door;door.m.stop();door.m.shift([1]);folded(door.box)}
  let home=seat(),W=innerWidth,H=innerHeight
  function dressed(){src=given(paper);if(!src||quiet())return;copy=make(air(),'div','fl-lift');shade=make(copy,'div','fl-under');let p=make(copy,'div','fl-lifted'),c=still(src);c.style.top=-off+'px';if(home===view)p.style.overflow='hidden';p.append(c);lift(src)}
  const lift=n=>{if(hid)hid.style.visibility='';hid=n;if(n)n.style.visibility='hidden'}   // there is one page: while it is in the air its place is empty
  dressed()
  function show([k,o]){
   let a=view;if(k<1)unfold(box,a,k,back);else if(box.style.clipPath)clean();if(back)box.style.opacity=k<.8?ramp(k,.04,.8):'';else if(!copy)box.style.opacity=k<.12?ramp(k,0,.12):''   // on the way back the window goes over into what lies behind it, and is never an empty sheet
   if(!copy)return;let fit=Math.min(1,H*(rest.tall||.34)/home.height,W*(rest.wide||.27)/home.width),s=mix(1,fit,ramp(k,.08,1))*(1+.045*hump(k*1.25)),up=hump(k)*Math.min(70,H*.07),x=mix(home.x,W*(rest.x||.495),k),y=mix(home.y,H*(rest.y||.68),k)-up,lie=ramp(k,.12,1)
   let turn='perspective(1500px) rotateX('+(rest.tilt||46)*lie+'deg) rotateZ('+(rest.turn??-11)*lie+'deg) scale('+s+')',[bg,lifted]=copy.children,crop=1-ramp(k,.02,.3)
   copy.style.cssText='width:'+home.width+'px;height:'+home.height+'px;opacity:'+(quick?ramp(o,0,.3):o)+';transform:translate('+(x-home.width/2)+'px,'+(y-home.height/2)+'px)';lifted.style.transform=turn
   lifted.style.clipPath=crop>.001?'inset('+(a.top-home.top)*crop+'px -2px '+(home.bottom-a.bottom)*crop+'px -2px)':'';bg.style.transform='translate('+(3+up*.1)+'px,'+(5*lie+up*.9)+'px) '+turn;bg.style.opacity=ramp(k,.02,.35)*(.46-up/320)
  }
  const bury=()=>{let r=under;under=null;if(r&&!r.open)r.m.to([0],{ms:0})}
  let m=motion(show,[0,1]);box.classList.add('fl-room')
  const end=()=>{lift(null);if(copy){land_(copy);copy=null}},clean=()=>folded(box)
  g={box,alive:true,shown:false,way:()=>({k:m.value[0],v:m.speed[0]}),end(){clearTimeout(late);bury();g.come?.finish();m.stop();end();clean();g.alive=false},
   get moving(){return m.moving},
   ready(){
    clearTimeout(late);if(!g.alive||m.goal[0]!==1)return Promise.resolve(false)
    let first=!g.shown;g.shown=true;if(!quiet()&&first){let news=[...box.children].filter(c=>c.localName!=='header'&&!c.classList.contains('fl-ground'));for(let c of news)c.style.opacity=0;g.come=motion(([o],moving)=>{for(let c of news)c.style.opacity=moving?o:''},[0]);g.done.then(()=>g.come.to([1],{ms:260}))}
    return g.done.then(()=>{if(!copy||m.goal[0]!==1)return true;return m.to([1,0],{ms:320}).then(ok=>{if(ok)end();return ok})})},
   back({from:to=start,paper:again=paper}={}){
    if(!g.alive)return Promise.resolve(false);back=true;clearTimeout(late);g.come?.finish();start=to;paper=again;W=innerWidth;H=innerHeight;src=given(paper);home=seat();if(!copy)dressed();else lift(src);if(!m.moving&&!copy?.style.cssText.includes('opacity: 1'))m.shift([m.value[0],copy?Math.min(m.value[1],.0):1])
    quick=m.value[1]===0||m.value[1]===1;show(m.value);return m.to([0,1],{ms:PACE.spatial-60,by:PACE.spatial-60}).then(ok=>{if(ok){g.alive=false;end();let r=under;under=null;if(r&&!r.open){r.box.classList.add('fl-room');r.m.to([0],{ms:PACE.spatial-40})}}return ok})   // the host hides the box now and calls tidy()
   },tidy(){clearTimeout(late);bury();end();clean();if(grown===g)grown=null}}
  grown=g;if(on)m.shift([on.k,1],[on.v,0]);show([...m.value]);g.done=m.to([1,1],{ms:PACE.room}).then(ok=>{if(ok)bury();if(ok&&g.alive){clean();if(copy)late=setTimeout(()=>g.ready(),8000)}return ok});return g
 }

 // ---- panels, whole rooms and dialogs ----
 // panel(node, open, {side, now}): a panel that is part of the page. It is hidden for the page at once, and only its picture leaves; it moves only in answer to a person, never while the page is being put together. room(box, open, {from, then}): a section over the whole window; it opens out of `from`, and `then` hides it when it has closed.
 const doors=new WeakMap,rooms=new Set
 function panel(n,open,{side='right',then,now=!touched}={}){
  let r=doors.get(n),x=side==='left'?-1:1;if(!r)doors.set(n,r={m:motion(([k],moving)=>{n.style.transform=k<1?'translateX('+(1-k)*x*(n.offsetWidth+16)+'px)':'';if(!moving){n.classList.remove('fl-out');n.style.transform=n.style.left=n.style.top=n.style.width=n.style.height=n.style.display='';if(!r.open){n.hidden=true;n.inert=false;r.then?.()}}},[n.hidden?0:1]),open:!n.hidden})
  if(!r.m.moving&&r.open===n.hidden){r.open=!n.hidden;r.m.shift([r.open?1:0])}   // somebody else opened or closed it
  if(r.open===open)return Promise.resolve(true);r.open=open;r.then=then;if(open)r.from=n.contains(document.activeElement)?null:document.activeElement;else if(n.contains(document.activeElement)&&r.from?.isConnected)r.from.focus({preventScroll:true})   // the keys go on where they were
  if(open){let was=n.hidden&&!n.classList.contains('fl-out');n.classList.remove('fl-out');n.style.left=n.style.top=n.style.width=n.style.height=n.style.display='';n.hidden=false;n.inert=false;if(was)n.style.transform='translateX('+x*(n.offsetWidth+16)+'px)'}
  else{n.style.transform='';let b=n.getBoundingClientRect(),k=r.m.value[0],as=getComputedStyle(n).display;Object.assign(n.style,{left:b.left+'px',top:b.top+'px',width:b.width+'px',height:b.height+'px',transform:'translateX('+(1-k)*x*(b.width+16)+'px)'});n.classList.add('fl-out');n.inert=true;n.hidden=true;if(as!=='none')n.style.setProperty('display',as,'important')}
  return r.m.to([open?1:0],{ms:now?0:open?PACE.spatial:PACE.spatial-60})
 }
 function room(box,open,{from:start,then,now=false}={}){
  let r=doors.get(box);if(!r){doors.set(box,r={box,m:motion(([k],moving)=>{r.lay(k);if(!moving)rested()},[0])});r.lay=(k=r.m.value[0])=>{if(!r.at||!box.classList.contains('fl-room'))return;unfold(box,r.at,k);box.style.opacity=k<.12?ramp(k,0,.12):''}
   const rested=()=>{folded(box);if(!r.open){if(!tide?.list.length||!tide.here())tide?.clear();rooms.delete(r);let f=r.then;r.then=null;f?.()}}}
  let at=rectOf(start);if(seen(at))r.at=at;r.at??=rectOf({left:innerWidth*.2,top:innerHeight*.75,width:innerWidth*.6,height:60})
  if(!open)tide?.drop();r.open=open;r.then=open?null:then;box.inert=!open;if(open)rooms.delete(r);else rooms.add(r);if(!r.m.moving)r.m.shift([open?0:1]);if(!quiet()&&!now){box.classList.add('fl-room');r.lay()}
  return r.m.to([open?1:0],now?{ms:0}:open?{ms:PACE.spatial+20}:{ms:PACE.spatial-50,by:PACE.spatial-50})
 }
 // A dialog opens out of what was pressed. Coming and going are in flow.css, so that every dialog has them; this only says where it comes from.
 let press=null,touched=false;document.addEventListener('keydown',()=>{touched=true},{capture:true,passive:true});document.addEventListener('pointerdown',e=>{touched=true;press={x:e.clientX,y:e.clientY,at:Date.now()}},{capture:true,passive:true})
 function dialog(d){let r=press&&Date.now()-press.at<1500?press:document.activeElement!==document.body?rectOf(document.activeElement):null;d.style.setProperty('--fl-x',r?clamp((r.x-innerWidth/2)*.05,-22,22)+'px':'0px');d.style.setProperty('--fl-y',r?clamp((r.y-innerHeight/2)*.05,-16,16)+'px':'10px')}

 return{quiet,from,page,state:say,fly,keep,ink,thread,wave,changes,versions,grow,panel,room,dialog,settle,get moving(){return live.size}}
})()
