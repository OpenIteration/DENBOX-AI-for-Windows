// The last steps of a picture, like a real lens and film: a restrained glow, depth of field, a filmic curve and a little grain.
// It works on linear light with premultiplied alpha in RGBA16F, and in RGBA8 (kept as sRGB, so dark tones stay smooth) where that is not possible.
// Nothing here moves by itself: the same picture and options always give the same result.
import { TONE } from './gl.mjs';

export const POST_LIMITS = { levels: 6, blur: 32, side: 8192, scale: 4 };
/** What the workspace uses for a finished picture. In Lightweight, post does not run at all. */
export const POST_LOOK = { bloom: { strength: .09, threshold: 1, knee: .5, spread: .78 }, exposure: 1, focus: null, grain: .12, tone: 'filmic' };

const HEAD = '#version 300 es\nprecision highp float;precision highp int;precision highp sampler2D;\n';
const FULL = HEAD + 'out vec2 at;void main(){vec2 q=vec2(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.);at=q*.5+.5;gl_Position=vec4(q,0.,1.);}';
// uPack: in 8 bits, light up to uPack is kept as 0..1. The small noise hides the steps between two stored values.
const COMMON = `
uniform float uPack,uTurn;uniform int uEight;
float noise(vec2 p){return fract(52.9829189*fract(dot(floor(p),vec2(.06711056,.00583715))));}
// Different in every step and colour: the same pattern twice would add up to coloured bands.
vec3 chance(){uvec3 v=uvec3(gl_FragCoord.xy,uTurn)*1664525u+1013904223u;v.x+=v.y*v.z;v.y+=v.z*v.x;v.z+=v.x*v.y;v^=v>>16u;v.x+=v.y*v.z;v.y+=v.z*v.x;v.z+=v.x*v.y;return vec3(v>>8u)/16777216.;}
vec4 take(vec4 c){return vec4(c.rgb*uPack,c.a);}
vec4 keep(vec4 c){
 if(uEight==0)return vec4(min(max(c.rgb,0.),vec3(6e4)),c.a);
 vec3 x=max(c.rgb/uPack,0.);x/=max(1.,max(x.r,max(x.g,x.b)));vec3 d=(chance()-.5)/255.;
 return vec4(clamp(x+step(1e-5,x)*d*max(2.3*pow(x+1e-6,vec3(.58)),vec3(.077)),0.,1.),clamp(c.a,0.,1.));}
float lum(vec3 c){return dot(c,vec3(.2126,.7152,.0722));}
float top(vec3 c){return max(c.r,max(c.g,c.b));}
`;
// Distance along the view in metres, and how unsharp that is: a real lens, as half the blur in dots of the finished picture. Below zero is in front of the focus.
const LENS = `
uniform sampler2D uDepth;uniform vec4 uLens;uniform vec2 uRange;uniform int uMetres;
float metres(float z){return uMetres>0?z:uRange.x*uRange.y/max(uRange.y-z*(uRange.y-uRange.x),1e-6);}
float unsharp(float z){float m=max(metres(z),1e-4);return clamp(uLens.y*(m-uLens.x)/m,-uLens.z,uLens.z);}
float depthAt(ivec2 p,vec2 size){ivec2 s=textureSize(uDepth,0);return texelFetch(uDepth,clamp(ivec2((vec2(p)+.5)*vec2(s)/size),ivec2(0),s-1),0).r;}
`;

// The picture in the size of the result. Finer dots of a supersampled one are weighed so that one very bright dot cannot spoil an edge.
const RESOLVE = HEAD + COMMON + `uniform sampler2D uImg;uniform int uScale;out vec4 o;
void main(){ivec2 p=ivec2(gl_FragCoord.xy)*uScale;vec4 s=vec4(0.);float n=0.;
 for(int y=0;y<uScale;y++)for(int x=0;x<uScale;x++){vec4 c=texelFetch(uImg,p+ivec2(x,y),0);float w=1./(1.+top(c.rgb));s+=c*w;n+=w;}o=keep(s/n);}`;

