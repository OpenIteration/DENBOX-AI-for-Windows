import base64,hashlib,html,json,pathlib,re,runpy,zlib
P=pathlib.Path
def policy(page):
 # Only scripts with a known fingerprint may run. The page shows model text and can reach a terminal,
 # so text that slips past the sanitizer must still be unable to run anything.
 code=re.findall(r'<script>(.*?)</script>',page,flags=re.S)
 code+=[zlib.decompress(base64.b64decode(c)).decode() for c in re.findall(r'<script type="application/octet-stream" id="sceneCode">(.*?)</script>',page)]   # data until scene.js unpacks and runs it
 body=re.sub(r'<script(?: type="application/octet-stream"[^>]*)?>.*?</script>','',page,flags=re.S)
 code+=[html.unescape(v) for v in re.findall(r'\son\w+="([^"]*)"',body)]
 marks=dict.fromkeys("'sha256-"+base64.b64encode(hashlib.sha256(c.encode()).digest()).decode()+"'" for c in code)
 return re.sub(r"script-src [^;]*;","script-src 'unsafe-hashes' "+' '.join(marks)+';',page,count=1)
def characters():
 # The page gets the public part of characters.py as plain data, so both sides always agree.
 code=P('characters.js').read_text();assert code.count('/*CHARACTERS*/null')==1
 return code.replace('/*CHARACTERS*/null',json.dumps(runpy.run_path('characters.py')['public'](),ensure_ascii=False).replace('</','<\\/'))
def denbo():
 # The robot alive: the modules of alive/ in one function, so that nothing of them gets out but what alive.js uses. His model goes in as data (see build).
 out=[]
 for n in ['model','view','mind','lines','denbo','hands','sounds']:
  code=P('alive/'+n+'.mjs').read_text();code=re.sub(r"^import (\{[^}]*\}) from '\./(\w+)\.mjs';$",r"const \1=parts.\2;",code,flags=re.M)
  code=re.sub(r"^export \{[^}]*\} from .*$",'',code,flags=re.M);names=re.findall(r'^export (?:const|(?:async )?function) (\w+)',code,flags=re.M);code=re.sub(r'^export (?=const|async function|function)','',code,flags=re.M)
  assert names and not re.search(r'^\s*(?:import|export)\b',code,flags=re.M),n
  out.append('parts.'+n+'=(()=>{'+code+'\nreturn{'+','.join(names)+'}})();\n')
 code=P('alive.js').read_text();assert code.count('/*DENBO*/null')==1
 return code.replace('/*DENBO*/null','(()=>{const parts={};\n'+''.join(out)+'return{...parts.denbo,...parts.hands,...parts.lines,...parts.sounds}})()')
def scene():
 # The 3D workspace: the modules of scene/ in one function, each after those it imports from. It goes into the page as data, and scene.js runs it when a scene is opened for the first time.
 out=[];done=set()
 def add(n,way=()):
  if n in done:return
  assert n not in way,'modules import each other: '+' '.join([*way,n])
  code=P('scene/'+n+'.mjs').read_text();imports=re.compile(r"^import (\{[^}]*\}) from '\./(\w+)\.mjs';[ \t]*$",re.M)
  for m in imports.finditer(code):add(m[2],(*way,n))
  done.add(n);code=imports.sub(lambda m:'const '+re.sub(r'(\w+) as (\w+)',r'\1:\2',m[1])+'=parts.'+m[2]+';',code)
  names=re.findall(r'^export (?:const|(?:async )?function) (\w+)',code,flags=re.M);code=re.sub(r'^export (?=const|async function|function)','',code,flags=re.M)
  assert names and not re.search(r'^(?:import|export)\b',code,flags=re.M) and not re.search(r'</script|<!--',code,re.I),n
  out.append('parts.'+n+'=(()=>{'+code+'\nreturn{'+','.join(names)+'}})();\n')
 add('ui');add('story');look=P('scene/scene.css').read_text();assert not re.search(r'</script|<!--',look,re.I)
 return "'use strict';(()=>{const parts={};\n"+''.join(out)+'sceneLoaded(parts)})()',look
