import re
aliases={'sound effect':'sound','latex':'tex','zip':'zip','web app':'html','website':'html','interactive app':'html','image':'png','illustration':'png','video':'mp4','narration':'wav','spreadsheet':'xlsx','presentation':'pptx','pdf':'pdf','docx':'docx','word document':'docx','excel':'xlsx','xlsx':'xlsx','powerpoint':'pptx','pptx':'pptx','html':'html','png':'png','mp4':'mp4','wav':'wav','csv':'csv','txt':'txt','md':'md','text file':'txt','markdown file':'md','json file':'json','music':'music'}
# A format counts only when it is the thing being made: "make a short video of the sea", "save it as a PDF". A word that only
# mentions one ("this image", "my video", "a video call", "the attached pdf") or a question about one is left to the model.
_VERB=r'(?:create|generate|produce|make|draw|render|build|design|compose|draft|prepare|give|export|edit|revise|change|write|save|update)'
_FILLER=r'(?:(?:me|us|it|this|them|him|her)\s+)?(?:(?:up|out|just|only|also|now|please)\s+)*'
_ARTICLE=r'(?:a|an|another|one|some|two|three|four|five|\d+)'
_NAMES=r'(?:'+'|'.join(sorted(aliases,key=len,reverse=True))+r')'
_QUESTION=re.compile(r"^\W*(?:(?:so|and|but|also|ok(?:ay)?|hi|hey|hello|please)\W+)*(?:how|what(?:'s|\u2019s)?|whats|why|is|are|am|does|do|did|was|were|should|which|when|where|who|(?:can|could|may|shall|would|will)\s+(?:i|it|we|this|that))\b|\bhow\s+(?:do|can|should|would|could)\s+(?:i|you|we|one)\b|\b(?:tell|show|teach|explain\s+to)\s+(?:me|us)\s+(?:how|why|where|when|whether)\b|\bhow\s+(?:i|we)\s+(?:can|could|should)\b",re.I)
# Words that end the name of the thing: what follows them says what it is about or where it goes, not what it is.
_ENDS=set('for of to from about on in into with without and or as that which who where showing explaining featuring depicting illustrating using so like based called titled named the my your our their his her this these those a an is are it i we you please'.split())
# "a video script", "a PDF parser", "my zip code": the thing wanted is the last word, not the format in front of it.
_NOT_A_FILE=set('script scripts caption captions description descriptions idea ideas title titles outline formula formulas code parser parsers reader viewer editor generator converter library function call calls interview copy content text tips advice plan review summary message email comment feedback link channel thumbnail quality format size problem issue tag tags'.split())
# "a PDF summary" or "a spreadsheet plan" is that file; "a video plan" or "a presentation outline" is writing about one.
_IN_A_FILE=set('outline copy plan review summary'.split())
# Named with no "a" before them ("create video of a cat"): only when the word stands alone, not in "make video calls".
_BARE=('video','image','illustration','presentation','powerpoint','spreadsheet','excel','word document')
# A picture or a video is promised only when nothing but these follows the word: "a video game" and "a video call" are not videos.
_AFTER_PICTURE=set('clip file now thanks today here'.split())
def _phrase(text):
 """The words that name the thing, from the start of text up to the first word or mark that ends a name."""
 words=[]
 for w in re.finditer(r"\s*([\w'\u2019-]+(?:\.\w+)*)",text):
  if w.start()!=(words[-1][1] if words else 0) or w[1].lower() in _ENDS or len(words)==8:break
  words.append((w[1].lower(),w.end()))
 return ' '.join(w for w,_ in words)
def _named(text):
 """The formats that text begins by naming as the thing itself."""
 phrase=_phrase(text);found=list(re.finditer(r'\b'+_NAMES+r'\b',phrase))
 if not found:return []
 tail=set(phrase[found[-1].end():].split());kinds=[aliases[x[0]] for x in found]
 if kinds[-1] in ('png','mp4'):
  if tail-_AFTER_PICTURE:return []
 elif tail&(_NOT_A_FILE-_IN_A_FILE if kinds[-1] in ('pdf','docx','xlsx','csv') else _NOT_A_FILE):return []
 return kinds[-1:] if len(set(kinds))>1 and kinds[-1] in ('png','mp4') else kinds
