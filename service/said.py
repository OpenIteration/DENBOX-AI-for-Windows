"""What a chat model wrote, looked at before it stays in the chat: text that goes round in circles, and work that it says it did although nothing was done. Used by worker4.py and outgoing.py."""
import re
AGAIN = '\n\n*The model began to repeat itself, so the answer ends here. Ask again in other words, or choose a larger model.*'
MADE = '\n\n*No file or app was made, opened or sent with this answer. To get one, ask for it by its kind, for example: Make a timer as an HTML page.*'
OWN = re.compile(r'\n\n\*(?:The model began to repeat itself|No file or app was made|Nothing was looked up for this answer|Für diese Antwort wurde nichts nachgesehen)[^\n]*\*\s*(?=\n|\Z)')   # these remarks, for the history that the model gets
WANTED = re.compile(r"\b(?:repeat\w*|again and again|over and over|times|twice|copies|lines|rows|song|lyrics|chorus|poem|refrain|mantra|chant|pattern|filler|placeholder|lorem|fill(?:ed|s)?|wiederhol\w*|lied\w*|gedicht\w*|zeilen|füll\w*|r[ée]p[èée]t\w*|fois|chanson|po[èe]me|rempli\w*|repet\w*|repit\w*|veces|canci[óo]n|poema|llena\w*|rellena\w*|ripet\w*|volte|riemp\w*|vezes|preench\w*|herhaal\w*|keer|gånger|razy|kez|kere|baar|dohra\w*)\b|(?:\d|\b(?:zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|zwanzig|dreißig|fünfzig|hundert|tausend|viele|mehrere|paar|hundred|many|several|ten|twenty|fifty))\s*(?:x|×|mal|times)\b|повтор|заполн|(?:\d|сто|десять|двадцать|пятьдесят|много|тысячу)\s*раз|बार|दोहरा|भर दो|[\d一二三四五六七八九十百千两]\s*[遍次回]|重复|重複|繰り返|반복|\d\s*번", re.I)   # words with which the same is asked for many times. Only a hint: what stands in the question itself is found by loop() without any list
SHEET = re.compile(r"_{3}|\.{5}|…{2}|\[[ xX]?\]|[☐□☑✓]|\|[^\n]*\||(?m:^[^\s,;\t][^\n,;\t]*(?:[,;\t][^\s,;\t][^\n,;\t]*){2,}$)")   # rows to fill in or to tick off, a table, values with commas
CLAIM = re.compile(r"(?<!if )(?<!when )(?<!once )(?<!unless )(?<!until )\bI(?:['’]ve| have|['’]m done| just)?\s+(?:just |now |already |also )*(?:created|made|built|added|saved|put|dropped|placed|generated|set up|installed|uploaded|written|wrote|launched|deployed|opened|sent|emailed|booked|ordered)\b[^.!?\n]{0,140}?\b(?:(?:in|into|to|on|onto) (?:your|the|this) (?:\w+ ){0,2}(?:panel|workspace|desktop|downloads?|folder|computer|mac|pc|disk|drive|calendar|inbox|browser)|to your (?:\w+ )?(?:email|contact|boss|friend|team|customer|teacher)s?)\b", re.I)
NAMED = re.compile(r"(?<!if )(?<!when )(?<!once )(?<!unless )(?<!until )\bI(?:['’]ve| have| just)?\s+(?:just |now |already |also )*(?:created|made|generated|saved|exported|attached|prepared)\b[^.!?\n]{0,60}?\b[\w-]+\.(?:docx?|pdf|xlsx?|pptx?|html?|csv|txt|zip|png|jpe?g|mp[34])\b|\b(?:file|document|pdf|spreadsheet|presentation)\b[^.!?\n]{0,30}\bis (?:now )?(?:ready|available) (?:to|for) (?:open|download)", re.I)   # a file by its name. Where the answer holds code, the name is that of the code
THERE = re.compile(r"(?:\b(?:it|app|game|tool|file)(?:['’]s| is)(?: \w+){0,3}\W{1,3}|\b(?:live|running|ready|open|waiting|already there)\b[^.!?\n]{0,40}?)\b(?:in|beside) (?:your|the) (?:\w+ )?(?:panel|workspace)\b|\bI(?:['’]m| am) (?:now |already )?(?:making|building|creating|putting)\b[^.!?\n]{0,100}\bin (?:your|the) (?:\w+ )?(?:panel|workspace)\b|\bI(?:['’]ve| have)? (?:just )?(?:made|built|created) it\b", re.I)   # only where no file was ever made in the chat
NOTHING = 'I have only written text. No file, page or app was made, and nothing was sent or looked up.'   # stands in the history for an answer that said otherwise: a model that reads its own promise takes it for true
# Words that say something was looked up on the web. An answer that a model only wrote may not hold them: nobody looked (unsought)
_AGO = r"(?:['’]ve| have|['’]m| am)?(?: just| now| already| also| quickly| actually| really)*"
_LOOKED = r"(?:search(?:ed|ing)\b(?! (?:through |in )?(?:my|your|the|this|that|these|those|our) (?:[\w-]+ ){0,2}(?:memory|knowledge|training|data|text|documents?|files?|passages?|messages?|conversation|chat|notes?|code|list|table|pictures?|images?|folder)\b)|look(?:ed|ing) (?:(?:it|that|this|them|him|her|everything|into it|(?:[\w’'-]+ ){1,6}?)(?<! ) ?)?up\b(?! (?:at|to)\b)|look(?:ed|ing) (?:online|on the (?:web|internet))|googl(?:ed|ing)|brows(?:ed|ing) (?:the|online|several|some)|check(?:ed|ing) (?:online|the (?:web|internet|latest|current|live|official)|(?:[\w’'-]+ ){1,4}(?:web ?site|web page|online))|found (?:\w+ ){0,4}(?:online|on the (?:web|internet))|(?:did|ran|run|made|performed|conducted|doing|running) (?:a |an |some )?(?:\w+ ){0,2}(?:search|online research|web research|look-?up)\b)"
SOUGHT = re.compile(r"\bI" + _AGO + " " + _LOOKED + r"|\b(?:let me|I(?:['’]ll| will|['’]m going to| am going to)) (?:just |quickly |now )*(?:look (?:it|that|this|them) up|search (?:for|the web|online|the internet)|google|check (?:online|the web|the internet|the latest))\b|\b(?:according to|based on|judging by|from|after|in) (?:my|the|a|these|this|some) (?:[\w-]+ ){0,2}(?:(?:web|online|internet|google) (?:search(?:es)?|research|results)|search results?|recherche)\b|\b(?:according to|based on|from|after|in) my (?:[\w-]+ )?(?:search(?:es)?|research|look-?up)\b|\bafter (?:searching|looking|checking|googling)(?: \w+){0,2} (?:online|web|internet)\b"
                    r"|\b(?:my|a|the) (?:[\w-]+ ){0,2}(?:web |online |internet )(?:search|research) (?:shows?|showed|found|finds|returns?|returned|turned|brings|brought|reveal\w*|indicate\w*|suggest\w*|did|gave|gives)\b|\bmy (?:[\w-]+ )?(?:search|research) (?:shows?|showed|found|finds|returns?|returned|turned|brings|brought|reveal\w*|indicate\w*|suggest\w*|did|gave|gives)\b|\b(?:the )?search results (?:show|say|suggest|indicate|confirm)\b|\bhere(?:['’]s| is| are)? (?:the |some )?(?:\w+ ){0,3}(?:search results|results (?:of|from) (?:my|the) search)\b"
                    r"|\bich (?:habe?|hab['’]?)\b(?![^.!?\n]{0,60}\b(?:in|im|durch) (?:ihre\w*|deine\w*|diese\w*|den?|dem|der|meine\w*) (?:\w+ )?(?:text|dokument\w*|dateien?|unterlagen|chat|notizen|liste|tabelle|bild|code|gedächtnis)\b)(?:(?!\b(?:nicht|nichts|nie|kein\w*)\b)[^.!?:;\n]){0,110}\b(?:gesucht|nachgesehen|nachgeschaut|nachgeguckt|nachgeschlagen|recherchiert|gegoogelt|nachgeforscht|(?:online|(?:im|aus dem) (?:internet|netz|web)) (?:\w+ )?(?:gefunden|geprüft|geschaut))\b(?! (?:in|im) (?:ihre\w*|deine\w*|diese\w*|den?|dem) (?:\w+ )?(?:text|dokument\w*|dateien?|unterlagen|chat|notizen)\b)|\b(?:habe?|hab) ich\b(?:(?!\b(?:nicht|nichts|nie|kein\w*)\b)[^.!?:;\n]){0,110}\b(?:gesucht|nachgesehen|nachgeschaut|nachgeschlagen|recherchiert|gegoogelt)\b"
                    r"|\b(?:laut|nach|gemäß|basierend auf|bei|in|aus) (?:meiner|einer) (?:[\w-]+ ){0,2}(?:suche|recherche|websuche|internetsuche|internetrecherche|online-?recherche)\b|\b(?:meine|die) (?:[\w-]+ ){0,2}(?:web|internet|online)-?(?:suche|recherche)\b|\bmeine (?:[\w-]+ )?(?:suche|recherche) (?:hat|ergab|ergibt|zeigt\w*|brachte|bringt|liefert\w*)\b|\b(?:den|meinen|die|laut) (?:aktuellen )?suchergebnissen?\b|\bich (?:schaue|sehe|gucke|suche|recherchiere|google)\b[^.!?:;\n]{0,50}\b(?:online|im (?:internet|netz|web)|(?:das|es) (?:kurz |mal |schnell )?nach)\b", re.I)
