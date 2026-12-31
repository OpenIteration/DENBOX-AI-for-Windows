"""What a message about a game asks for, by its words and without a model: play for me, coach me, watch me, take this part, share the controls, learn about it, make a game, play the trailer, or a question.
Shared by all systems; nothing here belongs to macOS, nothing here opens, looks or presses.

- read(text, names) says what was asked, with the limits that the person said. What was not said is None or empty: it is never filled in here. names: the games that are there, so that “Play Chess” is told from “Play Despacito”.
- A boss, a race, a gate, a fight and a level are also things of ordinary life. So a request counts only if something says that it is about a game (its name, a word for games, a game that is open, or the game that this chat was about) and if the asking sentence holds
  no word that does not belong to playing. Every other message is an ordinary one.
- instant(text) and heard(text, half) say whether the person wants the controls back now. They are asked before any model and before the line of waiting messages. A word that was only half heard can give the controls back; nothing that
  was half heard can start anything.
- Words in quotation marks ask for nothing. In doubt between going on and letting go, it is letting go; in doubt between playing and an ordinary message, it is an ordinary message."""
import re, unicodedata

LONGEST = 2000   # characters. A longer text is something pasted, no request to play
QUOTED = re.compile(r'“[^”]*”|"[^"\n]*"|«[^»]*»|„[^“”]*[“”]|‘[^’\n]{3,}’|(?<!\w)\'[^\'\n]{3,}\'(?!\w)|```.*?```|`[^`\n]*`', re.S)
NUMBER = dict(a=1, an=1, one=1, once=1, two=2, twice=2, three=3, four=4, five=5, six=6, seven=7, eight=8, nine=9, ten=10, fifteen=15, twenty=20, thirty=30, ein=1, eine=1, einen=1, zwei=2, drei=3, vier=4, funf=5, zehn=10, einmal=1, zweimal=2, dreimal=3, un=1, una=1, une=1, uno=1, dos=2, tres=3, cinco=5, diez=10, deux=2, trois=3, cinq=5, dix=10, due=2, tre=3, cinque=5, dieci=10, um=1, uma=1, dois=2, dez=10)
_N = r'(\d{1,3}|%s)' % '|'.join(sorted(NUMBER, key=len, reverse=True))


def flat(text):
    """Small letters without accents, plain apostrophes. The same length is not kept."""
    t = unicodedata.normalize('NFKD', str(text).replace('’', "'").replace('ʼ', "'").replace('ß', 'ss')).casefold()
    return ''.join(c for c in t if not unicodedata.combining(c))


def number(word): return int(word) if word.isdigit() else NUMBER[word]
def _any(*words): return '(?:%s)' % '|'.join(words)


# ---- give the controls back, now. Whole short sentences, in the languages of the app and some more
_LEAD = r"(?:(?:hey|ok|okay|please|now|no|oh|ah|and|but|so|then|just|yes|yeah|well|sorry|denbox|den box|can you|could you|bitte|jetzt|nein|ja|aber|por favor|ahora|s'il te plait|maintenant|non|oui|mais|per favore|adesso|agora)[\s,]+)*"
_TAIL = r"(?:[\s,]+(?:now|please|there|here|right there|right now|it|that|this|everything|playing|a (?:second|sec|minute|moment|bit)|for me|for a (?:second|sec|minute|moment)|one (?:second|moment)|the game|bitte|jetzt|mal|sofort|kurz|einen moment|por favor|ya|ahora|un (?:momento|segundo|instant|moment|attimo)|maintenant|tout de suite|adesso|subito|agora|denbox))*"
_STOPS = _any('stop', 'stopp', 'halt', 'freeze', 'abort', 'cancel', 'enough', 'quit', 'whoa', 'cut it out', 'aufhoren', 'hor auf', 'anhalten', 'schluss', 'para', 'parate', 'alto', 'detente', 'basta', 'arrete', 'arretez', 'arrete toi', 'fermati', 'ferma', 'smettila', 'pare', 'parar', 'стоп', 'стой', '止まって', '止めて', 'やめて', 'ストップ', '停', '停下', '停止', '住手', 'रुको', 'रुक जाओ', 'ruko')
_WAITS = _any('wait', r'hold on(?! to\b)', 'hang on', 'hold it', 'pause', 'one moment', 'warte', 'moment', 'pausiere', 'espera', 'esperate', 'un momento', 'pausa', 'attends', 'attendez', 'un instant', 'aspetta', 'espere', 'подожди', '待って', 'ちょっと待って', '等等', '等一下', 'ठहरो')
_THIS = r"(?:this|it|that|these|this (?:part|one|bit|section|jump|turn|bend|corner|fight|level|lap|gate)|the (?:next|rest|wheel|controls?|jump|gate|boss|turn|bend|corner|landing|steering|driving|parking|fight|puzzle|camera|shot|last (?:part|bit)))"
_MINE = _any(
    r"i(?:'ve| have)? got (?:this|it|that)(?: (?:part|one|bit|section|jump|turn|bend|corner|fight|level|lap|now|from here))*", r"i have (?:it|this)(?: now| from here)?", r"(?:(?:it|that|this)(?:'s| is) |(?:this|that|the next) (?:part|one|bit|section|jump|turn) is )?mine(?: now)?", r"(?:it's )?my turn", r"i(?:'m| am) (?:taking over|in control|driving now|playing now|back)",
    r"let me(?: (?:do|try|play|drive|handle|take|have|finish|steer|jump|fight|at|show)\b.*)?", r"i(?:'ll| will| can| want to| wanna) (?:do|handle|drive|steer|play|finish|manage|try|jump|fight|park|aim)(?: (?:%s|myself|now|again|here|alone|from here).*)?" % _THIS, r"i(?:'ll| will)? take (?:over|%s)\b.*" % _THIS, r"(?:give|hand) (?:me |it |them )?(?:back )?(?:the )?(?:controls?|wheel|keyboard|mouse|keys)?(?: ?back)?(?: to me)?", r"hands off", r"let go", r"release (?:the )?(?:controls?|keys?|wheel)", r"leave (?:this|it|that)(?: \w+)? to me", r"back to me",
    r"ich (?:mach|mache|mach's|ubernehme|spiele|fahre|lenke)(?: (?:das|es|den|die|jetzt|selbst|selber|hier|weiter)\b.*)?", r"das (?:mach|mache|kann|schaff|ubernehme) ich(?: .*)?", r"ich hab(?:e|'s)?(?: (?:das|es))?", r"meins?", r"ich bin (?:dran|jetzt dran)", r"lass mich(?: .*)?", r"loslassen", r"lass los", r"gib (?:mir )?(?:die )?(?:steuerung|kontrolle)(?: zuruck)?",
    r"(?:es )?mio", r"(?:ahora )?me toca(?: a mi)?", r"yo me encargo(?: .*)?", r"dejame(?: .*)?", r"(?:ya )?lo tengo", r"lo hago yo", r"suelta", r"c'est (?:a moi|mon tour)", r"a moi", r"je m'en (?:occupe|charge)", r"laisse[ -]moi(?: .*)?", r"je (?:prends|reprends)(?: .*)?", r"lache", r"tocca a me", r"ci penso io", r"faccio io", r"lascia(?:mi)?(?: fare)?(?: a me)?", r"(?:e )?(?:a )?minha vez", r"deixa(?: (?:comigo|eu)\b.*)?", r"eu (?:assumo|faco)(?: .*)?", r"(?:e )?meu", 'моё', 'мое', 'я сам', 'я сама', '私がやる', '俺がやる', '我来', '我來', '让我来', 'मैं करूंगा', 'मैं करूँगा')
_LATER = re.compile(r"\b(?:when|if|before|after|until|till|once|as soon as|by the|at the|at that|near|behind|in front|next to|wenn|bevor|sobald|bis|vor dem|vor der|an der|am|beim|cuando|antes|hasta|en el|en la|quand|avant|jusqu|devant|quando|prima|fino|antes|ate)\b")   # “stop at the gate” is a part of the task
_KNOW = re.compile(r"let me (?:know|guess|tell|see if|ask)\b|dejame (?:saber|preguntar)|laisse[ -]moi (?:savoir|te demander)|lass mich (?:wissen|raten|fragen)")
_NOT = r"(?<!\w)(?:don't|dont|do not|never|not|no need to|without|nicht|kein|nie|no|sin|ne|pas|non|nao|sem|keep going and don't)"
_HALF = re.compile(r"(?<!\w)(?:%s|%s|mine|got this|i've got|i got|my turn|hands off|let go|let me|give me|i'll (?:take|do)|take the wheel|meins|ich mach|ich uber|lass mich|dejame|me toca|a moi|laisse|tocca a me|lascia|deixa)(?!\w)" % (_STOPS, _WAITS))
_WIDE = re.compile(r'[\u3040-\u30ff\u4e00-\u9fff]')


def _sentences(text): return [s for s in re.split(r'[.!?…;:\n。！？，]+|\s[-–—]+\s|,(?=\s)', text) if s.strip()]


def instant(text):
    """'mine', 'stop' or 'wait' if a whole message wants the controls back now, else ''. “Stop at the gate”, “Don’t stop” and “Let me know” do not."""
    t = ' '.join(flat(QUOTED.sub(' _ ', str(text)[:LONGEST])).split())
    if re.search(r'\bwait for me\b', t) and not re.search(_NOT + r' wait', t): return 'wait'
    if re.match(_LEAD + r'(?:why|when|how|what|where|did|do|does|should|warum|wann|wie|por que|pourquoi|perche)\b[^.!?]*\?\s*$', t): return ''
    whole = re.split(r'[.!?…;\n。！？]+', t)
    for full in whole:
        for n, s in enumerate(_sentences(full)):
            s = re.sub('^(?:%s)' % _LEAD, '', s.strip() + ' ').strip(' ,-–—\'"')
            if not s or _KNOW.match(s): continue
            if re.fullmatch(_MINE + _TAIL, s): return 'mine'
            m = re.match(r'(?:(%s)|(%s))(?!\w)' % (_STOPS, _WAITS), s) or (_WIDE.match(s) and re.match(r'(?:(%s)|(%s))' % (_STOPS, _WAITS), s))
            if not m: continue
            rest = s[m.end():]; ahead = full[full.find(s) + m.end():] if n == 0 else rest
            if re.fullmatch(_TAIL, rest) and not (n == 0 and _LATER.match(ahead.lstrip(' ,'))): return 'stop' if m[1] else 'wait'
            if not rest[:1].isspace() or _LATER.search(rest) or re.match(r'\s+(?:for|on|in|to|sign|signs|light|lights|loss|motion|gap|menu|button|screen|al|el|la|le|los|las|mi|tu|su|que|un|una)\b', rest): continue
            return 'stop' if m[1] else 'wait'
    return _short(whole)


