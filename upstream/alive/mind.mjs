// What he does and why: springs, attention, moods, gestures, small secrets and when he says something. No page, no network, no storage.
// It is told only that something happened (a pointer moved, a key was pressed, never which one) and answers with a pose. Time comes from outside, so a test can run an hour in a second.
import { about, moment, mul, part, place, qmul, through } from './model.mjs';
const clamp=(v,a,b)=>Math.min(b,Math.max(a,v)),smooth=t=>{t=clamp(t,0,1);return t*t*(3-2*t)}
// Every channel is a spring: [rest, swings a second, damping]. Below 1 it runs over its goal and comes back. The eye is quick, the brow follows, the body is heavy, the fins are loose.
const CHANNELS={
 x:[0,1.9,.62],y:[0,2.1,.5],yaw:[-12,1.55,.62],pitch:[0,1.8,.58],roll:[0,1.7,.5],squash:[1,4.2,.38],
 ex:[0,9,.78],ey:[0,9,.78],ew:[1.3,6,.55],eh:[1.1,6,.55],top:[.04,6.5,.85],low:[0,6,.8],curve:[.05,6,.85],
 lift:[.75,4.6,.55],tilt:[0,4.2,.5],hoodL:[0,4.5,.42],hoodR:[0,4.1,.42],finA:[0,2.7,.26],finB:[0,3.1,.3],finC:[0,2.3,.24],
 armL:[0,2.4,.4],armR:[0,2.4,.4],tapL:[0,8,.45],tapR:[0,8,.45],swingX:[0,1.1,.16],swingZ:[0,1.2,.16],light:[1,7,.9]}
const LIMIT={x:[-3.4,3.4],y:[-1.5,4.6],yaw:[-78,78],pitch:[-24,24],roll:[-26,26],squash:[.72,1.24],ex:[-1.02,1.62],ey:[-.5,.42],ew:[.6,1.6],eh:[.08,1.22],top:[0,1],low:[0,1],curve:[-.12,.08],lift:[0,1],tilt:[-12,12],hoodL:[-1,6],hoodR:[-1,6],finA:[-8,20],finB:[-3,3],finC:[-10,24],armL:[-30,30],armR:[-30,30],tapL:[-16,16],tapR:[-16,16],swingX:[-22,22],swingZ:[-22,22],light:[0,1.15]}
const LOOK=[1.3,.42],TURN=34          // how far the eye goes for a full look to the side and up, and the turn of the body for it, in degrees

/* ---- What he can do. Each act is a short score: [second, what changes]. A number is a new goal of that channel, null gives it back.
   'at': where he looks: 'you', 'pointer', 'corner', 'text', 'bar' or [x,y] from -1 to 1. 'kick' pushes a spring once. 'clip' plays a gesture made in Blender. v.s is the side (1 or -1), v.k the size, v.q the speed, v.p a number by chance. */