_TELLS = re.compile(r"^\W*(?:(?:please|bitte|can you|could you|kannst du|können sie)\W+)*(?:translate|übersetz|rewrite|rephrase|proofread|correct|korrigier|write|draft|compose|imagine|continue|summari[sz]e|tell me a (?:\w+ )?(?:story|joke)|role-?play|pretend|schreib|formulier|erzähl)", re.I)   # then an “I” in the answer is the one of a letter or a story
UNSOUGHT = ('\n\n*Nothing was looked up for this answer. It is only what the model knows, so it can be old or wrong.*', '\n\n*Für diese Antwort wurde nichts nachgesehen. Sie ist nur, was das Modell weiß, und kann alt oder falsch sein.*')
NOBODY = ('I did not look anything up, so I cannot say. Send “look it up”, and I will.', 'Ich habe nichts nachgesehen und kann es deshalb nicht sagen. Schreiben Sie „schau nach“, dann tue ich es.')   # when nothing else is left of it
ROUND = 'That answer went in circles and said nothing.'
TAIL = 6000   # as much of the end is looked at


def answer(text, begun=False, done=False):
    """What the model wrote without the reasoning before it, or None while that goes on. begun: its reasoning was begun by the prompt (inside in mlxengine.py) or was asked for, so
    the text starts in the middle of it. A mark further on is a part of the answer: somebody may ask about these marks, or for code with them. done: nothing more comes; a mark that
    never came then means that there was no reasoning."""
    t = text.lstrip(); opened = t.startswith('<think>')
    if begun or opened:
        before, mark, rest = t.partition('</think>')
        return rest if mark else text if done else None
    return None if t and not done and '<think>'.startswith(t) else text