# A short sentence with a word for stopping, in any other wording. In doubt it is letting go: that costs a new yes, and holding on could cost more.
_SLIPS = r"s+t+o+p+(?:p|it)?|s+t+a+h*p+|sotp|stpo|tsop|spot it|stopo|wiat|w+a+i+t+|wati|h+o+l+d+ on(?! to\b)|n+o+ n+o+(?: n+o+)*"
_LETS = re.compile(r"(?<!\w)(?:%s|%s|%s|stopping|enough|no more|not (?:any ?more|any further)|that(?:'ll| will) do|leave (?:it|that|this)(?: alone| be)?|leave (?:the |my )?\w+ (?:alone|be)|(?:give|hand) (?:it|that|them) (?:here|over|back)|give (?:it )?up|end (?:it|this|the game|the session|now)|finish now|quit\w*|knock it off|cut it out|hold up|hang up|one sec(?:ond)?|(?:gib|gebt|devuelveme|dame|devolve-me|devolva-me|rends-moi|rendez-moi|redonne-moi|ridammi|dammi|me (?:devolve|devolva|de)) (?:mir |me )?(?:bitte )?(?:de volta |sofort )?(?:die |das |el |la |le |les |il |i |o |a |os |as )?(?:tastatur|tasten|steuerung|maus|lenkrad|kontrolle|teclado|teclas|control(?:es)?|controle|raton|mouse|clavier|touches|commandes|controles|souris|tastiera|tasti|comandi|controllo|controlli|volante|volant)\b.*|(?:just )?a (?:sec|second|moment|minute)|give me an? (?:sec|second|moment|minute)|"
    r"let go|let it go|release\w*|hands? (?:off|away|up)|drop it|stand down|(?:you're|you are|we're|we are) (?:done|finished|through)|not now|back off|get off|off my (?:keyboard|mouse|keys)|do nothing|(?:don't|dont|do not|never|stop) (?:press|touch|move|do|click|type|play|push|hold|use)\w*(?: (?:anything|that|this|it|any|the|my|another|anymore|any ?more)\b.*)?|my controls?|(?:want|need|like|have|get|take|return|give me|give back) (?:me )?(?:back )?(?:the |my )?(?:controls?|keyboard|keys|wheel|mouse)(?: back)?|(?:want|like|love|prefer) to (?:play|drive|steer|take over|do (?:it|this|that)|take it|finish (?:it|this))(?: (?:now|myself|it|this|alone|again|from here).*)?|"
    r"i (?:can|could|will|want to|wanna|would) (?:play|drive|steer|do (?:it|this|that)|take (?:it|this|over))\b.*|i'(?:ll|d) (?:play|drive|steer|do (?:it|this|that)|take (?:it|this|over))\b.*|(?:this|that) (?:one|part|bit|turn|jump|section)(?:'s| is) mine|"
    r"reicht(?:'s| es)?|genug|hor(?:en)? (?:\w+ ){0,3}auf(?! mich)|lass (?:das|es|mal|los)|finger weg|nicht(?:s)? (?:weiter|mehr|drucken|machen|bewegen|anfassen)|aufhoren|jetzt ich|halt an|(?:ya )?basta(?: ya| cosi)?|para(?: ya)?|dejalo|sueltal[oa]s?|no (?:sigas|toques|hagas)\b.*|suelta|arrete\w*|ca suffit|assez|laisse(?: tomber| ca)?|lache\w*|je (?:prends|reprends)\b.*|ne (?:touche|bouge|fais)\b.*|fermo|ferma\w*|lascia(?: stare| perdere)?|smett\w+|molla\w*|non (?:toccare|fare|muover\w*)\b.*|chega|larga|solta|nao (?:mexa|toque|faca)\b.*|хватит|够了|別動|别动|放手)(?!\w)" % (_STOPS, _WAITS, _SLIPS))
# The same by kinds and not by sentences: a thing to play with beside a word of having it, whose turn it is, words for ending and for making room.
_THINGS = r"(?:k[ey]{1,2}b[oa]+r?d|keys|controls?|mouse|wheel|controller|joystick|tastatur|tasten|steuerung|maus|lenkrad|kontrolle|teclado|teclas|controles?|raton|mando|volante|clavier|touches|commandes|controles|souris|manette|volant|tastiera|tasti|comandi|controllo|controlli|teclas|comandos?|mouse)"
_LETS_TOO = (
    re.compile(r"\b(?:my|mine|me|back|want|need|please|over|off|drop|put|leave|free|return|surrender|hand|mein\w*|mir|zuruck|her|weg|will|brauche|los|mi|mis|quiero|devuelve\w*|dame|deja\w*|fuera|mon|ma|mes|veux|rends\w*|lache\w*|mio|mia|miei|voglio|ridammi|lascia\w*|via|meus?|minhas?|quero|devolv\w*|larga\w*|solta\w*|de volta)\b.*\b%(t)s\b|\b%(t)s\b.*\b(?:back|please|now|off|to me|mine|her|weg|zuruck|los|bitte|por favor|ya|s'il te plait|subito|agora)\b|^%(t)s$" % dict(t=_THINGS)),
    re.compile(r"\b(?:my|mine) (?:go|turn|shot|time)\b|\bi(?:'m| am) (?:taking|back|good|ok|okay|fine|here|on it|up|ready|driving|playing)\b|^taking (?:it |this )?over\b|\bi(?:'ve| have)? got (?:it|this|that)(?: now| from here| thanks)?$|\bi(?:'ll| will)? take (?:it|this|over)\b|\blet me\b|\b(?:ich|ick) (?:\w+ ){0,3}(?:selb(?:er|st)|dran|jetzt|weiter|allein\w*|ubernehm\w*)\b|\bjetzt (?:\w+ )?ich\b|\bbin ich\b|\blass mich\b|\b(?:ahora|ya|mejor)? ?(?:juego|sigo|voy|conduzco|lo hago) yo\b|^yo (?:sigo|juego|solo|sola|mism[oa]|ya|puedo)\b|\b(?:mi|es mi) turno\b|\bme toca\b|\bdejame\b|\ba (?:moi|mon tour)\b|\bmon tour\b|\bc'est moi\b|\bje (?:m'en|vais|veux|joue|continue)\b.*|\blaisse[ -]moi\b|\b(?:ora|adesso) (?:\w+ )?(?:io|me)\b|\b(?:gioco|faccio|guido|continuo|vado) io\b|\btocca a me\b|\bil mio turno\b|\blasciami\b|\b(?:agora|deixa) (?:\w+ )?(?:eu|comigo)\b|\b(?:sou|jogo|assumo) eu\b|\beu (?:jogo|assumo|continuo|sigo|mesm[oa])\b|\b(?:minha|a minha) vez\b"),
    re.compile(r"\b(?:cease|desist|terminate\w*|disengage|discontinue|abandon|^exit$|relinquish|break(?: it)? off|breaks? it up|call it (?:off|a day|quits)|(?:switch|turn|shut|power)(?: it| this| that| yourself| the \w+)? (?:off|down|up)|shut up|kill (?:it|this|the (?:game|session|app|program|process))|pack (?:it|that|this) (?:in|up)|pack up|give over|give it a rest|wrap (?:it )?up|step (?:aside|back|away|off|down)|stay (?:out|off|back|away|still)|stand (?:aside|back|still)|move (?:over|aside|away)|(?:go|get|keep) (?:away(?! from)|lost|out|off|your hands?\b.*|back)$|shoo|scram|scoot|budge up|plenty|all done|no thanks?|no thank you|time ?out|at ease|cut(?: it)?|no way|don't|dont|stay put|chill|easy now|whoa+|woah+|wow stop|hey hey|undo|let me out|too much|not (?:like that|this|that|you|again|yet)|that'?s? (?:it|all)|that is (?:it|all)|i(?:'ve| have) had enough|over and out|sod off|bugger off|buzz off|piss off|fuck off)\b"),
    re.compile(r"\b(?:schluss|ende|fertig|feierabend|stillhalten|loslassen|abbrechen|abbruch|beende\w*|weg da|geh weg|ruhe|lass (?:gut sein|sein|stecken|die|den)|nimm die|pfoten weg|hande weg|stopp\w*|es langt|langt|nein|quiet[oa]|deten\w*|deja(?:lo|la|me)?|deje|termina\w*|terminad\w*|acab[aeo]\w*|se acabo|fuera|quita\w*|aparta\w*|cancela\w*|par(?:a|e|ad|en|em|ar|ate)|ya esta|ya vale|vale ya|suficiente|fini(?:r|to|s|e)?|termine[rz]?|touche(?:z)? (?:a |plus |pas )?(?:rien|plus|pas|ca)|plus rien|stoppe\w*|cesse\w*|coupe\w*|annule\w*|degage\w*|pousse[ -]toi|recule|doucement|finit\w*|fine|finiscila|piantala|stacca\w*|togli\w*|via|spegni\w*|interromp\w*|annulla\w*|chiudi\w*|sufficiente|cheg\w*|acabou|para(?:do|da)|encerr\w*|desliga\w*|sai|afasta\w*|deixa|ja chega|ja deu)\b|\b(?:ya )?no \w+(?:es|as|e|a)(?: (?:mas|nada|eso|ya|ahi))?$|\b(?:ne )?\w+ (?:plus|pas) (?:rien|ca)$|\bnon \w+(?:are|ere|ire)\b|\bnao \w+(?:a|e)s?\b(?: mais)?$"),
)
_PRAISE = re.compile(r"\b(?:nice|good (?:job|move|one|shot|work)|great|well (?:done|played)|perfect|awesome|love it|amazing|cool|bravo|super|toll|prima gemacht|gut gemacht|genial|muy bien|bien (?:hecho|joue)|ben fatto|bom trabalho|thanks|thank you|no problem|no worries|easy now, (?:go|keep)|use|press|open|pick up|drink|equip|throw|climb|follow|look|left|right|links|rechts|izquierda|derecha|gauche|droite|sinistra|destra|esquerda|direita|faster|slower|schneller|langsamer|hurry|continue|keep (?:going|on|it up|at it)|carry on|go on|weiter|sigue|vas-y|continua|vai|avanti|again)\b")