def _asked(s):
 """The formats one sentence asks to have made."""
 found=[];ends=[]
 def take(start,only=None):
  kinds=[k for k in _named(s[start:]) if not only or k in only]
  if kinds:found.extend(kinds);ends.append(start+len(_phrase(s[start:])))
 # "make me a short video", "give me a one page PDF"
 for m in re.finditer(r'\b('+_VERB+r')\s+'+_FILLER+_ARTICLE+r'\s+',s,re.I):
  # "give me an image of the market" and "write a picture book" are not orders for a picture.
  take(m.end(),None if m[1].lower() in ('create','generate','produce','make','draw','render','edit') else set(aliases.values())-{'png','mp4'})
 # "export CSV", "make music"
 for m in re.finditer(r'\b(?:create|generate|produce|make|export|compose)\s+'+_FILLER+r'(?=(?:pdf|docx|xlsx|pptx|csv|json|html|png|mp4|music|narration|latex|sound effect)\b)',s,re.I):take(m.end())
 # "create video of a cat", "make spreadsheet for my budget"
 for m in re.finditer(r'\b(?:create|generate|produce|make|draw|render|build)\s+'+_FILLER+r'(?=(?:'+'|'.join(_BARE)+r')\b)',s,re.I):
  if _phrase(s[m.end():]) in _BARE:take(m.end())
 # "save it as a PDF", "put this into a Word document", "export my notes to CSV"
 if re.search(r'\b'+_VERB+r'\b|\bput\b',s,re.I):
  for m in re.finditer(r'\b(as|into|in)\s+(?:(an?)\s+)?',s,re.I):
   if m[1].lower()!='in':take(m.end())
   elif m[2]:take(m.end(),set(aliases.values())-{'png','mp4'})
  for m in re.finditer(r'\b(?:export|save)\b[^.?!]*?\bto\s+(?:an?\s+)?',s,re.I):take(m.end())
  # "give me the report in PDF": only at the end of a sentence or before "format"; "in Excel" alone names the program
  for m in re.finditer(r'\bin\s+(?:(pdf|docx|csv)(?:\s+(?:format|form))?|(excel|xlsx|pptx|powerpoint)\s+format)\s*(?=$|[.,!?])',s,re.I):found.append(aliases[(m[1] or m[2]).lower()])
 # "a PDF and a Word document"
 for end in ends:   # the list grows while it is read, so a third one is found too
  if m:=re.match(r'\s*(?:,\s*(?:and\s+)?|and\s+|&\s*|plus\s+)(?:also\s+)?(?:as\s+)?(?:'+_ARTICLE+r'\s+)?',s[end:],re.I):take(end+m.end())
 return found
def explicit(q):
 if re.search(r"\b(not|without|except|avoid|never|explain|how to|don.t)\b",q,re.I) or re.search(r"\b(convert|turn)\b",q,re.I):return []
 asked=[s for s in re.split(r'(?<=[.!?;])\s+|\n+',q) if not _QUESTION.search(s)]
 # Code that is asked for is written in the chat, whatever format it works on: "write a function to parse HTML".
 if any(re.search(r'\b(?:write|create|make|give|show|generate|need|want)\s+'+_FILLER+r'(?:(?:a|an|some|the)\s+)?(?:(?!(?:for|of|to|from|about|with|and|that|this|my)\b)[\w+#-]+\s+){0,3}(?:functions?|scripts?|quer(?:y|ies)|code|commands?|snippets?|regex)\b',s,re.I) for s in asked):return []
 found=list(dict.fromkeys(k for s in asked for k in _asked(s)))
 # Something to play with is a web page, decided here rather than guessed by the model each time: "make me a snake game
 # I can play" went to a page on one run and to code in the chat on the next (15 Dec 2026). Only when the game or quiz is the
 # thing to be made: a list of board games, a plan for a quiz night and a "game plan" are left to the model.
 if not found and any(_plays(s) for s in asked):return ['html']
 return found
def _plays(s):
 """True when a sentence asks to make a game, quiz, puzzle or simulation: that word is the last one of the thing named after the verb."""
 for m in re.finditer(r'\b(?:make|build|create|code|program|design)\s+'+_FILLER+r'(?:(?:'+_ARTICLE+r'|the|my|our|this)\s+)?(?:(?:new|own)\s+)*',s,re.I):
  words=_phrase(s[m.end():]).split()
  while words and words[-1] in _AFTER_PICTURE:words.pop()
  if re.search(r'(?:^|[\s-])(?:games?|quiz(?:zes)?|puzzles?|simulators?|simulations?)(?: (?:app|page))?$',' '.join(words)):return True
 return False

# "save that as a PDF": the whole message asks for nothing but the last answer as a file, so that answer is taken as it stands
_SAVE_VERB=r'(?:save|export|put|turn|convert|make|give me|send me|write|download)'
_EARLIER=r'(?:it|this|that|(?:this|that|the|your)(?:\s+(?:last|previous|above|whole|same))?\s+(?:answer|reply|response|text|letter|e-?mail|message|summary|list|poem|story|report|draft|recipe|plan))'
_SAVE=re.compile(r'^\W*(?:(?:ok(?:ay)?|thanks|great|good|perfect|now|and|also|so)\W+)*(?:please\s+)?(?:(?:can|could|would|will)\s+you\s+)?(?:please\s+)?'
 r'(?:'+_SAVE_VERB+r'\s+(?:me\s+)?'+_EARLIER+r'(?:\s+(?:again|also|now))?\s+(?:(?:as|in|into|to)\s+)?|(?:'+_SAVE_VERB+r'\s+)?(?:(?:the\s+)?same\s+)?(?:as|into|in|to)\s+)'
 r'(?:an?\s+)?(pdf|docx|word)(?:\s+(?:file|document|doc|version|format))?(?:\s+(?:too|as well|please|for me|now|instead))*\W*$',re.I)