// Half size, colour and unsharpness. The nearest of four dots decides, and dots at another depth do not mix in.
const SPLIT = HEAD + COMMON + LENS + `uniform sampler2D uImg;uniform float uInPack;uniform float uEdge;layout(location=0) out vec4 o;layout(location=1) out vec4 oC;
// A dot on an edge counts as the nearer thing: otherwise its bright colour would be spread out as if it lay further back.
float nearest(ivec2 p,vec2 size){float k=1e9;ivec2 m=textureSize(uDepth,0);for(int i=0;i<4;i++)k=min(k,unsharp(texelFetch(uDepth,clamp(ivec2((vec2(p)+.5+(vec2(i&1,i>>1)*2.-1.)*uEdge)*vec2(m)/size),ivec2(0),m-1),0).r));return k;}
void main(){ivec2 p=ivec2(gl_FragCoord.xy)*2,m=textureSize(uImg,0)-1;vec2 size=vec2(m+1);vec4 c[4];float k[4];float best=1e9;
 for(int i=0;i<4;i++){ivec2 q=min(p+ivec2(i&1,i>>1),m);c[i]=texelFetch(uImg,q,0);c[i].rgb*=uInPack;k[i]=nearest(q,size);best=min(best,k[i]);}
 vec4 s=vec4(0.);float n=0.;for(int i=0;i<4;i++){float w=exp(-abs(k[i]-best)*.8)/(1.+top(c[i].rgb)*.02);s+=c[i]*w;n+=w;}
 o=keep(s/n);oC=vec4(best/uLens.z*.5+.5,0.,0.,1.);}`;
// The largest blur in front of the focus, per tile and then with the tiles around it: only there the wide search for the foreground runs.
const TILE = HEAD + `uniform sampler2D uC;uniform int uTile;out vec4 o;
void main(){ivec2 p=ivec2(gl_FragCoord.xy)*uTile,m=textureSize(uC,0)-1;float a=0.;
 for(int y=0;y<uTile;y++)for(int x=0;x<uTile;x++)a=max(a,1.-2.*texelFetch(uC,min(p+ivec2(x,y),m),0).r);o=vec4(a,0.,0.,1.);}`;
const AROUND = HEAD + `uniform sampler2D uC;out vec4 o;
void main(){ivec2 p=ivec2(gl_FragCoord.xy),m=textureSize(uC,0)-1;float a=0.;
 for(int y=-1;y<2;y++)for(int x=-1;x<2;x++)a=max(a,texelFetch(uC,clamp(p+ivec2(x,y),ivec2(0),m),0).r);o=vec4(a,0.,0.,1.);}`;
// Two round searches: rings for the clear disc behind the focus, a sunflower spiral in front. Behind the focus: only what is unsharp itself reaches this dot, so a sharp edge leaves no halo.
// In front of it: every dot spreads over its own disc, and the sum of the discs is how much the foreground covers.
// The points are the same for every dot; FILL closes the gaps between its points. That keeps the discs of small lights even and round, without noise.
const GATHER = HEAD + COMMON + `uniform sampler2D uImg,uC,uNear;uniform float uMax;uniform int uTaps,uTile,uRings;layout(location=0) out vec4 oFar;layout(location=1) out vec4 oNear;
// Behind the focus colours are read smoothly, so small lights become round. A reading that touches something sharp shows in the smooth depth and does not count.
vec4 dot_(sampler2D t,vec2 q){ivec2 m=textureSize(t,0);return texelFetch(t,clamp(ivec2(q*vec2(m)),ivec2(0),m-1),0);}
float back(vec2 q){float z=(dot_(uC,q).r*2.-1.)*uMax,s=(textureLod(uC,q,0.).r*2.-1.)*uMax;return z>0.&&s<z*.85-.1?0.:z;}
void main(){vec2 size=vec2(textureSize(uImg,0)),here=gl_FragCoord.xy/size;ivec2 p=ivec2(gl_FragCoord.xy);
 float mine=(texelFetch(uC,p,0).r*2.-1.)*uMax,n=float(uTaps);
 vec4 near=vec4(0.);float reach=texelFetch(uNear,min(p/uTile,textureSize(uNear,0)-1),0).r*uMax;
 vec4 c=take(texelFetch(uImg,p,0)),far=c;
 // Under the soft edge of the foreground the picture has a gap; it is filled with what lies around it further back.
 if(mine<-.5){vec4 s=vec4(0.);float k=0.;for(int i=0;i<uTaps;i++){float r=sqrt((float(i)+.5)/n)*reach*1.5,a=float(i)*2.39996323;vec2 q=here+vec2(cos(a),sin(a))*r/size;
   float w=step(mine*.5,back(q))/(1.+r*r);s+=take(textureLod(uImg,q,0.))*w;k+=w;}if(k>0.)far=s/k;}
 // A real lens gathers a little more light at the rim of the disc.
 if(mine>.5){vec4 s=c;float k=1.;for(int j=1;j<=uRings;j++){float t=float(j)/float(uRings),r=t*mine;int m=6*j;for(int i=0;i<m;i++){float a=(float(i)+.5*float(j&1))*6.2831853/float(m);vec2 q=here+vec2(cos(a),sin(a))*r/size;
   float z=back(q),w=clamp(z-r+1.,0.,1.)*(.85+.4*t*t*t*t);s+=take(textureLod(uImg,q,0.))*w;k+=w;}}far=s/k;}
 if(reach>1.){vec3 s=vec3(0.);float k=0.;for(int i=0;i<uTaps;i++){float r=sqrt((float(i)+.5)/n)*reach,a=float(i)*2.39996323;vec2 q=here+vec2(cos(a),sin(a))*r/size;
   float z=-(dot_(uC,q).r*2.-1.)*uMax;if(z<1.2)continue;float w=smoothstep(r-1.,r+1.,z)*smoothstep(1.2,2.5,z)*reach*reach/(n*z*z);s+=take(dot_(uImg,q)).rgb*w;k+=w;}
  if(k>0.)near=vec4(s/k,1.)*min(k,1.);}
 oFar=keep(far);oNear=keep(near);}`;
