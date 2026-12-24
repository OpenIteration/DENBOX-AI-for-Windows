// While a picture or video is really being made, the answer shows a moving halftone card: a field of fine dots
// lit by slow bands of light with a faint iridescent tint, feathered into the background. It is shown only after
// the app says rendering has started, carries no percentage (none is known), and disappears with the answer.
// The card keeps the shape of the picture being made (896 × 608) and scales with the chat column.
let makingFor=null,makingKind='',makingText=''
const MAKING_RATIO=896/608
function makingCard(anchor,kind,text){
 anchor.parentElement.querySelector('.making')?.remove()
 let box=el(anchor.parentElement,'figure','','making');anchor.after(box);box.setAttribute('role','img');box.setAttribute('aria-label',(kind==='video'?'A video':'A picture')+' is being made')
 if(anchor.textContent==='Working…')anchor.textContent=''
 let cap=el(box,'figcaption','','makingcap'),dots=el(cap,'span','','makingdots');dots.setAttribute('aria-hidden','true');for(let i=0;i<3;i++)el(dots,'i')
 el(cap,'span',text,'makingtext')
 let frame=el(box,'div','','makingframe'),cv=el(frame,'canvas');cv.setAttribute('aria-hidden','true')
 halftone(cv,frame)
 return box
}
function halftone(cv,frame){
 let ctx=cv.getContext('2d'),w=0,h=0,ratio=1,grid=[],start=performance.now(),seen=true,tick=0
 const fit=()=>{let r=frame.getBoundingClientRect();ratio=Math.min(devicePixelRatio||1,2);let nw=Math.round(r.width),nh=Math.round(r.height);if(!nw||!nh||nw===w&&nh===h)return;w=nw;h=nh;cv.width=w*ratio;cv.height=h*ratio;
  // a hexagonal dot grid; the spacing grows a little with the card so large windows do not draw needlessly many dots
  let gap=Math.max(5,Math.min(8,w/90)),row=gap*Math.sqrt(3)/2;grid=[];for(let j=0,y=row/2;y<h;j++,y+=row)for(let x=(j%2?gap/2:0)+gap/2;x<w;x+=gap)grid.push(x,y);grid.gap=gap;paint(performance.now())}
 const light=()=>{let c=getComputedStyle(document.body).backgroundColor.match(/[\d.]+/g)?.map(Number)||[0,0,0];return (.2126*c[0]+.7152*c[1]+.0722*c[2])>140}
 function paint(now){
  if(!w)return
  let t=calm()?4:(now-start)/1000,pale=light(),gap=grid.gap,rmax=gap*.36,smooth=x=>x<=0?0:x>=1?1:x*x*(3-2*x)
  ctx.setTransform(ratio,0,0,ratio,0,0);ctx.clearRect(0,0,w,h)
  // three soft bands of light that turn and drift at different speeds, like a sheen moving over silk
  let bands=[[.55+.35*Math.sin(t*.21),Math.sin(t*.37)*.9,.34],[2.2+.4*Math.sin(t*.17+1),Math.sin(t*.29+2)*.8,.28],[1.2+.6*Math.sin(t*.13+4),Math.sin(t*.23+5)*1.1,.42]]
  .map(([a,c,s])=>[Math.cos(a),Math.sin(a),c,s])
  let feather=Math.min(w,h)*.09,rad=Math.min(w,h)*.08
  for(let k=0;k<grid.length;k+=2){
   let x=grid[k],y=grid[k+1],u=x/w*2-1,v=y/h*2-1,b=.16
   for(let [cx,cy,c,s] of bands){let d=u*cx+v*cy+.12*Math.sin(3*(u*cy-v*cx)+t*.6)-c;b+=.75*Math.exp(-(d*d)/(s*s))}
   // feathered rounded edge
   let qx=Math.abs(x-w/2)-(w/2-rad),qy=Math.abs(y-h/2)-(h/2-rad),edge=rad-Math.hypot(Math.max(qx,0),Math.max(qy,0))-Math.min(Math.max(qx,qy),0)
   b*=smooth(edge/feather);if(b<.03)continue;b=Math.min(b,1)
   let p=(u-v)*2.4+t*.5+b*2.2,tint=[Math.sin(p),Math.sin(p+2.1),Math.sin(p+4.2)].map(q=>.9+.1*q)
   let level=pale?[78,80,96]:[196,198,210],alpha=pale?.16+.5*b:.1+.75*b
   ctx.fillStyle=`rgba(${tint.map((q,i)=>Math.round(level[i]*q)).join(',')},${alpha.toFixed(3)})`
   ctx.beginPath();ctx.arc(x,y,rmax*(.55+.45*b),0,6.2832);ctx.fill()
  }
 }
 // about 30 frames a second while it can be seen; nothing at all when scrolled away, hidden or under Reduce Motion
 function loop(){tick=0;if(!cv.isConnected){io.disconnect();ro.disconnect();document.removeEventListener('visibilitychange',go);return}if(!seen||document.hidden||calm())return;fit();paint(performance.now());tick=setTimeout(loop,33)}
 function go(){if(!tick&&seen&&!document.hidden&&!calm())tick=setTimeout(loop,0)}
 const ro=new ResizeObserver(()=>{fit();go()}),io=new IntersectionObserver(e=>{seen=e[0].isIntersecting;go()})
 ro.observe(frame);io.observe(frame);document.addEventListener('visibilitychange',go)
 fit();go()
}
function makingShow(kind,text){
 if(!stream||!busy)return
 makingFor=stream.closest('section')?.id||null;makingKind=kind;makingText=text
 makingCard(stream,kind,text)
 if(followLatest)requestAnimationFrame(chatEnd)
}
function makingStatus(text){let t=document.querySelector('.making .makingtext');if(t&&text)t.textContent=makingText=text}
function makingRedraw(){if(stream&&busy&&makingFor&&stream.closest('section')?.id===makingFor)makingCard(stream,makingKind,makingText);else makingFor=null}
