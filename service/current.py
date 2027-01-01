"""Scores and news in an ordinary message: which pages are asked, what counts as an answer, and how it is said. Shared by all systems.

A score is taken from the words of a page only (live.py), never from the model: both teams, the points, the state of the game and how far it is have to stand together. A place for the sport (sources.py) is asked first, if there is one that
lets DENBOX in, then the pages that a search finds, side by side. Pages that contradict each other are shown as that. For news the model chooses the words of the search as always; this adds when a thing was reported and when it happened."""
import datetime, pathlib, re, runpy, unicodedata
_of = lambda name: runpy.run_path(str(pathlib.Path(__file__).resolve().with_name(name)))
L, S, _E = _of('live.py'), _of('sources.py'), _of('evidence.py'); STAMP, ALIKE = _E['stamp'], _E['alike']
AGAIN = re.compile(r"\b(?:now|score|still|over|winning|leading|won|win|lost|lose|finished|final|update|left|jetzt|steht|vorbei|noch|ausgegangen|gewonnen|verloren|führt|führen|gewinnt|vorne?|ahead|who(?:['’]s| is) (?:up|down)|ging\b.*\baus|results?|ergebnis|spielstand|endstand)\b", re.I)
SURE = re.compile(r"\b(?:(?:are|r) (?:you|u) (?:\w+ )?(?:sure|certain)|how (?:do|did|can) you know(?= (?:that|this|it)\b|\W*$)|^\W*(?:really|wirklich|echt)(?=\W*$)|where did you (?:get|read|see|find) (?:that|this|it)|(?:what(?:['’]s| is) )?(?:your|the) source|is (?:that|this|it) (?:right|true|correct)|(?:bist du|sind sie) (?:\w+ )?sicher|woher (?:weißt|hast|wissen) (?:du|sie) (?:das|es)|(?:was ist )?(?:deine|die) quelle|stimmt das)\b", re.I)   # about the answer before
BY = re.compile(r"\b(?:by how (?:much|many)|how (?:close|clear|narrow)|(?:was|is) (?:it|that|the game) (?:a )?(?:\w+ )?(?:close|tight)|(?:war|ist) (?:es|das) (?:\w+ )?(?:knapp|eng|deutlich)|(?:mit|um) wie viel\w*|wie (?:hoch|knapp|deutlich))\b", re.I)   # how far apart they are
RUNNING = re.compile(r"\b(?:winning|leading|ahead|losing|right now|now|playing|on now|führt|führen|gewinnt|jetzt|gerade|wie steht)\b|\bwho(?:['’]s| is) (?:up|down)\b", re.I)
PAST = re.compile(r"\b(?:last (?:game|match|night)|did|won|lost|beat|was|were|final score|yesterday|gestern|letzte[ns]? spiel|gewonnen|verloren)\b", re.I)
NEXT = re.compile(r"\b(?:next (?:game|match)|when (?:do|does|is|are|will)|what time|nächste[ns]? spiel|wann)\b", re.I)
BACK = re.compile(r"\b(?:when (?:did|was|were)|what time (?:did|was|were)|wann (?:hat|haben|hatten?|war|waren|wurden?|ging\w*|gewann\w*|verlor\w*|spielten?)\b(?!.*\bnächste)|zuletzt)\b", re.I)   # “When did they last win?” asks for a game that was
PARTS = re.compile(r'\s+(?:and|und|but|aber|or|oder)\s+(?=(?:who|what|when|where|why|how|did|do|does|is|are|was|were|will|has|have|wer|was|wann|wo|warum|wie|hat|haben|ist|sind|spiel\w*|kommt|gibt)\b)|[;?!]\s+', re.I)
_TITLE = r"(?:championships?|titles?|trophy|trophies|rings?|crown|double|treble|meisterschaft\w*|titel|series|serie|season|league|premier league|bundesliga|liga|champions league|europa league|world series|super bowl|stanley cup|pennant|(?:nba |nhl )?finals|division|conference|playoffs)"
BESIDE = [re.compile(p, re.I) for p in (   # what the score or the time of one game does not answer
    r"\b(?:tickets?|seats?|sold out|eintrittskarten|karten|ausverkauft|(?:tv |which |what )?channel|sender|broadcast\w*|stream\w*|on tv|televis\w+|fernsehen|übertrag\w*|watch|injur\w+|verletzt\w*|line-?ups?|aufstellung|roster|referees?|umpires?|schiedsrichter\w*|attendance|zuschauer\w*|stadium|stadion|arena|venue|coach|trainer|why|warum|wieso|weshalb|highlights|record|streak|standings|tabelle|odds)\b",
    r"\b(?:how many (?:games|matches|times|wins|losses|titles)|wie viele (?:spiele|siege|niederlagen|titel)|wie oft|how often|how long|what time did\b.*\bend|wer hat (?:das|die) (?:\w+ )?tore?)\b|^\W*(?:(?:and|und)\W+)?(?:where|wo)\b",
    r"\b(?:when|how many|has|have|ever)\b.*\b(?:win|won)\b.*\bcup\b(?!\W*(?:game|match|tie|final)\b)",
    r"\b(?:win|won|wins|winning|lead|leading|gewonnen|gewinnen|gewann\w*)\b(?: (?:the|a|an|their|its|another|any|this|last|first|die|den|das|einen?|ihre\w*|letzte\w*)\b){1,3}(?: [\w'’]+)?? %s\b(?!\W*(?:\w+ )?(?:game|match|spiel|final|finale|tie|opener|partie)\b)" % _TITLE,
    r"\b(?:die|den|das|einen?|ihre\w*|letzte\w*) (?:\w+ )?%s (?:gewonnen|gewinnen|geholt)\b" % _TITLE)]
_ASKED = re.compile(r"\b(?:scores?|who (?:won|wins|is winning|lost)|win|won|lose|lost|beat|play(?:ing|s)?|result|final|when|what time|winning|leading|over|ergebnis|spielstand|wann|gewonnen|gewinnt|verloren|spielt|spielen|steht|ausgegangen)\b", re.I)
_SAME = re.compile(r"\b(?:did|won|lost|beat|was|were|scores?|results?|final|by how|gewonnen|verloren|ergebnis|spielstand|endstand|ausgegangen|war|hat|haben)\b", re.I); _NEWDAY = re.compile(r"\b(?:last|latest|now|currently|still|left|today|tonight|jetzt|noch|gerade|heute|letzte\w*|zuletzt)\b", re.I)
AFTER = re.compile(r'\b(?:what|anything|something|was|noch etwas)\b[^?.!]{0,60}?\b(?:(?<!named )(?<!look )(?<!looks )(?<!looking )(?<!called )after|since(?! when\b)|following|seit(?! wann\b| lang)|'
                   r'nach(?=\s+(?:de[mnr]|(?:ein|dies|jen|jed|sein|ihr|unser|mein|dein)e[mnr]|\d|(?:mon|diens|donners|frei|sams|sonn)tag|mittwoch|sonnabend|gestern|vorgestern|weihnacht\w*|ostern|pfingsten|neujahr|silvester|mitternacht|(?:beginn|ende|abschluss|bekanntwerden)\b|\w+(?:ende|beginn|schluss|ausbruch)\b|(?:januar|februar|märz|april|mai|juni|juli|august|september|oktober|november|dezember)\b)))\b(?=\s+\w)', re.I)   # “What happened after the announcement?” “Fähre nach Seeburg” only says where to
NEWER = re.compile(r"\b(?:any(?:thing|one)? (?:newer|more recent|more current|updates?|later)|(?:newer|more recent) (?:news|reports?|informations?|sources?|pages?|than)|(?:etwas|was|irgendwas) (?:neueres|aktuelleres)|(?:neuere|aktuellere)[nrs]?|updates?\W*$)\b|\bupdates?\W*$", re.I)
OLD = 2   # days after which a report is no news of these days
PLAIN = re.compile(r"(?i)\b(?:what|whats|is|are|was|were|has|have|the|a|an|in|on|of|to|me|tell|show|give|any|some|please|today|todays|now|right|this|morning|evening|tonight|world|new|happened|happening|going|latest|about|from|s|"
                   r"was|ist|sind|war|gibt|es|neues|neue|heute|gestern|die|der|das|den|des|aktuellen?|neu(?:e?ste|e?sten|en)|wichtigsten?|zeig|mir|uns|los|passiert|bitte|jetzt|gerade|in|im|von|vom|tag|tages|welt)\b")
MORE = {*'much long left remaining there still changed change any anything happening status they theirs them viel lange bleibt ubrig zeit neues inzwischen mittlerweile liegt liegen vorn vorne hinten ging'.split()}   # words of a question that goes on with the same game
FIRST = 4   # results of a search that are read for one score


def aware(now): return now if now.tzinfo else now.astimezone()


def bare(text, v, now):
    """Whether a short message says nothing beyond a game, its teams and its day: “and now?” goes on with the game before, “is the war over?” does not."""
    f = L['fold'](text)
    if re.search(r'\b(?:the|my|an|das|mein) update\b', f): return False
    for w in [*(L['fold'](x) for x in [*v['teams'], *v['also'], v['cup'], v['aside']]), *(w for _, _, w in L['_days'](f, now))]: f = f.replace(w, ' ') if w else f
    return not [w for w in re.findall(r"[^\W\d_]{2,}", re.sub(r"['’](?:s|re|ve|d|ll|t)\b", '', f)) if (w not in L['_STOP'] or w == 'war' and not S['german'](text)) and w not in MORE]


def when(text):
    """'past', 'next' or '': which game a question means."""
    return 'past' if BACK.search(text) else 'next' if NEXT.search(text) else 'past' if PAST.search(re.sub(r'(?i)\bwas (?=ist|sind|macht|machen|steht)', '', text)) else ''


def _played(text, last):
    """Whether “how did … play” asks for a player and not for a team."""
    m = re.search(r"(?i)\bhow (?:did|does|is|has) (?:the )?([^\W\d_][\w'’.-]*(?: [\w'’.-]+)?) (?:play|perform|do|doing|played)\b", text); return bool(m) and m[1].casefold() not in ('they', 'it', 'he', 'she') and not any(L['fold'](w) in L['FORMS'] for w in (m[1], m[1].split()[-1]))


