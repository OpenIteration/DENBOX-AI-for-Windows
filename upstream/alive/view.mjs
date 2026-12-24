// Draws him with WebGL2, without a library. Everything of him is one draw, then the pane, his shadow and small signs like stars. No page, no network.
import { mul, through } from './model.mjs';
const HEAD='#version 300 es\nprecision highp float;precision highp int;\n'
const FIGURE=[HEAD+`
 in vec3 point;in vec4 normal;in vec2 tag;
 uniform mat4 part[40];uniform mat4 eye;uniform float bend;uniform float irisJoint;out vec3 side,spot,own;out float shade;flat out int kind;
 void main(){int j=int(tag.x+.5);kind=int(tag.y+.5);vec3 p=point;if(abs(tag.x-irisJoint)<.5)p.y-=bend*(p.x*p.x*2.4-.3);own=p;vec4 w=part[j]*vec4(p,1.);side=mat3(part[j])*normal.xyz;shade=normal.w;spot=w.xyz;gl_Position=eye*w;}`,HEAD+`
 in vec3 side,spot,own;in float shade;flat in int kind;uniform vec3 color[9];uniform vec3 from;uniform vec4 lid;uniform vec4 look;uniform vec2 lidLow;uniform float night,only,glow;out vec4 dot_;
 // The room he stands in, only for reflections: a large soft lamp at the upper left, a small one at the right, a light floor.
 vec3 room(vec3 r){float lamp=smoothstep(.72,.9,dot(r,normalize(vec3(-.55,.72,.45)))),rim=smoothstep(.86,.97,dot(r,normalize(vec3(.85,.3,.1))));return mix(vec3(.30,.25,.20),vec3(.44,.42,.42),smoothstep(-.35,.7,r.y))*mix(1.,.5,night)+lamp*vec3(1.5,1.42,1.3)+rim*vec3(.55,.62,.7);}
 void main(){
  if((kind==8)!=(only>.5))discard;
  vec3 n=normalize(side),v=normalize(from-spot);if(dot(n,v)<0.)n=-n;vec3 base=color[kind];
  if(kind==8){float d=own.x*.62-own.y,s=smoothstep(.0,.06,d+1.05)*(1.-smoothstep(.62,.7,d+1.05))+.6*smoothstep(.0,.05,d+.25)*(1.-smoothstep(.17,.22,d+.25));float f=pow(1.-max(dot(n,v),0.),4.);float a=s*.085+f*.3;dot_=vec4(vec3(a),a*.6);return;}
  float ao=clamp(shade*1.25,0.,1.);
  if(kind==7){
   // His lids: a plate behind the pane, closed from above as far as lid.x and from below as far as lidLow.x. The lower one is round, like a cheek that smiles.
   // Closed, the two meet in a dark line: arched when he is glad, hanging when he sleeps.
   float x=own.x+.35,meet=-.62-lid.y*x+lid.z*x*x,top=mix(1.24,meet,lid.x)-lid.y*x*.6*(1.-lid.x),low=mix(-1.70,meet+.02,lidLow.x)-lidLow.y*x*x*.2*(1.-lidLow.x);
   if(own.y<top&&own.y>low)discard;bool upper=own.y>=top;float d=upper?own.y-top:low-own.y,line=1.-smoothstep(.045,.075,d);ao=mix(.62,1.,smoothstep(0.,.9,1.2-own.y))*(upper?1.:.88);base=mix(base*mix(.84,1.,smoothstep(0.,.6,d)),vec3(.035,.03,.025),line);}
  float gloss=kind==0||kind==7?1.:kind==2?.55:kind==3?.9:kind==4?.05:.3,metal=kind==3?1.:0.;
  vec3 key=normalize(vec3(-.5,.74,.52));float wrap=max((dot(n,key)+.18)/1.18,0.);
  vec3 sky=(mix(vec3(.54,.44,.34),vec3(.56,.52,.54),.5+.5*n.y)+vec3(.20,.17,.15)*max(n.z,0.))*mix(1.,.74,night);
  float open_=mix(ao,1.,.12);vec3 light=sky*open_+wrap*wrap*vec3(1.02,.89,.72)*mix(.35,1.,smoothstep(.15,.75,ao))+max(dot(n,normalize(vec3(.8,.15,.5))),0.)*vec3(.12,.13,.16)*open_;
  vec3 r=reflect(-v,n);float f=.045+.5*pow(1.-max(dot(n,v),0.),5.);vec3 c=base*light*(1.-metal*.55)+room(r)*gloss*mix(vec3(f),base*.7,metal)*open_;
  if(kind==0||kind==7)c+=base*vec3(1.,.55,.12)*.07*(1.-ao);
  // The glow of the eye on what is around it.
  float g=exp(-dot(spot.xy-look.xy,spot.xy-look.xy)*.75)*look.w;if(kind==4)c+=vec3(.01,.16,.2)*g*glow;
  if(kind==5){float y=own.y,x=own.x;float rim=smoothstep(.62,1.,max(length(vec2(x/.5,max(abs(y)-.5,0.)/.5)),abs(x)/.5));c=mix(mix(vec3(.02,.60,.86),vec3(.10,.86,.98),smoothstep(-1.,.8,y)),vec3(.0,.36,.62),rim*.75);
   c+=vec3(.5,.55,.5)*(1.-smoothstep(.05,.3,length(vec2(x+.13,(y+.52)*.8))))*.5;c*=look.w;}
  if(kind==6)c=vec3(1.)*look.w;
  c=c/(1.+max(c-.8,0.)*.6);dot_=vec4(pow(clamp(c,0.,1.),vec3(1./2.2)),1.);
 }`]
