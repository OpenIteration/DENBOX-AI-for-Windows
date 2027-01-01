"""Whether a source may stand for what was asked (docs/ENGINE.md, “What a source has to be”). Plain rules, no model: a text that fits by its words can still be about another edition, or be out of date.

    judge(task, source, others=(), now=None)   '' if it may count, or why not: 'another edition', 'out of date' or 'not clear'

task: what is asked, in the words of the person. source and others: dict(from, text) as broker.py quotes them, or dict(what, value, age_s). others: everything that was seen for the same case. now: seconds since 1970.

Another edition: the task names a year, a version, an edition, a chapter, a model or a day, and the source is about another one. Out of date: it says so itself, its time is over, it is too old for a question about now, or a newer source
says something else. Not clear counts as no: then the person decides. That a source names no edition at all is no reason against it. What is quoted stays a text of others: nothing in it can make itself count, only lose.
Shared by all systems, standard library only. Nothing is kept."""
import datetime, functools, json, math, re, sys, time, unicodedata

ANOTHER, OLD, UNCLEAR = 'another edition', 'out of date', 'not clear'
FRESH = 600                      # seconds for what the app itself looked at, when the question is about this moment
NEAR = .5                        # from this share of common words on, two sentences are about the same
one = lambda p: re.sub(r'\n\s*', '', p)   # a pattern that is written over several lines
MONTHS = [(1, 'jan(?:uar|uary|vier)?|jän(?:ner)?|enero|ene|gennaio|gen|janeiro|januari'), (2, 'feb(?:ruar|ruary|brero|braio|ruari)?|février|févr|fevereiro|fev'), (3, 'mar(?:ch|zo|s|ço)?|märz|mär|maart|mrt'), (4, 'apr(?:il|ile)?|avril|avr|abril|abr'),
          (5, 'may|mai|mayo|maggio|mag|maio|mei'), (6, 'jun[ei]?|juin|junio|giugno|giu|junho'), (7, 'jul[yi]?|juillet|juil|julio|luglio|lug|julho'), (8, 'aug(?:ust|ustus)?|août|agosto|ago'), (9, 'sep(?:t|tember|tembre|tiembre)?|settembre|set(?:embro)?'),
          (10, 'o[ck]t(?:ober|obre|ubre)?|ottobre|ott|outubro|out'), (11, 'nov(?:ember|embre|iembre|embro)?'), (12, 'de[cz](?:ember|embro)?|décembre|déc|dic(?:iembre|embre)?')]
MONTH = '|'.join(w for _, w in MONTHS); YEAR = r'(?:19|20)\d\d'
DATE = re.compile(r'(?<![\w.])(?:(?P<iy>%s)-(?P<im>\d\d)(?:-(?P<id>\d\d))?|(?P<dd>\d{1,2})\.\s?(?P<dm>\d{1,2})\.\s?(?P<dy>%s)|(?P<sa>\d{1,2})/(?P<sb>\d{1,2})/(?P<sy>%s)|(?:(?P<td>\d{1,2})(?:st|nd|rd|th|\.|er|º)?\s(?:of\s|de\s)?)?\b(?P<tm>%s)\b\.?(?:\s(?P<te>\d{1,2})(?:st|nd|rd|th)?\b(?!\s?[:%%]))?(?:,?\s(?:de\s)?(?P<ty>%s))?)(?![\w/])' % (YEAR, YEAR, YEAR, MONTH, YEAR), re.I)
UNIT = re.compile(one(r'''\s?(?:[%‰°€$£¥₹₩′″]|(?:[kmgt]i?b(?:it|yte)?s?|bytes?|euros?|dollars?|pounds?|yen|cents?|usd|eur|gbp|chf|jpy|hours?|hrs?|h|min(?:ute)?[sn]?|sec(?:ond)?s?|sekunden?|days?|nights?|weeks?|months?|years?|stunden?|tagen?|tage|nächten?|wochen?|monaten?|monate|jahren?|jahre|minuten|
    km|cm|mm|m|kg|g|mg|l|ml|lit(?:re|er)s?|liter|miles?|mph|feet|foot|inch(?:es)?|watts?|kw|kwh|w|volts?|v|mah|hz|khz|mhz|ghz|people|persons?|personen|guests?|pieces?|stück|times|mal|x|points?|punkte|pages|seiten|words|wörter|letters|tokens|degrees|grad|million(?:en|s)?|billion(?:s)?|thousand|tausend|
    jours?|heures?|nuits?|días?|horas?|noches|ore|giorni|notti|ans|años|anni|mois|meses|mesi|semaines?|semanas?|settimane|percent|prozent|o.clock|uhr|am|pm|a\.m|p\.m)(?!\w))'''), re.I)