# The same in the languages that the small models know best. The whole message again, so anything else in it goes to the model.
_KIND=r'\s*[-\u2011]?\s*(?P<kind>pdf|docx|word)'
_SAVE_ELSEWHERE=re.compile(r'^\W*(?:'+'|'.join((
 r'(?:bitte\s+)?(?:speicher[en]?|sichere|exportiere|mach|gib\s+mir|schreib)\s+(?:mir\s+)?(?:bitte\s+)?(?:das|dies|es|(?:die|diese|deine)\s+(?:letzte\s+)?antwort|(?:den|diesen)\s+(?:text|brief))\s+(?:bitte\s+)?(?:als|in)\s+(?:eine?\s+)?'+_KIND.replace('kind','de')+r'(?:[-\s]?(?:datei|dokument))?(?:\s+(?:ab|bitte|speichern))*',
 r'(?:enregistre|sauvegarde|exporte|mets|convertis)(?:z)?(?:-(?:le|la|moi\s+(?:ça|cela)))?(?:\s+(?:ça|cela|ceci|(?:la|cette|ta|votre)\s+réponse|(?:le|ce)\s+texte))?\s+(?:en|au\s+format|comme)\s+(?:un\s+)?(?:fichier\s+|document\s+)?'+_KIND.replace('kind','fr'),
 r'(?:guárdalo|guardalo|guárdala|expórtalo|(?:guarda|exporta|pon|convierte)\s+(?:esto|eso|(?:la|esta|tu)\s+respuesta|(?:el|este)\s+texto))\s+(?:como|en|a)\s+(?:un\s+)?(?:archivo\s+|documento\s+)?'+_KIND.replace('kind','es'),
 r'(?:salvalo|salvala|esportalo|(?:salva|esporta|metti)\s+(?:questo|ciò|(?:la|questa|tua)\s+risposta|(?:il|questo)\s+testo))\s+(?:come|in)\s+(?:un\s+)?(?:file\s+|documento\s+)?'+_KIND.replace('kind','it'),
 r'(?:salv[ae]|guard[ae]|export[ae])(?:-[oa])?(?:\s+(?:isso|isto|(?:a|essa|esta)\s+resposta|(?:o|esse|este)\s+texto))?\s+(?:como|em)\s+(?:um\s+)?(?:arquivo\s+|ficheiro\s+|documento\s+)?'+_KIND.replace('kind','pt'),
 r'(?:sla|bewaar|exporteer)\s+(?:dit|dat|het(?:\s+antwoord)?|deze\s+tekst)\s+(?:op\s+)?als\s+(?:een\s+)?'+_KIND.replace('kind','nl')+r'(?:[-\s]?(?:bestand|document))?(?:\s+op)?',
 r'сохрани(?:те)?\s+(?:это|ответ|этот\s+(?:ответ|текст)|текст)\s+(?:как|в)\s+(?:формате\s+|файл\s+)?'+_KIND.replace('kind','ru'),
 r'zapisz\s+(?:to|tę\s+odpowiedź|ten\s+tekst)\s+(?:jako|w)\s+(?:plik\s+)?'+_KIND.replace('kind','pl'),
 r'(?:これ|それ|この回答|その回答)を'+_KIND.replace('kind','ja')+r'\s*(?:ファイル)?(?:として|に|で)\s*(?:保存)?して(?:ください|下さい)?',
 r'(?:请)?(?:把|将)?(?:它|这个|这|那个|上面的(?:回答|内容)|这个回答)?(?:保存|存|导出|转换)(?:为|成)\s*'+_KIND.replace('kind','zh')+r'\s*(?:文件|文档)?',
 r'(?:이것을|그것을|이걸|그걸|이\s*답변을|그\s*답변을)\s*'+_KIND.replace('kind','ko')+r'\s*(?:파일)?(?:로|으로)\s*(?:저장|변환)해(?:\s*(?:줘|주세요))?'))+r')\W*$',re.I)
def saves_earlier(q):
 """'pdf' or 'docx' when the words ask only for the answer before as such a file, else ''."""
 m=_SAVE.match(q.strip()) or _SAVE_ELSEWHERE.match(q.strip())
 return '' if not m else 'pdf' if next(filter(None,m.groups())).lower()=='pdf' else 'docx'

