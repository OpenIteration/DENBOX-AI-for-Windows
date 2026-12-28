// The renderer: WebGL2, no library, no network. Light is counted linearly, colours are premultiplied where they mix, and only the last step writes sRGB.
// The curve that turns light into colours of the screen is our own. It follows from how a layer fills up with light, keeps middle tones and hues as they are, and is written down in TONE.
import { placeMatrix } from './looks.mjs';
import { apply, cross, determinant, dot, invert, len, linearToSrgb, lookAt, multiply, norm, normalMatrix, perspective, srgbToLinear, sub, unpremultiply } from './math.mjs';
import { topology } from './mesh.mjs';
import { occluders, visible } from './cull.mjs';

export const LIMITS = { lights: 4, shadows: 2, triangles: 4e6, items: 4096, textures: 64, pixels: 16777216, side: 8192, source: 8000 };
export const MODES = ['solid', 'wire', 'depth', 'normals', 'uv', 'mip', 'faces', 'culled'];
// What a user may change in the panel for materials. s holds linear colour, alpha, metal, rough, emitted light and the normal. uv, place and time can be read.
export const SURFACE = `void surface(inout Surface s) {
  // s.color, s.alpha, s.metal, s.rough, s.emit, s.normal
  // example: s.rough = mix(s.rough, 0.9, step(0.5, fract(uv.x * 8.0)));
}`;

const HEAD = '#version 300 es\nprecision highp float;precision highp int;precision highp sampler2DArray;precision highp sampler2DArrayShadow;precision highp samplerCube;\n';
/** Shared with the ray tracer, so both pictures have the same tones. */
export const TONE = `
const float PI=3.14159265359;
// One law for all of it: a layer that counts light fills up, so each further bit finds a little less room, 1 - exp(-x). It bends what is brighter than s towards white, it decides how much colour very bright light loses, and it takes off the thin grey veil that every surface mirrors.
vec3 unveil(vec3 c){const float v=.045;return c-v*(1.-exp(-max(min(c.r,min(c.g,c.b)),0.)/v));}
vec3 tone(vec3 c){c=unveil(c);float p=max(c.r,max(c.g,c.b));const float s=.64;if(p<=s)return c;float q=1.-(1.-s)*exp(-(p-s)/(1.-s));return mix(c*(q/p),vec3(q),1.-exp(-.12*(p-q)));}
vec3 encode(vec3 c){c=clamp(c,0.,1.);return mix(c*12.92,1.055*pow(max(c,vec3(1e-6)),vec3(1./2.4))-.055,step(.0031308,c));}
`;
// Light that passes glass on its way: a ball gathers it to a bright middle with coloured rims inside a pale shade, a flat ring throws a thin coloured arc.
const SPARK = `uniform vec4 uGlass[12];uniform int uGlasses;
vec3 spark(vec3 p,vec3 l,float far_){vec3 m=vec3(1.);for(int i=0;i<uGlasses;i++){vec4 c=uGlass[i*3],e=uGlass[i*3+1];vec3 tint=uGlass[i*3+2].rgb;bool ball=e.w<-.5;vec3 n=ball?l:e.w<.5?vec3(1.,0.,0.):e.w<1.5?vec3(0.,1.,0.):vec3(0.,0.,1.);float k=dot(l,n);if(abs(k)<.05)continue;float t=dot(c.xyz-p,n)/k;if(t<1e-4||t>=far_)continue;float u=length((p+l*t-c.xyz)/e.xyz);if(u>1.5)continue;float away=t/max(e.x,max(e.y,e.z));
 if(ball){float on=smoothstep(.2,.9,away),wide=.05+.03*away;vec3 x=(u-vec3(.27,.33,.4)-.05*away)/wide;m*=1.-c.w*.5*on*smoothstep(1.05,.9,u);m+=c.w*on*tint*(1.5*exp(-x*x)+vec3(1.7,1.6,1.45)*exp(-u*u*22.))/(1.+away*away*.12);}
 else{float wide=.012+.01*away;vec3 x=(u-vec3(.985,1.01,1.035))/wide;m+=c.w*tint*1.1*exp(-x*x)/(1.+away*.15);}}return m;}
`;
// The air in the light of a shaded lamp, along the line of sight up to the first solid thing. It stands still: nothing here depends on time.
const AIR = (H) => H + `uniform sampler2D uZ,uHits;uniform mat4 uInv;uniform vec3 uEye,uFwd;uniform float uCount,uLong,uGain,uReach;uniform vec2 uSize;uniform vec4 uA,uB,uC;out vec4 o;
void main(){vec2 q=gl_FragCoord.xy/uSize;vec4 a=uInv*vec4(q*2.-1.,-1.,1.),b=uInv*vec4(q*2.-1.,1.,1.);vec3 d=normalize(b.xyz/b.w-a.xyz/a.w);float far_=textureLod(uZ,q,0.).a,met=1.;if(uLong>.5){float k=textureLod(uHits,q,0.).a;met=clamp(k/max(uCount,1.),0.,1.);far_/=max(k,1.);}else far_/=max(uCount,1.);if(far_<=0.)far_=1e9;else if(uLong<.5)far_/=max(dot(d,uFwd),.05);
 vec3 w=uA.xyz-uEye;float m=dot(w,d),D=sqrt(max(dot(w,w)-m*m,1e-8)),R=uReach;if(D>R){o=vec4(0.);return;}float half_=sqrt(R*R-D*D),t0=max(m-half_,0.),near_=min(m+half_,far_),all=0.;
 D=max(D,uB.w*.35);float j=fract(52.9829189*fract(dot(floor(gl_FragCoord.xy),vec2(.06711056,.00583715))));vec3 top=uA.xyz-uB.xyz*uB.w*uC.w/sqrt(max(1.-uC.w*uC.w,1e-4));
 // Where only part of a dot is covered, the rest looks past the thing.
 for(int e=0;e<2;e++){float part=e==0?met:1.-met,t1=e==0?near_:m+half_;if(part<.01||t1<=t0)continue;float h0=atan((t0-m)/D),h1=atan((t1-m)/D),sum=0.;for(int i=0;i<28;i++){float t=m+D*tan(mix(h0,h1,(float(i)+j)/28.));vec3 p=uEye+d*t-uA.xyz;float h=dot(p,uB.xyz);if(h<=0.)continue;float c=dot(normalize(p+uA.xyz-top),uB.xyz),r2=dot(p,p);sum+=smoothstep(uC.w,mix(uC.w,1.,.7),c)*(D*D+(t-m)*(t-m))/max(r2,uB.w*uB.w)*smoothstep(0.,uB.w*.1,h)*(1.-smoothstep(R*.55,R,sqrt(r2)));}all+=part*sum/28.*(h1-h0);}
 vec3 c=uC.rgb*all/D*uGain;c/=1.+max(c.r,max(c.g,c.b))*.6;o=vec4(c,max(c.r,max(c.g,c.b)));}`;
const DUST = (H) => [H + `uniform sampler2D uZ,uHits;uniform mat4 uVP;uniform vec3 uEye,uFwd;uniform float uCount,uLong,uGain,uReach,uDot,uMost;uniform vec4 uA,uB,uC;out vec3 col;
float h_(float n){return fract(sin(n*127.1+uMost)*43758.5453);}
void main(){float i=float(gl_VertexID)+1.;vec3 z=uB.xyz,x=normalize(cross(abs(z.y)<.9?vec3(0.,1.,0.):vec3(1.,0.,0.),z)),y=cross(z,x);float h=uReach*.8*pow(h_(i),.7),t=sqrt(max(1.-uC.w*uC.w,1e-4))/max(uC.w,.05),r=(uB.w+h*t)*sqrt(h_(i+.3))*.95,a=6.2831853*h_(i+.6);vec3 p=uA.xyz+z*h+(x*cos(a)+y*sin(a))*r;
 vec4 q=uVP*vec4(p,1.);gl_Position=q;gl_PointSize=1.;col=vec3(0.);if(q.w<=0.||p.y<uDot){gl_Position=vec4(2.,2.,2.,1.);return;}vec2 s=q.xy/q.w*.5+.5;float d=textureLod(uZ,s,0.).a/max(uLong>.5?textureLod(uHits,s,0.).a:uCount,1.),mine=uLong>.5?length(p-uEye):dot(p-uEye,uFwd);if(any(lessThan(s,vec2(0.)))||any(greaterThan(s,vec2(1.)))||d>0.&&d<mine){gl_Position=vec4(2.,2.,2.,1.);return;}
 float big=pow(h_(i+.8),6.),r2=h*h+r*r,px=float(textureSize(uZ,0).y)*(uLong>.5?1.:2.)/800.;gl_PointSize=px*mix(1.3,3.6,big);col=uC.rgb/max(r2,uB.w*uB.w*4.)*uGain*mix(1.,.3,big)*(.35+h_(i+.1))*smoothstep(1.,.6,r/(uB.w+h*t));col/=1.+max(col.r,max(col.g,col.b));}`,
  H + 'in vec3 col;out vec4 o;void main(){vec2 q=gl_PointCoord*2.-1.;float k=max(1.-dot(q,q),0.);vec3 c=col*k;o=vec4(c,max(c.r,max(c.g,c.b)));}'];
const FULL = HEAD + 'out vec2 at;void main(){vec2 q=vec2(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.);at=q*.5+.5;gl_Position=vec4(q,0.,1.);}';
const VERT = HEAD + `layout(location=0) in vec3 aPos;layout(location=1) in vec3 aNor;layout(location=2) in vec2 aUv;
uniform mat4 uVP,uM;uniform mat3 uN;out vec3 vP,vN;out vec2 vUv;invariant gl_Position;
void main(){vec4 p=uM*vec4(aPos,1.);vP=p.xyz;vN=uN*aNor;vUv=aUv;gl_Position=uVP*p;}`;
const FLAT = [HEAD + `layout(location=0) in vec3 aPos;uniform mat4 uVP,uM;uniform float uPull;invariant gl_Position;void main(){gl_Position=uVP*(uM*vec4(aPos,1.));if(uPull!=0.)gl_Position.z-=uPull*gl_Position.w;}`,
  HEAD + 'uniform vec4 uColor;out vec4 o;void main(){o=uColor;}'];
const FACES = [HEAD + `layout(location=0) in vec3 aPos;uniform mat4 uVP,uM;out vec3 vP;flat out int face;void main(){vec4 p=uM*vec4(aPos,1.);vP=p.xyz;face=gl_VertexID/3;gl_Position=uVP*p;}`,
  HEAD + `in vec3 vP;flat in int face;uniform vec3 uEye;out vec4 o;void main(){vec3 n=normalize(cross(dFdx(vP),dFdy(vP)));float h=fract(float(face)*.61803399),l=.55+.45*abs(dot(n,normalize(uEye-vP)));vec3 c=.55+.35*cos(6.28318*(h+vec3(0.,.33,.67)));o=vec4(c*c*l,1.);}`];