const FILL = HEAD + COMMON + `uniform sampler2D uFar,uNear,uC,uAround;uniform float uMax;uniform int uTaps,uTile;layout(location=0) out vec4 oFar;layout(location=1) out vec4 oNear;
void main(){vec2 size=vec2(textureSize(uFar,0)),here=gl_FragCoord.xy/size;ivec2 p=ivec2(gl_FragCoord.xy);float mine=(texelFetch(uC,p,0).r*2.-1.)*uMax,gap=1.9/sqrt(float(uTaps)),reach=texelFetch(uAround,min(p/uTile,textureSize(uAround,0)-1),0).r*uMax;
 vec4 far=take(texelFetch(uFar,p,0)),near=take(texelFetch(uNear,p,0));float k=1.;
 if(abs(mine)>.5||reach>1.){float a=abs(mine)*gap,b=reach*gap;for(int i=0;i<18;i++){float t=i<6?float(i)*1.0471976+.3:float(i)*.5235988,r=i<6?.5:1.;vec2 d=vec2(cos(t),sin(t))*r/size;
  float w=step(abs(mine)*.6,abs((textureLod(uC,here+d*a,0.).r*2.-1.)*uMax));far+=take(textureLod(uFar,here+d*a,0.))*w;k+=w;near+=take(textureLod(uNear,here+d*b,0.));}near/=19.;}
 oFar=keep(far/k);oNear=keep(near);}`;
// Everything together in full size. Small blurs are made here from the full picture; only wide ones come from the half-size steps, so fine lines soften evenly.
const FOCUS = HEAD + COMMON + LENS + `uniform sampler2D uImg,uFar,uNear,uC,uAround;uniform float uInPack;uniform int uTile;out vec4 o;
vec4 soft(sampler2D t,vec2 q,vec2 d){return take((textureLod(t,q+d*vec2(-.5,-.5),0.)+textureLod(t,q+d*vec2(.5,-.5),0.)+textureLod(t,q+d*vec2(-.5,.5),0.)+textureLod(t,q+d*vec2(.5,.5),0.))*.25);}
// The half-size picture made smooth again, only from dots that lie as far back as this one, so a sharp edge does not show as steps.
vec4 behind(vec2 x,float k){ivec2 m=textureSize(uFar,0)-1,b=ivec2(floor(x));vec4 s=vec4(0.);float n=0.;for(int j=-1;j<2;j++)for(int i=-1;i<2;i++){ivec2 q=b+ivec2(i,j);vec2 e=abs(vec2(q)+.5-x);q=clamp(q,ivec2(0),m);
  float z=(texelFetch(uC,q,0).r*2.-1.)*uLens.z,w=max(1.5-e.x,0.)*max(1.5-e.y,0.)*(k<0.||z>k*.4?1.:1e-4);s+=take(texelFetch(uFar,q,0))*w;n+=w;}
 // Right at a sharp edge there may be nothing from further back that close: then it is looked for a little further out.
 if(n<.05&&k>=0.)for(int i=0;i<16;i++){float a=float(i)*.7853982+float(i/8)*.39,r=i<8?2.4:4.;ivec2 q=clamp(ivec2(floor(x+vec2(cos(a),sin(a))*r)),ivec2(0),m);float w=(texelFetch(uC,q,0).r*2.-1.)*uLens.z>k*.4?1./r:0.;s+=take(texelFetch(uFar,q,0))*w;n+=w;}
 return s/n;}
vec4 small(vec4 c,vec2 size,float k){vec4 s=vec4(0.);float sum=0.;
 for(int i=0;i<24;i++){float r=sqrt((float(i)+.5)/24.)*3.,a=float(i)*2.39996323;vec2 q=gl_FragCoord.xy+vec2(cos(a),sin(a))*r;float z=unsharp(depthAt(ivec2(floor(q)),size)),own=z<k?-z:k<0.?-k:k>4.5?0.:min(z,k);
  if(own<.05)continue;float e=min(own,3.),w=clamp(e-r+.5,0.,1.)*9./(24.*max(e*e,.6))*(z<k?1.-smoothstep(2.4,5.,-z):1.);vec4 x=textureLod(uImg,q/size,0.);x.rgb*=uInPack;s+=x*w;sum+=w;}
 return sum<1.?s+c*(1.-sum):s/sum;}
void main(){ivec2 p=ivec2(gl_FragCoord.xy);vec2 size=vec2(textureSize(uImg,0)),half_=vec2(textureSize(uFar,0)),q=gl_FragCoord.xy/(half_*2.),d=1./half_;
 vec4 c=texelFetch(uImg,p,0);c.rgb*=uInPack;
 // Four depths per dot where the picture was drawn finer: a smooth edge stays smooth.
 float k=-1e9,f=0.;ivec2 m=textureSize(uDepth,0);for(int i=0;i<4;i++){float z=unsharp(texelFetch(uDepth,clamp(ivec2((gl_FragCoord.xy+vec2(i&1,i>>1)*.5-.25)*vec2(m)/size),ivec2(0),m-1),0).r);k=max(k,z);f+=smoothstep(2.2,4.5,abs(z));}
 float reach=texelFetch(uAround,min(p/(2*uTile),textureSize(uAround,0)-1),0).r*uLens.z;
 if(f<3.99&&(abs(k)>.3||reach>.3))c=small(c,size,k);
 // On the edge of something sharp the picture already holds a part of the sharp background: that part is taken out before the unsharp one goes in.
 if(f>0.){vec4 b=behind(gl_FragCoord.xy*.5,k);if(f>3.99)c=b;else{vec4 s=vec4(0.);float w=0.;for(int i=0;i<8;i++){float a=float(i)*.7853982;ivec2 e=clamp(p+ivec2(round(vec2(cos(a),sin(a))*2.2)),ivec2(0),ivec2(size)-1);float z=unsharp(depthAt(e,size)),v=k>0.?step(k*.7,z):0.;s+=texelFetch(uImg,e,0)*v;w+=v;}
  if(w>0.){s/=w;s.rgb*=uInPack;c=max(c-min(s,c)*f*.25,0.)+b*f*.25;}else c=mix(c,b,f*.25);}}
 vec4 n=soft(uNear,q,d);o=keep(n+c*(1.-n.a));}`;