def game(text, last=None, now=None):
    """What a message asks for, if it asks for the score or the time of a game: see _game(). What else it asks for, such as tickets or a second question, is named in `also`, and a question for nothing but that goes the ordinary way."""
    parts = [p.strip(' ?.!') for p in PARTS.split(str(text)) if p.strip(' ?.!')]; odd = [p for p in parts if any(x.search(p) for x in BESIDE) or _played(p, last)]; rest = [p for p in parts if p not in odd]
    if odd and not any(_ASKED.search(p) for p in rest): return None
    v = _game(text, last, now)
    if v is None: return None
    first, *more = [(when(p), p) for p in rest if when(p)] or [('', '')]; then = next((p for w, p in more if w != first[0]), ''); m = re.search(r'(?i)\b(?:when|wann)\b.*\b(?:last|zuletzt)\b.*?\b(win|won|beat|gewonnen|lose|lost|verloren)\b', first[1])
    return dict(v, also=[*v['also'], *odd], how='' if not m else 'lost' if m[1].casefold() in ('lose', 'lost', 'verloren') else 'won', then=[when(then), then] if then else None)   # how: “When did they last win?”; then: “… and when do they play next?”


def _game(text, last=None, now=None):
    """What a message asks for, if it asks for a game: the answer of live.wanted(), or None. last: that of the answer before, which “and now?” or “what about the Lakers?” goes on with.
    A question about teams that are all unknown here goes the ordinary way through the web."""
    now = aware(now or datetime.datetime.now()); v = L['wanted'](text, now); known = [w for w in map(L['fold'], v['teams']) if w in L['FORMS']]
    on = (last or {}).get('on') or {}; free = not (v['day'] or v['span'] or v['nth']) and on and not _NEWDAY.search(text) and not NEXT.search(text) and not RUNNING.search(text)
    kept = dict(day=datetime.date.fromisoformat(on['day']) if on.get('day') else None, span=on.get('span'), nth=on.get('nth', 0)) if free else {}   # “By how much?” is asked about the same day
    same = lambda: dict(last, **{**{k: v[k] for k in ('day', 'span', 'nth', 'also', 'beside', 'part')}, **(kept if _SAME.search(text) else {})}, **({'cup': v['cup']} if v['cup'] else {}))
    if L['about'](text):
        if known and (any(w not in L['TOWNS'] for w in known) or len(known) > 1 or v['league'] or v['cup'] or re.search(r'(?i)\b(?:game|match|scores?|playing|quarter|inning|spiel\w*)\b', text)): return v
        return same() if not v['teams'] and last and len(text) < 120 and bare(text, v, now) else None
    if last and len(text) < 120 and (m := SURE.search(text) or BY.search(text)) and bare(text[:m.start()] + ' ' + text[m.end():], v, now) and not v['teams']: return dict(same(), **kept)
    if last and len(text) < 120 and bare(text, v, now):
        if v['teams']: return dict(v, **kept) if known and re.match(r'(?i)\W*(?:and|what about|how about|und|was ist mit)\b', text) else None
        if AGAIN.search(text) or any(v[k] for k in ('day', 'span', 'nth', 'part')): return same()
    return None


def news(text):
    """'news', 'news de' or ''."""
    v = S['topic'](text); return v if v.startswith('news') else ''


# ---- whether what is asked can change, or is a lasting fact. When this is not clear, it can change: a date too many is no harm, a date that is missing is
_NOWISH = re.compile(r"\b(?:now|still|yet|again|any ?more|any longer|currently|current(?! (?:in|of|through|is|flows?)\b)|latest|newest|newer|recent|recently|today|tonight|tomorrow|these days|at the moment|so far|upcoming|this (?:week|weekend|month|year|season|morning|evening)|next (?:week|month|year|season)|jetzt|gerade(?! (?:zahl|linie))|noch|wieder|schon|aktuell\w*|derzeit\w*|zurzeit|zur zeit|momentan|mittlerweile|inzwischen|heute|gestern|neuest\w*|neueres|neuere|dies\w+ (?:woche|monat|jahr)|nachst\w+ (?:woche|monat|jahr))\b")
_STATE = re.compile(r"\b(?:open|opens|closed?|closes|shut|running|runs?|operating|working|available|allowed|permitted|legal|illegal|banned|valid|in force|cancell?ed|delayed|stopped|halted|blocked|broken|repaired|strikes?|protests?|prices?|costs?|expensive|cheap\w*|fees?|fares?|tickets?|wages?|salary|rent|tax(?:es)?|rates?|inflation|unemployment|wait(?:ing)?|queue|delay|line|level|tide|pollution|population|inhabitants|people live|employees|members|followers|users|customers|staff|stock|vacanc\w+|jobs|scheme|policy|refunds?|opening|hours|"
                    r"geoffnet|offen|offnet|schlies+t|geschlossen|gesperrt|zu(?=\W*$)|fahrt|fahren|verkehrt|lauft|verfugbar|erlaubt|verboten|darf|durfen|gultig|ausgefallen|abgesagt|verspatet|kaputt|repariert|\w*streik\w*|preise?|kostet|kosten|kostenlos|teuer|gebuhr\w*|eintritt|karten|tickets?|lohn|gehalt|miete|steuer\w*|zins\w*|inflation|arbeitslos\w*|wartezeit|warteschlange|pegel|wasserstand|einwohner|mitglieder|mitarbeiter|kunden|stau)\b|\bfall(?:t|en) .*\baus\b")
_EVENT = r"(?:\w*fires?|blazes?|\w*floods?|flooding|storms?|hurricanes?|typhoons?|tornado(?:es)?|\w*quakes?|eruptions?|landslides?|avalanches?|smoke|smog|snow|outbreaks?|epidemics?|pandemics?|infections?|cases|incidence|\w*spills?|leaks?|death toll|casualties|victims|walk-?outs?|war|fighting|siege|bans?|blackouts?|outages?|traffic|late|suspended|" \
         r"feuer\w*|\w*brande?s?|\w*brandgefahr|hochwasser\w*|\w*flut\w*|\w*sturm|orkan|erdbeben|lawinen?\w*|rauch|schnee\w*|\w*ausbruch|inzidenz|infektion\w*|opferzahl|krieg|sperrung|gesperrt|dicht|stromausfall|verspatet\w*)"   # what happens somewhere and is over some day
_THISONE = re.compile(r"\b(?:the|this|these|those|der|die|das|dem|den|des|diese\w*) (?:[\w-]+ ){0,2}?%s\b" % _EVENT); _SOME = re.compile(r"\b%s\b" % _EVENT)
_LEVEL = re.compile(r"^how (?:high|deep|low) (?:is|are) the (?:\w+ )?(?:river|water|rhine|elbe|danube|thames|lake|tide)\b.*\b(?:in|at|near)\b|^wie (?:hoch|tief) (?:ist|steht|sind) (?:der|die|das) (?:rhein|elbe|donau|main|oder|mosel|neckar|weser|fluss|wasser)\b|^(?:who (?:was|is) the last|wer (?:war|ist) d\w+ letzte) (?!\w+ to\b)|^how (?:hot|cold) is (?!.*\b(?:sun|moon|earth|core|lava|space|venus|mars|mercury|pluto|fire|star)\b)")
_OFFICE = re.compile(r"\b(?:apply|register|renew|visas?|passports?|book|buy|get (?:to|from|in|into|tickets?)|contact|reach|cancel|pay|tax|tickets?|appointments?|licen[cs]e|permits?|claim|subscribe|return|vote|refund|complain|activate|deliver\w*|enroll?|sign up|join|report|beantrag\w*|\w*meld\w*|kundig\w*|buche?n?|kaufe?n?|bezahl\w*|komme (?:ich|man)|erreich\w*|verlanger\w*|reklamier\w*|\w*ausweis\w*|visum|pass|\w*ticket\w*|termine?|antrag|wahle?n?)\b")
_ORIGIN = re.compile(r"\b(?:who|when|where|wer|wann|wo|(?:what|which|in welchem) (?:year|century|jahr|jahrhundert))\b.*\b(?:born|died|buried|invent(?:ed|or)?|discover(?:ed)?|wrote|written|paint(?:ed)?|compos(?:ed|er)|founded|built|directed|designed|sculpted|coined|first|signed|independen\w+|entwickelt|geboren|starb|gestorben|begraben|erfand\w*|erfunden|entdeckt\w*|schrieb\w*|geschrieben|malte\w*|gemalt|komponiert\w*|grundete\w*|gegrundet|baute\w*|gebaut|erbaut|entworfen|gedreht|erste[rn]?|unabhangig)\b")
_NATURE = r"planets?|continents?|oceans?|rivers?|mountains?|lakes?|deserts?|islands?|animals?|birds?|mammals?|elements?|metals?|bones?|organs?|planeten?|planet|kontinente?|ozeane?|fluss?e?|berge?|seen|wusten?|inseln?|tiere?|elemente?|metalle?|knochen|organe?"
_PARTS = _NATURE + r"|teeth|legs|arms|eyes|letters|days|weeks|hours|minutes|seconds|sides|strings|keys|hearts?|chromosomes|grams?|ounces|pounds|cups?|teaspoons|kilometers|miles|zahne|beine|augen|buchstaben|tage|wochen|stunden|minuten|sekunden|seiten|saiten|herzen"
_TRAIT = r"(?:\w+ )?(?:capital|difference|meaning|definition|origin|etymology|formula|symbol|boiling|melting|freezing|density|mass|atomic|square root|plural|opposite|synonym|translation|abbreviation|distance|height|length|depth|area|diameter|plot|moral|author|official language|purpose|function|past tense|chemical|speed of|point of|rule of|name of|law of|theory|theorem|principle|hauptstadt|unterschied|gegenteil|mehrzahl|plural|formel|bedeutung|sinn|siedepunkt|schmelzpunkt|satz des|gesetz der|lange|hohe|tiefe|flache|entfernung|handlung|inhalt|erfinder\w*|ursprung|herkunft|story (?:of|behind)|words? for|steps (?:for|to|of)|recipe for|rezept fur|inventor|history of|geschichte (?:der|des|von)|(?:smallest|deepest|tiefste|kleinste) \w+ (?:in|of|im|der|des))\b"
_IS = r"^(?:what|which)(?:'?s| is| are| was| were) "
_LASTING = [re.compile(p) for p in (   # the first seven ask what a thing is or a word means
    _IS + r"an? (?!(?:good|fair|typical|average|normal|day|single|return)\b)(?!.*\b(?:price|cost|rate|ticket|worth)\b)", _IS + r"(?!the\b|this\b|that\b|it\b|there\b|new\b|on\b|up\b|happening\b|going\b|open\b)[\w-]+(?: [\w-]+)?(?: (?:of|in) [\w-]+)?$",
    _IS + r"the " + _TRAIT, r"^(?:the |der |die |das )?" + _TRAIT, r"\bdifference between\b|\bunterschied zwischen\b", r"\b(?:does|do|did) .*\b(?:mean|stand for)\b|\bmeaning of\b|^was (?:bedeutet|bedeuten|heis+t|versteht man)\b|^wofur steht\b|^wie nennt man\b", r"^was (?:ist|sind) (?:ein|eine|einen|(?:der|die|das) " + _TRAIT + ")",
    r"^(?:explain|define|describe|translate|convert|tell me (?:how|why|about how))\b|^(?:erklare?|beschreibe?|definiere?|ubersetze?)\b|\b(?:das|mir|es) erklaren$|^(?:name|list|nenne?|was sind) (?:the|die|der|das|mir die|mir das|mir den) .*\b(?:smallest|largest|biggest|longest|parts|types|\w+ste[nrs]?|nachbarlander|teile|arten)\b", r"^what (?:causes?|happens (?:if|when)|makes)\b|^was passiert,? wenn\b|^(?:wodurch|woraus|woher kommt)\b", r"^(?:what|which) (?:language|colou?r|shape|continent|ocean|sea)\b|^welche (?:sprache|farbe|form)\b|^welche[rsn]? (?:kontinent|ozean|meer)\b",
    r"^(?:what|which|welche\w*|was)\b.*\b(?:%s)\b" % _NATURE, r"^(?:the |der |die |das )?\w+(?:est|ste[rsn]?) (?:%s)\b" % _NATURE, r"\b(?:%s)\b.*\b(?:flows?|borders?|flies+t|mundet|entspringt|grenzt)\b|\b(?:flows?|borders?|flies+t|mundet|entspringt|grenzt)\b" % _NATURE,
    r"^who (?:was|were) (?!.*\b(?:arrested|hurt|killed|injured|elected|appointed|responsible|there|involved|driving|on board|shot|fired)\b)|^wer (?:war|waren) (?!.*\b(?:schuld|dabei|beteiligt|verletzt|an bord|verantwortlich)\b)",
    r"^how (?:tall|high|long|deep|wide|far|big|large|heavy|fast|thick|hot|cold)\b(?! is it\b)", r"^wie (?:hoch|tief|weit|lang|lange|breit|schwer|schnell|gros+|heis+|kalt|dick)\b(?! ist es\b)", r"^how old (?:is|are) .*\b(?:earth|universe|sun|moon|pyramids?|world)\b|^wie alt (?:wird|werden) (?:ein|eine)\b|^wie alt (?:ist|sind) .*\b(?:erde|universum|weltall|sonne|mond|pyramiden?)\b",
    r"^how many (?:%s)\b|^how many [\w ]+ (?:in|per|does|has|make) an?\b|^how many [\w ]+ (?:are|is) (?:there )?in an?\b" % _PARTS, r"^wie viele (?:%s)\b|^wie viele [\w ]+ (?:hat|haben|sind) (?:ein|eine|einem|einer|der mensch)\b|^wie viel \w+ (?:sind|ist|hat) (?:ein|eine|einem)\b" % _PARTS, r"^how much (?:does|do) .*\b(?:weigh|hold|contain)\b|^wie viel (?:wiegt|wiegen|fas+t)\b",
    r"^how (?:do|does|can|could|to|should|would|did|is|are)\b", r"^wie (?:funktionier|entsteh|kocht|koch|mach|back|entfern|reinig|schreib|spricht|berechne|repari|wasch|wechsel|bind|pflanz|schneid|lern|heis+t|heis+en|nennt)\w*|^wie \w+ (?:ich|man|wir)\b|^wie (?:wird|werden)\b",
    r"^was (?:frisst|fressen) |^was war(?:en)? (?:der|die|das) \w+$", r"^was (?:ist|sind) (?!los\b|neu\b|neues\b|passiert\b|kaputt\b|geschehen\b|offen\b|das\b)[\w-]+$", r"^(?:why|warum|wieso|weshalb)\b")]