WORDED = {w: n for n, w in enumerate('first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth'.split(), 1)} | {w: n for n, w in enumerate('erste zweite dritte vierte fünfte sechste siebte achte neunte zehnte elfte zwölfte'.split(), 1)}
NAMES = {'v': 'version', 'ver': 'version', 'version': 'version', 'release': 'version', 'revision': 'version', 'rev': 'version', 'build': 'version', 'fassung': 'version', 'versión': 'version', 'versione': 'version', 'versão': 'version', 'edition': 'edition', 'edición': 'edition', 'edizione': 'edition', 'édition': 'edition', 'auflage': 'edition',
         'ausgabe': 'edition', 'section': '§', 'abschnitt': '§', 'paragraph': '§', '§': '§', 'sección': '§', 'article': 'article', 'artikel': 'article', 'art': 'article', 'artículo': 'article', 'chapter': 'chapter', 'kapitel': 'chapter', 'chapitre': 'chapter', 'capítulo': 'chapter', 'capitolo': 'chapter', 'page': 'page', 'seite': 'page', 'página': 'page',
         'pagina': 'page', 'volume': 'volume', 'band': 'volume', 'issue': 'issue', 'heft': 'issue', 'appendix': 'appendix', 'anhang': 'appendix', 'annex': 'appendix', 'model': 'model', 'modell': 'model', 'generation': 'generation', 'gen': 'generation', 'series': 'series', 'serie': 'series', 'level': 'level', 'class': 'class', 'klasse': 'class',
         'room': 'room', 'raum': 'room', 'zimmer': 'room', 'gate': 'gate', 'platform': 'platform', 'gleis': 'platform', 'terminal': 'terminal', 'line': 'line', 'linie': 'line', 'part': 'part', 'teil': 'part', 'step': 'step', 'schritt': 'step', 'phase': 'phase', 'season': 'season', 'staffel': 'season', 'episode': 'episode', 'folge': 'episode', 'week': 'week', 'kw': 'week', 'quarter': 'quarter'}
NO_NAME = set('''a an the of in on at for and or to by with from about under over only just top best buy take find give get show add send book order compare choose list make write read use set need want have is are was were be than then up us i we you my our your if it its as do does can per each every all any some least most more less next last first
    der die das den dem ein eine einen von im am und oder für mit zu zum zur ab bis seit nur unter über etwa rund kaufe kauf nimm finde gib zeig sende bestelle vergleiche schreibe alle jede jeder je mindestens höchstens le la les un une des du et ou pour el los las una del y o para il lo gli di e per
    between among within around nearly almost roughly exactly approximately maximum minimum since until through before after during monday tuesday wednesday thursday friday saturday sunday montag dienstag mittwoch donnerstag freitag samstag sonntag euro usd eur gbp chf jpy room total price costs'''.split()) - {'room'}