def _same(part, question):
    """Whether what comes again and again stands in the question itself, wherever the round begins: then the person may have asked for it, in a language that WANTED does not know. It is no proof: a model that goes round mostly repeats what it was asked about."""
    p, q = (re.sub(r'[\W_]+', '', t).casefold() for t in (part, question)); p = p[:(p + p).find(p, 1)]   # “hellohello” is “hello”
    return bool(p) and (len(p) >= 4 or not p.isascii() and len(p) >= 2) and len(p) <= 300 and any(p[n:] + p[:n] in q for n in range(len(p)))


def loop(text, tail=TAIL, question='', patience=3000):
    """Where a text began to go round: the place behind the first round, or None. Spaces and line ends do not count. In code the same line may stand many times, and so may the rows of a table, a list to tick off or a sheet to fill in. question: what stands in it may have been asked for, so it is a circle only after `patience` letters: about a page."""
    start = max(0, len(text) - tail); at = [n for n in range(start, len(text)) if not text[n].isspace()]
    s = ''.join(text[n].casefold()[:1] for n in at)
    if len(s) < 260: return None
    code = text.count('```') % 2 == 1; end, last = len(s), s[-24:]; seek = end - 24
    for _ in range(60):
        k = s.rfind(last, 0, seek + 23) if seek > 0 else -1
        if k < 0: return None
        seek = k; p = end - 24 - k
        if p > 1200: return None
        n = p
        while n < end and s[end - 1 - n] == s[end - 1 - n + p]: n += 1   # how far back the same round goes
        rounds = n / p
        if not ((rounds >= 150 and n >= 3000) if code else rounds >= (5 if p > 200 else 8) and n >= (600 if p < 8 else 260)): continue
        part = text[at[end - 2 * p]:at[end - 1] + 1]   # two rounds, so that whole lines are seen wherever the round begins
        if not code and SHEET.search(part) and not (rounds >= 60 and n >= 5000): return None
        if question and (rounds < patience / 50 or at[end - 1] - at[end - n] < patience) and _same(text[at[end - p]:at[end - 1] + 1], question): return None
        return at[end - n + p - 1] + 1
    return None