// Glow: only light above the threshold, made smaller step by step and put together again.
const BRIGHT = HEAD + COMMON + `uniform sampler2D uImg;uniform vec3 uCut;uniform vec2 uStep;uniform float uInPack;in vec2 at;out vec4 o;
void main(){vec3 s=vec3(0.);float n=0.;for(int i=0;i<4;i++){vec2 q=at+uStep*(vec2(i&1,i>>1)*2.-1.);vec3 c=textureLod(uImg,q,0.).rgb*uInPack*uCut.z;
  float t=top(c),e=clamp(t-uCut.x+uCut.y,0.,2.*uCut.y);e=e*e/(4.*uCut.y+1e-4);c*=max(e,t-uCut.x)/max(t,1e-4);c=min(c,vec3(64.));float w=1./(1.+top(c));s+=c*w;n+=w;}o=keep(vec4(s/n,1.));}`;
const DOWN = HEAD + COMMON + `uniform sampler2D uImg;uniform vec2 uStep;in vec2 at;out vec4 o;
vec3 g(float x,float y){return textureLod(uImg,at+uStep*vec2(x,y),0.).rgb;}
void main(){vec3 s=g(0.,0.)*.125+(g(-1.,-1.)+g(1.,-1.)+g(-1.,1.)+g(1.,1.))*.125+(g(-2.,0.)+g(2.,0.)+g(0.,-2.)+g(0.,2.))*.0625+(g(-2.,-2.)+g(2.,-2.)+g(-2.,2.)+g(2.,2.))*.03125;o=keep(vec4(s*uPack,1.));}`;
const TENT = `vec3 tent(sampler2D t,vec2 q,vec2 d){vec3 s=textureLod(t,q,0.).rgb*4.;
 s+=(textureLod(t,q+vec2(d.x,0.),0.).rgb+textureLod(t,q-vec2(d.x,0.),0.).rgb+textureLod(t,q+vec2(0.,d.y),0.).rgb+textureLod(t,q-vec2(0.,d.y),0.).rgb)*2.;
 s+=textureLod(t,q+d,0.).rgb+textureLod(t,q-d,0.).rgb+textureLod(t,q+vec2(d.x,-d.y),0.).rgb+textureLod(t,q+vec2(-d.x,d.y),0.).rgb;return s/16.;}`;
const UP = HEAD + COMMON + TENT + 'uniform sampler2D uImg;uniform vec2 uStep;uniform float uMix;in vec2 at;out vec4 o;void main(){o=keep(vec4(tent(uImg,at,uStep)*uPack,1.));o.a=uMix;}';