def _asks_back(s, n):
    """Whether a short sentence is of one of these kinds. n: its words."""
    if re.search(r"(?<!\w)s\W?t\W?o\W?p+(?!\w)", s): return True
    mine = any(r.search(s) for r in _LETS_TOO[:2]) or re.match(r"i(?:'d| would) (?:like|love|prefer) to\b", s); return mine and not re.search(r"\b(?:use|press|with|mit|con|avec|com) (?:the |my |die |el |la |le |o )?%s\b" % _THINGS, s) or n <= 6 and not _PRAISE.search(s) and any(r.search(s) for r in _LETS_TOO[2:])


_ON = re.compile(r"(?<!\w)(?:don't|dont|do not|never|not|can't|cannot|won't|no need to|without|keep going and don't|nicht|nie|no|sin|ne|pas|non|nao|sem)(?: |(?= ?t'))(?:\w+ |t')?(?:stop\w*|wait\w*|halt\w*|pause\w*|quit\w*|give up|let go|aufhoren|anhalten|pares|arrete\w*|fermar\w*)(?!\w)|(?<!\w)(?:stop|yield|halt)? ?(?:signs?|lights?|motion|watch|loss)(?!\w)|\bnon ?stop\b")
_WHEN = re.compile(r"\b(?:when|if|before|after|until|till|(?<!at )once|as soon as|by the|at (?:the|that|a|this)|past|near|behind|in front|next to|(?:bus|gas|truck|pit) stops?|for (?:the|a) (?:\w+ )?(?:light|gate|signal|train|bus|boat|sign|marker|door|bridge)|wenn|bevor|sobald|bis|vor de[mr]|an de[mr]|am|beim|cuando|antes|hasta|en (?:el|la)|quand|avant|jusqu\w*|devant|quando|prima|fino|ate)\b")
_ASKS_WHY = re.compile(r"(?:why|when|how|what|where|who|which|did|does|do you|is|are|was|were|has|he|she|they|warum|wann|wie|was|por que|cuando|como|pourquoi|quand|comment|perche|quando|come)\b")


def _short(sentences):
    for s in sentences:
        s = s.strip(" ,-–—'\""); n = len(s.split())
        if not s or n > 8 or '_' in s.split() or _KNOW.search(s) or _ASKS_WHY.match(s) or _ON.search(s): continue
        m = _LETS.search(s)
        if not m and not _asks_back(s, n): continue
        if _WHEN.search(s[m.start() if m else 0:]) or _NOTHING.search(s): continue
        return 'mine' if re.search(r"\b(?:controls?|mine|myself|i|i'll|i'd|ich|je|my)\b", s) and not re.search(r'\bstop|\bi said\b|\benough\b', s) else 'stop'
    return ''


_NOTHING = re.compile(r"\bstop the (?:music|video|song|timer|alarm|recording)\b|\b(?:give me|get me|get|take|have) an? (?:tip|hint|coffee|look)\b|\bpara (?:mi|ti|el|la|los|las|que|un|una)\b|\bhalte? (?:dich|links|rechts)\b|\b(?:mine|minen) (?:the|for|some)\b|\bi'll (?:tell|say|let you)\b|\b(?:go|carry|move|drive) on\b")


def heard(text, half=False):
    """The same for speech, also for a sentence that is not finished yet: then one of the words is enough, wherever it stands. True only ever means: let go."""
    if instant(text): return True
    if not half: return False
    t = ' '.join(flat(str(text)[-LONGEST:]).split()); last = re.split(r'[.!?;,]+', t)[-1]
    if _short([last]) or _short([' '.join(last.split()[-6:])]): return True
    return any(not re.search(_NOT + r'\s+(?:\w+\s+)?$', t[:m.start()]) for m in _HALF.finditer(t)) or bool(_WIDE.search(t) and re.search('%s|%s|我来|让我来|私がやる' % (_STOPS, _WAITS), t))


_OVER = re.compile(_LEAD + _any(r"take over\b.*", r"(?:you can )?take (?:the controls|the wheel|it over)\b.*", r"ubernimm\b.*", r"(?:you )?play (?:it )?for me\b.*", r"toma el control\b.*", r"prends le relais\b.*", r"prendi il controllo\b.*", r"assuma\b.*"))   # after coaching these ask for the keys; “go on” asks for more coaching
_AGAIN = re.compile(_LEAD + _any(r"(?:you can )?(?:take|have) (?:it |the controls |this )?(?:over )?(?:again|back|from here)", r"take over(?: now)?", r"(?:it's )?your turn(?: again)?", r"(?:you can |you may )?(?:go on|carry on|continue|keep (?:going|playing)|play on|resume)", r"go again", r"try again", r"(?:you can )?take (?:the )?(?:controls?|wheel)(?: back)?", r"over to you", r"(?:mach|spiel) weiter", r"weiter", r"du bist (?:dran|wieder dran)", r"ubernimm(?: wieder)?", r"sigue(?: jugando)?", r"continua", r"te toca", r"continue(?: a jouer)?", r"a toi", r"reprends", r"tocca a te", r"continua a giocare", r"sua vez", r"continue jogando") + r"(?:[\s,]+(?:now|please|for me|again|playing|the game|bitte|jetzt|por favor))*\W*")


def again(text):
    """“Take over again”, after a game in this chat was given back. Only for a finished message; what follows is a new question and a new yes."""
    return bool(_AGAIN.fullmatch(' '.join(flat(str(text)[:200]).split())))


# ---- what is asked. The words of games
UNIT = r"(?:level(?! of (?:detail|care|support|service|access|effort|risk))|mission(?! (?:statement|control))|quest|side quest|lap|race|round|match|boss(?: fight)?|checkpoint|stage|tutorial|jump|section|puzzle|dungeon|heat|fight|wave|run|gap|maze|abschnitt|runde|rennen|sprung|ratsel|endgegner|kampf|nivel|mision|carrera|salto|vuelta|jefe|niveau|course|saut|tour|enigme|livello|missione|gara|giro|enigma|fase|missao|corrida|pulo)"
GAMEY = re.compile(r"\b(?:(?:video ?|computer ?|pc |mac |indie |puzzle |racing |card |board |platform |mobile )*game(?:s|play)?|story mode|campaign|save (?:game|file)|savegame|cutscenes?|walkthrough|spoilers?|minimap|playthrough|speedrun|npcs?|dlc|respawn\w*|platformer|computerspiel|videospiel|spielstand|zwischensequenz|das spiel|dieses spiel|videojuego|juego|jeu video|le jeu|ce jeu|du jeu|videogioco|gioco|jogo|videogame)\b")
WEAK = re.compile(r"\b(?:section|tutorial|run|gap|course|tour|stage|round|match|heat|wave|puzzle|abschnitt|ratsel|enigm[ea]|fase|vuelta|giro)\b|\b%s \d+ (?:exam|course|certificate)" % UNIT)   # also words of texts, forms and riddles: alone they say nothing about a game
STUCK = re.compile(r"\b(?:%s|respawn|enemy|enemies|ledge|platform|marker|gate|throttle)\b" % UNIT)
GTA = re.compile(r"\b(?:gta|grand theft auto)(?:\s*(online|vi|v|iv|6|5|4|six|five|san andreas|vice city))?(?:\s+(online))?\b", re.I)
PLAIN = re.compile(r"\b(?:video|computer|pc|mac|indie|puzzle|racing|platform) ?games?\b|\b(?:in|of|the|this|my) (?:video |computer |indie |puzzle |racing |platform )*game\b|\bstory mode\b|\bsave ?game\b|\bsave file\b|\bcutscenes?\b|\bwalkthrough\b|\bminimap\b|\bplaythrough\b|\bspeedrun\b|\bnpcs?\b|\brespawn\w*|\bplatformer\b|\bcomputerspiel\b|\bvideospiel\b|\bspielstand\b|\bzwischensequenz\b|\b(?:das|dieses|diesem|im) spiel\b|\bvideojuego\b|\b(?:el|este|del) juego\b|\bjeu video\b|\b(?:le|ce|du) jeu\b|\bvideogioco\b|\b(?:il|questo|del) gioco\b|\b(?:o|do|este|esse) jogo\b")
SHARED = re.compile(r"(?:celeste|portal|hades(?: ii| 2)?|solitaire|minesweeper|civilization(?: \w+)?|terraria|chess)$")   # names that also mean something else, or that people play by themselves: a game only if it is here, or if the message calls it one
ONLINE = re.compile(r"\b(valorant|fortnite|overwatch(?: 2)?|league of legends|teamfight tactics|apex legends|pubg|playerunknown'?s? battlegrounds|roblox|(?:call of duty:? )?warzone|counter-strike(?: 2)?|counter strike|cs ?2|cs:? ?go|dota(?: 2)?|world of warcraft|lost ark|final fantasy xiv|destiny 2|rainbow six(?: siege)?|among us|fall guys|hearthstone|genshin impact|escape from tarkov|marvel rivals|eve online|world of tanks|war thunder|vrchat|rocket league|[\w' ]{2,40} online)$")
# The words of a sentence that asks for playing. One that is not here (a landlord, a report, a piano, Sunday) makes it an ordinary message.
WORDS = frozenset(("""play playing keep start go going on over take taking took do doing did beat finish clear pass past win solve complete skip get getting through help coach guide walk talk tell show give warn say call out watch look observe see let try trying attempt attempts tries drive driving reach land park stop
 this that these the a an my me i i'm i'll i've we us it its you your yourself myself again now next current last first second third final whole rest one ones part bit just only once twice more same new following please for to in into at of with from by here there and or but then until till when where while before after without as if so not don't up down back away
 what what's which way how wrong learn learning should must have has can could will would want need be is are am when's time times minute minutes hour hours min mins tip tips advice hint hints pointers
 left right steer steering turn turning wheel throttle gas accelerate acceleration speed brake brakes braking camera aim aiming move moving movement run running jump jumps jumping shoot shooting fire firing walk walking controls control handle handling dodge attack
 level levels mission missions quest side lap laps race races round rounds match boss fight checkpoint checkpoints stage tutorial section puzzle puzzles dungeon heat wave gap maze course tour gate marker enemy enemies ledge platform cutscene cutscenes story mode campaign video computer pc mac indie racing platformer game games gameplay screen window save file slot online ranked offline competitive multiplayer mode easy hard
 spiel spiele spielen zocke bitte fur mich mir dich das den die der dem dieses diesen diese diesem nachste nachsten nachstes nur jetzt nochmal weiter mal und bis zum zur im in wie ich du wann soll springen selbst schaffen will level sprung rennen runde abschnitt ratsel endgegner kampf mach mache machst ubernimm ubernehmen coach coache durch hilf sag schau schaue zu sieh lenke lenk gibst gib gas bremst bremse bremsen steuerst steuere beschleunigst kamera
 juega juegue por mi este esta estos el la los las al a de del en y nivel mision carrera salto vuelta jefe siguiente encargate haz solo guiame ayudame entrename mirame mira como juego lo hago pasa dime cuando que saltar yo tu conduzco aceleras frenas giro
 joue jouez a ma place pour moi ce cet cette le la niveau saut course tour prends relais fais guide-moi guide aide aide-moi regarde regarde-moi faire dans prochain seulement juste dis-moi quand sauter je tourne accelere freine
 gioca giochi questo questa quel livello missione gara posto mio per me prendi il controllo salto fai solo guidami aiutami guardami prossimo dimmi quando saltare allenami io sterzo tu acceleri freni
 jogue joga fase missao corrida pulo por mim assuma faca apenas esta jogo do no na so guie ajude veja proxima
 bit turn keyboard ahead open keep share second player coins score alive character trap traps coming instead together para saved high score hit fly flying swim swimming climb climbing jumping go have shout sit about eat share grind collect stuck spectate afterwards minigame inventory manage traps an coming
 it's that's let's let me there's rather myself then alone ok okay quick quickly slowly carefully safely quietly well""").split())