_ASKS = re.compile(r'(?:and |und )?(?:how|why|what|which|who|when|wie|warum|was|wer|wann|welche\w*)\b')
_KIND = re.compile(r"^(?:(?:is|are|was|were) an? [\w -]+|(?:is|are|can|do|does|have|did|could) (?!the\b|there\b|this\b|that\b|these\b|those\b|it\b|they\b|he\b|she\b|we\b|you\b|i\b|my\b|your\b|our\b|his\b|her\b|their\b|any\b|a\b|an\b)[\w -]+|is it (?:safe|possible|true|ok|okay|healthy|bad|normal|dangerous|better) (?:to|that|for)\b[\w -]*|(?:ist|hat|kann) (?:ein|eine) [\w -]+|(?:sind|konnen|haben|fressen|leben|legen) (?!die\b|sie\b|wir\b|alle\b|ihr\b|noch\b)[\w -]+)$")   # “Are whales mammals?”
_STILL = re.compile(r"\b(?:the(?! (?:same|sun|earth|moon|sea|air|dark|end|body|world)\b)|this|that|it|they|he|she|we|there|here)\b"); _ANYONE = re.compile(r"^(?:how|why|can|could|do|does|is|are|will|would) (?:\w+ )?an? [\w ,-]+$|^(?:wie|warum|kann|ist|hat) \w* ?(?:ein|eine|einen) [\w ,-]+$"); _RULES = re.compile(r"\b(?:scheme|program(?:me)?|policy|contract|grant|rules?|\w*ordnung|refunds?|visas?|passports?|tickets?|licen[cs]es?|permits?|tax(?:es)?|benefits?|today|now|still|jetzt|noch|heute|antrag|visum|steuer\w*|zuschuss|forderung)\b")   # “Can an open fracture get infected?”
_WHERE = re.compile(r"^where (?:is|are|was|were|do|does)\b|^wo (?:ist|sind|liegt|liegen|befindet|entspringt|mundet|lebt|leben|wachst|wachsen)\b"); _LIES = re.compile(r"\b(?:lies|lie|located|situated|borders|flows|rises in|in the (?:north|south|east|west)\w*|(?:is|are) an? .{0,40}\bin|liegt|liegen|befindet sich|grenzt|entspringt|mundet|im (?:norden|suden|osten|westen))\b")
_MOVES = re.compile(r"\b(?:ferry|ship|boat|bus|train|plane|exhibition|exhibit|festival|concert|meeting|match|party|event|conference|president|minister|mayor|fahre|schiff|zug|ausstellung|messe|konzert|treffen|fest|festival|veranstaltung)\b")
_FRESH = re.compile(r"\b(?:until further notice|currently|at the moment|as of|this (?:week|month|year)|yesterday|today|tomorrow|last (?:week|night|month)|bis auf weiteres|derzeit|zurzeit|momentan|aktuell|heute|gestern|morgen|(?:on|am) (?:%s))\b" % '|'.join(d for d in L['DAYS'] if len(d) > 4))
_OPENING = re.compile(r"^(?:\W|\b(?:hey|hi|hello|hallo|ok|okay|so|and|und|also|please|bitte|btw|quick question|do you know|does anyone know|can you tell me|could you tell me|tell me|i wonder|i'd like to know|weisst du|kannst du mir sagen|sag mal|sag mir|mal|eigentlich|denn)\b)+")
_LITTLE = {*'what when where which who whom whose why how that this these those they them their there then than have has had was were been being is are did does will would could should about from with into and but the its his her him she you your our any some more since true thing things warum wann wer wie was wo wieso welche welcher welches dass das der die den dem des ein eine einen ist sind war waren hat haben wird werden und oder aber denn seit wahr stimmt ihn ihm sie ihr dann dort davon dazu'.split()}


def empty(text): return not [w for w in re.findall(r'[^\W\d_]{3,}', L['fold'](text)) if w not in _LITTLE]   # “Since when?”


def lasting(asked, quotes=(), year=9999, whole=True):
    """Whether a question asks for a fact that stays as it is, so that the day of its page says nothing: who wrote a book, how high a mountain is, what a word means. asked: the message, or several, the newest last; quotes: the words of the pages that answer it."""
    asked = [asked] if isinstance(asked, str) else list(asked); text = next((t for t in reversed(asked) if not empty(t)), asked[-1] if asked else ''); now = L['fold'](' '.join(asked[-1:])); said = L['fold'](' '.join(quotes))
    if whole and len(parts := [p for p in re.split(r'\s+[–—-]\s+|[,;:]\s+|(?<=[.!])\s+', text.strip()) if p.strip()]) > 1:   # “In chess, how does the king move?”: the question itself can stand behind something. What comes before must not be about now
        return lasting(text, quotes, year, False) or not _NOWISH.search(L['fold'](text)) and not _STATE.search(L['fold'](parts[0])) and not _RULES.search(L['fold'](text)) and not re.search(r'(?<=[a-z,] )[A-Z][a-z]', parts[0] + ' ' + parts[-1][1:] if not S['german'](text) else '') and bool(_ASKS.match(L['fold'](parts[-1]))) and lasting(parts[-1], quotes, year, False)
    q = ' '.join(_OPENING.sub('', L['fold'](re.split(r'(?<=[?.!])\s+(?=\w)', text.strip())[0])).split()).strip(' ?.!…'); raw = ' '.join(text.split())
    q = re.sub(r' (?:again|nochmal|noch ?mal|noch gleich|doch gleich|eigentlich)$', '', re.sub(r'^(was \w+) (?:eigentlich|denn|genau) ', r'\1 ', q)); named = bool(re.search(r'(?<=[a-z,] )[A-Z][a-z]', re.sub(r"\bI\b|\b(?:English|Spanish|French|German|Italian|Japanese|Chinese|Latin|Greek|Russian)\b", '', raw))); de = S['german'](text) or bool(re.match(r'(?:wie|was|wer|wo|wann|warum|ist|sind|hat|haben|konnen|kann|welche\w*)\b', q))
    if _ANYONE.search(q) and not _RULES.search(q) and (de or not named): return True
    if _NOWISH.search(q) or re.sub(r'\W*again\W*$', '', now) == now and _NOWISH.search(now): return False
    years = [int(y) for y in re.findall(r'(?<![\d.,$€£])(1\d{3}|20\d\d|(?<=jahr )\d{3}|(?<=jahre )\d{3}|(?<=ad )\d{3}|\d{3}(?= (?:ad|bc|n\. chr|v\. chr)))(?![\d%]|[.,]\d)', said)]; old = [y for y in years if y < year - 2]
    if re.search(r'\b(?:was|were|did|happened|passierte|geschah|year|century|wann|wurden?|war|waren|jahr|jahrhundert)\b', q) and (old and len(old) == len(years) or re.search(r'\b(?:1\d{3}|20\d\d)\b', q) and all(int(y) < year - 2 for y in re.findall(r'\b(?:1\d{3}|20\d\d)\b', q))): return True   # what happened long ago, by the page's own words
    if _ORIGIN.search(q): return True
    if _FRESH.search(said) or _LEVEL.search(q): return False
    if _THISONE.search(e := re.sub(r'\bwar\b', '', q) if de else q) or _SOME.search(e) and (re.search(r'\b(?:in|am|bei|um|an der)\b', e) if de else named): return False   # “How big is the fire in Los Angeles?”
    if any(p.search(q) for p in _LASTING[:7]) and not _RULES.search(q) and not re.search(r'[$€£]\s?\d|\d\s?(?:€|euros?|dollars?|percent|prozent)\b', said): return True   # what a word means
    if _STATE.search(q) and not re.match(r'(?:how (?:do|can|to|should) |wie \w+ (?:ich|man)\b)', q): return False
    if re.match(r'how (?:do|can|to|should|could)|wie \w+ (?:ich|man|wir)\b', q): return not _OFFICE.search(q) and (de or not named)
    if _KIND.search(q): return de or q.split()[0] in ('fressen', 'leben', 'legen') or not named
    if not de and not _STATE.search(q) and not _OFFICE.search(q) and not _RULES.search(q + ' ' + said) and not _STATE.search(said) and not _STILL.search(q + ' ' + said) and not named and quotes and not re.search(r'[$€£]\s?\d|\b(?:police|officials|residents|visitors|passengers|council|government|court|\w+ed (?:on|by|over)|have|has)\b|(?<=[a-z,] )(?!I\b)[A-Z]', said + ' ' + ' '.join(quotes)): return True   # nothing in the question or on the page is one certain thing: “Milk with lemon juice makes a good substitute”
    if _WHERE.search(q): return bool(_LIES.search(said)) and not _MOVES.search(q)
    if re.match(r'(?:which|what|who|was|wer|welche\w*) (?:is|are|ist|sind|war) (?:\w+er|more \w+|zuerst da),? .* (?:or|oder) ', q): return not re.search(r'[$€£]\s?\d|\d\s?(?:€|euros?|dollars?)\b', said)   # “Which is bigger, Borneo or Madagascar?”
    if any(p.search(q) for p in _LASTING): return not re.search(r'[$€£]\s?\d|\d\s?(?:€|euros?|dollars?)\b', said) and not (re.match(r'(?:why|warum|wieso|weshalb)\b', q) and re.search(r'\w+ing\b', q) and named)
    return False