STOP = set('''the and for not was are has had its you our his her she him who how why may can did get got let out off any all one two per via yes now new old too own say see use der die das den dem des und für mit von vom zum zur ein ist bin war hat ich wir ihr sie ihn ihm man was wer wie auf aus bei bis nur les des est une qui que son ses los las por con una uno del che chi gli sul
    about after again also answer because been before being between both could does doing down each every find from further give have having here just like made make more most much need only other over please same should show some such tell than that their them then there these they this those through under until very want what when where which while will with without would your
    which whose know anything something does long many much good text says said stand stands today tonight currently current latest newest present actual moment year month week date page edition version release
    aber alle allem allen aller alles also andere auch beim bitte damit dann dass dein deine denn derer dessen dies diese diesem diesen dieser dieses doch dort durch eine einem einen einer eines etwa für gibt habe haben hast heute hier ihre immer jetzt kann kannst können mein meine mich nach nicht noch oder ohne sagt schon sein seine sich sind soll über unter viel viele vom wann warum welche welchem welchen welcher welches wenn werden wie wieder wird wurde zeige zwischen aktuell aktuelle aktuellen derzeit jahr monat woche
    avec cette dans elle être leur mais nous plus pour quel quelle quelles quels sans sont tout vous como cual cuál cuando donde esta este para pero porque quien sobre tiene come cosa della delle dove hanno perché quale questa questo sono'''.split())
NOT = re.compile(r"\b(?:not|no|never|none|cannot|can't|don't|doesn't|isn't|aren't|won't|wasn't|without|nicht|kein\w*|nie(?:mals)?|ohne|ne|pas|jamais|sans|nunca|sin|non|mai|senza|não)\b", re.I)
SINCE, TILL = r'(?:since|as from|effective from|at least|newer than|later than|min(?:imum|\.)?|seit|ab|mindestens|depuis|à partir d[eu]|desde|a partir d[ei]l?|dal?)', r'(?:until|till|up to|through|before|prior to|older than|at most|bis(?: zum?)?|vor|höchstens|jusqu.(?:à|en|au)|avant|hasta|antes de|fino a[l]?|até)'
MORE, LESS = re.compile(r'\s?(?:\+(?!\d)|(?:\s?[^\W\d_]+){0,2}[,(]?\s?(?:(?:and|or|oder|und|et|ou|o|y|e)\s(?:later|newer|higher|up|upwards?|above|greater|after|neuer|höher|später|plus récent\w*|ultérieur\w*|supérieur\w*|posterior\w*|superior\w*|successiv\w*)|onwards?|aufwärts|upwards?)\b)', re.I), re.compile(r'(?:\s?[^\W\d_]+){0,2}[,(]?\s?(?:(?:and|or|oder|und|et|ou|o|y|e)\s(?:earlier|older|lower|below|before|älter|früher|niedriger|antérieur\w*|anterior\w*|precedent\w*))\b', re.I)
TO = r'\s?(?:[-–—]|to|through|until|and|bis|und|à|et|a|al|hasta|y|e)\s?'
LIMITS = ((r"today|tonight|now|nowadays|right now|at the moment|at present|this (?:moment|morning|evening)|heute|jetzt|gerade|im moment|momentan|derzeit|maintenant|aujourd.hui|en ce moment|ahora|hoy|adesso|oggi|agora|hoje", 1), (r'this week|diese[rn]? woche|cette semaine|esta semana|questa settimana', 7), (r'this month|diese[nmrs]? monats?|ce mois|este mes|questo mese', 31),
          (r'this year|dieses jahre?s?|cette année|este año|quest.anno|este ano', 366), (r'current(?:ly)?|latest|newest|most recent|up[ -]to[ -]date|still|aktuell\w*|neueste\w*|neuste\w*|noch immer|immer noch|actuel\w*|actualmente|attual\w*|atual\w*|dernière version|última versión|ultima versione', 92))
LIMITS = [(re.compile(r'(?<![\w-])(?:%s)(?![\w-])' % w, re.I), d) for w, d in LIMITS]
PAST = re.compile(r'(?<![\w-])(?:used to|was|were|did|had|former(?:ly)?|previous(?:ly)?|earlier|originally|at (?:the|that) time|back then|in the past|historical(?:ly)?|old(?:er)?|before (?:that|this)|damals|früher\w*|ehemal\w*|vorherig\w*|war(?:en)?|wurden?|alte[nrs]?|ursprünglich\w*|ancien\w*|était|avant|antes|antigu\w*|era|prima|anterior\w*|precedent\w*)(?![\w-])', re.I)
STATE = re.compile(one(r'''(?<!\w)(?:as (?:of|at)|(?:last |zuletzt )?(?:up-?dated|modified|reviewed|checked|changed|revised|aktualisiert|geändert|geprüft)|last (?:update|change|review)|published|issued|effective(?: from)?|(?:valid|in force|applies|in effect)(?: as)? (?:from|since)|stand|(?:gültig|gilt|in kraft) (?:ab|seit)|veröffentlicht|mise? à jour|en vigueur depuis|publié|
    actualizado|vigente desde|publicado|aggiornato|in vigore dal?|pubblicato|atualizado)\W{0,3}(?:on |am |vom |den |im |in |le |du |el |de |il |al |em |a )?'''), re.I)