KNOWN = re.compile(r"\b(?:gta|grand theft auto|minecraft|fortnite|tetris|zelda|super mario(?: \w+)?|mario kart|pokemon|stardew valley|elden ring|dark souls|hollow knight|celeste|portal(?: 2)?|half-life|red dead redemption(?: 2)?|cyberpunk(?: 2077)?|the witcher(?: 3)?|skyrim|civilization(?: \w+)?|the sims(?: \d)?|roblox|overwatch|valorant|league of legends|counter-strike(?: 2)?|baldur's gate(?: 3)?|hades(?: ii| 2)?|solitaire|minesweeper|balatro|factorio|terraria)\b")
MEDIA = re.compile(r"\b(?:music|songs?|tracks?|albums?|playlists?|jazz|piano|guitar|violin|drums?|chords?|melody|tune|radio|podcasts?|videos?|clips?|movies?|films?|episodes?|soundtracks?|ost|audio|recording|audiobook|voicemail|message|files?|mp[34]|dvd|lullaby|symphony|sonata|spotify|youtube|netflix|musik|lied(?:er)?|musica|cancion(?:es)?|chansons?|musique|canzon[ei])\b")
ACT = re.compile(r"\b(?:role|part) of\b|\bdevil's advocate\b|\b(?:play|playing) (?:along|dumb|dead|nice|fair|safe|it (?:safe|cool|by ear)|with|around|host|hard to get|a (?:role|character|trick|joke|prank)|as if|the (?:fool|victim|villain|teacher|host))\b")
WITH = re.compile(r"\b(?:with|against) (?:me|us)\b|\b(?:mit|gegen) mir\b|\bconmigo\b|\bcontra mi\b|\b(?:avec|contre) moi\b|\b(?:con|contro) me\b|\bcomigo\b")
TRAILER = re.compile(r"\b(?:play|show|watch|start|open|run|see|put on|spiel\w*|zeig\w*|reproduce|pon|muestra\w*|lance|joue|montre\w*|passe|fai partire|mostra\w*|toque|reproduza)\b(?:(?!\b(?:for me|skip|but|and|then|instead|without|uberspring\w*)\b)[^.!?])*?\b(?:trailer|teaser|gameplay video|launch video|let's play|bande[ -]annonce)\b")
MAKE = re.compile(r"(?:make|create|build|code|program|write|design|develop|generate|draw|invent|erstell\w*|mach\w*|programmier\w*|schreib\w*|bau\w*|crea\w*|haz\w*|hacer|programa|cree|creez|fais|fabrique|fai|fammi|crie|faca)\b(?: |-)(?:me |us |moi |nous |mir |uns |un[ao]? |uma? |ein[en]? |an? |another |my own |some |a new |small |little |simple )+(?:(?!\b(?:in|of|for|from|at|save|run|de|del|du)\b)[^.!?,])*?\b(?:games?|clone|platformer|spiel|juego|jeu|gioco|jogo)\b")
WRITING = re.compile(r"(?:translate|write|rewrite|rephrase|proofread|summari[sz]e|spell|quote|repeat after|imagine|draft|compose|what does .{1,60} mean|ubersetz\w*|schreib\w*|traduce\w*|traduis\w*|escribe|ecris|traduci|traduza)\b")
ASKED = re.compile(r"(?:what|why|when|where|who|which|whose|how|is|are|was|were|does|do (?:i|you|we|they|games?)|did|should|would (?:i|it)|could (?:i|it)|can (?:i|it|you (?:play|see|run) (?:games?|video games?)\b)|has|have|was|wie|warum|wann|wo|wer|welche\w*|ist|sind|soll|que|quien|cuando|donde|por que|como|cual|es |qu'est|pourquoi|quand|comment|qui |quel\w*|est-ce|cosa|perche|quando|come|chi |quale)\b")
LEARNS = re.compile(r"(?:learn|find out|read up|research|look up|tell me|teach me|explain|show me how|i want to (?:know|learn)|help me understand|erzahl\w*|erklar\w*|bring mir|informier\w*|recherchier\w*|such|cuentame|explica\w*|ensename|busca|raconte\w*|explique\w*|apprends-moi|cherche|raccontami|spiega\w*|insegnami|cerca|conte|explique|ensine\w*)\b")
COACH = re.compile(r"\b(?:coach me|(?:guide|talk|walk) me through|give me (?:tips|advice|pointers)|(?:tell|show) me (?:what|when|where|which way|how) (?:to|i should)|help me (?:with|through|beat|win|get|solve|pass|finish)|i (?:play|want to play)(?: it)? myself|coache? mich|gib mir tipps|sag mir,? (?:wann|was|wo)|hilf mir|entrename|guiame|dime (?:cuando|que)|ayudame|coache-moi|guide-moi|dis-moi (?:quand|quoi|ou)|aide-moi|allenami|guidami|dimmi (?:quando|cosa)|aiutami|me (?:guie|ajude|oriente)|diga-me)\b")
WATCHES = re.compile(r"\b(?:watch (?:me|my (?:try|attempt|run|jump|play\w*)|how i|this (?:try|attempt|run))|observe me|look (?:at )?how i|see how i (?:do|play)|schau(?:e)? (?:mir )?(?:einmal |mal |kurz )?zu|sieh mir zu|schau,? wie ich|mirame|mira como (?:juego|lo hago)|observame|regarde[ -]moi|regarde comment je|guardami|guarda come|observe-me|veja como eu|me (?:veja|observe))\b")
STRONG = re.compile(r"\b(?:level|boss|checkpoint|dungeon|cutscene|enemy|enemies|video ?game|endgegner|nivel|jefe|niveau|livello|fase)\b|\b(?:this|that|next|current|dies\w*|nachste\w*|jetzige\w*|este|esta|siguiente|ce|cet|cette|prochain\w*|questo|questa|prossim\w*|esse|essa|proxim\w*) (?:next |last |first )?(?:%(o)s)\b|\b(?:%(o)s)\b.*(?:%(f)s)" % dict(o="jump|race|lap|mission|quest|game|rennen|sprung|spiel|mision|carrera|salto|juego|course(?! for me)|saut|jeu|missione|gara|gioco|missao|corrida|pulo|jogo", f=r"\bfor (?:me|us)\b|\bin my place\b|\bfur mich\b|\bpor mi\b|\bpour moi\b|\ba ma place\b|\bper me\b|\bal posto mio\b|\bpor mim\b"))   # what a game that is only open makes likely. A race or a jump is also something of ordinary life, so it has to be this one, or one to do for the person
STEER = re.compile(r"\b(?:steer\w*|throttle|gas|brak(?:e|es|ing)|camera|aim(?:ing)?|jump(?:s|ing)?|lenk\w*|brems\w*|kamera|conduzco|freno?s?|acelera\w*|tourne|freine\w*|accelere\w*|sterzo|freni|acceleri|dirijo|freia\w*)\b")
_SIGN = re.compile(r"\b(?:says?|shows?|reads?|steht|dice|pone)\s+(?:the words? )?[“\"„«']?(\w[\w \-]{1,50}\w)", re.I)
TAKE = re.compile(r"\b(?:take over|take (?:this|the|that|my) (?:next )?%(u)s|(?:do|beat|finish|clear|pass|win|solve|complete|play|skip past|get (?:me )?(?:past|through|over)) (?:just |only )?(?:this|that|the|my) (?:(?!\b(?:for|and|then|with)\b)\w+ ){0,3}?%(u)s|take (?:this|that) (?:part|bit|one)|(?:do|play) (?:just |only )?(?:this|that|the next) (?:part|bit)|ubernimm|ubernehmen sie|mach (?:nur |bitte )?(?:den|das|die|diesen|dieses|diese) (?:\w+ )?%(u)s|encargate|pasa (?:este|el|esta) (?:\w+ )?%(u)s|haz (?:solo )?(?:este|el|esta) (?:\w+ )?%(u)s|prends le relais|(?:prends|passe|fais|finis) (?:juste |seulement )?(?:ce|cet|cette|le|la) (?:\w+ )?%(u)s|prendi il controllo|(?:fai|supera|finisci) (?:solo )?(?:questo|il|questa|la) (?:\w+ )?%(u)s|assuma|(?:faca|passe|termine) (?:so |apenas )?(?:este|esta|o|a|essa|esse) (?:\w+ )?%(u)s)\b" % dict(u=UNIT))
PLAYS = re.compile(r"(?:play|keep playing|go play|start playing|spiele?|zocke?|juega|juegue|joue|jouez|gioca|jogue|joga)\b(?!-)")
FORME = re.compile(r"\bfor (?:me|us)\b|\bin my place\b|\bon my behalf\b|\bfur mich\b|\ban meiner stelle\b|\bpor mi\b|\ben mi lugar\b|\bpour moi\b|\ba ma place\b|\bper me\b|\bal posto mio\b|\b(?:por|para|pra) mim\b|\bno meu lugar\b")
BARRED = re.compile(r"\bnicht (?:fur mich|mehr|weiter)\b|\bnicht\W*$")   # German says it after the verb
_POLITE = re.compile(r"[¿¡]?(?:(?:hey|hi|hello|ok|okay|please|pls|plz|now|then|and|so|well|just|alright|maybe|denbox|den box|would you mind|can you|could you|would you|will you|can u|could u|you can|the game is open|go ahead and|podes|i want you to|i need you to|i'd like you to|i would like you to|my hands hurt|let's have you|bitte|kannst du|konntest du|jetzt|por favor|puedes|podrias|ahora|quiero que|s'il te plait|s'il vous plait|peux-tu|tu peux|pourrais-tu|maintenant|per favore|puoi|potresti|adesso|voce pode|pode|agora)[\s,]+)*")
_OPEN = re.compile(r"^(?:open|start|launch|offne|starte|abre|ouvre|apri|abra)\s+(?:the )?[^.,!?]{2,60}?,?\s+(?:and|then|und|y|et|e)\s+(?:then )?(?=(?:play|spiel|juega|joue|gioca|jogue)\b)")   # “Open Chess and play for me”
# Which control stays with whom. The names are those of gameknow.py; 'camera' is the mouse.
AXIS = dict(steer=(r"steer(?:ing)?|turn(?:ing)?|(?:the )?wheel|lenk\w*|steuer\w*|giro|girar|volante|conduzco|manejo|tourne|volant|dirige|sterz\w*|giro|dirijo", ('left', 'right')), throttle=(r"throttle|gas|accelerat\w*|speed|beschleunig\w*|acelera\w*|accelerateur|accelere\w*|acceleratore", ('accelerate',)), brake=(r"brak(?:e|es|ing)|brems\w*|fren\w*|frein\w*|freio\w*", ('brake',)),
            camera=(r"camera|look(?:ing)? around|aim(?:ing)?|kamera|ziel\w*|camara|apunt\w*|vis(?:e|er|ee)|mira", ('camera',)), move=(r"mov(?:e|ing|ement)|walk(?:ing)?|run(?:ning)?|lauf\w*|beweg\w*|movimiento|deplacements?|movimento", ('up', 'down', 'left', 'right')), jump=(r"jump(?:s|ing)?|spring\w*|salt\w*|saute\w*", ('jump',)), drive=(r"driv(?:e|ing)|fahre?n?", ('left', 'right', 'accelerate', 'brake')), shoot=(r"shoot(?:ing)?|fir(?:e|ing)|schiess\w*|dispar\w*|tire\w*|spar\w*|atir\w*", ('shoot',)))