def general(text): return len(re.findall(r'\w+', PLAIN.sub(lambda m: m[0] if m[0].casefold() == 'war' and not S['german'](text) and not re.search(r'(?i)\bwas war\b', text) else ' ', S['NEWS'].sub(' ', text)))) == 0   # the news as such, not those about one thing


class Score:
    """One question for a game. t: the Turn."""
    def __init__(self, t, asked): self.t, self.asked, self.read, self.closed, self.had, self.own = t, asked, [], [], {}, set(); self.de = S['german'](t.text)   # read: [(name of the site, address, page, answer)], in the order in which they were asked for

    now = property(lambda s: aware(s.t.clock()))
    want = property(lambda s: '' if (w := next((w for p in PARTS.split(s.t.text) if (w := when(p))), '')) == 'past' and s.asked['day'] and s.asked['day'] >= s.now.date() else w)

    def say(self, en, de): return de if self.de else en

    def words(self):
        a = self.asked; day = a['day'] and '%s %d %d' % (a['day'].strftime('%B'), a['day'].day, a['day'].year)
        if a.get('span'): x, y = map(datetime.date.fromisoformat, a['span']); day = str(x.year) if (y - x).days > 300 else ' '.join(dict.fromkeys((x.strftime('%B'), y.strftime('%B')))) + ' %d' % y.year
        return ' '.join(filter(None, (' '.join(a['teams']), a['aside'], L['LEAGUES'].get(a['league'], ''), a.get('cup', ''), 'game %d' % a['nth'] if a.get('nth') else '', *a.get('beside', ()), *(('next game', day) if self.want == 'next' else ('final score', day or 'last game') if self.want == 'past' else ('score', day or 'today')))))

    def ours(self):
        """The words of words() that this program vouches for: its own (the league, “final score”, the day) and those that the person typed. A team, a place or a word beside it that they did not type is not among them."""
        a, ws = self.asked, lambda t: set(re.findall(r'\w+', unicodedata.normalize('NFKC', str(t)).casefold()))
        return ws(self.words()) - ws(' '.join(map(str, [*a['teams'], a['aside'], a.get('cup', ''), *a.get('beside', ())]))) | ws(' '.join(self.t.st['said']))

    def judge(self, page, zone=''): return L['score'](page['text'], self.asked, self.now, zone or S['zone'](page['url']), page['title'], page['url'], self.want, self.de)

    def look(self, addresses, zone=''):
        """Reads pages side by side. The first one that shows the game is shown to the person at once, while the others are still awaited; which one the answer is taken from does not depend on that. Returns the rows that are new."""
        t = self.t; new = []
        t.show('observing', self.say('Opening ', 'Öffne ') + ', '.join(dict.fromkeys(t.pages.host(a) for a in addresses)))
        def seen(page):
            if isinstance(page, Exception): return
            v = self.had[page['url']] = self.judge(page, zone); g = v['game']
            if v['state'] == 'found' and L['fits'](g, self.want) and not t.early:
                t.early = [dict(id='first', name=' and '.join(g['teams']), what='status', value=self.value(g), quote=' / '.join(dict.fromkeys(g['quotes']))[:600], at=page['at'], private=False, title=page['title'][:120], url=page['url'])]
                t.show('observing', self.say('Checking other pages', 'Prüfe weitere Seiten'))
        for a, page in t.brought(addresses, seen, True).items():
            if isinstance(page, Exception): t.st['done'].append('opened %s: %s' % (t.pages.host(a), str(page)[:200])); t.fails[t.pages.host(a)] = t.plain(page); continue
            if page['url'] not in [r[1] for r in self.read]: new.append((t.pages.host(page['url']), page['url'], page, self.had.get(page['url']) or self.judge(page, zone)))
        self.read += new; return new

    def places(self):
        """The places of the sport, if they let DENBOX in now."""
        t = self.t; topic = S['topic'](t.text, self.asked['leagues'])
        if not t.robots or topic not in S['PLACES']: return
        some, self.closed = S['places'](topic, t.robots, self.now)
        t.leave.takes([p['url'] for p in some]); t.leave.together(t.pages, [p['url'] for p in some])
        for p in some:
            new = self.look([p['url']], p['zone']); self.own |= {r[1] for r in new}
            if new and (e := S['earlier'](new[-1][1])) and not self.found(): t.leave.knows(e, 'result'); self.own |= {r[1] for r in self.look([e], p['zone'])}   # from the page that the site really showed

    def search(self):
        t = self.t; words = t.private(self.words()); t.show('observing', self.say('Searching for “%s”', 'Suche nach „%s“') % words)
        got = t.leave.search(t.pages, words, self.ours()); had = {u for _, u, _, _ in self.read}
        free = [r['url'] for r in got if t.leave.addresses.get(r['url']) and r['url'] not in had and not S['barred'](r['url']) and 'wikipedia.org' not in t.pages.host(r['url'])][:FIRST]
        if free: self.look(free)

    def found(self): return [r for r in self.read if r[3]['state'] == 'found' and L['fits'](r[3]['game'], self.want)]

    def enough(self):
        """Whether what was read answers the question. Who asks what is running now is not served by a game of another day: another page may show it."""
        some = self.found()
        return bool(some) and (not RUNNING.search(self.t.text) or self.want == 'next' or bool(self.asked['day'] or self.asked.get('span')) or any(L['running'](r[3]['game']) or r[3]['game']['day'] == self.now.date().isoformat() for r in some)) and not any(r[3]['doubt'] and self.want != 'next' for r in self.read)

    def go(self):
        """The state of the turn."""
        t = self.t; a = self.asked; keep = dict(a, day=None, span=None, nth=0, also=[], beside=[], part='', how='', then=None, on=dict(day=a['day'].isoformat() if a['day'] else None, span=a.get('span'), nth=a.get('nth') or 0) if a['day'] or a.get('span') or a.get('nth') else None); t.st['game'] = keep; sent = (self.words(), 'These words go to %s, and pages that it finds are opened.' % t.pages.where)
        for name, step in (('look for the score', self.places), ('search for the score', self.search)):
            if self.enough(): break
            _, why = t.tried(name, step, sent)
            if why and not self.found():
                if why not in ('offline', 'the owner did not want the web used'): t.st['open'].append(why.rstrip('.'))
                else: return t.closed([dict(text=self.say('I did not look up the score%s.' % (', because there is no internet connection' if why == 'offline' else ''), 'Ich habe den Spielstand nicht nachgesehen%s.' % (', weil keine Internetverbindung besteht' if why == 'offline' else '')), facts=[])])
        both = [r for r in self.read if r[3]['state'] == 'which']
        if both and not self.found():   # “New York” can be several teams, and more than one of them plays
            t.show('awaiting', 'Waiting for you'); said = t.ask('question', title=self.say('Which team do you mean?', 'Welche Mannschaft ist gemeint?'), choices=both[0][3]['choices'][:4])
            if not said: t.st['open'].append(self.say('which team is meant', 'welche Mannschaft gemeint ist')); return t.closed([dict(text=L['told'](both[0][3], self.now, self.de), facts=[])])
            t.st['said'].append(said); t.leave.says(said); self.asked = dict(self.asked, teams=[said, *self.asked['teams'][1:]]); t.st['game'] = dict(keep, teams=self.asked['teams'])
            self.read = [(n, u, p, self.judge(p)) for n, u, p, _ in self.read]
        return self.answer()

    def value(self, g): return L['_brief'](g) + (', ' + L['_named'](datetime.date.fromisoformat(g['day']), self.now.date()) if g['day'] and g['state'] in ('final', 'off') else '')

    def fact(self, row, g=None):
        name, url, page, v = row; g = g or v['game']; day = g['day'] or L['running'](g) and self.now.date().isoformat()
        if day: self.t.st.setdefault('days', {})[url] = dict(state='dated', reported=dict(day=day, time='', zone='', at=''), updated=None)   # for an answer that is written from this one later
        quotes = ' / '.join(dict.fromkeys(g['quotes']))[:600]
        return self.t.facts.add('general', ' and '.join(g['teams']), 'status', self.value(g), quotes, dict(ref='', title=page['title'][:120], url=url, rendered=page.get('rendered', False)), page['at'], self.t.st['rev'])

    def tell(self, g): return L['told'](dict(state='found', game=g, why=''), self.now, self.de)

    def chosen(self):
        """(the pages that show the game that is meant, the best one first; the other game of the same two teams on that day, or None). The game is chosen over all pages before any two are compared."""
        rank = lambda g: L['rank'](g, self.want, self.now); some = self.found()
        if not some: return [], None
        top = min(some, key=lambda r: rank(r[3]['game'])); a = top[3]['game']; alike = lambda g: L['_pair'](a, g) and a['day'] == g['day']; whole = lambda r: [g for g in (r[3]['game'], *r[3]['others']) if alike(g) and not g['missing'] and L['fits'](g, self.want)]
        rows = [r for r in some if alike(r[3]['game'])]; two = next((r for r in rows if len(whole(r)) > 1), None)
        if not two: return rows, None
        x, y = whole(two)[:2]; x, y = (y, x) if x['nth'] and y['nth'] and y['nth'] < x['nth'] and not self.asked.get('nth') else (x, y)   # two games on one day: a page that shows both settles which is which
        like = lambda g, h: L['_newer'](g, h) == 'same'; two = (*two[:3], dict(two[3], game=x))
        return [two, *(r for r in rows if r[1] != two[1] and not like(r[3]['game'], y) and L['_newer'](r[3]['game'], x) != 'clash')], y

    def answer(self):
        t, now, say = self.t, self.now, self.say; t.show('verifying', say('Checking the score against its page', 'Prüfe den Spielstand an seiner Seite')); t.early = []; t.remark(S['limits'](list(dict.fromkeys(r[0] for r in self.read)), self.closed, self.de))
        for w in self.asked.get('also', ()): t.st['open'].append(say('“%s”, which I did not look up', '„%s“, das habe ich nicht nachgesehen') % w)
        some, second = self.chosen(); v = L['compare']([(r[0], r[3]) for r in some], self.de)
        if v['state'] == 'clash':
            t.st['open'].append(say('which of the two is right', 'was davon stimmt')); return t.closed([dict(text=v['words'], facts=[self.fact(r) for r in some])])
        if v['best'] is None: return t.closed(self.without())
        row = some[v['best']]; g = row[3]['game']; out = []; k = self.fact(row); run = L['running'](g); alone = self.asked['day'] or self.asked.get('span')
        if row[3]['assumed']: t.remark(say('I took “%s” for %s.', 'Ich habe „%s“ als %s verstanden.') % (self.asked['teams'][0], row[3]['assumed']))
        odd = None if run else next(((r, x) for r in self.read if (x := r[3]['live']) and L['_pair'](g, x) and g['day'] == x['day'] and g['league'] != 'mlb' and not L['alike'](g, x)), None)
        if odd:   # this game over on one page, and running with more points on another
            t.st['open'].append(say('which of the two is right', 'was davon stimmt')); return t.closed([dict(text=say('%s and %s contradict each other: %s, and %s.', '%s und %s widersprechen sich: %s, und %s.') % (row[0], odd[0][0], L['_brief'](g, self.de), L['_brief'](odd[1], self.de)), facts=[k, self.fact(*odd)])])
        other = None if run or self.want == 'next' or alone else max(((r, x) for r in self.read if (x := r[3]['live']) and not L['alike'](g, x)), key=lambda y: (*L['_far'](y[1]), sum(y[1]['points'])), default=None)
        doubt = None if run or self.want == 'next' or alone or other else next(((r, x) for r in self.read for x in [r[3]['doubt'] or r[3]['state'] == 'unclear' and r[3]['game']] if x and x['state'] in ('live', 'half-time') and x['quotes'] and 'its day' not in x['missing'] and L['running'](x) and not L['alike'](g, x)), None)
        over = next((r for r in self.read if run and r[3]['state'] == 'unclear' and (x := r[3]['game']) and x['state'] == 'final' and not x['aside'] and x['missing'] == ['its day'] and L['alike'](x, g)), None)   # a final score without its day beside a game that runs: it can be the end of this one, or an older game
        if not run and not doubt and not other and RUNNING.search(t.text) and self.want != 'next': out.append(dict(text=say('No game of theirs is running on the pages I read.', 'Auf den gelesenen Seiten läuft gerade kein Spiel von ihnen.'), facts=[]))
        if run and self.want == 'past': out.append(dict(text=say('This game is not over yet.', 'Dieses Spiel ist noch nicht vorbei.'), facts=[]))
        for x in self.namesakes(g): out.append(dict(text=say('More than one team is called “%s”. ', 'Mehrere Mannschaften heißen „%s“. ') % self.asked['teams'][0] * (len(out) == 0) + self.tell(x[1]), facts=[self.fact(*x)]))
        out.append(dict(text=self.tell(g), facts=[k]))
        if BY.search(t.text) and g['points'] and g['state'] in ('final', 'live', 'half-time'):
            n = abs(g['points'][0] - g['points'][1]); goals = g['league'] not in ('nba', 'nfl', 'mlb'); one = ('goal', 'Tor', 'Tore') if goals else ('run', 'Run', 'Runs') if g['league'] == 'mlb' else ('point', 'Punkt', 'Punkte')
            out.append(dict(text=say('The difference is %d %s.' % (n, one[0] + 's' * (n != 1)), 'Der Unterschied: %d %s.' % (n, one[1 + (n != 1)])), facts=[k]))
        if SURE.search(t.text) and not run: out.append(dict(text=say('I looked again now, at %s. This is what %s shows.', 'Ich habe jetzt, um %s, noch einmal nachgesehen. So steht es auf %s.') % (datetime.datetime.fromtimestamp(row[2]['at']).strftime('%H:%M Uhr') if self.de else STAMP(row[2]['at']), row[0]), facts=[k]))
        if over:
            t.st['open'].append(say('whether this game is over by now', 'ob dieses Spiel inzwischen vorbei ist'))
            out.append(dict(text=say('%s shows a final score of these two without its day: %s. That can be the end of this game or an older one.', '%s zeigt einen Endstand dieser beiden ohne den Tag: %s. Das kann das Ende dieses Spiels sein oder ein älteres.') % (over[0], L['_brief'](over[3]['game'], self.de)), facts=[self.fact(over)]))
        if self.late(g): out.append(dict(text=say('They may have played again since then.', 'Sie können seitdem wieder gespielt haben.'), facts=[])); t.st['open'].append(say('whether this was their last game', 'ob das ihr letztes Spiel war'))
        if (how := self.asked.get('how')) and g['state'] == 'final' and self.ended(g) != how:   # “When did they last win?”, and the last game was lost
            x = max(((r, x) for r in self.read for x in r[3]['others'] if x['state'] == 'final' and x['day'] and not x['missing'] and not x['aside'] and self.ended(x) == how), key=lambda y: y[1]['day'], default=None)
            if x: out.append(dict(text=(say('The last one they won on the pages I read: ', 'Das letzte gewonnene auf den gelesenen Seiten: ') if how == 'won' else say('The last one they lost on the pages I read: ', 'Das letzte verlorene auf den gelesenen Seiten: ')) + self.tell(x[1]), facts=[self.fact(*x)]))
            else: t.st['open'].append(say('when they last %s' % how, 'wann sie zuletzt %s haben' % ('gewonnen' if how == 'won' else 'verloren')))
        if then := self.asked.get('then'):   # “… and when do they play next?”
            got = [(r, v2['game']) for r in self.read for v2 in [L['score'](r[2]['text'], dict(self.asked, day=None, span=None, nth=0), now, S['zone'](r[1]), r[2]['title'], r[1], then[0], self.de)] if v2['state'] == 'found' and L['fits'](v2['game'], then[0]) and v2['game']['day']]
            if got: r, x = min(got, key=lambda y: L['rank'](y[1], then[0], now)); out.append(dict(text=self.tell(x), facts=[self.fact(r, x)]))
            else: t.st['open'].append(say('“%s”, which the pages I read do not say', '„%s“, das sagen die gelesenen Seiten nicht') % then[1])
        if second: out.append(dict(text=say('They played each other twice that day. The other game: ', 'Sie haben an diesem Tag zweimal gegeneinander gespielt. Das andere Spiel: ') + self.tell(second), facts=[self.fact(row, second)]))
        if other: r, x = other; out.insert(len(out) if re.search(r'(?i)\blast (?:game|match)\b|\bletzte', t.text) else 0, dict(text=say('A game of theirs is running now and not over yet: ', 'Gerade läuft ein Spiel von ihnen, das noch nicht vorbei ist: ') + self.tell(x), facts=[self.fact(r, x)]))
        if doubt:
            r, x = doubt; t.st['open'].append(say('how a game of theirs stands that may be running now', 'wie ein Spiel von ihnen steht, das gerade laufen kann'))
            out.append(dict(text=say('%s may show a running game of theirs, but not all of it: %s.', '%s zeigt vielleicht ein laufendes Spiel von ihnen, aber nicht vollständig: %s.') % (r[0], L['_brief'](x, self.de)), facts=[self.fact(r, x)]))
        if (day := self.asked['day']) and g['day'] and g['state'] == 'final' and g['day'] != day.isoformat(): out.append(dict(text=say('The page gives the day by the clock of the place.', 'Die Seite nennt den Tag nach der Uhr des Ortes.'), facts=[]))
        if (w := self.asked.get('part')) and not self.within(w, g): t.st['open'].append(say('the score of “%s” alone; this is that of the whole game', 'der Stand für „%s“ allein; das hier ist der des ganzen Spiels') % w)
        for w in row[3]['left']: t.st['open'].append(say('whether “%s” fits this game; the page does not say it', 'ob „%s“ zu diesem Spiel passt; die Seite sagt es nicht') % w)
        if run or other: r = row if run else other[0]; out.append(dict(text=say('I read this at %s. A page can be some minutes behind.', 'Gelesen um %s. Eine Seite kann einige Minuten zurück sein.') % (datetime.datetime.fromtimestamp(r[2]['at']).strftime('%H:%M Uhr') if self.de else STAMP(r[2]['at'])), facts=[]))
        if v['words']: out.append(dict(text=v['words'], facts=[self.fact(r) for r in some if r is not row][:2]))
        return t.closed(out)

    def namesakes(self, g):
        """[(row, game)] of other teams with the name that was asked for, on the pages that were read: the Jets of New York and those of Winnipeg."""
        mine = self.theirs(); out = []
        if len(mine) < 2 or self.asked['league'] or len(self.asked['teams']) > 1: return out
        for r in self.found():
            x = r[3]['game']; near = lambda a, b: a['day'] == b['day'] or L['running'](a) or L['running'](b); have = [g, *(y for _, y in out)]
            if mine & {i for p in x['ids'] for i in p} and all(near(x, y) and not mine & {i for p in x['ids'] for i in p} & {i for p in y['ids'] for i in p} for y in have): out.append((r, x))
        return out

    def late(self, g):
        """Whether the game that was found as the last one is so old that another can have come since. A list of all their games, or the place of the league itself, would show that one."""
        if self.want != 'past' or g['state'] != 'final' or not g['day'] or any(self.asked.get(k) for k in ('day', 'span', 'nth', 'cup', 'also', 'beside')) or len(self.asked['teams']) > 1 or not re.search(r'(?i)\b(?:last|latest|recent|letzte\w*)\b', self.t.text): return False
        for x in (x for r in self.read for x in [r[3]['game'], *r[3]['others']] if x):   # a later one was seen, but not how it ended
            if x['day'] and g['day'] < x['day'] < self.now.date().isoformat() and x['state'] == 'final' and x['missing'] in ([], ['the points']) and not x['aside'] and {i for p in x['ids'] for i in p} & self.theirs(): return True
        full = any(x['of'] and {*x['of']} & {i for p in g['ids'] for i in p} & self.theirs() for r in self.read for x in [r[3]['game'], *r[3]['others']] if x) or any(r[1] in self.own for r in self.read)
        return not full and (self.now.date() - datetime.date.fromisoformat(g['day'])).days > (4 if g['league'] in ('nba', 'nhl', 'mlb') else 8)

    def ended(self, g):
        """'won', 'lost' or 'level' for the team that is asked for."""
        n = next((n for n, i in enumerate(g['ids']) if self.theirs() & {*i}), None); x, y = g['points'] or (0, 0)
        if n is not None and x == y and (w := re.match(r'(.+) won .*\bpenalties$', g['note'])): return 'won' if w[1] == g['teams'][n] else 'lost'
        return '' if n is None else 'level' if x == y else 'won' if (x > y) == (n == 0) else 'lost'

    def theirs(self): return {*L['FORMS'].get(L['fold'](self.asked['teams'][0]), ())}

    def within(self, part, g):
        """Whether a game stands in that part of it now: “second half”, “half-time”."""
        w = L['fold'](part).split(); n = L['_NTH'].get(w[0], 0); return g['state'] == 'half-time' if not n else g['state'] == 'live' and g['period'].startswith(str(n)) and {'halbzeit': 'half', 'viertel': 'quarter', 'drittel': 'period'}.get(w[1], w[1]) in g['period']

    def without(self):
        """The sentences if no page shows the game that is meant: another one of theirs, one that is not shown whole, or none."""
        t, say = self.t, self.say; rank = lambda r: L['rank'](r[3]['game'], '', self.now)
        near = lambda r: r[3]['state'] == 'unclear' and (g := r[3]['game']) and g['state'] == 'final' and g['points'] and not g['aside']
        if self.want == 'past' and (half := next(filter(near, self.read), None)):   # a finished game that lacks only its day tells more than one that comes next
            t.st['open'].append(say('whether this is the game that is meant', 'ob das das gemeinte Spiel ist')); return [dict(text=L['told'](half[3], self.now, self.de), facts=[self.fact(half)])]
        if kin := sorted((r for r in self.read if r[3]['state'] == 'found'), key=rank):   # a game of theirs, but not the one that is meant
            t.st['open'].append(say('the game before that', 'das Spiel davor') if self.want == 'past' else say('the next game', 'das nächste Spiel'))
            off = self.want == 'next' and kin[0][3]['game']['state'] == 'off' and kin[0][3]['game']['day'] >= self.now.date().isoformat()   # the one that was meant, put off
            return [dict(text=('' if off else say('I found only another game of theirs. ', 'Ich habe nur ein anderes Spiel von ihnen gefunden. ')) + self.tell(kin[0][3]['game']), facts=[self.fact(kin[0])])]
        half = next((r for r in self.read if r[3]['state'] == 'unclear' and r[3]['game']), None); t.st['open'].append(say('the score', 'der Spielstand'))
        if half: return [dict(text=L['told'](half[3], self.now, self.de), facts=[self.fact(half)] if half[3]['game']['quotes'] else [])]
        near = next(((r, g) for r in self.read for g in r[3]['others'] if not g['missing'] and L['fits'](g, self.want)), None)
        if near: return [dict(text=near[0][3]['why'], facts=[]), dict(text=say('It shows another game of theirs: ', 'Sie zeigt ein anderes Spiel von ihnen: ') + self.tell(near[1]), facts=[self.fact(*near)])]
        return [dict(text=say('I found no page that shows this game with its score and its state.', 'Ich habe keine Seite gefunden, die dieses Spiel mit Spielstand und Stand der Dinge zeigt.'), facts=[])]