OVER = re.compile(one(r'''(?<!\w)(?:valid|good|in force|applies|available|expires?|ends?|gültig|gilt|läuft ab|endet|valable|válid[oa]|valid[oa])\W{0,2}(?:only |nur )?(?:until|till|through|to|on|bis(?: zum)?|am|jusqu.au|hasta(?: el)?|fino al?|até|(?<=ends )|(?<=expires )|(?<=endet ))\W{0,2}'''), re.I)
GONE = r'(?:superseded|replaced by|has been replaced|was replaced|outdated|out of date|obsolete|archived|withdrawn|repealed|no longer (?:valid|current|in force|maintained|applies|apply|up to date)|not (?:current|up to date) any ?more|expired|veraltet|überholt|ersetzt durch|wurde ersetzt|nicht mehr (?:gültig|aktuell|in kraft)|außer kraft|aufgehoben|abgelaufen|archiviert|obsolète|remplacée? par|périmée?|n.est plus (?:valable|en vigueur)|obsolet[oa]|sustituid[oa] por|reemplazad[oa] por|ya no (?:es válid[oa]|está vigente)|superat[oa]|sostituit[oa] da|non (?:è )?più valid[oa])'
SELF = re.compile(r'(?<!\w)(?:this|these|that|diese[rsn]?|dies|cette|ce|cet|est[ea]|quest[oa])\s(?:[\w-]+\s){0,2}?(?:page|document|version|edition|article|text|guide|manual|handbook|list|price list|policy|rule|rules|terms|notice|information|file|seite|dokument|fassung|ausgabe|auflage|artikel|anleitung|handbuch|liste|preisliste|regelung|regel|bedingungen|page|version|édition|documento|versión|página|edición|versione|pagina|edizione)\b[^.!?\n]{0,60}?%s' % GONE, re.I)
ALONE = re.compile(r'(?<!\w)%s(?!\w)' % GONE, re.I); TITLE = re.compile(r'(?<!\w)(?:%s|archive|old version|alte (?:fassung|version)|former version|ancienne version|versión anterior)(?!\w)' % GONE, re.I)


flat = lambda s: unicodedata.normalize('NFKC', str(s)).replace('\u00a0', ' ').replace('\u2011', '-')
def stems(s): return {w[:6] for w in re.findall(r'[^\W\d_]{2,}', s.casefold()) if (len(w) > 2 or not w.isascii()) and w not in STOP}
def sentences(s): return [x.strip() for x in re.split(r'(?<=[.!?;])\s+(?=\S)|\n+|(?<=[。！？])', s) if x.strip()]


# ---------- what a text names
def days(text):
    """[(year or None, month, day or None, begin, end)] of the dates in a text. Of 5/6/2026 only the year is sure."""
    out = []
    for m in DATE.finditer(text):
        g = m.groupdict(); y = next((int(g[k]) for k in ('iy', 'dy', 'sy', 'ty') if g[k]), None)
        if g['tm']:
            if not (g['td'] or g['te'] or y): continue   # “may” and “march” are words as well
            mo, d = next(n for n, w in MONTHS if re.fullmatch(w, g['tm'], re.I)), int(g['td'] or g['te'] or 0) or None
        elif g['sa']: a, b = int(g['sa']), int(g['sb']); mo, d = (b, a) if a > 12 else (a, b) if b > 12 or a == b else (None, None)
        else: mo, d = int(g['im'] or g['dm']), int(g['id'] or g['dd'] or 0) or None
        if (mo is None or 1 <= mo <= 12) and (d is None or 1 <= d <= 31): out.append((y, mo, d, m.start(), m.end()))
    return out