const FRAG = (source) => HEAD + TONE + SPARK + `uniform vec2 uFx;
in vec3 vP,vN;in vec2 vUv;out vec4 o;uniform vec4 uPlace;uniform vec2 uPlaceAt;vec2 uv_;
uniform vec3 uEye,uFwd;uniform vec4 uColor,uMat,uEmit,uAmb;uniform int uMode,uLights,uUseMap,uTone;uniform vec2 uRange;uniform float uExposure,uTime;uniform vec4 uL[12];uniform mat4 uSM[3];uniform vec4 uSR[3];
uniform sampler2D uNear;uniform float uClose;uniform sampler2D uMap;uniform samplerCube uEnv,uIrr;uniform sampler2DArrayShadow uShadow;uniform sampler2DArray uHeight;
struct Surface{vec3 color;float alpha,metal,rough;vec3 emit,normal;};
#define uv uv_
#define place vP
#define time uTime
#line 1
${source}
#line 1000
#undef uv
#undef place
#undef time
vec2 disk(int i,float n,float turn){float r=sqrt((float(i)+.5)/n),a=float(i)*2.39996323+turn;return r*vec2(cos(a),sin(a));}
float line(float z,vec4 r){return r.w<.5?z:r.x*r.y/(r.y-z*(r.y-r.x));}
// How much of light k arrives: first how far away the blockers are, then a blur as wide as the half shadow there.
float shadow(int k,vec3 p,vec3 n,vec3 l,float size,float turn){
 vec4 r=uSR[k];float far_=r.w<.5?1.:max(dot(uL[k*3+1].xyz,p-uL[k*3].xyz),r.x);float texel=r.z*far_;
 float bend=min(length(fwidth(n))/max(length(fwidth(p)),1e-9)*texel,.6),lift=texel*(.75+.9*(1.-max(dot(n,l),0.))+bend*6.);vec4 q=uSM[k]*vec4(p+n*lift,1.);vec3 c=q.xyz/q.w*.5+.5;if(q.w<=0.||c.x<=0.||c.y<=0.||c.x>=1.||c.y>=1.||c.z>=1.)return 1.;

 vec3 t1=normalize(cross(n,abs(n.y)<.9?vec3(0.,1.,0.):vec3(1.,0.,0.))),t2=cross(n,t1);float step_=texel*4.;vec4 q1=uSM[k]*vec4(p+n*lift+t1*step_,1.),q2=uSM[k]*vec4(p+n*lift+t2*step_,1.);vec3 c1=q1.xyz/q1.w*.5+.5-c,c2=q2.xyz/q2.w*.5+.5-c;
 float det=c1.x*c2.y-c1.y*c2.x;vec2 lean=abs(det)>1e-12?vec2(c1.z*c2.y-c2.z*c1.y,c2.z*c1.x-c1.z*c2.x)/det:vec2(0.);lean=clamp(lean,vec2(-4.),vec2(4.));
 float here=line(c.z,r),span=r.w<.5?r.y-r.x:1.,wide=r.w<.5?size*(r.y-r.x)*.35/(r.z*2048.):size*.5/(r.z*2048.*r.x)*.5;wide=clamp(wide,.0022,.05);
 float sum=0.,n0=0.;for(int i=0;i<20;i++){vec2 d=i<5?disk(i,5.,turn)*min(wide,.0016):disk(i-5,15.,turn)*wide;float z=line(texture(uHeight,vec3(c.xy+d,float(k))).r,r);if(z<line(min(c.z+dot(lean,d),1.),r)-texel*.15){sum+=z;n0+=1.;}}
 if(n0<.5)return 1.;float block=sum/n0,gap=max(here-block,0.);
 float blur=r.w<.5?size*gap*span/(r.z*2048.):size*gap/max(block,1e-4)/(here*r.z*2048.);blur=clamp(blur,2.6/2048.,.05);
 float lit=0.;for(int i=0;i<32;i++){vec2 d=disk(i,32.,turn)*blur;lit+=texture(uShadow,vec4(c.xy+d,float(k),c.z+dot(lean,d)-.000004));}return lit/32.;}
// The sky that is hidden by things nearby, read from a height map seen from above.
float open_(vec3 p,vec3 n,float turn){vec4 r=uSR[2];float up=smoothstep(.65,.93,n.y);if(r.z<=0.||up<=0.)return 1.;float hide=0.,wide=uAmb.w;p+=n*r.z*2.5;vec2 away=n.xz;float stand=length(away),all=0.;away/=max(stand,1e-4);vec3 c=(uSM[2]*vec4(p,1.)).xyz*.5+.5;vec2 e_=abs(c.xy-.5);float in_=1.-smoothstep(.46,.5,max(e_.x,e_.y));if(in_<=0.)return 1.;
 for(int i=0;i<32;i++){vec2 d=disk(i,32.,turn);float k=mix(1.,clamp(dot(normalize(d),away)*2.,0.,1.),stand);all+=k;float h=(c.z-texture(uHeight,vec3(c.xy+vec2(d.x,-d.y)*wide/(r.z*2048.),2.)).r)*(r.y-r.x)-r.z*3.;h-=clamp(-dot(n.xz,d)*wide*1.15/max(n.y,.02),0.,wide*9.);float e=h/(length(d)*wide+1e-5);hide+=k*clamp(e/(1.+e*.6),0.,1.)*(1.-.5*length(d))/(1.+1.4*h*h/(wide*wide));}
 // Something right above, such as the lifted corner of a sheet, takes nearly all of the sky.
 float roof=0.;if(n.y>.3)for(int i=0;i<16;i++){vec2 d=disk(i,16.,0.)*wide*.09;float h=(c.z-texture(uHeight,vec3(c.xy+vec2(d.x,-d.y)/(r.z*2048.),2.)).r)*(r.y-r.x)-r.z*3.;roof+=smoothstep(0.,r.z*4.,h)/(1.+2.*h*h/(wide*wide))/16.;}
 return 1.-min(max(hide/max(all,1.)*1.35,roof*.85),.88)*in_*up;}
// The small picture of what is close together, read only where it shows the same surface.
vec3 close_(vec3 p){if(uClose<=0.)return vec3(1.);float far_=dot(p-uEye,uFwd);vec2 q=gl_FragCoord.xy*uClose-.5,f=fract(q);ivec2 b=ivec2(floor(q)),m=textureSize(uNear,0)-1;vec4 s=vec4(0.);float slack=far_*.004+fwidth(far_)*2.;for(int i=0;i<4;i++){ivec2 d=ivec2(i&1,i>>1);vec4 t=texelFetch(uNear,clamp(b+d,ivec2(0),m),0);vec2 g=mix(1.-f,f,vec2(d));float w=(g.x*g.y+.01)*max(1.-abs(t.a-far_)/slack,0.);s+=vec4(t.rgb,1.)*w;}return s.a>.005?s.rgb/s.a:vec3(1.);}
// Light that comes back from pale neighbours keeps their corners from turning grey.
vec3 again(float o,vec3 c){return max(vec3(o),((o*(2.0404*c-.3324)-(4.7951*c-.6417))*o+(2.7552*c+.6903))*o);}
float ggx(float nh,float a){float a2=a*a,d=nh*nh*(a2-1.)+1.;return a2/(PI*d*d);}
float smith(float nv,float nl,float a){float a2=a*a;return .5/max(nl*sqrt(nv*nv*(1.-a2)+a2)+nv*sqrt(nl*nl*(1.-a2)+a2),1e-5);}
// Brushed metal: narrow along the lines, wide across them.
float brushed(vec3 h,vec3 n,vec3 x,vec3 y,float a,float b){float p=dot(h,x)/a,q=dot(h,y)/b,z=dot(h,n),d=p*p+q*q+z*z;return 1./(PI*a*b*d*d);}
vec2 brdf(float r,float nv){vec4 c=r*vec4(-1.,-.0275,-.572,.022)+vec4(1.,.0425,1.04,-.04);float a=min(c.x*c.x,exp2(-9.28*nv))*c.x+c.y;return vec2(-1.04,1.04)*a+c.zw;}
// The way of light through a solid body: into it, out at the far side (round or flat, as the surface bends here), and on to the floor or into the room.
vec3 far_(vec3 d,vec3 p,float rough,float away,out bool inside){float t=d.y<-.01&&uFloorBox.z>uFloorBox.x?min((uFloor.w-p.y)/d.y,away):away;vec4 q=uVP*vec4(p+d*max(t,0.),1.);vec2 a=q.xy/max(q.w,1e-4)*.5+.5;vec2 e=min(a,1.-a);float w=q.w>0.?smoothstep(0.,.09,min(e.x,e.y)):0.;inside=w>0.;return vec3(clamp(a,0.,1.),w);}
// How blurred things behind rough glass are: a part of the picture's height, so a larger picture looks the same.
float frost_(float rough){return max(rough*7.+log2(uTall/800.)*smoothstep(0.,.25,rough),0.);}
vec4 bent(vec3 v,vec3 n,float ior,float rough,float round_){vec3 t=refract(-v,n,1./ior),p,d;float c=max(-dot(t,n),.05);if(round_>0.){float R=round_,L=2.*R*c;p=vP+t*L;vec3 m=normalize(n*R+t*L);d=refract(t,-m,ior);if(dot(d,d)<.5)d=reflect(t,-m);}else{p=vP+t*min(uThick/c,uThick*3.);d=-v;}
 bool in_;vec3 a=far_(d,p,rough,uThick*8.,in_);if(a.z>=1.)return textureLod(uBehind,a.xy,frost_(rough));
 vec3 room=textureLod(uEnv,d,rough*uAmbMips).rgb*uAmb.rgb;if(d.y<0.&&uFloorBox.z>uFloorBox.x){vec2 h=p.xz+d.xz*((uFloor.w-p.y)/min(d.y,-.001)),k=min(h-uFloorBox.xy,uFloorBox.zw-h);vec3 table=uFloor.rgb*(uFloorSun+textureLod(uIrr,vec3(0.,1.,0.),0.).rgb*uAmb.rgb);room=mix(room,table,smoothstep(0.,.04*(uFloorBox.z-uFloorBox.x),min(k.x,k.y))*smoothstep(0.,.08,-d.y));}
 room*=uExposure;if(uTone>0)room=tone(room);vec4 out_=vec4(room,1.);return in_?mix(out_,textureLod(uBehind,a.xy,frost_(rough)),a.z):out_;}
vec3 level(float l){float k=floor(clamp(l,0.,7.)+.5);return k<1.?vec3(.9,.2,.16):k<2.?vec3(.93,.55,.12):k<3.?vec3(.86,.82,.2):k<4.?vec3(.25,.7,.3):k<5.?vec3(.12,.62,.72):k<6.?vec3(.2,.35,.85):k<7.?vec3(.5,.28,.8):vec3(.75,.75,.78);}
void main(){
 uv_=vec2(dot(uPlace.xz,vUv),dot(uPlace.yw,vUv))+uPlaceAt;
 vec3 v=normalize(uEye-vP),g=normalize(vN);if(!gl_FrontFacing)g=-g;
 vec4 t=vec4(1.);float lod=0.;if(uUseMap>0){if(uMode==5)lod=texture(uBehind,vec2(uv_.x,1.-uv_.y)).r*255./16.;t=texture(uMap,vec2(uv_.x,1.-uv_.y));if(t.a>0.)t.rgb/=t.a;}
 Surface s=Surface(uColor.rgb*t.rgb,uColor.a*t.a,uMat.x,uMat.y,uEmit.rgb,g);surface(s);
 vec3 base=clamp(s.color,0.,1.),n=normalize(s.normal);float alpha=clamp(s.alpha,0.,1.),metal=clamp(s.metal,0.,1.),rough=clamp(s.rough,.03,1.);if(any(isnan(n)))n=g;
 if(uMode==2){float z=dot(vP-uEye,uFwd);o=vec4(vec3(clamp((z-uRange.x)/(uRange.y-uRange.x),0.,1.)),1.);return;}
 if(uMode==3){o=vec4(pow(n*.5+.5,vec3(2.2)),1.);return;}
 if(uMode==4){vec2 q=fract(uv_);float k=mod(floor(uv_.x*8.)+floor(uv_.y*8.),2.);o=vec4(vec3(q,.15)*mix(.6,1.,k),1.);return;}
 if(uMode==5){o=vec4(uUseMap>0?level(lod)*mix(.45,1.,dot(t.rgb,vec3(.333))):vec3(.18),1.);return;}
 if(uMode==9){o=vec4(base,1.)*alpha;return;}
 {vec3 x=dFdx(n),y=dFdy(n);float w=min((dot(x,x)+dot(y,y))*.25,.18);rough=sqrt(sqrt(rough*rough*rough*rough+w*w));} // a bend within one dot spreads the highlight instead of making it sparkle
 float nv=max(dot(n,v),1e-3),a=rough*rough,turn=6.2831853*fract(52.9829189*fract(dot(floor(gl_FragCoord.xy),vec2(.06711056,.00583715))));
 float ior=uMat.z,f=(ior-1.)/(ior+1.);vec3 f0=mix(vec3(f*f),base,metal),dif=base*(1.-metal);bool clear_=alpha<.999&&uMat.w>.5;
 vec3 along=vec3(0.),across=vec3(0.);float line_=uFx.x,thin_=uFx.y;if(line_>0.){vec3 px=dFdx(vP),py=dFdy(vP);vec2 ux=dFdx(vUv),uy=dFdy(vUv);along=px*uy.y-py*ux.y;along-=n*dot(along,n);float k=length(along);if(k>1e-12&&(abs(ux.x*uy.y-ux.y*uy.x)>1e-14)){along/=k;across=cross(n,along);}else line_=0.;}
 vec3 body=vec3(0.),shine=vec3(0.),near_=close_(vP),pool=vec3(0.);bool over=vP.x>uFloorBox.x&&vP.x<uFloorBox.z&&vP.z>uFloorBox.y&&vP.z<uFloorBox.w&&vP.y>uFloor.w+1e-4;
 for(int k=0;k<uLights;k++){vec4 A=uL[k*3],B=uL[k*3+1],C=uL[k*3+2];vec3 d=A.w<.5?-B.xyz:A.xyz-vP;float r=length(d);vec3 l=d/r;float fall=A.w<.5?1.:1./max(r*r,B.w*B.w);if(A.w>1.5)fall*=smoothstep(C.w,mix(C.w,1.,.35),dot(-l,B.xyz));
  if(A.w>.5&&over){vec3 q=A.xyz-vec3(vP.x,uFloor.w,vP.z);float h=vP.y-uFloor.w,r2=dot(q,q),c=max(q.y,0.)/sqrt(r2),w=A.w>1.5?smoothstep(C.w,mix(C.w,1.,.35),dot(-q/sqrt(r2),B.xyz)):1.;pool+=C.rgb*w*c/max(r2+h*h,B.w*B.w);} // the lamp light that the table below gives back
  float nl=dot(n,l);vec3 e=C.rgb*fall;if(uGlasses>0&&k<2&&!clear_)e*=spark(vP,l,A.w<.5?1e9:r);if(max(e.r,max(e.g,e.b))<1e-5)continue;
  float lit=k<2&&uSR[k].z>0.?(nl>0.||clear_||thin_>0.?shadow(k,vP,nl>0.?g:-g,l,B.w,turn)*(nl<=0.?1.:k==0?near_.g:near_.b):0.):1.;
  if(clear_&&nl<0.)body+=e*lit*dif/PI*-nl*.75;
  if(thin_>0.&&nl<0.&&!clear_)body+=e*lit*dif*mix(vec3(1.,.93,.8),base,.4)/PI*-nl*.5*thin_; // a sheet with the light behind it
  if(nl<=0.)continue;
  vec3 h=normalize(l+v);float nh=max(dot(n,h),0.),vh=max(dot(v,h),0.),w=min(1.,a+(A.w<.5?B.w:B.w/r)*.15),kn=a/w;vec3 F=f0+(1.-f0)*pow(1.-vh,5.);
  body+=e*lit*nl*dif/PI*(1.-F)*(1.-.5*thin_);float D=ggx(nh,w)*kn*kn;if(line_>0.){float p=a*(1.-.75*line_),q=min(1.,a*(1.+1.5*line_)+.1*line_),wide_=w-a,p2=min(1.,p+wide_),q2=min(1.,q+wide_);D=brushed(h,n,along,across,p2,q2)*p*q/(p2*q2);}shine+=min(e*lit*nl*D*smith(nv,nl,a)*F,vec3(24.));}
 // Where the table is in shade it gives less back: looked up at a few places below and in front of here.
 float sunny=1.;if(max(uFloorSun.r,uFloorSun.g)>0.&&uFloorBox.z>uFloorBox.x&&vP.y>uFloor.w){float h=max(vP.y-uFloor.w,uAmb.w*.15),all=0.,sum=0.;for(int k=0;k<2;k++){if(k>=uLights||uL[k*3].w>.5||uSR[k].z<=0.)continue;float e=dot(uL[k*3+2].rgb,vec3(.33))*max(-uL[k*3+1].y,0.);for(int i=0;i<8;i++){vec2 q=clamp(vP.xz+n.xz*h*.7+disk(i,8.,turn)*h*1.4,uFloorBox.xy,uFloorBox.zw);vec3 c=(uSM[k]*vec4(q.x,uFloor.w,q.y,1.)).xyz*.5+.5;sum+=e*(any(lessThan(c.xy,vec2(0.)))||any(greaterThan(c.xy,vec2(1.)))?1.:texture(uShadow,vec4(c.xy,float(k),min(c.z,1.)-uSR[k].z*4./uSR[k].y)));all+=e;}}if(all>0.)sunny=sum/all;}
 // What lies right below may have another colour than the table: a white base, a rug, paper. Seen from above, the farther down the more blurred.
 vec3 lies=uFloor.rgb;if(uGround>0.&&n.y<.9){float R=clamp(vP.y-uFloor.w,uAmb.w*.15,uAmb.w*2.),span=uSR[2].y-uSR[2].x,dots=1./(uSR[2].z*2048.)*128.;vec3 side=vec3(n.x,0.,n.z);vec4 sum=vec4(0.);
  for(int i=0;i<9;i++){vec2 e=disk(i,9.,turn)*R*1.1;vec3 q=vP+side*(R*.6+uSR[2].z*6.)+vec3(e.x,0.,e.y);vec3 c=(uSM[2]*vec4(q,1.)).xyz*.5+.5;if(any(lessThan(c.xy,vec2(0.)))||any(greaterThan(c.xy,vec2(1.)))){sum+=vec4(uFloor.rgb,1.);continue;}
   float lower=smoothstep(-R*.12,R*.12,(textureLod(uHeight,vec3(c.xy,2.),0.).r-c.z)*span);vec4 k=textureLod(uBelow,c.xy,clamp(log2(max(R*dots*.5,1.)),1.,6.));sum+=vec4(mix(uFloor.rgb,k.rgb/max(k.a,.01),min(k.a*4.,1.)),1.)*mix(.12,1.,lower);}lies=sum.rgb/sum.a;}
 vec3 below=lies*(uFloorSun*sunny+pool/PI+textureLod(uIrr,vec3(0.,1.,0.),0.).rgb*uAmb.rgb);float sky_=uClose>0.&&uAmbMips>0.?1.:open_(vP,g,turn);if(uClose<=0.){vec2 side=mod(floor(gl_FragCoord.xy),2.)-.5;sky_=clamp(sky_-dFdx(sky_)*side.x-dFdy(sky_)*side.y,0.,1.);}float open=min(sky_,near_.r); // the mean of four dots takes most of the grain away
 vec2 ab=brdf(rough,nv);vec3 F=f0*ab.x+ab.y,bent_=n;if(line_>0.){vec3 q=cross(cross(across,v),across);if(dot(q,q)>1e-6)bent_=normalize(mix(n,normalize(q)*sign(dot(q,n)+1e-6),.55*line_));}vec3 r=reflect(-v,bent_);float up_=max(vP.y-uFloor.w,0.),wide_=.5*min(uFloorBox.z-uFloorBox.x,uFloorBox.w-uFloorBox.y),from_=1.-up_/sqrt(up_*up_+wide_*wide_+1e-9); // the higher above the table, the less it gives

 if(thin_>0.)body+=dif*mix(vec3(1.,.93,.8),base,.4)*.5*thin_*(textureLod(uIrr,-n,0.).rgb*uAmb.rgb+below*(.5+.5*n.y)*from_)*mix(open,1.,.4);
 body+=dif*(1.-.5*thin_)*(1.-F)*(max(textureLod(uIrr,n,0.).rgb*uAmb.rgb-(uFloorBox.z>uFloorBox.x?textureLod(uIrr,vec3(0.,-1.,0.),0.).rgb*uAmb.rgb*(.5-.5*n.y)*from_*1.:vec3(0.)),vec3(0.))*again(open,dif*uNext)+below*(.5-.5*n.y)*mix(open,1.,.5)*from_);float so=clamp(pow(nv+open,exp2(-16.*rough-1.))-1.+open,0.,1.);
 vec3 mirror=textureLod(uEnv,r,rough*uAmbMips).rgb*uAmb.rgb*mix(so,1.,.12)+(1.-so)*.88*metal*f0*f0*(textureLod(uIrr,r,0.).rgb*uAmb.rgb+below*.4)*.9; // where metal faces metal, the light has met it twice
 if(uFloorBox.z>uFloorBox.x&&r.y<.02+rough*.2&&vP.y>uFloor.w-1e-4){float away=(vP.y-uFloor.w)/max(-r.y,.02);vec2 q=vP.xz+r.xz*away;float e=.04+rough*.4+away*.3,side=smoothstep(-e,e,q.x-uFloorBox.x)*smoothstep(-e,e,uFloorBox.z-q.x)*smoothstep(-e,e,q.y-uFloorBox.y)*smoothstep(-e,e,uFloorBox.w-q.y);vec3 ground=below*mix(open,1.,.85);
  if(uFloorPic>0){vec4 w=uVP*vec4(q.x,uFloor.w,q.y,1.);vec2 a=w.xy/max(w.w,1e-4)*.5+.5,b=min(a,1.-a);if(w.w>0.){float far_=length(vec3(r.x,r.y,r.z)*away),dots=length(vec3(uVP[0].y,uVP[1].y,uVP[2].y))*.5*float(textureSize(uBehind,0).y)/w.w;vec4 k=textureLod(uBehind,a,clamp(log2(1.+far_*rough*rough*4.5*dots),rough*2.,8.));ground=mix(ground,k.rgb/max(k.a,.05)/max(uExposure,1e-3),smoothstep(-1.6*rough*step(.12,rough),.08+.2*rough,min(b.x,b.y))*smoothstep(.2,.9,k.a));}}
  mirror=mix(mirror,ground,side*smoothstep(-.02-rough*.2,.05+rough*.5,-r.y));} // the table in the reflection
 if(clear_){ // the cut edge of glass splits light a little: thin bands that depend on the angle, only at the rim
  float rim=pow(1.-nv,2.6);if(uThick>0.){float round_=clamp(length(fwidth(n))/max(length(fwidth(vP)),1e-9)*uThick*1.4,0.,1.);rim*=round_;vec3 two=2.*F/(1.+F);F=mix(two,F,round_);} // a flat pane has no such edge, and mirrors at both of its sides
  vec3 band=.5+.5*cos(6.2831853*(nv*2.1*vec3(1.,1.18,1.42)+vec3(.02,.36,.66)));F+=rim*band*.55;alpha=clamp(alpha+(1.-alpha)*rim*.45,0.,1.);}
 if(clear_&&uUseMap>0)F*=mix(vec3(1.),base/max(max(base.r,max(base.g,base.b)),.05),.8)*.62;
 shine+=mirror*F;
 vec3 c=body*alpha+shine+s.emit;float cover=clear_?clamp(alpha+(1.-alpha)*max(F.r,max(F.g,F.b))*.6,0.,1.):alpha;if(!clear_)c=(body+shine+s.emit)*alpha;
 if(clear_&&uThick>0.){ // a solid piece of glass: the picture behind it, each colour bent a little differently
  float wide=.014+.02*pow(1.-nv,2.),bend_=length(fwidth(n))/max(length(fwidth(vP)),1e-9),R=bend_*uThick>.7?1./bend_:0.;if(R>0.)R=clamp(R,uThick*.3,uThick*.75);vec4 q=bent(v,n,ior,rough,R);vec3 b=vec3(bent(v,n,ior-wide,rough,R).r,q.g,bent(v,n,ior+wide,rough,R).b);vec3 pass=(1.-alpha)*(1.-clamp(F,0.,1.))*pow(max(base,vec3(1e-4)),vec3(2.2));
  c=(body*alpha+shine+s.emit)*uExposure;if(uTone>0)c=tone(c);o=vec4(max(c,vec3(0.))+b*pass,max(q.a,cover));return;}
 c*=uExposure;if(uTone>0)c=tone(c);if(uMode==7&&!gl_FrontFacing)c=mix(c,vec3(.7,.05,.35),.75);
 o=vec4(max(c,vec3(0.)),cover);
}`.replace('uniform vec4 uL[12]', 'uniform float uAmbMips,uThick,uNext,uGround;uniform sampler2D uBelow;uniform vec4 uFloor,uFloorBox;uniform vec3 uFloorSun;uniform int uFloorPic;uniform sampler2D uBehind;uniform float uTall;uniform mat4 uVP;uniform vec2 uScreen;uniform vec4 uPane;uniform vec4 uL[12]');
// What lies in front, small: its normal here, its distance in the depth picture.
const NEAR = HEAD + 'in vec3 vP,vN;in vec2 vUv;out vec4 o;void main(){vec3 n=normalize(vN);if(!gl_FrontFacing)n=-n;if(any(isnan(n)))n=vec3(0.,1.,0.);o=vec4(n*.5+.5,1.);}';
// Where things come close to each other: how much of the sky they hide (red) and whether something just in front stands in the way of a light (green and blue, for the two lights with shadows). Alpha is the distance.
const CLOSE = HEAD + `uniform highp sampler2DArray uFar;uniform samplerCube uEnv;uniform mat4 uSkyM[24];uniform vec4 uSkyD[24];uniform float uDot;uniform sampler2D uZ,uN;uniform mat4 uInv,uVP;uniform vec3 uEye,uFwd;uniform float uWide,uReach,uPart;uniform vec4 uL[6];uniform int uLights;out vec4 o;
vec3 at_(vec2 q,float z){vec4 p=uInv*vec4(vec3(q,z)*2.-1.,1.);return p.xyz/p.w;}
void main(){ivec2 c=ivec2(gl_FragCoord.xy);vec2 size=vec2(textureSize(uZ,0)),q=gl_FragCoord.xy/size;float z=texelFetch(uZ,c,0).r;if(z>=1.){o=vec4(1.,1.,1.,6e4);return;}
 vec3 p=at_(q,z),n=normalize(texelFetch(uN,c,0).xyz*2.-1.);float far_=dot(p-uEye,uFwd);vec4 k=uVP*vec4(p,1.);vec2 e=vec2(length(vec3(uVP[0].x,uVP[1].x,uVP[2].x)),length(vec3(uVP[0].y,uVP[1].y,uVP[2].y)))*.5/k.w;
 float turn=6.2831853*fract(52.9829189*fract(dot(floor(gl_FragCoord.xy),vec2(.06711056,.00583715)))),hide=0.,pix=1./(e.y*size.y);float wide=min(uWide,.25*uPart/e.y);p+=n*pix*.6;
 vec2 two=vec2(0.);for(int i=0;i<22;i++){bool tight=i<9;float reach=tight?min(wide,uWide*.2):wide,u=tight?(float(i)+.5)/9.:(float(i)-8.5)/13.,a=float(i)*2.39996323+turn;vec2 d=vec2(cos(a),sin(a))*u*reach*e;if(length(d*size)<1.)d=normalize(d)/size*1.2;vec2 h=q+d;if(any(lessThan(h,vec2(0.)))||any(greaterThan(h,vec2(1.))))continue;float y=textureLod(uZ,h,0.).r;if(y>=1.)continue;vec3 v=at_(h,y)-p;float l=dot(v,v),m=max(dot(v,n)-pix*.5-.02*sqrt(l),0.),f=max(1.-l/(reach*reach*(tight?6.:1.)),0.)*m/sqrt(l+1e-12);if(tight)two.x+=f/9.;else two.y+=f/13.;}two*=vec2(2.1,3.6);hide=max(two.x,two.y)+.35*min(two.x,two.y);
 // How much of the light of the surroundings gets here past everything else, from 24 parts of the sky.
 if(uDot>0.){float whole=0.,sum=0.;vec3 w=p+n*uDot*1.6;for(int i=0;i<24;i++){vec4 d=uSkyD[i];float k=dot(n,d.xyz);if(k<=.03)continue;k*=dot(textureLod(uEnv,d.xyz,4.).rgb,vec3(.2126,.7152,.0722))+1e-4;whole+=k;float a=turn+float(i)*2.4,j=sqrt(fract(turn*.159155+float(i)*.6180339));vec3 x=vec3(uSkyM[i][0].x,uSkyM[i][1].x,uSkyM[i][2].x),y=vec3(uSkyM[i][0].y,uSkyM[i][1].y,uSkyM[i][2].y);float R=1./length(x);x*=R;y*=R;vec3 side=(x*cos(a)+y*sin(a))*j,o_=w+d.xyz*uDot*.8,c=(uSkyM[i]*vec4(o_,1.)).xyz*.5+.5;
   // Each picture stands for a wide part of the sky, so every dot asks for its own slanted ray in that part: four looks at growing distances, and a thing counts at the look that fits how far away it is. The steps to the side stay on the surface.
   vec3 flat_=side-d.xyz*clamp(dot(side,n)/max(dot(n,d.xyz),.15),-3.,3.),go=vec3(uSkyM[i]*vec4(flat_,0.))*.5;float free_=1.,t=R;for(int q=0;q<4;q++){vec3 c1=c+go*max(t*.2,uDot);if(all(greaterThan(c1,vec3(0.)))&&all(lessThan(c1.xy,vec2(1.)))){float gap=(c1.z-textureLod(uFar,vec3(c1.xy,float(i)),0.).r)*2.*R;if(gap>(q==3?uDot*1.5:t*.45)&&(q==0||gap<=t*2.2)&&c1.z-1.<gap*.5/R-1e-5){free_=0.;break;}}t*=.37;}sum+=k*free_;}
  if(whole>0.)hide=1.-min(1.-hide,sum/whole);}
 vec2 lit=vec2(1.);for(int j=0;j<2;j++){if(j>=uLights)break;vec4 A=uL[j*3],B=uL[j*3+1];if(uL[j*3+2].w<-1.5)continue;vec3 l=A.w<.5?-B.xyz:normalize(A.xyz-p);if(dot(n,l)<.01)continue;float s=fract(turn*.6180339+float(j)*.5),best=0.;
  for(int i=0;i<16;i++){float t=(float(i)+.35+s*.65)/16.;t*=t;vec3 w=p+l*(t*uReach+pix*.8);vec4 g=uVP*vec4(w,1.);vec2 h=g.xy/g.w*.5+.5;if(g.w<=0.||any(lessThan(h,vec2(0.)))||any(greaterThan(h,vec2(1.))))break;float y=textureLod(uZ,h,0.).r;if(y>=1.)continue;float back=g.w-dot(at_(h,y)-uEye,uFwd);if(back>pix*.7+t*uReach*.04&&back<uReach*.35+pix*2.)best=max(best,1.-t*t);}
  if(j==0)lit.x=1.-best;else lit.y=1.-best;}
 o=vec4(clamp(1.-hide,.04,1.),lit,far_);}`;
const CALM = HEAD + `uniform sampler2D uImg,uN;uniform ivec2 uWay;out vec4 o;void main(){ivec2 p=ivec2(gl_FragCoord.xy),m=textureSize(uImg,0)-1;vec4 c=texelFetch(uImg,p,0);vec3 n=texelFetch(uN,p,0).xyz*2.-1.,s=c.rgb;float k=1.;if(c.a>5e4){o=c;return;}
 float slope=(texelFetch(uImg,clamp(p+uWay,ivec2(0),m),0).a-texelFetch(uImg,clamp(p-uWay,ivec2(0),m),0).a)*.5;if(abs(slope)>c.a*.02)slope=0.;
 for(int i=-4;i<5;i++){if(i==0)continue;ivec2 q=clamp(p+uWay*i,ivec2(0),m);vec4 t=texelFetch(uImg,q,0);vec3 h=texelFetch(uN,q,0).xyz*2.-1.;float w=exp(-float(i*i)*.07)*exp(-abs(t.a-c.a-slope*float(i))/(c.a*.0025+1e-6))*pow(max(dot(n,h),0.),12.);s+=t.rgb*w;k+=w;}o=vec4(s/k,c.a);}`;
const SKY = [HEAD + 'uniform mat4 uInv;out vec3 way;void main(){vec2 q=vec2(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.);vec4 a=uInv*vec4(q,1.,1.);way=a.xyz/a.w;gl_Position=vec4(q,1.,1.);}',
  HEAD + TONE + 'in vec3 way;uniform samplerCube uEnv;uniform float uLod,uExposure,uGain;uniform int uTone;out vec4 o;void main(){vec3 c=textureLod(uEnv,normalize(way),uLod).rgb*uExposure*uGain;if(uTone>0)c=tone(c);o=vec4(c,1.);}'];