_COUNTS=dict(one=1,two=2,three=3,four=4,five=5,six=6,seven=7,eight=8,nine=9,ten=10,eleven=11,twelve=12,fifteen=15,twenty=20,thirty=30)
# A count is a length to write only when it belongs to the thing being made: "a 10 slide deck", "make 12 slides", "500 words long".
# A count of what is there already ("this 20 page report", "my 50 slides", "the first 10 pages") sets nothing. A count that is read with
# less certainty ("in 3 pages", ", 10 slides") counts only as far as it can be made in one go, so nothing is ever refused because of it.
_NUMBER=r'(?<![\w.,-])(\d{1,3}(?:[,.]\d{3})+|\d{1,6}|'+'|'.join(_COUNTS)+r')'
_ROUGHLY=r'(?:(?:\b(?:about|around|roughly|approximately|approx|exactly|at least|at most|up to|under|no more than|max(?:imum)?(?: of)?|only|just|some|a total of)|~)\s*)+$'
_ASK=r'\b(?:(?:write|make|create|generate|produce|prepare|draft|compose|build|design|give|want|need|would like|[\'\u2019]d like)(?:\s+(?:me|us|it))?(?:\s+(?:up|out|just|now|please))?|(?:should|must|needs to|has to)\s+be)\s+'
_START=r'^\W*(?:(?:please|and|now|also|so|then|ok(?:ay)?)\W+)*'
_THINGS=r'(?:pdf|docx|document|doc|file|report|essay|story|article|letter|speech|presentation|deck|powerpoint|pptx|slideshow|text|post|e-?mail|summary|poem)s?'
_ONE=r'\b(?:a|an|another)\s+(?:(?!(?:my|your|our|his|her|their|its|this|these|that|those|the|first|last|next|previous|of|from|about|on|for|with|in|to|and|or|at|by|'+_THINGS+r')\b)[\w-]+\s+){0,2}$'
def _belongs(before,number,unit,after):
 """2 when the count clearly is the length of the thing to be made, 1 when it probably is, 0 when it is not or cannot be told."""
 clause=re.split(r'[.!?;](?=\s)|\n',re.sub(r'\bapprox\.','approx',before,flags=re.I))[-1].lower()
 lead=re.sub(_ROUGHLY,'',clause);after=after.lower();one=number in ('1','one');plural=unit.lower().endswith('s') or one
 # "30 words per slide", "one slide per chapter", "5 slides of 40 words": a share, not the length of the whole
 if re.match(r'\s+(?:per\b|each\b(?!\s+(?:with|containing|having|showing|covering)\b)|every\b|(?:on|for|in)\s+(?:each|every)\b|(?:a|an)\s+(?:slide|page)\b)',after) or unit.lower().startswith('word') and re.search(r'\b(?:slides?|pages?)\s+(?:of|with)\s+$',lead):return 0
 after=re.sub(r'^\s+(?:of|with)\s+(?:(?:about|around|roughly|at most|up to)\s+)?\d+\s+words?\b(?:\s+each\b)?','',after)
 lead=re.sub(r'\d+\s+words?\s+(?:per|each|a|(?:on|for|in)\s+(?:each|every))\s+(?:slide|page)\s*(?:,|and|,\s*and)\s+$','',lead)
 # "these 30 pages into …", "30 pages of the contract", "I need 10 pages checked": what is there already
 if re.match(r'(?:\s+[\w\'\u2019-]+){0,3}?\s+(?:into|shorter|summari[sz]ed|condensed|shortened|translated|converted|checked|proofread|reviewed)\b',after) or re.match(r'\s+of\s+(?:the|this|these|that|those|my|your|our|his|her|their|its)\b',after):return 0
 if plural and re.search(_ASK+r'$',lead):return 2
 if m:=re.search(_ONE,lead):
  if re.search(r'(?:'+_ASK+r'|'+_START+r'|\b(?:as|into)\s+)$',lead[:m.start()]):return 2
 if re.match(r'\s*(?:long|in length)\b(?=\s*(?:[.,;!?)]|$|(?:about|on|for|and|please|in|with|so)\b))',after) and re.search(_ASK+r'|\b(?:keep|write|make|create)\b',clause) \
    and not re.search(r'\b(?:is|are|was|were|runs|my|your|our|his|her|their|its|this|these|that|those|the|first|last)\s+$',lead):return 2
 if re.search(_ASK+r'(?:a|an|another)\s+(?:[\w-]+\s+)?(?!summar)'+_THINGS+r'\s+(?:that|which)\s+is\s+$',lead) and re.match(r'\s*long\b',after):return 2
 if not plural:return 0
 # "a report of 500 words", "a presentation with 20 slides"
 if m:=re.search(r'\b('+_THINGS+r')(?:\s+(?:about|on|for)\s+[\w\'\u2019 -]{1,40}?)?\s+(of|with)\s+$',lead):
  front=lead[:m.start()]
  if re.search(r'\b(?:the|this|that|these|those|my|your|our|his|her|their|attached)\s+(?:[\w-]+\s+)?$',front) or m[2]=='of' and m[1].startswith('summar') and not unit.lower().startswith('word') or re.match(r'\s+of\b',after):return 0
  made=re.search(_ASK+r'(?:a|an|another)\s+(?:[\w-]+\s+)?$',front) and not m[1].startswith('summar')
  return 2 if made and (unit.lower().startswith('word') or unit.lower().startswith('slide') and re.match(r'presentation|deck|powerpoint|pptx|slideshow',m[1])) else 1
 if re.match(r'\s+of\b',after):return 0
 # "cut it to 500 words", "in 3 pages", "keep it under 200 words"
 if re.search(r'\b(?:into|to|in|within|keep\s+(?:it|them|that))\s+$',lead):return 1
 # "Bees, 10 slides." and "12 slides about bees"
 alone=r'\s*(?:(?:max(?:imum)?|in total|total|or so|or less|or fewer)\b|(?:long|in length|please)?\s*(?:[.;!?)]|$))'
 if re.search(r'[,(:\u2013\u2014]\s*$|\s-\s+$',lead) and re.match(alone,after):return 1
 if re.fullmatch(_START,lead) and (re.match(alone,after) or re.match(r'\s+(?:about|on)\b',after)):return 1
 return 0