def ended(text, cut):
    """The text up to there, to the last whole sentence or line if one ends near it."""
    head = text[:cut].rstrip(); stop = max((m.end() for m in re.finditer(r'[.!?…][)”"*]*(?=\s)|\n', head)), default=0)
    head = head[:stop].rstrip() if stop > max(40, len(head) - 700) else head.rstrip(' ,;:–—-') + ' …'
    return head + ('\n```' if head.count('```') % 2 else '')


def short(text):
    """An earlier answer for the history: without these remarks, and without the rounds of an answer that went in circles, because a model goes on as it sees."""
    text = OWN.sub('', str(text or '')); tail = re.sub(r'(?:\n\n\*[^\n]+\*)+\s*\Z', '', text)
    for t in (text, tail, tail[:-40]):   # the last words are often the start of another round
        if (cut := loop(t, len(t))) is not None: head = ended(t, cut); return head if len(head) > 400 else ROUND
    return text


def past(text, files=False):
    """An earlier answer as the model gets it. files: some were made in this chat."""
    text = short(text); return NOTHING if '```' not in text and honest(text, files) else text


def _parts(text):
    """The sentences of an answer, each with the space behind it. Code and quoted words are blanked in the second text, which is as long as the first."""
    bare = re.sub(r'```.*?(?:```|\Z)|`[^`\n]*`|“[^”\n]*”|„[^“”\n]*[“”]|"[^"\n]*"|«[^»\n]*»', lambda m: re.sub(r'\S', '_', m[0]), text, flags=re.S)
    return [(text[m.start():m.end()], bare[m.start():m.end()]) for m in re.finditer(r'.+?(?:[.!?:…]["”’*)\]]*(?=\s|\Z)\s*|\n+|\Z)', bare, re.S) if m[0]]


def _seeks(sentence, files): return bool(SOUGHT.search(sentence)) and (not files or bool(re.search(r"\b(?:web|online|internet|googl\w+|gegoogelt|im netz|web ?sites?|webseiten?|websuche|internetsuche|onlinesuche)\b", sentence, re.I)))


def sought(text, asked='', files=False):
    """Whether an answer that a model only wrote says that something was looked up. asked: the message; in a letter or a story that was asked for, “I” is somebody else. files: it had a file or a picture to
    look through, so only a search on the web counts."""
    return not _TELLS.match(str(asked)) and any(_seeks(b, files) for _, b in _parts(str(text or '')))


def unsought(text, asked='', files=False):
    """The answer without the sentences that say so, and with a remark of the program that nobody looked. Only for answers for which nothing was looked up."""
    if not sought(text, asked, files): return text
    left = ''.join(t for t, b in _parts(str(text)) if not _seeks(b, files)).strip(); left = re.sub(r'\n{3,}', '\n\n', left)
    de = bool(re.search(r"\b(?:ich|der|die|das|und|ist|nicht|sie|wurde)\b", str(text), re.I)) and not re.search(r"\b(?:the|is|and|are|of)\b", str(text), re.I)
    return left[:1].upper() + left[1:] + UNSOUGHT[de] if left else NOBODY[de]


def honest(text, files=False):
    """What the program has to say below an answer that was only words. files: an earlier answer of the chat made some, so it can speak of those."""
    bare = re.sub(r'```.*?(?:```|\Z)', ' ', str(text or ''), flags=re.S)
    return MADE if CLAIM.search(bare) or not files and '```' not in str(text or '') and NAMED.search(bare) or not files and any(not re.search(r"\b(?:if|when|once|would|could|can|can['’]t|cannot|not|until|want me to|shall i|will)\b", re.split(r'[.!?\n]', bare[:m.start()])[-1] + ' ' + m[0], re.I) for m in THERE.finditer(bare)) else ''