const FACE = 'vec3 way(int f,vec2 q){return normalize(f==0?vec3(1.,-q.y,-q.x):f==1?vec3(-1.,-q.y,q.x):f==2?vec3(q.x,1.,q.y):f==3?vec3(q.x,-1.,-q.y):f==4?vec3(q.x,-q.y,1.):vec3(-q.x,-q.y,-1.));}\n';
// A quiet studio: warm paper walls, a wide soft box over the left shoulder, a narrow one at the right, a dim floor.
const STUDIO = HEAD + FACE + `uniform int uFace;uniform float uSize;uniform vec3 uTop,uSide,uLow;out vec4 o;
float box(vec3 d,vec3 c,vec2 half_,float soft){vec3 z=normalize(c),x=normalize(cross(vec3(0.,1.,0.),z)),y=cross(z,x);float k=dot(d,z);if(k<=0.)return 0.;vec2 q=abs(vec2(dot(d,x),dot(d,y))/k)-half_;return (1.-smoothstep(-soft,soft,q.x))*(1.-smoothstep(-soft,soft,q.y));}
void main(){vec3 d=way(uFace,gl_FragCoord.xy/uSize*2.-1.);vec3 c=mix(uSide,uTop,smoothstep(0.,.85,d.y));c=mix(c,uLow,smoothstep(.06,-.35,d.y));
c+=vec3(1.,.95,.87)*5.2*box(d,vec3(-.72,.78,.42),vec2(.5,.34),.05);c+=vec3(.82,.9,1.)*2.6*box(d,vec3(.95,.3,-.1),vec2(.1,.6),.04);c+=vec3(1.,.9,.78)*1.1*box(d,vec3(-.2,.35,-1.),vec2(.9,.06),.05);o=vec4(c,1.);}`;
const FILTER = HEAD + FACE + `uniform samplerCube uEnv;uniform int uFace;uniform float uSize,uRough,uSource;out vec4 o;
void main(){vec3 n=way(uFace,gl_FragCoord.xy/uSize*2.-1.);if(uRough==0.){o=vec4(textureLod(uEnv,n,0.).rgb,1.);return;}
vec3 x=normalize(cross(abs(n.y)<.9?vec3(0.,1.,0.):vec3(1.,0.,0.),n)),y=cross(n,x),sum=vec3(0.);float w=0.,a=uRough*uRough;const int N=96;
for(int i=0;i<N;i++){float u=(float(i)+.5)/float(N),p=float(i)*2.39996323;
 if(uRough<0.){float r=sqrt(u);vec3 l=x*r*cos(p)+y*r*sin(p)+n*sqrt(1.-u);sum+=textureLod(uEnv,l,max(log2(uSource)-3.6,0.)).rgb;w+=1.;}
 else{float c=sqrt((1.-u)/(1.+(a*a-1.)*u)),s=sqrt(1.-c*c);vec3 h=x*s*cos(p)+y*s*sin(p)+n*c,l=reflect(-n,h);float nl=dot(n,l);if(nl>0.){float d=c*c*(a*a-1.)+1.,pdf=a*a/(3.14159*d*d)*.25;float lod=max(.5*log2(6.*uSource*uSource/(float(N)*pdf*4.*3.14159))+.5,0.);sum+=textureLod(uEnv,l,lod).rgb*nl;w+=nl;}}}
o=vec4(sum/w,1.);}`;
const GLOW = [HEAD + 'uniform mat4 uVP;uniform vec3 uAt,uX,uY;out vec2 q;void main(){q=vec2(gl_VertexID&1,gl_VertexID>>1)*2.-1.;gl_Position=uVP*vec4(uAt+uX*q.x+uY*q.y,1.);}',
  HEAD + 'in vec2 q;uniform vec3 uColor;out vec4 o;void main(){float r=length(q),k=max(1.-r,0.);k*=k*k;vec3 c=uColor*k;o=vec4(c,max(c.r,max(c.g,c.b)));}'];
// Lines are drawn as thin rectangles because a line of the graphics chip is always one dot wide. Points are round.
const LINE = [HEAD + `layout(location=0) in vec3 aA;layout(location=1) in vec3 aB;uniform mat4 uVP;uniform vec2 uSize;uniform float uWide,uPull;out float side;
void main(){vec4 a=uVP*vec4(aA,1.),b=uVP*vec4(aB,1.);float n=1e-4;if(a.w<n&&b.w<n){gl_Position=vec4(2.,2.,2.,1.);return;}if(a.w<n)a=mix(b,a,(b.w-n)/(b.w-a.w));if(b.w<n)b=mix(a,b,(a.w-n)/(a.w-b.w));
vec2 d=(b.xy/b.w-a.xy/a.w)*uSize;d=length(d)>1e-6?normalize(d):vec2(1.,0.);side=float(gl_VertexID&1)*2.-1.;vec4 p=(gl_VertexID>>1)==0?a:b;p.xy+=vec2(-d.y,d.x)*side*(uWide+1.)/uSize*p.w;side*=uWide+1.;p.z-=uPull*p.w;gl_Position=p;}`,
  HEAD + 'in float side;uniform vec4 uColor;uniform float uWide;out vec4 o;void main(){o=uColor*clamp(uWide*.5+.5-abs(side)*.5+.5,0.,1.);}'];
const POINT = [HEAD + 'layout(location=0) in vec3 aPos;layout(location=1) in vec4 aCol;uniform mat4 uVP,uM;uniform float uPx,uWorld,uMax;uniform vec4 uTint;out vec3 c;void main(){gl_Position=uVP*(uM*vec4(aPos,1.));gl_PointSize=clamp(uWorld>0.?uWorld*uPx/max(gl_Position.w,1e-4):uPx,1.,uMax);vec3 s=aCol.rgb;c=mix(s/12.92,pow((s+.055)/1.055,vec3(2.4)),step(.04045,s))*uTint.rgb;}',
  HEAD + 'in vec3 c;out vec4 o;void main(){vec2 q=gl_PointCoord*2.-1.;if(dot(q,q)>1.)discard;o=vec4(c,1.);}'];
const COMPOSE = HEAD + TONE + `uniform sampler2D uImg,uMask;uniform ivec2 uOrg;uniform int uSS,uMasked,uDither,uTone;uniform float uExposure,uWide;uniform vec2 uSize;uniform vec4 uLine,uBack;out vec4 o;
vec4 one(ivec2 p){vec4 t=texelFetch(uImg,clamp(p,ivec2(0),textureSize(uImg,0)-1),0);if(uTone>0&&t.a>0.)t.rgb=tone(t.rgb/t.a*uExposure)*t.a;return t;}
void main(){ivec2 p=ivec2(gl_FragCoord.xy)-uOrg;vec4 s=vec4(0.);
if(uSS==0){vec2 q=(vec2(p)+.5)/uSize*vec2(textureSize(uImg,0))-.5,f=fract(q);ivec2 i=ivec2(floor(q));s=mix(mix(one(i),one(i+ivec2(1,0)),f.x),mix(one(i+ivec2(0,1)),one(i+1),f.x),f.y);}
else{for(int y=0;y<uSS;y++)for(int x=0;x<uSS;x++)s+=one(p*uSS+ivec2(x,y));s/=float(uSS*uSS);}
s+=uBack*(1.-s.a);
vec4 c=s.a>0.?vec4(encode(s.rgb/s.a)*s.a,s.a):vec4(0.);
if(uMasked>0){vec2 q=(vec2(p)+.5)/uSize;float in_=texture(uMask,q).r,m=0.;for(int i=0;i<24;i++){float a=float(i)*.2617994;m=max(m,texture(uMask,q+vec2(cos(a),sin(a))*uWide/uSize).r);m=max(m,texture(uMask,q+vec2(cos(a),sin(a))*uWide*.5/uSize).r);}float k=m*(1.-in_)*uLine.a;c=vec4(uLine.rgb*k,k)+c*(1.-k);}
if(uDither>0){float d=fract(52.9829189*fract(dot(vec2(p),vec2(.06711056,.00583715))))-.5;c.rgb=clamp(c.rgb+d*.88/255.,0.,1.)*step(1e-4,c.a);c.rgb=min(c.rgb,vec3(c.a));}
o=c;}`;

const finite = (x, d) => Number.isFinite(x) ? x : d, bound = (x, a, b, d) => Math.min(b, Math.max(a, finite(x, d)));
/** A material of the scene as bounded numbers: sRGB in, linear out. */
// A size that may be below 0 but never 0
const side = (x) => { const v = bound(x, -1e4, 1e4, 1); return Math.abs(v) < 1e-4 ? v < 0 ? -1e-4 : 1e-4 : v; };
export function cleanMaterial(m = {}) {
  const c = Array.isArray(m.color) ? m.color : [.8, .8, .8], color = [0, 1, 2].map((i) => srgbToLinear(bound(c[i], 0, 1, .8))), e = m.emit;
  return { color, alpha: bound(m.alpha, 0, 1, 1), metal: bound(m.metal, 0, 1, 0), rough: bound(m.rough, 0, 1, .5), ior: bound(m.ior, 1, 3, 1.5), emit: Array.isArray(e) ? [0, 1, 2].map((i) => bound(e[i], 0, 1000, 0)) : color.map((x) => x * bound(e, 0, 1000, 0)), brush: bound(m.brush, 0, 1, 0), through: bound(m.through, 0, 1, 0), double: !!m.double, flat: !!m.flat, map: m.map || null, place: m.map && m.place ? placeMatrix({ x: bound(m.place.x, -1e4, 1e4, 0), y: bound(m.place.y, -1e4, 1e4, 0), sx: side(m.place.sx), sy: side(m.place.sy), turn: bound(m.place.turn, -36e3, 36e3, 0) }) : null, wrap: ['repeat', 'clamp', 'mirror'].includes(m.wrap) ? m.wrap : 'repeat', filter: ['nearest', 'linear', 'mip'].includes(m.filter) ? m.filter : 'mip' };
}
/** A light as numbers: kind 0 far away (sun), 1 in all directions, 2 a cone. color is linear and already times the strength; size is the radius in metres, for the sun in radians. */
export function cleanLight(l = {}) {
  const kind = { sun: 0, directional: 0, key: 0, point: 1, bulb: 1, spot: 2 }[l.type ?? l.kind] ?? 1, c = Array.isArray(l.color) ? l.color : [1, 1, 1], k = bound(l.intensity, 0, 1e5, 1);
  const at = [0, 1, 2].map((i) => bound((l.position || l.pos || l.t || [0, 1, 0])[i], -1e5, 1e5, 0)), to = l.target ? sub(l.target, at) : l.direction || l.dir || (kind ? [0, -1, 0] : sub([0, 0, 0], at));
  const dir = norm([0, 1, 2].map((i) => finite(to[i], 0)));
  return { kind, pos: at, dir: len(dir) ? dir : [0, -1, 0], size: bound(l.size ?? l.radius, 0, kind ? 10 : .5, kind ? .02 : .03), color: c.map((x) => srgbToLinear(bound(x, 0, 1, 1)) * k), angle: bound(l.angle, .02, 1.5, .7), glow: bound(l.glow, 0, 4, 0), shadow: l.shadow !== false };
}
const boxOf = (pos, m) => { const a = [Infinity, Infinity, Infinity], b = [-Infinity, -Infinity, -Infinity]; for (let i = 0; i < pos.length; i += 3) for (let k = 0; k < 3; k++) { const v = m[k] * pos[i] + m[4 + k] * pos[i + 1] + m[8 + k] * pos[i + 2] + m[12 + k]; if (v < a[k]) a[k] = v; if (v > b[k]) b[k] = v; } return { min: a, max: b }; };
/** Matrices of a camera {eye, target, up, fov in radians (more than 3.2 means degrees, as in a saved scene), near, far, ortho} for a picture of this shape. bounds helps to choose near and far. */
export function lens(camera, aspect, bounds) {
  const eye = camera.eye, target = camera.target, fwd = norm(sub(target, eye)), mid = bounds ? [0, 1, 2].map((i) => (bounds.min[i] + bounds.max[i]) / 2) : target, r = bounds ? len(sub(bounds.max, mid)) : 10, d = dot(sub(mid, eye), fwd);
  // A single point has no size, so a little of its distance is added on both sides. Something small right before the eye may stand on a floor of any size: then the picture begins half way to the nearest thing.
  const pad = r * 1.05 + Math.abs(d) * .01, far = camera.far || Math.max(d + pad, 1e-3), first = Math.max(d - pad, far / 4000, 1e-5); let close = Infinity; if (!camera.near && bounds?.things) for (const b of bounds.things) { let q = 0; for (let k = 0; k < 3; k++) q += Math.max(b.min[k] - eye[k], eye[k] - b.max[k], 0) ** 2; if (q > 0 && q < close) close = q; }
  const near = camera.near || Math.min(first, Math.max(Math.sqrt(close) * .5, far / 2e6, 1e-5)), fov = camera.fov > 3.2 ? bound(camera.fov, 4, 170, 40) * Math.PI / 180 : bound(camera.fov, .02, 3, .7);
  const view = lookAt(eye, target, camera.up || [0, 1, 0]), proj = perspective(fov, aspect, near, Math.max(far, near * 1.01)), vp = multiply(proj, view);
  return { eye, fwd, near, far, fov, view, proj, vp, inv: invert(vp), right: [view[0], view[4], view[8]], up: [view[1], view[5], view[9]] };
}