def length(q):
 """(slides, words) that a request names for what is to be made, 0 where it names none. A page counts as 400 words."""
 def count(unit,most):
  for m in re.finditer(_NUMBER+r'[\s-]*(?:(?:content|short|brief)\s+)?('+unit+r')\b(?!\s+(?:documents?|docs?|files?)\b)',q,re.I):
   value=_COUNTS.get(m[1].lower()) or int(re.sub(r'\D','',m[1]) or 0);sure=_belongs(q[:m.start()],m[1].lower(),m[2],q[m.end():])
   if sure==2 or sure==1 and value<=most:return value
  return 0
 return count(r'slides?',40),count(r'words?',3000) or 400*count(r'pages?',7)

# What a file, a table, a presentation or a document is called in other languages. It only decides whether the model is asked if a file is wanted.
_FILE_ELSEWHERE=re.compile(r'\b(?:\w*datei(?:en)?|tabelle|präsentation|dokument|folien|fichier|tableur|présentation|diaporama|diapositives|archivo|documento|presentación|diapositivas|hoja\s+de\s+cálculo|presentazione|foglio\s+(?:di\s+calcolo|elettronico)|arquivo|ficheiro|apresentação|planilha|bestand|presentatie|rekenblad|plik|prezentacj\w+|arkusz|soubor|prezentac\w+|tabulk\w+|dosya\w*|sunum\w*|belge\w*|файл\w*|таблиц\w*|презентаци\w*|документ\w*)\b'
 r'|ملف|مستند|عرض تقديمي|קובץ|מסמך|מצגת|फ़ाइल|फ़ाइल|फाइल|दस्तावेज|प्रस्तुति|ไฟล์|เอกสาร|ファイル|エクセル|ワード|パワーポイント|プレゼン|スライド|文書|文件|文档|文檔|檔案|表格|幻灯片|演示文稿|簡報|파일|문서|엑셀|워드|파워포인트|프레젠테이션',re.I)
_ENGLISH=re.compile(r"\b(?:the|what|how|why|you|your|my|and|with|this|that|please|make|create|write|does|when)\b",re.I)
def elsewhere(q):
 """True when a message that is not in English names a file, or a program that files are made for: 'Erstelle eine Excel-Tabelle'. The model then says whether one is wanted."""
 return not _ENGLISH.search(q) and bool(_FILE_ELSEWHERE.search(q) or re.search(r'(?<![A-Za-z])(?:excel|powerpoint|word|pdf|docx|xlsx|pptx|csv)(?![A-Za-z])',q,re.I))
def names_a_file(q):
 """True when the words of a request point at a file: 'save it as a text file', 'export my notes', 'a .md document'.
 Used to check the model's own guess that a plain text file was asked for, when the request names no format."""
 return bool(re.search(r"\b(files?|documents?|save[ds]?|saving|export(?:ed|s)?|downloads?|attachments?|txt|markdown|md|readme)\b|\.(?:txt|md)\b",q,re.I)) or elsewhere(q)

def revises(q):
 """True when the words ask for a change to an earlier video."""
 return bool(re.search(r'\b(extend|longer|slow down|mute|remove the audio from)\b',q,re.I) and re.search(r'\b(video|clip|mp4|footage)\b',q,re.I) and not re.search(r"\b(how|not|don.t|explain|why)\b",q,re.I))

# ---------- whether a file is wanted at all
# The model only names the kind of file, and small models name one for nearly every message that holds the word "document" or "picture". So a file is
# made on its word only when the message itself asks for one: something is to be made, saved or handed over, and it is a file. "What is the notice period in this
# document?" and "Fix this HTML:" name a thing that is there already, and are answered in the chat.
_THING=(r"(?:"+_NAMES[3:-1]+r"|files?|documents?|docs?|word|pdfs|spreadsheets|workbooks?|excel\s+sheets?|sheets?|slides?|slide\s*(?:decks?|shows?)|decks?|presentations|powerpoints|pictures?|images|photos?|drawings?|sketch(?:es)?|paintings?|"
 r"illustrations|logos?|icons?|posters?|flyers?|brochures?|leaflets?|booklets?|e-?books?|handouts?|wallpapers?|cartoons?|portraits?|videos|clips?|movies?|films?|animations?|songs?|melod(?:y|ies)|tunes?|jingles?|sounds?|audio|voice-?overs?|podcasts?|"
 r"websites|web\s*pages?|web\s*sites?|landing\s+pages?|apps?|dashboards?|calculators?|timers?|clocks?|games?|quiz(?:zes)?|puzzles?|simulat(?:ors?|ions?)|zip|archive|downloads?|report\s+file)")
_MAKES=(r"(?:creat(?:e|ing)|generat(?:e|ing)|produc(?:e|ing)|mak(?:e|ing)|draw|render|build|design|compose|draft|prepare|give|send|export|write|save|store|put|update|convert|turn|transform|paint|sketch|record|deliver|provide|return|hand|get|show|need|want|like|love|download|"
 r"lay\s+out|set\s+up|summari[sz]e|condense|shorten|translate|rewrite|format|print|edit|change|combine|merge|fill|collect|list|sort)")
