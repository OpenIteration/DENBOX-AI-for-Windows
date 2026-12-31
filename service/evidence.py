"""What an answer in a chat stands on (docs/CHAT_AGENT.md). Shared by all systems; no model, no web and no clock of its own in here.

A fact is what one place said at one moment: the words that stood there, the value in them, where, and when. Sums, comparisons and what is offered for a decision are
worked out from facts and know from which. When a fact changes, everything that stood on it is worked out again and nothing else is.

Money is counted in whole smallest units of its currency. A limit is taken from the person's own words, never from a page and never from a model."""
import datetime, re, unicodedata

SIGNS = {'US$': 'USD', 'CA$': 'CAD', 'C$': 'CAD', 'A$': 'AUD', 'AU$': 'AUD', 'NZ$': 'NZD', 'HK$': 'HKD', 'S$': 'SGD', '$': 'USD', '€': 'EUR', '£': 'GBP', '¥': 'JPY', '₹': 'INR', '₩': 'KRW'}
CODES = ('USD', 'EUR', 'GBP', 'JPY', 'INR', 'KRW', 'CAD', 'AUD', 'NZD', 'CHF', 'SEK', 'NOK', 'DKK', 'PLN', 'CZK', 'HUF', 'SGD', 'HKD', 'CNY', 'MXN', 'BRL', 'KWD', 'BHD', 'JOD', 'OMR', 'TND', 'VND', 'CLP', 'ISK', 'NPR')
PLACES = dict(JPY=0, KRW=0, VND=0, CLP=0, ISK=0, KWD=3, BHD=3, JOD=3, OMR=3, TND=3)   # all others: 2
NAMED = {'dollar': 'USD', 'dollars': 'USD', 'bucks': 'USD', 'euro': 'EUR', 'euros': 'EUR', 'pound': 'GBP', 'pounds': 'GBP', 'yen': 'JPY', 'rupees': 'INR', 'francs': 'CHF'}
_SIGN = '|'.join(re.escape(s) for s in sorted(SIGNS, key=len, reverse=True))
_NUM = r"\d{1,3}(?:[., '\u2019\u00a0\u202f]\d{3})+(?:[.,]\d{1,3})?|\d+(?:[.,]\d{1,3})?"
_CODE = '|'.join(CODES)
MONEY = re.compile(r'(?<![\w.,])(?:(?:(?P<p>%s)\s?)?(?P<a>%s)\s?(?P<x>%s)(?:\s?(?P<c>%s)(?!\w))?|(?P<k>%s)\s?(?P<z>%s)|(?P<y>%s)\s?(?P<b>%s|%s|%s))(?![\w])(?![.,]\d)' % (_CODE, _SIGN, _NUM, _CODE, _CODE, _NUM, _NUM, _SIGN, _CODE, '|'.join(NAMED)), re.I)


def _minor(text, cur):
    """The number in a price as whole smallest units, or None if it cannot be read in one way only."""
    t, places = re.sub(r"[ '\u2019\u00a0\u202f]", '', text), PLACES.get(cur, 2)
    whole, dot, cents = t, '', ''
    if m := re.fullmatch(r'(.*)([.,])(\d+)', t):
        inner = re.findall('[.,]', m[1])
        if len(m[3]) == 3 and not (places == 3 and not inner) and all(s == m[2] for s in inner): pass   # 1,234 and 1.234.567 are thousands
        elif len(m[3]) > places: return None
        else: whole, dot, cents = m[1], m[2], m[3]
        if dot and dot in whole: return None
    whole = re.sub('[.,]', '', whole)
    return int(whole) * 10 ** places + int((cents + '0' * places)[:places] or 0) if whole.isdigit() else None


def moneys(text):
    """Every price in a text: [(currency, smallest units, the words)]."""
    out = []
    for m in MONEY.finditer(unicodedata.normalize('NFC', str(text))):
        mark = m['p'] or m['c'] or m['a'] or m['k'] or m['b']   # “$85.00 CAD”: the letters say which dollars
        cur = SIGNS.get(mark.upper()) or NAMED.get(mark.lower()) or mark.upper()
        n = _minor(m['x'] or m['z'] or m['y'], cur)
        if n is not None: out.append((cur, n, m[0]))
    return out


def money(text):
    """(currency, smallest units) of the one price in a text, or None: two different prices are no price."""
    found = {(c, n) for c, n, _ in moneys(text)}
    return found.pop() if len(found) == 1 else None