const blink=(t,n=1,slow=0)=>Array.from({length:n},(_,i)=>[t+i*(slow?.62:.21),{blink:slow?'slow':'quick'}])
const HAPPY={curve:-.10,low:.3,top:.05,lift:.95,eh:1.0},WIDE={eh:1.2,ew:1.46,top:0,low:0,lift:1,hoodL:5,hoodR:5},FLAT={top:.46,low:.05,lift:.18,ew:1.32},DOWN={finA:14,finC:18},UP={finA:-6,finC:-8}
export const ACTS={
 hello:v=>[[0,{at:'you',...WIDE,kick:{y:7}}],[.22,{clip:'wave',mirror:0}],[.4,{...HAPPY,hoodL:null,hoodR:null}],...blink(1.0),[1.75,{low:.12,ew:null}],...blink(1.95),[2.1,{}]],
 // A side look that says everything: the lids come down first, the head goes away, and the eye stays where it was.
 offended:v=>{const s=v.s;return[
  [0,{at:'you',top:.30,lift:.5,...DOWN,blink:'quick',eh:1}],
  [.40,{at:'corner',...FLAT,top:.42,tilt:s*6}],[.72,{yaw:s*26,roll:s*3}],                    // the lids first; the head goes later, the eye does not
  [1.6,{lift:.42,tilt:-s*7,top:.46}],                                                         // one side of the brow up. well?
  [2.15,{clip:'huff'}],[2.5,{top:1,low:.12,curve:.0,yaw:s*50,pitch:-8,lift:.3,tilt:s*4,kick:{squash:-1.3,y:-3},signs:['puff',1,s]}],
  [3.5,{top:.52,at:'corner',yaw:s*44,pitch:-3}],                                             // still there? only the eye comes back
  [4.15,{at:[s*.9,.1],top:.62}],[4.32,{top:.9}],[4.85,{at:'corner',top:.40,lift:.62,tilt:-s*6}], // caught, away, and once more
  [5.7,{yaw:s*14,top:.30,tilt:s*3,...DOWN}],...blink(5.9),[6.3,{at:'you'}],[6.7,{}]]},
 offendedQuick:v=>{const s=v.s;return[
  [0,{at:'corner',...FLAT,top:.42,tilt:s*6,yaw:s*26,...DOWN}],[.55,{lift:.42,tilt:-s*7}],
  [.95,{clip:'huff'}],[1.15,{top:1,low:.12,curve:.0,yaw:s*50,pitch:-8,lift:.3,tilt:s*4,kick:{squash:-1.3,y:-3},signs:['puff',1,s]}],
  [1.75,{top:.52,at:'corner',yaw:s*44,pitch:-3}],[2.1,{at:[s*.9,.1],top:.62}],[2.6,{at:'corner',top:.40,lift:.62,tilt:-s*6}],[3.2,{yaw:s*14,top:.30}],[3.7,{}]]},
 side:v=>{const s=v.s;return[[0,{at:'pointer',top:.2}],[.18,{...FLAT,top:.44+.06*v.p,tilt:s*(6+3*v.p),yaw:-s*(4+5*v.p)}],[1.1+.5*v.p,{lift:.55,tilt:-s*6}],[1.75+.5*v.p,{lift:.2,tilt:s*5,blink:'slow'}],[2.9+.6*v.p,{}]]},
 // Shy: looks, is caught, does not know where to look, looks again.
 crush:v=>{const s=v.s;return[                                                                // caught by a look for a whole second, away for long, back only for a moment
  [0,{at:'pointer',eh:1.2,ew:1.48,top:.02,lift:1,...UP}],
  [1.0,{at:[s*.75,-.8],yaw:s*24,pitch:9,roll:s*7,top:.36,low:.14,lift:.9,...DOWN,clip:'shy'}],
  [2.3,{at:'pointer',top:.24,low:.18}],
  [2.65,{at:[s*.7,-.9],top:.46,kick:{finA:90,finC:-90}}],[2.83,{kick:{finA:-90,finC:90}}],[3.0,{kick:{finA:70,finC:-70}}],
  [3.7,{at:'pointer',yaw:s*10,top:.16,low:.26,eh:1.12,ew:1.36}],...blink(4.0,2,1),
  [5.25,{low:.4,lift:1,signs:['heart',1,-s],kick:{squash:.9}}],[5.35,{roll:-s*5}],[5.55,{roll:s*5}],[5.75,{roll:-s*3}],[6.0,{at:[s*.4,-.5]}],[6.5,{}]]},
 squint:v=>[[0,{at:'pointer',top:.36,low:.26,lift:.15,tilt:v.s*4,pitch:8,y:-.15}],[.7,{roll:v.s*7,top:.42}],[1.4,{lift:.5,tilt:-v.s*8}],...blink(1.9),[2.2,{}]],
 surprised:v=>[[0,{at:'pointer',...WIDE,...UP,kick:{y:9*v.k,squash:1.6}}],[.5,{blink:'quick',hoodL:3,hoodR:3}],[.75,{blink:'quick'}],[1.2,{}]],
 roll:v=>{const s=v.s;return[[0,{top:.3,at:[s*.5,0],lift:.5}],[.16,{at:[s*.75,.6],top:.16}],[.32,{at:[s*.1,1]}],[.48,{at:[-s*.7,.6]}],[.64,{at:[-s*.85,-.2],top:.4,tilt:s*7,lift:.3}],[.85,{kick:{y:-4,squash:-.9},pitch:7,...DOWN}],[1.5,{blink:'slow'}],[2,{}]]},
 proud:v=>[[0,{at:'you',clip:'proud',...HAPPY,top:.3,lift:1}],[.5,{top:.55,low:.3}],[1.5,{blink:'slow',low:.34}],[2.1,{signs:['star',2,v.s]}],[2.4,{}]],
 // ---- the mouse
 press:v=>[[0,{squash:.80,at:'you',top:.0,low:.0,eh:1.14,ew:1.5,lift:1,finA:12,finC:14,armL:10,armR:10}],[1.2,{}]],
 boop:v=>[[0,{at:'you',...HAPPY,kick:{y:9*v.k,squash:2.6,roll:v.s*70*v.k}}],[.32,{low:.4}],...blink(.5),[.95,{}]],
 giggle:v=>[[0,{at:'you',clip:'giggle',top:.1,low:.5,lift:1,kick:{y:4}}],[.55,{signs:['star',1,v.s]}],[1.15,{low:.25}],[1.4,{}]],
 blinky:v=>[[0,{at:'you',...WIDE,kick:{squash:2.2,y:5*v.k}}],...blink(.22,3),[.95,{...HAPPY,roll:v.s*6,hoodL:0,hoodR:0}],[1.6,{}]],
 pop:v=>[[0,{kick:{hoodL:150,hoodR:120,y:6*v.k,squash:2},at:'you',eh:1.2,ew:1.5}],[.3,{at:[0,1],lift:1}],[.75,{at:'you',tilt:v.s*8,low:.2}],...blink(1.0),[1.35,{}]],
 nudge:v=>[[0,{at:'pointer',kick:{x:-v.s*16*v.k,roll:-v.s*130*v.k,squash:1.2},low:.22}],[.45,{at:'you',tilt:v.s*7,lift:.95}],...blink(.6),[1.1,{}]],
 window:v=>[[0,{top:1,low:.3,kick:{y:-3,pitch:-140},...DOWN}],[.35,{top:.7}],...[0,1,2,3].map(i=>[.5+i*.1,{roll:(i%2?1:-1)*7}]),[.95,{roll:0,top:.1,at:'you',tilt:v.s*7,lift:.5}],...blink(1.1,2),[1.8,{}]],
 jump:v=>[[0,{squash:.76,top:.2,finA:12,finC:14}],[.13,{squash:1.06,air:[2.4*v.k,.62],at:[0,.8],...HAPPY,low:.42,clip:'throw',clipSize:.35}],[.16,{spin:v.s*360,...UP}],[.78,{squash:null}],[.92,{at:'you',signs:['star',2,v.s]}],[1.5,{}]],
 flip:v=>[[0,{squash:.76,top:.2,finA:14,finC:20}],[.13,{air:[3.1,.70],squash:1.06,flip:-v.s*360,top:.0,low:.3,finA:18,finC:22}],[.84,{squash:null,finA:null,finC:null}],[1.0,{at:'you',...HAPPY,low:.42,signs:['star',3,v.s]}],[1.7,{}]],
 dizzy:v=>[[0,{whirl:1,top:.12,low:.06,tilt:8*v.s,eh:.95,...DOWN,signs:['orbit',4,v.s]}],[.1,{roll:9*v.s}],[.5,{roll:-10*v.s,pitch:5}],[.95,{roll:8*v.s,pitch:-4}],[1.4,{roll:-7*v.s,pitch:3}],[1.9,{roll:5*v.s}],[2.35,{roll:-3*v.s,whirl:0,top:.5}],[2.6,{top:1}],[2.72,{kick:{roll:120,finA:80,finC:-80}}],[2.84,{kick:{roll:-160,finA:-80,finC:80}}],[2.96,{kick:{roll:100}}],[3.05,{at:'you',...WIDE}],...blink(3.3,2),[3.9,{}]],
 duck:v=>[[0,{squash:.80,y:-1.0,top:.5,low:.2,lift:.1,finA:18,finC:22,roll:v.s*9}],[.5,{at:[v.s,.2],top:.5,squash:.86}],[.95,{at:[-v.s*.6,.3],top:.3}],[1.35,{squash:null,y:0,at:'you',lift:1,tilt:v.s*6}],...blink(1.45),[1.9,{}]],
 blown:v=>[[0,{kick:{x:v.s*20,roll:v.s*230,finA:v.s*220,finC:v.s*240,finB:v.s*30},...WIDE,at:[v.s*.9,0]}],[.55,{at:[v.s,.1]}],[.95,{at:'you',tilt:-v.s*7,hoodL:0,hoodR:0}],...blink(1.05,2),[1.6,{}]],
 purr:v=>[[0,{at:'pointer',top:.42,low:.40,lift:.95,ew:1.42,...UP}],[.5,{signs:['heart',1,v.s]}],[1.6,{}]],
 forgive:v=>[[0,{at:'pointer',top:.44,lift:.4,...DOWN}],[.5,{lift:.75,top:.3}],[.95,{at:'you',top:.1,low:.38,lift:1,...UP,signs:['heart',2,v.s],kick:{squash:1.4,y:4}}],...blink(1.4,1,1),[2.4,{}]],
 after:v=>[[0,{at:[v.s,0],eh:1.18,yaw:v.s*36,x:v.s*.7,roll:v.s*6,lift:1,...UP}],[.9,{pitch:4,at:[v.s,-.1]}],...blink(1.3),[1.9,{top:.24,...DOWN,lift:.7}],[2.6,{at:'you',tilt:v.s*4}],[3.2,{}]],
 glad:v=>[[0,{at:'pointer',...HAPPY,low:.36,...UP,kick:{y:8,squash:2}}],[.35,{kick:{roll:90*v.s}}],[.55,{kick:{roll:-100*v.s,y:3}}],...blink(.8),[1.2,{}]],
 peekaboo:v=>[[0,{top:1,low:.4,clip:'shy',lift:.2,pitch:7,at:'you',...DOWN}],[.85,{top:.72}],[1.25,{top:1}],[1.7,{...WIDE,pitch:-5,...UP,kick:{y:13,squash:3},unclip:1,signs:['star',3,v.s]}],[2.1,{low:.42,hoodL:null,hoodR:null}],[2.8,{}]],
 // ---- the keys
 hop:v=>[[0,{squash:.76,lift:.6}],[.11,{squash:1.07,air:[1.9*v.k,.48],kick:{roll:v.s*30},...UP,low:.28,at:[0,.6],lift:1}],[.40,{squash:1.05}],[.61,{squash:null,finA:9,finC:11,at:'you',low:.34}],[.85,{finA:null,finC:null}],[1.15,{}]],
 // The hop that goes wrong. He looks whether somebody saw it, and then he has never hopped in his life.
 missed:v=>[[0,{squash:.76,lift:.4,top:.1}],[.14,{kick:{y:6,roll:v.s*330,x:v.s*13},...WIDE}],[.42,{roll:v.s*21,y:-.9,finA:18,finC:22,squash:.9}],[1.0,{at:[-v.s*.9,0],top:.22,roll:v.s*17,hoodL:0,hoodR:0}],[1.45,{at:[v.s*.9,0]}],[1.95,{at:'you',top:.1}],[2.4,{roll:0,y:0,squash:1,at:[v.s*.7,.8],lift:1,top:.3,...UP}],[2.75,{signs:['note',1,v.s],kick:{roll:40*v.s}}],[3.15,{signs:['note',1,-v.s],kick:{roll:-50*v.s}}],[3.7,{at:'you',top:.4,low:.2}],[4.2,{}]],
 puffed:v=>[[0,{y:-.7,top:.5,...DOWN,pitch:8,signs:['drop',1,v.s],lift:.6}],...[0,1,2,3].map(i=>[.25+i*.36,{kick:{squash:i%2?-1:1.3}}]),[1.7,{y:0,at:'you',top:.2}],[2.1,{}]],
 dance:v=>[[0,{at:'you',clip:'dance',...HAPPY,low:.42,top:.12}],...[0,1,2,3].map(i=>[.4+i*.467,{at:[(i%2?-1:1)*(v.m?-1:1)*.6,.1],signs:['note',1,i%2?-1:1]}]),[2.25,{at:'you',low:.3,lift:1,signs:['star',3,1]}],[2.75,{}]],
 throw:v=>[[0,{clip:'throw',at:[v.m?-.5:.5,-.4],top:.2,lift:.4}],[.28,{at:[v.m?-.75:.75,1],...WIDE,kick:{y:6}}],[.75,{at:[v.m?-.6:.6,1],hoodL:null,hoodR:null}],[1.05,{at:'you',...HAPPY}],...blink(1.15),[1.5,{}]],
 lean:v=>[[0,{pitch:11,y:-.2,roll:v.s*8,at:'text',eh:1.18,ew:1.46,lift:1,finC:-8,finA:8}],[1.2,{blink:'quick'}],[2.2,{roll:-v.s*5,tilt:v.s*7}],...blink(2.7),[3.6,{}]],
 doubt:v=>[[0,{at:'text',lift:1,tilt:v.s*11,top:.16,eh:1.1}],[.8,{at:'you'}],[1.3,{blink:'quick'}],[1.9,{}]],
 // ---- when nothing happens
 curious:v=>[[0,{at:'you',clip:'tilt',mirror:v.m,eh:1.18,ew:1.44,lift:1}],...blink(.75),[1.4,{low:.14}],[1.7,{}]],
 glance:v=>[[0,{at:[v.s*(.45+.4*v.p),.5*v.p-.1]}],[.5+.5*v.p,{at:[v.s*(.6+.3*v.p),-.2*v.p]}],[1.1+.4*v.p,{at:'you'}],...blink(1.15+.4*v.p),[1.6+.4*v.p,{}]],
 shift:v=>[[0,{kick:{x:v.s*3.2,roll:v.s*24}}],[.4,{blink:'quick'}],[.8,{}]],
 finny:v=>[[0,{kick:{finA:130}}],[.16,{at:[-.3,.9]}],[.35,{kick:{finA:-120,finC:90}}],[.8,{at:'you'}],[1.1,{}]],
 stretch:v=>[[0,{clip:'stretch',at:'you',top:.3,lift:.6}],[.5,{top:.75,lift:.95}],[1.1,{top:.97,low:.16,lift:1}],[1.8,{top:.8}],[2.15,{top:.25,at:[0,-.3]}],...blink(2.5,2),[2.9,{}]],
 belly:v=>[[0,{clip:'belly',at:[0,-1],top:.12,lift:.9}],[.75,{at:'you',low:.34,top:.2}],[1.35,{low:.42,blink:'slow'}],[1.7,{}]],
 brush:v=>[[0,{clip:'brush',at:[.2,-1],top:.24,low:.2,lift:.6}],[1.3,{at:'you',top:0,low:0,eh:1.16,ew:1.46,lift:1}],[1.5,{signs:['star',1,1]}],...blink(1.6),[2,{}]],
 scan:v=>[[0,{top:.42,low:.3,lift:.2,at:[-v.s*.9,0],pitch:6}],[.5,{at:[-v.s*.3,0]}],[.8,{at:[v.s*.3,0]}],[1.1,{at:[v.s*.9,0]}],[1.8,{at:'you',top:.3,tilt:v.s*8}],[2.4,{}]],
 sneeze:v=>[[0,{top:.5,lift:1,at:[0,.8],pitch:-7}],[.45,{top:.74,pitch:-12,squash:1.07}],[.8,{top:1,low:.4,pitch:19,squash:.8,kick:{y:-8,finA:-160,finC:-200,hoodL:140,hoodR:140},signs:['puff',3,v.s]}],[1.05,{pitch:0,squash:1,...WIDE}],[1.45,{at:[v.s*.8,0]}],[1.8,{at:'you',tilt:v.s*6,hoodL:0,hoodR:0}],...blink(1.9,2),[2.5,{}]],
 fold:v=>[[0,{fold:0,at:'you',top:.3}],[1.05,{knock:1}],[1.9,{knock:1}],[2.0,{fold:1}],[2.95,{at:'you',...WIDE,...UP,kick:{y:9},signs:['star',3,v.s]}],[3.5,{...HAPPY,hoodL:0,hoodR:0}],[4,{}]],
 unfold:v=>[[0,{fold:0,at:'you'}],[.9,{fold:1}],[1.9,{at:'you',...WIDE,...UP,kick:{y:6}}],[2.2,{...HAPPY,hoodL:0,hoodR:0}],...blink(2.5),[2.8,{}]],
 staring:v=>[[0,{at:'you',eh:1.2,ew:1.52,lift:.4,pitch:9,y:-.1}],[1.6,{lift:.3,top:.1,low:.1}],[2.6,{kick:{roll:20}}],[2.8,{kick:{roll:-24}}],[3.1,{blink:'quick'}],[3.35,{...WIDE,at:[v.s*.7,.5]}],[3.8,{at:'you',top:.3,tilt:v.s*7,hoodL:0,hoodR:0}],[4.5,{}]],
 bell:v=>[[0,{kick:{swingX:v.s*420,y:4},at:[0,-1],eh:1,pitch:7,lift:1}],[.9,{at:[v.s*.4,-1]}],[1.4,{at:'you',tilt:v.s*7}],...blink(1.5),[1.9,{}]],
 // ---- while the model comes
 watch:v=>[[0,{at:'bar',lift:.9,top:.08}],[1.6+v.p,{at:'you',low:.2,blink:'quick'}],[2.4+v.p,{at:'bar'}],[3.4+v.p,{}]],
 heave:v=>[[0,{at:'bar',clip:'belly',clipSize:.6,top:.2,lift:.4}],[.4,{kick:{y:5}}],[.85,{kick:{y:5}}],[1.3,{kick:{y:6},low:.2}],[1.8,{signs:['drop',1,v.s],at:'you'}],[2.4,{}]],
 hooray:v=>[[0,{at:'bar',...WIDE,...UP}],[.35,{at:'you',...HAPPY,low:.46,clip:'dance',signs:['star',4,v.s],kick:{y:12,squash:2}}],[1.2,{signs:['star',3,-v.s]}],[2.0,{signs:['star',3,v.s]}],[2.9,{clip:'proud'}],[4.6,{}]],
}
// What his joints allow. Measured on the model (parts must never cross): whatever clip and live layer ask for together, it ends here.
// The ball of the shoulder: by the angle of the upper arm, how far the arm may swing in and out while it is turned by -12, -6, 0, 8 and 16 degrees.
const TURNS=[-12,-6,0,8,16],ROOM=[[-60,[-31,-31,-31,-29,-23],[1,3,7,7,3]],[-35,[-31,-31,-31,-29,-23],[1,7,11,13,16]],[-10,[-31,-31,-31,-29,-23],[1,11,11,11,11]],[10,[-1,-21,-31,-29,-23],[7,11,15,17,21]],[25,[-1,-11,-19,-27,-23],[9,15,19,25,23]],[40,[-1,-7,-11,-19,-21],[13,21,27,29,23]],[55,[-1,-5,-7,-11,-15],[21,31,33,29,23]],[70,[-1,-5,-5,-7,-9],[33,33,33,29,23]],[85,[-3,-3,-3,-1,-1],[33,33,33,29,23]],[100,[-3,-3,-1,3,5],[33,33,33,29,23]]]
const between=(list,x)=>{let i=0;while(i<list.length-2&&x>list[i+1])i++;return[i,clamp((x-list[i])/(list[i+1]-list[i]),0,1)]},ANGLES=ROOM.map(r=>r[0])
const room=(arm,turn)=>{const [i,f]=between(ANGLES,arm),[j,g]=between(TURNS,turn);return[1,2].map(k=>{const row=r=>ROOM[r][k][j]*(1-g)+ROOM[r][k][j+1]*g;return row(i)*(1-f)+row(i+1)*f})}
const soft=(x,lo,hi)=>{const m=x<0?lo:hi,u=m?x/m:0;return !m?0:u<.6?x:m*(1-.4*Math.exp(-(u-.6)/.4))}   // gets slower towards the end and never hits it
const angles=q=>{const s=Math.hypot(q[0],q[1],q[2]);if(s<1e-7)return[0,0,0];const a=2*Math.atan2(s,Math.abs(q[3]))*180/Math.PI*Math.sign(q[3]||1)/s;return[q[0]*a,q[1]*a,q[2]*a]}
const JOINTS={lidL:[-9,9],lidR:[-11,11],finA:[-23,12],finB:[-.5,2],finC:[-40,14],bob:[-6.5,6.5]}
const FREE=['clip','clipSize','mirror','unclip','kick','blink','signs','at','air','spin','flip','whirl','fold','knock']
const SHUT={quick:[.06,.035,.12],slow:[.24,.14,.34]}                                     // down, closed, up, in seconds

