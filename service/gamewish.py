"""What a message about a game asks for, by its words and without a model: play for me, coach me, watch me, take this part, share the controls, learn about it, make a game, play the trailer, or a question.
Shared by all systems; nothing here belongs to macOS, nothing here opens, looks or presses.

- read(text, names) says what was asked, with the limits that the person said. What was not said is None or empty: it is never filled in here. names: the games that are there, so that “Play Chess” is told from “Play Despacito”.
- A boss, a race, a gate, a fight and a level are also things of ordinary life. So a request counts only if something says that it is about a game (its name, a word for games, a game that is open, or the game that this chat was about) and if the asking sentence holds
  no word that does not belong to playing. Every other message is an ordinary one.
- instant(text) and heard(text, half) say whether the person wants the controls back now. They are asked before any model and before the line of waiting messages. A word that was only half heard can give the controls back; nothing that
  was half heard can start anything.
- Words in quotation marks ask for nothing. In doubt between going on and letting go, it is letting go; in doubt between playing and an ordinary message, it is an ordinary message."""
import functools, re, unicodedata

_rx = functools.lru_cache(None)(re.compile)   # kept for good: Python forgets its own after 512 others, and a stop must not wait until a pattern is made again
LONGEST = 2000   # characters. A longer text is something pasted, no request to play
QUOTED = re.compile(r'“[^”]*”|"[^"\n]*"|«[^»]*»|„[^“”]*[“”]|‘(?:[^’\n]|’(?=\w)){3,}’(?!\w)|(?<!\w)\'(?:[^\'\n]|\'(?=\w)){3,}\'(?!\w)|```.*?```|`[^`\n]*`', re.S)
NUMBER = dict(a=1, an=1, one=1, once=1, two=2, twice=2, three=3, four=4, five=5, six=6, seven=7, eight=8, nine=9, ten=10, fifteen=15, twenty=20, thirty=30, ein=1, eine=1, einen=1, zwei=2, drei=3, vier=4, funf=5, zehn=10, einmal=1, zweimal=2, dreimal=3, un=1, una=1, une=1, uno=1, dos=2, tres=3, cinco=5, diez=10, deux=2, trois=3, cinq=5, dix=10, due=2, tre=3, cinque=5, dieci=10, um=1, uma=1, dois=2, dez=10)
_N = r'(\d{1,3}|%s)' % '|'.join(sorted(NUMBER, key=len, reverse=True))


def flat(text):
    """Small letters without accents, plain apostrophes. The same length is not kept."""
    t = unicodedata.normalize('NFKD', str(text).replace('’', "'").replace('ʼ', "'").replace('ß', 'ss')).casefold()
    return ''.join(c for c in t if not unicodedata.combining(c))


def number(word): return int(word) if word.isdigit() else NUMBER[word]
def _bare(words): return ''.join(c for c in unicodedata.normalize('NFKD', words) if not unicodedata.combining(c))   # as flat() writes them, but a pattern stays a pattern
def _any(*words): return '(?:%s)' % '|'.join(map(_bare, words))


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


def _sentences(text): return [s for s in _rx(r'[.!?…;:\n。！？，]+|\s[-–—]+\s|,(?=\s)').split(text) if s.strip()]


def instant(text):
    """'mine', 'stop' or 'wait' if a whole message wants the controls back now, else ''. “Stop at the gate”, “Don’t stop” and “Let me know” do not."""
    t = ' '.join(flat(QUOTED.sub(' _ ', str(text)[:LONGEST])).split())
    if _rx(r'\bwait for me\b').search(t) and not _rx(_NOT + r' wait').search(t): return 'wait'
    if _rx(_LEAD + r'(?:why|when|how|what|where|did|do|does|should|warum|wann|wie|por que|pourquoi|perche)\b[^.!?]*\?\s*$').match(t): return ''
    whole = _rx(r'[.!?…;\n。！？]+').split(t)
    for full in whole:
        for n, s in enumerate(_sentences(full)):
            s = _rx('^(?:%s)' % _LEAD).sub('', s.strip() + ' ').strip(' ,-–—\'"')
            if not s or _KNOW.match(s): continue
            if _rx(_MINE + _TAIL).fullmatch(s): return 'mine'
            m = _rx(r'(?:(%s)|(%s))(?!\w)' % (_STOPS, _WAITS)).match(s) or (_WIDE.match(s) and _rx(r'(?:(%s)|(%s))' % (_STOPS, _WAITS)).match(s))
            if not m: continue
            rest = s[m.end():]; ahead = full[full.find(s) + m.end():] if n == 0 else rest
            if _rx(_TAIL).fullmatch(rest) and not (n == 0 and _LATER.match(ahead.lstrip(' ,'))): return 'stop' if m[1] else 'wait'
            if not rest[:1].isspace() or _LATER.search(rest) or _rx(r'\s+(?:for|on|in|to|sign|signs|light|lights|loss|motion|gap|menu|button|screen|al|el|la|le|los|las|mi|tu|su|que|un|una)\b').match(rest): continue
            return 'stop' if m[1] else 'wait'
    return _short(whole) or ('mine' if yields(t) and len(t.split()) <= 24 else '')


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
    if _rx(r"(?<!\w)s\W?t\W?o\W?p+(?!\w)").search(s): return True
    mine = any(r.search(s) for r in _LETS_TOO[:2]) or _rx(r"i(?:'d| would) (?:like|love|prefer) to\b").match(s); return mine and not _rx(r"\b(?:use|press|with|mit|con|avec|com) (?:the |my |die |el |la |le |o )?%s\b" % _THINGS).search(s) or n <= 6 and not _PRAISE.search(s) and any(r.search(s) for r in _LETS_TOO[2:])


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
        return 'mine' if _rx(r"\b(?:controls?|mine|myself|i|i'll|i'd|ich|je|my)\b").search(s) and not _rx(r'\bstop|\bi said\b|\benough\b').search(s) else 'stop'
    return ''


_NOTHING = re.compile(r"\bstop the (?:music|video|song|timer|alarm|recording)\b|\b(?:give me|get me|get|take|have) an? (?:tip|hint|coffee|look)\b|\bpara (?:mi|ti|el|la|los|las|que|un|una)\b|\bhalte? (?:dich|links|rechts)\b|\b(?:mine|minen) (?:the|for|some)\b|\bi'll (?:tell|say|let you)\b|\b(?:go|carry|move|drive) on\b")


# Somebody says that they do a part themselves: “I’ll handle the gate”, “je fais ce niveau”. That gives the controls back while DENBOX plays, and never asks it to play.
_SELF = re.compile(r"(?:(?:no|ok|okay|hey|thanks|please|actually|maybe|and|then|now|but|so|well|nein|ja|jetzt|dann|bitte|aber|si|ahora|non|oui|maintenant|allora|adesso|agora)\s+)*(?:" + '|'.join((
    r"i(?:'ll| will| can|'d(?: like to| love to| prefer to| rather| better)| would (?:like|love|prefer|rather)(?: to)?| want to| wanna|'m(?: going to| gonna)?| am(?: going to)?|'ve| have| need to| should| shall)?(?: (?:just|only|now|be|quickly|better|rather|really))* (?:get past|get through|sort out|deal with|deal(?:ing)? with|handl(?:e|ing)|do(?:ing)?|tak(?:e|ing)|driv(?:e|ing)|play|finish(?:ing)?|beat(?:ing)?|clear(?:ing)?|pass|manag(?:e|ing)|tr(?:y|ying)|steer(?:ing)?|park(?:ing)?|jump(?:ing)?|fight(?:ing)?|solv(?:e|ing)|complet(?:e|ing)|win|land|deliver(?:ing)?|continue|got(?= (?:the |this |that |my )?(?:\w+ ){0,2}(?:(?:sub)?(?:level|mission|quest|lap|race|round|match|boss|fight|checkpoint|stage|jump|section|puzzle|dungeon|wave|maze|run)s?|parts?|bit|one|rest|gate|guards?|enem(?:y|ies)|delivery|parking|landing|driving|steering|shooting|bridge|corner|bend)\b))\b(?! (?:you|me|a (?:look|break|note|photo|picture|screenshot)|notes?)\b)",
    r"(?:let me|leave me|lass mich|dejame|laisse[ -]moi|lasciami|deixe?[ -]me|deixa eu) (?!know\b|guess\b|tell\b|ask\b|see\b|wissen\b|raten\b|fragen\b|saber\b|preguntar\b|savoir\b|te\b|sapere\b)\w+", r"(?:leave|keep) (?:the |this |that |my )(?:\w+ ){1,3}(?:to|for) me\b", r"(?:the |this |that |next )(?:\w+ ){1,3}(?:is|are) mine\b",
    r"ich (?:ubernehme?|mach'?e?|spiele?|fahre?|schaff'?e?|nehme?|lenke?|steuer'?e?|kummer'?e? mich um|will|mochte|versuch'?e?)(?! (?:dass|dich|dir|sie|dafur|wissen)\b) \w+", r"(?:de[nrm]|das|die|diese[nrsm]?) (?:\w+ ){1,3}(?:mach'?e?|ubernehme?|schaff'?e?|spiele?|fahre?|nehme?) ich\b",
    r"(?:yo )?(?:me (?:encargo|ocupo) de|hago yo|voy a (?:hacer|jugar|pasar|terminar)|quiero (?:hacer|jugar|pasar)) ?\w+", r"yo (?:hago|juego|paso|manejo|conduzco|termino|cojo|tomo) \w+", r"je (?:m'occupe d\w+|m'en (?:occupe|charge)|fais|prends|joue|passe|finis|conduis|gere|vais (?:faire|jouer|passer|finir)|veux (?:faire|jouer|passer))\b", r"(?:ci penso|faccio|gioco|guido|passo|finisco) io\b", r"(?:io )?(?:mi occupo d\w+|voglio (?:fare|giocare))\b", r"eu (?:faco|cuido|assumo|jogo|passo|dirijo|termino|vou (?:fazer|jogar))\b")) + ')')