def said(amount):
    """A price as it is written in English: $84.72, €5, ¥900."""
    cur, n = amount
    places, sign = PLACES.get(cur, 2), next((s for s, c in SIGNS.items() if c == cur and s not in ('US$', 'C$', 'AU$')), cur + ' ')
    if cur == 'USD': sign = '$'
    whole, cents = divmod(abs(n), 10 ** places)
    return ('-' if n < 0 else '') + sign + format(whole, ',') + ('.%0*d' % (places, cents) if places else '')


# ---- times of day
HOURS = {w: n for n, w in enumerate('zero one two three four five six seven eight nine ten eleven twelve'.split())}
CLOCK = re.compile(r'(?<![\d:.,$€£])(?P<h>\d{1,2}|%s)(?:[:.](?P<m>\d\d))?\s*(?P<p>a\.?m\b\.?|p\.?m\b\.?|o[’\']?clock|uhr)?(?:\s+(?P<d>tonight|this evening|in the evening|this afternoon|in the afternoon|in the morning|this morning))?(?![\w%%])' % '|'.join(list(HOURS)[1:]), re.I)
DAYTIME = {'noon': 720, 'midday': 720, 'mittag': 720, 'midnight': 1440}


def clocks(text, after=None):
    """Every time of day in a text: [(minutes since midnight, the words)]. A bare number is no time. after: minutes; “by six” said at half past four means the next six."""
    out = [(n, m[0]) for w, n in DAYTIME.items() for m in re.finditer(r'\b%s\b' % w, str(text), re.I)]
    for m in CLOCK.finditer(str(text)):
        h, part, day = HOURS.get(m['h'].lower(), None), (m['p'] or '').lower().replace('.', ''), (m['d'] or '').lower()
        h = int(m['h']) if h is None else h
        minute = int(m['m'] or 0)
        if h > 24 or minute > 59 or not (m['m'] or part or day): continue
        if '.' in m[0].strip() and not part and not day: continue   # 5.20 alone can be a price
        if part in ('am', 'pm'):
            if not 1 <= h <= 12: continue
            h = h % 12 + 12 * (part == 'pm')
        elif day and h <= 12: h = h % 12 + 12 * ('morning' not in day)
        elif part.startswith('o') and h < 12 and after is not None and h * 60 + minute < after: h += 12
        out.append((h * 60 + minute, m[0].strip()))
    return out


def clock(text):
    found = {n for n, _ in clocks(text)}
    return found.pop() if len(found) == 1 else None