def articles():
 # The Help texts are part of the page, so they are there without a model, without a network and also if the app's other half does not answer.
 code=P('help.js').read_text();assert code.count('/*HELP*/null')==1
 # Words of other languages and the single settings come from the list of what the app can do, so both searches know the same ones.
 far=json.loads(P('engine/abilities.json').read_text());rows=[(r['id'],r['name'],re.fullmatch(r'A setting in Preferences, ([^.]+)\.(?: Choices: (.*))?',r['about'])) for r in far['lines'] if r['kind']=='setting'];assert code.count('/*FAR*/null')==1
 put=lambda v:json.dumps(v,ensure_ascii=False).replace('</','<\\/')
 return code.replace('/*HELP*/null',put(json.loads(P('help.json').read_text()))).replace('/*FAR*/null',put(dict(also=far['also'],settings=[[i,n,*m.groups('')] for i,n,m in rows])))
def build():
 markup=P('studio.html').read_text()
 vendor=P('vendor')
 css=(vendor/'katex.min.css').read_text()
 def embed(m):
  return 'url(data:font/woff2;base64,'+base64.b64encode((vendor/m[1]).read_bytes()).decode()+')'
 css=re.sub(r'url\((fonts/[^)]+\.woff2)\)',embed,css)
 tags=''
 for n in ['marked.umd','purify.min','highlight.min','katex.min','auto-render.min','lucide.min']:
  code=(vendor/(n+'.js')).read_text().replace('</script','<\\/script')
  code=re.sub('</script',lambda m:'<'+chr(92)+m[0][1:],code,flags=re.I)
  tags+='<script>'+code+'\n</script>'
 work='<script>'+P('flow.js').read_text()+P('terminal.js').read_text()+P('workspace.js').read_text()+P('agent.js').read_text()+P('work.js').read_text()+P('compcontrol.js').read_text()+P('rest.js').read_text()+P('turn.js').read_text()+P('team.js').read_text()+P('voice.js').read_text()+P('tools.js').read_text()+P('knowledge.js').read_text()+P('assistants.js').read_text()+characters()+denbo()+P('sidebyside.js').read_text()+P('making.js').read_text()+P('health.js').read_text()+P('servers.js').read_text()+P('serving.js').read_text()+P('flight.js').read_text()+P('netuse.js').read_text()+P('safe.js').read_text()+P('hub.js').read_text()+P('firstrun.js').read_text()+P('outgoing.js').read_text()+P('routing.js').read_text()+P('budget.js').read_text()+P('compute.js').read_text()+P('linked.js').read_text()+P('scene.js').read_text()+P('lab.js').read_text()+P('runview.js').read_text()+P('engine.js').read_text()+P('reply.js').read_text()+P('replyonline.js').read_text()+articles()+'</script>'
 code,look=scene()
 markup=markup.replace('<!--WORKSPACE_JS-->','<script type="application/octet-stream" id="denboModel">'+base64.b64encode(P('alive/denbo.glb').read_bytes()).decode()+'</script><script type="application/octet-stream" id="denboSounds">'+base64.b64encode(P('alive/denbo-sounds.m4a').read_bytes()).decode()+'</script><!--SCENE--><!--WORKSPACE_JS-->')   # data, not code: the browser never runs it
 markup=markup.replace('<!--WORKSPACE_CSS-->','<style>'+P('workspace.css').read_text()+P('flow.css').read_text()+P('lab.css').read_text()+'</style>').replace('<!--WORKSPACE_JS-->',work)
 markup=markup.replace('<!--SCENE-->','<script type="application/octet-stream" id="sceneLook">'+look+'</script><script type="application/octet-stream" id="sceneCode">'+base64.b64encode(zlib.compress(code.encode(),9)).decode()+'</script>')   # packed: every start reads the page, and few of them open a scene
 return policy(markup.replace('<!--LIBS-->','<style>'+css+'</style>'+tags).replace('ICON_DATA',base64.b64encode(P('Harbor.iconset/icon_128x128.png').read_bytes()).decode()))
if __name__=='__main__':P('built.html').write_text(build())
