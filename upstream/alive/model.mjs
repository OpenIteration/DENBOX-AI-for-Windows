// Reads denbo.glb and works out where his parts are. Only arithmetic: no page, no network.
// It takes the part of the GLB format that the export writes: triangles with 16 bit corners, joints, and clips. Everything else is refused.
const KINDS={5120:[Int8Array,'getInt8',1,127],5122:[Int16Array,'getInt16',2,32767],5123:[Uint16Array,'getUint16',2,65535],5126:[Float32Array,'getFloat32',4,1]},WIDE={SCALAR:1,VEC3:3,VEC4:4}
const need=(ok,why)=>{if(!ok)throw new Error('3D figure: '+why)}
export function readModel(data){
 const bytes=data instanceof Uint8Array?data:new Uint8Array(data),view=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength),u32=at=>view.getUint32(at,true)
 need(bytes.length>28&&bytes.length<1_500_000,'size');need(u32(0)===0x46546c67&&u32(4)===2&&u32(8)===bytes.length&&u32(16)===0x4e4f534a,'not a GLB file')
 const start=28+u32(12);need(start<bytes.length&&u32(start-4)===0x004e4942,'no data');const g=JSON.parse(new TextDecoder().decode(bytes.subarray(20,20+u32(12))))
 need((g.extensionsRequired??[]).every(x=>x==='KHR_mesh_quantization')&&!g.images&&!g.skins&&g.buffers.length===1&&!g.buffers[0].uri,'unknown parts')
 const numbers=(i,raw)=>{
  const a=g.accessors[i],b=g.bufferViews[a.bufferView],[Kind,get,size,most]=KINDS[a.componentType]??[],wide=WIDE[a.type];need(Kind&&wide&&!a.sparse,'numbers')
  const step=b.byteStride??wide*size,at=start+(b.byteOffset??0)+(a.byteOffset??0),n=a.count;need(n>0&&at+step*(n-1)+wide*size<=bytes.length,'data ends too early')
  const share=a.normalized&&!raw,all=share?new Float32Array(n*wide):new Kind(n*wide);for(let k=0;k<n;k++)for(let j=0;j<wide;j++){const v=view[get](at+k*step+j*size,true);all[k*wide+j]=share?v/most:v}
  return all}
 const joints=[],at=new Map(),nodes=g.nodes;need(nodes.length<200,'too many parts')
 const walk=(i,parent)=>{const n=nodes[i];if(n.mesh!==undefined){joints[parent].mesh=n.mesh;joints[parent].size=n.scale[0];return}need(!at.has(i),'parts in a circle');at.set(i,joints.length);const me=joints.push({name:n.name,parent,move:n.translation??[0,0,0],turn:n.rotation??[0,0,0,1],mesh:-1,size:1})-1;for(const c of n.children??[])walk(c,me)}
 walk(g.scenes[0].nodes[0],-1)
 const solids=joints.flatMap((j,joint)=>j.mesh<0?[]:g.meshes[j.mesh].primitives.map(p=>({joint,size:j.size,material:g.materials[p.material].name,points:numbers(p.attributes.POSITION),normals:numbers(p.attributes.NORMAL,true),shade:numbers(p.attributes._SHADE,true),index:numbers(p.indices)})))
 for(const s of solids)need(s.index.every(i=>i<s.points.length/3),'corners')
 const clips={};for(const a of g.animations)clips[a.name]={tracks:a.channels.map(c=>{const s=a.samplers[c.sampler],path={translation:'move',rotation:'turn'}[c.target.path];need(path&&at.has(c.target.node),'movement');return{joint:at.get(c.target.node),path,values:numbers(s.output)}}),length:g.accessors[a.samplers[0].input].max[0],frames:g.accessors[a.samplers[0].input].count}
 return{joints,solids,clips,colors:g.materials.map(m=>[m.name,m.pbrMetallicRoughness.baseColorFactor.slice(0,3)]),by:Object.fromEntries(joints.map((j,i)=>[j.name,i]))}
}
export const mul=(a,b,o=new Float32Array(16))=>{for(let c=0;c<4;c++)for(let r=0;r<4;r++)o[c*4+r]=a[r]*b[c*4]+a[4+r]*b[c*4+1]+a[8+r]*b[c*4+2]+a[12+r]*b[c*4+3];return o}
export const place=(m,[i,j,k,w],s=[1,1,1],o=new Float32Array(16))=>{o.set([(1-2*(j*j+k*k))*s[0],2*(i*j+k*w)*s[0],2*(i*k-j*w)*s[0],0,2*(i*j-k*w)*s[1],(1-2*(i*i+k*k))*s[1],2*(j*k+i*w)*s[1],0,2*(i*k+j*w)*s[2],2*(j*k-i*w)*s[2],(1-2*(i*i+j*j))*s[2],0,m[0],m[1],m[2],1]);return o}
export const qmul=([a,b,c,d],[e,f,g,h])=>[d*e+a*h+b*g-c*f,d*f-a*g+b*h+c*e,d*g+a*f-b*e+c*h,d*h-a*e-b*f-c*g]
export const about=(axis,degrees)=>{const a=degrees*Math.PI/360,q=[0,0,0,Math.cos(a)];q[axis]=Math.sin(a);return q}
// A turn made smaller or larger: from no turn (0) to the whole turn (1).
export function part([x,y,z,w],share){if(w<0){x=-x;y=-y;z=-z;w=-w}const s=Math.hypot(x,y,z);if(s<1e-6)return[0,0,0,1];const a=Math.atan2(s,w)*share,k=Math.sin(a)/s;return[x*k,y*k,z*k,Math.cos(a)]}
export const through=(m,[x,y,z])=>[m[0]*x+m[4]*y+m[8]*z+m[12],m[1]*x+m[5]*y+m[9]*z+m[13],m[2]*x+m[6]*y+m[10]*z+m[14]]
/** One moment of one track: numbers between its two nearest frames. */
export function moment(track,frame,frames){
 const n=track.path==='turn'?4:3,i=Math.min(frames-1,Math.max(0,Math.floor(frame))),j=Math.min(frames-1,i+1),f=Math.min(1,Math.max(0,frame-i)),v=track.values,o=[];let side=1
 if(n===4){let d=0;for(let k=0;k<4;k++)d+=v[i*4+k]*v[j*4+k];side=d<0?-1:1}
 for(let k=0;k<n;k++)o[k]=v[i*n+k]*(1-f)+side*v[j*n+k]*f
 if(n===4){const l=Math.hypot(...o);for(let k=0;k<4;k++)o[k]/=l}
 return o
}