_THERE=r"(?:this|that|these|those|the|my|our|your|his|her|their|its|attached|same|each|every|which|any)"   # such a word stands before a thing that is there already
_NEWLY=r"(?:corrected|finished|updated|revised|translated|changed|edited|fixed|filled|complete[d]?|cleaned|shortened|final|merged|combined|sorted|resulting)"
_HANDS=r"(?:give|send|return|hand|export|download|get|deliver|provide|save)"
_MEDIA=r"\b(?:draw|paint|sketch|illustrate|animate|narrate|compose|render)\b(?!\s+(?:up|on|from)\b)(?!\s+(?:(?:a|an|any|some|the|your)\s+)?(?:\w+\s+)?(?:conclusions?|comparisons?|parallels?|distinctions?|lessons?|attention|email|e-mail|letter|message|reply)\b)"
_ASIDE=r"(?:of|from|about|for|with|on|inside|within|without|like|than|and|or|to|by|at|using)"   # "a summary of a PDF", "the size of an image": what comes before the thing is wanted, not the thing
_CHANGES=r"\b(?:add|remove|delete|drop|change|edit|revise|modify|shorten|lengthen|make|replace|update|fix|correct|improve|translate|rename|move|swap|expand|extend|use|redo|again|another|darker|lighter|brighter|bigger|smaller|longer|shorter|deeper|background|put|turn|sort|insert|rewrite|colou?r|include|leave\s+out|undo)\b"
_CREATES=re.compile(r"\b(?:erstell\w*|mach\w*|generier\w*|schreib\w*|speicher\w*|sicher[en]?|exportier\w*|wand(?:le|el)\w*|umwandel\w*|konvertier\w*|gib|gebt|brauche|h[äa]tte|m[öo]chte|will|w[üu]nsche|bau\w*|zeichne\w*|male|entwirf|entwerfe\w*|bereite|pack\w*|leg\w*|schick\w*|"
 r"cr[éei]\w*|fai[st]\w*|g[ée]n[èe]r\w*|[ée]cri\w*|r[ée]dige\w*|enregistre\w*|exporte\w*|conver\w*|transform\w*|pr[ée]par\w*|dessine\w*|donne\w*|veux|voudrais|besoin|mets|mettez|envoie\w*|"
 r"haz\w*|genera\w*|escrib\w*|gu[áa]rda\w*|exp[óo]rta\w*|convi[ée]rt\w*|dibuj\w*|dame|deme|quiero|quisiera|necesito|pon\w*|"
 r"fammi|scriv\w*|salva\w*|esporta\w*|disegna\w*|dammi|voglio|vorrei|metti\w*|fa(?:z|ça|zer)\w*|ger[ae]\w*|escrev\w*|salv[ae]\w*|desenh\w*|quero|queria|preciso|d[êe]-me|"
 r"maak\w*|genereer\w*|schrijf\w*|bewaar\w*|sla|exporteer\w*|zet|teken\w*|geef|wil|nodig|zr[óo]b\w*|utw[óo]rz\w*|stw[óo]rz\w*|wygeneruj\w*|napisz\w*|zapisz\w*|eksportuj\w*|przygotuj\w*|narysuj\w*|daj\w*|chc[ęe]|potrzebuj\w*|"
 r"vytvo[řr]\w*|ud[ěe]lej\w*|napi[šs]\w*|ulo[žz]\w*|p[řr]iprav\w*|olu[şs]tur\w*|yap\w*|haz[ıi]rla\w*|kaydet\w*|d[öo]n[üu][şs]t[üu]r\w*|yaz\w*|[çc]iz\w*|istiyorum|skapa\w*|g[öo]r|spara\w*|lav|opret\w*|gem|lag|opprett\w*|lagre\w*|"
 r"созда\w*|сдела\w*|сгенерир\w*|напи[шс]\w*|сохран\w*|экспортир\w*|преобраз\w*|подготов\w*|нарису\w*|дай\w*|хочу|нуж\w*|створ\w*|зроб\w*|збереж\w*)\b"
 r"|作|生成|保存|変換|書き出|エクスポート|出力|用意|描|创建|創建|制作|製作|做|建立|存|导出|匯出|转换|轉換|写|寫|画|畫|给我|給我|만들|만드|생성|작성|저장|변환|내보내|그려|बना|तैयार|सहेज|लिख|أنشئ|انشئ|اصنع|اكتب|احفظ|حو[ّ]?ل|صد[ّ]?ر|أعد|اعمل|צור|צרי|הכן|הכיני|תכין|שמור|כתוב|המר|ייצא|תעשה|עשה|สร้าง|ทำ|บันทึก|เขียน|แปลง|ส่งออก",re.I)
_ASKS_ELSEWHERE=re.compile(r"^\W*(?:wie|was|wer|wo|wann|warum|wieso|welche\w*|wieviel\w*|worum|steht|gibt|ist|sind|hat|kommt|comment|quel\w*|qu['’e]\w*|qui|où|quand|pourquoi|combien|est-ce|c[óo]mo|qu[ée]|cu[áa]\w*|qui[ée]n\w*|d[óo]nde|por\s+qu[ée]|hay|come|cosa|che|quale|quali|chi|dove|quant\w*|perch[ée]|como|qual|quais|quem|onde|"
 r"hoe|wat|wie|waar|wanneer|waarom|welk\w*|hoeveel|jak\w*|co|kto|gdzie|kiedy|dlaczego|ile|как\w*|что|кто|где|когда|почему|сколько|о\s+чём|nas[ıi]l|ne|kim|nerede|hvad|hvordan|hvem|vad|hur|vem)\b|何|なに|どこ|いつ|誰|ですか|什么|什麼|多少|哪|谁|誰|怎么|怎麼|吗|嗎|무엇|뭐|얼마|언제|누구|어디|क्या|कितन|कौन|कहाँ|ماذا|كم|من هو|متى|أين|מה|כמה|מי|מתי|איפה|อะไร|เท่าไร|ใคร|เมื่อไร|ที่ไหน",re.I)