// The film, our own curve: the same thin veil of grey is taken off as in tone() of the renderer, so switching this on does not change the middle colours. Shadows get a soft toe, highlights roll off. Tones are mostly kept, so brass stays brass.
const FILM = HEAD + TONE + COMMON + TENT + `uniform sampler2D uImg,uGlow;uniform float uInPack,uStrength,uExposure,uGrain,uSeed,uSize;uniform vec2 uStep;uniform ivec2 uOrg;uniform int uTone,uEncode,uDither;in vec2 at;out vec4 o;
vec3 curve(vec3 x){const float m=.22,l=.4,s=m+l,c=1.08;vec3 toe=m*pow(max(x,0.)/m,vec3(c)),end=1.-(1.-s)*exp(-(x-s)/(1.-s)),w0=1.-smoothstep(0.,m,x),w2=step(vec3(s),x);return toe*w0+x*(1.-w0)*(1.-w2)+end*w2;}
vec3 filmic(vec3 c){c=unveil(c);float t=top(c);if(t<=0.)return vec3(0.);return clamp(mix(c*(curve(vec3(t)).r/t),curve(c),.55),0.,1.);}
uint mixed(uvec3 v){v=v*1664525u+1013904223u;v.x+=v.y*v.z;v.y+=v.z*v.x;v.z+=v.x*v.y;v^=v>>16u;v.x+=v.y*v.z;v.y+=v.z*v.x;v.z+=v.x*v.y;return v.z;}
float speck(ivec2 p){return float(mixed(uvec3(p+4096,int(uSeed)))>>8u)/16777215.-.5;}
float value(vec2 q){ivec2 i=ivec2(floor(q));vec2 f=fract(q);f=f*f*(3.-2.*f);return mix(mix(speck(i),speck(i+ivec2(1,0)),f.x),mix(speck(i+ivec2(0,1)),speck(i+ivec2(1,1)),f.x),f.y);}
void main(){ivec2 p=ivec2(gl_FragCoord.xy)-uOrg;vec4 s=texelFetch(uImg,p,0);s.rgb*=uInPack*uExposure;vec3 g=uStrength>0.?tent(uGlow,at,uStep)*uPack*uStrength:vec3(0.);
 float a=1.-(1.-s.a)*(1.-min(top(g),1.));vec3 c=a>1e-5?(s.rgb+g)/a:vec3(0.);
 if(uTone==1)c=filmic(c);else if(uTone==2)c=tone(c);
 if(uGrain>0.){vec2 q=vec2(p)/uSize;float v=value(q)*.75+value(q*2.03+17.)*.5,l=sqrt(clamp(lum(c),0.,1.));c=max(c+c*v*uGrain*.22*(1.-l*.72),0.);}
 if(uEncode>0){c=encode(c);if(uDither>0)c=clamp(c+(noise(vec2(p))-.5)*.94/255.,0.,1.);}
 o=vec4(c*a,a);}`;

const num = (x, a, b, d) => Math.min(b, Math.max(a, Number.isFinite(x) ? x : d));
/** Options as bounded numbers. bloom: false, a strength or {strength, threshold, knee, spread}; focus: null or {distance in metres, stop, fov in degrees, max}. */
export function cleanPost(o = {}) {
  o = o || {}; const D = POST_LOOK, b = o.bloom === undefined ? D.bloom : o.bloom === true ? D.bloom : typeof o.bloom === 'number' ? { strength: o.bloom } : o.bloom || { strength: 0 }, f = o.focus;
  return {
    bloom: { strength: num(b.strength, 0, 1, D.bloom.strength), threshold: num(b.threshold, 0, 20, D.bloom.threshold), knee: num(b.knee, 0, 1, D.bloom.knee), spread: num(b.spread, 0, .95, D.bloom.spread) },
    exposure: num(o.exposure, .01, 50, D.exposure), grain: num(o.grain, 0, 1, D.grain), seed: Math.floor(num(o.seed, 0, 1e6, 1)), dpr: num(o.dpr, .25, 4, 1), dither: o.dither !== false,
    focus: f && Number.isFinite(f.distance) && f.distance > 0 ? { distance: num(f.distance, .06, 1e4, 1), stop: num(f.stop, .7, 64, 4), fov: num(f.fov, 5, 120, 40), max: num(f.max, 0, .05, .028) } : null,
    tone: ['filmic', 'neutral', 'none'].includes(o.tone) ? o.tone : D.tone,
  };
}
/** Half the blur in dots of something at `metres`, for a frame 24 mm high: below zero in front of the focus. The same numbers as in the shader. */
export function blurAt(focus, metres, height) {
  const f = cleanPost({ focus }).focus; if (!f) return 0; const long = .012 / Math.tan(f.fov * Math.PI / 360), k = long * long / (f.stop * Math.max(.01, f.distance - long)) / .024 * height / 2, most = num(f.max * height, 0, POST_LIMITS.blur * 2, 0);
  return Math.min(most, Math.max(-most, k * (metres - f.distance) / Math.max(1e-4, metres)));
}

