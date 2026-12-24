// Terminal screen: turns program output into rows of cells. No page access here, so it can be tested alone.
// Titles, links and clipboard requests sent by programs are read and ignored on purpose.
const PLAIN=Object.freeze({}),LINES={q:'─',x:'│',l:'┌',k:'┐',m:'└',j:'┘',t:'├',u:'┤',v:'┴',w:'┬',n:'┼',a:'▒',o:'⎺',s:'⎽','`':'◆','~':'·'}
const WIDE=/^[ᄀ-ᅟ⺀-〾ぁ-㏿㐀-䶿一-鿿ꀀ-꓏가-힣豈-﫿︰-﹯＀-｠￠-￦\u{1f300}-\u{1f64f}\u{1f680}-\u{1f6ff}\u{1f900}-\u{1f9ff}\u{20000}-\u{3fffd}]/u,ZERO=/^[\p{Mn}\p{Me}​-‏︀-️]/u
class Screen{
 constructor(cols,rows,reply=()=>{}){this.cols=cols;this.rows=rows;this.reply=reply;this.history=[];this.trimmed=0;this.reset()}
 reset(){this.style=PLAIN;this.grid=this.blank(this.rows);this.other=null;this.x=this.y=0;this.top=0;this.bottom=this.rows-1;this.wrap=false;this.saved=null;this.state='';this.args='';this.hidden=false;this.appKeys=false;this.paste=false;this.autowrap=true;this.insert=false;this.lines=false;this.tabs=null;this.dirty=new Set();this.all=true;this.last=' '}
 line(){let s=this.style.b?Object.freeze({b:this.style.b}):PLAIN;return Array.from({length:this.cols},()=>[' ',s])}
 blank(n){return Array.from({length:n},()=>this.line())}
 touch(y){this.dirty.add(y)}
 resize(cols,rows){
  if(cols===this.cols&&rows===this.rows)return
  let fit=g=>{for(let l of g){while(l.length<cols)l.push([' ',PLAIN]);l.length=cols}}
  this.cols=cols
  while(this.grid.length>rows){if(this.y<this.grid.length-1&&this.grid.at(-1).every(c=>c[0]===' '))this.grid.pop();else{let l=this.grid.shift();if(!this.other)this.keep(l);this.y=Math.max(0,this.y-1)}}
  while(this.grid.length<rows)this.grid.push(this.line())
  fit(this.grid);if(this.other){let g=this.other.grid;while(g.length>rows){if(this.other.y<g.length-1)g.pop();else{this.keep(g.shift());this.other.y--}}while(g.length<rows)g.push(this.line());fit(g)}
  this.rows=rows;this.top=0;this.bottom=rows-1;this.x=Math.min(this.x,cols-1);this.y=Math.min(this.y,rows-1);this.wrap=false;this.all=true
 }
 keep(l){this.history.push(l);if(this.history.length>3000){this.history.shift();this.trimmed++}}
 up(n=1){for(;n-->0;){let l=this.grid.splice(this.top,1)[0];if(!this.top&&!this.other)this.keep(l);this.grid.splice(this.bottom,0,this.line())}this.all=true}
 down(n=1){for(;n-->0;){this.grid.splice(this.bottom,1);this.grid.splice(this.top,0,this.line())}this.all=true}
 feed(){if(this.y===this.bottom)this.up();else if(this.y<this.rows-1)this.y++}
 put(ch){
  if(this.lines&&LINES[ch])ch=LINES[ch]
  if(ZERO.test(ch)){let at=Math.max(0,this.wrap?this.x:this.x-1);if(this.grid[this.y][at][0]===''&&at)at--;let c=this.grid[this.y][at];if(c[0]!==' '&&c[0].length<12){c[0]+=ch;this.touch(this.y)}return}
  let w=WIDE.test(ch)?2:1
  if(this.wrap||this.x+w>this.cols){if(this.autowrap){this.x=0;this.feed()}else this.x=this.cols-w;this.wrap=false}
  let l=this.grid[this.y]
  if(this.insert){l.splice(this.x,0,...Array.from({length:w},()=>[' ',PLAIN]));l.length=this.cols}
  if(l[this.x][0]===''&&this.x)l[this.x-1]=[' ',l[this.x-1][1]]
  if(l[this.x+w]?.[0]==='')l[this.x+w]=[' ',l[this.x+w][1]]
  l[this.x]=[ch,this.style];if(w===2)l[this.x+1]=['',this.style]
  this.last=ch;this.touch(this.y);this.x+=w;if(this.x>=this.cols){this.x=this.cols-1;this.wrap=true}
 }
 write(text){
  for(let ch of text){
   let c=ch.codePointAt(0)
   if(this.state==='osc'||this.state==='str'){if(c===7&&this.state==='osc'||c===0x9c||c===24)this.state='';else if(c===27)this.state='end';continue}
   if(this.state==='end'){this.state='';if(ch==='\\')continue;this.escape(ch);continue}
   if(c===27){this.state='esc';this.args='';continue}
   if(c<32){if(c===24||c===26)this.state='';else this.control(c);continue}
   if(c===127)continue
   if(this.state==='esc')this.escape(ch)
   else if(this.state==='set'){if(this.args==='(')this.lines=ch==='0';this.state=''}
   else if(this.state==='csi'){if(c>=0x40){this.state='';this.sequence(ch,this.args)}else if(this.args.length<200)this.args+=ch}
   else this.put(ch)
  }
 }
 control(c){
  if(c===8){this.x=Math.max(0,this.x-1);this.wrap=false}
  else if(c===9){this.x=Math.min(this.cols-1,(this.x>>3)+1<<3);this.wrap=false}
  else if(c>=10&&c<=12){this.feed();this.wrap=false}
  else if(c===13){this.x=0;this.wrap=false}
  else if(c===14)this.lines=true
  else if(c===15)this.lines=false
 }
 escape(ch){
  this.state=''
  if(ch==='['){this.state='csi';this.args=''}
  else if(ch===']')this.state='osc'
  else if('PX^_'.includes(ch))this.state='str'
  else if('()*+#% '.includes(ch)){this.state='set';this.args=ch}
  else if(ch==='7')this.store()
  else if(ch==='8')this.restore()
  else if(ch==='D')this.feed()
  else if(ch==='E'){this.x=0;this.feed()}
  else if(ch==='M'){if(this.y===this.top)this.down();else if(this.y)this.y--}
  else if(ch==='c'){this.reset()}
 }
 store(){this.saved=[this.x,this.y,this.style,this.lines]}
 restore(){[this.x,this.y,this.style,this.lines]=this.saved||[0,0,PLAIN,false];this.x=Math.min(this.x,this.cols-1);this.y=Math.min(this.y,this.rows-1);this.wrap=false}
 go(x,y){this.x=Math.max(0,Math.min(this.cols-1,x));this.y=Math.max(0,Math.min(this.rows-1,y));this.wrap=false}
 clear(y,from,to){let s=this.line()[0][1],l=this.grid[y];for(let i=Math.max(0,from);i<Math.min(to,this.cols);i++)l[i]=[' ',s];this.touch(y)}
 sequence(f,raw){
  let mark=/^[?>=!<]/.test(raw)?raw[0]:'',mid=/[ -\/]$/.test(raw),p=raw.replace(/^[?>=!<]/,'').split(';').map(v=>parseInt(v)||0),n=Math.min(Math.max(1,p[0]),9999),{x,y}=this
  if(mid){if(f==='p'&&raw==='!')this.reset();return}
  if(mark==='?'&&(f==='h'||f==='l')){for(let v of p)this.mode(v,f==='h');return}
  if(mark==='>'&&f==='c')return this.reply('\x1b[>0;0;0c')
  if(mark)return
  let edge=()=>y>=this.top&&y<=this.bottom
  if(f==='A')this.go(x,Math.max(y>=this.top?this.top:0,y-n))
  else if(f==='B'||f==='e')this.go(x,Math.min(y<=this.bottom?this.bottom:this.rows-1,y+n))
  else if(f==='C'||f==='a')this.go(x+n,y)
  else if(f==='D')this.go(x-n,y)
  else if(f==='E')this.go(0,y+n)
  else if(f==='F')this.go(0,y-n)
  else if(f==='G'||f==='`')this.go(n-1,y)
  else if(f==='d')this.go(x,n-1)
  else if(f==='H'||f==='f')this.go(Math.max(1,p[1]||1)-1,n-1)
  else if(f==='J'){if(p[0]===3){this.trimmed+=this.history.length;this.history=[];this.all=true}else{if(p[0]===0)this.clear(y,x,this.cols);if(p[0]===1)this.clear(y,0,x+1);for(let i=0;i<this.rows;i++)if(p[0]===2||p[0]===0&&i>y||p[0]===1&&i<y)this.clear(i,0,this.cols)}}
  else if(f==='K')this.clear(y,p[0]===0?x:0,p[0]===1?x+1:this.cols)
  else if(f==='X')this.clear(y,x,x+n)
  else if(f==='P'||f==='@'){let l=this.grid[y];n=Math.min(n,this.cols-x);if(f==='P'){l.splice(x,n);while(l.length<this.cols)l.push([' ',PLAIN])}else{l.splice(x,0,...Array.from({length:n},()=>[' ',PLAIN]));l.length=this.cols}this.touch(y)}
  else if((f==='L'||f==='M')&&edge()){n=Math.min(n,this.bottom-y+1);for(;n-->0;)if(f==='L'){this.grid.splice(this.bottom,1);this.grid.splice(y,0,this.line())}else{this.grid.splice(y,1);this.grid.splice(this.bottom,0,this.line())}this.x=0;this.all=true}
  else if(f==='S')this.up(Math.min(n,this.rows))
  else if(f==='T')this.down(Math.min(n,this.rows))
  else if(f==='b')for(n=Math.min(n,this.cols*this.rows);n-->0;)this.put(this.last)
  else if(f==='r'){let a=Math.max(1,p[0])-1,b=Math.min(p[1]||this.rows,this.rows)-1;if(a<b){this.top=a;this.bottom=b;this.go(0,0)}}
  else if(f==='s')this.store()
  else if(f==='u')this.restore()
  else if(f==='h'||f==='l'){if(p[0]===4)this.insert=f==='h'}
  else if(f==='n'){if(p[0]===6)this.reply('\x1b['+(y+1)+';'+(x+1)+'R');if(p[0]===5)this.reply('\x1b[0n')}
  else if(f==='c')this.reply('\x1b[?1;2c')
  else if(f==='m')this.colour(raw)
 }
 mode(v,on){
  if(v===1)this.appKeys=on
  else if(v===7)this.autowrap=on
  else if(v===25){this.hidden=!on;this.touch(this.y)}
  else if(v===2004)this.paste=on
  else if(v===1048)on?this.store():this.restore()
  else if(v===47||v===1047||v===1049){
   if(on&&!this.other){this.other={grid:this.grid,x:this.x,y:this.y,style:this.style};this.style=PLAIN;this.grid=this.blank(this.rows)}
   else if(!on&&this.other){({grid:this.grid,x:this.x,y:this.y,style:this.style}=this.other);this.other=null}
   this.top=0;this.bottom=this.rows-1;this.wrap=false;this.all=true
  }
 }
 colour(raw){
  let s={...this.style},v=raw.split(/[;:]/).map(a=>parseInt(a)||0),flags={1:'bold',2:'dim',3:'italic',4:'under',7:'swap',8:'hide',9:'strike'},off={22:['bold','dim'],23:['italic'],24:['under'],27:['swap'],28:['hide'],29:['strike']}
  for(let i=0;i<v.length;i++){let n=v[i]
   if(!n)s={}
   else if(flags[n])s[flags[n]]=1
   else if(off[n])for(let k of off[n])delete s[k]
   else if(n>=30&&n<38)s.f=n-30
   else if(n>=40&&n<48)s.b=n-40
   else if(n>=90&&n<98)s.f=n-82
   else if(n>=100&&n<108)s.b=n-92
   else if(n===39)delete s.f
   else if(n===49)delete s.b
   else if(n===38||n===48){let k=n===38?'f':'b';if(v[i+1]===5){let c=v[i+2]&255;s[k]=c<16?c:c>231?'#'+(8+(c-232)*10).toString(16).padStart(2,'0').repeat(3):'#'+[36,6,1].map(d=>{let q=Math.floor((c-16)/d)%6;return(q?55+q*40:0).toString(16).padStart(2,'0')}).join('');i+=2}else if(v[i+1]===2){s[k]='#'+v.slice(i+2,i+5).map(c=>(c&255).toString(16).padStart(2,'0')).join('').padEnd(6,'0');i+=4}}
  }
  this.style=Object.freeze(s)
 }
 text(){return[...this.history,...this.grid].map(l=>l.map(c=>c[0]).join('').trimEnd()).join('\n').trimEnd()}
}
function keyBytes(e,app=false){
 const k=e.key,arrows={ArrowUp:'A',ArrowDown:'B',ArrowRight:'C',ArrowLeft:'D',Home:'H',End:'F'},mod=1+(e.shiftKey?1:0)+(e.altKey?2:0)+(e.ctrlKey?4:0)
 if(e.metaKey)return k==='ArrowLeft'?'\x01':k==='ArrowRight'?'\x05':k==='Backspace'?'\x15':null
 if(e.altKey&&!e.ctrlKey&&!e.shiftKey&&(k==='ArrowLeft'||k==='ArrowRight'))return k==='ArrowLeft'?'\x1bb':'\x1bf'
 if(arrows[k])return mod>1?'\x1b[1;'+mod+arrows[k]:(app?'\x1bO':'\x1b[')+arrows[k]
 if(k==='Enter')return e.altKey?'\x1b\r':'\r'
 if(k==='Backspace')return e.altKey?'\x1b\x7f':'\x7f'
 if(k==='Tab')return e.shiftKey?'\x1b[Z':'\t'
 if(k==='Escape')return'\x1b'
 const tilde={Insert:2,Delete:3,PageUp:5,PageDown:6,F5:15,F6:17,F7:18,F8:19,F9:20,F10:21,F11:23,F12:24}
 if(tilde[k])return'\x1b['+tilde[k]+(mod>1?';'+mod:'')+'~'
 if(/^F[1-4]$/.test(k))return'\x1bO'+'PQRS'[k[1]-1]
 if(e.ctrlKey&&!e.altKey&&k.length===1){let c=k.toUpperCase().charCodeAt(0);if(k===' ')return'\0';if(c>=64&&c<=95)return String.fromCharCode(c-64);if(k==='/')return'\x1f';if(k==='?')return'\x7f'}
 return null
}
// A pasted end-of-paste marker could smuggle in commands, so control characters other than tab and newline are dropped.
const pasteBytes=(text,bracketed)=>{let t=text.replace(/\r?\n/g,'\r').replace(/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/g,'');return bracketed?'\x1b[200~'+t+'\x1b[201~':t}