_ELSE_THERE=re.compile(r"\b(?:dies\w*|das|dem|den|der|die|im|mein\w*|angehängt\w*|ce|cet|cette|le|la|les|du|mon|ma|est[ea]|el|del|mi|quest\w*|il|lo|nel\w*|mio|mia|ess[ea]|o|do|da|no|na|meu|minha|dit|dat|deze|het|de|mijn|ten|tym|tego|to|этот|этом|эту|этой|эта|мой)\s+(?:\w+\s+)?$|[这這该該此那](?:[个個份]|\s)*$|[こそあ]の\s*$|[이그]\s*$|इस\s*$|هذا\s*$|هذه\s*$",re.I)
_ELSE_INTO=re.compile(r"\b(?:als|in|ins|en|como|come|em|comme|w|jako|в|как)\s+(?:\w+\s+)?$",re.I)
_CHANGES_ELSEWHERE=re.compile(r"\b(?:[äa]nder\w*|k[üu]rz\w*|f[üu]ge?|entfern\w*|l[öo]sch\w*|ersetz\w*|nochmal\w*|ajoute\w*|supprim\w*|modifi\w*|raccourci\w*|remplac\w*|a[ñn]ad\w*|elimin\w*|quita\w*|cambi\w*|acorta\w*|aggiung\w*|rimuov\w*|togli\w*|accorcia\w*|adicion\w*|remov\w*|mud[ae]\w*|voeg|verwijder\w*|verander\w*|dodaj\w*|usu[ńn]\w*|zmie[ńn]\w*|skr[óo][ćc]\w*|добав\w*|удал\w*|измен\w*|сократ\w*)\b|追加|削除|変更|短く|长一点|加上|添加|删除|刪除|修改|改成|추가|삭제|변경|바꿔",re.I)
def pasted(q):
 """(the owner's own words, whether something is pasted beside them): code in a fence, HTML, and the rows of a table are material, and what stands in them asks for nothing."""
 words=re.sub(r'(?ms)^[ \t]*(`{3,}|~{3,}).*?(?:^[ \t]*\1[ \t]*$|\Z)','\n',q)
 words='\n'.join('' if '\t' in l.strip() or re.match(r'\s*\|.*\|\s*$',l) or len(re.findall(r'</?[a-zA-Z][^<>]*>',l))>1 else l for l in words.split('\n'))
 words=re.sub(r'(?is)<([a-z][\w-]*)\b[^<>]*>.*</\1\s*>|</?[a-z][^<>]*>',' ',words)
 return words.strip(),' '.join(words.split())!=' '.join(q.split())
def _wants(s):
 """Whether one sentence asks for a file. Not whether it only names one."""
 if re.search(_MEDIA,s,re.I):return True
 for m in re.finditer(r"(?<![\w-])"+_THING+r"(?![\w-])",s,re.I):
  before=s[:m.start()];near=re.split(r'[,;:()]\s',before)[-1]
  # "as a PDF", "into a Word document", "as slides", "in PDF format"
  if m[0].lower()=='word' and not re.match(r"\s+(?:files?|documents?|docs?|version|format)\b",s[m.end():],re.I) and not re.search(r"\b(?:as|into|in|to|for)\s+$",before,re.I):continue
  if re.search(r"\b(?:as|into"+(r"|to" if re.search(r"\b(?:convert|export|turn|save|change|transform|print)",before,re.I) else "")+r")\s+(?:(?:a|an|another|one|some)\s+)?(?:[\w-]+\s+){0,4}$",near,re.I) and not re.search(r"\b(?:as|into|to)\s+(?:(?!as\b|into\b|to\b)[\w'’-]+\s+)*?"+_THERE+r"\s+(?:(?!as\b|into\b|to\b)[\w'’-]+\s+)*$",near,re.I) and re.search(r"\b"+_MAKES+r"\b",before,re.I) and not re.search(r"\b(?:listen|refer|reply|respond|according|add|answer)\w*\s+to\s+(?:[\w-]+\s+){0,3}$",near,re.I):return True
  if re.search(r"\bin(?:\s+an?)?\s+$",near,re.I) and (re.match(r"\s*(?:format|form|file|document|sheet|please\b|[.!]|$)",s[m.end():],re.I) or re.search(r"\ban?\s+$",near,re.I)) and re.search(r"\b(?:"+_HANDS+r"|make|create|put|write|need|want|like|deliver)\b",before,re.I):return True
  # "give me the corrected Word file back"
  if re.search(r"\b"+_HANDS+r"\b",before,re.I) and (re.search(r"\b"+_NEWLY+r"\s+(?:[\w-]+\s+){0,2}$",near,re.I) or re.match(r"\s*(?:file\s+)?back\b",s[m.end():],re.I)):return True
  # "make a chart and three slides": the thing itself comes after the verb, and is new
  for v in re.finditer(r"\b"+_MAKES+r"\b",before,re.I):
   between=before[v.end():]
   if len(between.split())>9 or re.search(r"\b"+_THERE+r"\s+(?:[\w'’-]+\s+){0,3}$",between,re.I):continue
   if v[0].lower() in ('show','get','like','love','list','fill','collect','sort') and not re.search(r"\b(?:a|an|another|one|two|three|some)\s+(?:[\w-]+\s+){0,3}$",between,re.I):continue
   lead=re.split(r"\b(?:and|or|plus|also)\b",between)[-1]
   if re.search(r"(?:^|\s)"+_ASIDE+r"\s+(?:[\w-]+\s+){0,4}$",re.sub(r"^\s*(?:for|to)\s+(?:me|us|him|her|them|my\s+\w+|our\s+\w+)\b","",lead),re.I):continue
   return True
 # "A picture of a cat, please", "Slides about bees", "Three posters for the fair"
 return bool(re.match(r"\W*(?:(?:please|ok(?:ay)?|now|and|also|then)\W+)*(?:(?:a|an|another|one|two|three|four|five|\d+)\s+)?(?:(?!"+_THERE[3:-1].replace('|',r'\b|')+r"\b)[\w-]+\s+){0,3}?(?!word\s)"+_THING+r"\s+(?:of|about|for|with|showing|on|please|instead|too)\b",s,re.I)
  and not re.search(r"\b(?:is|are|was|were|has|have|shows?|says?|does|did|looks?|seems?|do)\b",s,re.I) and not s.rstrip().endswith('?'))