/**
 * post.run(input, output, options) -> {ok, format, bloom, focus, note}
 * input: {texture, width, height, scale, float, depth, near, far, metres}. Linear light, premultiplied; width and height are those of the texture, scale is how many of
 *   its dots make one dot of the result (supersampling). float: false when the texture is an 8-bit sRGB one. depth: a depth texture, or one with metres when metres is true.
 * output: {framebuffer, x, y, width, height, encode}. No framebuffer is the canvas. encode: false keeps linear light, for a later step that draws outlines and writes sRGB.
 * options: see cleanPost. opts.format '8' uses RGBA8 also where RGBA16F works.
 */
export function createPost(gl, opts = {}) {
  let live = true, stale = true, P = {}, T = new Map(), wide = false, format = null, vao = null, linear = null, nearest = null, size = [0, 0], last = null, log = '', turn = 0;
  const onLost = () => { stale = true; }, canvas = gl.canvas; canvas?.addEventListener?.('webglcontextlost', onLost);
  const SOURCES = { resolve: RESOLVE, split: SPLIT, tile: TILE, around: AROUND, gather: GATHER, fill: FILL, focus: FOCUS, bright: BRIGHT, down: DOWN, up: UP, film: FILM };

  function works(kind) {
    const t = gl.createTexture(), f = gl.createFramebuffer(); gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, t); gl.texStorage2D(gl.TEXTURE_2D, 1, kind, 4, 4);
    gl.bindFramebuffer(gl.FRAMEBUFFER, f); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0); const ok = gl.checkFramebufferStatus(gl.FRAMEBUFFER) === gl.FRAMEBUFFER_COMPLETE;
    gl.bindTexture(gl.TEXTURE_2D, null); gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.deleteFramebuffer(f); gl.deleteTexture(t); return ok;
  }
  // Also after the graphics chip came back: everything old is gone then and is made again.
  function start() {
    P = {}; T = new Map(); log = ''; gl.getExtension('EXT_color_buffer_float') || gl.getExtension('EXT_color_buffer_half_float'); wide = opts.format !== '8' && opts.format !== 8 && works(gl.RGBA16F); format = wide ? 'RGBA16F' : 'RGBA8';
    vao = gl.createVertexArray(); const sampler = (k) => { const s = gl.createSampler(); for (const [a, b] of [[gl.TEXTURE_MIN_FILTER, k], [gl.TEXTURE_MAG_FILTER, k], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.samplerParameteri(s, a, b); return s; };
    linear = sampler(gl.LINEAR); nearest = sampler(gl.NEAREST); stale = false;
  }
  function program(name) {
    if (P[name]) return P[name]; const p = gl.createProgram(), parts = [[gl.VERTEX_SHADER, FULL], [gl.FRAGMENT_SHADER, SOURCES[name]]].map(([k, code]) => { const s = gl.createShader(k); gl.shaderSource(s, code); gl.compileShader(s); gl.attachShader(p, s); return s; });
    gl.linkProgram(p); const ok = gl.getProgramParameter(p, gl.LINK_STATUS), why = ok ? '' : parts.map((s) => gl.getShaderInfoLog(s) || '').join('') + (gl.getProgramInfoLog(p) || ''); parts.forEach((s) => gl.deleteShader(s));
    if (!ok) { gl.deleteProgram(p); throw new Error('Post step "' + name + '": ' + (why.trim() || 'the graphics driver refused it.')); }
    const u = {}; for (let i = 0, n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i < n; i++) { const k = gl.getActiveUniform(p, i).name; u[k] = gl.getUniformLocation(p, k); } return P[name] = { p, u };
  }
  // kinds: 'light' for colours, 'data' for one plain number per dot
  function target(name, w, h, kinds) {
    const had = T.get(name); if (had && had.w === w && had.h === h) return had; if (had) lose(name); const x = { w, h, f: gl.createFramebuffer(), t: [], bytes: 0 }; T.set(name, x); gl.bindFramebuffer(gl.FRAMEBUFFER, x.f); gl.activeTexture(gl.TEXTURE0);
    kinds.forEach((k, i) => { const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t); gl.texStorage2D(gl.TEXTURE_2D, 1, wide ? gl.RGBA16F : k === 'data' ? gl.RGBA8 : gl.SRGB8_ALPHA8, w, h); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0 + i, gl.TEXTURE_2D, t, 0); x.t.push(t); x.bytes += w * h * (wide ? 8 : 4); });
    gl.bindTexture(gl.TEXTURE_2D, null); gl.drawBuffers(kinds.map((_, i) => gl.COLOR_ATTACHMENT0 + i)); if (gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE) throw new Error('There is not enough graphics memory for the finishing steps.'); return x;
  }
  function lose(name) { const x = T.get(name); if (!x) return; x.t.forEach((t) => gl.deleteTexture(t)); gl.deleteFramebuffer(x.f); T.delete(name); }
  const type = { i: 'uniform1i', f: 'uniform1f', v2: 'uniform2f', v3: 'uniform3f', v4: 'uniform4f', o2: 'uniform2i' };
  // images: [uniform, texture, smooth]; values: [kind, uniform, ...numbers]
  function draw(name, to, images, values) {
    const { p, u } = program(name); gl.useProgram(p); if (u.uTurn) gl.uniform1f(u.uTurn, turn += 7); gl.bindFramebuffer(gl.FRAMEBUFFER, to.f ?? null); gl.viewport(to.x || 0, to.y || 0, to.w, to.h);
    images.forEach(([k, t, smooth], i) => { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, t); gl.bindSampler(i, smooth ? linear : nearest); if (u[k]) gl.uniform1i(u[k], i); });
    for (const [kind, k, ...x] of values) if (u[k]) gl[type[kind]](u[k], ...x); gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
  function clean() { if (stale || gl.isContextLost()) return; for (let i = 0; i < 6; i++) { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, null); gl.bindSampler(i, null); } gl.activeTexture(gl.TEXTURE0); gl.disable(gl.BLEND); gl.bindVertexArray(null); gl.useProgram(null); gl.bindFramebuffer(gl.FRAMEBUFFER, null); }

  /** Gives the size and forgets pictures of the old one. run also does this by itself. */
  function resize(w, h) { w = Math.floor(num(w, 1, POST_LIMITS.side, 1)); h = Math.floor(num(h, 1, POST_LIMITS.side, 1)); if (w !== size[0] || h !== size[1]) { release(); size = [w, h]; } return { width: w, height: h }; }
  function release() { if (!stale && !gl.isContextLost()) for (const k of [...T.keys()]) lose(k); T = new Map(); }

  function run(input, output, options) {
    const refuse = (note) => last = { ok: false, format, bloom: false, focus: false, note };
    if (!live || gl.isContextLost()) return refuse('The graphics chip is not available right now.'); if (!input?.texture || !(input.width > 0) || !(input.height > 0)) return refuse('There is no picture to finish.');
    const o = cleanPost(options), scale = Math.floor(num(input.scale, 1, POST_LIMITS.scale, 1)), w = Math.floor(input.width / scale), h = Math.floor(input.height / scale), out = output || {}; let note = '';
    if (w < 1 || h < 1 || w > POST_LIMITS.side || h > POST_LIMITS.side) return refuse('This picture is too large for the finishing steps.');
    try {
      turn = 0; if (stale) start(); resize(w, h); gl.disable(gl.DEPTH_TEST); gl.disable(gl.CULL_FACE); gl.disable(gl.SCISSOR_TEST); gl.disable(gl.BLEND); gl.colorMask(true, true, true, true); gl.bindVertexArray(vao);
      const bright = input.float !== false, pack = wide || !bright ? 1 : 4, base = [['f', 'uPack', pack], ['i', 'uEight', wide ? 0 : 1]]; let img = input.texture, from = 1; // from: what the picture has to be multiplied with
      if (scale > 1) { const t = target('resolved', w, h, ['light']); draw('resolve', t, [['uImg', img]], [['f', 'uPack', pack], ['i', 'uEight', wide ? 0 : 1], ['i', 'uScale', scale]]); img = t.t[0]; from = pack; } else lose('resolved');

      let focused = false; const F = o.focus, range = input.metres || input.near > 0 && input.far > input.near; if (F && !(input.depth && range)) note = 'Depth of field needs the depth of the picture.';
      const most = F ? Math.min(POST_LIMITS.blur * 2, F.max * h) : 0;
      if (F && input.depth && range && most >= 1) {
        const long = .012 / Math.tan(F.fov * Math.PI / 360), k = long * long / (F.stop * Math.max(.01, F.distance - long)) / .024 * h / 2, W = Math.ceil(w / 2), H = Math.ceil(h / 2), max = most / 2, tile = Math.max(2, Math.ceil(max));
        const lens = [['v4', 'uLens', F.distance, k, most, 0], ['v2', 'uRange', input.near || 0, input.far || 1], ['i', 'uMetres', input.metres ? 1 : 0], ['f', 'uInPack', from], ['f', 'uEdge', scale > 1 ? .75 : .25]], rings = max < 6 ? 4 : max < 12 ? 6 : 8, taps = 3 * rings * (rings + 1);
        const half = target('half', W, H, ['light', 'data']), a = target('tiles', Math.ceil(W / tile), Math.ceil(H / tile), ['data']), b = target('around', a.w, a.h, ['data']), g = target('gather', W, H, ['light', 'light']), l = target('fill', W, H, ['light', 'light']), t = target('focused', w, h, ['light']);
        draw('split', half, [['uImg', img], ['uDepth', input.depth]], [...base, ...lens]); draw('tile', a, [['uC', half.t[1]]], [['i', 'uTile', tile]]); draw('around', b, [['uC', a.t[0]]], []);
        draw('gather', g, [['uImg', half.t[0], true], ['uC', half.t[1], true], ['uNear', b.t[0]]], [...base, ['f', 'uMax', max], ['i', 'uRings', rings], ['i', 'uTaps', taps], ['i', 'uTile', tile]]);
        draw('fill', l, [['uFar', g.t[0]], ['uNear', g.t[1], true], ['uC', half.t[1]], ['uAround', b.t[0]]], [...base, ['f', 'uMax', max], ['i', 'uRings', rings], ['i', 'uTaps', taps], ['i', 'uTile', tile]]);
        draw('focus', t, [['uImg', img, true], ['uFar', l.t[0], true], ['uNear', l.t[1], true], ['uDepth', input.depth], ['uC', half.t[1]], ['uAround', b.t[0]]], [...base, ...lens, ['i', 'uTile', tile]]); img = t.t[0]; from = pack; focused = true;
      } else ['half', 'tiles', 'around', 'gather', 'fill', 'focused'].forEach(lose);

      const B = o.bloom, steps = []; let glow = null;
      if (B.strength > 0) {
        let W = w, H = h; for (let i = 0; i < POST_LIMITS.levels; i++) { W = Math.max(1, W >> 1); H = Math.max(1, H >> 1); if (i && Math.min(W, H) < 4) break; steps.push(target('glow' + i, W, H, ['light'])); }
        // An 8-bit picture has nothing above white, so the glow starts just below it there.
        const cut = bright ? B.threshold : Math.min(B.threshold, .92 * o.exposure); draw('bright', steps[0], [['uImg', img, true]], [...base, ['v3', 'uCut', cut, Math.max(.001, cut * B.knee), o.exposure], ['v2', 'uStep', .5 / w, .5 / h], ['f', 'uInPack', from]]);
        for (let i = 1; i < steps.length; i++) draw('down', steps[i], [['uImg', steps[i - 1].t[0], true]], [...base, ['v2', 'uStep', 1 / steps[i - 1].w, 1 / steps[i - 1].h]]);
        gl.enable(gl.BLEND); gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ZERO, gl.ONE); for (let i = steps.length - 1; i > 0; i--) draw('up', steps[i - 1], [['uImg', steps[i].t[0], true]], [...base, ['v2', 'uStep', 1 / steps[i].w, 1 / steps[i].h], ['f', 'uMix', B.spread]]); gl.disable(gl.BLEND); glow = steps[0];
      }
      for (let i = steps.length; i < POST_LIMITS.levels; i++) lose('glow' + i);

      const to = { f: out.framebuffer, x: Math.floor(num(out.x, 0, 1e5, 0)), y: Math.floor(num(out.y, 0, 1e5, 0)), w, h };
      draw('film', to, [['uImg', img], ['uGlow', glow ? glow.t[0] : img, !!glow]], [...base, ['f', 'uInPack', from], ['f', 'uStrength', glow ? B.strength : 0], ['v2', 'uStep', glow ? 1 / glow.w : 0, glow ? 1 / glow.h : 0], ['f', 'uExposure', o.exposure], ['f', 'uGrain', o.grain], ['f', 'uSeed', o.seed], ['f', 'uSize', Math.max(1, 1.35 * o.dpr)],
        ['o2', 'uOrg', to.x, to.y], ['i', 'uTone', { none: 0, filmic: 1, neutral: 2 }[o.tone]], ['i', 'uEncode', out.encode === false ? 0 : 1], ['i', 'uDither', o.dither ? 1 : 0]]);
      return last = { ok: true, format, bloom: !!glow, focus: focused, note };
    } catch (e) { log = String(e.message || e); return refuse(log); } finally { clean(); }
  }
  const stats = () => { let bytes = 0; if (!stale) for (const x of T.values()) bytes += x.bytes; return { format, bytes, width: size[0], height: size[1], log, last }; };
  function dispose() { if (!live) return; live = false; canvas?.removeEventListener?.('webglcontextlost', onLost); if (!stale && !gl.isContextLost()) { release(); Object.values(P).forEach((x) => gl.deleteProgram(x.p)); gl.deleteVertexArray(vao); gl.deleteSampler(linear); gl.deleteSampler(nearest); } P = {}; T = new Map(); stale = true; }
  return { resize, run, release, stats, dispose };
}