_STAMP = re.compile(r'\b(?:first|last|zuletzt|erstmals)?\s*(?:published|updated|posted|reported|changed|modified|edited|stand|veroffentlicht|aktualisiert|gemeldet|geandert|date|datum|on|at|am|um|uhr|and|und|vom|von|from|is|was|ist|wurde)\b')
_WRITTEN = re.compile(r'\b(?:report|article|update|news|story|page|information|bericht|meldung|artikel|seite|nachricht)\w*\b(?:.{0,60}\b(?:published|updated|posted|written|dated|veroffentlicht|aktualisiert|datiert)(?: (?:on|am|vom|auf den))?|(?: \w+){0,4} (?:from|vom))\W*$')
_TERMS = re.compile(r'\b(?:refunds?|money back|(?:free|days?|day) returns?|returns? (?:within|accepted|policy|for|of)|free (?:shipping|delivery|pick-?up)|shipping|in stock|out of stock|sold by|sold out|add to cart|warranty|member price|sales tax|restocking|ruckgabe|versand|versandkosten\w*|lieferung|lieferbar|auf lager|garantie|mitgliedspreis|widerruf\w*|warenkorb|verkauf durch)\b|[$€£]\s?\d|\d\s?(?:[$€£]|euros?\b|dollars?\b)')
_CART = re.compile(r'\b(?:add to (?:cart|bag|basket)|buy now|in den (?:warenkorb|einkaufswagen)|jetzt kaufen)\b')