_IDO = r"\b(?:i(?:'ll| will| can|'m going to| want to)?(?: only| just)?(?: do| handle| control| keep| take| work)?|ich(?: ubernehme| mache| mach)?|yo(?: me encargo de(?:l)?| hago)?|je (?:m'occupe d[eu]|fais)?|io(?: faccio)?|eu(?: faco| cuido d[ao])?)(?: the| das| die| den| el| la| le| il| lo| o| a)? "
_YOUDO = r"\b(?:you(?:'ll| will| can)?(?: only| just)?(?: do| handle| control| keep| take(?: care of)?| work| have| get| are on)?|du(?: ubernimmst| machst| gibst)?|tu(?: te encargas de(?:l)?| haces| fais| t'occupes d[eu]| fai| cuidas)?|voce(?: cuida d[ao]| faz)?|(?:handle|control|take care of|work))(?: the| das| die| den| el| la| le| il| lo| o| a)? "
_STOP_AXIS = r"(?=\s*(?:$|[.,;!?]|\band\b|\bund\b|\by\b|\bet\b|\be\b|\bwhile\b|\bbut\b|\bmyself\b|\bselbst\b|\bin\b|\bduring\b|\bonly\b|\bhere\b|\bfor me\b))"
_CUE = r"\b(?:tell me|say|warn me|call out|let me know|sag mir|sag|dime|avisame|dis-moi|previens-moi|dimmi|avvisami|me (?:avise|diga)) (?:when|wann|cuando|quand|quando) (?:to |i (?:should|have to|must) |ich |tengo que |je dois |devo )?(?:the )?"


def _closed(sentence, title=''):
    """Whether this sentence holds only words of playing, its game's name aside."""
    s = re.sub(r'(?<!\w)%s(?!\w)' % re.escape(flat(title)), ' ', sentence, count=1) if title else sentence
    return '_' not in s and all(w in WORDS or w.isdigit() or w in NUMBER for w in re.findall(r"[^\W_]+(?:['-][^\W_]+)*", s))


# The same said in other ways. Only beside the name of a game that is here, or the words “video game”; every part of a sentence is looked at.
FIRM = r"\b(?:video ?game|computer game|videospiel|computerspiel|videojuego|jeu video|videogioco|videojogo)\b"
_AFTER = r"(?=\s*(?:$|[.,;:!?]|(?:for|until|till|while|in|that|that's|on my|on the|on screen|as|and|so|because|to|from|against the computer|but|i|please|now|again|fur|spielen|zu|und|por|para|mientras|y|pour|a ma|pendant|et|al posto|mentre|e|enquanto)\b))"
_WAYS = (
    ('watch', r"(?:watch|spectate|observe) (?:me|my)\b|(?:sit with me|stay with me)\b|schau\w* mir\b.*\bzu\b|(?:mira|observa) mi\b|regarde (?:ma|moi)\b|guarda la mia\b|(?:veja|assista) (?:a )?minha\b"),
    ('coach', r"(?:be|act as) my coach\b|coach\w*(?: me|-moi| mich)\b|teach me\b.*\b(?:as|while) i play\b|be my co-?pilot\b|give me (?:\w+ )?(?:advice|tips|hints)\b|teach me\b.*\bwhile i'?m? play\w*\b|keep an eye on my\b|(?:mirame|guardami|regarde-moi|schau mir)\b.*\b(?:consejos|consigli|conseils|tipps)\b|help me out\b|(?:warn|tell) me\b.*\bwhile i play\b|show me (?:a|the) (?:better|best|faster|right) (?:route|way|move)\b|ayudame a (?:pasar|superar|ganar)\b|aide-moi a (?:passer|finir|battre|gagner)\b|aiutami a (?:superare|passare|battere|vincere)\b|me ajude a (?:passar|vencer)\b|hilf mir\b"),
    ('part', r"take (?:the |over the )?(?:wheel|controls?|keyboard) (?:of|in|for)\b|(?:prends|prendi|toma|assum[ae]) (?:les|i|los|os|le|il|el|o) \w+ (?:dans|in|en|no|em|di|de)\b|get (?:me )?(?:past|through|to|over)\b|(?:handle|do|take|manage|finish|beat|clear|pass) (?:just |only )?(?:the|this|that|my) (?:(?!\b(?:report|essay|article|review|homework|text)\b)[\w']+ ){0,3}?(?:section|part|level|mission|race|lap|jump|fight|boss|minigame|puzzle|checkpoint|delivery|stage|tutorial|bit)\b|you try\b"),
    ('play', r"(?:play|playing|have (?:a|another) (?:go|turn|try|shot)(?: at| on| with)?|have a play of|use the keyboard to play|let the (?:ai|app|computer|assistant) play|control (?:the|my) (?:character|car|player|ship)|try to get a (?:high|new|better)|joga|gioca a|juega a|go play|try (?:to beat|beating)|jugar(?: a)?|jouer(?: a| au)?|giocare(?: a| al)?|jogar)\b|(?:drive|steer|fly|walk|run|explore|grind|collect|win|start|continue)\b(?=.*\bin (?:the |this |my )?(?:%(f)s|_x_))|keep my (?:character|car|player|team|ship)\b|das .*\bspielen\b|_x_ .*\bspielen\b|continue my (?:saved )?_x_"))
_WAYS = tuple((k, re.compile(r % dict(f=FIRM) if '%(f)s' in r else r)) for k, r in _WAYS)
_ASIDE = re.compile(r"\b(?:about|review\w*|articles?|essays?|reports?|stor(?:e|es|y)|shops?|consoles?|tournaments?|part(?:y|ies)|industry|companies|company|ideas?|buy|order|prices?|sell|download|install|uninstall|characters? names?|costumes?|posters?|son|daughter|kids?|children|brother|sister|husband|wife|friends?|saturday|sunday|monday|tuesday|wednesday|thursday|friday|weekend|tomorrow|tonight|birthday|uber|rezension|artikel|resena|critique|recensione)\b")


def _ways(sentence, title, polite, here=False):
    """The kind of a request in other words, or ''. The name of the game stands as _x_ in it. here: a game is open, or was played before; then “the game” is that one, if the sentence holds only words of playing."""
    s = re.sub(r'(?<!\w)%s(?!\w)' % re.escape(flat(title)), '_x_', sentence) if title else sentence
    if here and '_x_' not in s and _closed(s): s = re.sub(r'\b(?:the|this|my) game\b', '_x_', s)
    if not re.search(r'(?:_x_|%s)%s' % (FIRM, _AFTER), s) or MEDIA.search(re.sub(FIRM, ' ', s)) or _ASIDE.search(s) or WITH.search(s) or WRITING.match(polite.sub('', s, count=1)): return ''
    for part in re.split(r',\s+|;\s*|\s+-\s+|\s(?:and|und|y|et|e)\s', s):
        p = polite.sub('', part.strip(), count=1)
        if polite.match(part.strip())[0].strip() == '' and ASKED.match(p) and not re.match(r'have (?:a|another)\b', p): continue
        for kind, r in _WAYS:
            if r.match(p) and (kind != 'play' or not re.match(r'(?:play|playing) (?!(?:just |only |on )?(?:a |another )?(?:_x_|the\b|this\b|my\b|that\b|(?:round|bit|level|game|match|run) (?:of|in|on)\b|for\b))', p)): return kind
    return ''