_KEEPS=re.compile(r"\b"+_MAKES+r"\b(?!\s+(?:me\s+)?(?:sense|sure)\b)(?!.*\b(?:how|tips|ideas|advice|ways|code|scripts?|functions?|program)\b).{0,160}?(?:\b(?:that|which|so(?:\s+that)?)?\s*(?:I|we|you|they|people|everyone|the\s+\w+)\s+(?:can|could|will|may|want\s+to|need\s+to|have\s+to)\s+(?:then\s+|later\s+)?(?:print|download|hand\s+out|attach)\b(?=\s*(?:it|them|out|and|or|on|at|to|for|from|later|tomorrow|today|myself|[.,;!)]|$))|\bprintable\b|\b(?:ready|good|suitable|made)\s+(?:to|for)\s+print|\b(?:for|to)\s+(?:printing|print\s*(?:out|it|them)?\s*(?:[.!]|$))|\bprint-?ready\b)",re.I)   # something to print or to download is a file, whatever it is called
def asks_for_a_file(q,made=False):
 """True when the words of a message ask for a file to be made. made: an earlier answer here made one, so that a wish to change something is about that file."""
 words,more=pasted(q)
 parts=[s for s in re.split(r'(?<=[.!?;。！？؟])\s*(?=\s|[^\x00-\x7f]|$)|\n+',words) if s and s.strip()]
 if not _ENGLISH.search(words):
  told=[s for s in parts if not _ASKS_ELSEWHERE.search(s)]
  for s in told if elsewhere(q) else ():
   if _CREATES.search(s) and any(_ELSE_INTO.search(s[:m.start()]) or not _ELSE_THERE.search(s[:m.start()])
     for m in [*_FILE_ELSEWHERE.finditer(s),*re.finditer(r'(?<![A-Za-z])(?:excel|powerpoint|word|pdf|docx|xlsx|pptx|csv)(?![A-Za-z])',s,re.I)]):return True
  if made and not more and any(_CREATES.search(s) or _CHANGES_ELSEWHERE.search(s) for s in told):return True
 parts=[s for s in parts if not _QUESTION.search(s)]
 return any(_wants(s) or _KEEPS.search(s) for s in parts) or made and not more and any(re.search(_CHANGES,s,re.I) for s in parts)
def formats_named(q):
 """The kinds of file that the owner's own words name. The model's guess is held to them."""
 return {aliases.get(m[0].lower().replace('word','word document') if m[0].lower()=='word' else m[0].lower(),'') for m in re.finditer(r'\b(?:'+_NAMES[3:-1]+r'|word)\b',pasted(q)[0],re.I)}-{''}
def turned_into(q):
 """The kinds of file that something is to be turned into, where the words leave no doubt: "turn my contract into a one page PDF", "convert this to CSV". Then no model has to guess."""
 found=[]
 for s in re.split(r'(?<=[.!?;])\s+|\n+',pasted(q)[0]):
  if _QUESTION.search(s) or re.search(r"\b(?:not|without|except|avoid|never|instead\s+of|rather\s+than|don.t)\b",s,re.I):continue
  for m in re.finditer(r'\b(as|into|to)\s+(?:an?\s+)?',s,re.I):
   if re.search(r'\b(?:convert|turn|transform|change|export)\b' if m[1].lower()=='to' else r'\b'+_MAKES+r'\b',s[:m.start()],re.I):found+=['docx'] if re.match(r'word\b(?!\s+(?!file|doc|version|format)\w)',s[m.end():],re.I) else _named(s[m.end():])
 return list(dict.fromkeys(found))