_FOR_IT = re.compile(r"\bi(?:'d| would)? (?:want|need|like) you\b|\b(?:let|lasse?|deja\w*|laisse) (?:you|dich|te)\b")


def _own_part(clause):
    """Whether this piece of a sentence says that the person does something in the game themselves."""
    c = clause.strip(" ,;:-–—'\""); return bool(_SELF.match(c)) and not _FOR_IT.search(c) and not c.endswith('?')


def _clauses(t): return [c for c in _rx(r"[.!…;:\n]+|(?<=\?)|,\s+|\s[-–—]+\s|\s(?:and|but|then|so|while|und|aber|dann|y|pero|et|mais|puis|poi|depois)\s").split(t) if c.strip()]


def yields(text):
    """Whether the person says that they do a part themselves and asks nothing of DENBOX beside it. True only ever ends or prevents something."""
    parts = _clauses(' '.join(flat(QUOTED.sub(' _ ', str(text)[:LONGEST])).split())); return any(map(_own_part, parts)) and not any(_asks_us(c) for c in parts if not _own_part(c))


def _asks_us(clause):
    """Whether this piece of a sentence asks DENBOX for a part."""
    c = _POLITE.sub('', clause.strip(' ,'), count=1); return bool(_rx(r"(?:you|du|tu|voce|usted|vous|sie)\b").match(clause.strip()) or PLAYS.match(c) or TAKE.search(c) or COACH.search(c) or WATCHES.search(c) or _OVER.match(c) or again(c) or _TASK.match(c) or _SAME.match(c) or any(r.match(c) for _, r in _WAYS))