export function createMind(model,options={}){
 const o={talk:true,lively:1,place:'app',lines:[],random:Math.random,now:()=>new Date(),busy:false,still:null,eyelid:true,told:null,onLine:()=>{},onEvent:()=>{},onAct:()=>{},...options},rnd=o.random,by=model.by
 const S=Object.fromEntries(Object.entries(CHANNELS).map(([k,[rest,f,z]])=>[k,{x:rest,v:0,rest,f,z}]));if(o.still!==null){S.yaw.x=o.still;S.ew.x=S.eh.x=1;S.top.x=0;S.ex.x=S.ey.x=0}   // begins exactly as a still picture shows him, turned by that angle, and moves on from there
 const signs=[],clips=[],recent={},later=[],m={grump:0,love:0,fun:0,sleep:0},body=[0,0]
 let now=0,act=null,held={},at='you',gaze=[0,0],off=[0,0],saccade=0,fixed=0,seen=null,lastMove=-99,over=false,gone=false,far=false,poked=[],pressed=null,carried=null,lids={},blinkAt=1.5,spin=null,air=null,fly=0,whirl=0,fold=1,folding=null
 let typing=-99,deletes=[],keys=[],textAt=null,barAt=null,job='',breath=0,glow=o.still===null?1:0,quiet=4,idle=0,asleep=false,dozing=0,still=0,balance=0,below=-99,swiped=-99,stroke=[],circle=[],tickled=[],hops=[],scrolls=[],world=model.joints.map(()=>new Float32Array(16)),scratch=new Float32Array(16)
 let bubble=null,said=0,nextLine=8+4*rnd(),lastSpoken=-99,touched=-99;const told=o.told??new Set();let lastLine=[...told].at(-1)??''
 const chance=p=>rnd()<p,event=(n,asked=true)=>o.onEvent(n,asked),sideOf=x=>x/Math.hypot(x,11),upOf=y=>y/Math.hypot(y,11)
 // Never the same twice in a row: the side changes, and so do the size and the speed.
 function vary(name,s){
  const was=recent[name],v={s:s??(was?-was.s:chance(.5)?1:-1),k:.86+.26*rnd(),q:.9+.22*rnd(),p:rnd(),m:was?1-was.m:+chance(.35)}
  if(was&&Math.abs(v.k-was.k)<.08)v.k=was.k>1?was.k-.13:was.k+.13;if(was&&Math.abs(v.q-was.q)<.05)v.q=was.q>1?was.q-.1:was.q+.1
  return recent[name]=v}
 function start(name,rank=1,s){
  if(act&&act.rank>rank&&now<act.end-.05)return false
  const v=vary(name,s),steps=ACTS[name](v).map(([t,d])=>[t/v.q,d]).sort((a,b)=>a[0]-b[0])
  if(name==='unfold')v.q=1;const asked=rank>1&&now-touched<1.5;act={name,rank,v,asked,steps,from:now,next:0,end:now+steps.at(-1)[0]};whirl=0;held={};for(const c of clips)if(!c.keep)c.out=true
  if(folding?.to===0||fold<1&&!folding)folding={from:fold,to:1,t:0};o.onAct(name,v.q,asked);run();return true}
 function rest(){act=null;held={};at='you';whirl=0}
 function run(){
  while(act&&act.next<act.steps.length&&now>=act.from+act.steps[act.next][0]-1e-6){
   const d=act.steps[act.next++][1],v=act.v,asked=act.asked
   if(act.next===act.steps.length){const name=act.name;rest();if(name.startsWith('offended'))m.grump=Math.min(m.grump,.35);if(name==='hop'&&hops.length>9){hops=[];start('puffed',2)}return}
   for(const [k,x] of Object.entries(d))if(!FREE.includes(k)){if(x===null)delete held[k];else held[k]=x}
   if(d.at){at=d.at;saccade=0}if(d.blink)lids={t:0,how:d.blink}
   if(d.kick)for(const [k,x] of Object.entries(d.kick))S[k].v+=x*(o.lively<1?.5:1)
   if(d.unclip)for(const c of clips)c.out=true
   if(d.clip)play(d.clip,{mirror:d.mirror??v.m,size:d.clipSize??.88+.12*v.p,speed:v.q})
   if(d.signs)sign(...d.signs);if(d.air){S.y.x+=fly;fly=0;air={high:d.air[0]*(o.lively<1?.5:1),long:d.air[1]/v.q,t:0}}if(d.spin)spin={axis:'yaw',by:d.spin,t:0,long:.62};if(d.flip)spin={axis:'roll',by:d.flip,t:0,long:.66};if(d.whirl!==undefined)whirl=d.whirl
   if(d.fold!==undefined)folding={from:fold,to:d.fold,t:0};if(d.knock){S.roll.v+=60*v.s;S.y.v+=4;event('knock',asked)}
  }}
 // Gestures from Blender. One at a time fades in while the one before fades out; 'keep' holds a pose as long as it is needed.
 function play(name,{mirror=0,size=1,speed=1,keep=false,quick=.12}={}){
  for(const c of clips){if(c.name===name&&!c.out&&keep)return;if(c.name===name||!keep&&!c.keep)c.out=true}
  clips.push({name,clip:model.clips[name],t:0,w:0,size:Math.min(1,size),speed,mirror,keep,quick,out:false})}
 const drop=name=>{for(const c of clips)if(c.name===name)c.out=true}
 const SIZE={heart:.62,star:.5,note:.66,z:.5,drop:.4,puff:.7},LIFE={heart:1.5,z:2.4}
 function sign(kind,n=1,s=1){
  if(o.lively<1)n=1
  for(let i=0;i<n;i++)signs.push(kind==='orbit'?{kind:'star',orbit:i/n*6.283,s,x:0,y:0,z:0,vx:0,vy:0,size:.5,turn:0,clear:0,age:0,life:2.6}:
   {kind,x:S.x.x+s*(kind==='heart'?6.2:3.4+i*.7*rnd())+(kind==='heart'?i*.8*s:0),y:kind==='drop'?6:5.4+1.4*rnd(),z:kind==='heart'?5:2.5,vx:s*(kind==='puff'?3:.5+.6*rnd()),vy:kind==='drop'?-.8:1.5+rnd(),size:SIZE[kind]*(.85+.3*rnd()),turn:(rnd()-.5)*.6,clear:0,age:-i*.13,life:LIFE[kind]??1.15})
  if(signs.length>14)signs.splice(0,signs.length-14)}

 /* ---- Talking. The lines are given to him; he only chooses when and which. */
 function fits(l,tag){
  if(l.where!=='both'&&l.where!==o.place||(l.on??'idle')!==tag)return false;if(!l.when)return true
  const d=o.now(),h=d.getHours(),n=(d.getMonth()+1)*100+d.getDate(),{hours,days,dates}=l.when,within=(v,[a,b])=>a<=b?v>=a&&v<=b:v>=a||v<=b
  return(!hours||within(h,hours))&&(!days||days.includes(d.getDay()))&&(!dates||dates.some(r=>within(n,r)))}
 function pick(tag){
  const all=o.lines.filter(l=>fits(l,tag)&&l.text!==lastLine),one=list=>list[Math.floor(rnd()*list.length)];if(!all.length)return null
  const rare=all.filter(l=>l.rare),usual=all.filter(l=>!l.rare);if(rare.length&&(!usual.length||chance(.02)))return one(rare)
  let fresh=usual.filter(l=>!told.has(l.text));if(!fresh.length){for(const l of usual)told.delete(l.text);fresh=usual}
  const dated=fresh.filter(l=>l.when);return one(dated.length&&chance(.45)?dated:fresh)}
 function say(l){told.delete(l.text);told.add(l.text);lastLine=l.text;lastSpoken=now;const seconds=2.4+l.text.length*.062;bubble={...l,until:now+seconds};if(l.act&&ACTS[l.act])start(l.act,1);o.onLine({text:l.text,gesture:l.act??'',seconds,ask:l.ask??''})}
 function hush(){if(bubble){bubble=null;o.onLine(null)}}
 function speak(tag,p=1){if(!o.talk||o.busy||bubble||now-lastSpoken<7||now-typing<8||!chance(p))return;const l=pick(tag);if(l)say(l)}

 function awake(){
  touched=now;idle=0;said=0;nextLine=8+4*rnd()
  if(asleep){asleep=false;dozing=0;m.sleep=0;drop('doze');act=null;start('surprised',2);play('wake',{quick:.05});event('wake');speak('wake',.7)}else if(dozing){dozing=0;m.sleep=0;drop('doze')}}
 const tip=(n,x,y,z)=>{const p=through(world[by[n]],[x,y,z]);return[p[0],p[1]-2.5]}
 // What of him is under a place: a fin, the weight, the two buttons, the window, the rest of his body, or nothing.
 function zone(x,y){
  for(const [n,p,r] of [['finA',tip('fin_bladeA',0,-2,0),1.5],['finB',tip('fin_bladeB',0,-1.8,0),1.3],['finC',tip('fin_bladeC',0,-1.6,0),1.3],['bell',tip('bob',0,-.5,0),.9],['buttons',tip('body',1.94,-2.1,3.2),.8],['window',tip('body',-.35,-.2,3.1),1.5]])if(Math.hypot(x-p[0],y-p[1])<r)return n
  return Math.abs(x-S.x.x)<4&&y>-4&&y<3.9?'body':''}

 /* ---- What he is told. Places are in units of 10 mm of his own size, from the middle of his body, x to the right and y up. */
 const api={options:o,
  pointer(x,y,speed=0){
   awake();const t=now,was=seen,back=gone;gone=false;seen=[x,y];over=!!zone(x,y);const d=was?Math.hypot(x-was[0],y-was[1]):0;if(d>.05){lastMove=t;still=0}
   if(carried){carried.x=x;carried.y=y;return}if(pressed)return
   if(back&&!act){start('glad',1);speak('back',.3);return}
   // Fast past him: he ducks, or it blows him about.
   if(was&&speed>95&&Math.hypot(x,y)<11&&t-swiped>2.2){swiped=t;start(chance(.5)?'duck':'blown',2,Math.sign(x-was[0])||1);stroke=[];return}
   // Slowly over him: that is petting. From fin to fin it tickles.
   if(over&&d<6){
    const z=zone(x,y);stroke=stroke.filter(s=>t-s[0]<1.5);stroke.push([t,d])
    if(z.startsWith('fin')&&tickled.at(-1)?.[0]!==z){tickled=[...tickled.filter(f=>t-f[1]<3.5),[z,t]];S[z].v+=z==='finB'?25:110*(chance(.5)?1:-1);if(['finA,finB,finC','finC,finB,finA'].includes(tickled.map(f=>f[0]).slice(-3).join())){tickled=[];start('giggle',3);spin={axis:'yaw',by:360,t:-.3,long:.7};event('secret');speak('tickle',.8);return}}
    if(stroke.reduce((a,s)=>a+s[1],0)>9&&(!act||act.rank<2)){
     stroke=[];m.love=Math.min(1,m.love+.34);event('purr')
     if(m.grump>.25){m.grump=0;poked=[];start('forgive',2);speak('forgive',.6)}else if(m.love>.9&&chance(.5)){m.love=.4;start('crush',2)}else{start('purr',1);speak('pet',.18)}}}
   // Round and round him.
   if(d>.2){circle=circle.filter(c=>t-c[0]<2.4);circle.push([t,Math.atan2(y,x)]);let sum=0;for(let i=1;i<circle.length;i++){const e=circle[i][1]-circle[i-1][1];sum+=e-Math.round(e/6.2832)*6.2832}if(Math.abs(sum)>15&&Math.hypot(x,y)<18){circle=[];start('dizzy',2,Math.sign(sum));event('dizzy');speak('dizzy',.4);return}}
   // Slowly up from below: he takes it on his head and keeps it there.
   if(Math.abs(x)<2.6&&y<-3.4)below=t
   if(!balance&&t-below<4&&Math.abs(x-S.x.x)<2.4&&y>3.6&&y<8&&speed<40&&!(act?.rank>1)){balance=t;rest();play('balance',{keep:true,quick:.25});event('secret')}
   if(balance&&(y<2.8||y>10||Math.abs(x-S.x.x)>5)){balance=0;below=-99;drop('balance');start(speed>60?'surprised':'nudge',2,Math.sign(x)||1)}
   // Far to one side he does not always turn his head for it.
   const out=Math.abs(sideOf(x))>.74;if(out&&!far&&!act&&t>8&&t-(recent.sideAt??-99)>9&&chance(.45)){recent.sideAt=t;start('side',1,Math.sign(x))}far=out},
  leave(){if(gone)return;gone=true;const s=Math.sign(seen?.[0]??1)||1;seen=null;over=false;pressed=null;if(carried){carried=null;drop('dangle')}if(!act&&!asleep)start('after',1,s)},
  /** Gives back what was touched, or nothing. */
  press(x,y){awake();const z=zone(x,y);if(!z)return'';seen=[x,y];pressed={t:now,x,y,z};if(fold===1&&!folding){act=null;start('press',3);S.squash.v-=3.2;S.squash.x-=.05}return z},
  release(){
   if(!pressed)return;const p=pressed,c=carried;pressed=carried=null;awake();if(act?.name==='press')rest()
   if(c){drop('dangle');start(c.slept?'surprised':'blinky',2);S.squash.v-=.6;event('drop');return}
   poked=poked.filter(q=>now-q<9);poked.push(now);const quick=poked.filter(q=>now-q<1.25).length;event('boop')
   if(poked.length>=7){poked=[];m.grump=1;m.love=0;start(recent.offended&&now-recent.sulked<90?'offendedQuick':'offended',3,-Math.sign(p.x)||1);recent.sulked=now;speak('offended',.8);return}
   if(quick>=4){start('dizzy',3);event('dizzy');speak('dizzy',.5);return}
   if(m.grump>.5){start('side',3,Math.sign(p.x)||1);return}
   if(p.z==='bell'){start('bell',3);return}if(p.z==='buttons'){event('secret');start('fold',3);return}
   if(quick===2){const d=o.now(),h=d.getHours()+d.getMinutes()/60;start(chance(.5)?'jump':'flip',3,Math.sign(p.x)||1);if(h>=23.5||h<.5){event('secret');speak('midnight')}return}
   if(chance(.02)){start('sneeze',3);event('rare');speak('rare');return}
   const list=(p.z==='window'?['window','blinky','boop']:p.z.startsWith('fin')?['finny','giggle','pop']:['boop','giggle','blinky','pop','nudge']).filter(n=>n!==recent.click),n=list[Math.floor(rnd()*list.length)];recent.click=n;start(n,3,n==='nudge'?Math.sign(p.x)||1:undefined);speak('poke',.12)},
  elsewhere(x,y){awake();if(act?.rank>1)return;act={name:'there',rank:1,v:{s:1,q:1,m:0,p:0},from:now,next:0,end:now+.9,steps:[[0,{at:[sideOf(x),upOf(y)],lift:1,eh:1.14}],[.9,{}]]};held={};run()},
  scroll(by){
   awake();by=clamp(by,-60,60);S.roll.v+=by*.9;S.y.v+=by*.06;S.finA.v+=by*1.2;S.finC.v-=by*1.4
   scrolls=scrolls.filter(s=>now-s[0]<2);if(scrolls.at(-1)?.[1]!==Math.sign(by))scrolls.push([now,Math.sign(by)]);if(scrolls.length>7){scrolls=[];start('dizzy',2);event('secret')}},
  /** kind: 'key', 'space', 'delete' or 'return'; writing: whether it went into a text field. Nothing else about the key ever comes here. */
  key(kind,writing){
   const t=now;if(!writing&&kind!=='space')return;awake();if(balance){balance=0;drop('balance')}
   if(!writing){
    hops=hops.filter(h=>t-h<9);hops.push(t);const [a,b,c]=hops.slice(-3)
    if(hops.length===3&&Math.abs((c-b)-(b-a))<.13&&b-a>.28&&b-a<.95){event('secret');start('dance',3);return}
    event('hop');if(act?.name==='hop'&&t-act.from<.25)return;start(chance(.06)&&hops.length>1?'missed':'hop',2);return}
   typing=t;hush();keys=keys.filter(k=>t-k<2);keys.push(t);if(act&&act.rank<2)rest()
   if(kind==='return'){keys=[];typing=-99;drop('type');start('throw',2);return}
   const hand=keys.length%2?'tapR':'tapL';S[hand].v+=230*(.8+.4*rnd());S.y.v+=.22;if(kind==='space'){S.y.v+=2.2;S.squash.v+=.25}
   if(kind==='delete'){deletes=deletes.filter(k=>t-k<2.2);deletes.push(t);if(deletes.length>6){deletes=[];start('doubt',1)}}},
  text(place){textAt=place},bar(place){barAt=place},
  /** The download: 'waiting', 'progress', 'done' or 'idle'. */
  does(what){if(what===job)return;job=what==='idle'||what==='done'?'':what;awake();if(what==='done'){start('hooray',2);speak('done')}else if(job)start('watch',1)},
  back(){awake();rest();start('peekaboo',2);event('secret')},
  hello(first){if(first){fold=0;folding={from:0,to:1,t:-.25}}quiet=now+3;later.push([now+(first?1.25:.15),()=>start('hello',2)])},
  /** Folds up and unfolds again from wherever he is. false if he is folding already. */
  unfold(){if(folding||fold<1)return false;hush();awake();pressed=carried=null;return start('unfold',4)},
  play(name,s){act=null;return start(name,1,s)},say,clicked(){const l=bubble;hush();if(l?.ask){event('ask');start('boop',2)}return l?.ask??''},
  set(k){Object.assign(o,k);if(k.talk===false||k.busy)hush();if(k.busy){rest();signs.length=0;spin=null;for(const c of clips)c.out=true}},
  step,zone,pose,state:()=>({t:now,act:act?.name??'',mood:{...m},asleep,over,fold,balance:!!balance,carried:!!carried,line:bubble?.text??'',at,channels:Object.fromEntries(Object.entries(S).map(([k,s])=>[k,s.x])),clips:clips.map(c=>c.name),signs:signs.length}),
 }

 function step(dt){
  dt=clamp(dt,0,.1);const t=now+=dt;for(let i=later.length;i--;)if(later[i][0]<=t)later.splice(i,1)[0][1]();run();if(bubble&&t>bubble.until)hush()
  /* moods fade by themselves */
  glow=Math.min(1,glow+dt/1.2);m.grump=Math.max(0,m.grump-dt/40);m.love=Math.max(0,m.love-dt/60);keys=keys.filter(k=>t-k<2);const writing=t-typing<1.6,pace=clamp((keys.length/2-3)/6,0,1);m.fun+=((writing?.25+.75*pace:0)-m.fun)*Math.min(1,dt*3)
  /* nothing happens for a while: a small move, a line, and at last a nap */
  if(!pressed&&!writing&&!o.busy&&job!=='progress')idle+=dt
  if(!act&&!asleep&&!dozing&&!pressed&&!balance&&!o.busy&&!writing&&t>quiet){
   const line=o.talk&&!bubble&&idle>nextLine&&said<4&&t-typing>12&&job!=='progress'?pick('idle'):null
   if(job==='progress'||job&&!line&&chance(.4)){quiet=t+3.5+4*rnd();start(chance(.6)?'watch':'heave',0)}
   else if(typing>0&&textAt&&t-typing>2.6&&t-typing<3.4){quiet=t+7;start('lean',0)}
   else if(line){said++;nextLine=idle+(said===1?14+8*rnd():said===2?24+12*rnd():42+20*rnd());quiet=t+5;if(!line.act)start(chance(.5)?'curious':'glance',0);say(line)}
   else if(idle>(o.talk?said>=4?nextLine-18:1e9:75)){dozing=t;play('doze',{keep:true,quick:.4});event('doze')}
   else if(!o.talk||said>=4||nextLine-idle>3.2||nextLine<idle){quiet=t+(2.2+4.2*rnd())*(o.lively<1?2:1);const r=rnd();start(r<.42?'glance':r<.62?'shift':r<.78?'finny':r<.88?'curious':r<.93?'scan':chance(.5)?'stretch':'proud',0)}}
  /* a pointer that rests beside him, quite still, makes him shy; on his window it is a staring contest */
  if(seen&&!act&&!pressed&&!writing&&!asleep&&!dozing&&!balance&&!o.busy&&!job){
   still+=dt;const d=Math.hypot(...seen)
   if(still>2.4&&t-(recent.stareAt??-99)>40&&zone(...seen)==='window'&&chance(dt*.9)){recent.stareAt=t;start('staring',1);event('secret');speak('stare',.6)}
   else if(still>2.2&&still<20&&d>3.6&&d<9.5&&t-(recent.crushAt??-99)>25&&chance(dt*.7)){recent.crushAt=t;start(chance(.75)?'crush':'squint',1,-Math.sign(seen[0])||1)}}
  if(dozing&&!asleep){m.sleep=smooth((t-dozing)/2.6);if(t-dozing>2.7){asleep=true;m.sleep=1}}
  if(asleep&&chance(dt*.42))signs.push({kind:'z',x:S.x.x+2.6,y:5.6,z:2.5,vx:.55,vy:1,size:.42+.25*rnd(),turn:.3*rnd()-.15,clear:0,age:0,life:2.6})
  /* held: first pressed, then carried. Held long and still, he falls asleep in the hand. */
  if(pressed&&!carried&&seen&&(t-pressed.t>.28||t-pressed.t>.12&&Math.hypot(seen[0]-pressed.x,seen[1]-pressed.y)>.9)){S.y.x+=fly;fly=0;air=null;carried={x:seen[0],y:seen[1],from:[seen[0]-S.x.x,seen[1]-S.y.x],t,slept:false};rest();play('dangle',{keep:true,quick:.18});event('lift')}
  if(carried&&!carried.slept&&t-lastMove>3.2&&t-carried.t>3.6){carried.slept=true;event('secret')}

  /* ---- Goals: where he looks, then his mood, then the act on top. */
  const g={};for(const k in S)g[k]=S[k].rest
  const free=at==='you'&&(!act||act.rank<1),to=free&&writing&&textAt?'text':free&&job?'bar':free&&seen&&t-lastMove<3.5?'pointer':at
  let aim=to==='pointer'?seen?[sideOf(seen[0]-S.x.x),upOf(seen[1]-S.y.x-1)]:[0,0]:to==='text'?textAt?[sideOf(textAt[0])*.8+.12*Math.sin(t*2.3),upOf(textAt[1])]:[0,-.5]:to==='bar'?barAt?[sideOf(barAt[0]),upOf(barAt[1])]:[0,-.6]:Array.isArray(to)?to:[0,0]
  if(balance&&seen)aim=[sideOf(seen[0]-S.x.x)*.7,1];if(m.sleep>.6)aim=[0,-.4]
  // The eye jumps: it stays where it is until the goal is far enough away, waits a moment, and goes there in one move. While he looks at one place it still makes tiny moves.
  saccade-=dt;const away=Math.hypot(aim[0]-gaze[0],aim[1]-gaze[1])
  if(saccade<=0&&away>(writing?.10:.07)){gaze=aim;saccade=.09+.10*rnd();fixed=t;off=[0,0]}else if(saccade<=0&&t-fixed>.7+.9*rnd()){fixed=t;off=[(rnd()-.5)*.09,(rnd()-.5)*.09]}
  // The body comes later, and only part of the way.
  const slow=1-Math.exp(-dt*(t-fixed>.13?7:0));body[0]+=(gaze[0]-body[0])*slow;body[1]+=(gaze[1]-body[1])*slow
  g.yaw=S.yaw.rest*(1-Math.min(1,Math.abs(body[0])*1.4))+body[0]*TURN;g.pitch=-body[1]*(body[1]>0?10:11.5);g.roll=body[0]*2.5
  if(m.grump>.1){g.top+=.26*m.grump;g.lift-=.45*m.grump;g.finA+=9*m.grump;g.finC+=12*m.grump}
  if(m.love>.1){g.low+=.14*m.love;g.lift+=.15*m.love}
  if(over&&!act){g.low+=.16;g.finA-=4;g.finC-=5;g.eh+=.06}
  if(writing){play('type',{keep:true,quick:.2});g.eh+=.1*pace;g.lift+=.2*pace;g.finA-=5*pace;g.finC-=6*pace;g.y+=.25*pace;if(pace>.5)g.low+=.12}else drop('type')
  if(balance&&seen){g.roll=clamp((seen[0]-S.x.x)*5,-14,14)+4*Math.sin(t*3.1);g.x=clamp(seen[0]*.8,-3,3);g.y=.15*Math.sin(t*6);g.lift=1;g.top=0;g.eh=.96;g.pitch=-8;g.finA=g.finC=-4}
  if(carried){const c=carried,z=c.slept;g.x=clamp(c.x-c.from[0],-3.2,3.2);g.y=clamp(c.y-c.from[1],-1.2,3.8);g.roll=clamp(-(g.x-S.x.x)*9-S.x.v*1.3,-24,24);g.eh=z?.9:1.18;g.top=z?.97:.02;g.low=z?.12:0;g.lift=z?.5:1;g.squash=z?1.02:1.07;g.finA=11;g.finC=14}
  if(m.sleep){const z=m.sleep;g.top=Math.max(g.top,z*.98);g.lift+=(.42-g.lift)*z;g.light=1-.35*z;g.yaw+=(-8-g.yaw)*z;g.pitch*=1-z}
  for(const k in held)if(k in S)g[k]=held[k]
  if(o.lively<1)for(const k of ['x','y','yaw','pitch','roll','squash'])g[k]=S[k].rest+(g[k]-S[k].rest)*.55
  // The eye keeps its goal while the body turns under it, so it runs back to the middle as the body arrives. That alone makes the side look: the body goes, the eye stays on you.
  const wide=clamp(gaze[0]+off[0]-S.yaw.x/TURN*.8,-1.05,1.05),high=clamp(gaze[1]+off[1]+S.pitch.x/30,-1,1);g.ex=.14+wide*LOOK[0];g.ey=high*LOOK[1];if(Math.abs(high)>.5)g.eh-=.16*(Math.abs(high)-.5)*2
  if(whirl){g.ex=.2+.75*Math.cos(t*13);g.ey=.36*Math.sin(t*13)}
  if(g.ex>1.05){g.ey=Math.max(g.ey,-.02);g.eh=Math.min(g.eh,1.02)}                          // the cut corner of the window: the bar stays above it
  /* breathing: a slow rise and fall, slower asleep, quicker when excited; the chest leads and the arms come after */
  breath+=dt*(asleep?1.35:2.1+1.6*m.fun+(act?.name==='puffed'?5:0));const b=Math.sin(breath),deep=(asleep?1.5:1)*(o.busy?.7:1)
  g.y+=.17*b*deep;g.squash+=.013*Math.sin(breath-.5)*deep;g.pitch+=.7*Math.sin(breath-.9);g.roll+=.8*Math.sin(breath*.43);g.armL+=2.4*Math.sin(breath-1.3);g.armR+=2.4*Math.sin(breath-1.5)
  /* what hangs loose follows the body: the faster it goes up, the further the fins lie down */
  const vy=S.y.v+(air?clamp(4*air.high*(1-2*air.t/air.long)/air.long,-9,9):0),vr=S.roll.v,vw=S.yaw.v,vx=S.x.v;g.finA+=clamp(vy*1.5+vr*.10+vw*.05+vx*.5,-14,16);g.finC+=clamp(vy*1.9-vr*.12-vw*.06-vx*.6,-16,18);g.finB+=clamp(vr*.02+vw*.012,-2,2);g.swingX+=clamp(-S.roll.x*.8-vx*2.2-vr*.05,-20,20);g.swingZ+=clamp(-S.pitch.x*.8+vy*.5,-18,18)
  g.armL+=clamp(vy*1.6,-14,14);g.armR+=clamp(vy*1.8,-14,14);g.hoodL+=clamp(-vy*.35,0,4);g.hoodR+=clamp(-vy*.3,0,4)
  /* the springs, in small steps, so that they stay calm at any speed of the picture */
  const n=Math.max(1,Math.ceil(dt*180)),h=dt/n
  for(const k in S){const s=S[k],w=6.2832*s.f,[lo,hi]=LIMIT[k],to=clamp(g[k],lo,hi);for(let i=0;i<n;i++){s.v+=(w*w*(to-s.x)-2*s.z*w*s.v)*h;s.x+=s.v*h}if(s.x<lo){s.x=lo;s.v=Math.max(0,s.v)*.4}if(s.x>hi){s.x=hi;s.v=Math.min(0,s.v)*.4}}
  /* blinking, never at even times */
  blinkAt-=dt;if(blinkAt<0&&!asleep&&!air){if(lids.t===undefined&&S.top.x<.5)lids={t:0,how:m.love>.5&&chance(.4)?'slow':'quick'};blinkAt=chance(.16)?.24:1.7+4.2*rnd()*rnd()+.8*rnd()}
  let close=0;if(lids.t!==undefined){const [a,b2,c]=SHUT[lids.how],q=lids.t+=dt;close=q<a?smooth(q/a):q<a+b2?1:1-smooth((q-a-b2)/c);if(q>a+b2+c)lids={}}
  if(spin&&(spin.t+=dt)>spin.long)spin=null
  if(air){const q=(air.t+=dt)/air.long;fly=Math.max(0,4*air.high*q*(1-q));if(q>=1){air=null;fly=0;S.y.v-=5;S.squash.v-=3.4}}
  if(folding){folding.t+=dt;const q=clamp(folding.t/(folding.to?.9:.55),0,1);fold=folding.from+(folding.to-folding.from)*q;if(q>=1){const up=folding.to;folding=null;if(up)event('unfolded')}}
  for(const c of clips){c.t+=dt*c.speed;if(!c.keep&&c.t>c.clip.length)c.out=true;c.w=clamp(c.w+(c.out?-dt/.22:dt/c.quick),0,1)}
  for(let i=clips.length;i--;)if(clips[i].out&&!clips[i].w)clips.splice(i,1)
  for(const s of signs){
   s.age+=dt;const q=clamp(s.age/s.life,0,1);s.clear=s.age<0?0:Math.min(1,q*7)*(1-smooth((q-.6)/.4))
   if(s.orbit!==undefined){const a=s.orbit+t*4.2*s.s;s.x=S.x.x+Math.cos(a)*4.3;s.z=Math.sin(a)*4.3;s.y=6.7+S.y.x+.3*Math.sin(a*2);s.turn=t*3}
   else if(s.age>0){s.x+=(s.vx+(s.kind==='z'||s.kind==='heart'?.5*Math.sin(s.age*4):0))*dt;s.y+=s.vy*dt;s.vx*=1-1.6*dt;s.turn+=dt*(s.kind==='star'?2:.2)}}
  for(let i=signs.length;i--;)if(signs[i].age>signs[i].life)signs.splice(i,1)
  return pose(close)}

 /* ---- From the springs and the gestures to the place of every part. */
 const unfold=model.clips.unfold,first=model.joints.map(j=>[j.move,j.turn]),other=model.joints.map((j,i)=>by[j.name.replace(/([LR])([ab]?)$/,(_,s,f)=>f?s+f:s==='L'?'R':'L')]??i)
 const back=first.map(r=>[-r[1][0],-r[1][1],-r[1][2],r[1][3]]),arms=['L','R'].map(s=>({splay:by['splay'+s],shoulder:by['shoulder'+s],out:s==='R'?1:-1}))
 function within(moves,turns,eye){
  const from=i=>angles(qmul(back[i],turns[i])),set=(i,x,y,z)=>{turns[i]=qmul(first[i][1],qmul(qmul(about(1,y),about(2,z)),about(0,x)))}
  for(const n in JOINTS){const i=by[n],a=from(i);set(i,n==='bob'?clamp(a[0],-70,80):0,0,soft(a[2],...JOINTS[n]))}
  for(const {splay,shoulder,out} of arms){
   const q=turns[shoulder],arm=2*Math.atan2(q[0],q[3])*180/Math.PI,a=from(splay),y=soft(a[1]*out,-12,16),[lo,hi]=room(arm,y);set(splay,0,y*out,clamp(a[2]*out,lo,hi)*out)}
  // The light stays inside its window; the lower corner on his left is cut off.
  eye[0]=Math.min(eye[0],1.58);eye[1]=Math.min(eye[1],1.2);const g=moves[by.gaze],b=first[by.gaze][0],free=1.36-eye[1],ex=clamp(g[0]-b[0],-.98+(eye[0]-1)*.5,1.36+free-(eye[0]-1)*.4),slope=ex-1.33+(eye[1]-1)+(eye[0]-1)*.42
  moves[by.gaze]=[b[0]+ex,b[1]+clamp(g[1]-b[1],Math.min(free,Math.max(-free,slope)),free),g[2]]}
 function pose(close=0){
  const v=k=>S[k].x,moves=first.map(r=>r[0]),turns=first.map(r=>r[1]),apart=smooth((fold-.9)/.1)
  if(fold<1)for(const k of unfold.tracks){const q=moment(k,fold*(unfold.frames-1),unfold.frames);if(k.path==='move')moves[k.joint]=q;else turns[k.joint]=q}
  else for(const c of clips){
   const w=smooth(c.w)*c.size;for(const k of c.clip.tracks){
    const q=moment(k,Math.min(c.t,c.clip.length)*30,c.clip.frames),[m0,t0]=first[k.joint],j=c.mirror?other[k.joint]:k.joint
    if(k.path==='move')moves[j]=moves[j].map((x,i)=>x+(q[i]-m0[i])*w*(c.mirror&&!i?-1:1))
    else{let d=qmul([-t0[0],-t0[1],-t0[2],t0[3]],q);if(c.mirror&&!model.joints[j].name.startsWith('fin'))d=[d[0],-d[1],-d[2],d[3]];turns[j]=qmul(turns[j],part(d,w))}}}
  const turn=(name,axis,a)=>{if(a)turns[by[name]]=qmul(turns[by[name]],about(axis,a*apart))}
  turn('finA',2,-v('finA'));turn('finB',2,-v('finB'));turn('finC',2,-v('finC'));turn('lidL',2,v('hoodL'));turn('lidR',2,-v('hoodR'));turn('brow_link',0,-30*(v('lift')-.75));turn('brow_level',0,30*(v('lift')-.75));turn('brow',2,-v('tilt'))
  for(const s of ['L','R']){turn('shoulder'+s,0,v('arm'+s)*.6);turn('elbow'+s,0,-v('arm'+s)*.8-v('tap'+s)*.5);turn('wrist'+s,0,-v('tap'+s))}
  turn('bob',2,v('swingX'));turn('bob',0,v('swingZ'));moves[by.gaze]=moves[by.gaze].map((x,i)=>x+[v('ex'),v('ey'),0][i]*apart)
  const shut=clamp(Math.max(v('top'),close),0,1),iris=fold<1?smooth((fold-.94)/.06):1,eye=[v('ew')*(1+.16*close)*clamp(3*iris,.001,1),v('eh')*(1-.30*close)*Math.max(.001,iris),1]
  let yaw=v('yaw'),roll=v('roll');if(spin&&spin.t>0){const q=smooth(spin.t/spin.long)*spin.by;if(spin.axis==='yaw')yaw+=q;else roll+=q}
  // Turned about the middle of his body, moved, and squashed against the floor below him.
  const q=qmul(qmul(about(1,yaw*apart),about(0,v('pitch')*apart)),about(2,-roll*apart)),s=1+(v('squash')-1)*apart,w=1/Math.sqrt(s),foot=-1.2,mid=2.5,none=[0,0,0,1]
  if(!o.eyelid)eye[1]*=1-.94*shut
  const root=mul(mul(place([v('x')*apart,(v('y')+fly)*apart+mid,0],q),place([0,-mid,0],none)),mul(place([0,foot,0],none,[w,s,w]),place([0,-foot,0],none)))
  if(fold>=1)within(moves,turns,eye)
  model.joints.forEach((j,i)=>{mul(j.parent<0?root:world[j.parent],place(moves[i],turns[i],i===by.iris?eye:undefined,scratch),world[i])})
  const e=through(world[by.gaze],[0,0,0]),low=v('low'),lids=o.eyelid&&iris>=.5
  return{world,moves,turns,eyeSize:eye,lid:[lids?shut:0,v('tilt')*-.018,v('curve')],lidLow:[!lids?0:Math.max(low*.72,smooth((shut-.72)/.24)),low>.02?1:0],eye:[e[0],e[1],e[2],iris*v('light')],bend:low*.12,glow,x:v('x')*apart,gap:Math.max(0,1.4*fold+(v('y')+fly)*apart),turn:yaw*Math.PI/180,signs}}
 pose();return api
}