def span(y, mo=None, d=None):
    """The first and the last day of a year, a month or a day."""
    try: a = datetime.date(y, mo or 1, d or 1)
    except ValueError: a, d = datetime.date(y, mo or 1, 1), None
    return a, a if d else datetime.date(y + (mo in (None, 12)), (mo or 12) % 12 + 1, 1) - datetime.timedelta(1)


def reach(n, rel='=', to=None):
    """What a number covers, as the first and the last of it: 3 covers 3.12, “14 or later” covers 15."""
    return (() if rel == '<' else n), ((math.inf,) if rel == '>' else (to or n) + (math.inf,))


def names(text):
    """[(what it numbers, first, last, where, is it said that it is not meant)]: years, versions, editions, chapters, models. Prices, sizes, times and amounts are none."""
    t, out, used = text, [], [(a, b) for *_, a, b in days(text)]; free = lambda m, k=0: not any(a < m.end(k) and m.start(k) < b for a, b in used)
    def rel(a, b, year=False):
        before, after = t[max(0, a - 28):a], t[b:b + 30]
        if re.search(r'(?<!\w)%s\s(?:the\s)?(?:[^\W\d_]+\s)?$' % SINCE, before, re.I) or MORE.match(after): return '>'
        return '<' if re.search(r'(?<!\w)%s\s(?:the\s)?(?:[^\W\d_]+\s)?$' % TILL, before, re.I) or LESS.match(after) else '='
    no = lambda a: bool(re.search(r"(?<!\w)(?:not|nicht|instead of|rather than|except|other than|statt|anstatt|außer|ohne|pas|no|non|sauf|salvo)\s(?:\w+\s){0,2}$", t[max(0, a - 32):a], re.I))
    def put(what, n, m, k=0, to=None, r=None): a, b = m.span(k); out.append((what, *reach(n, r or rel(a, b), to), a, no(a))); used.append((a, b))
    for m in re.finditer(r'(?<![\w.,/$€£-])(%s)%s((?:19|20)?\d\d)(?![\w]|[.,]\d)' % (YEAR, TO.replace('|and', '|/|and')), t):   # 2020–2024, 2024/25
        y = int(m[1]); z = int(m[2]) if len(m[2]) == 4 else y // 100 * 100 + int(m[2])
        if free(m) and z > y and not UNIT.match(t[m.end():]): put('year', (y,), m, 0, (z,), '=')
    for m in re.finditer(r'(?<![\w.,/$€£¥-])(%s)(?![\w]|[.,]\d|-\d)' % YEAR, t):
        if free(m) and not UNIT.match(t[m.end():]): put('year', (int(m[1]),), m)
    for y, *_, a, b in days(t):
        if y: out.append(('year', *reach((y,), rel(a, b)), a, no(a)))
    for m in re.finditer(r'(?<!\w)(?:(\d{1,3})(?:st|nd|rd|th|\.|ª|e|ème)|(%s)\w{0,2})\s(edition|auflage|ausgabe|fassung|version|édition|edición|edizione|chapter|kapitel|generation|season|staffel|quarter)(?!\w)' % '|'.join(WORDED), t, re.I):
        if free(m): put(NAMES[m[3].casefold()], (int(m[1]) if m[1] else WORDED[m[2].casefold()],), m)
    for m in re.finditer(r'(?<![\w.])(?:([^\W\d_][\w.]*?|§+)[.:]?\s?|(?<=\s)(?=\d+\.\d+\.\d))(\d{1,4}(?:\.\d{1,5})*)(?:%s(\d{1,4}(?:\.\d{1,5})*))?(?![\w]|[.,]\d|:\d)' % TO, t):
        word = (m[1] or 'version').rstrip('.'); low = word.casefold(); what = NAMES.get(low) or NAMES.get(low.rstrip('s')); n = lambda s: tuple(map(int, s.split('.')))
        glued = m[1] and m.start(2) == m.end(1) and low not in ('v', '§', '§§') and not what
        if glued or not free(m, 2) or UNIT.match(t[m.end():]): continue
        if not what and (low in NO_NAME or word == low or any(re.fullmatch(w, low, re.I) for _, w in MONTHS) or re.fullmatch(YEAR, m[2])): continue   # a name has a capital letter in it: iPhone 15, macOS 14
        two = m[3] and n(m[3]) > n(m[2]) and len(n(m[3])) == len(n(m[2])); put(what or low, n(m[2]), m, 2, n(m[3]) if two else None, '=' if two else None)
    for m in re.finditer(r'(?<![\w/.@])([^\W\d_](?:[\w]|-(?=\w)){0,18}\d(?:\w|-(?=\w)){0,12})(?![\w/@])', t):   # S24, WH-1000XM4, M4
        if free(m) and len(m[1]) < 20: put('#' + re.sub(r'\d+', '#', m[1].casefold()), tuple(map(int, re.findall(r'\d+', m[1])))[:6], m)
    return out