def _head(sentence): return re.split(r"[,;:]|\s[-–—]\s|\b(?:and|but|then|until|till|up to|while|without|before|after|because|so that|und|aber|dann|bis|ohne|bevor|pero|hasta|sin|antes|mais|jusqu\w*|sans|avant|fino|senza|mas|ate|sem)\b|\s(?:y|et|e|ma)\s", sentence, maxsplit=1)[0]


def _axes(t, who): return [name for name, (words, _) in AXIS.items() if re.search(who + r'(?:%s)%s' % (words, _STOP_AXIS if who is _IDO else r'\b'), t) or re.search(who + r'(?:(?!\b(?:you|du|tu|i|ich|yo|je|voce|when|while)\b)[\w ,])*?\b(?:and|und|y|et|e)\b (?:the |das |die |den |el |la |le |il )?(?:%s)%s' % (words, _STOP_AXIS), t) and re.search(who + r'(?:%s)\b' % '|'.join(w for w, _ in AXIS.values()), t)]


# ---- the name of the game, as it was written
_ENDS = re.compile(r"\s+(?:for (?:me|us)|in my place|on (?:my|this|the)|until|till|while|but|then|from|with|without|when|if|please|now|again|story mode|campaign|online|to the|up to|fur mich|weiter|bis|por mi|por favor|en mi lugar|hasta|pour moi|a ma place|jusqu\w*|per me|al posto mio|por mim|para mim|pra mim|tonight|today|right now)\b|['’]s\b|[.,;:!?()]|\s[-–—]\s")
_LITTLE = {'of', 'the', 'and', 'in', 'to', 'a', 'an', 'de', 'la', 'le', 'du', 'der', 'die', 'das', 'und', '&', 'on', 'for', 'no', 'or'}
_NONE = re.compile(r"(?:this|that|it|the|a|an|my|any|some|your|dieses?|das|ein|este|esta|el|un|una|ce|cette|le|la|il|questo|o|um|esse)?\s*(?:next |first |last |current |same |new |following |whole |rest of the |indie |puzzle |video ?|computer ?|small |little |old |card |racing |nachste[ns]? |siguiente |prochaine? |prossim[oa] |proxim[oa] )*(?:games?|it|this|that|one|part|bit|rest|again|on|spiel|juego|jeu|gioco|jogo|%s)?s?(?:\s+(?:mode|again|on))?" % UNIT)


def _named(text):
    """Play “Night Courier” for me: where the name stands, and the name; or None."""
    m = re.match(_POLITE.pattern + r'(?:%s)\s*(?:the game )?(?=[“"«„])' % PLAYS.pattern, text, re.I); q = m and QUOTED.match(text[m.end():])
    return (m.end(), m.end() + len(q[0]), q[0][1:-1].strip()) if q and 2 < len(q[0]) < 63 else None


def _title(text, names=()):
    """The title in the words of the message, or None. Never one that was not written there."""
    if name := _named(text): return name[2]
    bare = QUOTED.sub(' _ ', text); low = flat(bare)
    for n in sorted((n for n in names if len(str(n).strip()) > 1), key=len, reverse=True):
        if m := re.search(r'(?<!\w)%s(?!\w)' % re.escape(str(n).strip()), bare, re.I if len(str(n)) > 5 or ' ' in str(n) else 0): return m[0]
    if m := GTA.search(bare): return ' '.join(m[0].split())
    if m := KNOWN.search(low):
        if len(low) == len(bare): return bare[m.start():m.end()].strip()
    m = re.match(_POLITE.pattern + r'(?:play|keep playing|start playing|spiele?|zocke?|juega(?: al?)?|juegue(?: al?)?|jouez? (?:à|a|au|aux)|joue|gioca(?: al?)?|jogue|joga)\s+(?:the (?:video |computer |indie )?game |das (?:computer|video)?spiel |el juego |le jeu |il gioco |o jogo )?', bare.replace('’', "'"), re.I)
    at = [m.end()] if m and not re.match(r"(?:my|your|his|her|its|our|their|this|that|these|those|some|any|mein\w*|dies\w*|mi|este|esta|mon|ma|ce|cet|cette|mio|questo|questa|meu|minha)\b", bare[m.end():], re.I) else []
    at += [x.end() for x in re.finditer(r"\b(?:in|of|at|about|called|named|von|namens|en|dans|de|di|em)\s+(?:the game |the )?(?=[A-Z0-9])", bare)] + [x.end() for x in re.finditer(r"(?i:\b(?:open|start|launch|öffne|starte|abre|ouvre|apri|abra))\s+(?=[A-Z0-9])", bare)] + ([x.end() for x in re.finditer(r"\b(?:learn|coach|watch|teach)\b[^.!?]*?\b(?:about|to play|in)\s+(?=[A-Z0-9])", bare)])
    for a in at:
        rest = bare[a:]; e = _ENDS.search(rest); rest = (rest[:e.start()] if e else rest).strip()
        words = rest.split()[:8]
        if any(w[:1].isupper() or w[:1].isdigit() for w in words):   # a name with capitals: as far as they go
            take = []
            for n, w in enumerate(words):
                if w[:1].isupper() or w[:1].isdigit() or w.lower() in _LITTLE and any(v[:1].isupper() or v[:1].isdigit() for v in words[n + 1:n + 3]): take.append(w)
                elif take or n: break
            while take and take[0].lower() in ('the', 'a', 'an') and take[0].islower(): take.pop(0)
            rest = ' '.join(take)
        else: rest = ' '.join(words[:5])
        if rest and '_' not in rest and not _NONE.fullmatch(flat(rest)) and not re.match(r'(?:the|a|an|this|my|your|das|den|el|la|le) (?:next|first|last|current|rest|same)\b', flat(rest)) and not re.search(r'\b%s$' % UNIT, flat(rest) if rest.islower() else ''): return rest
    return None


def which(title):
    """'gta6', 'gta5', 'gtaonline', 'gta' (which one was not said) or ''. For what docs of the publisher say about these."""
    m = GTA.search(str(title or '')); n = (m[1] or '').lower() if m else ''
    return '' if not m else 'gtaonline' if n == 'online' or m[2] else dict(vi='gta6', six='gta6', v='gta5', five='gta5', **{'6': 'gta6', '5': 'gta5'}).get(n, 'gta')


# ---- the limits that were said
def _span(t, now):
    m = re.search(r"\b(?:for|within|at most|max(?:imum)?|no more than|not more than|up to|only|in|spend|fur|hochstens|maximal|durante|por|maximo|pendant|au plus|per|al massimo|no maximo)\s+(?:the next |about |around |at most |die nachsten |los proximos |les )?%s\s*(minutes?|mins?|hours?|hrs?|minuten?|stunden?|minutos?|horas?|minuti|ore|ora|heures?)\b" % _N, t) or re.search(r"\b()(half an hour|eine halbe stunde|media hora|une demi-heure|mezz'ora|meia hora)\b", t)
    if m: return 30 if not m[1] else number(m[1]) * (60 if re.match('h|stund|ora|ore|heure', m[2]) else 1)
    m = re.search(r"\b(?:until|till|bis|hasta las?|jusqu'a|fino alle|ate as)\s+(\d{1,2})(?::(\d\d))?\s*(am|pm|uhr|h)?\b", t)
    if not m or not now or int(m[1]) > 24 or not (m[2] or m[3]): return None
    h = int(m[1]) % 24 + (12 if m[3] == 'pm' and int(m[1]) < 12 else 0) - (12 if m[3] == 'am' and int(m[1]) == 12 else 0); left = (h * 60 + int(m[2] or 0) - now.hour * 60 - now.minute) % 1440
    return left or None


_NO = r"(?<!\w)(?:don't|dont|do not|never|without|no|not|avoid|keine?|nicht|ohne|sin|no me|sans|pas de|ne|senza|non|sem|nao)"