const SHADOW=[HEAD+`uniform mat4 eye;uniform vec4 where;out vec2 spot;out float low;void main(){vec2 q=vec2(gl_VertexID&1,gl_VertexID>>1)*2.-1.;spot=q*7.5;gl_Position=eye*vec4(where.x+spot.x,-3.1,spot.y,1.);low=gl_Position.y/gl_Position.w;}`,HEAD+`
 in vec2 spot;in float low;uniform vec4 where;uniform float turn,night;out vec4 dot_;
 void main(){vec2 p=mat2(cos(turn),sin(turn),-sin(turn),cos(turn))*(spot-vec2(.3,-.2)*where.y*.35),q=abs(p)-vec2(2.2);float soft=.9+where.y*.3,d=length(max(q,0.))+min(max(q.x,q.y),0.);float a=(1.-smoothstep(-soft,soft*1.8,d))*mix(.20,.6,night)/(1.+max(where.y,0.)*.16)*(1.-smoothstep(4.2,6.6,length(spot)))*smoothstep(-1.,-.86,low);dot_=vec4(vec3(.16,.09,.02)*a*(1.-night),a);}`]
// Small signs: star, heart, z, note, drop, puff. Each is a flat picture that always faces the viewer.
const SIGN=[HEAD+`uniform mat4 eye;uniform vec4 at[16];uniform vec4 how[16];out vec2 p;flat out vec4 h;void main(){vec2 q=vec2(gl_VertexID&1,gl_VertexID>>1)*2.-1.;p=q*1.25;h=how[gl_InstanceID];vec4 a=at[gl_InstanceID];float c=cos(h.y),s=sin(h.y);gl_Position=eye*vec4(a.xyz+vec3(mat2(c,s,-s,c)*p*a.w,0.),1.);}`,HEAD+`
 in vec2 p;flat in vec4 h;uniform float night;out vec4 dot_;float seg(vec2 p,vec2 a,vec2 b){vec2 q=p-a,e=b-a;return length(q-e*clamp(dot(q,e)/dot(e,e),0.,1.));}
 void main(){int k=int(h.x+.5);float d=1.;vec3 c=vec3(1.,.78,.18);
  if(k==0){float a=atan(p.x,p.y),s=6.28318/5.;a=abs(mod(a+s*.5,s)-s*.5);vec2 q=length(p)*vec2(sin(a),cos(a));vec2 t=vec2(0.,.95),u=.42*vec2(sin(s*.5),cos(s*.5));vec2 e=u-t,w=q-t;d=(e.x*w.y-e.y*w.x)/length(e);d=-d-.05;}
  else if(k==1){vec2 q=vec2(abs(p.x),p.y+.35);d=q.y+q.x>1.?length(q-vec2(.25,.75))-.3535:min(length(q-vec2(0.,1.)),length(q-.5*max(q.x+q.y,0.)))*sign(q.x-q.y);d=d-.12;c=vec3(.96,.36,.40);}
  else if(k==2){d=min(min(seg(p,vec2(-.55,.6),vec2(.55,.6)),seg(p,vec2(.55,.6),vec2(-.55,-.6))),seg(p,vec2(-.55,-.6),vec2(.55,-.6)))-.13;c=mix(vec3(.30,.45,.62),vec3(.62,.80,.95),night);}
  else if(k==3){vec2 q=p-vec2(-.25,-.55);d=min(length(q*vec2(.8,1.1))-.32,min(seg(p,vec2(.05,-.5),vec2(.05,.75))-.08,seg(p,vec2(.05,.75),vec2(.5,.45))-.1));c=mix(vec3(.05,.50,.62),vec3(.25,.85,.95),night);}
  else if(k==4){vec2 q=p;q.x/=mix(1.,.25,smoothstep(-.2,.9,q.y));d=length(q-vec2(0.,-.25))-.55;c=vec3(.35,.78,.95);}
  else{d=length(p)-.8;c=mix(vec3(.72,.66,.55),vec3(.8,.8,.8),night);}
  float w=fwidth(d),a=(1.-smoothstep(-w,w,d))*h.z;if(k==5)a=(1.-smoothstep(-.7,.1,d))*h.z*.5;dot_=vec4(c*a,a);}`]