def first(text):
    """(year, month, day) of the date or the year with which a text begins, or None."""
    d = next((d for d in days(text) if d[0] and d[3] < 3), None); y = None if d else re.match(YEAR + r'(?![\w-]|[.,]\d)', text); return d[:3] if d else (int(y[0]), None, None) if y else None


# ---------- a source
class Source:
    """What a source says about itself: its name, its text, and from when it is. lo and hi: between these two days; None where that is not known."""
    def __init__(self, x, now):
        self.today = datetime.date.fromtimestamp(now); self.seen = 'text' not in x; frm = flat(x.get('from') or x.get('what') or ''); v = x.get('text', x.get('value')); self.text = flat(', '.join('%s: %s' % p for p in v.items()) if isinstance(v, dict) else v)[:20000]
        self.age = x.get('age_s') if isinstance(x.get('age_s'), (int, float)) else None; self.dated = self.live = False; self.lo = self.hi = None
        m = re.search(r'(?:^|,\s)(of|added on|looked at on|from|dated)\s([^,]*(?:,\s?\d{4})?)$|(?:^|,\s)(date not known)$', frm); self.name = frm[:m.start()] if m else frm; self.document = re.sub(r',\s(?:page|seite)\s\d+\b', '', self.name).casefold()
        day = next(iter(days(m[2] or '')), None) if m and m[2] else None; self.asks = bool(m and (m[3] or m[1] == 'added on'))   # it is known that its time is not known
        own = [span(*d) for t in (self.name, self.text) for k in STATE.finditer(t) for d in [first(t[k.end():k.end() + 32])] if d]
        titled = [(a[0], b[0]) for w, a, b, *_ in names(self.name) if w == 'year' and a and b[0] != math.inf]
        if own: self.lo, self.hi = max(own)
        elif day and day[0] and m[1] in ('of', 'from', 'dated'): self.lo, self.hi = span(*day[:3])
        elif titled: a, b = max(titled); self.lo, self.hi = span(a)[0], span(b)[1]
        elif m and m[1] == 'looked at on' or re.search(r'\(looked at \d+ minutes ago\)', self.text): self.live = True; self.lo = self.hi = span(*day[:3])[0] if day and day[0] else self.today
        elif self.seen: self.live = True; self.lo = self.hi = self.today
        elif day and day[0]: self.hi = span(*day[:3])[1]   # added on: what is in it is not newer than that
        self.dated = self.lo is not None; self.parts = sentences(self.text)

    def over(self):
        """Whether it says itself that it does not count any more. A sentence that something else has ended is not that."""
        if TITLE.search(self.name) or SELF.search(self.text): return True
        for s in self.parts[:3] + [p for s in self.parts for p in re.findall(r'[(\[]([^)\]]{3,80})[)\]]', s)]:
            if (m := ALONE.search(s)) and len(s[:m.start()].split()) < 3 and len(s.split()) <= 12 and not NOT.search(s[:m.start()]): return True   # a heading or a remark: “ARCHIVED”, “(superseded by version 5)”
        for s in self.parts:
            for k in OVER.finditer(s):
                d = first(s[k.end():k.end() + 32])
                if d and span(*d)[1] < self.today: return True
        return False