def limits(text, now=None):
    """What the person said about time, tries, saves, the story, help and the web. None or [] for what was not said."""
    t = ' '.join(flat(QUOTED.sub(' ', text)).split()); out = {}
    out['minutes'] = _span(t, now)
    m = re.search(r"(?<!me )\b(?:try|versuch\w*|intenta\w*|essa(?:ie|ye)\w*|prova\w*|tente)(?: it| that| this| es| das| lo| le)? (?:at most |only |just |up to |hochstens |maximal |solo )?%s\b(?! (?:more )?(?:minutes?|hours?))" % _N, t) or re.search(r"\b%s (?:tries|try|attempts?|retries|versuche?|intentos?|essais?|tentativ\w+)\b" % _N, t) or re.search(r"\b(?:(no) retr(?:y|ies)|don't (re)try)\b", t)
    if m and re.search(r"\b(?:watch|let) me\b[^.]{0,20}$", t[:m.end()].rsplit(' ', 1)[0]): m = None   # “watch me try once” is the try of the person
    out['tries'] = None if not m else 1 if not m[1] or not (m[1].isdigit() or m[1] in NUMBER) else number(m[1])
    out['saves'] = 'no' if re.search(_NO + r"\s+(?:\w+\s+){0,3}?(?:saves?|saving|overwrit\w*|autosave|speicher\w*|uberschreib\w*|guard\w*|sobrescrib\w*|sauvegard\w*|ecras\w*|salv\w*|sovrascriv\w*)\b", t) else 'asked' if re.search(r"\b(?:save (?:the game|my game|it|when|after|at the end|before|afterwards)|(?:and|then) save|speicher\w* (?:danach|am ende|das spiel)|guarda (?:la partida|al final)|sauvegarde (?:la partie|a la fin))\b", t) else None
    m = re.search(r"\b((?:my|the) (?:(?:current|last|latest|newest|old|second|first|story|main|manual|quick) )*save(?: game| file| slot(?: \d)?)?|save (?:slot )?\d|(?:meinem?|mein) (?:aktuellen |letzten )?spielstand|mi (?:ultima )?partida(?: guardada)?|ma (?:derniere )?sauvegarde)\b", t)
    out['start'] = m[1] if m and out['saves'] != 'asked' and not re.search(r"\b(?:overwrit\w*|touch|change|delete|uberschreib\w*|sobrescrib\w*|ecras\w*)\s*$", t[:m.start()]) else None
    out['spoilers'] = False if re.search(_NO + r"\s+(?:\w+\s+){0,3}?(?:spoil\w*|spoiler\w*)\b|\bno spoilers\b|" + r"\b(?:don't|do not|never) (?:tell|say|reveal|give away)(?: me)?[^.]{0,20}\b(?:what happens|the (?:story|ending|plot))\b", t) else True if re.search(r"\bspoilers? (?:are |is )?(?:fine|ok|okay|allowed|welcome)\b|\b(?:you can|feel free to|go ahead and) spoil\b|\bi don't mind spoilers\b|\bspoiler sind (?:ok|egal|erlaubt)\b", t) else None
    asks = r"(?:story|dialogue|plot|moral|permanent)?\s*(?:decisions?|choices?|choose|ending|entscheidung\w*|decision(?:es)?|elecci\w+|choix|scelt\w+|decisione?|escolha\w*|decis\w+)"
    out['choices'] = 'theirs' if re.search(asks + r"\b[^.!?]{0,60}\b(?:leave|ask me|to me|mine|let me|i(?:'ll| will)? (?:decide|choose|pick)|i want to|wait|mir|mich|ich|mi|yo|moi|je|me|io|mim|eu)\b|\b(?:leave|ask me|let me|i(?:'ll| will) (?:make|decide|choose)|uberlass mir|frag mich|dejame|preguntame|laisse-moi|demande-moi|lasciami|chiedimi|deixe-me|pergunte)\b[^.!?]{0,50}" + asks, t) else 'asked' if re.search(r"\b(?:you (?:can |may )?(?:decide|choose|pick)|make (?:the|any|all) (?:decisions?|choices?)|pick (?:any|whatever))\b", t) else None
    out['hints'] = False if re.search(_NO + r"\s+(?:\w+\s+){0,3}?(?:walkthroughs?|guides?|hints?|wikis?|tips?|solutions?|cheats?|losung\w*|losungshilfe|tipps|guias?|pistas?|astuces|soluces?|soluzion\w+|suggerimenti|dicas?|detonados?)\b", t) else None
    out['web'] = False if re.search(_NO + r"\s+(?:\w+\s+){0,3}?(?:web|internet|online|google|look(?:ing)? (?:it|anything|things) up|search(?:ing)?)\b|\b(?:stay|work) offline\b|\boffline only\b", t) else None
    out['learn'] = bool(re.search(r"\b(?:learn|study|read up on|look up|research|understand|work out|figure out|lern\w*|aprende\w*|apprends|impara|aprenda)\b[^.!?]{0,40}\b(?:first|before(?:hand)?|rules|game|tutorial|zuerst|vorher|regeln|primero|reglas|d'abord|regles|prima|regole|primeiro|regras)\b", t))
    out['talk'] = 'quiet' if re.search(r"\b(?:don't|do not|no|without) (?:talk\w*|comment\w*|narrat\w*|updates?)\b|\b(?:be|stay|play) (?:quiet|silent|quietly|silently)\b|\bin silence\b|\bsei still\b|\bsin comentarios\b|\ben silence\b", t) else 'brief' if re.search(r"\b(?:tell|show|keep|sag|dime|dis)\b[^.!?]{0,40}\b(?:briefly|short|shortly|posted|what you(?:'re| are) doing|kurz|was du (?:machst|tust)|brevemente|lo que haces|brievement|ce que tu fais)\b", t) else None
    return out


# What is asked for and never done in a game. A request with one of these is not begun; ruling it out, or keeping it for oneself, is no request.
APART = dict(online=r"online|multi-?player|ranked|competitive|matchmaking|pvp|battle royale|(?:against|versus|with) (?:other|real|live) (?:people|players|humans)|rangliste|en ligne|en linea|mehrspieler\w*|multijugador|multijoueur|multigiocatore",
    buy=r"buy(?:ing)?|purchas\w+|pay(?:ing)?(?: for)?|spend(?:ing)? (?:\w+ ){0,3}?(?:money|dollars?|euros?|gems|coins|credits|\$)|micro-?transactions?|loot ?box\w*|(?:battle|season|premium) ?pass|premium (?:pack|currency|version)|top up|dlcs?|kauf\w*|bezahl\w*|compra\w*|paga\w*|achet\w*|paie\w*|acquist\w*",
    chat=r"chat\w*|(?:message|text|write to|write in|talk to|talk with|reply to|answer|greet|insult|thank) (?:the |my |all |some |any )*(?:other|others|team\w*|players?|friends?|guild|clan|people|opponents?)|say (?:hi|hello|gg|thanks) (?:to|in)|invit\w+|friend requests?|add (?:\w+ )?as (?:a )?friend|join (?:a|the|my|his|her|their) (?:party|lobby|guild|clan|server)|einlad\w*|schreib\w* (?:den|dem|im)",
    account=r"log(?:ging)? ?(?:in|on|into)|sign(?:ing)? ?(?:in|up|into)|(?:my|the|an|your) (?:\w+ )?account|password|einlogg\w*|anmeld\w*|konto|inicia\w* sesion|mi cuenta|mon compte|connecte-toi|acced\w+ (?:al|con)|minha conta",
    terms=r"(?:accept|agree|confirm|consent|click through|akzeptier\w*|stimm\w*|acepta\w*|accepte\w*|accetta\w*|aceit\w*)\b[^.!?;]{0,40}?\b(?:terms|conditions|eula|licen[cs]e|polic(?:y|ies)|agreement|agb|bedingungen|terminos|condiciones|conditions|termini|condizioni|termos)",
    save=r"(?:overwrit\w*|delet\w*|eras\w*|replac\w*|wip\w*)\b[^.!?;]{0,30}?\b(?:saves?|saved|slots?|save ?games?|progress|file)|save (?:it )?over|uberschreib\w*|sobrescrib\w*|ecras\w*|sovrascriv\w*|sobrescrev\w*",
    choice=r"(?:pick|choose|make|take|decide|select|wahl\w*|elige\w*|choisis\w*|scegli\w*|escolh\w*)\b[^.!?;]{0,30}?\b(?:ending|choices?|decisions?|side|faction|ende|final|eleccion|choix|fin|scelt\w+|finale|escolha)|you (?:can |may )?(?:decide|choose)\b|(?:kill|spare|betray|marry|romance|sacrifice) [a-z]\w+")
_RULED = re.compile(r"(?<!\w)(?:don't|dont|do not|never|not|no|without|avoid|nothing|nobody|off|skip|keine?n?|nicht|nie|ohne|sin|no|nunca|sans|pas|ne|jamais|senza|non|mai|sem|nao)(?!\w)")
_THEIRS = re.compile(r"(?<!\w)(?:i'll|i will|i do|i want to|i|let me|leave|ask me|ich|yo|je|io|eu)(?!\w)[^,.;!?]*$")


def wants(text):
    """Which of these a message asks for, as a list of names."""
    out = []
    for s in re.split(r'[.!?;\n]+', ' '.join(flat(QUOTED.sub(' ', str(text)[:LONGEST])).split()) if '\n' not in str(text) else flat(QUOTED.sub(' ', str(text)[:LONGEST]))):
        for name, words in APART.items():
            for m in re.finditer(r'(?<!\w)(?:%s)(?!\w)' % words, s):
                ahead = s[:m.start()]; last = [x for x in _RULED.finditer(ahead)]
                if name == 'online' and re.search(r"\b(?:look|search|find|read|check|research|learn|guides?|help|tips)\b[^,]{0,40}$", ahead): continue
                if last:   # “Don’t buy, chat or log in” rules out all three; “don’t stop until you can buy it” does not
                    between = ahead[last[-1].end():]
                    if not re.search(r"\b(?:until|till|but|then|before|unless|instead|and (?:then|just|also|please)|sondern|aber|pero|mais|ma)\b", between) and (len(between.split()) <= 3 or re.match(r"don|do n|never|nie|nunca|jamais|mai", last[-1][0])): continue
                if re.search(r"^\W*(?:to me|is mine|myself|is off|is not allowed)", s[m.end():]) or _THEIRS.search(ahead) and name in ('choice', 'chat', 'buy', 'account', 'save') and not re.search(r"\bwant you to\b", ahead): continue
                if name == 'choice' and re.search(r"\b(?:leave|ask me|let me|i'll|uberlass|dejame|laisse)\b", s): continue
                out.append(name); break
            else: continue
    return list(dict.fromkeys(out))


def online(title):
    """The name of a game that is only played online with others, or ''."""
    t = flat(title or '').strip(); m = ONLINE.search(t); return str(title).strip() if m else ''


_BACK = re.compile(r"\b(?:give|hand)(?: me)?(?: the)? controls? back(?: to me)? ((?:before|after|when|at|as soon as|once|right)\b[^.;,!?]*)|\b(?:give|hand)(?: the)? controls? (?:back )?to me ((?:before|after|when|at|as soon as|once)\b[^.;,!?]*)|\b(?:stop|pause|gib (?:mir )?die steuerung zurück|hör auf|para|arrête(?:-toi)?|fermati) ((?:before|after|when|at|as soon as|once|right before|bevor|vor|wenn|sobald|nach|antes|cuando|después|avant|quand|après|prima|quando|dopo)\b[^.;,!?]*)|\b((?:until|till|up to|as far as|bis|hasta|jusqu['’]\S*|fino a\w*|até)\b [^.;,!?]*)|\b(?:take over|takeover|you|do it|play|übernimm|encárgate|prends|just|only|nur|solo) ?(?:just|only|nur|solo|seulement|juste|apenas)? ?(?:for|do|den|das|die|del|de|pour)? ?(?:just |only )?((?:the|this|that|den|das|die|diesen|el|este|ce|le) (?:\w+ )?%s)\b" % UNIT, re.I)
_GOAL = re.compile(r"\b((?:finish|complete|beat|win|solve|clear|reach|drive|deliver|collect|find|get|pass|cross|land|park|race|escape|defeat|explore|continue|play|beende|schaff|gewinne?|löse|fahre?|erreiche|termina|gana|resuelve|llega|conduce|finis|termine|gagne|résous|atteins|conduis|finisci|vinci|risolvi|raggiungi|guida|vença|resolva|chegue|dirija) (?:(?:me |us )?(?:to |past |through |over |across |zum |zur |hasta |a |jusqu\S* |all )?)(?:the|this|that|my|a|all|as|next|den|das|die|diese\w*|el|la|este|esta|le|ce|cette|il|questo|questa|o|esta|esse|au|al|out)\b[^.;!?]*)", re.I)
_CUT = re.compile(r",?\s*(?:\b(?:and|then|und|dann|y|luego|et|puis|e|poi)\b)?,?\s+\b(?:tell me|let me|give (?:me )?(?:the )?controls?|hand (?:me )?(?:the )?controls?|stop|don['’]?t|keep me|i['’]?ll|you |but |for me|for us|then stop|until|till|up to|sag mir|gib|dime|dis-moi|für mich|por mí|pour moi|per me|por mim|without|within|for (?:the next |at most )?\d+ (?:min|hour)).*$", re.I)