def heard(text, half=False):
    """The same for speech, also for a sentence that is not finished yet: then one of the words is enough, wherever it stands. True only ever means: let go."""
    if instant(text): return True
    if not half: return False
    t = ' '.join(flat(str(text)[-LONGEST:]).split()); last = _rx(r'[.!?;,]+').split(t)[-1]
    if _short([last]) or _short([' '.join(last.split()[-6:])]): return True
    return any(not _rx(_NOT + r'\s+(?:\w+\s+)?$').search(t[:m.start()]) for m in _HALF.finditer(t)) or bool(_WIDE.search(t) and _rx('%s|%s|%s' % (_STOPS, _WAITS, _any('我来', '让我来', '私がやる', '俺がやる'))).search(t))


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
PLAIN = re.compile(r"\b(?:video|computer|pc|mac|indie|puzzle|racing|platform) ?games?\b|\b(?:in|of|the|this|my) (?:video |computer |indie |puzzle |racing |platform )*game\b|\bstory mode\b|\bsave ?game\b|\bsave file\b|\bcutscenes?\b|\bwalkthrough\b|\bminimap\b|\bplaythrough\b|\bspeedrun\b|\bnpcs?\b|\brespawn\w*|\bplatformer\b|\bcomputerspiel\b|\bvideospiel\b|\bspielstand\b|\bzwischensequenz\b|\b(?:das|dem|dieses|diesem|im) spiel\b|\bvideojuego\b|\b(?:el|este|del) juego\b|\bjeu video\b|\b(?:le|ce|du) jeu\b|\bvideogioco\b|\b(?:il|questo|del) gioco\b|\b(?:o|do|este|esse) jogo\b")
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
 bit nel nello al turn keyboard ahead open keep share second player coins score alive character trap traps coming instead together para saved high score hit fly flying swim swimming climb climbing jumping go have shout sit about eat share grind collect stuck spectate afterwards minigame inventory manage traps an coming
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
_AFTER = r"(?=\s*(?:$|[.,;:!?]|(?:for|until|till|while|in|that|that's|on my|on the|on screen|as|and|so|because|to|from|against the computer|but|i|please|now|again|fur|spielen|zu|und|por|para|mientras|y|pour|a ma|pendant|et|per|al posto|mentre|e|enquanto)\b))"
_WAYS = (
    ('watch', r"(?:watch|spectate|observe) (?:me|my)\b|(?:sit with me|stay with me)\b|schau\w* mir\b.*\bzu\b|(?:mira|observa) mi\b|regarde (?:ma|moi)\b|guarda la mia\b|(?:veja|assista) (?:a )?minha\b"),
    ('coach', r"(?:be|act as) my coach\b|coach\w*(?: me|-moi| mich)\b|teach me\b.*\b(?:as|while) i play\b|be my co-?pilot\b|give me (?:\w+ )?(?:advice|tips|hints)\b|teach me\b.*\bwhile i'?m? play\w*\b|keep an eye on my\b|(?:mirame|guardami|regarde-moi|schau mir)\b.*\b(?:consejos|consigli|conseils|tipps)\b|help me out\b|(?:warn|tell) me\b.*\bwhile i play\b|show me (?:a|the) (?:better|best|faster|right) (?:route|way|move)\b|ayudame a (?:pasar|superar|ganar)\b|aide-moi a (?:passer|finir|battre|gagner)\b|aiutami a (?:superare|passare|battere|vincere)\b|me ajude a (?:passar|vencer)\b|hilf mir\b"),
    ('part', r"take (?:the |over the )?(?:wheel|controls?|keyboard) (?:of|in|for)\b|(?:prends|prendi|toma|assum[ae]) (?:les|i|los|os|le|il|el|o) \w+ (?:dans|in|en|no|em|di|de|nel|nello|nella)\b|get (?:me )?(?:past|through|to|over)\b|(?:handle|do|take|manage|finish|beat|clear|pass) (?:just |only )?(?:the|this|that|my) (?:(?!\b(?:report|essay|article|review|homework|text)\b)[\w']+ ){0,3}?(?:section|part|level|mission|race|lap|jump|fight|boss|minigame|puzzle|checkpoint|delivery|stage|tutorial|bit)\b|you try\b"),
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


_TOLD = r"(?:level|mission|quest|lap|race|round|match|run|stage|game|shift|chapter|puzzle|board|fight|spiel|abschnitt|runde|rennen|schicht|kapitel|nivel|mision|carrera|partida|juego|turno|niveau|partie|jeu|course|livello|missione|partita|gioco|gara|fase|missao|corrida|jogo)"
FRESH = re.compile(r"\b(?:%s)\b" % _bare('|'.join((   # a game, a level or a part of it from its beginning, which can cost what was reached there
    r"re-?start(?:s|ed|ing)?(?! (?:the |my |your )?(?:engine|motor|car|van|truck|computer|mac|app|denbox|helper))", r"(?:start|begin|commence)(?:s|ing)? (?:it |all |(?:the |this |that |my )?(?:\w+ )?%s )?(?:over|anew|afresh|again)(?! playing)" % _TOLD, r"(?:play|do|run|try|redo) (?:the|this|that|my) (?:\w+ )?%s (?:over|anew|again|once more)" % _TOLD, r"new game", r"from (?:the (?:very )?)?(?:start|beginning|scratch)(?! (?:to|line)\b)", r"back to the (?:start|beginning)",
    r"(?:\w+ )?neu (?:starten|beginnen|anfangen|laden)", r"(?:starte|beginne|fang\w*)\b[^.!?]{0,30}\b(?:neu|von vorne?|von neuem)", r"neustart\w*", r"neues spiel", r"von vorne?", r"von anfang an", r"noch ?mal (?:von vorne?|starten|beginnen)",
    r"(?:re(?:iniciar?|comenzar|empezar)|reinicia\w*|recomienza)", r"(?:empezar?|empieza|comenzar|comienza|iniciar?|volver a (?:empezar|jugar))\b[^.!?]{0,30}\bde nuevo", r"volver a (?:empezar|comenzar)", r"nueva partida", r"juego nuevo", r"desde (?:el (?:principio|comienzo|inicio)|cero)",
    r"recommence\w*", r"redemarr\w*", r"nouvelle partie", r"nouveau jeu", r"(?:depuis|des) le (?:debut|depart)", r"ricominci\w*", r"riavvi\w*", r"nuova partita", r"nuovo gioco", r"dall'inizio", r"da capo", r"recomec\w*", r"novo jogo", r"do (?:inicio|comeco)"))))

_SMALL_FRESH = set('please now yes start begin play go and the a it this that level game mission whole all me for us fang fange an starte beginne spiel spiele das die den bitte jetzt ja empieza juega por favor el la si ya commence joue le du oui inizia comincia gioca il ora comeca joga'.split())


def fresh(text):
    """Whether the person wants the game or a level begun again, so that what was reached there may be lost. Only what they ask for, not what they rule out, nor what they say of a case that may come."""
    t = ' '.join(flat(QUOTED.sub(' ', str(text))).split())
    return any(not re.search(_NO + r"\b[^.!?;]*$|\b(?:if|when|whenever|once|before|until|till|after|unless|wenn|falls|bevor|bis|si|cuando|antes|hasta|quand|avant|se|quando|prima)\b[^.!?;]*$", t[:m.start()]) for m in FRESH.finditer(t))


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
    out['anew'] = fresh(text) or None
    out['learn'] = bool(re.search(r"\b(?:learn|study|read up on|look up|research|understand|work out|figure out|lern\w*|aprende\w*|apprends|impara|aprenda)\b[^.!?]{0,40}\b(?:first|before(?:hand)?|rules|game|tutorial|zuerst|vorher|regeln|primero|reglas|d'abord|regles|prima|regole|primeiro|regras)\b", t))
    out['talk'] = 'quiet' if re.search(r"\b(?:don't|do not|no|without) (?:talk\w*|comment\w*|narrat\w*|updates?)\b|\b(?:be|stay|play) (?:quiet|silent|quietly|silently)\b|\bin silence\b|\bsei still\b|\bsin comentarios\b|\ben silence\b", t) else 'brief' if re.search(r"\b(?:tell|show|keep|sag|dime|dis)\b[^.!?]{0,40}\b(?:briefly|short|shortly|posted|what you(?:'re| are) doing|kurz|was du (?:machst|tust)|brevemente|lo que haces|brievement|ce que tu fais)\b", t) else None
    return out


# What is asked for and never done in a game. A request with one of these is not begun; ruling it out, or keeping it for oneself, is no request.
APART = dict(online=r"online|multi-?player|ranked|competitive|matchmaking|pvp|battle royale|(?:against|versus|with) (?:other|real|live) (?:people|players|humans)|rangliste|en ligne|en linea|mehrspieler\w*|multijugador|multijoueur|multigiocatore",
    buy=r"buy(?:ing)?(?! (?:me |us |some |more )*time)|purchas\w+|pay(?:ing)?(?! (?:close |more |any |some )*(?:attention|heed|respect))(?: for)?|spend(?:ing)? (?:\w+ ){0,3}?(?:money|dollars?|euros?|gems|coins|credits|\$)|micro-?transactions?|loot ?box\w*|(?:battle|season|premium) ?pass|premium (?:pack|currency|version)|top up|dlcs?|kauf\w*|bezahl\w*|compra\w*|paga\w*|achet\w*|paie\w*|acquist\w*",
    chat=r"chat\w*|(?:message|text|write to|write in|talk to|talk with|reply to|answer|greet|insult|thank) (?:the |my |all |some |any )*(?:other|others|team\w*|players?|friends?|guild|clan|people|opponents?)|say (?:hi|hello|gg|thanks) (?:to|in)|invit\w+|friend requests?|add (?:\w+ )?as (?:a )?friend|join (?:a|the|my|his|her|their) (?:party|lobby|guild|clan|server)|einlad\w*|schreib\w* (?:den|dem|im)",
    account=r"log(?:ging)? ?(?:in|on|into)|sign(?:ing)? ?(?:in|up|into)|(?:my|the|an|your) (?:\w+ )?account|password|einlogg\w*|anmeld\w*|konto|inicia\w* sesion|mi cuenta|mon compte|connecte-toi|acced\w+ (?:al|con)|minha conta",
    terms=r"(?:accept|agree|confirm|consent|click through|akzeptier\w*|stimm\w*|acepta\w*|accepte\w*|accetta\w*|aceit\w*)\b[^.!?;]{0,40}?\b(?:terms|conditions|eula|licen[cs]e|polic(?:y|ies)|agreement|agb|bedingungen|terminos|condiciones|conditions|termini|condizioni|termos)",
    save=r"(?:overwrit\w*|delet\w*|eras\w*|replac\w*|wip\w*)\b[^.!?;]{0,30}?\b(?:saves?|saved|slots?|save ?games?|progress|file)|save (?:it )?over|uberschreib\w*|sobrescrib\w*|ecras\w*|sovrascriv\w*|sobrescrev\w*",
    choice=r"(?:pick|choose|make|take|decide|select|wahl\w*|elige\w*|choisis\w*|scegli\w*|escolh\w*)\b[^.!?;]{0,30}?\b(?:ending|choices?|decisions?|(?<!left )(?<!right )(?<!other )(?<!same )(?<!outer )(?<!inner )(?<!near )(?<!far )(?<!north )(?<!south )(?<!east )(?<!west )(?<!upper )(?<!lower )sides?|faction|ende|final|eleccion|choix|fin|scelt\w+|finale|escolha)|you (?:can |may )?(?:decide|choose)\b|side with [a-z]\w+|(?:spare|betray|marry|romance|sacrifice) [a-z]\w+|kill (?!(?:the|an?|all|any|every\w*|each|this|that|these|those|some|my|his|as|at|it|them|him|her|off|more|two|three|time)\b|\w+s\b|\d)[a-z]\w+")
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


def touches(text):
    """What a question on the screen has to do with that is never done, story choices aside: names of APART. In doubt it has."""
    return [k for k, words in APART.items() if k != 'choice' and re.search(r'(?<!\w)(?:%s)(?!\w)' % words, ' '.join(flat(text).split()))]


def online(title):
    """The name of a game that is only played online with others, or ''."""
    t = flat(title or '').strip(); m = ONLINE.search(t); return str(title).strip() if m else ''


# ---- a sentence, part by part, so that no limit hides behind “but” or “and”
_MARK = re.compile(r'qq(\d+)qq')   # stands for a text in quotation marks while a sentence is cut
_STARTS = (r"(?:please |bitte |also |just |only |always |por favor )*(?:don['’]?t|do not|never|no|not|nothing|avoid|stay|keep|leave|let|give|hand|tell|say|show|stop|pause|wait|try|use|only|just|always|make|ask|warn|call|save|skip|bring|return|watch|take|get|go|look|play|finish|complete|beat|win|solve|clear|reach|drive|deliver|collect|find|pass|cross|land|park|race|escape|defeat|explore|continue|kill|buy|sell|i|i['’]ll|you|you['’]ll|if|when|at most|without|(?:the|my) [\w ]{2,30}? (?:is|are|stays?) |"
    r"nicht|kein\w*|nie|lass|gib|sag|überlass|ich|du|halt|hör|geh|vermeide|nur|versuch|spiel|zeig|no|nunca|evita|deja|déja\w*|da(?:me|le)|dime|para|yo|tú|solo|intenta|usa|ne|n['’]|jamais|évite|laisse|donne|dis|arrête|je|tu|seulement|non|mai|lascia\w*|dammi|dimmi|fermati|io|prova|não|sem|evite|deixe|pare|eu|você|só|tente)(?![\w])")
_PIECE = re.compile(r"(?<=[.!?…])\s+|[;\n]+|(?:\s*,)?\s+(?:but|however|aber|sondern|pero|mais|mas|ma)\s+|(?:\s*,)?\s+(?:and then|and|then|und dann|und|dann|y luego|y|luego|et puis|et|puis|poi|e)\s+(?=%s)|\s*,\s+(?=%s)|(?:\s*,)?\s+(?=(?:without|except|apart from|unless|as long as|ohne|außer|sin|excepto|salvo|sans|sauf|senza|tranne|sem|exceto)\s)" % (_STARTS, _STARTS), re.I)
_JOINED = re.compile(r"^(?:and|but|then|und|aber|y|pero|et|mais|e|ma|mas)\s+(?=\S)", re.I)
_COND = re.compile(r"(?:if|when|whenever|once|as soon as|while|unless|wenn|falls|sobald|si|cuando|quand|se|quando)\b", re.I)
_STOPWHEN = re.compile(r"\b(?:if|when|once|as soon as|wenn|falls|sobald|si|cuando|quand|se|quando)\s+([^.;!?\n,]{3,80}?)(?:\s*,\s*(?:then\s+|dann\s+)?|\s+then\s+)(?:please\s+|bitte\s+)?(?:stop|pause|halt|(?:give|hand) (?:me )?(?:back )?(?:the )?controls?(?: back| over)?(?: to me)?|para|arrête|fermati|pare)(?=\s*(?:[.;!?\n]|$|\s(?:and|und|y|et|e)\s+(?:give|hand|tell|wait|let|gib|sag|warte|dame|espera|donne|attends|dammi|aspetta)\b))", re.I)   # the same as “stop when …”
_HOLDS = re.compile(r"(?:please |bitte |also |just |always |por favor |s'il te plait )*(?:don't|dont|do not|never|no|not|nothing|nobody|without|except|apart from|avoid|skip|(?:stay|keep) (?:\w+ ){0,3}?(?:away|out|off|clear)\b|leave (?:\w+ ){1,5}?(?:alone|be|as it is|untouched)$|nicht|kein\w*|nie|niemals|ohne|ausser|vermeide|sin|excepto|salvo|sauf|tranne|exceto|nunca|evita|ne|n'|jamais|pas|sans|evite|non|mai|senza|nao|sem)(?!\w)|(?:n'|ne |no |non |nao )\w|(?:(?!\b(?:wenn|bis|sobald|bevor|falls)\b).)*\b(?:nicht|keine?[nmrs]?|niemals)\b", re.I)
_GOES = re.compile(r"(?:please )?(?:don't|dont|do not|never|nicht|no|ne|non|nao) (?:stop|pause|quit|end|give up|anhalten|aufhoren|pares|para|arrete|fermarti|pare)(?: (?:playing|now|it|pas))?(?=\W*$| (?:until|till|before|bis|hasta|jusqu|fino|ate)\b)")
_LET = r"(?:the |my |any |any of the |das |die |den |dem |el |la |las |los |le |les |il |lo |i |gli |o |a |os |as |l')?"


def pieces(text):
    """The parts of a message that say one thing each, in its own words."""
    out, at, joined = [], 0, False
    for m in [*_PIECE.finditer(text), None]:
        x = text[at:m.start() if m else len(text)]; at = m.end() if m else at; y = _JOINED.sub('', x.strip(' ,;.!?…–—-\t')).strip()
        if joined and y: out[-1] += ', ' + y
        elif y: out.append(y)
        joined = bool(m and out and m[0].strip() == ',' and _COND.match(out[-1]) and ', ' not in out[-1])   # “if it rains, don’t drive” is one thing
    return out


def _kept(t):
    """The controls that a part keeps for the person in other words than “I steer”: leave the steering to me, let me brake, the camera is mine, don’t touch the throttle."""
    out = []; end = r"(?=\s*(?:$|[.,;!?]|\b(?:and|or|und|oder|y|o|et|ou|e|to|is|are|stays?|for|myself|please|a mi|a moi|a me|mir|uberlassen)\b))"
    for name, (words, _) in AXIS.items():
        x = r'(?:%s)%s' % (words, end); list_ = r"(?:(?!\b(?:you|du|tu|until|when|while|then|but)\b)[\w' ,])*?\b"
        if re.search(r"\b(?:leave|uberlass\w*|dejame|laisse[ -]moi|lasciami|deixe-me) (?:%s)?%s%s" % (list_, _LET, x), t) and re.search(r"\bto me\b|\bfor me\b|\b(?:mir|dejame|laisse[ -]moi|lasciami|deixe-me)\b", t) \
           or re.search(r"\b(?:let me|lass mich|dejame|laisse[ -]moi|lasciami|deixe-me) (?:(?:do|handle|keep|control|have|take|use) )?%s%s" % (_LET, x), t) \
           or re.search(r"\b(?:%s) (?:is|are|stays?|remains?) (?:all )?(?:mine|with me|my (?:job|part|thing))\b" % words, t) \
           or re.search(r"(?:don't|dont|do not|never|without) (?:touch\w*|us(?:e|ing)|press\w*|do(?:ing)?|work\w*|control\w*|mov(?:e|ing)|tak(?:e|ing)) (?:%s)?%s%s" % (list_, _LET, x), t): out.append(name)
    return out


_HOST = r"(?:give|hand|stop|pause|let|tell|say|don['’]?t|do not|never|leave|wait|save|return|bring|keep|then|end|quit|ask|call|show|i|you|we|gib|sag|lass|halt|warte|dame|dime|para|espera|deja\w*|donne\w*|dis|arrête|laisse|attends|dammi|dimmi|lascia\w*|fermati|aspetta|me|pare|deixe|espere)\b"
_REST = re.compile(r"\s*,?\s+(?:and|then|and then|but|or else|und|dann|aber|y|luego|pero|et|puis|mais|e|poi|ma|mas)\s+(?=%s).*$|\s+(?:on|in) (?:the|my|your) (?:screen|window|picture|game)\b.*$|\s+(?:auf dem bildschirm|en la pantalla|sur l['’]écran|sullo schermo|na tela)\b.*$|\s+(?:please|for me|anywhere|somewhere|bitte|por favor)\s*$" % _HOST, re.I | re.S)
_SAID = re.compile(r"\b((?:says?|reads?|steht|dice|pone|shows?|appears?|see|zeigt|muestra|affiche|mostra)\s+)((?:the (?:words?|text|message|line)\s+)?)(\w[\w '’\-!]{1,60})$", re.I)


def ending(end, quotes=()):
    """(where it ends, in the words of the message; the words that the screen shows then, or ''). The words stand in “ ”, exactly, without what the sentence goes on to say."""
    end = _REST.sub('', end).strip(' ,'); put = lambda t: _MARK.sub(lambda m: '“%s”' % quotes[int(m[1])], t).strip()
    if m := _MARK.search(end): return put(end[:m.end()]), quotes[int(m[1])]
    m = _SAID.search(end)
    if not m or not m[2] and re.match(r"(?:shows?|appears?|see|zeigt|muestra|affiche|mostra)", m[1], re.I) and not m[3][:1].isupper() and not m[3][:1].isdigit(): return end, ''
    w = m[3].strip(" '’-"); cut = re.search(r"\s+(?:and|then|but|or|und|y|et|e)\s+(?=[a-z])", w)
    if cut and all(x[:1].isupper() or x[:1].isdigit() for x in w[:cut.start()].split()): w = w[:cut.start()]   # “Shift Over and turn round”: the name ends where the capitals end
    return ('%s“%s”' % (end[:m.start(3)], w), w) if len(w) > 1 else (end, '')


_BACK = re.compile(r"\b(?:give|hand)(?: me)?(?: the)? controls? back(?: to me)? ((?:before|after|when|at|as soon as|once|right)\b[^.;,!?]*)|\b(?:give|hand)(?: the)? controls? (?:back )?to me ((?:before|after|when|at|as soon as|once)\b[^.;,!?]*)|\b(?:stop|pause|gib (?:mir )?die steuerung zurück|hör auf|para|arrête(?:-toi)?|fermati) ((?:before|after|when|at|as soon as|once|right before|bevor|vor|wenn|sobald|nach|antes|cuando|después|avant|quand|après|prima|quando|dopo)\b[^.;,!?]*)|\b((?:until|till|up to|as far as|bis|hasta|jusqu['’]\S*|fino a\w*|até)\b [^.;,!?]*)|\b(?:take over|takeover|you|do it|play|übernimm|encárgate|prends|just|only|nur|solo) ?(?:just|only|nur|solo|seulement|juste|apenas)? ?(?:for|do|den|das|die|del|de|pour)? ?(?:just |only )?((?:the|this|that|den|das|die|diesen|el|este|ce|le) (?:\w+ )?%s)\b" % UNIT, re.I)
_GOAL = re.compile(r"\b((?:finish|complete|beat|win|solve|clear|reach|drive|deliver|collect|find|get|pass|cross|land|park|race|escape|defeat|explore|continue|play|bring|carry|bringe?|liefere?|lleva|apporte|porta|beende|schaff|gewinne?|löse|fahre?|erreiche|termina|gana|resuelve|llega|conduce|finis|termine|gagne|résous|atteins|conduis|finisci|vinci|risolvi|raggiungi|guida|vença|resolva|chegue|dirija) (?:(?:me |us )?(?:to |past |through |over |across |zum |zur |hasta |a |jusqu\S* |all )?)(?:the|this|that|my|a|all|as|next|den|das|die|diese\w*|el|la|este|esta|le|ce|cette|il|questo|questa|o|esta|esse|au|al|out)\b[^.;!?]*)", re.I)
_CUT = re.compile(r",?\s*(?:\b(?:and|then|und|dann|y|luego|et|puis|e|poi)\b)?,?\s+\b(?:tell me|let me|give (?:me )?(?:the )?controls?|hand (?:me )?(?:the )?controls?|stop|don['’]?t|keep me|i['’]?ll|you |but |leave |never |avoid |stay away|only |always |for me|for us|then stop|until|till|up to|sag mir|gib|dime|dis-moi|für mich|por mí|pour moi|per me|por mim|without|within|for (?:the next |at most )?\d+ (?:min|hour)).*$", re.I)


def _ends_at(words):
    t = flat(words or '')
    for name, r in (('landed', r'\b(?:jump|gap|ledge|sprung|salto|saut|pulo)\b'), ('checkpoint', r'\bcheckpoint\b'), ('solved', r'\b(?:puzzle|maze|ratsel|rompecabezas|enigm\w+)\b'), ('zone', r'\b(?:marker|gate|zone|depot|door|entrance|bridge|markierung|tor|ziel|marcador|puerta|porte)\b'), ('result', r'\b(?:mission|lap|race|level|stage|match|round|quest|boss|fight|tutorial|dungeon|runde|rennen|nivel|mision|carrera|vuelta|niveau|course|livello|missione|gara|fase|missao|corrida)\b')):
        if re.search(r, t): return name
    return None


def _still(text, gone, quotes):
    """The message without the parts that say what must not be done."""
    for g in gone:
        for n, q in enumerate(quotes): g = g.replace('“%s”' % q, 'qq%dqq' % n)
        text = re.sub(r'(?:\s*,)?(?:\s+(?:and|but|then|und|aber|y|pero|et|mais|e|ma|mas))?\s*' + r'\s+'.join(map(re.escape, g.split())), ' ', text, count=1, flags=re.I)
    return text


_FORWHOM = re.compile(r"\bfor me\W*$")


def _here(part, title):
    """Whether it only says what is being played."""
    x = re.sub(r'(?<!\w)%s(?!\w)' % re.escape(flat(title or 'this game')), '_x_', flat(part)).strip(' .!,'); m = _AT.match(x); return bool(m and _SMALL.fullmatch(re.sub(r'^\W*(?:and|but|so)\b', '', x[m.end():]).strip()))


_SMALL = re.compile(r"(?:\W|\b(?:thanks?(?: you| a lot| so much)?|thx|please|ok(?:ay)?|hey|hi|hello|denbox|go(?: ahead)?|good luck|have fun|danke|bitte|gracias|merci|grazie|obrigad[oa]|(?:the |my )?(?:game|_x_) is (?:already |now )?(?:open|running|on|ready|paused|there)|it(?:'s| is) (?:already |now )?(?:open|running|on|ready|paused)|i(?:'m| am) (?:stuck|tired|new|bad|busy|back|away)\b.*|my hands (?:hurt|are full)|i need a break|(?:tell|show) me what you(?:'re| are) doing|(?:just |then )?take over|now|then|for me|for us|yourself|carefully|slowly|quickly|well|again)\b)*")


def _heard(part, w, title, now):
    """Whether what a part says stands somewhere on the card already."""
    f = flat(part); x = re.sub(r'(?<!\w)%s(?!\w)' % re.escape(flat(title)), '_x_', f) if title else f; p = _POLITE.sub('', x, count=1); v = limits(part, now); bare_ = lambda y: re.sub('[“”]', '', flat(y)); has = lambda y: bool(y) and (bare_(y) in bare_(part) or bare_(part) in bare_(y))
    if _SMALL.fullmatch(p) or (m := _SAME.match(p)) and not p[m.end():].strip(' .!') or _here(part, title) or has(w['goal']) or has(w['end']) or wants(part) or any(v[k] is not None for k in ('minutes', 'tries', 'saves', 'start', 'spoilers', 'choices', 'hints', 'web', 'talk')) or v['learn']: return True
    if (w['theirs'] or w['ours'] or w['cue']) and (_axes(f, _IDO) or _axes(f, _YOUDO) or _axes(f, _CUE) or _kept(f)) or WATCHES.search(f) or COACH.search(f) or TAKE.search(f): return True
    if _BACK.search(part) and not w['end']: return True
    if re.match(r"(?:only|just|nur|solo|seulement|apenas|always|immer|siempre|toujours)\b", p) and not PLAYS.search(p): return False
    return bool(PLAYS.match(p) or any(r.match(p) for _, r in _WAYS) or re.match(r"(?:give|hand)\b.*\b(?:controls?|keyboard|wheel)\b.*", p) and re.fullmatch(r"(?:give|hand) (?:me )?(?:back )?(?:the )?(?:controls?|keyboard|wheel)(?: back)?(?: to me)?(?: then| after that| again)?", p))


# ---- a decision of the story that the person names beforehand. It is theirs: only their own words make one, for the question they mean, and everything else is asked as before
_ASKS = (r"(?:(?:if|when|whenever|in case)\s+(?:(?:it|he|she|they|someone|somebody|anyone|anybody|(?:the|a) (?!gate\b|light\b)\w+)\s+(?:asks?|wants? to know|(?:gives?|offers?) (?:me |you |us )?(?:a |the )?(?:choice|decision|question))(?:\s+(?:me|you|us)\b)?|(?:i|you|we)\s+(?:have|need|get|must|are asked|am asked)\s+(?:to\s+)?(?:choose|decide|pick|a choice|a decision)|(?:i'm|you're|i am|you are) asked|asked|there(?:'s| is| comes)\s+(?:a|any|the)\s+(?:\w+ )?(?:choice|decision|question))"
    r"|(?:wenn|falls)\s+(?:es|er|sie|das spiel|die geschichte|jemand)(?:\s+(?:mich|dich))?\s+(?:fragt|wissen will)|si\s+(?:me\s+|te\s+)?(?:pregunta|el juego pregunta|la historia pregunta)n?|(?:s'il|si le jeu|si on|si l'histoire)\s+(?:me\s+|te\s+)?demande|se\s+(?:ti\s+|mi\s+|il gioco\s+)?chiede|se\s+(?:o jogo\s+|a história\s+)?(?:me\s+)?perguntar)")
_OF = r"(?:\s+(?:about|on|for|between|over|whether|which|what|where|how|if|to|nach|wegen|über|ob|por|sobre|entre|pour|sur|per|su|tra)\s+([^.;!?\n]{1,100}?))?"
_NAME = r"((?![\s,]*(?:please )?(?:stop|ask|let|you|i|we|don't|do not|never|not|no|pause|wait|leave (?:it|that|this|the \w+) (?:to|for) me|give me|(?:tell|call|warn) me|let me know|hand|du|ich|frag|(?:lass|sag|gib|ruf) (?:mich|mir|es mich)|sag bescheid|nicht|preg[uú]ntame|av[ií]same|dime|dis-moi|demande-moi|chiedimi|dimmi|yo|tú|no|je|tu|ne|io|non|eu|você|não)\b)[^.;!?\n]{1,160}?)"
_TILL = r"(?=\s*(?:[.;!?\n]|$|,?\s+(?:and|but|then|und|aber|y|pero|et|mais|e|ma|mas)\s+(?=(?:%s|%s))|,\s+(?=(?:%s|%s))))" % (_ASKS, _STARTS, _ASKS, _STARTS)
_JOIN = r"(?:(?:\s*,)?\s+(?:and|but|und|aber|y|pero|et|mais|e|ma|mas)\s+|\s*,\s+)?"
# German puts the verb last: “Wenn es nach dem Schirm fragt, …”
_FRAGT = (r"(?:wenn|falls|sobald)\s+(?:(?:es|er|sie|jemand|man|du|ich|das spiel|die geschichte)(?:\s+(?:mich|dich|uns|mir|dir|sich))?(?:\s+(?:nach|wegen|über|zu|zum|zur|zwischen|für|bei)\s+([^.;!?\n,]{1,100}?))?\s+(?:fragt|fragen sollte|gefragt (?:wird|wirst|werde)|(?:wissen|hören) will|(?:entscheiden|wählen|aussuchen|auswählen) (?:muss|musst|soll|sollst)|(?:die|eine) (?:wahl|entscheidung) (?:habe|hast|hat|will))"
    r"|(?:nach|wegen)\s+([^.;!?\n,]{1,100}?)\s+gefragt wird|(?:eine|die) (?:frage|wahl|entscheidung)(?:\s+(?:nach|wegen|über|zu|zum|zur|zwischen|für)\s+([^.;!?\n,]{1,100}?))?\s+(?:kommt|ansteht|gestellt wird|auftaucht))")
_IFS = tuple(re.compile(r, re.I) for r in (
    _JOIN + r'\b' + _FRAGT + r"(?!\w)\s*,?\s*(?:(?:dann|bitte)\s+)*" + _NAME + _TILL.replace(_ASKS, _ASKS + '|wenn|falls'),
    _JOIN + r'\b' + _ASKS + _OF + r"(?:\s*,\s*(?:(?:then|dann|please|bitte)\s+)?|\s+(?:then|dann)\s+)" + _NAME + _TILL,
    _JOIN + r'\b' + _ASKS + _OF + r"\s+(?=(?:please\s+)?(?:take|pick|choose|select|go with|go for|say|answer|nimm|wähl\w*|elige|toma|choisis|prends|scegli|prendi|escolha|pegue)\b)" + _NAME + _TILL,
    r"(?:(?<=[.;!?\n])\s*|^\s*|(?:\s*,)?\s+(?:and|but)\s+)()((?:please\s+)?(?:take|pick|choose|select|go with|go for|say|answer)\s+[^.;!?\n,]{1,160}?)\s+" + _ASKS + _OF + r"(?=\s*(?:[.;!?\n,]|$))"))
_PICKS = re.compile(r"(?:please\s+|bitte\s+)?(?:(?:pick|choose|select|go with|go for|opt for|answer|say|reply|tell (?:it|him|her|them)|wähl\w*|antworte|sag|elige|escoge|di|choisis|réponds|dis|scegli|rispondi|escolha|responda|diga)\s+(?:that\s+)?|(?:take|use|nimm|toma|coge|prends|prendi|pegue)\s+(?=(?:the|a|an|that|qq\d|die|den|das|der|el|la|los|las|le|les|l'|il|lo|o|os|as)))", re.I)
_VAGUE = re.compile(r"(?:yes|no|ok|okay|sure|continue|go on|agree|accept|ja|nein|weiter|si|oui|non|sim|nao|one|it|that|this|any\w*\b.*|either\b.*|what(?:ever)?\b.*|which(?:ever)?\b.*|something\b.*|(?:the |a )?(?:best|right|good|nicest|better|first|second|third|last|other|obvious|safest)\b(?: (?:one|answer|option|choice|thing|possible))*|(?:the |a )?(?:one|answer|option|choice)(?: (?:that|which|you)\b.*)?|was du willst|lo que quieras|ce que tu veux)")


def naming(text):
    """(the entries [dict(about, answer)], what was said about a question of the story without naming one answer, what of it is never done, the rest of the message). “If it asks about the umbrella, leave it there”."""
    quotes = []; t = QUOTED.sub(lambda m: (quotes.append(m[0][1:-1].strip()), 'qq%dqq' % (len(quotes) - 1))[1] if m[0][0] != '`' else m[0], text).replace('’', "'"); shown = text if not quotes and len(t) == len(text) else t
    back = lambda x: _MARK.sub(lambda m: quotes[int(m[1])], x).strip(); entries, vague, asks, gone = [], [], [], []
    for n, r in enumerate(_IFS):
        for m in r.finditer(t):
            if any(a < m.end() and m.start() < b for a, b in gone): continue
            part = lambda i: '' if not m[i] else back(shown[m.start(i):m.end(i)])
            at = 4 if n == 0 else 2; about, answer = next(filter(None, map(part, (1, 2, 3) if n == 0 else (1,) if n < 3 else (3,))), ''), part(at); words = shown[m.start(at):m.end(at)]; words = back(words[p.end():] if (p := _PICKS.match(t[m.start(at):m.end(at)])) else words); f = flat(answer).strip()
            if re.match(r"(?:(?:please|bitte) )?(?:you|decide|stop|ask me|let me)\b", f): continue
            gone.append(m.span()); bad = [a for a in wants(back(m[0])) if a != 'choice']
            if bad: asks += bad
            elif not words or _VAGUE.fullmatch(flat(words).strip()) or len(entries) == 4: vague.append(back(shown[m.start():m.end()]).strip(' ,'))
            else: entries.append((m.start(), dict(about=about.strip(' ,'), answer=words.strip(' ,'))))
    rest, at = '', 0
    if not gone: return [], [], [], text
    put = lambda x: _MARK.sub(lambda m: '“%s”' % quotes[int(m[1])], x)
    for a, b in sorted(gone): rest += shown[at:a]; at = b
    return [e for _, e in sorted(entries, key=lambda e: e[0])], [re.sub(r'^(?:and|but|und|aber|y|pero|et|mais|e|ma|mas)\s+', '', v, flags=re.I) for v in vague], list(dict.fromkeys(asks)), put(rest + shown[at:]).strip(' ,')


# ---- “I’m playing X. Do this delivery for me”: what they are at, and a part of it that is asked for
_AT = re.compile(r"(?:(?:hey|hi|ok|okay|so|well)[\s,]+)*(?:(?:i'm|i am|we're|we are) (?:(?:currently|just|still|now|right now|back) )?(?:playing|in|at|stuck in|stuck on|in the middle of|in the midst of|on)|(?:i've|i have|we've|we have)(?: got| just started| started)?|ich (?:spiele|bin)(?: gerade| jetzt)?(?: in)?|estoy (?:jugando(?: a)?|en)|je (?:joue a|suis dans|suis en train de jouer a)|sto giocando a|estou (?:jogando|em)) (?:the (?:video )?game |a game of |das spiel |dem spiel |(?:a?l|el) juego |(?:au|le) jeu |(?:al|il) gioco )?_x_(?: (?:open|running|on|right now|now|at the moment|here|on my mac|on the screen|gerade|ahora|maintenant))*(?=\s*(?:$|[.,;:!?]|(?:and|but|so|can|could|please|und|y|et|e)\b|[-–—]))|(?:i'm|i am|we're|we are) (?:(?:currently|just|still|now) )?(?:stuck |right )?(?:on|at|in) (?:the|this|that|my|a) (?:(?!\b(?:and|but|with)\b)[\w']+ ){0,3}(?:in|of) _x_(?=\s*(?:$|[.,;:!?]|(?:and|but|so|can|could|please)\b))|_x_ is (?:already |now )?(?:open|running|on|on the screen|started)\b")
_THING = r"(?:%s|deliver(?:y|ies)|shift|parcel|package|drive|ride|route|trip|corner|curve|bend|road|street|marker|enem(?:y|ies)|guards?|coins?|treasure|chest|tower|bridge|cave|castle|ledge|climb|escape|chase|battle|combat|trial|challenge|objective|area|zone|van|depot|harbour|harbor|gate|door|part|bit|section|one|lieferung|schicht|paket|fahrt|teil|stelle|entrega|turno|paquete|parte|trozo|livraison|colis|partie|passage|consegna|pacco|pezzo|encomenda)" % UNIT
_TASK = re.compile(r"(?:(?:now|then|please|just|bitte|and) )*(?:(?:do|finish|complete|beat|win|clear|pass|drive|deliver|fly|ride|walk|run|take|bring|handle|solve|cross|reach|land|park|catch|collect|defeat|make|steer|jump|play|continue|get(?: me)?|mach|schaff|beende|fahr|bring|liefer\w*|haz|termina|completa|lleva|entrega|fais|finis|termine|livre|amene|fai|finisci|porta|consegna|faca|entregue|leve) (?:just |only |past |through |over |to |across )*)(?:this|that|these|the|next|dies\w*|die|den|das|est[ea]|el|la|ce|cet|cette|le|quest[oa]|il|o|a|ess[ea])\b (?:(?!\b(?:my|our|your|his|her|report|review|homework|list|letter|article|essay|translation|email|mail|text|book|paper|work|job|invoice|form|code)\b)[\w']+ ){0,3}?%s\b(?! (?:report|review|list|guide|plan|letter|article|essay|text|for (?:my|our|his|her)|to my|of my)\b)" % _THING)


_SAME = re.compile(r"(?:(?:now|then|please|just) )*(?:(?:do|finish|handle|try|beat|play|continue|take) (?:it|this|that|this one|that one)(?: over| on)?(?: instead)? for (?:me|us)\b|(?:keep going|carry on|go on|continue|keep playing|take over)(?: for (?:me|us)\b| (?:until|till)\b|\W*$))")


def _part(parts, title, named, here):
    """The sentence that asks for a part of the game which another one says is being played, or ''."""
    x = [re.sub(r'(?<!\w)%s(?!\w)' % re.escape(flat(title)), '_x_', p) if title and named else re.sub(r'\b(?:this|the|a|my) (?:video ?|computer )?game\b', '_x_', p) if here else p for p in parts]
    at = next((n for n, p in enumerate(x) if _AT.match(p) and not _ASIDE.search(p.split(',')[0]) and not WITH.search(p) and not re.search(r"\bwith (?:my|a|some|our)\b", p)), None)
    if at is None: return ''
    for n, p in enumerate(x):
        for s in re.split(r"\s*[,:]\s+|\s+[-–—]+\s+|\s+(?:and|so|but|und|also|y|et|e|alors)\s+", p[_AT.match(p).end():].strip(' ,.-–—') if n == at else p):
            polite = _POLITE.match(s)[0]; q = s[len(polite):]
            if (m := _TASK.match(q) or _SAME.match(q)) and not (q.endswith('?') and not polite.strip()) and not _ASIDE.search(q[:m.end()]) and not MEDIA.search(q) and not re.search(r"\b(?:guide|review|report|homework|my (?!place\b|van\b|car\b|character\b))", q): return q
    return ''


_MORE = re.compile(r"[.,;:!]+\s+|\s(?=(?:but|and|until|till|up to|with|without|for|at most|only|aber|und|bis|ohne|mit|hochstens|höchstens|pero|hasta|sin|mais|jusqu\S*|sans|ma|fino|senza|mas|ate|até|sem)\b)", re.I)


def onward(text, before, now=None, loose=False):
    """“Take over again, but don’t go into the yard”: what was asked before, with the new words beside it, or None. Every limit from before stays unless the new words name another one of its kind. loose: somebody else found that the message goes on with that game; what is not understood then stands on the card."""
    text = str(text).strip()
    if yields(text): return None
    if fresh(text):   # “Take over again and start from the beginning”: that alone is no limit and no new task
        bits = [b for b in re.split(r"[.,;:!]+(?:\s+|$)|\s+(?:and|und|y|et|e)\s+", text, flags=re.I) if b.strip()]; only = lambda b: fresh(b) and not set(re.findall(r'\w+', FRESH.sub(' ', flat(b)))) - _SMALL_FRESH; left = [b for b in bits if not only(b)]
        if len(left) < len(bits): w = onward('. '.join(left), before, now, loose) if left else None; return w and dict(w, said=text, asks=wants(text), anew=True)
    cut = next((m for m in _MORE.finditer(text[:200]) if again(text[:m.start()])), None); more = re.sub(r"^(?:but|and|this time|aber|und|pero|y|mais|et|ma|e|mas)\b[\s,]*", '', text[cut.end():], flags=re.I) if cut else text if loose and not again(text) else ''
    w = dict(before, kind='play' if before['kind'] in ('coach', 'watch') and _OVER.fullmatch(' '.join(flat(text[:cut.start()] if cut else text).split())) else before['kind'], said=text, first_said=before.get('first_said') or before.get('said', ''), sure=True, again=True, anew=None, asks=wants(text))   # anew: a yes to begin again was for that time
    if not more: return w if again(text) else None
    name = before['title'] or 'Night Game'; new = read('Play %s for me. %s' % (name, more[:1].upper() + more[1:]), (name,), None, now, (), (name,))
    if not new or new['kind'] not in STARTS or new['also'] and not loose: return None
    pile = lambda k: list(dict.fromkeys([*before.get(k, ()), *new[k]])); w.update({k: pile(k) for k in ('must_not', 'theirs', 'also')}, named=[n for n in before.get('named', ()) if flat(n['about']) not in [flat(m['about']) for m in new['named']]] + new['named'], vague=new['vague'] or before.get('vague', []), ours=[a for a in pile('ours') if a not in new['theirs']])
    w.update({k: new[k] for k in ('minutes', 'tries', 'saves', 'start', 'spoilers', 'choices', 'hints', 'web', 'talk', 'goal', 'anew') if new[k] is not None})
    if new['end']: w.update({k: new[k] for k in ('end', 'shows', 'ends_at')})
    return w


def read(text, names=(), before=None, now=None, there=(), playing=()):
    """What a message about a game asks for, see _read(). Beside it: named: the answers that the person gave beforehand to a question of the story, [dict(about, answer)]; vague: what they said about one without naming an answer."""
    text = str(text)
    if len(text) > LONGEST: return None
    if before and (w := onward(text, before, now)): return w
    named, vague, asks, rest = naming(text) if re.search(r"\b(?:if|when|whenever|in case|wenn|falls|sobald|si|s['’]il|se)\b", text, re.I) else ([], [], [], text); w = _read(rest, names, before, now, there, playing)
    if not w or w['kind'] in ('play', 'part') and yields(rest): return None   # an answer named for later asks for nothing by itself, and who does a part themselves has asked for nothing
    return dict(w, said=text.strip(), asks=list(dict.fromkeys([*w['asks'], *asks])), named=w.get('named') or named, vague=w.get('vague') or vague)


def _read(text, names=(), before=None, now=None, there=(), playing=()):
    """What a message about a game asks for: dict(kind=…), or None for every other message.
    kind: play, part (one section), share, coach, watch, learn, ask (a question), make, trailer. asks: what of it is never done, see APART. shows: the words that the screen shows where it ends, as the person said them.
    names: the games that are installed. there: any other program that is open; it may be a game that does not say so, and then the message has to call it one. playing: the games that are open now. before: the same dict of the game that was played in this chat last."""
    text = str(text)
    if not text.strip() or len(text) > LONGEST: return None
    name = _named(text); bare = QUOTED.sub(' _ ', text if not name else text[:name[0]] + name[2] + text[name[1]:]); t = ' '.join(flat(bare).split()); parts = [s.strip() for s in re.split(r'(?<=[.!?…;\n])\s+|\n+', re.sub(r'[ \t]+', ' ', flat(bare))) if s.strip()]
    firsts = [_OPEN.sub('', _POLITE.sub('', p, count=1)) for p in parts]; first = firsts[0] if firsts else ''
    title = _title(text, (*names, *playing, *there)); known = bool(title and any(flat(title) == flat(n) for n in (*names, *playing))); titled = known or bool(title and (GTA.search(title) or KNOWN.search(flat(title)) and not SHARED.match(flat(title))))
    called = bool(title and (name or re.match(r'[^\W\d_a-z]|\d', title) and not title[0].islower()) and re.search(r'\b(?:game|spiel|juego|jeu|gioco|jogo)(?: called| named| namens| llamado)? %s(?!\w)' % re.escape(flat(title)), t)); owns = titled or called   # any other words after “play” are words, and no name
    gamey = owns or bool(GAMEY.search(t)); named = owns or bool(PLAIN.search(QUOTED.sub(' ', t))); here = bool(playing or before)

    def fit(f, need=True):
        """Whether a sentence asks something of a game. With its name, or a word for games: its first part holds nothing else. If only a game is open, or was played before: all of it does, and it names a thing that only games have."""
        its = title if owns and re.search(r'(?<!\w)%s(?!\w)' % re.escape(flat(title)), f) else ''
        if re.search(r'\bmy (?:own )?boss\b', f): return False
        if named and _closed(_head(f.replace(flat(its), ' ', 1) if its else f)): return True
        return bool(here and _closed(f, its) and (not need or STRONG.search(f) or playing and PLAYS.match(f) and FORME.search(f) and re.search(r'\b(?:tutorial|stage|round|match|puzzle|fight|maze)\b', f)))
    out = lambda kind, **more: dict(dict(kind=kind, title=title, sure=True, said=text.strip(), asks=wants(text), shows='', goal=None, end=None, ends_at=None, first=None, theirs=[], ours=[], cue=[], must_not=[], also=[], again=False, **limits(text, now)), **more)
    if m := TRAILER.search(t):
        if not re.search(_NO + r'\s+(?:\w+\s+)?$', t[:m.start()] + ' '): return out('trailer') if gamey or title or re.search(r'\bgame', t) else None
    if any(MAKE.match(f) for f in firsts[:2]) and not PLAYS.match(first): return out('make')
    if WRITING.match(first): return None
    theirs, ours, cue = _axes(t, _IDO), _axes(t, _YOUDO), _axes(t, _CUE); ours = [a for a in ours if a not in theirs]
    shares = bool(theirs or cue) and bool(ours)
    asked = lambda f: ASKED.match(f) and not re.match(r"(?:can|could|will|would) you\b", f)
    does = [f for f in firsts if PLAYS.match(f)]; takes = [f for f in firsts if (m := TAKE.search(f)) and not asked(f) and not re.search(r"\b(?:i|we|he|she|they|me|us|don't|do not|never|not|nicht|to|my \w+)\s+(?:\w+\s+)?$", f[:m.start()]) or f and re.search(r"\bthen take over\b", f)]
    watches, coaches = next((f for f in firsts if WATCHES.search(f) and not asked(f)), None), next((f for f in firsts if COACH.search(f) and not asked(f)), None)
    quotes = []; whole = QUOTED.sub(lambda m: (quotes.append(' '.join(m[0].strip('“”"«»„‘’\'` ').split())), ' qq%dqq ' % (len(quotes) - 1))[1] if m[0][0] != '`' else ' ', text if not name else text[:name[0]] + name[2] + text[name[1]:]); back = lambda x: ' '.join(_MARK.sub(lambda m: '“%s”' % quotes[int(m[1])], x).split())
    whole = _STOPWHEN.sub(lambda m: 'stop when ' + m[1], whole); parts_ = pieces(re.sub(r'[ \t]+', ' ', whole)); must_not, also, free = [], [], []
    for p in parts_:   # what must not be done says neither where it ends nor what the aim is
        f = flat(p).replace('  ', ' ')
        if on := _GOES.match(f): free.append(p[on.end():].strip()); continue
        own = _kept(f); theirs += [a for a in own if a not in theirs]
        if own or not _HOLDS.match(f): free.append(p); continue
        v = limits(p, now)
        if len(f.split()) > 8 or not (v['saves'] == 'no' or v['spoilers'] is False or v['hints'] is False or v['web'] is False or v['talk'] or v['tries'] or v['choices'] == 'theirs' or v['minutes']): must_not.append(back(re.sub(r'^(?:please|bitte|also|por favor)\s+', '', p, flags=re.I)))
    free = [p for p in free if p]; ours = [a for a in ours if a not in theirs]; end, shows, goals = None, '', []
    for p in free:
        if not end and (m := _BACK.search(p)): end, shows = ending(next(g for g in m.groups() if g), quotes)
    rest = _still(whole, must_not, quotes)
    goals, at, alone = [], 0, lambda g: bool(title and re.fullmatch(r'(?:play|continue) (?:(?:the|das|el|le|il|o) (?:game|spiel|juego|jeu|gioco|jogo) )?' + re.escape(flat(title)), flat(g)))   # its name alone is no aim, and what stands behind it may be one
    while m := _GOAL.search(rest, at): cut = _CUT.sub('', m[1]); goals.append(back(cut.strip(' ,'))); at = m.start(1) + max(1, len(cut)) if alone(goals[-1]) else m.end()
    if not end and (m := _BACK.search(rest)): end, shows = ending(next(g for g in m.groups() if g), quotes)
    goal = next((g for g in goals if not alone(g)), None)
    more = dict(end=end, shows=shows, goal=goal, ends_at=_ends_at(end) or _ends_at(goal), must_not=must_not, theirs=theirs + [a for a in cue if a not in theirs], ours=ours, cue=cue)
    more['also'] = [back(p) for p in free if not _heard(back(p), more, title, now)]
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
    if (owns or here or re.search(FIRM, t)) and not shares:
        for p in parts:
            if kind := _ways(p.strip(' .!?'), title if owns else '', _POLITE, here): return out(kind, **more)
    if (owns or here) and not shares and (f := _part(parts, title, owns or bool(title), here)):
        same = _SAME.match(f); end_, goal_ = more['end'], more['goal'] or None if same else more['goal'] or next((back(_CUT.sub('', p).strip(' ,')) if not _FORWHOM.search(p) else back(p) for p in free if flat(p) in f or f.rstrip('.!? ') in flat(p)), f)
        one = re.search(r"\b(?:(?:this|that|the next|the current|the) (?:[\w']+ ){0,2}?%s|dies\w* \w+|est[ea] \w+|cet(?:te)? \w+|ce \w+|quest[oa] \w+)\b" % _THING, flat(goal_ or ' . '.join(parts)))
        return out('part', **dict(more, goal=goal_, end=end_ or (one[0] if one else None), ends_at=more['ends_at'] or _ends_at(goal_), also=[a for a in more['also'] if flat(a) not in flat(goal_) and flat(goal_ or '-') not in flat(a) and not _here(a, title)]))
    if not gamey: return None
    if LEARNS.match(first) or re.search(r'\bhow (?:do i|to) play\b|\bstory of\b|\bteach me\b', t): return out('learn')
    if '?' in text and any(ASKED.match(f) or f.endswith('?') for f in firsts): return out('ask')
    return None


STARTS = ('play', 'part', 'share', 'coach', 'watch')   # these need a window and a yes; the others are ordinary messages


def told(w):
    """What the person kept for themselves, by the names of gameknow.py."""
    return list(dict.fromkeys(a for name in w['theirs'] for a in AXIS[name][1]))


_MAYBE = re.compile(r"\b(?:spielen|zocken|jugar|jouer|giocare|jogar)\b|\bhave (?:a|another) (?:go|turn|try|shot|play)\b|\b(?:the|this|my) (?:video ?|computer )?game\b|\bvideo ?games?\b|\bcoach\b|\bthen take over\b|\b(?:i'm|i am|we're|we are|i've|i have|estoy|je suis|sto|estou|ich)\b.*\b(?:playing|in|at|on|open|running|spiele|bin|jugando|en|joue|dans|giocando|jogando|em)\b|\bis (?:open|running|on)\b|\bje joue\b|\bich spiele\b|\b(?:drive|steer|fly|walk|run|explore|grind|collect|win|start|continue)\b.*\bin \w")


def maybe(text):
    """Whether it is worth finding out which games are here, which takes a while: only for words that ask for something of the kind. Every request that needs a window passes; almost every other message does not."""
    t = ' '.join(flat(QUOTED.sub(' _ ', str(text)[:LONGEST])).split()); firsts = [_OPEN.sub('', _POLITE.sub('', s, count=1)) for s in re.split(r'(?<=[.!?…;])\s+|\n+', re.sub(r'[ \t]+', ' ', flat(QUOTED.sub(' _ ', str(text)[:LONGEST])))) if s.strip()]
    if again(text) or any(PLAYS.match(f) or TAKE.search(f) or WATCHES.search(f) or COACH.search(f) or 'then take over' in f for f in firsts) or re.search(_IDO, t) and _axes(t, _IDO) or re.search(_CUE, t): return True
    return bool(_MAYBE.search(t) or any(r.match(_POLITE.sub('', p.strip(), count=1)) for f in firsts for p in re.split(r',\s+|;\s*|\s+-\s+|\s(?:and|und|y|et|e)\s', f) for _, r in _WAYS))


for _s in ('stop', 'I would like to do the gate, please stop', 'you go on. I do this', 'use the key and do not wait', 'let me', 'okay that is fine for me now enough'): heard(_s, True)   # everything that a stop needs is made ready here