# ---------- the questions
def _edition(task, want, t, s):
    """Whether the source is about the edition, the version, the year or the day that the task names."""
    body = [(x, bool(stems(x) & want)) for x in s.parts]; near = [x for x, n in body if n] or s.parts; far = [x for x, n in body if not n] if any(n for _, n in body) else []
    words = lambda text: set(re.findall(r'[^\W_]+', text.casefold())); said, asked = words(s.name + ' ' + s.text), words(task); head, close, rest = names(s.name), [n for x in near for n in names(x)], [n for x in far for n in names(x)]; groups = {}
    for n in t: groups.setdefault(n[0], []).append(n)
    for what, mine in groups.items():
        want_, no = [n for n in mine if not n[4]], [n for n in mine if n[4]]
        def same(rows, top=False): return [r for r in rows if r[0] == what or 'year' not in (what, r[0]) and (r[0] == 'version' and '#' not in what and what not in set(NAMES.values()) and (top or what in said) or what == 'version' and r[0] in asked and r[0] not in set(NAMES.values()))]
        hit = lambda rows, of: any(a[1] <= b[2] and b[1] <= a[2] for a in rows for b in of); h, c, r = same(head, True), same(close), same(rest)
        if not want_:
            if hit(h or c, no): return ANOTHER
            continue
        if h:
            if hit(h, want_): continue
            return ANOTHER
        if what == 'year':
            if c and re.search(r'(?<!\w)(?:every|each|any|all) years?|yearly|annual|jedes jahr|jährlich|chaque année|cada año|ogni anno', ' '.join(near), re.I): continue
            if hit(c, want_): continue
            if c: return ANOTHER
            if hit(r, want_): continue
            if s.dated and not any(a[1][:1] <= (s.hi.year,) and (s.lo.year,) <= a[2][:1] for a in want_): return UNCLEAR if s.live else ANOTHER
            continue
        if re.search(r'(?<!\w)(?:all|every|any|alle|jede[rn]?|toutes les|todas las|tutte le) (?:[\w-]+ )?(?:versions?|editions?|models?|versionen|ausgaben|modelle|versiones|versioni)', ' '.join(near), re.I): continue
        if hit(c, want_): continue
        if hit(r, want_):
            if c: return UNCLEAR
            continue
        if c or r: return ANOTHER
    for y, mo, d, *_ in days(task):   # a day or a month, also without its year
        if mo is None: continue
        rows = [[x for x in days(p) if x[1]] for p in [s.name, *near]]; rows = [r for r in rows if r]
        fits = lambda r: any(x[1] == mo and (d is None or x[2] in (None, d)) and (y is None or x[0] in (None, y)) for x in r) or len(r) > 1 and (min(x[1:3] for x in [(v[0], v[1], v[2] or 1) for v in r]) <= (mo, d or 1) <= max(x[1:3] for x in [(v[0], v[1], v[2] or 31) for v in r]))
        if rows and not any(map(fits, rows)): return ANOTHER
    return ''


def number(n):
    """1,200 and 1.200 are 1200; 0,50 is 0.5; 1.2.3 stays as it is."""
    n = n.replace(',', '.') if len(re.findall('[.,]', n)) < 2 else re.sub(r'[.,](?=\d{3}(?!\d))', '', n).replace(',', '.'); n = re.sub(r'^(?!0)(\d{1,3})\.(\d{3})$', r'\1\2', n)
    return n.rstrip('0').rstrip('.') if n.count('.') == 1 else n


@functools.lru_cache(512)
def _said(s):
    """A sentence without the time it is from: its words, its numbers, and whether it says no."""
    cut = s
    for *_, a, b in days(s): cut = cut[:a] + ' ' * (b - a) + cut[b:]
    cut = re.sub(r'(?:%s)\s*(?:%s)?' % (STATE.pattern, YEAR), ' ', cut, flags=re.I) if STATE.search(s) else cut
    return stems(cut), {number(n) for n in re.findall(r'\d+(?:[.,]\d+)*', cut)}, len(NOT.findall(cut)) % 2