def oclock(n): return 'midnight' if n in (0, 1440) else '%d:%02d %s' % ((n // 60) % 12 or 12, n % 60, 'pm' if n // 60 % 24 >= 12 else 'am')


# ---- amounts with a unit
UNITS = {'w': ('W', 1), 'watt': ('W', 1), 'watts': ('W', 1), 'kw': ('W', 1000), 'v': ('V', 1), 'volts': ('V', 1), 'a': ('A', 1), 'ma': ('A', .001), 'gb': ('GB', 1), 'tb': ('GB', 1000), 'mb': ('GB', .001), 'mm': ('mm', 1), 'cm': ('mm', 10), 'm': ('mm', 1000),
         'in': ('mm', 25.4), 'inch': ('mm', 25.4), 'inches': ('mm', 25.4), 'kg': ('g', 1000), 'g': ('g', 1), 'lb': ('g', 453.592), 'lbs': ('g', 453.592), 'km': ('mm', 1e6), 'mi': ('mm', 1609344), 'miles': ('mm', 1609344), 'min': ('min', 1), 'minutes': ('min', 1), 'hours': ('min', 60)}
AMOUNT = re.compile(r'(?<![\w.,$€£])(\d+(?:[.,]\d+)?)\s?-?(%s)(?![\w])' % '|'.join(sorted(UNITS, key=len, reverse=True)), re.I)


def amounts(text):
    """[(value in the base unit, base unit, the words)]"""
    return [(float(m[1].replace(',', '.')) * UNITS[m[2].lower()][1], UNITS[m[2].lower()][0], m[0]) for m in AMOUNT.finditer(str(text))]


# ---- what the person asked for
_UNDER = r'(?:under|below|less than|cheaper than|unter|weniger als)'
_MOST = r'(?:at most|up to|(?:no|not|nothing) (?:more than|over|above|exceeding)|without going over|nicht (?:mehr als|über)|maximum(?: of)?|max\.?|within|höchstens|bis zu|maximal)'
_OVER = r'(?:over|more than|above|über|mehr als)'
_LEAST = r'(?:at least|(?:no|not|nothing) (?:less than|under|below|cheaper than)|nicht (?:weniger als|unter)|minimum(?: of)?|mindestens)'
RULES = ((_MOST, 'at most'), (_LEAST, 'at least'), (_UNDER, 'under'), (_OVER, 'over'))   # “not over” before “over”
TAX = re.compile(r'\b(?:incl(?:uding|\.|udes|usive)?|with|after|inkl\.?|inklusive|mit)\s+(?:of\s+)?(?:all\s+)?(?:the\s+)?(?:sales\s+)?(?:tax(?:es)?|vat|mwst|steuern?)\b|\btax(?:es)?[ -](?:included|inclusive)\b|\ball[ -]in\b', re.I)
NOTAX = re.compile(r'(?:\b(?:plus|before|without|excl(?:uding|\.|udes|usive of)?|ex\.?|exkl\.?|ohne|zzgl\.?|not incl(?:uding|uded)?)|\+)\s*(?:all\s+)?(?:the\s+)?(?:applicable\s+)?(?:sales\s+)?(?:tax(?:es)?|vat|mwst|steuern?)\b|\b(?:tax(?:es)?|vat|mwst)\s+(?:is\s+|are\s+)?(?:not included|extra|excluded|added|calculated)\b|\bsub-?total\b', re.I)   # the tax comes on top


LATER = re.compile(r'\b(?:tomorrow|next (?:week|month|\w+day)|(?:on )?(?:mon|tues|wednes|thurs|fri|satur|sun)day|morgen|übermorgen)\b', re.I)


NAMED_DAY = re.compile(r'(?:on )?\w+day', re.I)   # “Friday” can be today


def over(limit, now):
    """Whether a time of today that the person set is over."""
    return limit['what'] == 'ready' and limit.get('day') == 'today' and limit['rule'] in ('by', 'before') and now.hour * 60 + now.minute > limit['value']


_BARE = re.compile(r'\b(?:limit|budget|maximum|spend)\b[^.\d\n$€£]{0,18}(?P<n>\d+(?:[.,]\d{1,2})?)(?![\w:%]|[.,]\d)', re.I)


def limits(text, now=None, old=()):
    """The limits in the person's own words: [dict(what, rule, value, words)]. what: 'total' or 'price' (money), 'ready' (a time today). “under” and “at most” are not the same.
    old: the limits so far; “if my limit were 95” is money of the same kind."""
    text, out = str(text), []
    whole, taken = bool(TAX.search(text)) and not NOTAX.search(text), []
    for words, rule in RULES:
        for m in re.finditer(r'\b%s\s+(?=(?P<v>.{1,24}))' % words, text, re.I):
            if any(a <= m.start() < b for a, b in taken): continue   # “over” in “not over”
            taken.append(m.span())
            if (got := MONEY.match(text, m.end())) and (v := money(got[0])):
                out.append(dict(what='total' if whole else 'price', rule=rule, value=v, words=text[m.start():got.end()].strip()))
    if not out and (m := re.search(r'(?:%s)\s*(?:or (?:less|under|cheaper|below)|max(?:imum)?\b|tops\b|at most|höchstens)' % MONEY.pattern, text, re.I)) and (v := money(m[0])): out.append(dict(what='total' if whole else 'price', rule='at most', value=v, words=m[0].strip()))   # “$90 or less”
    before = next((l for l in old if l['what'] in ('total', 'price')), None)
    if before and not out and (m := _BARE.search(text)) and (n := _minor(m['n'], before['value'][0])): out.append(dict(what=before['what'], rule='at most', value=(before['value'][0], n), words=m[0]))
    after = now.hour * 60 + now.minute if now else None
    for m in re.finditer(r'\b(by|before|until|no later than|bis|vor)\s+(?=\S)', text, re.I):
        near = text[m.end():m.end() + 30]
        found = [(n, w) for n, w in clocks(near, after) if near.lower().startswith(w.lower())]
        if not found and (bare := re.match(r'(\d{1,2}|%s)\b(?![:.]?\d|\s*(?:%%|percent|days?|weeks?|%s))' % ('|'.join(list(HOURS)[1:]), '|'.join(UNITS)), near, re.I)) and m[1].lower() == 'by' and re.match(r'\s*(?:$|[,.;:!?)–-]|(?:today|at|for|and|or|in|on|if|with|under|so|because|please|latest)\b)', near[bare.end():], re.I):
            h = HOURS.get(bare[1].lower(), None); h = int(bare[1]) if h is None else h
            if 1 <= h <= 12 and after is not None: found = [(min((n for n in (h % 12 * 60, h % 12 * 60 + 720) if n > after), default=h % 12 * 60 + 720), bare[0])]
        if found: out.append(dict(what='ready', rule='before' if m[1].lower() in ('before', 'vor') else 'by', value=max(found)[0], words=(m[1] + ' ' + max(found)[1]).strip(), day='later' if LATER.search(text) else 'today'))
    return out


def tells(limit):
    """A limit in words."""
    v = limit['value']
    return '%s %s' % (limit['rule'], said(tuple(v)) if isinstance(v, (tuple, list)) else oclock(v) if limit['what'] == 'ready' else limit.get('words', v)) + (' including tax' if limit['what'] == 'total' else '')


# ---- facts
WHATS = ('total', 'price', 'tax', 'fee', 'extra', 'ready', 'opens', 'closes', 'date', 'place', 'power', 'connector', 'includes', 'needs', 'stock', 'status', 'other')
MONEYS, TIMES = ('total', 'price', 'tax', 'fee', 'extra'), ('ready', 'opens', 'closes')
flat = lambda t: re.sub(r'\s+', ' ', unicodedata.normalize('NFKC', str(t)).replace('’', "'").replace('“', '"').replace('”', '"')).strip()
FIGURES = re.compile(r'\d+(?:[.,:]\d+)*')


def stands(quote, text):
    """The words as they stand in the text, or ''. A quote is taken only if it is really there."""
    q, t = flat(quote), flat(text)
    if not q or len(q) > 400: return ''
    at = t.casefold().find(q.casefold())
    return t[at:at + len(q)] if at >= 0 else ''


def beside(quote, text):
    """The line above a quote that is only a figure, such as a price on a line of its own: '' for all others, and if it stands there more than once."""
    if re.search(r'[^\W\d_]{3}', quote): return ''
    lines = [flat(l) for l in str(text).split('\n') if flat(l)]; at = [n for n, l in enumerate(lines) if l == flat(quote)]
    return lines[at[0] - 1][-120:] if len(at) == 1 and at[0] and re.search(r'[^\W\d_]{3}', lines[at[0] - 1]) else ''


def figures(text): return FIGURES.findall(flat(text))


def pieces(text, most=240):
    """The lines of a text, long ones cut after a sentence, none longer than a quote may be."""
    out = []
    for line in str(text).split('\n'):
        line = line.strip()
        while len(line) > most:
            at = max((m.end() for m in re.finditer(r'[.!?;]\s', line[:most])), default=0) or line.rfind(' ', 0, most) + 1 or most
            out.append(line[:at].strip()); line = line[at:].strip()
        if re.search(r'\w', line): out.append(line)
    return out


_READY = re.compile(r'\b(?:ready|pick(?:ed)?[ -]?up|available|collect(?:ion)?|arriv\w+|deliver\w*|get it|abhol\w*)\b.*\b(?:by|from|at|after|before|ab|bis)\b', re.I)
_LACKS = re.compile(r'\b(?:sold separately|not included|required|requires|nicht enthalten|separat)\b', re.I)
_WITH = re.compile(r'\b(?:included|includes|comes with|in the box|enthalten|inklusive)\b', re.I)
_PLUG = re.compile(r'\b(?:USB-[ABC]|micro[ -]?USB|Lightning|MagSafe(?: \d)?|Thunderbolt(?: \d)?|barrel(?: plug)?)\b', re.I)


def marks(line, lacks=''):
    """What one line says without any doubt: {what: value}. lacks: the lines that name what is missing; a price that names the same thing is an extra."""
    out, m, words = {}, moneys(line), lambda t: set(re.findall(r'[^\W\d_]{4,}', t.casefold())) - {'separately', 'sold', 'included', 'including', 'required', 'requires'}
    if len({(c, n) for c, n, _ in m}) == 1:
        said_, head = m[0][2], line[:line.find(m[0][2])]
        if words(head) & words(lacks): out['extra'] = said_
        elif re.search(r'\b(?:savings?|saved?|you save|discount|off|rabatt|ersparnis)\b', head, re.I): pass   # no price of anything
        elif NOTAX.search(line): out['price'] = said_
        elif TAX.search(line) or re.search(r'\btotal\b|\bgesamt', head, re.I): out['total'] = said_
        elif re.search(r'\b(?:shipping|delivery|fee|versand)\b', head, re.I): out['fee'] = said_
        elif re.match(r'\W*(?:sales )?(?:tax|vat|mwst)\b', head, re.I): out['tax'] = said_
    if len(c := clocks(line)) == 1:
        if re.search(r'\b(?:closes?|open (?:until|till)|schlie\w+)\b', line, re.I): out['closes'] = c[0][1]
        elif _READY.search(line) and not re.search(r'\b(?:until|till|if you order|orders?)\b', line, re.I): out['ready'] = c[0][1]
    if not m:
        if _LACKS.search(line): out['needs'] = _LACKS.sub('', line).strip(' .:,-') or line
        elif _WITH.search(line): out['includes'] = _WITH.sub('', line).strip(' .:,-') or line
    watts = {w: t for w, u, t in amounts(line) if u == 'W'}
    if len(watts) == 1 and 'needs' not in out and 'includes' not in out:
        out['power'] = next(iter(watts.values()))
        if len(p := {x.casefold(): x for x in _PLUG.findall(line)}) == 1: out['connector'] = next(iter(p.values()))
    return out


class Facts:
    """The facts of one conversation about one thing. `list` is kept as it is: a value that changed stays, marked by what took its place."""
    def __init__(self, kept=None):
        self.all = {} if kept is None else kept   # an empty one that was given stays the one of its owner

    def add(self, about, name, what, value, quote, source, at, rev=0, private=False, near=''):
        """source: dict(ref, title, url or app). Returns the number of the fact; the same thing from the same place is one fact."""
        what = what if what in WHATS else 'other'
        for k, f in self.all.items():
            if not f.get('was') and (f['about'], f['name'].casefold(), f['what'], f['source'].get('url') or f['source'].get('app')) == (about, name.casefold(), what, source.get('url') or source.get('app')) and (what not in ('other', 'includes', 'needs', 'extra', 'status') or f['quote'] == quote):
                if f['quote'] == quote: f['at'] = at; return k
                return self.change(k, value, quote, at, rev)[0]
        k = 'E%d' % (len(self.all) + 1)
        self.all[k] = dict(about=about, name=name, what=what, value=value, quote=quote, source=source, at=at, rev=rev, private=bool(private), **(dict(near=near) if near else {}))
        return k

    def change(self, k, value, quote, at, rev):
        """The same place says something else now. Returns (the new fact, the old one)."""
        old = self.all[k]
        n = 'E%d' % (len(self.all) + 1)
        self.all[n] = dict(old, value=value, quote=quote, at=at, rev=rev, before=k)
        old['was'] = n
        return n, k

    def now(self, **like): return {k: f for k, f in self.all.items() if not f.get('was') and all(f.get(a) == b for a, b in like.items())}

    def latest(self, k):
        while self.all.get(k, {}).get('was'): k = self.all[k]['was']
        return k


def again(fact, text):
    """Looks for the same words with other figures on a page that was read anew: ('same',), ('changed', value, quote) or ('gone',). No model: a figure that moved is found by the words around it."""
    t, q = flat(text), fact['quote']
    alone = re.compile(r'(?<![\w])(?<!\d[.,:])' + re.escape(q) + r'(?!\w)(?![.,:]\d)', re.I) if re.match(r'\w', q) and re.search(r'\w$', q) else re.compile((r'(?<!\w)' if re.match(r'\w', q) else '') + re.escape(q) + (r'(?!\w)(?![.,:]\d)' if re.search(r'\w$', q) else ''), re.I)
    if fact.get('near') and not re.search(r'[^\W\d_]{3}', q):   # a figure that stands alone is known by the line above it
        got = again(dict(quote=fact['near'] + ' ' + q, value=fact['value']), text)
        return got if got[0] != 'changed' else ('changed', got[1], got[2][len(fact['near']):].strip())
    if not re.search(r'[^\W\d_]{3}', q): return ('same',) if [flat(l).casefold() for l in str(text).split('\n')].count(q.casefold()) == 1 else ('gone',)   # only as the one line that it was
    if alone.search(t): return ('same',)
    parts, marks = FIGURES.split(q), FIGURES.findall(q)
    if not marks or not re.search(r'\w{3}', ''.join(parts)): return ('gone',)
    found = {m.groups() + (m[0],) for m in re.finditer(r'(?<![\d])(?<!\d[.,:])(\d+(?:[.,:]\d+)*)(?!\d)'.join(re.escape(p) for p in parts), t, re.I)}
    if len(found) != 1: return ('gone',)
    *new, quote = found.pop()
    value, i = fact['value'], 0
    swap = dict(zip(marks, new)) if len(set(marks)) == len(marks) else None
    if swap is None: return ('gone',)
    return 'changed', FIGURES.sub(lambda m: swap.get(m[0], m[0]), value), quote


# ---- offers side by side
def quantity(fact):
    """What a fact can be compared by: ('money', currency, units), ('time', minutes), ('amount', unit, value) or None."""
    w, v = fact['what'], fact['value']
    if w in MONEYS: m = money(v) or money(fact['quote']); return m and ('money', *m)
    if w in TIMES: c = clock(v); return None if c is None else ('time', c)
    a = {(round(x, 6), u) for x, u, _ in amounts(v)}
    if len(a) == 1: x, u = a.pop(); return 'amount', u, x
    return None


def keeps(value, rule, limit): return dict(under=value < limit, over=value > limit, before=value < limit, by=value <= limit).get(rule, value <= limit if rule == 'at most' else value >= limit)


def offers(facts, limits_, have=()):
    """Every offer against the limits and against what the thing itself needs: [dict(name, state 'fits' | 'no' | 'open', total, why [...], open [...], facts [...])], the cheapest that fits first.
    have: what the person already has (“a cable”): an extra or a need with these words counts no more."""
    live, out = facts.now(), []
    names = list(dict.fromkeys(f['name'] for f in live.values() if f['about'] == 'offer'))
    needs = [(k, f) for k, f in live.items() if f['about'] == 'asked' and f['what'] in ('power', 'connector')]
    owns = [h.casefold() for h in have if h.strip()]
    mine = lambda text: any(re.search(r'\b%ss?\b' % re.escape(h.rstrip('s')), text.casefold()) for h in owns)
    for name in names:
        own = {k: f for k, f in live.items() if f['about'] == 'offer' and f['name'] == name}
        row = dict(name=name, state='', total=None, why=[], open=[], facts=[], sum=[])
        of = lambda w: [(k, f) for k, f in own.items() if f['what'] == w]
        use = lambda k: row['facts'].append(k) or k
        # what it costs in the end
        total, price, sure = of('total'), of('price'), True
        base = total or price
        if len({quantity(f) for _, f in base}) > 1: row['open'].append('its pages name different prices'); base = []
        if base:
            k, f = base[0]; q = quantity(f)
            if q:
                amount = [q[1], q[2]]; use(k); row['sum'].append((said((q[1], q[2])), 'the total' if total else 'the price'))
                if not total and not TAX.search(f['quote']):
                    if taxes := of('tax'):
                        for k, f in taxes + of('fee'):
                            q = quantity(f)
                            if q and q[1] == amount[0]: amount[1] += q[2]; use(k); row['sum'].append((said((q[1], q[2])), f['what']))
                            else: sure = False
                    else: sure = False
                for k, f in of('extra'):
                    if mine(f['quote'] + ' ' + f['value']): continue
                    q = quantity(f)
                    if q and q[1] == amount[0]:
                        amount[1] += q[2]; use(k); row['sum'].append((said((q[1], q[2])), 'what it needs besides'))
                        if not TAX.search(f['quote']) and total: sure = False
                    else: sure = False
                row['total'], row['sure'] = tuple(amount), sure
        for k, f in of('needs'):
            use(k)
            if mine(f['value'] + ' ' + f['quote']) or any(set(re.findall(r'\w{4,}', f['value'].casefold())) & set(re.findall(r'\w{4,}', i['value'].casefold())) for _, i in of('includes')): continue
            if not of('extra'): row['open'].append('it also needs %s, and its price is not known' % f['value'])
        for l in limits_:
            if l['what'] in ('total', 'price'):
                cur, most = l['value']
                if not row['total']: row['open'].append('its price is not known'); continue
                if row['total'][0] != cur: row['open'].append('its price is in another currency'); continue
                n = row['total'][1]
                if not keeps(n, l['rule'], most):
                    row['why'].append('%s is %s' % (said((cur, n)), 'exactly the limit, not under it' if n == most else said((cur, abs(n - most))) + (' over' if n > most else ' under') + ' your limit'))
                elif l['what'] == 'total' and not row['sure']: row['open'].append('its total with tax is not known')
            if l['what'] == 'ready':
                times = [(k, q) for k, f in of('ready') if (q := quantity(f))]
                if not times: row['open'].append('it is not known when it is ready'); continue
                k, q = max(times, key=lambda t: t[1][1]); use(k); when = LATER.search(own[k]['quote'])
                if when and l.get('day') == 'today' and not NAMED_DAY.fullmatch(when[0]): row['why'].append('ready only later: “%s”' % own[k]['quote'][:80]); continue
                if when and l.get('day') == 'today': row['open'].append('it is ready on a day that has to be checked: “%s”' % own[k]['quote'][:80]); continue
                if not keeps(q[1], l['rule'], l['value']): row['why'].append('ready by %s, too late for %s' % (oclock(q[1]), oclock(l['value'])))
        for nk, need in needs:
            have_ = of(need['what'])
            if not have_: row['open'].append('its %s is not known' % need['what']); continue
            k, f = have_[0]; use(k); use(nk)
            if need['what'] == 'power':
                a, b = quantity(f), quantity(need)
                if not a or not b or a[1] != b[1]: row['open'].append('its power is not known')
                elif a[2] < b[2]: row['why'].append('it gives %s, and %s is needed' % (f['value'], need['value']))
            elif not set(re.findall(r'[a-z0-9]+(?:-[a-z0-9]+)?', need['value'].casefold())) & set(re.findall(r'[a-z0-9]+(?:-[a-z0-9]+)?', f['value'].casefold())): row['why'].append('it has %s, and %s is needed' % (f['value'], need['value']))
        for k, f in of('stock') + of('status'):
            if re.search(r'\b(out of stock|sold out|unavailable|not available|closed|cancel+ed|0 (?:left|in stock))\b', f['value'] + ' ' + f['quote'], re.I): use(k); row['why'].append(f['value'])
        row['state'] = 'no' if row['why'] else 'open' if row['open'] else 'fits'
        row['open'] = list(dict.fromkeys(row['open'])); row['facts'] = list(dict.fromkeys(row['facts']))
        out.append(row)
    return sorted(out, key=lambda r: (('fits', 'open', 'no').index(r['state']), r['total'][1] if r['total'] else 1 << 60, r['name']))


def moved(facts, new, limits_, have=()):
    """What one changed fact means for the person, in one or two sentences."""
    f = facts.all[new]; old = facts.all[f['before']]
    a, b = quantity(old), quantity(f)
    who = f['name'] or 'This'
    if a and b and a[0] == b[0] == 'money' and a[1] == b[1] and a[2] != b[2]:
        out = '%s went %s by %s.' % (who, 'up' if b[2] > a[2] else 'down', said((b[1], abs(b[2] - a[2]))))
        row = next((r for r in offers(facts, limits_, have) if r['name'] == f['name']), None)
        for l in limits_:
            if row and row['total'] and l['what'] in ('total', 'price') and l['value'][0] == row['total'][0]:
                over = row['total'][1] - l['value'][1]
                if not keeps(row['total'][1], l['rule'], l['value'][1]): out += ' That puts it exactly at your limit, which is not under it.' if not over else ' That puts it %s %s your limit.' % (said((row['total'][0], abs(over))), 'over' if over > 0 else 'under')
        return out
    if a and b and a[0] == b[0] == 'time' and a != b:
        out = '%s: now %s instead of %s.' % (who, oclock(b[1]), oclock(a[1]))
        for l in limits_:
            if l['what'] == 'ready' and f['what'] == 'ready' and not keeps(b[1], l['rule'], l['value']): out += ' That is too late for %s.' % oclock(l['value'])
        return out
    return '%s: now “%s” instead of “%s”.' % (who, f['value'], old['value'])


def touched(changed, needs):
    """Which of `needs` {name: [facts]} stand on a fact that changed. The rest is left alone."""
    changed = set(changed)
    return [n for n, on in needs.items() if changed & set(on)]


def stamp(at): return oclock((d := datetime.datetime.fromtimestamp(at)).hour * 60 + d.minute)