/** null when the browser has no WebGL2. opts: {lost(), restored(), power, preserve}. */
export function createRenderer(canvas, opts = {}) {
  let gl = null; try { gl = canvas.getContext('webgl2', { alpha: true, premultipliedAlpha: true, antialias: false, depth: false, stencil: false, preserveDrawingBuffer: !!opts.preserve, powerPreference: opts.power || 'high-performance' }); } catch { gl = null; }
  if (!gl) return null;
  let rooms = null, skyMaps = null, grounds = null, live = true, lost = gl.isContextLost(), made, ext, cap, P, custom = new Map(), geo, tex, targets, shadows, envs, samplers, stream, timers, S = empty(), views = [], seen = {}, css = [canvas.clientWidth || canvas.width, canvas.clientHeight || canvas.height];
  const hooks = { lost: new Set(), restored: new Set(), dispose: new Set() }, sources = new Map();
  function empty() { return { glowing: [], items: [], materials: {}, textures: {}, lights: [], env: {}, bounds: null, key: 0 }; }

  // Everything that is made on the graphics chip is written down, so that dispose can give all of it back.
  const make = (kind) => { const o = gl['create' + kind](); if (o) made.set(o, kind); return o; }, drop = (o) => { if (o && made.has(o)) { gl['delete' + made.get(o)](o); made.delete(o); } };
  function build(vs, fs) {
    const parts = [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]].map(([k, code]) => { const s = gl.createShader(k); gl.shaderSource(s, code); gl.compileShader(s); return s; }), p = gl.createProgram();
    parts.forEach((s) => gl.attachShader(p, s)); gl.linkProgram(p);
    const ok = gl.getProgramParameter(p, gl.LINK_STATUS), log = ok ? '' : (parts.map((s) => gl.getShaderInfoLog(s) || '').join('') || gl.getProgramInfoLog(p) || 'The graphics driver gave no reason.').replace(/\0/g, '').trim();
    parts.forEach((s) => gl.deleteShader(s)); if (!ok) { gl.deleteProgram(p); return { log }; }
    made.set(p, 'Program'); const u = {}; for (let i = 0, n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i < n; i++) { const name = gl.getActiveUniform(p, i).name; u[name.replace('[0]', '')] = gl.getUniformLocation(p, name); } return { p, u, log: '' };
  }
  const need = (vs, fs) => { const x = build(vs, fs); if (!x.p && !gl.isContextLost()) throw new Error('3D view: ' + x.log); return x; };
  const mainProgram = (source) => { const x = build(VERT, FRAG(source)); if (x.p) { gl.useProgram(x.p); ['uMap', 'uEnv', 'uIrr', 'uShadow', 'uHeight', 'uBehind', 'uNear', 'uBelow'].forEach((n, i) => x.u[n] && gl.uniform1i(x.u[n], i)); } return x; };
  function formatWorks(internal, format, type) {
    const t = gl.createTexture(), f = gl.createFramebuffer(); gl.bindTexture(gl.TEXTURE_2D, t); gl.texStorage2D(gl.TEXTURE_2D, 1, internal, 4, 4); gl.bindFramebuffer(gl.FRAMEBUFFER, f); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0);
    const ok = gl.checkFramebufferStatus(gl.FRAMEBUFFER) === gl.FRAMEBUFFER_COMPLETE && gl.getError() === 0, bits = ok ? gl.getFramebufferAttachmentParameter(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.FRAMEBUFFER_ATTACHMENT_RED_SIZE) : 0; gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.deleteFramebuffer(f); gl.deleteTexture(t); return { ok, bits };
  }
  function init() {
    made = new Map(); geo = new Map(); tex = new Map(); targets = new Map(); timers = []; envs = null; rooms = null; skyMaps = grounds = null; for (const x of [S, ...views.map((v) => v.S)]) x.room = null; shadows = null; seen.frameMs = null; seen.gpuMs = null;
    ext = { smooth: gl.getExtension('OES_texture_float_linear'), float: gl.getExtension('EXT_color_buffer_float'), half: gl.getExtension('EXT_color_buffer_half_float'), blend: gl.getExtension('EXT_float_blend'), aniso: gl.getExtension('EXT_texture_filter_anisotropic'), timer: gl.getExtension('EXT_disjoint_timer_query_webgl2'), info: gl.getExtension('WEBGL_debug_renderer_info') };
    while (gl.getError() && !gl.isContextLost());
    const name = ext.info ? String(gl.getParameter(ext.info.UNMASKED_RENDERER_WEBGL) || '') : '', formats = {};
    for (const [k, f] of [['rgba8', gl.RGBA8], ['srgb8', gl.SRGB8_ALPHA8], ['rgba16f', gl.RGBA16F], ['rgba32f', gl.RGBA32F]]) formats[k] = formatWorks(f);
    cap = { backend: 'WebGL2', api: /metal/i.test(name) ? 'Metal' : /direct3d|d3d/i.test(name) ? 'Direct3D' : /vulkan/i.test(name) ? 'Vulkan' : /opengl/i.test(name) ? 'OpenGL' : /apple gpu/i.test(name) ? 'not shown by the browser' : 'unknown', renderer: name || null, software: name ? /swiftshader|llvmpipe|softpipe|software|basic render|warp/i.test(name) : null, maxTexture: gl.getParameter(gl.MAX_TEXTURE_SIZE), maxPoint: gl.getParameter(gl.ALIASED_POINT_SIZE_RANGE)?.[1] || 64, maxSamples: gl.getParameter(gl.MAX_SAMPLES) || 0, floatTargets: formats.rgba16f.ok, float32Targets: formats.rgba32f.ok, formats, gpuTimer: !!ext.timer, rayTracing: 'in GPU shaders, no RT hardware' };
    P = { main: mainProgram(SURFACE), near: need(VERT, NEAR), close: need(FULL, CLOSE), calm: need(FULL, CALM), flat: need(...FLAT), faces: need(...FACES), sky: need(...SKY), studio: need(FULL, STUDIO), filter: need(FULL, FILTER), glow: need(...GLOW), line: need(...LINE), point: need(...POINT), compose: need(FULL, COMPOSE) };
    if (!P.main.p && !gl.isContextLost()) throw new Error('3D view: ' + P.main.log);
    P.none = make('VertexArray'); P.white = make('Texture'); gl.bindTexture(gl.TEXTURE_2D, P.white); gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA8, 1, 1); gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([255, 255, 255, 255])); custom = new Map(); for (const [id, s] of sources) { const x = mainProgram(ascii(s)); if (x.p) custom.set(id, x); }
    samplers = {}; const sampler = (k, set) => { const s = samplers[k] = make('Sampler'); for (const [a, b] of set) gl.samplerParameteri(s, a, b); return s; };
    for (const [w, W] of [['repeat', gl.REPEAT], ['clamp', gl.CLAMP_TO_EDGE], ['mirror', gl.MIRRORED_REPEAT]]) for (const [f, a, b] of [['nearest', gl.NEAREST, gl.NEAREST], ['linear', gl.LINEAR, gl.LINEAR], ['mip', gl.LINEAR_MIPMAP_LINEAR, gl.LINEAR]]) { const s = sampler(w + f, [[gl.TEXTURE_WRAP_S, W], [gl.TEXTURE_WRAP_T, W], [gl.TEXTURE_MIN_FILTER, a], [gl.TEXTURE_MAG_FILTER, b]]); if (f === 'mip' && ext.aniso) gl.samplerParameterf(s, ext.aniso.TEXTURE_MAX_ANISOTROPY_EXT, Math.min(8, gl.getParameter(ext.aniso.MAX_TEXTURE_MAX_ANISOTROPY_EXT))); }
    const edge = [[gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]];
    sampler('pcf', [...edge, [gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_COMPARE_MODE, gl.COMPARE_REF_TO_TEXTURE], [gl.TEXTURE_COMPARE_FUNC, gl.LEQUAL]]);
    sampler('raw', [...edge, [gl.TEXTURE_MIN_FILTER, gl.NEAREST], [gl.TEXTURE_MAG_FILTER, gl.NEAREST]]);
    stream = { vao: make('VertexArray'), buf: make('Buffer') }; gl.bindVertexArray(stream.vao); gl.bindBuffer(gl.ARRAY_BUFFER, stream.buf); for (const i of [0, 1]) { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, 3, gl.FLOAT, false, 24, i * 12); gl.vertexAttribDivisor(i, 1); } gl.bindVertexArray(null);
  }
  const onLost = (e) => { e.preventDefault(); lost = true; hooks.lost.forEach((f) => f()); opts.lost?.(); };
  const onBack = () => { if (!live) return; lost = false; try { init(); } catch (e) { lost = true; opts.failed?.(e); return; } if (gl.isContextLost()) { lost = true; return; } hooks.restored.forEach((f) => f()); const again = views; views = []; again.forEach((v) => render(v.camera, v.o)); opts.restored?.(); };
  canvas.addEventListener('webglcontextlost', onLost); canvas.addEventListener('webglcontextrestored', onBack);
  try { if (!lost) init(); } catch (e) { canvas.removeEventListener('webglcontextlost', onLost); canvas.removeEventListener('webglcontextrestored', onBack); if (made) for (const o of [...made.keys()]) drop(o); throw e; }

  // ---- What the scene needs on the chip. Kept per mesh and per picture, so a frame of an animation that only moves things uploads nothing.
  function geometry(item) {
    const key = item.mesh || item.points; let g = geo.get(key); if (g) return g;
    g = { vao: make('VertexArray'), bufs: [], bytes: 0 }; gl.bindVertexArray(g.vao);
    const put = (target, data) => { const b = make('Buffer'); gl.bindBuffer(target, b); gl.bufferData(target, data, gl.STATIC_DRAW); g.bufs.push(b); g.bytes += data.byteLength; return b; };
    if (item.points) {
      const p = item.points; g.count = p.pos.length / 3; put(gl.ARRAY_BUFFER, p.pos); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
      const c = p.color || p.col || p.rgb; if (c && c.length >= g.count * 3) { const n = c.length >= g.count * 4 ? 4 : 3, bytes = c instanceof Float32Array ? Uint8Array.from(c, (x) => Math.round(bound(x, 0, 1, 0) * 255)) : c instanceof Uint8Array ? c : Uint8Array.from(c); put(gl.ARRAY_BUFFER, bytes); gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, n, gl.UNSIGNED_BYTE, true, 0, 0); } else g.plain = true;
    } else {
      const m = item.mesh; [[m.pos, 3], [m.nor, 3], [m.uv, 2]].forEach(([d, n], i) => { if (!d || d.length !== m.pos.length / 3 * n) return; put(gl.ARRAY_BUFFER, d); gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, n, gl.FLOAT, false, 0, 0); });
      g.count = m.idx.length; g.ibo = put(gl.ELEMENT_ARRAY_BUFFER, m.idx); g.indexed = true;
    }
    gl.bindVertexArray(null); geo.set(key, g); return g;
  }
  // The triangles of a mesh from the last to the first, for the check that the order of drawing does not matter
  function turned(item) { const g = geometry(item); if (g.turned) return g.turned; const { idx } = item.mesh, d = new Uint32Array(idx.length); for (let i = 0; i < idx.length; i += 3) for (let k = 0; k < 3; k++) d[idx.length - 3 - i + k] = idx[i + k]; const b = g.turned = make('Buffer'); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, b); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, d, gl.STATIC_DRAW); g.bufs.push(b); g.bytes += d.byteLength; return b; }
  function edges(item) { // each edge once
    const g = geometry(item); if (g.edge) return g; const { idx } = item.mesh, n = item.mesh.pos.length / 3, had = new Set(), out = [];
    for (let i = 0; i < idx.length; i += 3) for (let k = 0; k < 3; k++) { const a = idx[i + k], b = idx[i + (k + 1) % 3], q = a < b ? a * n + b : b * n + a; if (!had.has(q)) { had.add(q); out.push(a, b); } }
    g.edge = make('VertexArray'); gl.bindVertexArray(g.edge); gl.bindBuffer(gl.ARRAY_BUFFER, g.bufs[0]); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0); const b = make('Buffer'), data = new Uint32Array(out); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, b); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, data, gl.STATIC_DRAW); g.bufs.push(b); g.bytes += data.byteLength; g.edges = out.length; gl.bindVertexArray(null); return g;
  }
  function loose(item) { // every face with corners of its own, so that a face knows its number
    const g = geometry(item); if (g.loose) return g; const { idx, pos } = item.mesh, data = new Float32Array(idx.length * 3); for (let i = 0; i < idx.length; i++) for (let k = 0; k < 3; k++) data[i * 3 + k] = pos[idx[i] * 3 + k];
    g.loose = make('VertexArray'); gl.bindVertexArray(g.loose); const b = make('Buffer'); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0); g.bufs.push(b); g.bytes += data.byteLength; gl.bindVertexArray(null); return g;
  }
  const forget = (g) => { drop(g.vao); drop(g.edge); drop(g.loose); g.bufs.forEach(drop); };
  /** Dots of a picture: {width, height, data} with straight alpha, first row on top, or something that can be drawn on a canvas. */
  function dots(t) {
    if (t.rgba && t.w && t.h) return { w: t.w, h: t.h, data: t.rgba };
    if (t.data && t.width && t.height) return { w: t.width, h: t.height, data: t.data };
    const s = t.source || t, w = s.naturalWidth || s.videoWidth || s.width, h = s.naturalHeight || s.videoHeight || s.height; if (!w || !h || !globalThis.document) return null;
    const c = document.createElement('canvas'), k = Math.min(1, 4096 / Math.max(w, h)); c.width = Math.max(1, Math.round(w * k)); c.height = Math.max(1, Math.round(h * k)); const x = c.getContext('2d', { willReadFrequently: true }); x.drawImage(s, 0, 0, c.width, c.height); return { w: c.width, h: c.height, data: x.getImageData(0, 0, c.width, c.height).data };
  }
  function texture(key) {
    const t = S.textures[key]; if (!t) return null; let g = tex.get(t); if (g && g.version === t.version) return g; if (g) { drop(g.t); drop(g.steps); }
    const d = dots(t); if (!d || d.w > cap.maxTexture || d.h > cap.maxTexture || d.data.length < d.w * d.h * 4) return null;
    let data = new Uint8Array(d.data.buffer, d.data.byteOffset, d.w * d.h * 4), clear = false; for (let i = 3; i < data.length; i += 4) if (data[i] < 255) { clear = true; break; }
    if (clear) { data = data.slice(); for (let i = 0; i < data.length; i += 4) { const a = data[i + 3] / 255; if (a < 1) for (let k = 0; k < 3; k++) data[i + k] = Math.round(linearToSrgb(srgbToLinear(data[i + k] / 255) * a) * 255); } }
    const mean = [0, 0, 0], hop = Math.max(1, Math.floor(d.w * d.h / 2000)) * 4; let many = 0; for (let i = 0; i < data.length; i += hop, many++) for (let k = 0; k < 3; k++) mean[k] += srgbToLinear(data[i + k] / 255);
    const levels = Math.floor(Math.log2(Math.max(d.w, d.h))) + 1, o = make('Texture'); gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, o); gl.texStorage2D(gl.TEXTURE_2D, levels, gl.SRGB8_ALPHA8, d.w, d.h); gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1); gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, d.w, d.h, gl.RGBA, gl.UNSIGNED_BYTE, data); if (((d.w & d.w - 1) || (d.h & d.h - 1)) && levels > 1) smaller(o, d.w, d.h, levels); else gl.generateMipmap(gl.TEXTURE_2D);
    g = { t: o, w: d.w, h: d.h, levels, clear, mean: mean.map((x) => x / many), version: t.version, bytes: Math.round(d.w * d.h * 16 / 3) }; tex.set(t, g); return g;
  }
  // The driver halves an odd side by leaving out its last row. Here every dot of a smaller step is the mean of all the light it stands for, also of parts of dots.
  function smaller(t, w, h, levels) {
    const was = [gl.getParameter(gl.READ_FRAMEBUFFER_BINDING), gl.getParameter(gl.DRAW_FRAMEBUFFER_BINDING), gl.getParameter(gl.CURRENT_PROGRAM), gl.getParameter(gl.VERTEX_ARRAY_BINDING), gl.getParameter(gl.VIEWPORT), gl.getParameter(gl.SAMPLER_BINDING)], on = [gl.BLEND, gl.DEPTH_TEST, gl.CULL_FACE, gl.SCISSOR_TEST].filter((x) => gl.isEnabled(x)), f = make('Framebuffer');
    P.smaller ||= need(FULL, HEAD + 'uniform sampler2D uImg;uniform vec2 uSmall;out vec4 o;void main(){ivec2 n=textureSize(uImg,0);vec2 k=vec2(n)/uSmall,a=(gl_FragCoord.xy-.5)*k,b=a+k;ivec2 c=ivec2(floor(a+1e-3));vec4 s=vec4(0.);float w=0.;for(int y=0;y<4;y++)for(int x=0;x<4;x++){ivec2 p=c+ivec2(x,y);vec2 q=max(min(vec2(p)+1.,b)-max(vec2(p),a),0.);float e=q.x*q.y;if(e<=1e-5||p.x>=n.x||p.y>=n.y)continue;s+=texelFetch(uImg,p,0)*e;w+=e;}o=s/w;}');
    on.forEach((x) => gl.disable(x)); gl.useProgram(P.smaller.p); gl.bindVertexArray(P.none); gl.bindSampler(0, null); gl.uniform1i(P.smaller.u.uImg, 0); gl.bindFramebuffer(gl.FRAMEBUFFER, f); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST_MIPMAP_NEAREST);
    for (let l = 1; l < levels; l++) { const a = Math.max(1, w >> l), b = Math.max(1, h >> l); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_BASE_LEVEL, l - 1); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAX_LEVEL, l - 1); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, l); gl.viewport(0, 0, a, b); gl.uniform2f(P.smaller.u.uSmall, a, b); gl.drawArrays(gl.TRIANGLES, 0, 3); }
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_BASE_LEVEL, 0); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAX_LEVEL, 1000); gl.bindFramebuffer(gl.READ_FRAMEBUFFER, was[0]); gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, was[1]); drop(f); gl.useProgram(was[2]); gl.bindVertexArray(was[3]); gl.viewport(...was[4]); gl.bindSampler(0, was[5]); on.forEach((x) => gl.enable(x));
  }
  // A second picture of the same size whose steps hold nothing but their own number. Read through the same filter it tells which step the chip really takes. Only for the view that shows this.
  function steps(g) {
    if (g.steps) return g.steps; const t = g.steps = make('Texture'), was = gl.getParameter(gl.UNPACK_ALIGNMENT); gl.bindTexture(gl.TEXTURE_2D, t); gl.texStorage2D(gl.TEXTURE_2D, g.levels, gl.R8, g.w, g.h); gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    for (let l = 0; l < g.levels; l++) { const a = Math.max(1, g.w >> l), b = Math.max(1, g.h >> l); gl.texSubImage2D(gl.TEXTURE_2D, l, 0, 0, a, b, gl.RED, gl.UNSIGNED_BYTE, new Uint8Array(a * b).fill(l * 16)); } gl.pixelStorei(gl.UNPACK_ALIGNMENT, was); g.bytes += Math.round(g.w * g.h * 4 / 3); return t;
  }
  const PERSON = () => cap.formats.rgba16f.ok ? gl.RGBA16F : gl.SRGB8_ALPHA8;
  // Six pictures of light for a chip that cannot keep it finely: as ordinary colours, what is brighter than white is cut.
  const eight = (f, n) => { const k = f.length / (n * n), d = new Uint8Array(n * n * 4); for (let i = 0; i < n * n; i++) { for (let q = 0; q < 3; q++) d[i * 4 + q] = Math.round(linearToSrgb(bound(f[i * k + q], 0, 1, 0)) * 255); d[i * 4 + 3] = 255; } return { w: n, h: n, data: d }; };
  const goodCubes = new WeakSet();
  function checkCube(c) {
    if (c == null || typeof c === 'object' && goodCubes.has(c)) return; const f = c.faces || c, bad = (x) => { throw new Error('The surroundings cannot be used: ' + x); }; if (!Array.isArray(f) || f.length !== 6) bad('they need six pictures, for right, left, up, down, front and back.');
    if (f.some((x) => !x)) bad(`side ${f.findIndex((x) => !x) + 1} of 6 is missing.`); const most = Math.min(4096, cap?.maxTexture || 4096);
    if (f.some((x) => x instanceof Float32Array)) { const n = c.size; if (!Number.isInteger(n) || n < 1) bad('their size is missing.'); if (n > most) bad(`they are ${n} dots wide, at most ${most} can be shown.`); f.forEach((x, i) => { if (!(x instanceof Float32Array) || x.length < n * n * 3 || x.length % (n * n)) bad(`side ${i + 1} of 6 does not have ${n} by ${n} dots.`); for (let k = 0; k < x.length; k++) if (!Number.isFinite(x[k])) bad(`side ${i + 1} of 6 holds a value that is not a number.`); }); }
    else { const d = f.map(dots); d.forEach((x, i) => { if (!x || !(x.w > 0) || x.w !== x.h || x.w !== d[0]?.w || x.w > most || x.data.length < x.w * x.h * 4) bad(`side ${i + 1} of 6 is not a square picture of the same size as the others, at most ${most} dots wide.`); }); }
    if (typeof c === 'object') goodCubes.add(c);
  }
  /** The surroundings as a cube: six pictures (+X -X +Y -Y +Z -Z) or the studio, plus blurred copies for rough things and for soft light. */
  function surroundings() {
    if (envs) return envs; const faces = S.env.cube?.faces || S.env.cube, fine = Array.isArray(faces) && faces.length === 6 && faces[0] instanceof Float32Array && cap.formats.rgba16f.ok, coarse = Array.isArray(faces) && faces[0] instanceof Float32Array && !fine, n0 = fine ? S.env.cube.size : 0, own = fine ? faces.map((f) => ({ w: n0, h: n0, data: f })) : coarse ? faces.map((f) => eight(f, S.env.cube.size)) : Array.isArray(faces) && faces.length === 6 && !(faces[0] instanceof Float32Array) ? faces.map(dots) : null, good = own && own.every((d) => d && d.w === d.h && d.w === own[0].w && d.w <= Math.min(4096, cap.maxTexture)), size = good ? own[0].w : 256, levels = Math.floor(Math.log2(size)) + 1, fbo = make('Framebuffer');
    const cube = (n, format, count) => { const t = make('Texture'); gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_CUBE_MAP, t); gl.texStorage2D(gl.TEXTURE_CUBE_MAP, count, format, n, n); gl.texParameteri(gl.TEXTURE_CUBE_MAP, gl.TEXTURE_MIN_FILTER, count > 1 ? gl.LINEAR_MIPMAP_LINEAR : gl.LINEAR); gl.texParameteri(gl.TEXTURE_CUBE_MAP, gl.TEXTURE_MAG_FILTER, gl.LINEAR); return t; };
    const paint = (prog, target, n, lvl, set) => { gl.useProgram(prog.p); gl.bindVertexArray(P.none); gl.bindFramebuffer(gl.FRAMEBUFFER, fbo); gl.viewport(0, 0, n, n); for (let f = 0; f < 6; f++) { gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_CUBE_MAP_POSITIVE_X + f, target, lvl); gl.uniform1i(prog.u.uFace, f); gl.uniform1f(prog.u.uSize, n); set(prog.u); gl.drawArrays(gl.TRIANGLES, 0, 3); } };
    gl.disable(gl.BLEND); gl.disable(gl.DEPTH_TEST); gl.disable(gl.CULL_FACE); gl.disable(gl.SCISSOR_TEST);
    const src = cube(size, good && !fine ? gl.SRGB8_ALPHA8 : PERSON(), levels), rgb = (c, d) => (Array.isArray(c) ? c : d).map((x) => bound(x, 0, 50, 0)), sky = S.env.sky || {};
    if (good) { gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1); own.forEach((d, i) => { if (fine) { const n = d.data.length / (size * size), f = new Float32Array(size * size * 4); for (let k = 0; k < size * size; k++) { for (let q = 0; q < 3; q++) f[k * 4 + q] = bound(d.data[k * n + q], 0, 1000, 0); f[k * 4 + 3] = 1; } gl.texSubImage2D(gl.TEXTURE_CUBE_MAP_POSITIVE_X + i, 0, 0, 0, size, size, gl.RGBA, gl.FLOAT, f); } else gl.texSubImage2D(gl.TEXTURE_CUBE_MAP_POSITIVE_X + i, 0, 0, 0, size, size, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(d.data.buffer, d.data.byteOffset, size * size * 4)); }); }
    else paint(P.studio, src, size, 0, (u) => { gl.uniform3fv(u.uTop, rgb(sky.top, [.5, .5, .52])); gl.uniform3fv(u.uSide, rgb(sky.side, [.34, .31, .28])); gl.uniform3fv(u.uLow, rgb(sky.low, [.13, .11, .095])); });
    gl.activeTexture(gl.TEXTURE1); gl.bindSampler(1, null); gl.bindTexture(gl.TEXTURE_CUBE_MAP, src); gl.generateMipmap(gl.TEXTURE_CUBE_MAP);
    const n = Math.min(size, 256), mips = Math.max(1, Math.min(6, Math.floor(Math.log2(n)) - 1)), sharp = cube(n, PERSON(), mips), soft = cube(16, PERSON(), 1);
    const from = (r) => (u) => { gl.uniform1i(u.uEnv, 1); gl.uniform1f(u.uRough, r); gl.uniform1f(u.uSource, size); }, bind = () => { gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_CUBE_MAP, src); };
    bind(); for (let i = 0; i < mips; i++) paint(P.filter, sharp, n >> i, i, from(mips > 1 ? i / (mips - 1) : 0)); paint(P.filter, soft, 16, 0, from(-1));
    gl.bindFramebuffer(gl.FRAMEBUFFER, null); drop(fbo); return envs = { src, sharp, soft, mips, size, own: !!good, bytes: Math.round(size * size * 6 * (good ? 4 : 8) * 4 / 3 + n * n * 64) };
  }
  // ---- Shadows: two lights and a height map from above, in one stack of depth pictures.
  function shadowMaps() {
    const size = seen.shadowSize || 2048; if (shadows && shadows.key === S.key && shadows.size === size) return shadows;
    if (!shadows || shadows.size !== size) { if (shadows) { drop(shadows.t); drop(shadows.f); } const t = make('Texture'), f = make('Framebuffer'); gl.activeTexture(gl.TEXTURE3); gl.bindTexture(gl.TEXTURE_2D_ARRAY, t); gl.texStorage3D(gl.TEXTURE_2D_ARRAY, 1, gl.DEPTH_COMPONENT24, size, size, 3); gl.texParameteri(gl.TEXTURE_2D_ARRAY, gl.TEXTURE_MIN_FILTER, gl.NEAREST); gl.texParameteri(gl.TEXTURE_2D_ARRAY, gl.TEXTURE_MAG_FILTER, gl.NEAREST); shadows = { t, f, size, bytes: size * size * 12 }; }
    const b = S.bounds || { min: [-1, -1, -1], max: [1, 1, 1] }, mid = [0, 1, 2].map((i) => (b.min[i] + b.max[i]) / 2), R = Math.max(len(sub(b.max, mid)), 1e-4), m = new Float32Array(48), r = new Float32Array(12), draw = []; let slot = 0;
    const casting = S.casters || b, cm = [0, 1, 2].map((i) => (casting.min[i] + casting.max[i]) / 2), cR = Math.max(len(sub(casting.max, cm)), 1e-4);
    S.lights.forEach((l, i) => { if (i >= LIMITS.shadows || !l.shadow) return;
      if (l.kind === 0) { const far = R * 2 + cR * 2, eye = sub(cm, l.dir.map((x) => x * (cR + R))), vp = multiply([1 / cR, 0, 0, 0, 0, 1 / cR, 0, 0, 0, 0, -2 / far, 0, 0, 0, -1, 1], lookAt(eye, add3(eye, l.dir))); m.set(vp, i * 16); r.set([0, far, 2 * cR / 2048, 0], i * 4); draw.push([i, vp]); }
      else { const to = sub(cm, l.pos), d = len(to), dir = l.kind === 2 ? l.dir : d > 1e-6 ? norm(to) : [0, -1, 0], fov = l.kind === 2 ? Math.min(2.8, l.angle * 2 + .06) : d > R ? 2 * Math.asin(Math.min(.98, cR / d)) : 2.7, near = Math.max(R * .004, 1e-4), far = d + R * 1.1, vp = multiply(perspective(fov, 1, near, far), lookAt(l.pos, add3(l.pos, dir))); m.set(vp, i * 16); r.set([near, far, 2 * Math.tan(fov / 2) / 2048, 1], i * 4); draw.push([i, vp]); shadows.dirs = { ...(shadows.dirs || {}), [i]: dir }; } });
    { const far = (casting.max[1] - b.min[1]) + R * .1, w = cR * 1.05, eye = [cm[0], casting.max[1] + R * .05, cm[2]], vp = multiply([1 / w, 0, 0, 0, 0, 1 / w, 0, 0, 0, 0, -2 / far, 0, 0, 0, -1, 1], lookAt(eye, sub(eye, [0, 1, 0]), [0, 0, -1])); m.set(vp, 32); r.set([0, far, 2 * w / 2048, 0], 8); draw.push([2, vp]); }
    gl.bindFramebuffer(gl.FRAMEBUFFER, shadows.f); gl.viewport(0, 0, size, size); gl.useProgram(P.flat.p); gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LESS); gl.depthMask(true); gl.disable(gl.CULL_FACE); gl.disable(gl.BLEND); gl.disable(gl.SCISSOR_TEST); gl.enable(gl.POLYGON_OFFSET_FILL); gl.uniform1f(P.flat.u.uPull, 0);
    for (let i = 0; i < 3; i++) { gl.framebufferTextureLayer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, shadows.t, 0, i); gl.clearDepth(1); gl.clear(gl.DEPTH_BUFFER_BIT); const d = draw.find((x) => x[0] === i); if (!d) continue; gl.polygonOffset(.6, 1); gl.uniformMatrix4fv(P.flat.u.uVP, false, d[1]); for (const it of S.items) { if (!it.mesh || it.cast === false) continue; for (const q of it.parts) if (q.mat.alpha >= .5 && !(glows(q.mat) && (i > 1 || holds(it, S.lights[i]))) && !(q.mat.alpha < 1)) { const g = geometry(it); gl.bindVertexArray(g.vao); gl.uniformMatrix4fv(P.flat.u.uM, false, it.matrix); gl.drawElements(gl.TRIANGLES, q.count, gl.UNSIGNED_INT, q.start * 4); slot++; } } }
    gl.disable(gl.POLYGON_OFFSET_FILL); gl.bindVertexArray(null); gl.bindFramebuffer(gl.FRAMEBUFFER, null); Object.assign(shadows, { key: S.key, m, r, draws: slot }); return shadows;
  }
  /** The surroundings as the things in the middle see them: the picture around the scene with its walls and backdrops in front of it. */
  function room(env, sh) {
    if (!S.wide?.length || !cap.formats.rgba16f.ok) return null; if (S.room && rooms?.of === S) return S.room; const mips = 6, n = 256;
    if (!rooms) { rooms = {}; const cube = (k, size, count) => { const t = rooms[k] = make('Texture'); gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_CUBE_MAP, t); gl.texStorage2D(gl.TEXTURE_CUBE_MAP, count, gl.RGBA16F, size, size); gl.texParameteri(gl.TEXTURE_CUBE_MAP, gl.TEXTURE_MIN_FILTER, count > 1 ? gl.LINEAR_MIPMAP_LINEAR : gl.LINEAR); gl.texParameteri(gl.TEXTURE_CUBE_MAP, gl.TEXTURE_MAG_FILTER, gl.LINEAR); }; cube('src', n, 9); cube('sharp', n, mips); cube('soft', 16, 1); rooms.f = make('Framebuffer'); rooms.d = make('Renderbuffer'); gl.bindRenderbuffer(gl.RENDERBUFFER, rooms.d); gl.renderbufferStorage(gl.RENDERBUFFER, gl.DEPTH_COMPONENT24, n, n); rooms.bytes = n * n * 132; }
    const c = S.casters, eye = [0, 1, 2].map((i) => (c.min[i] + c.max[i]) / 2), size = Math.max(len(sub(S.bounds.max, S.bounds.min)), 1e-3), gain = bound(S.env.intensity, 0, 20, 1), proj = perspective(Math.PI / 2, 1, size * 1e-3, size * 3), ways = [[[1, 0, 0], [0, -1, 0]], [[-1, 0, 0], [0, -1, 0]], [[0, 1, 0], [0, 0, 1]], [[0, -1, 0], [0, 0, -1]], [[0, 0, 1], [0, -1, 0]], [[0, 0, -1], [0, -1, 0]]];
    const cubes = (a, b) => { gl.activeTexture(gl.TEXTURE1); gl.bindSampler(1, null); gl.bindTexture(gl.TEXTURE_CUBE_MAP, a); gl.activeTexture(gl.TEXTURE2); gl.bindTexture(gl.TEXTURE_CUBE_MAP, b); };
    gl.bindFramebuffer(gl.FRAMEBUFFER, rooms.f); gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, rooms.d); gl.viewport(0, 0, n, n); gl.disable(gl.BLEND); gl.disable(gl.SCISSOR_TEST); for (const i of [0, 5, 6]) { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, P.white); } for (const [i, s] of [[3, 'pcf'], [4, 'raw']]) { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D_ARRAY, sh.t); gl.bindSampler(i, samplers[s]); }
    for (let f = 0; f < 6; f++) {
      const view = lookAt(eye, add3(eye, ways[f][0]), ways[f][1]), vp = multiply(proj, view), turn = view.slice(); turn[12] = turn[13] = turn[14] = 0; gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_CUBE_MAP_POSITIVE_X + f, rooms.src, 0);
      gl.disable(gl.DEPTH_TEST); gl.depthMask(false); gl.disable(gl.CULL_FACE); gl.useProgram(P.sky.p); gl.bindVertexArray(P.none); cubes(env.src, env.soft); const k = P.sky.u; gl.uniform1i(k.uEnv, 1); gl.uniformMatrix4fv(k.uInv, false, invert(multiply(perspective(Math.PI / 2, 1, .1, 10), turn))); gl.uniform1f(k.uLod, 0); gl.uniform1f(k.uExposure, 1); gl.uniform1f(k.uGain, gain); gl.uniform1i(k.uTone, 0); gl.drawArrays(gl.TRIANGLES, 0, 3);
      gl.enable(gl.DEPTH_TEST); gl.depthMask(true); gl.depthFunc(gl.LESS); gl.clearBufferfv(gl.DEPTH, 0, [1]); cubes(env.sharp, env.soft);
      for (const it of S.wide) for (const q of it.parts) { if (q.mat.alpha < 1) continue; const m = q.mat, x = custom.get(m.id) || custom.get('*') || P.main, u = x.u; gl.useProgram(x.p); gl.uniformMatrix4fv(u.uVP, false, vp); gl.uniform3fv(u.uEye, eye); gl.uniform3fv(u.uFwd, ways[f][0]); gl.uniform1i(u.uMode, 0); gl.uniform1f(u.uExposure, 1); gl.uniform1i(u.uTone, 0); gl.uniform1f(u.uTime, 0); gl.uniform1f(u.uClose, 0); gl.uniform1f(u.uGround, 0); gl.uniform1f(u.uThick, 0); gl.uniform1i(u.uFloorPic, 0); setLights(u, sh, {}, null); const t = m.map && texture(m.map); material(u, it, m, t, {}); gl.bindVertexArray(geometry(it).vao); gl.frontFace(it.mirror ? gl.CW : gl.CCW); if (m.double) gl.disable(gl.CULL_FACE); else { gl.enable(gl.CULL_FACE); gl.cullFace(gl.BACK); } gl.drawElements(gl.TRIANGLES, q.count, gl.UNSIGNED_INT, q.start * 4); }
    }
    for (let i = 0; i < 5; i++) gl.bindSampler(i, null); gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, null); gl.disable(gl.DEPTH_TEST); gl.disable(gl.CULL_FACE); gl.frontFace(gl.CCW); gl.bindVertexArray(P.none); gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_CUBE_MAP, rooms.src); gl.generateMipmap(gl.TEXTURE_CUBE_MAP); gl.useProgram(P.filter.p); const u = P.filter.u; gl.uniform1i(u.uEnv, 1); gl.uniform1f(u.uSource, n);
    const blur = (t, size, lvl, r) => { gl.viewport(0, 0, size, size); gl.uniform1f(u.uSize, size); gl.uniform1f(u.uRough, r); for (let f = 0; f < 6; f++) { gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_CUBE_MAP_POSITIVE_X + f, t, lvl); gl.uniform1i(u.uFace, f); gl.drawArrays(gl.TRIANGLES, 0, 3); } };
    for (let i = 0; i < mips; i++) blur(rooms.sharp, n >> i, i, i / (mips - 1)); blur(rooms.soft, 16, 0, -1); gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.enable(gl.DEPTH_TEST); rooms.of = S; return S.room = { src: env.src, sharp: rooms.sharp, soft: rooms.soft, mips };
  }
  /** Pictures of the distances as 24 parts of the sky see the scene, kept until something moves. Over a table all of them look down. */
  function skies() {
    if (skyMaps?.key === S.key) return skyMaps; const n = 512, N = 24; if (!skyMaps) { const t = make('Texture'), f = make('Framebuffer'); gl.activeTexture(gl.TEXTURE3); gl.bindSampler(3, null); gl.bindTexture(gl.TEXTURE_2D_ARRAY, t); gl.texStorage3D(gl.TEXTURE_2D_ARRAY, 1, gl.DEPTH_COMPONENT16, n, n, N); gl.texParameteri(gl.TEXTURE_2D_ARRAY, gl.TEXTURE_MIN_FILTER, gl.NEAREST); gl.texParameteri(gl.TEXTURE_2D_ARRAY, gl.TEXTURE_MAG_FILTER, gl.NEAREST); skyMaps = { t, f, bytes: n * n * 2 * N }; }
    const b = S.casters || S.bounds || { min: [-1, -1, -1], max: [1, 1, 1] }, mid = [0, 1, 2].map((i) => (b.min[i] + b.max[i]) / 2), R = Math.max(len(sub(b.max, mid)), 1e-4), m = new Float32Array(N * 16), d = new Float32Array(N * 4), over = !!floorLight(), proj = [1 / R, 0, 0, 0, 0, 1 / R, 0, 0, 0, 0, -1 / R, 0, 0, 0, -1, 1];
    gl.bindFramebuffer(gl.FRAMEBUFFER, skyMaps.f); gl.viewport(0, 0, n, n); gl.useProgram(P.flat.p); gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LESS); gl.depthMask(true); gl.disable(gl.CULL_FACE); gl.disable(gl.BLEND); gl.disable(gl.SCISSOR_TEST); gl.enable(gl.POLYGON_OFFSET_FILL); gl.polygonOffset(1.5, 2); gl.uniform1f(P.flat.u.uPull, 0);
    const list = [], walls = []; for (const it of S.items) if (it.mesh && it.cast !== false && !(over && S.floor.of.includes(it))) for (const q of it.parts) if (q.mat.alpha >= 1 && !glows(q.mat)) (S.wide.includes(it) ? walls : list).push([it, q]);
    // The picture of the surroundings shows the walls as the middle of the scene sees them. So a wall stands in the way only where the middle does not see it.
    const meets = (it, w) => { const m = invert(it.matrix); if (!m) return true; const o = apply(m, mid), q = apply(m, add3(mid, w)), d = sub(q, o), { pos, idx } = it.mesh; if (idx.length > 9000) return true; for (let i = 0; i < idx.length; i += 3) { const at = (k) => [pos[idx[i + k] * 3], pos[idx[i + k] * 3 + 1], pos[idx[i + k] * 3 + 2]], a = at(0), e = sub(at(1), a), f = sub(at(2), a), h = cross(d, f), D = dot(e, h); if (Math.abs(D) < 1e-14) continue; const s = sub(o, a), u = dot(s, h) / D; if (u < 0 || u > 1) continue; const c = cross(s, e), v = dot(d, c) / D; if (v >= 0 && u + v <= 1 && dot(f, c) / D > 1e-6) return true; } return false; };
    for (let i = 0; i < N; i++) { const y = over ? (i + .5) / N : 1 - 2 * (i + .5) / N, r = Math.sqrt(1 - y * y), a = i * 2.39996323, w = [r * Math.cos(a), y, r * Math.sin(a)], vp = multiply(proj, lookAt(add3(mid, w.map((x) => x * R)), mid, Math.abs(y) > .95 ? [1, 0, 0] : [0, 1, 0])); m.set(vp, i * 16); d.set([...w, 1], i * 4);
      gl.framebufferTextureLayer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, skyMaps.t, 0, i); gl.clearDepth(1); gl.clear(gl.DEPTH_BUFFER_BIT); gl.uniformMatrix4fv(P.flat.u.uVP, false, vp); for (const [it, q] of walls.length ? [...list, ...walls.filter(([it]) => !meets(it, w))] : list) { gl.bindVertexArray(geometry(it).vao); gl.uniformMatrix4fv(P.flat.u.uM, false, it.matrix); gl.drawElements(gl.TRIANGLES, q.count, gl.UNSIGNED_INT, q.start * 4); } }
    gl.disable(gl.POLYGON_OFFSET_FILL); gl.bindVertexArray(null); gl.bindFramebuffer(gl.FRAMEBUFFER, null); return Object.assign(skyMaps, { key: S.key, m, d, dot: 2 * R / n });
  }
  /** The colours of what lies below, seen from above through the same window as the height picture. */
  function ground(sh) {
    if (!cap.formats.rgba16f.ok || !floorLight()) return null; if (grounds?.key === S.key) return grounds; const n = 128;
    if (!grounds) { const t = make('Texture'), f = make('Framebuffer'), d = make('Renderbuffer'); gl.activeTexture(gl.TEXTURE7); gl.bindTexture(gl.TEXTURE_2D, t); gl.texStorage2D(gl.TEXTURE_2D, 8, gl.RGBA16F, n, n); for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v); gl.bindRenderbuffer(gl.RENDERBUFFER, d); gl.renderbufferStorage(gl.RENDERBUFFER, gl.DEPTH_COMPONENT24, n, n); gl.bindFramebuffer(gl.FRAMEBUFFER, f); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0); gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, d); grounds = { t, f, d, bytes: n * n * 15 }; }
    gl.activeTexture(gl.TEXTURE7); gl.bindSampler(7, null); gl.bindTexture(gl.TEXTURE_2D, P.white); for (const i of [5, 6]) { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, P.white); } for (const [i, s] of [[3, 'pcf'], [4, 'raw']]) { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D_ARRAY, sh.t); gl.bindSampler(i, samplers[s]); }
    gl.bindFramebuffer(gl.FRAMEBUFFER, grounds.f); gl.viewport(0, 0, n, n); gl.disable(gl.BLEND); gl.disable(gl.SCISSOR_TEST); gl.disable(gl.CULL_FACE); gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LESS); gl.depthMask(true); gl.clearBufferfv(gl.COLOR, 0, [0, 0, 0, 0]); gl.clearBufferfv(gl.DEPTH, 0, [1]); const vp = sh.m.subarray(32, 48);
    for (const it of S.items) if (it.mesh && !S.wide.includes(it)) for (const q of it.parts) { if (q.mat.alpha < 1 || glows(q.mat)) continue; const m = q.mat, x = custom.get(m.id) || custom.get('*') || P.main, u = x.u, t = m.map && texture(m.map); gl.useProgram(x.p); gl.uniformMatrix4fv(u.uVP, false, vp); gl.uniform1i(u.uMode, 9); gl.uniform1f(u.uTime, 0); gl.uniform1f(u.uThick, 0); gl.uniform1f(u.uClose, 0); gl.uniform1i(u.uFloorPic, 0); material(u, it, m, t, {}); gl.bindVertexArray(geometry(it).vao); gl.drawElements(gl.TRIANGLES, q.count, gl.UNSIGNED_INT, q.start * 4); }
    gl.bindVertexArray(null); gl.bindFramebuffer(gl.FRAMEBUFFER, null); for (let i = 0; i < 5; i++) gl.bindSampler(i, null); gl.activeTexture(gl.TEXTURE7); gl.bindTexture(gl.TEXTURE_2D, grounds.t); gl.generateMipmap(gl.TEXTURE_2D); return Object.assign(grounds, { key: S.key });
  }
  /** What is close together, from a small picture of the distances. Not in Lightweight. */
  function closeness(L, W, H, show, env, cut) {
    const sky = skies();
    const w = Math.max(1, Math.ceil(W / 2)), h = Math.max(1, Math.ceil(H / 2)), N = target('near', w, h, 'rgba8', 0, false, true), A = target('close', w, h, 'rgba16f', 0, false), B = target('calm', w, h, 'rgba16f', 0, false); for (let i = 0; i < 5; i++) gl.bindSampler(i, null);
    gl.bindFramebuffer(gl.FRAMEBUFFER, N.f); gl.viewport(0, 0, w, h); gl.disable(gl.BLEND); gl.disable(gl.SCISSOR_TEST); gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LESS); gl.depthMask(true); gl.clearBufferfv(gl.COLOR, 0, [0, 0, 0, 0]); gl.clearBufferfv(gl.DEPTH, 0, [1]); gl.useProgram(P.near.p); gl.uniformMatrix4fv(P.near.u.uVP, false, L.vp);
    for (const it of show) if (it.mesh) for (const q of it.parts) { if (q.mat.alpha < 1) continue; gl.uniformMatrix4fv(P.near.u.uM, false, it.matrix); gl.uniformMatrix3fv(P.near.u.uN, false, it.nm); gl.bindVertexArray(geometry(it).vao); gl.frontFace(it.mirror ? gl.CW : gl.CCW); if (q.mat.double) gl.disable(gl.CULL_FACE); else { gl.enable(gl.CULL_FACE); gl.cullFace(gl.BACK); } gl.drawElements(gl.TRIANGLES, q.count, gl.UNSIGNED_INT, q.start * 4); }
    gl.disable(gl.DEPTH_TEST); gl.disable(gl.CULL_FACE); gl.frontFace(gl.CCW); gl.bindVertexArray(P.none); const put = (i, t) => { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, t); }, b = S.casters || S.bounds, size = b ? Math.max(1e-4, len(sub(b.max, b.min))) : 1;
    gl.useProgram(P.close.p); const u = P.close.u; gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_CUBE_MAP, env.sharp); gl.uniform1i(u.uEnv, 1);  gl.activeTexture(gl.TEXTURE4); gl.bindTexture(gl.TEXTURE_2D_ARRAY, sky.t); gl.bindSampler(4, samplers.raw); gl.uniform1i(u.uFar, 4); gl.uniformMatrix4fv(u.uSkyM, false, sky.m); gl.uniform4fv(u.uSkyD, sky.d); gl.uniform1f(u.uDot, sky.dot); gl.bindFramebuffer(gl.FRAMEBUFFER, A.f); put(0, N.z); put(5, N.t); gl.uniform1i(u.uZ, 0); gl.uniform1i(u.uN, 5); gl.uniformMatrix4fv(u.uInv, false, L.inv); gl.uniformMatrix4fv(u.uVP, false, L.vp); gl.uniform3fv(u.uEye, L.eye); gl.uniform3fv(u.uFwd, L.fwd); gl.uniform1f(u.uWide, size * .085); gl.uniform1f(u.uPart, cut ? cut.H / cut.h : 1); gl.uniform1f(u.uReach, size * .05); gl.uniform1i(u.uLights, S.lights.length); gl.uniform4fv(u.uL, lightNumbers().subarray(0, 24)); gl.drawArrays(gl.TRIANGLES, 0, 3);
    gl.useProgram(P.calm.p); const c = P.calm.u; gl.uniform1i(c.uImg, 0); gl.uniform1i(c.uN, 5); for (const [f, t, x, y] of [[B, A, 1, 0], [A, B, 0, 1]]) { gl.bindFramebuffer(gl.FRAMEBUFFER, f.f); put(0, t.t); gl.uniform2i(c.uWay, x, y); gl.drawArrays(gl.TRIANGLES, 0, 3); }
    put(0, P.white); put(5, P.white); gl.enable(gl.DEPTH_TEST); return A;
  }
  const add3 = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]], glows = (m) => Math.max(...m.emit) > 0, holds = (it, l) => l.kind > 0 && [0, 1, 2].every((k) => l.pos[k] >= it.box.min[k] - 1e-6 && l.pos[k] <= it.box.max[k] + 1e-6);
  // ---- Pictures to draw into
  function target(name, w, h, format, samples, depth, far = false) {
    const key = name, had = targets.get(key), sig = [w, h, format, samples, depth, far].join(); if (had && had.sig === sig) return had; if (had) { [had.t, had.f, had.rf, had.rc, had.rd, had.z].forEach(drop); targets.delete(key); }
    const x = { w, h, sig, samples, format }, F = { srgb8: gl.SRGB8_ALPHA8, rgba8: gl.RGBA8, rgba16f: gl.RGBA16F, rgba32f: gl.RGBA32F, r8: gl.R8 }[format], size = { srgb8: 4, rgba8: 4, rgba16f: 8, rgba32f: 16, r8: 1 }[format];
    x.t = make('Texture'); gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, x.t); gl.texStorage2D(gl.TEXTURE_2D, 1, F, w, h); for (const [a, b] of [[gl.TEXTURE_MIN_FILTER, format === 'r8' ? gl.LINEAR : gl.NEAREST], [gl.TEXTURE_MAG_FILTER, format === 'r8' ? gl.LINEAR : gl.NEAREST], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, a, b);
    x.f = make('Framebuffer'); gl.bindFramebuffer(gl.FRAMEBUFFER, x.f); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, x.t, 0); x.bytes = w * h * size;
    const depthOn = () => { x.rd = make('Renderbuffer'); gl.bindRenderbuffer(gl.RENDERBUFFER, x.rd); gl.renderbufferStorageMultisample(gl.RENDERBUFFER, samples, gl.DEPTH_COMPONENT32F, w, h); gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, x.rd); x.bytes += w * h * 4 * Math.max(1, samples); };
    if (far) { x.z = make('Texture'); gl.bindTexture(gl.TEXTURE_2D, x.z); gl.texStorage2D(gl.TEXTURE_2D, 1, gl.DEPTH_COMPONENT32F, w, h); for (const a of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, a, gl.NEAREST); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, x.z, 0); x.bytes += w * h * 4; }
    if (samples) { x.rf = make('Framebuffer'); gl.bindFramebuffer(gl.FRAMEBUFFER, x.rf); x.rc = make('Renderbuffer'); gl.bindRenderbuffer(gl.RENDERBUFFER, x.rc); gl.renderbufferStorageMultisample(gl.RENDERBUFFER, samples, F, w, h); gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.RENDERBUFFER, x.rc); x.bytes += w * h * size * samples; }
    if (depth && (samples || !far)) depthOn(); x.whole = gl.checkFramebufferStatus(gl.FRAMEBUFFER) === gl.FRAMEBUFFER_COMPLETE; targets.set(key, x); return x;
  }
  function storedFormat(o) { const want = o.target === '8' || o.target === 8 ? 'srgb8' : o.target === '32f' && cap.formats.rgba32f.ok && ext.blend ? 'rgba32f' : 'rgba16f'; return want !== 'srgb8' && !cap.formats.rgba16f.ok ? 'srgb8' : want; }
  const lightNumbers = (sh) => { const L = new Float32Array(48); S.lights.forEach((l, i) => { const d = l.kind === 1 && sh?.dirs?.[i] || l.dir; L.set([...l.pos, l.kind, ...d, Math.max(l.size, l.wide || 0), ...l.color, !sh && !l.shadow ? -2 : Math.cos(l.angle)], i * 12); }); (S.glowing || []).forEach((g, i) => L.set([...g.at, 1, 0, -1, 0, g.size, ...g.light, -2], (S.lights.length + i) * 12)); return L; };
  const material = (u, it, m, t, o) => {
    gl.uniformMatrix4fv(u.uM, false, it.matrix); gl.uniformMatrix3fv(u.uN, false, it.nm); gl.uniform4f(u.uColor, ...m.color, m.alpha); gl.uniform4f(u.uMat, m.metal, m.rough, m.ior, m.alpha < 1 ? 1 : 0); gl.uniform4f(u.uEmit, ...m.emit, 0); gl.uniform1i(u.uUseMap, t ? 1 : 0); gl.uniform4f(u.uPlace, ...(m.place || [1, 0, 0, 1]).slice(0, 4)); gl.uniform2f(u.uPlaceAt, ...(m.place ? m.place.slice(4) : [0, 0])); gl.uniform2f(u.uFx, S.quiet ? 0 : m.brush, S.quiet ? 0 : m.through);
    gl.activeTexture(gl.TEXTURE0); if (t) { gl.bindTexture(gl.TEXTURE_2D, t.t); gl.bindSampler(0, samplers[m.wrap + (o.filter || m.filter)]); if (o.mode === 'mip') { gl.activeTexture(gl.TEXTURE5); gl.bindTexture(gl.TEXTURE_2D, steps(t)); gl.bindSampler(5, samplers[m.wrap + (o.filter || m.filter)]); gl.activeTexture(gl.TEXTURE0); } } else gl.bindTexture(gl.TEXTURE_2D, P.white); // never the picture that is being drawn
  };
  /** The effects a scene asks for, each 0 to 1. Lightweight has none of them. */
  const wants = (o) => { const f = !seen.light && o.effects !== false && o.fx || {}; return { cone: bound(f.cone, 0, 1, 0), dust: bound(f.dust, 0, 1, 0), caustics: bound(f.caustics, 0, 1, 0) }; };
  const glasses = (o) => { const k = wants(o).caustics; if (!k) return []; const g = S.items.filter((it) => it.mesh && it.parts.length && it.parts.every((q) => q.mat.alpha < .75 && q.mat.ior > 1.2 && Math.max(...q.mat.emit) < .02)).map((it) => ({ it, e: sub(it.box.max, it.box.min).map((x) => x / 2) })).sort((a, b) => Math.max(...b.e) - Math.max(...a.e)).slice(0, 4), out = [];
    for (const { it, e } of g) { const top = Math.max(...e), low = Math.min(...e), flat = low < top * .35; if (flat && e.filter((x) => x > top * .7).length < 2) continue; if (!flat && !solidGlass(it)) continue; out.push(...it.mid, k, ...e.map((x) => Math.max(x, 1e-5)), flat ? e.indexOf(low) : -1, ...it.parts[0].mat.color.map((x) => x ** 1.5), 0); } return new Float32Array(out); };
  /** Adds the lit air and its dust to a picture. depth: {t, count, long}: metres to the first solid thing in alpha, along the view or, with long, along the ray. */
  const shade = (l) => { let w = l.size; for (const it of S.items) if (it.mesh && it.parts.some((q) => Math.max(...q.mat.emit) > .02 || q.mat.alpha < 1)) { const e = sub(it.box.max, it.box.min).sort((a, b) => a - b), k = e[1] * .3; if (e[1] < 30 * Math.max(l.size, .003) && [0, 1, 2].every((i) => l.pos[i] > it.box.min[i] - k && l.pos[i] < it.box.max[i] + k)) w = Math.max(w, e[1] * .44); } return w; };
  function air(fbo, W, H, L, depth, o) {
    const f = wants(o); if (!f.cone && !f.dust) return false; const list = S.lights.filter((l) => l.kind === 2 && Math.max(...l.color) > 0 && l.angle > .03 && l.angle < 1.45).slice(0, 2); if (!list.length) return false; P.air ||= need(FULL, AIR(HEAD)); P.dust ||= need(...DUST(HEAD)); const { exposure } = lamp(o), b = S.casters || S.bounds, size = b ? Math.max(1e-4, len(sub(b.max, b.min))) : 1, fl = floorLight();
    gl.bindFramebuffer(gl.FRAMEBUFFER, fbo); gl.viewport(0, 0, W, H); gl.disable(gl.SCISSOR_TEST); gl.disable(gl.DEPTH_TEST); gl.depthMask(false); gl.disable(gl.CULL_FACE); gl.enable(gl.BLEND); gl.blendFuncSeparate(gl.ONE, gl.ONE_MINUS_SRC_COLOR, gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.bindVertexArray(P.none); gl.activeTexture(gl.TEXTURE0); gl.bindSampler(0, null); gl.bindTexture(gl.TEXTURE_2D, depth.t); gl.activeTexture(gl.TEXTURE1); gl.bindSampler(1, null); gl.bindTexture(gl.TEXTURE_2D, depth.hits || P.white); gl.activeTexture(gl.TEXTURE0);
    for (const l of list) { const reach = Math.min(size * 1.5, Math.max(size * .3, fl && l.dir[1] < -.2 ? Math.max(.02 * size, l.pos[1] - fl.y) / -l.dir[1] * 1.35 : size)), put = (p, gain) => { const u = p.u; gl.useProgram(p.p); gl.uniform1i(u.uZ, 0); gl.uniform1i(u.uHits, 1); gl.uniform3fv(u.uEye, L.eye); gl.uniform3fv(u.uFwd, L.fwd); gl.uniform1f(u.uCount, depth.count || 1); gl.uniform1f(u.uLong, depth.long ? 1 : 0); gl.uniform1f(u.uGain, gain * exposure); gl.uniform1f(u.uReach, reach); gl.uniform4f(u.uA, ...l.pos, 2); gl.uniform4f(u.uB, ...l.dir, Math.max(shade(l), size * .01)); gl.uniform4f(u.uC, ...l.color, Math.cos(l.angle)); return u; };
      if (f.cone) { const u = put(P.air, .075 * f.cone * reach); gl.uniformMatrix4fv(u.uInv, false, L.inv); gl.uniform2f(u.uSize, W, H); gl.drawArrays(gl.TRIANGLES, 0, 3); }
      if (f.dust) { const u = put(P.dust, .9 * f.dust * reach * reach); gl.uniformMatrix4fv(u.uVP, false, L.vp); gl.uniform1f(u.uDot, fl ? fl.y : -1e9); gl.uniform1f(u.uMost, 1.7); gl.drawArrays(gl.POINTS, 0, Math.round(60 + 240 * f.dust)); } }
    gl.disable(gl.BLEND); gl.depthMask(true); gl.enable(gl.DEPTH_TEST); gl.bindTexture(gl.TEXTURE_2D, P.white); return true;
  }
  const setLights = (u, sh, o, near) => {
    const L = lightNumbers(sh);
    gl.uniform1i(u.uLights, S.lights.length + S.glowing.length); { S.quiet = seen.light || o.effects === false; const g = glasses(o); gl.uniform1i(u.uGlasses, g.length / 12); if (g.length) gl.uniform4fv(u.uGlass, g); } gl.uniform4fv(u.uL, L); gl.uniformMatrix4fv(u.uSM, false, sh.m); gl.uniform4fv(u.uSR, o.shadows === false ? new Float32Array(12) : sh.r);
    const k = near ? 1 : bound(S.env.intensity, 0, 20, 1), b = S.casters || S.bounds; gl.uniform4f(u.uAmb, k, k, k, Math.max(1e-4, b ? len(sub(b.max, b.min)) * .11 : .1)); gl.uniform1f(u.uAmbMips, (near || envs).mips - 1); const f = floorLight(); gl.uniform1f(u.uNext, paleness()); gl.uniform4f(u.uFloor, ...(f ? f.light : [0, 0, 0]), f ? f.y : -1e9); gl.uniform3fv(u.uFloorSun, f ? f.sun : [0, 0, 0]); gl.uniform4f(u.uFloorBox, ...(f ? f.box : [0, 0, 0, 0]));
  };
  // How pale the things of the scene are on the whole: what they give back to each other in their corners.
  const paleness = () => { if (S.pale !== undefined) return S.pale; let sum = 0, all = 0; for (const it of S.items) { if (!it.mesh || S.wide.includes(it) || S.floor?.of.includes(it)) continue; const [x, y, z] = sub(it.box.max, it.box.min), a = (x * y + y * z + z * x) / it.mesh.idx.length; if (!(a >= 0)) continue; for (const q of it.parts) { if (q.mat.alpha < 1) continue; const t = q.mat.map && texture(q.mat.map), k = [.2126, .7152, .0722].reduce((e, w, i) => e + w * q.mat.color[i] * (t ? t.mean[i] : 1), 0); sum += a * q.count * k; all += a * q.count; } } return S.pale = all ? bound(1.25 * sum / all, .25, 1, .5) : .5; };
  // What a wide floor or table gives back: its middle colour under the light that falls on it
  function floorLight() { if (S.floor !== undefined) return S.floor; const area = (x) => (x.box.max[0] - x.box.min[0]) * (x.box.max[2] - x.box.min[2]), f = S.flat.slice().sort((a, b) => area(b) - area(a))[0]; const near_ = S.bounds ? .003 * (S.bounds.max[0] - S.bounds.min[0]) : 0, same = f ? S.flat.filter((x) => x.parts.length && Math.abs(x.box.max[1] - f.box.max[1]) <= near_ && area(x) > area(f) * .3) : []; /* a table of boards is one table */ if (!f || S.items.length < 2 || same.reduce((q, x) => q + area(x), 0) < .25 * (S.bounds.max[0] - S.bounds.min[0]) * (S.bounds.max[2] - S.bounds.min[2])) return S.floor = null;
    const sun = [0, 1, 2].map((i) => S.lights.reduce((q, l) => q + (l.kind ? 0 : l.color[i] * Math.max(0, -l.dir[1]) / Math.PI), 0)), light = [0, 0, 0]; let all = 0; for (const x of same) { const m = x.parts[0].mat, t = m.map && texture(m.map), a = area(x); all += a; for (let i = 0; i < 3; i++) light[i] += a * m.color[i] * (1 - m.metal * .5) * (t ? t.mean[i] : 1); }
    const box = [Infinity, Infinity, -Infinity, -Infinity]; for (const x of same) { box[0] = Math.min(box[0], x.box.min[0]); box[1] = Math.min(box[1], x.box.min[2]); box[2] = Math.max(box[2], x.box.max[0]); box[3] = Math.max(box[3], x.box.max[2]); } return S.floor = { sun, light: light.map((x) => x / all), y: f.box.max[1], box, of: same }; }
  /** Dots of the picture per unit of the page: sizes given in units look the same on every screen and in every saved picture. */
  const unit = (o) => bound(o.dpr || seen.dpr, .05, 64, 1);
  const behind = (o) => { const b = o.background, a = b ? bound(b[3], 0, 1, 1) : 0; return b ? [...[0, 1, 2].map((i) => srgbToLinear(bound(b[i], 0, 1, 0)) * a), a] : [0, 0, 0, 0]; };
  const lamp = (o) => ({ exposure: bound(o.exposure ?? S.env.exposure, .01, 50, 1), tone: o.tone === false ? 0 : 1 });

  // Far things first. The middle of a long floor says little, so two things whose boxes a wall could part are asked which of them the wall leaves on the side of the eye: that one comes later.
  function behindFirst(list, eye) {
    const n = list.length; if (n > 600) return list; const left = list.map((x, i) => i), out = [], after = Array.from({ length: n }, () => []), open = new Int32Array(n);
    for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) { const a = list[i][0].box, b = list[j][0].box; if (a === b) continue; let ab = true, ba = true; for (let k = 0; k < 3; k++) { const e = 1e-6 * (Math.abs(a.max[k]) + Math.abs(b.max[k])); if (a.max[k] <= b.min[k] + e) { if (eye[k] >= a.max[k]) ab = false; if (eye[k] <= b.min[k]) ba = false; } else if (b.max[k] <= a.min[k] + e) { if (eye[k] >= b.max[k]) ba = false; if (eye[k] <= a.min[k]) ab = false; } } // ab: a can cover b
      if (ab && !ba) { after[j].push(i); open[i]++; } else if (ba && !ab) { after[i].push(j); open[j]++; } }
    while (left.length) { let k = left.findIndex((i) => !open[i]); if (k < 0) k = 0; const i = left.splice(k, 1)[0]; out.push(list[i]); for (const j of after[i]) open[j]--; } return out;
  }
  /** Draws the scene into its own picture of w x h dots. The order: opaque things, sky, clear things from far to near, light effects, lines. The outline comes when the picture is put together. */
  function paint(camera, o, w, h, name = 'main') {
    const mode = MODES.indexOf(o.mode || 'solid') < 0 ? 0 : MODES.indexOf(o.mode || 'solid'), aa = ['off', 'msaa', 'supersample'].includes(o.aa) ? o.aa : 'msaa', format = storedFormat(o), top = Math.min(LIMITS.side, cap.maxTexture), ss = aa === 'supersample' && w * 2 <= top && h * 2 <= top && w * h * 4 <= LIMITS.pixels * 2 ? 2 : 1;
    const samples = aa === 'msaa' ? Math.min(4, cap.maxSamples, format === 'rgba32f' ? 0 : 4) : 0, W = w * ss, H = h * ss; const finish_ = finishing(o, mode), deep = !!(finish_ && finish_.focus); let T = target(name, W, H, format, samples, true, deep); if (!T.whole) T = target(name, W, H, 'srgb8', samples, true, deep);
    const L = o.cut ? cutOut(lens(camera, o.cut.W / o.cut.H, S.bounds), o.cut) : lens(camera, w / h, S.bounds), around_ = surroundings(), sh = shadowMaps(), { exposure, tone: tone_ } = lamp(o), tone = finish_ ? 0 : tone_, count = { draws: 0, triangles: 0, hidden: 0, outside: 0, total: S.items.length, points: 0 };
    // Things the camera cannot see are not sent. The shadow pictures keep them, because their shadow may be in view.
    let show = S.items; if (o.cull !== false) { const c = cullSet(L); show = S.items.filter((it, i) => c.visible[i]); count.hidden = c.hidden; count.outside = c.outside; }
    const inside = mode === 0 && o.mode !== 'plain' || mode === 7 ? room(around_, sh) : null, env = inside || around_, close = mode === 0 && o.mode !== 'plain' && !seen.light && o.occlusion !== false && T.format !== 'srgb8' ? closeness(L, W, H, show, env, o.cut) : null, below = close ? ground(sh) : null;
    gl.bindFramebuffer(gl.FRAMEBUFFER, T.rf || T.f); gl.viewport(0, 0, W, H); gl.disable(gl.SCISSOR_TEST); gl.colorMask(true, true, true, true); gl.depthMask(true);
    gl.clearBufferfv(gl.COLOR, 0, finish_ ? [0, 0, 0, 0] : behind(o)); gl.clearBufferfv(gl.DEPTH, 0, [1]);
    gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LESS); gl.disable(gl.BLEND); gl.frontFace(gl.CCW);
    let floorPic = false; const plainTex = (i) => { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, P.white); }; const bindAll = () => { plainTex(0); plainTex(5); if (floorPic) gl.bindTexture(gl.TEXTURE_2D, targets.get('behind').t); plainTex(6); if (close) gl.bindTexture(gl.TEXTURE_2D, close.t); plainTex(7); if (below) gl.bindTexture(gl.TEXTURE_2D, below.t); gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_CUBE_MAP, env.sharp); gl.activeTexture(gl.TEXTURE2); gl.bindTexture(gl.TEXTURE_CUBE_MAP, env.soft); for (const [i, s] of [[3, 'pcf'], [4, 'raw']]) { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D_ARRAY, sh.t); gl.bindSampler(i, samplers[s]); } }; bindAll();
    const ready = new Set(), use = (x) => { gl.useProgram(x.p); if (ready.has(x)) return x.u; ready.add(x); const u = x.u; gl.uniformMatrix4fv(u.uVP, false, L.vp); gl.uniform3fv(u.uEye, L.eye); gl.uniform3fv(u.uFwd, L.fwd); gl.uniform1i(u.uMode, o.mode === 'plain' ? 9 : mode); gl.uniform2f(u.uRange, L.near, L.far); gl.uniform1f(u.uExposure, exposure); gl.uniform1i(u.uTone, tone); gl.uniform1f(u.uTime, finite(o.time, 0)); setLights(u, sh, o, inside); gl.uniform1f(u.uClose, close ? .5 : 0); gl.uniform1f(u.uGround, below ? 1 : 0); gl.uniform1f(u.uTall, o.cut ? o.cut.H * ss : H); return u; };
    const one = (it, q, side, thick = 0) => { // side: 0 by the material, 1 front faces, -1 back faces
      const m = q.mat, u = use(custom.get(m.id) || custom.get('*') || P.main), g = geometry(it), t = m.map && texture(m.map); gl.bindVertexArray(g.vao); gl.frontFace(it.mirror ? gl.CW : gl.CCW);
      if (side || !(m.double || mode === 7)) { gl.enable(gl.CULL_FACE); gl.cullFace(side < 0 ? gl.FRONT : gl.BACK); } else gl.disable(gl.CULL_FACE);
      gl.uniform1f(u.uThick, thick); gl.uniform1i(u.uFloorPic, floorPic && !S.flat.includes(it) ? 1 : 0); material(u, it, m, t, o);
      if (o.reverse && back_) { gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, turned(it)); gl.drawElements(gl.TRIANGLES, q.count, gl.UNSIGNED_INT, (it.mesh.idx.length - q.start - q.count) * 4); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, g.ibo); } else gl.drawElements(gl.TRIANGLES, q.count, gl.UNSIGNED_INT, q.start * 4); count.draws++; count.triangles += q.count / 3; };
    let back_ = false; const flat = (it, color, how) => { gl.useProgram(P.flat.p); const u = P.flat.u; gl.uniformMatrix4fv(u.uVP, false, L.vp); gl.uniformMatrix4fv(u.uM, false, it.matrix); gl.uniform4fv(u.uColor, color); gl.uniform1f(u.uPull, how.pull || 0); if (how.edges) { const g = edges(it); gl.bindVertexArray(g.edge); gl.drawElements(gl.LINES, g.edges, gl.UNSIGNED_INT, 0); } else { gl.bindVertexArray(geometry(it).vao); gl.drawElements(gl.TRIANGLES, how.count ?? it.mesh.idx.length, gl.UNSIGNED_INT, (how.start || 0) * 4); } count.draws++; };
    const solid = [], clear = []; for (const it of show) if (it.mesh) for (const q of it.parts) { const t = q.mat.map && texture(q.mat.map); (mode === 0 || mode === 7 || o.mode === 'plain') && (q.mat.alpha < 1 || t && t.clear) ? q.mat.alpha > 0 || Math.max(...q.mat.emit) > 0 || mode === 7 || custom.size ? clear.push([it, q]) : 0 : solid.push([it, q]); }
    const far = (x) => dot(sub(x[0].mid, L.eye), L.fwd); solid.sort((x, y) => far(x) - far(y)); if (o.reverse) solid.reverse(); clear.sort((x, y) => far(y) - far(x)); if (clear.length > 1) clear.splice(0, clear.length, ...behindFirst(clear, L.eye));
    if (mode === 1) { gl.disable(gl.CULL_FACE); gl.enable(gl.POLYGON_OFFSET_FILL); gl.polygonOffset(1, 1); const ink = o.wire || [.2, .19, .18, 1], fill = o.wireFill || [.9, .88, .84, 1], lin = (c) => [...c.slice(0, 3).map(srgbToLinear), c[3] ?? 1]; for (const it of show) if (it.mesh) flat(it, lin(fill), {}); gl.disable(gl.POLYGON_OFFSET_FILL); for (const it of show) if (it.mesh) flat(it, lin(ink), { edges: true, pull: 1e-5 }); }
    else if (mode === 6) { gl.disable(gl.CULL_FACE); gl.useProgram(P.faces.p); gl.uniformMatrix4fv(P.faces.u.uVP, false, L.vp); gl.uniform3fv(P.faces.u.uEye, L.eye); for (const it of show) if (it.mesh) { gl.bindVertexArray(loose(it).loose); gl.uniformMatrix4fv(P.faces.u.uM, false, it.matrix); gl.drawArrays(gl.TRIANGLES, 0, it.mesh.idx.length); count.draws++; count.triangles += it.mesh.idx.length / 3; } }
    else { const low = solid.filter((x) => S.flat.includes(x[0])), rest = solid.filter((x) => !S.flat.includes(x[0]));
      // First what lies flat: a picture of the table and the papers alone is what shiny things above them reflect.
      if (o.reverse) low.reverse(); for (const [it, q] of low) one(it, q, 0); if (mode === 0 && o.reflections !== false && T.format !== 'srgb8' && low.length && rest.length && floorLight()) { behindGlass(T, W, H); floorPic = true; }
      if (o.reverse && low.length) { gl.clearBufferfv(gl.COLOR, 0, finish_ ? [0, 0, 0, 0] : behind(o)); gl.clearBufferfv(gl.DEPTH, 0, [1]); low.reverse(); } if (o.reverse) { back_ = true; gl.depthFunc(gl.LEQUAL); } for (const [it, q] of rest) one(it, q, 0); if (o.reverse) { for (const [it, q] of low) one(it, q, 0); back_ = false; gl.depthFunc(gl.LESS); } }
    for (const it of show) if (it.points) { const g = geometry(it), u = P.point.u; gl.useProgram(P.point.p); gl.bindVertexArray(g.vao); if (g.plain) gl.vertexAttrib4f(1, 1, 1, 1, 1); gl.uniformMatrix4fv(u.uVP, false, L.vp); gl.uniformMatrix4fv(u.uM, false, it.matrix); const px = bound(it.size, 0, 200, 3), world = bound(it.worldSize, 0, 100, 0); gl.uniform1f(u.uWorld, world); gl.uniform1f(u.uPx, world ? (o.cut ? o.cut.H * ss : H) / Math.tan(L.fov / 2) : px * ss * unit(o)); gl.uniform1f(u.uMax, Math.min(cap.maxPoint, 64 * ss * Math.max(1, unit(o)))); gl.uniform4f(u.uTint, ...(g.plain ? it.mat?.color || [1, 1, 1] : [1, 1, 1]), 1); gl.drawArrays(gl.POINTS, 0, g.count); count.draws++; count.points += g.count; }
    if (o.skybox && mode === 0) { gl.useProgram(P.sky.p); const u = P.sky.u; gl.bindVertexArray(P.none); gl.disable(gl.CULL_FACE); gl.depthFunc(gl.LEQUAL); gl.depthMask(false); const turn = L.view.slice(); turn[12] = turn[13] = turn[14] = 0; gl.uniformMatrix4fv(u.uInv, false, invert(multiply(o.cut ? multiply(cutting(o.cut), perspective(L.fov, o.cut.W / o.cut.H, .1, 10)) : perspective(L.fov, w / h, .1, 10), turn))); gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_CUBE_MAP, around_.src); gl.uniform1i(u.uEnv, 1); gl.uniform1f(u.uLod, bound(o.skyBlur, 0, 8, 0)); gl.uniform1f(u.uExposure, exposure); gl.uniform1f(u.uGain, bound(S.env.intensity, 0, 20, 1)); gl.uniform1i(u.uTone, tone); gl.drawArrays(gl.TRIANGLES, 0, 3); count.draws++; gl.depthMask(true); gl.depthFunc(gl.LESS); bindAll(); }
    if (clear.length) { gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false); let glass = mode === 0 && o.refraction !== false && T.format !== 'srgb8' ? clear.filter(([it]) => solidGlass(it)).slice(-8) : []; for (const x of clear) { const [it, q] = x;
        if (glass.includes(x)) { behindGlass(T, W, H); gl.disable(gl.BLEND); one(it, q, 1, thickness(it)); floorPic = false; plainTex(5); gl.enable(gl.BLEND); } else { if (q.mat.double) one(it, q, -1); one(it, q, 1); } } gl.depthMask(true); gl.disable(gl.BLEND); }
    gl.disable(gl.CULL_FACE); gl.frontFace(gl.CCW);
    if (o.effects !== false && mode === 0 && tone_) for (const l of S.lights) if (l.kind && l.glow > 0) { const r = Math.max(l.size, 1e-4) * 7, top_ = Math.max(...l.color) || 1, u = P.glow.u; gl.enable(gl.BLEND); gl.depthMask(false); gl.blendFuncSeparate(gl.ONE, gl.ONE_MINUS_SRC_COLOR, gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.useProgram(P.glow.p); gl.bindVertexArray(P.none); gl.uniformMatrix4fv(u.uVP, false, L.vp); gl.uniform3fv(u.uAt, l.pos); gl.uniform3fv(u.uX, L.right.map((x) => x * r)); gl.uniform3fv(u.uY, L.up.map((x) => x * r)); gl.uniform3fv(u.uColor, l.color.map((x) => x / top_ * .3 * l.glow)); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4); count.draws++; gl.depthMask(true); gl.disable(gl.BLEND); }
    if (close && mode === 0) air(T.rf || T.f, W, H, L, { t: close.t }, o);
    if (mode === 7) { gl.disable(gl.DEPTH_TEST); for (const it of S.items) if (it.mesh && !show.includes(it)) flat(it, [.75, .08, .06, 1], { edges: true }); gl.enable(gl.DEPTH_TEST); }
    if (o.face && Number.isInteger(o.face.face)) { const it = S.items.find((x) => x.id === o.face.object); if (it?.mesh && o.face.face >= 0 && o.face.face * 3 < it.mesh.idx.length) { gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.depthFunc(gl.LEQUAL); gl.depthMask(false); const c = o.face.color || [.05, .55, .75, .6]; flat(it, [...c.slice(0, 3).map((x) => srgbToLinear(x) * c[3]), c[3]], { start: o.face.face * 3, count: 3, pull: 2e-5 }); gl.depthMask(true); gl.depthFunc(gl.LESS); gl.disable(gl.BLEND); } }
    for (const l of (o.lines || []).slice(0, 256)) { // {points: [x,y,z, ...] joined to one line, or pairs when separate, color sRGB with alpha, width in dots, through}
      const p = l.points, n = p.length / 3; if (n < 2 || n > 2e5) continue; const step = l.separate ? 2 : 1, segs = l.separate ? Math.floor(n / 2) : n - 1, data = new Float32Array(segs * 6); for (let i = 0; i < segs; i++) for (let k = 0; k < 6; k++) data[i * 6 + k] = p[i * step * 3 + k];
      gl.bindVertexArray(stream.vao); gl.bindBuffer(gl.ARRAY_BUFFER, stream.buf); gl.bufferData(gl.ARRAY_BUFFER, data, gl.STREAM_DRAW); gl.useProgram(P.line.p); const u = P.line.u, c = l.color || [.1, .1, .1, 1], k = c[3] ?? 1; gl.uniformMatrix4fv(u.uVP, false, L.vp); gl.uniform2f(u.uSize, W, H); gl.uniform1f(u.uWide, bound(l.width, .5, 40, 2) * ss); gl.uniform1f(u.uPull, l.through ? 0 : 1e-5); gl.uniform4f(u.uColor, ...c.slice(0, 3).map((x) => srgbToLinear(x) * k), k);
      gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false); if (l.through) gl.disable(gl.DEPTH_TEST); gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, segs); gl.enable(gl.DEPTH_TEST); gl.depthMask(true); gl.disable(gl.BLEND); count.draws++; }
    if (T.rf) { gl.bindFramebuffer(gl.READ_FRAMEBUFFER, T.rf); gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, T.f); gl.blitFramebuffer(0, 0, W, H, 0, 0, W, H, gl.COLOR_BUFFER_BIT | (deep ? gl.DEPTH_BUFFER_BIT : 0), gl.NEAREST); gl.bindFramebuffer(gl.READ_FRAMEBUFFER, T.rf); gl.invalidateFramebuffer(gl.READ_FRAMEBUFFER, [gl.COLOR_ATTACHMENT0, gl.DEPTH_ATTACHMENT]); }
    const picked = o.outline ? S.items.filter((x) => [].concat(o.outline).includes(x.id) && x.mesh) : []; let mask = null;
    if (picked.length) { mask = target(name + 'mask', w, h, 'r8', 0, false); gl.bindFramebuffer(gl.FRAMEBUFFER, mask.f); gl.viewport(0, 0, w, h); gl.disable(gl.DEPTH_TEST); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); picked.forEach((it) => flat(it, [1, 1, 1, 1], {})); gl.enable(gl.DEPTH_TEST); }
    plainTex(6); for (let i = 0; i < 6; i++) gl.bindSampler(i, null); gl.bindVertexArray(null); gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    return { T, ss, mask, src: { t: T.t, ss, mask, w: W, h: H, ...(finish_ ? { finish: { ...finish_, exposure: 1 }, z: T.z, near: L.near, far: L.far, float: T.format !== 'srgb8', back: behind(o) } : {}) }, w, h, lens: L, count, mode: MODES[mode], format: T.format, samples };
  }
  // The part {x, y, w, h} of a picture of W x H dots, y from the top, as a step after the camera.
  const cutting = ({ x, y, w, h, W, H }) => { const a = W / w, b = H / h, c = (2 * x + w) / W - 1, d = 1 - (2 * y + h) / H; return [a, 0, 0, 0, 0, b, 0, 0, 0, 0, 1, 0, -c * a, -d * b, 0, 1]; };
  const cutOut = (L, cut) => { const proj = multiply(cutting(cut), L.proj), vp = multiply(proj, L.view); return { ...L, proj, vp, inv: invert(vp) }; };
  /** paint(), also for pictures whose fourfold dots no longer fit into one picture of the chip: then it is drawn in parts that overlap, and each part is brought to its size before the next one. */
  function sheet(camera, o, w, h, name = 'main') {
    const top = Math.min(LIMITS.side, cap.maxTexture), whole = w * 2 <= top && h * 2 <= top && w * h * 4 <= LIMITS.pixels * 2, focus = o.post && o.post !== true && o.post.focus; if (o.aa !== 'supersample' || whole && !o.parts || focus || storedFormat(o) === 'srgb8') return paint(camera, o, w, h, name);
    const edge = 256, most = Math.min(o.parts || 2048, top / 2 - 2 * edge), nx = Math.ceil(w / most), ny = Math.ceil(h / most), cw = Math.ceil(w / nx), ch = Math.ceil(h / ny), tw = Math.min(w, cw + 2 * edge), th = Math.min(h, ch + 2 * edge); P.half ||= need(FULL, HEAD + 'uniform sampler2D uImg;uniform ivec2 uAt;uniform int uLight;out vec4 o;void main(){ivec2 p=(ivec2(gl_FragCoord.xy)-uAt)*2;vec4 s=vec4(0.);float n=0.;for(int i=0;i<4;i++){vec4 c=texelFetch(uImg,p+ivec2(i&1,i>>1),0);float w=uLight>0?1./(1.+max(c.r,max(c.g,c.b))):1.;s+=c*w;n+=w;}o=s/n;}');
    let F = null, M = null, r = null; const sum = { draws: 0, triangles: 0, points: 0 };
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
      const x0 = i * cw, y0 = j * ch, x1 = Math.min(w, x0 + cw), y1 = Math.min(h, y0 + ch), x = Math.max(0, Math.min(x0 - edge, w - tw)), y = Math.max(0, Math.min(y0 - edge, h - th)); r = paint(camera, { ...o, cut: { x, y, w: tw, h: th, W: w, H: h } }, tw, th, name + 'part'); for (const k in sum) sum[k] += r.count[k];
      F ||= target(name + 'whole', w, h, r.format, 0, false); gl.bindFramebuffer(gl.FRAMEBUFFER, F.f); gl.viewport(0, 0, w, h); gl.enable(gl.SCISSOR_TEST); gl.scissor(x0, h - y1, x1 - x0, y1 - y0); gl.disable(gl.DEPTH_TEST); gl.disable(gl.BLEND); gl.disable(gl.CULL_FACE); gl.useProgram(P.half.p); gl.bindVertexArray(P.none); gl.activeTexture(gl.TEXTURE0); gl.bindSampler(0, null); gl.bindTexture(gl.TEXTURE_2D, r.src.t); gl.uniform1i(P.half.u.uImg, 0); gl.uniform2i(P.half.u.uAt, x, h - y - th); gl.uniform1i(P.half.u.uLight, r.src.finish ? 1 : 0); gl.drawArrays(gl.TRIANGLES, 0, 3); gl.bindTexture(gl.TEXTURE_2D, P.white); gl.disable(gl.SCISSOR_TEST);
      if (r.mask) { M ||= target(name + 'wholemask', w, h, 'r8', 0, false); gl.bindFramebuffer(gl.READ_FRAMEBUFFER, r.mask.f); gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, M.f); const a = x0 - x, b = h - y1, c = b - (h - y - th); gl.blitFramebuffer(a, c, a + x1 - x0, c + y1 - y0, x0, b, x1, b + y1 - y0, gl.COLOR_BUFFER_BIT, gl.NEAREST); } gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.bindVertexArray(null); gl.enable(gl.DEPTH_TEST);
    }
    return { ...r, T: F, ss: 1, twice: 2, parts: nx * ny, mask: M, src: { ...r.src, t: F.t, z: null, ss: 1, mask: M, w, h }, w, h, lens: lens(camera, w / h, S.bounds), count: { ...r.count, ...sum } };
  }
  // The bodies that can hide others are looked up once a scene rests for a moment; until then only the edge of the view counts. In doubt things are drawn.
  // How thick a piece of glass is, measured along its own sides: the box around a turned pane would say far too much.
  const thickness = (it) => { const g = geometry(it), m = it.matrix; if (!g.own) { const b = boxOf(it.mesh.pos, [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]); g.own = sub(b.max, b.min); } return Math.min(...[0, 1, 2].map((k) => Math.min(g.own[k] * len([m[k * 4], m[k * 4 + 1], m[k * 4 + 2]]), it.box.max[k] - it.box.min[k] || Infinity))); };
  const solidGlass = (it) => { const g = geometry(it); return g.solid ??= it.mesh.idx.length <= 60000 && topology(it.mesh).closed; };
  // A copy of the picture so far with smaller and smaller steps, for clear and for frosted glass
  function behindGlass(T, W, H) {
    let b = targets.get('behind'); const sig = [W, H].join(), F = gl.RGBA16F; if (b && b.sig !== sig) { [b.t, b.f].forEach(drop); b = null; }
    gl.activeTexture(gl.TEXTURE5); if (!b) { b = { sig, w: W, h: H, t: make('Texture'), f: make('Framebuffer'), bytes: Math.round(W * H * 32 / 3) }; gl.bindTexture(gl.TEXTURE_2D, b.t); gl.texStorage2D(gl.TEXTURE_2D, Math.floor(Math.log2(Math.max(W, H))) + 1, F, W, H); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR); for (const a of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, a, gl.CLAMP_TO_EDGE); gl.bindFramebuffer(gl.FRAMEBUFFER, b.f); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, b.t, 0); targets.set('behind', b); }
    gl.bindFramebuffer(gl.READ_FRAMEBUFFER, T.rf || T.f); gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, b.f); gl.blitFramebuffer(0, 0, W, H, 0, 0, W, H, gl.COLOR_BUFFER_BIT, gl.NEAREST); gl.bindTexture(gl.TEXTURE_2D, b.t); gl.bindSampler(5, null); gl.generateMipmap(gl.TEXTURE_2D); gl.bindFramebuffer(gl.FRAMEBUFFER, T.rf || T.f);
  }
  function cullSet(L) {
    S.rest = (S.rest || 0) + 1; const boxes = S.items.map((x) => x.box);
    try {
      if (S.rest > 2 && !S.occ && S.items.length > 2) S.occ = S.items.filter((x) => x.mesh && x.mesh.idx.length <= 3000).flatMap((it) => it.hide ||= it.parts.every((q) => q.mat.alpha === 1 && !(q.mat.map && texture(q.mat.map)?.clear) && !sources.size) ? occluders([{ mesh: it.mesh, matrix: it.matrix, opaque: true, double: it.parts.every((q) => q.mat.double) }], { limit: 8 }) : []).sort((a, b) => b.area - a.area).slice(0, 8);
      const now = L.vp.join(), had = S.seenAt; if (had && had.key === now && had.occ === S.occ) return had.r; const r = visible(boxes, S.occ || [], L.vp, { width: 80, height: 45, occlusion: !!S.occ?.length }); S.seenAt = { key: now, occ: S.occ, r }; return r;
    } catch (e) { seen.cullError = String(e.message || e); return { visible: boxes.map(() => 1), outside: 0, hidden: 0 }; }
  }
  // Finishing steps (post.mjs) come in as opts.post = createPost, because that module is loaded after this one.
  let film = null; const finishing = (o, mode) => { if (!opts.post || !o.post || mode !== 0 || o.tone === false) return null; try { film ||= opts.post(gl); } catch { film = null; } return film ? { dpr: seen.dpr || 1, ...(o.post === true ? {} : o.post) } : null; };
  /** The way from linear light to what is shown: glow, depth of field and film when wanted, then the outline and sRGB. */
  function finish(src, o, fbo, x, y, w, h) {
    if (src.finish) { const W = Math.round(src.w / (src.ss || 1)), H = Math.round(src.h / (src.ss || 1)), out = target('film', W, H, cap.formats.rgba16f.ok ? 'rgba16f' : 'srgb8', 0, false), r = film.run({ texture: src.t, width: src.w, height: src.h, scale: src.ss || 1, float: src.float !== false, depth: src.z, near: src.near, far: src.far }, { framebuffer: out.f, x: 0, y: 0, width: W, height: H, encode: false }, { ...src.finish, dither: false }); seen.post = r;
      src = r.ok ? { t: out.t, ss: W === w && H === h ? 1 : 0, mask: src.mask, back: src.back } : { ...src, tone: 1, exposure: src.finish.exposure }; }
    compose(src, o, fbo, x, y, w, h);
  }
  /** Puts a picture together: tones when asked, the outline, sRGB, fine noise against bands. */
  function compose(src, o, fbo, x, y, w, h) {
    gl.bindFramebuffer(gl.FRAMEBUFFER, fbo); gl.viewport(x, y, w, h); gl.enable(gl.SCISSOR_TEST); gl.scissor(x, y, w, h); gl.disable(gl.DEPTH_TEST); gl.disable(gl.BLEND); gl.disable(gl.CULL_FACE); gl.useProgram(P.compose.p); gl.bindVertexArray(P.none); const u = P.compose.u;
    gl.activeTexture(gl.TEXTURE0); gl.bindSampler(0, null); gl.bindTexture(gl.TEXTURE_2D, src.t); gl.uniform1i(u.uImg, 0); gl.activeTexture(gl.TEXTURE5); gl.bindTexture(gl.TEXTURE_2D, src.mask ? src.mask.t : src.t); gl.uniform1i(u.uMask, 5);
    gl.uniform2i(u.uOrg, x, y); gl.uniform1i(u.uSS, src.ss ?? 1); gl.uniform1i(u.uMasked, src.mask ? 1 : 0); gl.uniform2f(u.uSize, w, h); gl.uniform1i(u.uDither, o.dither === false ? 0 : 1); gl.uniform1i(u.uTone, src.tone ? 1 : 0); gl.uniform1f(u.uExposure, src.exposure || 1); gl.uniform4fv(u.uBack, src.back || [0, 0, 0, 0]); gl.uniform1f(u.uWide, bound(o.outlineWidth, 1, 12, 2 * (o.dpr || seen.dpr || 1))); gl.uniform4fv(u.uLine, o.outlineColor || [.1, .56, .74, 1]);
    gl.drawArrays(gl.TRIANGLES, 0, 3); gl.disable(gl.SCISSOR_TEST); gl.activeTexture(gl.TEXTURE5); gl.bindTexture(gl.TEXTURE_2D, null); gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, null); gl.bindVertexArray(null); gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  }
  const area = (o) => { const r = Array.isArray(o.rect) && o.rect.every(Number.isFinite) ? o.rect.map((x) => Math.min(1, Math.max(0, x))) : [0, 0, 1, 1], x = Math.round(r[0] * canvas.width), y = Math.round(r[1] * canvas.height); return { x, y, w: Math.max(1, Math.round((r[0] + r[2]) * canvas.width) - x), h: Math.max(1, Math.round((r[1] + r[3]) * canvas.height) - y) }; };
  function timed(f) {
    let q = null; if (ext.timer && timers.length < 4 && !seen.timing) { q = make('Query'); gl.beginQuery(ext.timer.TIME_ELAPSED_EXT, q); seen.timing = true; } try { return f(); } finally { if (q) { gl.endQuery(ext.timer.TIME_ELAPSED_EXT); seen.timing = false; timers.push(q); } poll(); }
  }
  function poll() { if (!ext.timer) return; const bad = gl.getParameter(ext.timer.GPU_DISJOINT_EXT); while (timers.length && gl.getQueryParameter(timers[0], gl.QUERY_RESULT_AVAILABLE)) { const q = timers.shift(); if (!bad) seen.gpuMs = gl.getQueryParameter(q, gl.QUERY_RESULT) / 1e6; drop(q); } }
  /** Draws into the canvas. rect [x, y, w, h] in parts of the canvas from its upper left draws only there and leaves the rest, for two times side by side. false while the graphics chip is away. */
  function render(camera, o = {}) {
    if (!live) return false; const v = { camera: { ...camera }, o: { ...o }, S }; if (!o.rect || !o.keep) views = []; views.push(v); if (views.length > 8) views.shift();
    if (lost || gl.isContextLost()) return false; const t = performance.now(), a = area(o); if (a.w * a.h > LIMITS.pixels) return false;
    timed(() => { const r = sheet(camera, o, a.w, a.h); finish(r.src, o, null, a.x, canvas.height - a.y - a.h, a.w, a.h); v.lens = r.lens; v.area = a; seen.last = { ...r.count, mode: r.mode, target: r.format, samples: r.samples, supersample: r.twice || r.ss, width: a.w, height: a.h }; }); seen.cpuMs = performance.now() - t; sweep(); return true;
  }
  // Waits for the chip and gives the time of the whole frame. For measuring only.
  function measure(camera, o = {}) { const t = performance.now(); if (!render(camera, o)) return null; gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(4)); return performance.now() - t; }
  function sweep() { const used = new Set(); for (const v of [S, ...views.map((x) => x.S)]) { v.items.forEach((x) => used.add(x.mesh || x.points)); Object.values(v.textures).forEach((x) => used.add(x)); } for (const [k, g] of geo) if (!used.has(k)) { forget(g); geo.delete(k); } for (const [k, g] of tex) if (!used.has(k)) { drop(g.t); drop(g.steps); tex.delete(k); } }

  // Walls and backdrops: far larger than all the rest together. They must not decide how fine the shadows are, and they colour the light around the other things.
  function backdrops(list, around, items) { const big = (b) => len(sub(b.max, b.min)), left = list.filter((x) => Number.isFinite(x.box.min[0])).sort((a, b) => big(b.box) - big(a.box)), out = []; while (left.length > 1 && out.length < 16) { const k = left.findIndex((x) => big(x.box) < big(left[0].box) * .5), rest = around(left.slice(k > 0 && k <= 6 ? k : 1)); const b = left[0].box, thin = Math.min(...sub(b.max, b.min)) < .02 * big(b); if (big(b) < .3 * big(around(items)) || big(b) <= (thin ? 1.15 : 1.5) * big(rest)) break; out.push(left.shift()); } return out; }
  /** meshes: [{id, mesh | points, matrix, mat, visible, size}]; materials by id; textures by key; env: {lights, cube, sky, intensity, exposure}. Wrong input is refused with an error and the old scene stays. */
  function setScene(meshes, materials = {}, textures = {}, env = {}) {
    checkCube(env?.cube); const list = (Array.isArray(meshes) ? meshes : Object.values(meshes || {})).filter((x) => x && x.visible !== false && (x.mesh || x.points)); if (list.length > LIMITS.items) throw new Error(`The scene has ${list.length} parts; this view shows at most ${LIMITS.items}.`);
    const mats = {}; for (const [k, m] of Object.entries(materials instanceof Map ? Object.fromEntries(materials) : materials)) mats[k] = { ...cleanMaterial(m), id: k }; const plain = { ...cleanMaterial({}), id: '' }; let tris = 0;
    const items = list.map((x, i) => {
      const matrix = Float32Array.from(x.matrix || [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]); if (matrix.length !== 16 || !matrix.every(Number.isFinite)) throw new Error(`Part ${x.id ?? i} has no valid place.`);
      const it = { id: x.id ?? i, mesh: x.mesh, points: x.points, matrix, nm: null, mirror: determinant(matrix) < 0, size: x.size, worldSize: x.worldSize, cast: x.cast, mat: mats[x.mat] || plain }, nm = normalMatrix(matrix); it.nm = new Float32Array([nm[0], nm[1], nm[2], nm[4], nm[5], nm[6], nm[8], nm[9], nm[10]]);
      const was = S.items.find((q) => q.id === it.id && (q.mesh || q.points) === (x.mesh || x.points)); let same = !!was; if (was) for (let k = 0; k < 16; k++) if (was.matrix[k] !== matrix[k]) { same = false; break; } it.box = same ? was.box : boxOf((x.mesh || x.points).pos, matrix); it.mid = [0, 1, 2].map((k) => (it.box.min[k] + it.box.max[k]) / 2); it.min = it.box.min; it.max = it.box.max;
      if (x.mesh) { const n = x.mesh.pos.length / 3, idx = x.mesh.idx; if (!was) for (let k = 0; k < idx.length; k++) if (idx[k] >= n) throw new Error(`Part ${it.id} points at a corner that does not exist.`); tris += idx.length / 3; const groups = x.mesh.groups?.length ? x.mesh.groups : [{ start: 0, count: idx.length }]; it.parts = groups.filter((g) => g.count > 0 && g.start >= 0 && g.start + g.count <= idx.length).map((g) => ({ start: g.start, count: g.count, mat: mats[g.mat] || mats[x.mat] || plain })); } else it.parts = [];
      const whole = (q) => q.mat.alpha === 1 && !q.mat.map, twice = (y) => y.parts.every((q) => q.mat.double); if (same && it.parts.every(whole) && was.parts.every(whole) && twice(it) === twice(was)) it.hide = was.hide;
      return it; });
    if (tris > LIMITS.triangles) throw new Error(`The scene has ${tris} triangles; this view draws at most ${LIMITS.triangles}.`);
    const around = (xs) => { if (!xs.length) return null; const b = { min: [Infinity, Infinity, Infinity], max: [-Infinity, -Infinity, -Infinity] }; for (const x of xs) for (let k = 0; k < 3; k++) { b.min[k] = Math.min(b.min[k], x.box.min[k]); b.max[k] = Math.max(b.max[k], x.box.max[k]); } return b; };
    const lights = (Array.isArray(env.lights) ? env.lights : Object.values(env.lights || {})).slice(0, LIMITS.lights).map(cleanLight), oldEnv = S.env, bounds = around(items.filter((x) => Number.isFinite(x.box.min[0]))); if (bounds) bounds.things = items.map((x) => x.box).filter((b) => Number.isFinite(b.min[0]));
    // A wide floor would take all of the shadow picture for itself. It counts only as far as other things reach.
    const flatOnes = items.filter((x) => x.mesh && x.box.max[1] - x.box.min[1] < .02 * Math.max(x.box.max[0] - x.box.min[0], x.box.max[2] - x.box.min[2])), rest = items.filter((x) => x.mesh && !flatOnes.includes(x)), wide = backdrops(rest, around, items.filter((x) => Number.isFinite(x.box.min[0]))), core = rest.filter((x) => !wide.includes(x)), casters = around(core.length ? core : rest.length ? rest : items.filter((x) => x.mesh));
    S = { glowing: [], items, materials: mats, textures: Object.fromEntries(Object.entries(textures instanceof Map ? Object.fromEntries(textures) : textures).slice(0, LIMITS.textures)), lights, env, bounds, casters, flat: flatOnes, wide, key: S.key + 1, triangles: tris };
    for (const l of lights) if (l.kind === 1) for (const it of items) if (it.mat && it.parts.some((q) => Math.max(...q.mat.emit) > .02) && [0, 1, 2].every((k) => l.pos[k] >= it.box.min[k] && l.pos[k] <= it.box.max[k])) l.wide = Math.min(...sub(it.box.max, it.box.min)) / 2;
    // Things that glow light the others a little, as lamps without a shadow, as long as there is room for them. A lamp with a light inside has its light already.
    for (const it of items) for (const q of it.parts) { if (!(Math.max(...q.mat.emit) > .02) || S.glowing.length + lights.length >= LIMITS.lights || S.wide.includes(it) || lights.some((l) => l.kind && [0, 1, 2].every((k) => l.pos[k] >= it.box.min[k] - 1e-6 && l.pos[k] <= it.box.max[k] + 1e-6))) continue; const [x, y, z] = sub(it.box.max, it.box.min), area = (x * y + y * z + z * x) * .27 * q.count / it.mesh.idx.length; S.glowing.push({ of: it, at: it.mid, size: Math.max(1e-4, Math.max(x, y, z) / 2), light: q.mat.emit.map((e) => Math.min(e, 60) * area) }); }
    if (envs && (oldEnv.cube !== env.cube || JSON.stringify(oldEnv.sky) !== JSON.stringify(env.sky))) { [envs.src, envs.sharp, envs.soft].forEach(drop); envs = null; }
    return { items: items.length, triangles: tris, lights: lights.length };
  }
  const ascii = (code) => code.replace(/[^\x00-\x7f]/g, ' ');
  // The text without its comments, line by line as it was, for the checks. Comments are found in one pass from left to right, as the driver does it; a backslash, which could split the end of a comment, is refused everywhere.
  function withoutNotes(code) { return code.replace(/\/\/[^\n]*|\/\*[\s\S]*?(?:\*\/|$)/g, (x) => ' ' + x.replace(/[^\n]/g, '')); }
  /** Tries an own surface function. When it does not compile, the picture keeps the last good one and the reason comes back. material '' or '*' means all. source null takes it away. */
  function compileMaterial(source, material = '*') {
    const id = material || '*'; if (source == null) { const old = custom.get(id); sources.delete(id); custom.delete(id); if (old) drop(old.p); return { ok: true, log: '' }; }
    const code = String(source), bare = withoutNotes(code); let why = '';
    if (code.length > LIMITS.source) why = `The shader is longer than ${LIMITS.source} characters.`; else if (/#/.test(bare) || code.includes('\\')) why = 'The signs # and \\ are not allowed here.'; else if (/\b(for|while|do)\b/.test(bare)) why = 'Loops are not allowed here, so that a frame always ends in time.'; else if (/\b(uniform|layout|discard|main)\b|gl_FragDepth/.test(bare)) why = 'Only functions and constants are allowed here.'; else if (!/\bvoid\s+surface\s*\(\s*inout\s+Surface\s+\w+\s*\)/.test(bare)) why = 'A function "void surface(inout Surface s)" is needed.'; else if (/[^\x00-\x7f]/.test(bare)) why = 'Only plain ASCII characters are allowed outside comments.';
    if (why) return { ok: false, log: why }; if (lost) return { ok: false, log: 'The graphics chip is not available right now.' };
    const x = mainProgram(ascii(code)); if (!x.p) return { ok: false, log: x.log.replace(/ERROR: 0:(\d+)/g, 'Line $1') }; const e = gl.getError(); if (e) { drop(x.p); return { ok: false, log: 'The graphics driver refused the shader (' + e + ').' }; }
    const old = custom.get(id); custom.set(id, x); sources.set(id, code); if (old) drop(old.p); return { ok: true, log: '' };
  }

  // ---- Asking what is at a place
  function viewAt(x, y) { const k = canvas.width / css[0], q = canvas.height / css[1], px = x * k, py = y * q; for (let i = views.length - 1; i >= 0; i--) { const v = views[i], a = area(v.o); if (px >= a.x && py >= a.y && px < a.x + a.w && py < a.y + a.h) return { v, a, x: px - a.x, y: py - a.y }; } return null; }
  /** The ray through a place of the canvas in CSS pixels, from the last picture drawn there: {o, d}. */
  function ray(x, y) { const at = viewAt(x, y); if (!at) return null; const L = lens(at.v.camera, at.a.w / at.a.h, at.v.S.bounds), n = [at.x / at.a.w * 2 - 1, 1 - at.y / at.a.h * 2], a = apply(L.inv, [n[0], n[1], -1]), b = apply(L.inv, [n[0], n[1], 1]); return { o: a, d: norm(sub(b, a)), lens: L, S: at.v.S }; }
  /** What is under this place: {object, face, bary, point, normal, uv, material, depth, front} or null. Counted from the mesh itself, so it is exact at every size and scale. */
  function pick(x, y) {
    const r = ray(x, y); if (!r) return null; const { o, d } = r; let best = null, limit = Infinity;
    for (const it of r.S.items) {
      if (!it.mesh) continue; let lo = 0, hi = limit; for (let k = 0; k < 3; k++) { const i = 1 / d[k]; let a = (it.box.min[k] - 1e-9 - o[k]) * i, b = (it.box.max[k] + 1e-9 - o[k]) * i; if (a > b) [a, b] = [b, a]; if (a > lo) lo = a; if (b < hi) hi = b; } if (!(lo <= hi)) continue;
      const m = invert(it.matrix); if (!m) continue; const O = apply(m, o), Q = apply(m, add3(o, d)), D = sub(Q, O), { pos, idx } = it.mesh;
      for (const q of it.parts) for (let i = q.start; i < q.start + q.count; i += 3) {
        const a = idx[i] * 3, b = idx[i + 1] * 3, c = idx[i + 2] * 3, ax = pos[a], ay = pos[a + 1], az = pos[a + 2], ex = pos[b] - ax, ey = pos[b + 1] - ay, ez = pos[b + 2] - az, fx = pos[c] - ax, fy = pos[c + 1] - ay, fz = pos[c + 2] - az, hx = D[1] * fz - D[2] * fy, hy = D[2] * fx - D[0] * fz, hz = D[0] * fy - D[1] * fx, k = ex * hx + ey * hy + ez * hz;
        if (!k || !q.mat.double && k < 0) continue; const s = 1 / k, sx = O[0] - ax, sy = O[1] - ay, sz = O[2] - az, v = s * (sx * hx + sy * hy + sz * hz); if (v < -1e-9 || v > 1 + 1e-9) continue;
        const qx = sy * ez - sz * ey, qy = sz * ex - sx * ez, qz = sx * ey - sy * ex, w = s * (D[0] * qx + D[1] * qy + D[2] * qz); if (w < -1e-9 || v + w > 1 + 1e-9) continue; const t = s * (fx * qx + fy * qy + fz * qz); if (t < 0 || t >= limit) continue; limit = t; best = { it, i, q, v, w };
      }
    }
    if (!best) return null; const { it, i, q } = best, v_ = Math.min(1, Math.max(0, best.v)), w_ = Math.min(1 - v_, Math.max(0, best.w)), { pos, idx, uv } = it.mesh, V = [0, 1, 2].map((k) => apply(it.matrix, [pos[idx[i + k] * 3], pos[idx[i + k] * 3 + 1], pos[idx[i + k] * 3 + 2]])), t = limit, w = [1 - v_ - w_, v_, w_], point = o.map((x_, k) => x_ + d[k] * t);
    const n = norm(cross(sub(V[1], V[0]), sub(V[2], V[0]))).map((x_) => it.mirror ? -x_ : x_); return { object: it.id, face: i / 3, bary: w, point, normal: n, uv: uv ? [0, 1].map((k) => w[0] * uv[idx[i] * 2 + k] + w[1] * uv[idx[i + 1] * 2 + k] + w[2] * uv[idx[i + 2] * 2 + k]) : null, material: q.mat.id, depth: dot(sub(point, r.lens.eye), r.lens.fwd), front: dot(n, d) < 0 };
  }
  /** The point of a cloud under a place in CSS pixels: {object, index, point, distance} or null. Only points of the last picture count (what is clipped or left out is not in it), nothing behind a solid thing, and of several the one in front. index counts within the cloud that was given to setScene. reach: how many pixels beside a small point still count. */
  function pickPoint(x, y, reach = 4) {
    const at = viewAt(x, y); if (!at) return null; const { v, a } = at, L = lens(v.camera, a.w / a.h, v.S.bounds), per = canvas.width / css[0], wall = pick(x, y), W = a.w / per, H = a.h / per, px = at.x / per, py = at.y / per; let on = null, by = null;
    for (const it of v.S.items) { if (!it.points) continue; const m = multiply(L.vp, it.matrix), { pos } = it.points, world = bound(it.worldSize, 0, 100, 0), size = bound(it.size, 0, 200, 3);
      for (let i = 0; i + 2 < pos.length; i += 3) { const X = pos[i], Y = pos[i + 1], Z = pos[i + 2], w = m[3] * X + m[7] * Y + m[11] * Z + m[15]; if (!(w > L.near)) continue; const dx = ((m[0] * X + m[4] * Y + m[8] * Z + m[12]) / w * .5 + .5) * W - px, dy = (.5 - (m[1] * X + m[5] * Y + m[9] * Z + m[13]) / w * .5) * H - py, off = Math.hypot(dx, dy), half = Math.max(.5, (world ? world * H / 2 / Math.tan(L.fov / 2) / w : size) / 2); if (off > half + reach) continue;
        if (wall && w > wall.depth * (1 + 1e-6) + (world || w * size / H * Math.tan(L.fov / 2)) * .5) continue; const c = { it, i, w, off }; if (off <= half) { if (!on || w < on.w) on = c; } else if (!by || off < by.off) by = c; } }
    const c = on || by; if (!c) return null; const p = apply(c.it.matrix, c.it.points.pos.subarray ? [...c.it.points.pos.subarray(c.i, c.i + 3)] : c.it.points.pos.slice(c.i, c.i + 3)); return { object: c.it.id, index: c.i / 3, point: p, distance: len(sub(p, L.eye)) };
  }
  const withView = (v, f) => { const now = S; S = v.S; try { return f(); } finally { S = now; } };
  /** The pixel under a place in CSS pixels: its own coordinates, what the target stores (linear, premultiplied) and what is shown. radius n also gives the (2n+1) x (2n+1) shown pixels around it, first row on top. */
  function readPixel(x, y, o = {}) {
    if (lost || !live) return null; const at = viewAt(x, y); if (!at) return null; const { v, a } = at, px = Math.floor(at.x), py = Math.floor(at.y), n = Math.round(bound(o.radius, 0, 16, 0));
    return withView(v, () => { const r = sheet(v.camera, v.o, a.w, a.h), out = target('shown', a.w, a.h, 'rgba8', 0, false); finish(r.src, v.o, out.f, 0, 0, a.w, a.h); const one = new Uint8Array(4), size = 2 * n + 1, block = new Uint8Array(size * size * 4), row = new Uint8Array(4);
      gl.bindFramebuffer(gl.FRAMEBUFFER, out.f); gl.readPixels(px, a.h - 1 - py, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, one); if (n) for (let j = 0; j < size; j++) for (let i = 0; i < size; i++) { const X = px - n + i, Y = py - n + j; if (X < 0 || Y < 0 || X >= a.w || Y >= a.h) continue; gl.readPixels(X, a.h - 1 - Y, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, row); block.set(row, (j * size + i) * 4); }
      const f = r.T.format !== 'srgb8', raw = f ? new Float32Array(4) : new Uint8Array(4), sum = [0, 0, 0, 0]; gl.bindFramebuffer(gl.FRAMEBUFFER, r.T.f); for (let j = 0; j < r.ss; j++) for (let i = 0; i < r.ss; i++) { gl.readPixels(px * r.ss + i, (a.h - 1 - py) * r.ss + j, 1, 1, gl.RGBA, f ? gl.FLOAT : gl.UNSIGNED_BYTE, raw); for (let k = 0; k < 4; k++) sum[k] += (f ? raw[k] : k < 3 ? srgbToLinear(raw[k] / 255) : raw[k] / 255) / (r.ss * r.ss); } gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      return { x: px + a.x, y: py + a.y, rgba: [...unpremultiply([...one].map((q) => q / 255))].map((q) => Math.round(q * 255)), premultiplied: [...one], linear: sum, stage: { target: r.T.format, bits: { srgb8: 8, rgba16f: 16, rgba32f: 32 }[r.T.format], samples: r.samples, supersample: r.twice || r.ss, output: 'sRGB, 8 bits' }, ...(n ? { block: { size, data: block } } : {}) }; });
  }
  const readAll = (f, w, h, float) => { const raw = float ? new Float32Array(w * h * 4) : new Uint8Array(w * h * 4); gl.bindFramebuffer(gl.FRAMEBUFFER, f); gl.pixelStorei(gl.PACK_ALIGNMENT, 1); gl.readPixels(0, 0, w, h, gl.RGBA, float ? gl.FLOAT : gl.UNSIGNED_BYTE, raw); gl.bindFramebuffer(gl.FRAMEBUFFER, null); return raw; };
  /** Shown colours as straight sRGB with the first row on top, from a picture that is ready to be put together. */
  function readOut(src, o, w, h, depth) {
    const wide = depth === 16 && cap.formats.rgba16f.ok, out = target('capture', w, h, wide ? cap.formats.rgba32f.ok ? 'rgba32f' : 'rgba16f' : 'rgba8', 0, false); finish(src, { ...o, dither: wide ? false : o.dither }, out.f, 0, 0, w, h);
    const raw = readAll(out.f, w, h, wide), max = wide ? 65535 : 255, data = wide ? new Uint16Array(w * h * 4) : new Uint8Array(w * h * 4); for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const i = ((h - 1 - y) * w + x) * 4, j = (y * w + x) * 4, a = wide ? raw[i + 3] : raw[i + 3] / 255; if (!(a > 0)) continue; for (let k = 0; k < 3; k++) data[j + k] = Math.min(max, Math.round((wide ? raw[i + k] : raw[i + k] / 255) / a * max)); data[j + 3] = Math.min(max, Math.round(a * max)); }
    const used = out.format; [out.t, out.f].forEach(drop); targets.delete('capture'); return { width: w, height: h, data, depth: wide ? 16 : 8, stored: used };
  }
  /** With depth of field, a picture that is kept is the mean of many sharp ones, each from another place on the lens. So edges in front of others stay right. */
  function through(camera, set, w, h) {
    const f = set.post && set.post.focus, one = () => sheet(camera, set, w, h, 'still'); if (!opts.post || seen.light || !f || !(f.distance > 0) || set.aa !== 'supersample' || (set.mode || 'solid') !== 'solid' || storedFormat(set) === 'srgb8' || !ext.blend && storedFormat(set) === 'rgba32f') return one();
    const L = lens(camera, w / h, S.bounds), R = Math.min(.05, .006 / Math.tan(L.fov / 2) / bound(f.stop, .7, 64, 4)), N = w * h > 3e6 ? 16 : w * h < 9e4 ? 12 : 32, sharp = { ...set, post: { ...set.post, focus: null } }, at = add3(L.eye, L.fwd.map((x) => x * f.distance)); let r = null, T = null; P.copy ||= need(FULL, HEAD + 'uniform sampler2D uImg;out vec4 o;void main(){o=texelFetch(uImg,ivec2(gl_FragCoord.xy),0);}');
    for (let i = 0; i < N; i++) { const q = Math.sqrt((i + .5) / N) * R, a = i * 2.39996323, eye = L.eye.map((x, k) => x + L.right[k] * q * Math.cos(a) + L.up[k] * q * Math.sin(a)); r = sheet({ ...camera, eye, target: at }, sharp, w, h, 'still'); if (!r.src.finish) return one();
      if (!T) { T = target('lens', r.src.w, r.src.h, r.T.format, 0, false); gl.bindFramebuffer(gl.FRAMEBUFFER, T.f); gl.clearBufferfv(gl.COLOR, 0, [0, 0, 0, 0]); } gl.bindFramebuffer(gl.FRAMEBUFFER, T.f); gl.viewport(0, 0, r.src.w, r.src.h); gl.disable(gl.DEPTH_TEST); gl.disable(gl.CULL_FACE); gl.disable(gl.SCISSOR_TEST); gl.enable(gl.BLEND); gl.blendColor(0, 0, 0, 1 / N); gl.blendFunc(gl.CONSTANT_ALPHA, gl.ONE); gl.useProgram(P.copy.p); gl.bindVertexArray(P.none); gl.activeTexture(gl.TEXTURE0); gl.bindSampler(0, null); gl.bindTexture(gl.TEXTURE_2D, r.src.t); gl.uniform1i(P.copy.u.uImg, 0); gl.drawArrays(gl.TRIANGLES, 0, 3); gl.disable(gl.BLEND); gl.enable(gl.DEPTH_TEST); gl.bindTexture(gl.TEXTURE_2D, P.white); }
    gl.bindFramebuffer(gl.FRAMEBUFFER, null); return { ...r, src: { ...r.src, t: T.t } };
  }
  /** A picture of the last view in any size: {width, height, data, depth, rendered}. data has straight alpha, first row on top; 16 bits come as Uint16Array. */
  function capture(o = {}) {
    if (lost || !live || !views.length) return null; const v = views[views.length - 1], w = Math.round(bound(o.w ?? o.width, 1, 8192, canvas.width)), h = Math.round(bound(o.h ?? o.height, 1, 8192, canvas.height)), deep = (o.depth ?? 8) === 16; if (w * h > LIMITS.pixels || w > cap.maxTexture || h > cap.maxTexture) throw new Error('This picture is larger than the graphics chip can draw.');
    const set = { ...v.o, ...(o.options || {}), rect: null, dpr: h / css[1] }; if (o.transparent) { set.background = null; set.skybox = false; } if (deep) { set.target = '32f'; set.aa = set.aa === 'off' ? 'off' : 'supersample'; } else if ((!set.target || set.target === '16f') && set.aa === 'supersample' && w * h <= 4e6) set.target = '32f'; // a picture to keep is counted finely, whatever it is kept in
    return withView(v, () => { const r = through(o.camera || v.camera, set, w, h), got = readOut(r.src, set, w, h, deep ? 16 : 8); for (const k of ['still', 'stillmask', 'stillpart', 'stillpartmask', 'stillwhole', 'stillwholemask', 'lens']) { const x = targets.get(k); if (x) { [x.t, x.f, x.rf, x.rc, x.rd, x.z].forEach(drop); targets.delete(k); } } return { ...got, rendered: r.format }; });
  }
  function resize(w, h, dpr = globalThis.devicePixelRatio || 1) { const side = Math.min(LIMITS.side, cap?.maxTexture || LIMITS.side), k = Math.min(bound(dpr, .25, 4, 1), side / Math.max(w, h, 1), Math.sqrt(LIMITS.pixels / 4 / Math.max(1, w * h))), W = Math.max(1, Math.round(w * k)), H = Math.max(1, Math.round(h * k)); css = [Math.max(1, w), Math.max(1, h)]; seen.dpr = k; if (canvas.width !== W) canvas.width = W; if (canvas.height !== H) canvas.height = H; return { width: W, height: H, scale: k }; }
  function stats() { if (!lost && live) poll(); let bytes = 0; if (!lost && live) { for (const g of geo.values()) bytes += g.bytes; for (const g of tex.values()) bytes += g.bytes; for (const g of targets.values()) bytes += g.bytes; bytes += (shadows?.bytes || 0) + (envs?.bytes || 0) + (rooms?.bytes || 0) + (skyMaps?.bytes || 0) + (grounds?.bytes || 0); } return { lost, cpuMs: seen.cpuMs ?? null, gpuMs: seen.gpuMs, bytes, objects: made?.size || 0, shadowDraws: shadows?.draws || 0, sceneTriangles: S.triangles || 0, items: S.items.length, cullError: seen.cullError || null, post: seen.post || null, ...(seen.last || {}) }; }
  /** Gives everything back. keep: leave the context itself alone, for tests. */
  function dispose(keep) { if (!live) return; hooks.dispose.forEach((f) => f()); live = false; canvas.removeEventListener('webglcontextlost', onLost); canvas.removeEventListener('webglcontextrestored', onBack); film?.dispose(); if (made) { for (const o of [...made.keys()]) drop(o); } geo?.clear(); tex?.clear(); targets?.clear(); envs = shadows = rooms = skyMaps = grounds = null; views = []; S = empty(); if (!keep) gl.getExtension('WEBGL_lose_context')?.loseContext(); }
  return { capabilities: () => ({ ...cap }), setScene, render, measure, pick, pickPoint, ray, readPixel, capture, resize, compileMaterial, surfaceSource: (id = '*') => sources.get(id) || sources.get('*') || SURFACE, shaderSource: (id = '*') => ({ vertex: VERT, fragment: FRAG(ascii(sources.get(id) || sources.get('*') || SURFACE)) }), stats, dispose, isLost: () => lost, setQuality: (q) => { seen.light = q === 'light'; seen.shadowSize = seen.light ? 1024 : 2048; },
    // For the ray tracer only
    inner: { gl, make, drop, build, finish, finishing, readOut, surroundings, texture, lamp, behind, hooks, FULL, HEAD, scene: () => S, area, target, air, wants, glasses, SPARK, view: () => views[views.length - 1], size: () => [canvas.width, canvas.height], unit: (o, h) => h ? h / css[1] : unit(o), cap: () => cap, none: () => P.none, alive: () => live && !lost } };
}