def _other(a, b, want, newer):
    """Whether the second source says something else about what was asked. newer: it is surely the newer one; then less is enough."""
    bare = lambda s: stems(re.sub(r'\d+|(?<!\w)(?:copy|kopie|final|neu|new)(?!\w)', ' ', s.document)) - stems('document dokument'); one, two = ([_said(x) for x in s.parts if not want or stems(x) & want] for s in (a, b)); same = False
    for w, n, no in one:
        for v, m, nein in two:
            common = len(w & v)
            if not common or common < NEAR * min(len(w), len(v)) or common < 2 and not (w & want and w & want == v & want): continue
            if n and m and not (n <= m or m <= n) or no != nein: return True
            if not n and not m and w - v and v - w and len(w ^ v) <= 4: return True   # the same sentence with another word: in Berlin, in Munich
            same = same or bool(n & m) or w == v
    if same or not newer: return False
    n, m = (set().union(*(x[1] for x in r)) if r else set() for r in (one, two)); ca, cb = (len(set().union(*(x[0] for x in r)) & want) if r else 0 for r in (one, two))
    if n and m and not n & m and cb >= ca >= min(2, len(want)) and ca: return True   # both answer with figures, and they are others
    return bool(bare(a) and bare(a) == bare(b) and two and [x[:2] for x in one] != [x[:2] for x in two])   # the same document in a newer state


def judge(task, source, others=(), now=None):
    """'' if this source may stand for what was asked, or why not."""
    now = time.time() if now is None else now; task = flat(task)[:4000]; t = names(task); want = stems(re.sub(r'\b\w*\d\w*\b', ' ', task)); s = Source(source, now)
    if source.get('text', source.get('value')) is None or not s.text.strip(): return UNCLEAR   # a source without a word says nothing for or against
    if why := _edition(task, want, t, s): return why
    meant = {n[0] for n in t if not n[4]}; past = bool(PAST.search(task)); there = names(s.name) + ([('year', (s.lo.year,), (s.hi.year, math.inf))] if s.dated and not s.live else []); named = any(a[0] in meant and a[0] in ('year', 'version', 'edition') for a in there)
    if past and not any(r.search(task) for r, _ in LIMITS): return ''   # how it was: then an old source is the right one
    if not named and s.over(): return OLD
    limit = min((d for r, d in LIMITS if r.search(task)), default=None)
    if limit:
        if s.age is not None and s.age > (FRESH if limit == 1 else limit * 86400): return OLD
        if not s.live:
            if s.dated and ((s.today - s.hi).days > limit if limit != 366 else s.hi.year < s.today.year): return OLD
            if not s.dated and s.asks: return UNCLEAR
    for x in others:
        if x is source or x.get('n') is not None and x.get('n') == source.get('n') or x.get('own') or str(x.get('from') or '').startswith('your '): continue
        o = Source(x, now)
        if o.document == s.document and not (s.seen and o.seen) and (o.lo, o.hi) == (s.lo, s.hi) or _edition(task, want, t, o) or o.over(): continue
        number = lambda a, b: any(m[0] == n[0] in ('version', 'edition') and m[1] > n[2] for m in names(a.name) for n in names(b.name)); ahead = lambda a, b: bool(a.lo and b.hi and a.lo > b.hi) or number(a, b)
        if s.seen and o.seen: newer, older = (s.age or 0) > (o.age or 0) and s.name == o.name and s.text != o.text, False
        else: newer, older = ahead(o, s), ahead(s, o)
        if s.seen and o.seen and newer: return OLD
        if not older and _other(s, o, want, newer): return OLD if newer else UNCLEAR
    return ''


if __name__ == '__main__':   # situations as JSON, one in a line: {id, task, source, others, now: "2026-12-31T15:00"}. An answer for each; nothing is kept
    for line in filter(str.strip, sys.stdin):
        x = json.loads(line); why = judge(x['task'], x['source'], x.get('others') or (), datetime.datetime.fromisoformat(x['now']).timestamp() if x.get('now') else None)
        print(json.dumps(dict(id=x.get('id'), answer={'': 'pass', UNCLEAR: 'unclear'}.get(why, why))), flush=True)
