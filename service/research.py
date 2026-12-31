import re,subprocess,json,html,pathlib,urllib.parse,runpy
FLIGHT=runpy.run_path(str(pathlib.Path(__file__).with_name('flight.py')))['shared']()
ONLINE = __import__('runpy').run_path(str(__import__('pathlib').Path(__file__).with_name('online.py')))   # what to say when there is no internet
UNFIT=r'@|://|/Users/|\d{8}'   # what is never searched for
NAMES=r'(?<![^\W_])(?:secret|token)(?![^\W_])'   # they can name a key, and are words like any other
ABOUT=r'\bpass(?:word|code|phrase)s?[ -](?:manager|generator|hash|security|strength|polic|crack|requirement)\w*'   # passwords as a topic
def handed(term,named=False):
 """Whether a password or key could stand in these words: any word for a password or key that is no plain topic, and “token=x”, “my secret is x” or a word such as hunter22 beside such a name.
 named: the caller has found a word for a password in another language."""
 named=named or bool(re.search('password|passcode|passphrase|(?:api|private|secret).key',term,re.I))
 if named and not re.search(ABOUT,term,re.I) or re.search(r'(?:passw|passc|passp|secret|token|key)\w*\s*=|'+NAMES+r'\s*:',term,re.I):return True
 return bool((named or re.search(NAMES,term,re.I)) and (re.search(r"(?i)[:=]\s*\S+$|\b(?:my|our|your|his|her|their)\b|\b(?:is|was|are)\s+\S+$",term) or any(len(w)>5 and re.search(r'\d',w) and re.search(r'[^\W\d]',w) for w in term.split())))
DAY=r'\b(?:(?:19|20)\d\d[-.](?:0?[1-9]|1[0-2])[-.](?:0?[1-9]|[12]\d|3[01])|(?:0?[1-9]|[12]\d|3[01])\.(?:0?[1-9]|1[0-2])\.(?:19|20)\d\d)\b'   # a day, written in full
def unfit(term):
 """Whether these words hold an address, a password, a key or a long number."""
 return bool(long_number(term) or handed(term) or re.search(UNFIT,term,re.I) or (keys:=runpy.run_path('redact.py'))['secrets'](term) or keys['random_words'](term))
PAIR=r'(?<![\d.+-])\d{3,5} ?(?:-|–|to|bis) ?\d{3,5} ?(?:[€$£]|(?:euros?|eur|usd|dollars?|bucks|pounds?|gbp|chf|francs?|franken|watts?|kwh|mah|km|miles|kg|sq ?ft|rpm|lumens?|calories|kcal)\b)|[€$£] ?\d{3,5} ?(?:-|–|to|bis) ?[€$£]? ?\d{3,5}(?!\d)|\b(?:rtx|gtx|rx|radeon|geforce|ryzen)\b(?: [a-z]+)? \d{3,5}(?:x|xt|ti|k|f)? \d{3,5}(?!\d)'   # a range with its unit, or two graphics cards or processors beside each other
def long_number(term):
 """A card, phone or other long number written with spaces or dashes. A day or a run of nothing but years is no such number. A task uses the same rule (gate.py)."""
 return any(len(''.join(n))>=8 and not all(re.fullmatch(r'(?:1[6-9]|20)\d\d',x) for x in n) for n in (re.findall(r'\d+',run) for run in re.findall(r'\d+(?:[ .()+-]{1,3}\d+)*',re.sub(PAIR,' x ',re.sub(DAY,' x ',term),flags=re.I))))
def get(url):
 data=FLIGHT.output('D4',['/usr/bin/curl','-q','-fsS','--max-filesize','1500000','--max-time','10','-A','HarborLocal/1.0 (interactive reference search)',url],stderr=subprocess.DEVNULL)
 return json.loads(data)
def wikipedia(term):
 """[title, text, address] of up to three articles."""
 pages=get('https://en.wikipedia.org/w/api.php?action=query&generator=search&gsrsearch='+urllib.parse.quote(term,safe='')+'&gsrlimit=3&prop=extracts&exintro=1&explaintext=1&exchars=450&format=json')['query']['pages']
 return [[p['title'],p.get('extract','')[:420],'https://en.wikipedia.org/?curid='+str(int(key))] for key,p in sorted(pages.items(),key=lambda t:t[1]['index'])]
def crossref(term):
 papers=get('https://api.crossref.org/works?query.title='+urllib.parse.quote(term,safe='')+'&rows=3&select=title,URL,published')['message']['items']
 return [[html.unescape(p['title'][0]),'',p['URL']] for p in papers if p.get('title') and p.get('URL','').startswith('https://doi.org/')]
def search(q,case=False):
 match=re.fullmatch(r'(?:search (?:the )?web for|search online for|research online:|web search:|search wikipedia for)\s+([^\n]{2,180})',q.strip(),re.I)
 if not match:return None
 if case:return 'Web search is not used inside a legal case, to keep the case private, and nothing was sent. Use a normal chat, or say “enable online research” to look up regulations.'
 term=match.group(1)
 if unfit(term):return 'Please enter a short public topic only.'
 if FLIGHT.refused('D4'):return str(FLIGHT.Grounded('D4'))
 results=[]
 for ask in (wikipedia,crossref) if 'wikipedia' not in q.lower() else (wikipedia,):
  try:
   for found in ask(term):results.append('\n'.join(x for n,x in enumerate(found) if x or n!=1 or ask is wikipedia))
  except Exception:pass
 return 'Online reference results · '+term+'\n\n'+'\n\n'.join(results) if results else ONLINE['why']('No online results available. Try another public topic.')