export const SIGNS={star:0,heart:1,z:2,note:3,drop:4,puff:5}
/** The camera, always in front of him: how much it sees from bottom to top, the middle of the picture (side and mid, across and up), its distance, and how far it looks down, in radians. Units of 10 mm. */
export const CAMERA={high:17,mid:4.3,side:0,far:46,down:.13}
export function lens(aspect,camera){
 const {high,mid,side,far,down}={...CAMERA,...camera},tall=high/2/far*Math.max(1,.86/aspect),c=Math.cos(down),s=Math.sin(down),near=far-16,end=far+16
 const l=new Float32Array([1/(tall*aspect),0,0,0,0,1/tall,0,0,0,0,(end+near)/(near-end),-1,0,0,2*end*near/(near-end),0]),b=new Float32Array([1,0,0,0,0,c,s,0,0,-s,c,0,-side,-mid*c,-mid*s-far,1])
 return{eye:mul(l,b),from:[side,mid+far*s,far*c]}
}
/** Where a point of the room is in the picture: 0 to 1 from the left and from the top. */
export function project(eye,p){const w=eye[3]*p[0]+eye[7]*p[1]+eye[11]*p[2]+eye[15],q=through(eye,p);return[.5+q[0]/w/2,.5-q[1]/w/2]}
export function createView(canvas,model,camera){
 const gl=canvas.getContext('webgl2',{premultipliedAlpha:true,antialias:true,alpha:true,powerPreference:'low-power'});if(!gl)return null
 const program=codes=>{const p=gl.createProgram();codes.forEach((code,i)=>{const s=gl.createShader(i?gl.FRAGMENT_SHADER:gl.VERTEX_SHADER);gl.shaderSource(s,code);gl.compileShader(s);gl.attachShader(p,s)});['point','normal','tag'].forEach((n,i)=>gl.bindAttribLocation(p,i,n));gl.linkProgram(p)
  if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw new Error('3D figure: '+(gl.getAttachedShaders(p).map(s=>gl.getShaderInfoLog(s)).join(' ')||gl.getProgramInfoLog(p)))
  const at={};for(let i=0;i<gl.getProgramParameter(p,gl.ACTIVE_UNIFORMS);i++){const n=gl.getActiveUniform(p,i).name;at[n.replace('[0]','')]=gl.getUniformLocation(p,n)}return{p,at}}
 const names=model.colors.map(c=>c[0]),kind=n=>({Enamel:0,Graphite:1,Ivory:2,Titanium:3,Cavity:4,Iris:5,IrisCore:6,Lid:7,Glass:8})[n];const solids=[...model.solids].sort((a,b)=>(a.material==='Glass')-(b.material==='Glass')),pane=solids.at(-1).index.length;let corners=0,edges=0;for(const s of solids){corners+=s.points.length/3;edges+=s.index.length}
 const data=new ArrayBuffer(corners*20),f=new Float32Array(data),b=new Int8Array(data),index=new Uint32Array(edges);let c=0,e=0
 for(const s of solids){for(let i=0;i<s.index.length;i++)index[e++]=s.index[i]+c;for(let i=0;i<s.points.length/3;i++,c++){for(let k=0;k<3;k++){f[c*5+k]=s.points[i*3+k]*s.size;b[c*20+12+k]=s.normals[i*3+k]}b[c*20+15]=s.shade[i];b[c*20+16]=s.joint;b[c*20+17]=kind(s.material)}}
 const figure=program(FIGURE),shadow=program(SHADOW),sign=program(SIGN),body=gl.createVertexArray(),none=gl.createVertexArray();gl.bindVertexArray(body)
 gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());gl.bufferData(gl.ARRAY_BUFFER,data,gl.STATIC_DRAW);gl.enableVertexAttribArray(0);gl.vertexAttribPointer(0,3,gl.FLOAT,false,20,0);gl.enableVertexAttribArray(1);gl.vertexAttribPointer(1,4,gl.BYTE,true,20,12);gl.enableVertexAttribArray(2);gl.vertexAttribPointer(2,2,gl.UNSIGNED_BYTE,false,20,16)
 gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,gl.createBuffer());gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,index,gl.STATIC_DRAW)
 const colors=new Float32Array(27);for(const [n,v] of model.colors)colors.set(v,kind(n)*3)
 const parts=new Float32Array(16*40)
 return{gl,free(){gl.getExtension('WEBGL_lose_context')?.loseContext()},draw(look,night){
  const w=canvas.width,h=canvas.height,{eye,from}=lens(w/h,camera);look.world.forEach((m,i)=>parts.set(m,i*16))
  gl.viewport(0,0,w,h);gl.clearColor(0,0,0,0);gl.depthMask(true);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE_MINUS_SRC_ALPHA)
  gl.disable(gl.DEPTH_TEST);gl.useProgram(shadow.p);gl.bindVertexArray(none);gl.uniformMatrix4fv(shadow.at.eye,false,eye);gl.uniform4f(shadow.at.where,look.x,look.gap,0,0);gl.uniform1f(shadow.at.turn,look.turn);gl.uniform1f(shadow.at.night,night);gl.drawArrays(gl.TRIANGLE_STRIP,0,4)
  gl.enable(gl.DEPTH_TEST);const u=figure.at;gl.useProgram(figure.p);gl.bindVertexArray(body);gl.uniformMatrix4fv(u.eye,false,eye);gl.uniformMatrix4fv(u.part,false,parts);gl.uniform3fv(u.color,colors);gl.uniform3fv(u.from,from);gl.uniform4f(u.lid,...look.lid,0);gl.uniform2f(u.lidLow,...look.lidLow);gl.uniform4f(u.look,...look.eye);gl.uniform1f(u.bend,look.bend);gl.uniform1f(u.glow,look.glow);gl.uniform1f(u.irisJoint,model.by.iris);gl.uniform1f(u.night,night)
  gl.disable(gl.BLEND);gl.uniform1f(u.only,0);gl.drawElements(gl.TRIANGLES,edges-pane,gl.UNSIGNED_INT,0);gl.enable(gl.BLEND);gl.depthMask(false);gl.uniform1f(u.only,1);gl.drawElements(gl.TRIANGLES,pane,gl.UNSIGNED_INT,(edges-pane)*4)
  if(look.signs.length){const n=Math.min(16,look.signs.length),at=new Float32Array(64),how=new Float32Array(64);look.signs.slice(0,n).forEach((s,i)=>{at.set([s.x,s.y,s.z,s.size],i*4);how.set([SIGNS[s.kind],s.turn,s.clear,0],i*4)});gl.useProgram(sign.p);gl.bindVertexArray(none);gl.uniformMatrix4fv(sign.at.eye,false,eye);gl.uniform4fv(sign.at.at,at);gl.uniform4fv(sign.at.how,how);gl.uniform1f(sign.at.night,night);gl.drawArraysInstanced(gl.TRIANGLE_STRIP,0,4,n)}
  gl.depthMask(true)
 }}
}