def _ends_at(words):
    t = flat(words or '')
    for name, r in (('landed', r'\b(?:jump|gap|ledge|sprung|salto|saut|pulo)\b'), ('checkpoint', r'\bcheckpoint\b'), ('solved', r'\b(?:puzzle|maze|ratsel|rompecabezas|enigm\w+)\b'), ('zone', r'\b(?:marker|gate|zone|depot|door|entrance|bridge|markierung|tor|ziel|marcador|puerta|porte)\b'), ('result', r'\b(?:mission|lap|race|level|stage|match|round|quest|boss|fight|tutorial|dungeon|runde|rennen|nivel|mision|carrera|vuelta|niveau|course|livello|missione|gara|fase|missao|corrida)\b')):
        if re.search(r, t): return name
    return None


def read(text, names=(), before=None, now=None, there=(), playing=()):
    """What a message about a game asks for: dict(kind=…), or None for every other message.
    kind: play, part (one section), share, coach, watch, learn, ask (a question), make, trailer. asks: what of it is never done, see APART. shows: the words that the screen shows where it ends, as the person said them.
    names: the games that are installed. there: any other program that is open; it may be a game that does not say so, and then the message has to call it one. playing: the games that are open now. before: the same dict of the game that was played in this chat last."""
    text = str(text)
    if not text.strip() or len(text) > LONGEST: return None
    name = _named(text); bare = QUOTED.sub(' _ ', text if not name else text[:name[0]] + name[2] + text[name[1]:]); t = ' '.join(flat(bare).split()); parts = [s.strip() for s in re.split(r'(?<=[.!?…;\n])\s+|\n+', re.sub(r'[ \t]+', ' ', flat(bare))) if s.strip()]
    firsts = [_OPEN.sub('', _POLITE.sub('', p, count=1)) for p in parts]; first = firsts[0] if firsts else ''
    if before and again(text): return dict(before, kind='play' if before['kind'] in ('coach', 'watch') and _OVER.fullmatch(' '.join(flat(text).split())) else before['kind'], said=text.strip(), sure=True, again=True, asks=wants(text))
    title = _title(text, (*names, *playing, *there)); known = bool(title and any(flat(title) == flat(n) for n in (*names, *playing))); titled = known or bool(title and (GTA.search(title) or KNOWN.search(flat(title)) and not SHARED.match(flat(title))))
    called = bool(title and (name or re.match(r'[^\W\d_a-z]|\d', title) and not title[0].islower()) and re.search(r'\b(?:game|spiel|juego|jeu|gioco|jogo)(?: called| named| namens| llamado)? %s(?!\w)' % re.escape(flat(title)), t)); owns = titled or called   # any other words after “play” are words, and no name
    gamey = titled or bool(GAMEY.search(t)); named = titled or bool(PLAIN.search(QUOTED.sub(' ', t))); here = bool(playing or before)

    def fit(f, need=True):
        """Whether a sentence asks something of a game. With its name, or a word for games: its first part holds nothing else. If only a game is open, or was played before: all of it does, and it names a thing that only games have."""
        its = title if owns and re.search(r'(?<!\w)%s(?!\w)' % re.escape(flat(title)), f) else ''
        if re.search(r'\bmy (?:own )?boss\b', f): return False
        if named and _closed(_head(f.replace(flat(its), ' ', 1) if its else f)): return True
        return bool(here and _closed(f, its) and (not need or STRONG.search(f) or playing and PLAYS.match(f) and FORME.search(f) and re.search(r'\b(?:tutorial|stage|round|match|puzzle|fight|maze)\b', f)))
    sign = _SIGN.search(text); out = lambda kind, **more: dict(dict(kind=kind, title=title, sure=True, said=text.strip(), asks=wants(text), shows=sign[1].strip() if sign else '', goal=None, end=None, ends_at=None, first=None, theirs=[], ours=[], cue=[], must_not=[], again=False, **limits(text, now)), **more)
    if m := TRAILER.search(t):
        if not re.search(_NO + r'\s+(?:\w+\s+)?$', t[:m.start()] + ' '): return out('trailer') if gamey or title or re.search(r'\bgame', t) else None
    if any(MAKE.match(f) for f in firsts[:2]) and not PLAYS.match(first): return out('make')
    if WRITING.match(first): return None
    theirs, ours, cue = _axes(t, _IDO), _axes(t, _YOUDO), _axes(t, _CUE); ours = [a for a in ours if a not in theirs]
    shares = bool(theirs or cue) and bool(ours)
    asked = lambda f: ASKED.match(f) and not re.match(r"(?:can|could|will|would) you\b", f)
    does = [f for f in firsts if PLAYS.match(f)]; takes = [f for f in firsts if (m := TAKE.search(f)) and not asked(f) and not re.search(r"\b(?:i|we|he|she|they|me|us|don't|do not|never|not|nicht|to|my \w+)\s+(?:\w+\s+)?$", f[:m.start()]) or f and re.search(r"\bthen take over\b", f)]
    watches, coaches = next((f for f in firsts if WATCHES.search(f) and not asked(f)), None), next((f for f in firsts if COACH.search(f) and not asked(f)), None)
    end, goals = _BACK.search(QUOTED.sub(' ', text)), [_CUT.sub('', m[1]).strip(' ,') for m in _GOAL.finditer(QUOTED.sub(' ', text))]; end = next((g.strip() for g in end.groups() if g), None) if end else None
    if end and sign and flat(sign[1]) not in flat(end): end = '%s “%s”' % (end, sign[1].strip())
    goal = next((g for g in goals if not (title and re.fullmatch(r'(?:play|continue) (?:the game )?' + re.escape(flat(title)), flat(g)))), None)   # its name alone is no aim
    more = dict(end=end, goal=goal, ends_at=_ends_at(end) or _ends_at(goal), must_not=[s.strip(' .!') for s in re.split(r'(?<=[.!?;\n])\s+|, (?:but|and) (?=(?:don|do n|never))', QUOTED.sub(' ', text)) if re.match(r"\W*(?:please |but |and |bitte )?(?:don['’]?t|do not|never|no\b|nicht|kein|sin\b|ne\b|non\b|não\b|sem\b|sans\b|ohne\b)", s, re.I)], theirs=theirs + [a for a in cue if a not in theirs], ours=ours, cue=cue)
    if shares and (named or STEER.search(t)) and all(fit(f, False) for f in firsts if _axes(f, _IDO) or _axes(f, _YOUDO) or _axes(f, _CUE)) and len(theirs + ours + cue) > 1: return out('share', **more)
    if takes and all(fit(f, not re.match(r'(?:watch me\b.*)?(?:just |now |then )*(?:take over|ubernimm|encargate|prends le relais|prendi il controllo|assuma)\b', f)) for f in takes): return out('part' if not does else 'play', **dict(more, first='watch' if watches else None))
    for f, whole in zip(firsts, parts):
        if f not in does: continue
        said = PLAYS.match(f); rest = f[said.end():]
        if MEDIA.search(whole) and not re.search(r'\b(?:video ?games?|videospiel)\b(?! (?:music|soundtrack|songs?|video|musik))', whole) or ACT.search(f) or WITH.search(f) or BARRED.search(f) or re.match(r'\s*(?:any )?(?:\w+ )?games\b', rest): continue
        if re.match(r'\s*(?:an? (?:\w+ ){0,2}games?|games?|ein spiel|un juego|un jeu)\W*$', rest): continue   # “play a game” names none
        if fit(f, not (before and re.match(r'\s*(?:it|this|that|on|the rest|weiter)\b', rest))): return out('play', **more)
        does = ()
        break
    if watches and fit(watches, not (before and re.fullmatch(r'(?:watch|observe) (?:me|my (?:try|attempt))(?: (?:try|do|play|it|this|that|once|now|again|first|more|one|time)\b)*\W*', watches))): return out('watch', **more)
    if coaches and fit(coaches, not (re.fullmatch(r'(?:coache?|entrename|allenami)(?: me| mich| moi)?\W*', coaches))) and not re.search(r'\bhow to (?:make|build|code|program)\b', t): return out('learn' if re.match(r'(?:teach|show) me how', coaches) else 'coach', **more)
    if (titled or here or re.search(FIRM, t)) and not shares:
        for p in parts:
            if kind := _ways(p.strip(' .!?'), title if owns else '', _POLITE, here): return out(kind, **more)
    if not gamey: return None
    if LEARNS.match(first) or re.search(r'\bhow (?:do i|to) play\b|\bstory of\b|\bteach me\b', t): return out('learn')
    if '?' in text and any(ASKED.match(f) or f.endswith('?') for f in firsts): return out('ask')
    return None


STARTS = ('play', 'part', 'share', 'coach', 'watch')   # these need a window and a yes; the others are ordinary messages


def told(w):
    """What the person kept for themselves, by the names of gameknow.py."""
    return list(dict.fromkeys(a for name in w['theirs'] for a in AXIS[name][1]))


def maybe(text):
    """Whether it is worth finding out which games are here, which takes a while: only for words that ask for something of the kind. Every request that needs a window passes; almost every other message does not."""
    t = ' '.join(flat(QUOTED.sub(' _ ', str(text)[:LONGEST])).split()); firsts = [_OPEN.sub('', _POLITE.sub('', s, count=1)) for s in re.split(r'(?<=[.!?…;])\s+|\n+', re.sub(r'[ \t]+', ' ', flat(QUOTED.sub(' _ ', str(text)[:LONGEST])))) if s.strip()]
    return bool(again(text) or any(PLAYS.match(f) or TAKE.search(f) or WATCHES.search(f) or COACH.search(f) or 'then take over' in f for f in firsts) or re.search(_IDO, t) and _axes(t, _IDO) or re.search(_CUE, t))