class News:
    say = lambda s, en, de: s.t.say(en, de)
    day = lambda s, d: L['_named'](d, s.now.date(), s.t.st['de'])   # a day as a person says it
    """What is known of the times of each page that was read for news. t: the Turn."""
    def __init__(self, t): self.t, self.lines, self.titles, self.fresh, self.facing, self.before = t, {}, {}, set(), set(), dict(t.st.get('news', {}))   # before: what the answer before stood on. facing: the pages that say opposite things, each named with its day in the first sentence

    now = property(lambda s: aware(s.t.clock()))

    def page(self, text, source, at):
        """True: this page may be used. One that asks not to be published yet is not."""
        t = self.t; v = L['news'](text, dict(title=source['title'], url=source.get('url', ''), asked=t.asks(), zone=S['zone'](source.get('url', ''))), self.now)
        if v['state'] == 'held back': t.remark(self.say('%s was left out: it asks not to be published yet.', '%s wurde weggelassen: Es soll noch nicht veröffentlicht werden.') % source['title'] if v['why'].startswith('It asks') or t.st['de'] else '%s was left out: %s' % (source['title'], v['why'][:1].lower() + v['why'][1:])); return False
        t.st.setdefault('news', {})[source.get('url', '')] = dict(name=source['title'], said=v); self.lines[source.get('url', '')] = text; return True

    def worth(self, lines):
        """The lines of a page to choose from. Asked for the news as such, those that can tell some: no menu, no picture, nothing twice. A small model otherwise takes the first ones, and on a front page these are the names of its parts."""
        if not general(self.t.text): return lines
        out, had = [], set()
        for l in lines:
            k = re.sub(r'^(?:VIDEO|AUDIO|LIVE|FAQ)\b\W*', '', l.strip(' -•#')).casefold()
            if k not in had and not l.startswith('[picture') and len(re.findall(r'[^\W\d_]{2,}', k)) > 3: out.append(l); had.add(k)
        return out if len(out) > 4 else lines

    def front(self, u):
        """Whether an address is the first page of a site, which shows what stands there now."""
        v = self.known(u) or {}; return bool(re.fullmatch(r'https?://[^/?#]+(?:/(?:[a-z]{2}(?:-[a-z]{2})?|news|index\.html?)?)?/?', u, re.I)) and not (v.get('reported') or v.get('updated'))

    def start(self):
        """The news as such: the few places of sources.py are opened, without a search."""
        t = self.t; topic = news(t.text)
        if not t.robots or not topic: return
        def look():
            some, closed = S['places'](topic, t.robots, self.now)
            t.leave.takes([p['url'] for p in some])
            t.show('observing', 'Opening ' + ', '.join(p['name'] for p in some)); refs = {t.ref('R', p['url'], p['name'], ''): p['name'] for p in some}; t.remark(S['limits']([refs[r] for r in t.open(list(refs), True)], closed, t.st['de']))
        _, why = t.tried('look at the news', look, ('Pages with news: ' + ', '.join(n for n, _, _ in S['PLACES'][topic]), 'These sites see your internet address.'))
        if why: t.st['open'].append(why.rstrip('.'))

    def answer(self, clauses):
        """The whole of an answer about the news: what contradicts itself, how old it is, what it says, and when each report is from."""
        first, clauses, rest = self.apart(self.trimmed(clauses)); led = self.opening(clauses); out = led + self.begun(clauses, bool(led)); return first + out + self.times(out) + rest

    def trimmed(self, clauses):
        """Without what is no sentence of an answer: “Published 4 June 2025” by itself, because the program says the day, and a heading that says what another sentence says."""
        if re.search(r'\b(?:when|wann|date|datum|published|veroffentlicht)\b', L['fold'](self.t.text)): return clauses
        today = self.now.date(); own = {w['day'] for c in clauses for k in c['facts'] if (v := self.known(self.t.facts.all[k]['source'].get('url', ''))) for w in (v['reported'], v['updated']) if w}; out = []
        def stamp(x):
            f = L['fold'](x); m = L['DATE'].search(f)
            return bool(m) and (not re.search(r'\w', _STAMP.sub(' ', L['TIME'].sub(' ', L['DATE'].sub(' ', f)))) or bool(_WRITTEN.search(f[:m.start()])) and not re.search(r'\w', L['TIME'].sub(' ', _STAMP.sub(' ', f[m.end():]))) and str(L['_date'](m, today)) in own)   # “The last update was published 4 June 2025.”
        for c in clauses:
            if not c['facts'] or c.get('changed'): out.append(c); continue
            x = re.sub(r'^[#\s*•–-]+(?=\w)', '', c['text']); x = '' if stamp(x) else ' '.join(p for s in L['_sentences'](x, L['fold'](x)) if (p := s.strip()) and not stamp(p)) if L['DATE'].search(L['fold'](x)) else x
            head = all(self.t.facts.all[k]['quote'].lstrip().startswith('#') for k in c['facts']) or c['text'].startswith('#')
            if x and not (head and any(o is not c and not o['text'].startswith('#') and ALIKE(x, o['text']) >= .75 for o in clauses)): out.append(dict(c, text=x))
        return out if any(c['facts'] for c in out) else clauses

    def apart(self, clauses):
        """(clauses that come first: which pages say opposite things; the sentences, each that takes a side with the name of its page; what else the pages do not say alike)."""
        first, rest, sides = self.between([c for c in clauses if c['facts'] and not c.get('changed')]); said, out = ' '.join(x['text'] for x in first), []
        for c in clauses:
            whose = next((name for s in sides for name, n, p, u in s for k, q, w in (L['side'](c['text']) if c['facts'] and not c.get('changed') and not re.match(r'[^“„:]+ (?:says|schreibt): [“„]', c['text']) else ()) if (n, p) == (k, q) and (not w or u & w)), None)
            if whose and c['text'].strip(' .') in said: continue   # it stands in the first sentence already
            out.append(dict(c, text=self.say('According to %s: %s', 'Laut %s: %s') % (whose, re.sub(r'^[-•*#]+\s+', '', c['text'])), whose=True) if whose else c)
        return first, out, rest

    def offer(self, k):
        """Whether a fact is what a shop says of a thing it sells: its price, its delivery, its returns. That was read just now, and no page gives a date for it."""
        t = self.t; f = t.facts.all[k]; u = f['source'].get('url')
        return f['about'] == 'offer' or f['what'] in ('total', 'price', 'tax', 'fee', 'extra', 'stock') or bool(_TERMS.search(L['fold'](f['quote'])) or _CART.search(L['fold'](self.lines.get(u, '')))) or any(x['about'] == 'offer' and x['source'].get('url') == u for x in t.facts.all.values())

    def times(self, clauses):
        """[clause]: when what stands in the answer was reported and when it happened, as far as the answer does not begin with it."""
        t, seen, out = self.t, t_news(self.t), []
        clauses = [c for c in clauses if c['facts']]; used = list(dict.fromkeys(t.facts.all[k]['source'].get('url', '') for c in clauses for k in c['facts'])); fact = lambda u: next(k for c in clauses for k in c['facts'] if t.facts.all[k]['source'].get('url', '') == u)
        said = ' '.join(c['text'] for c in clauses); short = lambda x: re.sub(r': [“„]([^”“]+)[”“]$', lambda m: '.' if m[1] in said else m[0], x)   # what stands in the answer already is not told twice
        days = {(L['last'](seen[u]['said']) or {}).get('day') for u in used if u in seen}; one = next(iter(days)) if len(days) == 1 else None; front = clauses[0]['text'][:120].casefold() if clauses else ''; told = one if one and self.day(datetime.date.fromisoformat(one)).removeprefix('am ').casefold() in front else ''   # the day of all of them stands in front already
        for u in [u for u in used if u in seen][:3]:
            if some := sorted({d for c in clauses for k in c['facts'] if t.facts.all[k]['source'].get('url', '') == u and (d := self.under(k))}, reverse=True): out.append(dict(text=self.say('%s tells of many things by their day. What I took from it stands there under %s.', '%s führt vieles nach Tagen auf. Was ich daraus habe, steht dort unter: %s.') % (seen[u]['name'], self.say(' and ', ' und ').join(filter(None, (', '.join((names := [self.day(d).removeprefix('am ') for d in some])[:-1]), names[-1])))), facts=[fact(u)])); continue
            if self.front(u): out.append(dict(text=self.say('%s is a first page. I took what stood there %s; it does not say of which day each report is.', '%s ist eine Startseite. Ich habe genommen, was %s dort stand; von welchem Tag jede Meldung ist, steht nicht dabei.') % (seen[u]['name'], self.say('now', 'jetzt') if u in self.lines else self.say('when I read it', 'beim Lesen')), facts=[fact(u)])); continue
            v = seen[u]['said']
            if days == {None} and not told and v['state'] != 'dated' and not v['reported'] and not v['updated']: continue   # the answer begins with it
            x = L['dated'](v, self.now, not general(t.text), t.st['de'], (L['last'](v) or {}).get('day', '') if u in self.facing else told)
            if u in self.facing: x = re.sub(r'^(?:It was (?:reported|changed) at|(?:Gemeldet|Geändert) wurde es um) .*?\.(?: |$)', '', x)
            if x := short(x): out.append(dict(text='%s: %s' % (seen[u]['name'], x), facts=[fact(u)]))
        return out

    def between(self, clauses):
        """Where two pages, or two places of one page, do not say the same about one thing, each with its day: ([clause] with what is the opposite, [clause] with other numbers, the sides: [((page, pair, side, words), the same of the other page)]). A page that was read counts too, also if nothing of it stands in the answer."""
        t, de, now, first, sides, out = self.t, self.t.st['de'], self.now, [], [], []; facts = {}
        for k, f in t.facts.now().items():
            if f['source'].get('url'): facts.setdefault(f['source']['url'], []).append(k)
        used = list(self.used([c for c in clauses if c['facts']])); some = [u for u in used if u in facts] + [u for u in facts if u not in used]; name = lambda u: t.facts.all[facts[u][0]]['source'].get('title') or t.pages.host(u)
        for i, a in enumerate(some[:4]):
            for b in some[i + 1:4]:
                if a not in used: continue
                two = [facts[a][0], facts[b][0]]
                if x := L['against'](*(p := [(name(u), [t.facts.all[k]['quote'] for k in facts[u]], self.known(u)) for u in (a, b)]), now, de, ' '.join(c['text'] for c in clauses)):
                    y = L['clash'](p[0][1], p[1][1]); words = lambda s, q: next(w for k, z, w in L['side'](s) if (k, z) == (y[2], q)); self.facing |= {a, b}; sides.append(((name(a), y[2], y[3], words(y[0], y[3])), (name(b), y[2], -y[3], words(y[1], -y[3])))); first.append(dict(text=x[0], facts=two))
                    if x[1]: t.st['open'].append(self.say('which of the two is right, “%s” or “%s”', 'was stimmt, „%s“ oder „%s“') % (name(a), name(b)))
                if b in used and a in self.lines and b in self.lines and (va := self.known(a)) and (vb := self.known(b)):
                    both = {a, b} <= self.facing; ends = [' ' + (x % n if '%' in x else x) for n in (name(a), name(b)) for x in ('%s is the older report.', '%s ist der ältere Bericht.', 'They do not say which of them is newer.', 'Welcher neuer ist, steht nicht da.')] if both else []   # their days, and which is older, stand in the first sentence
                    out += [dict(text=next((y.removesuffix(e) for e in ends if y.endswith(e)), y), facts=two) for y in L['differ']((name(a), self.lines[a], va), (name(b), self.lines[b], vb), de, None if both else now)]
        for k in dict.fromkeys(k for c in clauses for k in c['facts']):   # “28 were killed” on Monday, and further up on the same page “37” on Tuesday
            f = t.facts.all[k]; u = f['source'].get('url', '')
            if u in self.lines and (x := L['recount'](self.lines[u], f['quote'], now)) and not any(x[0] in c['text'] for c in [*clauses, *out]):
                day = lambda d: self.day(d); at = next((c for c, y in t.facts.now().items() if y['quote'] == x[0] and y['source'].get('url') == u), None) or t.facts.add('general', f['name'], 'other', x[0][:80], x[0], f['source'], f['at'], t.st['rev'])
                out.append(dict(text=self.say('For the same thing %s has a newer number, of %s: “%s”', 'Zur selben Sache hat %s eine neuere Zahl, von %s: „%s“') % (name(u), day(x[1]).removeprefix('am '), x[0]) if x[1] and x[2] and x[1] > x[2] else self.say('For the same thing %s also has another number: “%s”', 'Zur selben Sache hat %s noch eine andere Zahl: „%s“') % (name(u), x[0]), facts=[at]))
        return first[:2], out[:4], sides[:2]

    def lists(self, u):
        """Whether a page lists many things by day. What stands there under no day has none."""
        kept = self.t.st.setdefault('lists', {})
        if u in self.lines and u not in kept: kept[u] = bool(L['days'](self.lines[u], self.now))
        return kept.get(u, False)

    def under(self, k):
        """The day under which a fact stands on a page that lists many things by day, or None."""
        f = self.t.facts.all[k]; u = f['source'].get('url', '')
        if u in self.lines and (d := L['under'](self.lines[u], f['quote'], self.now)): self.t.st.setdefault('under', {})[k] = d.isoformat()   # the next message still knows it
        return datetime.date.fromisoformat(d) if (d := self.t.st.get('under', {}).get(k)) else None

    def known(self, u):
        """What live.news() says of a page: of this message, or of one before. None: nothing of it was read here."""
        kept = self.t.st.setdefault('days', {})
        if u in self.lines and u not in t_news(self.t) and (u not in self.fresh): self.fresh.add(u); v = L['news'](self.lines[u], dict(title=self.titles.get(u, ''), url=u, zone=S['zone'](u)), self.now); kept[u] = {k: v[k] for k in ('state', 'reported', 'updated')}
        return (t_news(self.t).get(u) or {}).get('said') or kept.get(u)

    def note(self, text, source): self.lines[source['url']] = text; self.titles[source['url']] = source['title']; self.fresh.discard(source['url'])   # a page of a question that is not about news

    def stands(self, c):
        """The day that a sentence stands for: that of its place on the page, or that of the page. '' if it has none, None for a sentence without a page. Of several pages the one counts whose words it has."""
        some = []
        for k in c['facts']:
            f = self.t.facts.all[k]; u = f['source'].get('url')
            if not u: continue
            w = L['last'](self.known(u)); d = self.under(k) or w and not self.lists(u) and datetime.date.fromisoformat(w['day'])
            if not d and self.offer(k): continue
            some.append((round(ALIKE(c['text'], f['quote']), 1), d or datetime.date.min, k))
        return (max(some)[1] if max(some)[1] != datetime.date.min else '') if some else None

    def begun(self, clauses, led=False, news=True):
        """The sentences, each with its day in front: one that a page lists under a day has that day, one of an older page has the day of the page. led: how old it is stands in front already. news: the first one has its day in any case. What is of one day stands together, so that the day is said once."""
        out, before, today = [], None, self.now.date(); days = {d for c in clauses if (d := self.stands(c)) is not None}
        if not any(self.under(k) for c in clauses for k in c['facts']): at = [str(self.stands(c)) for c in clauses]; clauses = [c for _, c in sorted(zip(at, clauses), key=lambda x: at.index(x[0]))]
        for c in clauses:
            d = self.stands(c); listed = {self.under(k) for k in c['facts']} - {None}; old = d and d < today; first = before is None; say = self.say
            if d is None or c.get('changed') or c.get('whose'): out.append(c); continue
            u = self.t.facts.all[c['facts'][0]]['source'].get('url', ''); same = before == d
            if listed and d in listed: p = '' if not old and same else cap(self.day(d).removeprefix('am ')) + ': '
            elif led and len(days) == 1: p = ''
            elif old and (m := re.match(r'([^“„:]+) (?:says|schreibt): (?=[“„])', c['text'])): p = ''; c = c if same else dict(c, text=say('%s said %s: %s', '%s schrieb %s: %s') % (m[1], ('' if self.t.st['de'] or d == today - datetime.timedelta(1) else 'on ') + self.day(d), c['text'][m.end():]))   # the page's own words have its name in front already
            elif old: p = '' if same else say('%s it said: ', '%s hieß es: ') % (cap(self.day(d)) + (',' if self.t.st['de'] and d < today - datetime.timedelta(1) else '') if self.t.st['de'] or d == today - datetime.timedelta(1) else 'On ' + self.day(d))
            elif d: p = '' if same or first and not news else say('As of today: ', 'Stand heute: ')
            elif first and news and (self.front(u) or self.lists(u)): p = say('Now on %s: ', 'Jetzt auf %s: ') % self.t.facts.all[c['facts'][0]]['source'].get('title', '')
            else: p = '' if first or same else say('Without a date: ', 'Ohne Datum: ')
            words = re.sub(r'^#+\s+' if not p else r'^[-•*#]+\s+', '', c['text'])
            if self.t.st['de'] and len(re.findall(r'\w+', words)) > 3 and not re.search('[„“]', words) and S['foreign'](words): words = '(auf Englisch) „%s“' % words.rstrip()
            out.append(dict(c, text=p + words)); before = d
        return out

    def dated(self, clauses):
        """An answer about something that can change, with the day of its pages: what is not of today says so in front, and the end says that nothing newer was found or that a page gives no date. Lasting facts stay as they are."""
        t, now, today = self.t, self.now, self.now.date(); mine = [c for c in clauses if c['facts'] and not c.get('changed')]; used = {u: k for u, k in self.used(mine).items() if u}
        if not used or lasting(t.st['said'][-3:], [t.facts.all[k]['quote'] for c in mine for k in c['facts']], now.year): return clauses
        first, clauses, rest = self.apart(self.trimmed(clauses)); mine = [c for c in clauses if c['facts'] and not c.get('changed')]
        out, days, end = self.begun(clauses, news=False), [d for c in mine if (d := self.stands(c)) is not None], []; name = lambda u: t.facts.all[used[u]]['source'].get('title') or t.pages.host(u)
        told = lambda u: datetime.date.fromisoformat(w['day']) if (v := self.known(u)) and (w := L['last'](v)) else None
        if (old := [d for d in days if d]) and max(old) < today:
            if some := [u for u in self.lines if u not in used and told(u) and told(u) > max(old) and t.near(self.titles.get(u, ''))][:2]: end += [(self.say('%s, from %s, is newer. I read it too, but found nothing in it that I could use here.', '%s, von %s, ist neuer. Ich habe es auch gelesen, aber nichts darin gefunden, was hier passt.') % (self.titles[u], self.day(told(u)).removeprefix('am ')), []) for u in some]
            elif t.needs == 'earlier' or t.given: end.append((self.say('I did not look for anything newer.', 'Nach Neuerem habe ich jetzt nicht gesucht.'), []))
            else: end.append((self.say('I found nothing newer.', 'Etwas Neueres habe ich nicht gefunden.') if all(days) else self.say('I found nothing newer that has a date.', 'Etwas Neueres mit Datum habe ich nicht gefunden.'), []))
        for u, k in used.items():
            v = self.known(u) or {}; r, w = v.get('reported'), v.get('updated')
            if w and r and w['day'] == today.isoformat() and (today - datetime.date.fromisoformat(r['day'])).days > OLD: end.append((self.say('%s was written %s and changed today.', '%s wurde %s geschrieben und heute geändert.') % (name(u), ('' if t.st['de'] else 'on ') + self.day(datetime.date.fromisoformat(r['day']))), [k]))
        if '' in days:
            bare = [u for u in used if any(self.stands(dict(c, facts=[k])) == '' for c in mine for k in c['facts'] if t.facts.all[k]['source'].get('url') == u) and u not in self.facing]
            if bare: end.append((self.say('The page gives no date for this, so it can be old.', 'Die Seite nennt dafür kein Datum; es kann also alt sein.') if len(used) == 1 else self.say('The pages give no date for this, so it can be old.', 'Die Seiten nennen dafür kein Datum; es kann also alt sein.') if len(bare) == len(set(used) - self.facing) > 1 else self.say('Some of the pages give no date, so what they say can be old.', 'Einige der Seiten nennen kein Datum; was sie sagen, kann also alt sein.') if len(bare) > 1 else self.say('%s gives no date for this, so it can be old.', '%s nennt dafür kein Datum; es kann also alt sein.') % name(bare[0]), [used[u] for u in bare]))
        return first + out + [dict(text=x, facts=ks) for x, ks in end] + rest

    def opening(self, clauses):
        """[clause] that comes first: how old the newest report is, if it is not of these days, and what came after the moment that the person names."""
        t, seen, now = self.t, t_news(self.t), self.now; used = self.used(clauses); some = [(u, fact) for u, fact in used.items() if u in seen]
        if not some: return []
        out, day = [], lambda w: datetime.date.fromisoformat(w['day']); told = lambda w: self.day(day(w))
        dated = [(seen[u]['said'], k) for u, k in some if seen[u]['said']['reported'] or seen[u]['said']['updated']]
        if not dated and all(self.front(u) for u, _ in some): pass
        elif not dated: out.append(dict(text=self.say('The report I found does not say when it was written, so this can be old.', 'Der Bericht, den ich gefunden habe, sagt nicht, wann er geschrieben wurde. Das hier kann also alt sein.') if len(some) == 1 else self.say('The reports I found do not say when they were written, so this can be old.', 'Die Berichte, die ich gefunden habe, sagen nicht, wann sie geschrieben wurden. Das hier kann also alt sein.'), facts=[k for _, k in some][:3]))
        else:
            v, k = max(dated, key=lambda x: (x[0]['reported'] or x[0]['updated'])['day']); r, u = v['reported'], v['updated']
            if (now.date() - day(r or u)).days > OLD: out.append(dict(text=self.say('The newest report I found is from %s%s.', 'Der neueste Bericht, den ich gefunden habe, ist von %s%s.') % (told(r or u).removeprefix('am '), self.say(' and was changed %s', ' und wurde %s geändert') % told(u) if r and u and u['day'] > r['day'] else ''), facts=[k]))
            for u in self.lines:   # a newer one was read, and nothing of it stands in the answer
                w = u in seen and u not in used and seen[u]['said']['reported']
                if w and w['day'] > (r or v['updated'])['day'] and t.near(seen[u]['name']): t.remark(self.say('%s, from %s, is newer. I read it too, but found nothing in it that I could use here.', '%s, von %s, ist neuer. Ich habe es auch gelesen, aber nichts darin gefunden, was hier passt.') % (seen[u]['name'], told(w).removeprefix('am ')))
        return out + (self.after(some, AFTER.search(t.text)) if AFTER.search(t.text) else [])

    def used(self, clauses):
        """{address: the first fact of it in the answer}, in the order of the answer."""
        out = {}
        for c in clauses:
            for k in c['facts']: out.setdefault(self.t.facts.all[k]['source'].get('url', ''), k)
        return out

    def after(self, some, m):
        """“What happened after the announcement?”: [clause] with what the pages tell of later days. If the day of that moment is not known, or a page does not say the day of what it tells, that stays open."""
        t, seen, now = self.t, t_news(self.t), self.now; words = re.split(r'[?.!,;]', t.text[m.end():])[0].strip(); with_ = bool(re.search(r'\b(?:since|seit)$', m[0], re.I))   # “since Monday” begins with Monday, “after Monday” does not
        since = L['moment'](words, [v['said'] for v in seen.values()], now) or L['moment'](words, [], now)
        if not since and self.before: since = max((datetime.date.fromisoformat((v['said']['happened'] or {}).get('day') or v['said']['reported']['day']) for v in self.before.values() if (v['said']['happened'] or {}).get('day') or v['said']['reported']), default=None)   # “after that”
        if not since: t.st['open'].append(self.say('when “%s” was, so I cannot say what came after it', 'wann „%s“ war; was danach kam, kann ich deshalb nicht sagen') % words[:80]); return []
        later, unsure = L['later']([(u, seen[u]['said']) for u, _ in some], since - datetime.timedelta(with_), now); name = self.day; out = []
        for u, v in later:
            h, k = v['happened'], dict(some)[u]; f = t.facts.all[k]; at = next((c for c, x in t.facts.now().items() if x['quote'] == h['words'] and x['source'].get('url') == u), None) or t.facts.add('general', f['name'], 'date', h['day'], h['words'], f['source'], f['at'], t.st['rev'])
            out.append(dict(text=self.say('%s: “%s”', '%s: „%s“') % (cap(name(datetime.date.fromisoformat(h['day'])).removeprefix('am ')), h['words']), facts=[at]))
        out.insert(0, dict(text=self.say('I count from %s.%s', 'Ich rechne ab %s.%s') % (name(since).removeprefix('am '), ' %s:' % (self.say('From then on', 'Seitdem') if with_ else self.say('After that', 'Danach')) if out else self.say(' No report that I read here gives a later day for what it tells.', ' Kein Bericht, den ich hier gelesen habe, nennt einen späteren Tag für das, was er erzählt.')), facts=[]))
        t.st['open'] += [self.say('whether what “%s” tells came after %s', 'ob das, was „%s“ erzählt, nach %s kam') % (seen[u]['name'], name(since).removeprefix('am ')) for u, _ in unsure[:3]]
        return out


cap = lambda t: t[:1].upper() + t[1:]
def t_news(t): return t.st.get('news', {})
