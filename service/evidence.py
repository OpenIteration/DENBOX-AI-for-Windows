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


_NOTED = re.compile(r'(?:(?<=\d[.,]\d\d)|(?<=[$€£¥]))[⁰¹²³⁴⁵⁶⁷⁸⁹]+(?!\w)')   # “$14.50¹”: a small figure behind a price points to a note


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
    for m in MONEY.finditer(_NOTED.sub(' ', unicodedata.normalize('NFC', str(text)))):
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
_MOST = r'(?:at most|up to|(?:no|not|nothing) (?:more(?: expensive)? than|higher than|over|above|exceeding)|without going over|nicht (?:mehr als|über|teurer als|höher als)|maximum(?: of)?|max\.?|within|höchstens|bis zu|maximal)'
_OVER = r'(?:over|(?:more(?: expensive)?|higher|greater|pricier|dearer) than|above|beyond|past|exceed(?:s|ing)?|über|mehr als|teurer als|höher als)'
_LEAST = r'(?:at least|(?:no|not|nothing) (?:less than|under|below|cheaper than)|nicht (?:weniger als|unter)|minimum(?: of)?|mindestens)'
RULES = ((_MOST, 'at most'), (_LEAST, 'at least'), (_UNDER, 'under'), (_OVER, 'over'))   # “not over” before “over”
_NO = r"(?:\b(?:not|cannot|cant|dont|wont|never|no|none|nothing|nobody|neither|nor|hardly|barely|scarcely|kaum|without|avoid\w*|refus\w*|hate|dislike|rather not|prevent\w*|stop|keep me from|nicht|nichts|kein\w*|nie|niemals|keinesfalls|keineswegs|ohne|ungern|weder|vermeid\w*)\b|n['’]t\b)"
_EASY = re.compile(r"\b(?:mind|care|matters?|bothers?|no (?:problem|issue)|egal|stört|ausmach\w*|macht (?:mir )?nichts|kein problem)\b(?!.*%s)" % _NO, re.I)   # “I don't mind paying more than” sets no limit
_ELSE = re.compile(r"\b(?:if|unless|when(?:ever)?|once|in case|as soon as|falls|wenn|sobald|außer|sofern)\b[^,;]*$", re.I)
_BEHIND = re.compile(r"\s*(?:(?:(?!but\b|and\b|that\b|which\b|with\b|for\b|if\b|aber\b|und\b|der\b|die\b|das\b|mit\b|für\b|wenn\b|falls\b|because\b|weil\b)[^\s,;]+\s+){0,5}?(?:not|\w*n['’]t|never|too (?:much|expensive|high|dear|pricey)|out of (?:the question|my \w+)|out|raus|nicht|nie|niemals|zu (?:viel|teuer|hoch)|kein\w*)\b|\s*[,?!–-]?\s*(?:(?:is |ist |that is |das ist )?(?:too|zu) (?:much|expensive|high|viel|teuer|hoch)|no way|no,? thanks?|no(?=\W*$)|nein|forget|skip|leave|lass|vergiss|ignore|ignorier\w*)\b)", re.I)
_ASKED = re.compile(r"\W*(?:(?:and|but|so|ok|okay|und|aber|also)\W+)*(?:why(?! (?:not|don['’]t|can['’]t)\b)|how come|warum(?! nicht\b)|wieso(?! nicht\b)|weshalb)\b", re.I)


def _meant(rule, text, a, b):
    """What “over” or “under” means with the words around it: a rule, or '' for no limit at all. a, b: from where the words and their amount go to where. “I don't want to spend more than” is the most, wherever its “not” stands;
    a least amount lifts what protects the person, so it is taken only from words that nothing speaks against."""
    ahead = re.split(r"[.!?;\n](?:\s|$)|\b(?:but|however|instead|aber|sondern|jedoch|stattdessen)\b|,\s*(?=(?:(?:please|bitte|just|so)\s+)?(?:show|find|get|give|buy|look|i want|i need|i['’]d like|zeig|such|finde|kauf|ich will|ich möchte|ich brauche|one|an?|ein\w*)\b(?!.*%s))" % _NO, text[:a], flags=re.I)[-1]
    whole = re.split(r'[.!;\n](?:\s|$)|\?(?=\s+\S)', text[:a])[-1]
    if _ASKED.match(whole): return ''   # “Why is that one over $300?” asks, and sets nothing
    ahead = re.sub(r'^\W*(?:no|nope|nein|ne|nee)\s*[,.!–-]+\s*', '', ahead, flags=re.I)
    if rule == 'under': return 'at least' if re.search(r"(?:%s)\s*(?:(?:want|buy|show me|take|look at|go|spend|pay|will|möchte|kaufe|zeig mir)\s+)*(?:(?:anything|any|ones?|something|etwas)\s+)*$" % _NO, ahead, re.I) else rule
    if rule != 'over': return rule
    if _EASY.search(ahead): return ''
    return 'at most' if re.search(_NO, ahead, re.I) or _ELSE.search(ahead) or _BEHIND.match(text[b:]) else rule
TAX = re.compile(r'\b(?:incl(?:uding|\.|udes|usive)?|with|after|inkl\.?|inklusive|mit)\s+(?:of\s+)?(?:all\s+)?(?:the\s+)?(?:sales\s+)?(?:tax(?:es)?|vat|mwst|steuern?)\b|\btax(?:es)?[ -](?:included|inclusive)\b|\ball[ -]in\b', re.I)
NOTAX = re.compile(r'(?:\b(?:plus|before|without|excl(?:uding|\.|udes|usive of)?|ex\.?|exkl\.?|ohne|zzgl\.?|not incl(?:uding|uded)?)|\+)\s*(?:all\s+)?(?:the\s+)?(?:applicable\s+)?(?:sales\s+)?(?:tax(?:es)?|vat|mwst|steuern?)\b|\b(?:tax(?:es)?|vat|mwst)\s+(?:is\s+|are\s+)?(?:not included|extra|excluded|added|calculated)\b|\bsub-?total\b', re.I)   # the tax comes on top


LATER = re.compile(r'\b(?:tomorrow|next (?:week|month|\w+day)|(?:on )?(?:mon|tues|wednes|thurs|fri|satur|sun)day|morgen|übermorgen)\b', re.I)


_MONATE_ = {w: n for n, ws in enumerate(('jan january januar', 'feb february februar', 'mar march mär märz', 'apr april', 'may mai', 'jun june juni', 'jul july juli', 'aug august', 'sep sept september', 'oct october okt oktober', 'nov november', 'dec december dez dezember'), 1) for w in ws.split()}
_DATED = re.compile(r'(?<!\d)(?:20\d\d-(?P<im>\d\d)-(?P<id>\d\d)|(?P<m>%(m)s)\.?\s(?P<d>\d{1,2})(?:st|nd|rd|th)?(?![\d:]|\s?[ap]\.?m\b)|(?P<d2>\d{1,2})(?:st|nd|rd|th|\.)?\s(?:of\s)?(?P<m2>%(m)s)(?!\w)|(?P<a>\d{1,2})/(?P<b>\d{1,2})(?:/\d{2,4})?(?!\d)|(?P<d3>\d{1,2})\.(?P<m3>\d{1,2})\.(?!\d\s?(?:uhr|am|pm)))' % dict(m='|'.join(sorted(_MONATE_, key=len, reverse=True))), re.I)
_AFTER = re.compile(r"\b(?:in|within|innerhalb(?: von)?|takes?|dauert|nach|after) (?:\w+ )?(?:\d+|one|two|three|four|five|a|an?other|einem|zwei|drei|vier|fünf)(?:\s?(?:-|–|to|or|bis|oder)\s?\d+)? (?:business |working |more |full )?(?:days?|weeks?|tage?n?|wochen?|werktage?n?)\b|\b\d+(?:\s?(?:-|–|to|bis)\s?\d+)? (?:business |working )?(?:days?|weeks?|werktage?n?|tage?n?)\b|\b(?:the )?(?:next|following) (?:business |working )?day\b|\bnächste\w* (?:werk)?tag\b", re.I)


def another_day(text, on):
    """Whether a line about a time speaks of another day than `on` (a date as text, '' if it is not known): 'later', 'open' if that has to be checked, or ''."""
    days = [set(filter(lambda x: 1 <= x[0] <= 12 and 1 <= x[1] <= 31, {(int(m['im']), int(m['id']))} if m['im'] else {(_MONATE_[(m['m'] or m['m2']).lower()], int(m['d'] or m['d2']))} if m['m'] or m['m2'] else {(int(m['a']), int(m['b'])), (int(m['b']), int(m['a']))} if m['a'] else {(int(m['m3']), int(m['d3']))})) for m in _DATED.finditer(str(text))]; days = [d for d in days if d]
    if days:
        if not on: return 'open'
        today = (int(on[5:7]), int(on[8:10])); same = [today in d for d in days]
        return '' if all(same) else 'open' if any(same) or any(0 < (today[0] * 31 + today[1] - m * 31 - d) % 372 < 120 for x in days for m, d in x) else 'later'   # one that is over says nothing about today
    return 'open' if _AFTER.search(str(text)) and not re.search(r'\b(?:today|heute|tonight)\b', str(text), re.I) else ''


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
            if (got := MONEY.match(text, m.end())) and (v := money(got[0])) and (means := _meant(rule, text, m.start(), got.end())):
                out.append(dict(what='total' if whole else 'price', rule=means, value=v, words=text[m.start():got.end()].strip()))
    if not out and (m := re.search(r"%s\s*(?:(?:%s)[^.,;\n]{0,24}?(?:exceed\w*|überschr\w+|überst\w+)|(?=\w*\s*(?:überschr|überst)))" % (MONEY.pattern, _NO), text, re.I)) and (m[0].split()[-1].lower().startswith(('ex', 'üb')) or re.search(_NO + r'[^.,;\n]*$', text[:m.start()], re.I)) and (v := money(m[0])): out.append(dict(what='total' if whole else 'price', rule='at most', value=v, words=m[0].strip()))   # “300 Euro nicht überschreiten”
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
        if found: out.append(dict(what='ready', rule='before' if m[1].lower() in ('before', 'vor') else 'by', value=max(found)[0], words=(m[1] + ' ' + max(found)[1]).strip(), day='later' if LATER.search(text) else 'today', **({'on': now.date().isoformat()} if now else {})))
    return out


def tells(limit):
    """A limit in words."""
    v = limit['value']
    return '%s %s' % (limit['rule'], said(tuple(v)) if isinstance(v, (tuple, list)) else oclock(v) if limit['what'] == 'ready' else limit.get('words', v)) + (' including tax' if limit['what'] == 'total' else '')


# ---- facts
WHATS = ('total', 'price', 'tax', 'fee', 'extra', 'ready', 'opens', 'closes', 'date', 'place', 'power', 'connector', 'includes', 'needs', 'stock', 'status', 'other')
MONEYS, TIMES = ('total', 'price', 'tax', 'fee', 'extra'), ('ready', 'opens', 'closes')
_RAISED, _HALF = '⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻', {'½': '.5', '¼': '.25', '¾': '.75', '⅛': '.125', '⅜': '.375', '⅝': '.625', '⅞': '.875', '⅕': '.2', '⅖': '.4', '⅗': '.6', '⅘': '.8'}
_SMALL = _RAISED + '₀₁₂₃₄₅₆₇₈₉' + ''.join(_HALF) + '⅐⅑⅒⅓⅔⅙⅚'   # as a usual figure each of them would make another number of the one beside it: 1½ is not 11/2, and 10³ is not 103
flat = lambda t: re.sub(r'\s+', ' ', re.sub('[^%s]+' % _SMALL, lambda m: unicodedata.normalize('NFKC', m[0]), str(t)).replace('’', "'").replace('“', '"').replace('”', '"')).strip()
FIGURES = re.compile(r'\d+(?:[.,:]\d+)*[%s]*|[%s]+' % (_SMALL, _SMALL[22:]))


def worth(text):
    """A text with 1½ as 1.5 and 10³ as 1000, to compare its figures. A small figure after a letter belongs to the word (m2), and one after a price or a longer number points to a note and is no part of it."""
    text = flat(text)
    if not re.search('[%s]' % _SMALL, text): return text
    text = re.sub(r'(?<![\d.,])10([⁺⁻]?)([⁰¹²³⁴⁵⁶⁷⁸⁹]{1,2})(?![%s])' % _RAISED, lambda m: (lambda n: m[0] if n > 15 else '0.' + '0' * (n - 1) + '1' if m[1] == '⁻' and n else str(10 ** n))(int(unicodedata.normalize('NFKC', m[2]))), text)
    text = re.sub(r'(?<![\d.,])(\d+)?(?:(?<=\d)\s)?([%s])' % ''.join(_HALF), lambda m: (m[1] or '0') + _HALF[m[2]], text)
    text = re.sub(r'(?<=[^\W\d_%s])[%s]+' % (_SMALL, _SMALL[:22]), lambda m: unicodedata.normalize('NFKC', m[0]), text)
    return re.sub(r'(\d[.,]\d+|\d{3,})[%s]+' % _RAISED, r'\1', text)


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


def figures(text): return FIGURES.findall(worth(text))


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


# ---- whether a sentence is carried by the words that it is said to stand on. No model in here: figures with their unit and scale, names, days, what is told to have happened, “not”, and “may” or “will”.
# A line is a group of words that a careful reader takes for one another, English and German, in small letters without marks (plain()). '!': what is told would be another thing with a word of another group, so the group itself has to stand in the quote.
_GROUPS = '''!killed kill\\w*|dead|deaths?|died?|dies|dying|fatal\\w*|lost (?:his|her|their) li\\w+|tot|tote\\w*|todes\\w*|getotet|starb\\w*|gestorben|sterben|ums leben
!injured injur\\w+|hurt\\w*|wounded|wounds|verletzt\\w*|verletzung\\w*|verletzte
!missing missing|unaccounted for|vermisst\\w*|verschollen
!arrested arrest\\w*|detain\\w*|(?:in|into) custody|festgenommen|nahm\\w* .{0,40}\\bfest|festnahme\\w*|verhaftet\\w*|verhaftung\\w*|gefasst
!freed freed|set free|freigelassen|freilassung|auf freiem fuss
!fled escap\\w*|fled|flee\\w*|gefloh\\w*|gefluchtet|entkam\\w*|entkommen
!shot shot|shoot\\w*|gunfire|gunman|erschoss\\w*|schusse?|geschossen
!found found(?! that)|discover\\w*|located|gefunden|entdeckt\\w*|aufgespurt
!rescued rescu\\w*|saved|to safety|gerettet\\w*|rettung\\w*|geborgen|in sicherheit
!evacuated evacuat\\w*|to safety|evakuier\\w*|in sicherheit
!collapsed collaps\\w*|cav(?:ed|ing) in|gave way|eingesturzt\\w*|einsturz\\w*|sturzte\\w* .{0,30}\\bein
!failed fail(?:ed|s|ure)?|gescheitert|scheiter\\w*|versagt\\w*
!destroyed destroy\\w*|burn\\w* (?:to the ground|down)|gutted|wiped out|zerstort\\w*|niedergebrannt|abgebrannt|vernichtet
!damaged damag\\w*|beschadig\\w*|schaden
!closed clos(?:ed|es|e|ing|ure|ures)|shut\\w*|offline|out of (?:service|operation)|zu(?=\\s*(?:$|[.,;]))|gesperrt\\w*|sperr\\w*|vollsperrung|geschlossen\\w*|schliess\\w*|dicht
!open lauft .{0,30}\\bwieder|flights (?:have )?resumed|open\\w*|reopen\\w*|resum\\w*|back in (?:service|operation)|wieder in betrieb|geoffnet\\w*|offnet\\w*|offnung\\w*|offen|eroffnet\\w*|freigegeben|auf
!resigned resign\\w*|step(?:s|ped|ping)? (?:down|aside)|quits?|quitting|zuruckgetreten|zuruck(?:zu)?treten|rucktritt\\w*|tr(?:itt|at|eten) .{0,40}\\bzuruck
!dismissed dismiss\\w*|sack(?:ed|s|ing)|fired|ousted|entlass\\w*|entliess\\w*|gefeuert|trenn(?:t|te|en) sich .{0,20}\\bvon
!steady unchanged|stead(?:y|ily)|kept|keeps?|keeping|(?:left|leaves|leaving|held|holds) .{0,40}\\b(?:rates?|at|in place|the same)|stands|remain\\w*|stay\\w*|unverandert|bleib\\w*|blieb\\w*|liess\\w*|belass\\w*|belie(?:ss|ssen)
!rose rise[sn]?|rising|rose|increas\\w*|grew|grow[sn]?|growing|growth|went up|go(?:es)? up|gone up|climb\\w*|surg\\w*|jump\\w*|rais\\w*|higher|stieg\\w*|steig\\w*|gestiegen\\w*|erhoh\\w*|anstieg\\w*|zugenommen|wuchs\\w*|gewachsen|teurer
!fell fell|fall(?:s|ing|en)?|drop\\w*|declin\\w*|decreas\\w*|went down|go(?:es)? down|gone down|lower\\w*|reduc\\w*|shr(?:ank|ink\\w*|unk)|plung\\w*|slump\\w*|fiel\\w*|fallt|gefallen|gesunken|sinkt|sinken|sank(?=.{0,60}\\b(?:auf|um|prozent)\\b)|ruckgang|abgenommen|billiger|eas(?:ed|es|ing)|slow(?:ed|s|ing)|verlangsam\\w*
!sank sank|sunk|sinks?|sinking|capsiz\\w*|gesunken|unterg(?:ing|egangen)|gekentert|kenterte
!cut cut(?:s|ting)?|eliminat\\w*|lay(?:s|ing)? off|laid off|layoffs?|axe[ds]?|slash\\w*|streich\\w*|gestrichen|abbau\\w*|baut\\w* .{0,40}\\bab|kurz(?:t|en|ung|ungen)
!approved vot\\w* .{0,20}\\bin favou?r|stimmt\\w* .{0,20}\\bfur|approv\\w*|pass(?:ed|es)|adopt(?:ed|s)|accept\\w*|vot(?:ed|es) (?:for|in favou?r)|backed|green light|beschloss\\w*|beschlossen\\w*|beschliesst|genehmig\\w*|verabschiedet\\w*|zugestimmt|stimmt\\w* .{0,40}\\bzu|stattgegeben|gebilligt|angenommen|bewilligt\\w*
!agreed agree\\w*|deal|einig\\w*|geeinigt|vereinbar\\w*|abkommen
!rejected reject\\w*|den(?:y|ied|ies)|dismiss\\w*|threw out|thrown out|refus\\w*|turn(?:ed|s) down|vot(?:ed|es) against|block(?:ed|s)|abgewiesen|wies\\w* .{0,60}\\bab|weist .{0,60}\\bab|abgelehnt\\w*|lehn(?:t|te|en|ten) .{0,60}\\bab|zuruckgewiesen
!overturned overturn\\w*|struck down|revers(?:ed|es)|annul\\w*|aufgehoben|gekippt
!won win(?:s|ning|ner|ners)?|won|(?:prize|award|title|medal) (?:goes|went) to|award(?:ed|s)|beat(?:s|en|ing)?|defeat(?:ed|s)|victor\\w*|gewann\\w*|gewonnen|gewinnt|sieg\\w*|besieg\\w*|schlug\\w*
!lost lose[sr]?|losing|lost (?!power|electricity)|loss(?:es)?|verlor\\w*|verlier\\w*|niederlage\\w*|verlust\\w*
!banned ban(?:s|ned|ning)?|prohibit\\w*|forbid\\w*|forbidden|outlaw\\w*|verbot\\w*|verbiet\\w*|untersag\\w*
!allowed allow\\w*|permit(?:s|ted)?|legali[sz]\\w*|erlaub\\w*|zugelassen|gestattet
!began beg[aiu]n\\w*|start(?:s|ed|ing)?|launch\\w*|take effect|takes effect|(?:come|came|comes) into force|commenc\\w*|walk(?:ed|s|ing)? (?:off|out)|begonnen|beginn\\w*|begann\\w*|gestartet|startet\\w*|in kraft|(?<=ab )freitag|gilt|gelten
!ended end(?:s|ed|ing)?|stop(?:s|ped|ping)?|halt(?:s|ed)?|finish\\w*|call(?:ed|s)? off|suspend\\w*|over|endet\\w*|beendet\\w*|ende|gestoppt|eingestellt|vorbei
!cancelled cancel\\w*|call(?:ed|s)? off|scrap(?:ped|s)|abgesagt\\w*|gestrichen|ausgefallen|fall(?:t|en) .{0,30}\\baus|storniert
!delayed delay\\w*|postpon\\w*|push(?:ed|es) back|(?:moved|pushed) (?:back )?to|put off|verschoben|verschieb\\w*|verspat\\w*|vertagt
!burning fires?|burn\\w*|blaze|ablaze|flames|wildfires?|brand\\w*|\\w*brand|feuer\\w*|brannte\\w*|gebrannt|flammen
!exploded explo\\w+|blasts?|blew up|bomb\\w*|gesprengt
!crashed crash\\w*|collid\\w*|collision|accident\\w*|derail\\w*|(?:hit|struck|strikes|hits)|unfall\\w*|ungluck\\w*|\\w+ungluck|zusammenstoss|kollision|kollidiert\\w*|entgleist\\w*
!flood flood\\w*|inundat\\w*|flut\\w*|hochwasser\\w*|uberschwemm\\w*|uberflut\\w*
!quake (?:earth)?quakes?|tremors?|seismic|\\w*beben
!storm storms?|hurricanes?|typhoons?|cyclones?|tornado\\w*|sturm\\w*|orkan\\w*|unwetter\\w*
!walkout strikes?(?! (?:the|a)\\b)|walkouts?|walk(?:ed|s|ing)? (?:off|out)|industrial action|\\w*streik\\w*
!attacked attack\\w*|assault\\w*|invad\\w*|invasion|raid\\w*|airstrikes?|angriff\\w*|angegriffen|uberfall\\w*|uberfallen|attackiert\\w*
!continues continu\\w*|go(?:es|ing)? on|ongoing|carr(?:y|ies) on|resum\\w*|geht\\w* .{0,30}\\bweiter|dauer(?:t|n) an|halt(?:en)? an|fortgesetzt|fortsetz\\w*|lauft weiter
!fought battl\\w*|fight\\w*|fought|put(?:ting)? out|extinguish\\w*|tackl\\w*|losch\\w*|bekampf\\w*|kampf\\w*
!halted (?:is|are|do|does|did|was|were) not (?:run|sail|fly|operat)\\w*|(?:fahr|fahrt|fahren|verkehr|flieg)\\w* (?:\\w+ ){0,5}nicht|\\w*verkehr\\w* .{0,20}eingestellt|(?:service|traffic|operations?) (?:is |was |has been |are )?(?:suspended|halted|stopped|interrupted)|no (?:trains|flights|buses|ferries)|unterbrochen|fahr\\w* (?:\\w+ ){0,3}kein\\w*|kein\\w* (?:\\w+ )?(?:zuge|fluge|busse|fahren)
!outage (?:without|no|lost|lose|losing) (?:power|electricity)|(?:power|electricity) (?:cuts?|outages?)|blackouts?|ohne strom|stromausf\\w*|kein\\w* strom
!safe safe|safely|safety|secure|sicher
!unsafe unsafe|danger\\w*|hazard\\w*|unsicher|gefahr\\w*|(?:at|poses? a) risk
!cured cur(?:ed|es)|heal(?:ed|s)|geheilt\\w*|heilt\\w*
!sales sales|revenues?|turnover|umsatz\\w*
!profit profits?|profitable|earnings|gewinne?s?
!broken brok(?:e|en)|breach\\w*|violat\\w*|gebrochen|bruch|verstoss\\w*
!bought buy(?:s|ing)?|bought|acquir\\w*|acquisition|purchas\\w*|takeover|t(?:ake|ook|akes) over|kauf(?:t|te|en)|gekauft|ubernahme|ubernommen|ubernimmt|erworben
!sold sells?|selling|sold|verkauf\\w*
!sued su(?:ed|es|ing)|lawsuits?|verklag\\w*
!convicted convict\\w*|guilty|sentenc\\w*|jailed|verurteil\\w*|schuldig\\w*
!acquitted acquit\\w*|not guilty|freigesprochen|freispruch
!charged charged(?= with| over)|indict\\w*|angeklagt|anklage
!elected elect(?:ed|s|ion|ions)|gewahlt|wahl(?:en)?
!sick sick\\w*|ill(?:ness|nesses)?|infect\\w*|disease|krank\\w*|infiziert\\w*|erkrank\\w*
!recovered recover(?:ed|y)|genesen|erholt\\w*
!caused caus(?:ed|es|ing|e)|trigger\\w*|due to|because|blamed on|led to|verursach\\w*|ausgelost\\w*|ursache\\w*|\\w+ursache|wegen|aufgrund|weil|after|nach
!recall recall\\w*|zuruckgerufen|zuruckruf\\w*|ruckruf\\w*
!released releas\\w*|came out|comes? out|available|publish\\w*|erschien\\w*|erscheint|veroffentlicht\\w*|verfugbar|erhaltlich|herausg\\w+
!truce ceasefires?|truces?|waffenruhe\\w*|waffenstillstand\\w*|feuerpause
!war war|wars|krieg\\w*
!unknown (?<!previously )un(?:clear|known|certain)|not (?:yet |fully )?(?:known|clear)|(?:noch )?(?:nicht|un)(?: geklart| bekannt| klar|klar|bekannt|geklart|gewiss)
!all all|every|everyone|everybody|entire|whole|each|both|alle\\w*|samtliche\\w*|jede[rsmn]?|beide\\w*|gesamte\\w*
!half half|halv\\w+|halb\\w*|halfte
!double doubl\\w*|twice|verdoppel\\w*|doppelt\\w*|zweimal
!triple tripl\\w*|threefold|verdreifach\\w*|dreimal
!third third|3rd|q3|dritte[nrs]?
!fourth fourth|4th|q4|vierte[nrs]?
!fifth fifth|5th|funfte[nrs]?
!first q1|1st|first quarter|erste[ns]? quartal
!record record (?:high|low|\\w+)|all-time|highest|largest|biggest|longest|rekord\\w*|hochste\\w*|grosste\\w*|langste\\w*
!confirmed confirm\\w*|bestatig\\w*
jobs jobs?|positions?|posts?|roles?|workers?|staff|employees|stellen|arbeitsplatz\\w*|mitarbeiter\\w*|beschaftigte\\w*
homes homes?|houses?|households?|haus|hauser|haushalt\\w*|wohnung\\w*
drug drugs?|medicines?|medications?|treatments?|medikament\\w*|wirkstoff\\w*|arznei\\w*
company company|companies|firms?|groups?|corporation|manufacturer|maker|unternehmen\\w*|konzern\\w*|firma|firmen|hersteller\\w*
government governments?|cabinet|ministers?|ministry|administration|regierung\\w*|kabinett\\w*|minister\\w*|bundesregierung
parliament parliament\\w*|lawmakers?|congress|senate|house of \\w+|legislat\\w*|\\w*parlament\\w*|abgeordnete\\w*|bundestag\\w*
mayor mayors?|(?:ober)?burgermeister\\w*
police police|officers?|polizei\\w*|polizist\\w*|beamte\\w*
officials officials?|authorit(?:y|ies)|behorde\\w*|amt|amter
court courts?|judges?|tribunal|\\w*gericht\\w*|richter\\w*
appeal appeals?|challenge\\w*|lawsuits?|complaint|klagen?|berufung|beschwerde
ruling rulings?|verdicts?|judge?ments?|decisions?|decid\\w*|urteil\\w*|entscheid\\w*|entschied\\w*
union unions?|gewerkschaft\\w*
drivers drivers?|(?:lok)?fahrer\\w*|lokfuhrer\\w*
trains trains?|railways?|rail|zuge?n?|zugverkehr|bahn\\w*
bridge bridges?|brucken?|\\w+brucke
road roads?|highways?|motorway|streets?|strasse\\w*|autobahn\\w*
ferry ferr(?:y|ies)|boats?|ships?|vessels?|fahre?n?|fahrungluck\\w*|schiffe?s?
plane planes?|aircraft|jets?|flugzeug\\w*
airline airlines?|carrier|fluggesellschaft\\w*
flights flights?|flug|fluge
hospital hospitals?|clinics?|krankenhaus\\w*|krankenhauser\\w*|klinik\\w*
school schools?|schulen?
factory factor(?:y|ies)|plants?|fabrik\\w*|werk\\w*
warehouse warehouses?|depot|lagerhaus\\w*|lagerhalle\\w*|halle
victims victims?|survivors?|opfer\\w*|betroffene\\w*
man man|mann
woman woman|frau
people people|persons?|residents?|men|women|menschen|personen|leute|anwohner\\w*|einwohner\\w*|bewohner\\w*
children child(?:ren)?|kids?|pupils?|students?|kind(?:er|ern)?|schuler\\w*
aid aid|relief|help|funds?|package|money|hilfe\\w*|hilfs\\w*|gelder|mittel
budget budgets?|haushalt\\w*|etat
prices prices?|costs?|fares?|starting at|priced|preise?n?|\\w+preise?|kostet?\\w*|kosten
rates (?:key |interest |policy )*rates?|(?:leit)?zins\\w*
bank banks?|\\w*bank
inflation inflation|consumer prices|verbraucherpreise|teuerung
unemployment (?:unemployment|jobless)(?: rate)?|arbeitslos\\w*
storms severe|heavy|schwere?\\w*|heftig\\w*
snow snow\\w*|schnee\\w*|schnei\\w*
rain rain\\w*|downpours?|\\w*regen\\w*|niederschlag\\w*
cars cars?|vehicles?|autos?|wagen|fahrzeuge?n?
earned earn(?:ed|s)|took in|takes in|gross(?:ed|es)|brought in|eingespielt|eingenommen|verdient\\w*
film films?|movies?|kinofilm\\w*
visitors fans?|spectators?|visitors?|audience|crowds?|zuschauer\\w*|besucher\\w*|gaste?n?
letter letters?|mail|post|briefe?n?|schreiben
informed inform(?:ed|s)|notif\\w*|contacted|informier\\w*|benachrichtig\\w*
seeking look(?:s|ed|ing) for|seek\\w*|sought|gesucht|suchen|sucht
capacity capacity|room for|seats?|holds?|plats?z|platze|fasst
repairs repair\\w*|renovat\\w*|maintenance|works|reparatur\\w*|instandsetzung|sanier\\w*|bauarbeiten
announced announc\\w*|unveil\\w*|declar\\w*|kundigt\\w*|angekundigt\\w*|erklart\\w*|mitgeteilt|teilt\\w* .{0,20}\\bmit
plans plan(?:s|ned|ning)?|intend\\w*|aims?|geplant\\w*|plant|planen|plane
warned warn\\w*|threat\\w*|droh\\w*|fear\\w*|befurcht\\w*
talks talks?|negotiat\\w*|verhandlung\\w*|gesprache?n?
monitored monitor\\w*|watch(?:ed|ing)?|observ\\w*|uberwach\\w*|beobacht\\w*
researchers researchers?|scientists?|study|stud(?:y|ies)|trials?|forsch\\w*|wissenschaft\\w*|studien?
patients patients?|patient\\w*
suspect suspects?|(?:tat)?verdachtige\\w*
border borders?|grenze\\w*
coast coast\\w*|off(?= \\w)|kuste\\w*|vor(?= \\w+ )
!derailed derail\\w*|(?:came|come|went|ran) off the (?:rails|tracks)|entgleis\\w*
jail (?:in )?custody|jail\\w*|prison\\w*|behind bars|haft|untersuchungshaft|u-haft|gefangnis\\w*|inhaftiert\\w*
near near|close to|nearby|nahe|nahe[zr]u|in der nahe|bei
search search\\w*|hunt|such(?:e|en|aktion)
sailors sailors?|crew|seeleute|matrosen|besatzung
countries countr(?:y|ies)|nations?|states?|land|lander\\w*|staat\\w*
new new|newly|previously unknown|neu\\w*|unbekannte?
team teams?|clubs?|side|verein\\w*|mannschaft\\w*|klub
coach coach\\w*|manager|trainer\\w*
match match\\w*|games?|final|spiele?s?|partie|finale
versions versions?|releases?|updates?|version\\w*
problem problems?|issues?|bugs?|flaws?|vulnerabilit\\w*|problem\\w*|lucke\\w*|fehler\\w*
fix fix\\w*|patch\\w*|resolv\\w*|behob\\w*|beheb\\w*
hours hours|opening times|offnungszeit\\w*
made made|manufactur\\w*|produc\\w*|built|hergestellt\\w*|gebaut\\w*
phone (?:mobile |cell |smart)?phones?|handsets?|handys?|smartphones?|telefon\\w*
law laws?|bill|legislation|act|gesetz\\w*
early morning|early|morgen|fruh\\w*
evening evening|night|overnight|late|abend\\w*|nacht\\w*|uber nacht
germany german\\w*|deutsch\\w*
france france|french|frankreich|franzosisch\\w*
usa us|u\\.s\\.|usa|united states|american?s?|america|vereinigte\\w* staaten|amerika\\w*
uk uk|u\\.k\\.|britain|british|united kingdom|grossbritannien|britisch\\w*
russia russia\\w*|russland\\w*|russisch\\w*
europe eu|european union|europe\\w*|europa\\w*|europaisch\\w*'''
plain = lambda t: ''.join(c if c in _SMALL else unicodedata.normalize('NFKD', c)[:1].lower() or c for c in worth(t).replace('ß', 'ss').replace('–', '-').replace('—', '-').replace('\u2011', '-').replace('\u2212', '-'))
_GROUP = [(l.split(' ', 1)[0].lstrip('!'), l[0] == '!', re.compile(r'(?<!\w)(?:%s)(?!\w)' % l.split(' ', 1)[1])) for l in _GROUPS.split('\n')]
_EN = set("the a an of to in on at by for with from and or but as is are was were be been being has have had it its this that these those there their they he she his her him who which what when where while than then so such also more most other some any many much very about around only just still yet already into onto out up down off over under between during after before since until through both do does did not no nor will would can could may might must shall should you your we our us i me my if because however according say says said saying told tells tell report reports reported reporting state states stated note notes noted add adds added per via etc one now today currently current due new latest news".split())
_DE = set("der die das den dem des ein eine einen einem einer eines und oder aber als ist sind war waren wird werden wurde wurden worden sein seine seiner hat haben hatte hatten es er sie ihr ihre im in am an auf aus bei mit nach von vom vor zu zum zur uber unter um durch fur gegen ohne bis seit sowie auch nur noch schon sich so dass wenn weil da dort hier wie was wer wo nicht kein keine keinen mehr sehr etwa rund circa ca laut sagte sagt sagen teilte teilt mit berichtet berichten bericht heisst dabei damit dann diese dieser dieses jedoch wieder soll sollen kann konnen konnte derzeit aktuell aktuelle heute jetzt melden meldet gibt gab man alle".split())
_LOOSE = _EN | _DE | set("sitzt sitzen sits year-old years-old old aged alt jahrige jahriger jahrigen jahriges connection affects affecting looking look looks hold holds held use uses used using need needs needed want wants help work works working try tries tried bring brings brought run runs running leave leaves erwartet erwarten bringt brachte brachten gebracht betrifft nobody none never neither niemand niemanden nie weder unless including include includes included given gives give made make makes take takes took place placed part parts time times day days week weeks month months year years next last past ago early late later number amount total level way thing things something announced announcement following follow follows several various different happen happened happens event events situation source sources article page site website information details result results affect affected remain expected planned plans plan well new newly neu neue neuer neues neuen neuem people person persons menschen personen leute even like being officially official officials old own set get gets got go goes went come comes came see seen show shows showed shown however meanwhile additionally further furthermore overall despite tag tage tagen woche wochen monat monaten jahr jahre jahren zeit zahl teil ergebnis kam kamen gemeldet insgesamt weiter weitere weiterhin zudem ausserdem bereits kommt bekannt bekam gegeben nun mittlerweile inzwischen wegen gegeben minus negative".split())
_MONTHS = {w: n for n, all_ in enumerate(('january jan januar janner', 'february feb februar', 'march mar marz', 'april apr', 'may mai', 'june jun juni', 'july jul juli', 'august aug', 'september sep sept', 'october oct oktober okt', 'november nov', 'december dec dezember dez'), 1) for w in all_.split()}
_WEEK = {w: n for n, all_ in enumerate(('monday mondays mon montag montags', 'tuesday tuesdays tue tues dienstag dienstags', 'wednesday wednesdays wed mittwoch mittwochs', 'thursday thursdays thu thur thurs donnerstag donnerstags', 'friday fridays fri freitag freitags', 'saturday saturdays sat samstag samstags sonnabend', 'sunday sundays sun sonntag sonntags')) for w in all_.split()}
_SHORTDAY = {'Mo': 0, 'Di': 1, 'Mi': 2, 'Do': 3, 'Fr': 4, 'Sa': 5, 'So': 6}
_NEAR = (('yesterday|gestern|last night', 'yesterday'), ('tomorrow', 'tomorrow'), ('last week|vergangene woche|letzte woche', 'last week'), ('next week|nachste woche|kommende woche', 'next week'), ('last month|letzten monat', 'last month'), ('last year|letztes jahr|vergangenes jahr', 'last year'))
_NUMBER = dict({w: n for n, w in enumerate('zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty'.split())}, thirty=30, forty=40, fifty=50, sixty=60, seventy=70, eighty=80, ninety=90, **{w: n for n, w in enumerate('null eins zwei drei vier funf sechs sieben acht neun zehn elf zwolf dreizehn vierzehn funfzehn sechzehn siebzehn achtzehn neunzehn zwanzig'.split())}, zwo=2, zweien=2, dreien=3, dreissig=30, vierzig=40, funfzig=50, sechzig=60, siebzig=70, achtzig=80, neunzig=90, dozen=12, dutzend=12)
_NUMBER.update({a + '-' + b: _NUMBER[a] + _NUMBER[b] for a in 'twenty thirty forty fifty sixty seventy eighty ninety'.split() for b in 'one two three four five six seven eight nine'.split()}, **{('ein' if b == 'eins' else b) + 'und' + a: _NUMBER[a] + _NUMBER[b] for a in 'zwanzig dreissig vierzig funfzig sechzig siebzig achtzig neunzig'.split() for b in 'eins zwei drei vier funf sechs sieben acht neun'.split()})
_SCALE = dict(hundred=100, hundert=100, thousand=1e3, tausend=1e3, k=1e3, tsd=1e3, million=1e6, millions=1e6, millionen=1e6, mio=1e6, mn=1e6, mln=1e6, billion=1e9, billions=1e9, bn=1e9, milliarde=1e9, milliarden=1e9, mrd=1e9, trillion=1e12, trillions=1e12, tn=1e12, billionen=1e12, dozen=12, dutzend=12)
_UNIT = {w: (kind, f) for kind, f, words in (('%', 1, '% percent prozent pct'), ('m', 1, 'm meter meters metre metres metern'), ('m', 1000, 'km kilometer kilometers kilometre kilometres kilometern'), ('m', .01, 'cm centimeter centimeters centimetres zentimeter'), ('m', .001, 'mm millimeter millimeters'), ('m', 1609.344, 'mile miles mi meile meilen'), ('m', .3048, 'ft foot feet fuss'), ('m', .0254, 'inch inches zoll'),
         ('kg', 1, 'kg kilo kilos kilogram kilograms kilogramm'), ('kg', .001, 'g gram grams gramm'), ('kg', 1000, 'ton tons tonne tonnes tonnen'), ('kg', .4536, 'lb lbs'), ('s', 1, 'second seconds sekunde sekunden'), ('s', 60, 'min minute minutes minuten'), ('s', 3600, 'hour hours hrs stunde stunden'), ('s', 86400, 'day days tag tage tagen'), ('s', 604800, 'week weeks woche wochen'), ('s', 2629800, 'month months monat monate monaten'), ('s', 31557600, 'year years jahr jahre jahren'),
         ('W', 1, 'w watt watts'), ('W', 1000, 'kw kilowatt kilowatts'), ('W', 1e6, 'mw megawatt megawatts'), ('W', 1e9, 'gw gigawatt gigawatts'), ('GB', 1, 'gb gigabyte gigabytes'), ('GB', 1000, 'tb terabyte terabytes'), ('GB', .001, 'mb megabyte megabytes'), ('km/h', 1, 'km/h kmh kph'), ('km/h', 1.609344, 'mph'), ('°', 1, '° degree degrees grad'), ('°C', 1, '°c c celsius'), ('°F', 1, '°f fahrenheit')) for w in words.split()}
_CASH = {**{plain(s): c for s, c in SIGNS.items()}, **{c.lower(): c for c in CODES}, **NAMED, 'dollarn': 'USD', 'pfund': 'GBP', 'franken': 'CHF', 'pence': 'GBp', 'cents': 'cent', 'cent': 'cent'}
_WHOLE = re.compile(r'(?<![a-z])(?:(?P<a>%s)(?=hundert|tausend))?(?:(?P<h>hundert)(?P<b>(?:%s)(?![a-z])|(?:%s)(?=tausend))?)?(?P<t>tausend)?(?![a-z])' % (('|'.join(x for x in ['ein', *sorted((w for w in _NUMBER if w.isalpha()), key=len, reverse=True)]),) * 3))   # zwolftausend, dreihundert


def _figured(t):
    """“zwolftausend” as 12000, so that it is read like any other number."""
    def one(m):
        if not m[0] or not m['a'] or not (m['h'] or m['t']): return m[0]
        n = lambda w: 1 if w == 'ein' else _NUMBER[w]; v = n(m['a']) * (100 if m['h'] else 1) + (n(m['b']) if m['b'] else 0); return str(int(v * (1000 if m['t'] else 1))) if v == int(v) and v * 1000 < 1e4 and not m['t'] else '%s tausend' % v if m['t'] else str(v)
    t = re.sub(r'\b(%s) hundred(?: and)? (%s)\b(?! (?:hundred|thousand))' % (('|'.join(w for w in _NUMBER if w.isascii() and len(w) > 2),) * 2), lambda m: str(int(_NUMBER[m[1]] * 100 + _NUMBER[m[2]])) if _NUMBER[m[1]] < 10 else m[0], t)
    t = re.sub(r'\b(\d+|%s)[\s-]?(?:years?[\s-]old|jahrige[rnms]?\b(?! (?:jubi|besteh|haft|vertrag|frist|pause|laufzeit)))' % '|'.join(sorted((w for w in _NUMBER if len(w) > 2), key=len, reverse=True)), lambda m: '%s old' % _NUMBER.get(m[1], m[1]), t)   # an age, not a length of time
    t = re.sub(r'\b(?:a|an|ein|eine|einer|einem) (?=(?:hundred|hundert|thousand|tausend|million|billion|milliarde)\b)', '1 ', t)   # “a hundred people”
    def bare(m): w = (m[1] or '').strip(' ,.;'); return m[0] if w in _NUMBER or w in _SCALE or re.search(r'\d$', w) else (m[1] or '') + '1 ' + m[2]
    t = re.sub(r'(?<!\S)(\S+ )?((?:hundert|tausend|hundred|thousand)(?= (?!dank)[a-z]))', bare, t)   # “rund hundert Menschen”
    return _WHOLE.sub(one, t)


_words = lambda all_: '|'.join(re.escape(w) for w in sorted(all_, key=len, reverse=True))
_COUNT = re.compile(r"(?<![\w.,])(?<![a-z]-)(?P<s>(?:%s)\s?)?(?P<n>\d+(?:[.,:'\u2019]\d+)*|(?<![-])(?:%s)(?![a-z]))(?P<x>(?:[\s-]?(?:%s)\b\.?)*)(?:[\s-]{0,2}(?P<u>%s)(?!\w))?" % (_words([s for s in map(plain, SIGNS)] + [c.lower() for c in CODES]), _words(_NUMBER), _words(_SCALE), _words([*_UNIT, *_CASH])))
_BOUND = (('up', r'(?:more than|over|above|at least|no fewer than|mehr als|mindestens)'), ('down', r'(?:up to|as many as|less than|fewer than|under|below|at most|almost|nearly|bis zu|weniger als|hochstens|knapp|fast)'))
# what somebody did not do, although the word for it stands there: “refused to resign”, “stopped them from leaving”, “verzichtet auf den Verkauf”
_UNDONE = re.compile(r"\b(?:refus(?:e|es|ed|ing|al)|declin(?:e|es|ed|ing)|fail(?:s|ed|ing|ure)?|neglect(?:s|ed)?|omit(?:s|ted)?|unable|unwilling|reluctant|hesitat\w+|not (?:yet )?(?:ready|willing|able|going)|yet|chose not|decided (?:against|not)|decision (?:against|not)|opposed|short of|instead of|rather than|(?:stopp?|prevent|barr?|bann?|block|discourag|keep|kept|refrain|abstain)(?:s|ed|ing)? (?:\S+ ){0,4}?from|calls?|demands?|pressure|urged (?:\S+ ){1,3}|asked (?:\S+ ){1,3}|weigert\w* sich|verweigert\w*|versaumt\w*|unterliess\w*|verzichte\w*|scheiter\w*|gescheitert|hindert\w*|abgelehnt|statt|anstatt)\b(?: to| on| of| for| for the| auf| daran| mit)?(?P<v>(?: \S+){1,5})|\b(?:lehnt\w*|lehnen) (?P<w>(?:\S+ ){1,7}?)ab\b")
_ODD = {w: a for a, ws in dict(sell='sold', leave='left', pay='paid', buy='bought', give='gave given', take='took taken', send='sent', build='built', win='won', lose='lost', make='made', hold='held', meet='met', keep='kept', shut='shut', begin='began begun', go='went gone', quit='quit', step='stepped', withdraw='withdrew withdrawn', pull='pulled', sign='signed', strike='struck', bring='brought', come='came', speak='spoke spoken', stand='stood', lead='led', cut='cut', verkaufen='verkauft verkaufte', zurucktreten='zuruck trat zuruckgetreten rucktritt', schliessen='geschlossen schloss schliesst', unterschreiben='unterschrieb unterschrieben').items() for w in ws.split()}
_MOVES = re.compile(r"\b(?:fell|fall(?:s|en|ing)?|dropp?\w*|declin\w+|rose|ris(?:e|es|en|ing)|increas\w*|decreas\w*|grew|grow\w*|climb\w*|jump\w*|cut|cuts|reduc\w*|rais\w*|lower\w*|slipp?\w*|shr[aiu]nk\w*|up|down|gestiegen|stieg\w*|steig\w*|gesunken|sank\w*|sink\w*|fiel\w*|gefallen|fallt|erhoh\w*|gesenkt|senk\w*|gekurzt|wuchs\w*|gewachsen|zugenommen|abgenommen)\b")
_MOVED = re.compile(r"\b(?P<h>by|um|to|auf|from|von)\s+(?:(?:about|around|nearly|almost|roughly|some|just|only|rund|etwa|knapp|fast|over|more than|uber|mehr als|a|an) )*(?:[$€£]\s?)?(?P<n>\d+(?:[.,]\d+)*)(?!\s?(?:[ap]\.?m\b|uhr|o'clock|:\d))")
_HOW = dict(by='by', um='by', to='to', auf='to', von='from', **{'from': 'from'})


def _reversed(s, quotes, lang, other):
    """What a sentence turns round, all of it plain: something that was refused, “by” and “to” before a figure, or which figure or day belongs to which thing. A reason, or ''."""
    loose = lambda w: w in _LOOSE or len(w) < 3 or w in _MONTHS or w in _WEEK or w in _NUMBER or w in _CASH or w in _UNIT; root = lambda w: _ODD.get(w, w); near = lambda a, b: _alike(root(a), root(b))
    words = lambda t, l: [(w, g) for w, g in _said(t, l)[1] if not loose(w)]
    meets = lambda a, b: near(a[0], b[0]) or bool(a[1] & b[1])
    lines = [plain(q) for q in quotes]; mine = [p for p in _CUT.split(s) if p]
    for l in lines:
        l_ = re.sub(r"\b(?:declined|refused) to (?:comment|say|answer|be (?:named|identified))\b", ' ', l)
        for m in _UNDONE.finditer(l_):
            what = words(m['v'] or m['w'] or '', other)[:1 if m['v'] and re.search(r'\bto$', l_[:m.start('v')]) else 3]
            free_ = [w for x in lines for w in words(_UNDONE.sub(' ', re.sub(re.escape(m[0]), ' ', x)), other)]   # told elsewhere as done
            for w in what:
                if any(meets(w, x) for x in free_): continue
                for p in mine:
                    if any(meets(w, x) for x in words(p, lang)) and not any(r.search(re.sub(r'\bplants?\b', ' ', p) if lang != 'de' else p) for r in (_UNDONE, _NOT, _DENIED, _MAYBE, _WILL, _CLAIMED)): return 'that it was done'
    for p in mine:
        for m in _UNDONE.finditer(p):
            if re.match(r'(?:refus|declin|weiger|verweiger|lehn)', m[0]) and not any(r.search(l) for l in lines for r in (_UNDONE, _NOT)): return 'that it was refused'
    if _MOVES.search(s):
        there = {}
        for l in lines:
            if _MOVES.search(l): [there.setdefault(m['n'], set()).add(_HOW[m['h']]) for m in _MOVED.finditer(l)]
        for m in _MOVED.finditer(s):
            if m['n'] in there and _HOW[m['h']] not in there[m['n']]: return 'the words “by”, “to” or “from” before “%s” as they stand there' % m['n']
    # which figure or day belongs to which thing: only where the quotes give several of the same kind, each to its own words
    cut = lambda t: [p for p in re.split(r"[;:]\s|,\s+|\.\s+|\b(?:and|und|while|whereas|but|aber|wahrend)\b", t) if p.strip()]
    def held(t, l):
        out = []
        for p in cut(t):
            for kind, ks in (('day', {d for d in _days(p) if d[:3] == 'day' or d[:5] == 'month'}), ('n', {(c['unit'], *sorted(map(str, c['v']))) for c in counts(p, l) if not c['fate']})):
                if len(ks) == 1: out.append((kind, next(iter(ks)), words(p, l)))
        return out
    have = [h for l in lines for h in held(l, other)]
    for kind, k, a in held(s, lang):
        own = [w for x, y, ws in have if (x, y) == (kind, k) for w in ws]; rest = [(y, ws) for x, y, ws in have if x == kind and y != k and (kind == 'day' or y[0] == k[0])]
        if not own or not rest: continue
        mine_ = [w for w in a if any(meets(w, x) for x in own) and not any(meets(w, x) for _, ws in rest for x in ws)]
        for y, ws in rest:
            if not mine_ and any(meets(w, x) for w in a for x in ws if not any(meets(x, o) for o in own)) and any(not any(meets(o, x) for x in ws) for o in own): return 'which figure or day belongs to which thing'
    return ''


_FATE = ('killed', 'injured', 'missing', 'arrested', 'rescued', 'evacuated')
_CUT = re.compile(r"(?<=[a-z\d\"')%])[.!?;]\s+|[;:]\s+|\s-\s|,?\s+\b(?:but|while|although|though|whereas|unless|aber|wahrend|obwohl|sondern|doch|and(?= (?:the|a|an|no|it|he|she|they|nobody|\w+ (?:was|were|is|are|has|have|had|will|said))\b)|und(?= (?:der|die|das|es|er|sie|niemand|\w+ (?:wurde|wurden|ist|sind|hat|haben|war))\b))\b\s*|,\s+(?=(?:and|und|nobody|no one|none|niemand|keiner|keine)\b)")
_NOT = re.compile(r"\b(?:not|no|none|nobody|never|neither|nor|cannot|without|no one|\w+n't|nicht|kein\w*|niemand\w*|nie|weder|ohne)\b")
_DENIED = re.compile(r"\b(?:den(?:y|ies|ied|ying|ial|ials)(?! (?:bail|entry|access|boarding|the (?:appeal|motion|request|petition)))|refut\w+|debunk\w*|false(?:ly)?|hoax|untrue|bestreit\w*|bestritt\w*|dementier\w*|widerspr(?:ach|icht)\w*|falschmeldung|reject\w* (?:the )?(?:claims?|reports?|accusations?|allegations?|rumou?rs?))\b")
_CLAIMED = re.compile(r"\b(?:alleg\w+|reportedly|rumou?r\w*|unconfirmed|unverified|claim(?:s|ed|ing)?|accus\w+|supposed(?:ly)?|apparently|said to (?:be|have)|angeblich\w*|mutmasslich\w*|gerucht\w*|unbestatigt\w*|behaupt\w+|offenbar|soll(?:en)? .{0,60}\b(?:haben|sein))\b")
_MAYBE = re.compile(r"\b(?:might|possibl[ey]|possibility|perhaps|maybe|likely|unlikely|fear(?:s|ed)?|warn(?:s|ed|ing)?|threat\w*|if|unless|risks?|moglich\w*|vielleicht|droh\w*|befurcht\w*|falls|eventuell|wahrscheinlich|womoglich)\b")
_WILL = re.compile(r"\b(?:will|shall|would|won't|plan(?:s|ned|ning)?|going to|(?:is|are|was|were) (?:to|set|due|expected|scheduled)|expected|scheduled|intend\w*|propos\w+|aims?|wants?|promis\w+|soll(?:en|te|ten)?|geplant\w*|plant|planen|will|wollen|kundigt\w* .{0,60}\ban|voraussichtlich)\b")
_DONE = re.compile(r"\b(?:has|have|had|was|were|did|hat|haben|hatte|wurde|wurden|war|waren|(?:ist|sind) (?:\S+ ){0,5}?\w*ge\w+(?:t|en)|\w{3,}(?<!ne)(?<!fe)(?<!spe)ed|fell|rose|began|won|beat|died|left|took|went|gave|broke|sank|made|met|lost)\b")
SELF = re.compile(r"(?i)(?<![\w’'])I(?:['’](?:ve|m|d|ll))?(?![\w’'.])|\b(?:we|wir) (?:have |has |haben |also |just )*(?:checked|verified|confirmed|searched|looked|compared|reviewed|gepruft|geprüft|überprüft|gesucht|verglichen)\b|\bich (?:habe|hab|konnte|kann|bin)\b|\b(?:habe|hab) ich\b|\b(?:was|were|been) (?:checked|verified|cross-?checked) (?:against|with|by me)\b")
EVERY = re.compile(r"\b(?:all|every|each|both|several|multiple|many|numerous|various|independent|other|most|alle|samtliche|mehrere|viele|beide|zahlreiche|verschiedene|unabhangige)\s+(?:(?:of|the|these|those|major|big|main|news|independent|reliable|credible|trusted|different|other|available|media|der|die|grossen|unabhangige[nr]?|anderen?|wichtigen)\s+){0,3}(?:sources?|sites?|websites?|outlets?|reports?|media|newspapers?|pages?|articles?|quellen|seiten|berichte?n?|medien|zeitungen)\b")
ADVICE = re.compile(r"(?i)^\W*(?:(?:please |it(?:['’]s| is| may be| might be) (?:best|worth|a good idea|advisable|helpful) |(?:you (?:can|could|may|might|should) (?:want to |also )?))|for (?:more|the latest|details|updates)|(?:check|call|visit|see|look|ask|contact|follow|consider|keep|bring|plan|allow|avoid)\b|(?:am besten|bitte|sie (?:können|sollten)|du (?:kannst|solltest)|es (?:lohnt sich|empfiehlt sich)|prüfen sie|rufen sie|schau|frag|ruf)\b)")


def tongue(text):
    """'en', 'de', or '' if the words do not tell."""
    w = re.findall(r'[a-z]+', plain(text)); en, de = sum(x in _EN and x not in _DE for x in w), sum(x in _DE and x not in _EN for x in w) + len(re.findall('[äöüßÄÖÜ]', str(text)))
    return 'en' if en > de else 'de' if de > en else ''


def _value(n, lang):
    """What a number means as it is written: a set, since 40.000 can be two things if the words around it do not say the language."""
    if n in _NUMBER: return {float(_NUMBER[n])}
    n = n.replace("'", '').replace('’', '')
    if ':' in n: return {n.lstrip('0')}
    if re.fullmatch(r'\d{1,3}(?:,\d{3})+(?:\.\d+)?', n): return {float(n.replace(',', ''))}
    if re.fullmatch(r'\d{1,3}(?:\.\d{3})+,\d+|\d{1,3}(?:\.\d{3}){2,}', n): return {float(n.replace('.', '').replace(',', '.'))}
    if re.fullmatch(r'\d{1,3}\.\d{3}', n): return {float(n.replace('.', ''))} if lang == 'de' else {float(n)} if lang == 'en' else {float(n), float(n.replace('.', ''))}
    if n.count('.') + n.count(',') < 2: return {float(n.replace(',', '.'))}
    return {n}   # 3.15.3


def counts(text, lang=''):
    """Every quantity in a text: [dict(v, unit, fate, bound, words, at)]. v: what the number can mean, in the base of its unit; unit: a currency, 'm', '%' ... or ''; fate: what it counts of killed, injured, missing ..."""
    t, out = _figured(plain(text)), []
    for m in _COUNT.finditer(t):
        n, unit, f = m['n'], (m['u'] or '').strip(), 1
        if n in ('one', 'eins', 'acht', 'elf', 'sieben', 'null', 'zero') and not m['x'] and not unit and not (n == 'one' and re.match(r'\s(?:person|man|woman|child|people|dead|death)\b', t[m.end():])): continue   # “one of them”, “ausser acht”
        scales = re.findall(_words(_SCALE), m['x'] or '')
        if not scales and m['s'] and unit in ('m', 'k', 'b'): f, unit = (1e6 if unit == 'm' else 1e3 if unit == 'k' else 1e9), ''
        elif unit == 'c' or unit == 'g' and n.isalpha(): unit = ''
        for s in scales: f *= 1e12 if s in ('billion', 'billionen') and lang == 'de' else _SCALE[s]
        sign = (m['s'] or '').strip(); kind = _CASH.get(sign) or _CASH.get(unit) or (_UNIT.get(unit) or ('',))[0]
        if not sign and unit in _UNIT and unit not in _CASH: f *= _UNIT[unit][1]
        v = {x * f if isinstance(x, float) else x for x in _value(n, lang)}
        if re.search(r'(?:^|[a-z,(:] ?)-$|\b(?:minus|negative) $', t[:m.start()]) and not re.search(r'[a-z]-$', t[:m.start()]): v = {-x if isinstance(x, float) else x for x in v}
        ahead = re.split(r'\b(?:and|und|while|but)\b|[,;.:]', t[m.end():m.end() + 45])[0]; back = re.split(r'\b(?:and|und|while|but)\b|[,;.:]', t[max(0, m.start() - 30):m.start()])[-1]
        fate = next((g for part in (' '.join(ahead.split()[:5]), ' '.join(back.split()[-3:])) for g, _, r in _GROUP if g in _FATE and r.search(part)), '')
        both = out and out[-1]['over'] and re.fullmatch(r'(?: \w+){1,2} (?:and|und) ', t[out[-1]['at'] + len(out[-1]['words']):m.start()])   # “surpasses 14,000 cases and 7,000 deaths”
        over = bool(both or re.search(r'\b(?:passed|exceed\w*|surpass\w*|topped|crossed|ubersteig\w*|uberschr\w*)\s*$', t[:m.start()]))
        out.append(dict(v=v, unit=kind, fate=fate, over=over, bound='up' if over else 'up' if re.match(r'\s?\+|\s(?:and|or|und|oder) (?:older|over|more|above|up|alter|mehr|daruber)\b', t[m.end():]) else next((b for b, r in _BOUND if re.search(r + r'\s*$', t[:m.start()])), ''), words=(m[0]).strip(), at=m.start()))
    return out


def _equal(a, b, unit): return any(x == y or isinstance(x, float) and isinstance(y, float) and unit in ('m', 'kg', 'km/h') and abs(x - y) <= .012 * max(abs(x), abs(y)) for x in a for y in b)


def _days(text, quote=False):
    """The months, days of the week and words like “yesterday” in a text: a set. quote: also those that a date in figures means."""
    t, out = plain(text), set()
    for w in re.findall(r'[a-z]+', t):
        if w in _MONTHS and not (w in ('may', 'mar', 'march') and not re.search(r'\b%s\b' % w.capitalize(), flat(text))): out.add('month %d' % _MONTHS[w])
        if w in _WEEK and w not in ('sun', 'sat', 'mon', 'wed') or w in _WEEK and re.search(r'\b%s\b' % w.capitalize(), flat(text)): out.add('day %d' % _WEEK[w])
    for r, name in _NEAR:
        if re.search(r'\b(?:%s)\b' % r, t): out.add(name)
    if quote:
        for m in re.finditer(r'\b(Mo|Di|Mi|Do|Fr|Sa|So)\b(?=\.?,?:?\s*(?:[-–]|\d|bis|Mo|Di|Mi|Do|Fr|Sa|So))', flat(text)): out.add('day %d' % _SHORTDAY[m[1]])
        for a, b in re.findall(r'day (\d)[^d]*?day (\d)', ' '.join(sorted(out))) if re.search(r'\w{2,}\.?\s?(?:-|to|through|until|bis)\s?\w{2,}', t) else (): out |= {'day %d' % n for n in range(int(a), int(b) + 1)}
        dates = [(int(y), int(m), int(d)) for y, m, d in re.findall(r'\b(20\d\d)-(\d\d)-(\d\d)', t)] + [(int(y), int(m), int(d)) for d, m, y in re.findall(r'\b(\d{1,2})\.(\d{1,2})\.(20\d\d)\b', t)] + [(int(y), int(m), int(d)) for m, d, y in re.findall(r'\b(\d{1,2})/(\d{1,2})/(20\d\d)\b', t)]
        for m in re.finditer(r'\b([a-z]+)\.? (\d{1,2})(?:st|nd|rd|th)?,? (20\d\d)\b', t): dates += [(int(m[3]), _MONTHS[m[1]], int(m[2]))] if m[1] in _MONTHS else []
        for m in re.finditer(r'\b(\d{1,2})\.? ([a-z]+)\.?,? (20\d\d)\b', t): dates += [(int(m[3]), _MONTHS[m[2]], int(m[1]))] if m[2] in _MONTHS else []
        for d in dates:
            try: out |= {'month %d' % d[1], 'day %d' % datetime.date(*d).weekday()}
            except ValueError: pass
    return out


# words that mean this only in one of the two languages: “die” kills nobody in German, and “brand” burns nothing in English
_ONLY = dict(en=set('die dies fall falls war wars half sank rate rates hit hits made plant plants act staff not end over off men led fired halt hunt minister'.split()), de=set('tote tot brand gilt auf war fall land bei vor half sank such alle ende dicht gelder mittel halle werk bank amt falls plane'.split()))


def _said(text, lang=''):
    """The words of a text that matter: ({group: strong}, [(word, the groups it belongs to)])."""
    t = plain(text); foreign = _ONLY[{'en': 'de', 'de': 'en'}[lang]] - _ONLY[lang] if lang else ()
    spans = [(m.start(), m.end(), g, strong) for g, strong, r in _GROUP for m in r.finditer(t) if m[0] not in foreign]
    groups = {g: strong for _, _, g, strong in spans}
    return groups, [(m[0], {g for a, b, g, _ in spans if a <= m.start() < b}) for m in re.finditer(r'[a-z][a-z\d]*(?:-[a-z\d]+)*', t)]


def _alike(a, b):
    """The same word in another form: “repairs” and “repaired”, “Brand” in “Brandursache”."""
    if a == b: return True
    n = min(len(a), len(b))
    if n < 4: return False
    same = next((i for i in range(n) if a[i] != b[i]), n)
    return same >= max(4, .7 * max(len(a), len(b))) or same >= n - 1 and n >= 5 or n >= 6 and (a in b or b in a)


def carried(sentence, quotes, more='', asked='', free=(), words=True):
    """'' if the quotes carry the sentence, or what in it they do not carry, in a few words. more: names and titles of these pages; asked: the words of the person, which can name a thing and prove nothing; free: figures that may stand by themselves.
    words=False: only the figures and what nobody has checked. For a window or a file of the person, which the answer may explain."""
    said_, quotes = re.sub(r'\*\*|[“"][^”"]*[”"]', lambda m: '' if m[0] == '**' else ' '.join(m[0][1:-1].split()) if stands(m[0][1:-1], '\n'.join(quotes)) else m[0], flat(sentence).replace('"', '"')), [q for q in quotes if q]
    whole = '\n'.join(quotes); here = plain(whole)
    if not quotes: return 'nothing that was read'
    if re.search(r'(?:^|[\n.!?;”"] ?)%s(?=$|[\n.!?;”"])' % re.escape(plain(said_).strip(' .!"')), here): return ''   # a whole sentence of the page; a part of one can say the opposite, as in “denied that the ship was overloaded”
    if SELF.search(said_): return 'what you did yourself'
    if re.search(r'\b(?:der|die|das|dem|den|des|und|oder|von|ein|eine|einen)\W*$' if tongue(said_) == 'de' else r'\b(?:the|a|an|by|of|and|or|to|with|from)\W*$', plain(said_)): return 'the end of the sentence'   # the line it was taken from was cut there
    if (m := EVERY.search(plain(said_))) and m[0] not in here: return '“%s”' % m[0]
    lang, other = tongue(said_), tongue(whole); apart = bool(lang and other and lang != other); lang, other = lang or other, other or lang; s = plain(said_)
    # figures
    have, asks = [c for q in quotes for c in counts(q, other)], [x for c in counts(asked, tongue(asked)) for x in c['v']]; times = {n for q in quotes for n, w in clocks(q)}; vague = {n + 720 for q in quotes for n, w in clocks(q) if n < 720 and not re.search(r'[ap]\.?m|uhr', w, re.I)}
    hours = {float(n // 60 % 12 or 12) for n in times} | {float(n // 60) for n in times}; bare = s
    for n, w in clocks(said_):
        if not (n in times or n % 720 in {x % 720 for x in vague} or w.casefold() in free or not n % 60 and {float(n // 60), float(n // 60 % 12 or 12)} & {x for c in have if not c['unit'] for x in c['v']}): return '“%s”' % w
        bare = bare.replace(plain(w), ' ', 1)
    for c in counts(bare, lang):
        near = [h for h in have if _equal(c['v'], h['v'], c['unit'])]; good = [h for h in near if h['unit'] == c['unit'] or not c['unit'] and h['unit'] != '%' or c['unit'] == '°' and h['unit'][:1] == '°' or h['unit'] == '°' and c['unit'][:1] == '°']
        if c['v'] == {2.0} and not c['unit'] and re.search(r'\b(?:both|beide\w*)\b', here): continue
        if not good and not c['unit'] and not c['fate'] and (c['v'] & hours or c['v'] & {*asks, *(float(x) for x in free if re.fullmatch(r'\d+(?:\.\d+)?', x))} or c['words'] in plain(more)): continue
        if not good and c['unit'] and c['v'] & set(asks) and re.search(r'\b(?:your|ihr\w*|dein\w*)\b', s): continue
        if c['v'] == {1.0} and not c['unit'] and re.search(r'\b(?:a|an|one|ein\w*) \w*', here): continue
        if not good: return '“%s”' % c['words'] + (', which has another unit there' if near else '')
        if c['fate'] and not any(h['fate'] in ('', c['fate']) for h in good): return '“%s” together with “%s”' % (c['words'], c['fate'])
        if c['bound'] and not any(h['bound'] == c['bound'] for h in good) or not c['bound'] and (all(h['bound'] == 'down' for h in good) or c['fate'] and all(h['bound'] for h in good)): return 'the words “more than” or “up to” before “%s” as they stand there' % c['words']
    # days
    if miss := _days(said_) - _days(whole, True) - ({x for x in _days(more, True) if x[:5] == 'month'}): return 'the day or month that you name'
    if wrong := _span_of(s, here): return wrong
    # what happened, and the other words
    if not words: return ''
    groups, mine_ = _said(said_, lang); there, rest = _said(whole + '\n' + more, other); named = _said(asked, tongue(asked)); stems = {w for w, _ in rest}; wide = stems | {w for w, _ in named[1]}
    if re.search(r'\b(?:teurer|billiger|gunstiger|cheaper|more expensive)\b', here): there = dict(there, prices=False)
    if 'closed' not in there and (len(times) > 1 or re.search(r'\d\s?(?:-|bis|to)\s?\d.{0,8}(?:uhr|pm|am)', here)): there = dict(there, open=True)   # hours from and to are those when it is open
    skip = lambda w: w in _LOOSE or w in _MONTHS or w in _WEEK or w in _NUMBER or w in _SCALE or w in _UNIT or w in _CASH or len(w) < 3
    count = lost = 0; missing = []
    names = {plain(w) for w in re.findall(r"(?<![.!?] )(?<!^)\b[A-ZÄÖÜ][\w-]+", said_)} if lang != 'de' else set()
    for w, g in mine_:
        strong = {x for x in g if groups[x]}
        if w in ('after', 'nach', 'over', 'auf', 'both', 'ende', 'due', 'wegen', 'because', 'weil', 'aufgrund', 'gilt', 'gelten', 'hit', 'hits', 'left', 'available', 'stands'): strong = set(); g = g & set(there)   # these mean many things
        if strong == {'steady'} and any(groups[x] and x != 'steady' for x in groups) or strong == {'began'} and re.search(r'\b(?:from|since|as of|starting|ab|seit)\b', here): strong = set(); g = set(); w = 'since'   # “stays closed until”, “from Monday”
        if strong == {'caused'} and re.search(r'\b%s (?:\S+ ){0,4}(?:deaths?|injuries|casualties)\b' % re.escape(w), s) or w == 'teilte' and re.search(r'\bmit\b', s): continue   # “caused 12 deaths” is another word for “12 dead”; the number is looked at above
        if g & set(there): count += 1; continue
        if strong and strong == g:
            if any(_alike(w, x) for x in stems): count += 1; continue
            if re.search(r'\b(?:if|unless|falls|wenn)\b[^,;]*\b%s\b' % re.escape(w), s): count += 1; lost += 1; missing.append(w); continue   # a condition tells nothing as having happened
            return '“%s”' % w
        if skip(w): continue
        if any(_alike(w, x) for x in wide) or g & set(named[0]): count += 1; continue
        if w in names and not g: return 'the name “%s”' % w
        count += 1; lost += 1; missing.append(w)
    if count and lost / count > (.5 if apart else .3): return 'the words %s' % ', '.join('“%s”' % w for w in missing[:4])
    if not count and not counts(s, lang) and not _days(said_): return 'anything about it'
    # a figure with what it counts belongs to the thing that its own line speaks of
    about_ = lambda t, l: {x for w, g in _said(t, l)[1] for x in (g or ({w} if not skip(w) else ())) if x not in (*_FATE, 'police', 'officials', 'people', 'caused', 'announced')}; own = about_(said_, lang)
    for c in counts(bare, lang):
        lines = [q for q in quotes if any(_equal(c['v'], h['v'], c['unit']) for h in counts(q, other))]
        if c['fate'] and lines and own and not apart and all(len(a := about_(q, other)) > 1 and not any(_alike(x, y) for x in a for y in own) for q in lines): return '“%s” for this' % c['words']
    # “not”, “may”, “will”: against the part of the quotes that tells the same
    parts = [p for q in [*quotes] for p in _CUT.split(plain(q)) if p and re.search('[a-z]{2}', p)]; cased = flat(whole)
    def mood(p, raw, tongue_):
        p = re.sub(r'\b(?:not (?:yet |fully )?(?:known|clear)|nicht (?:geklart|bekannt|klar)|not only|nicht nur|no longer than|no(?:t)? (?:more|less|fewer) than|(?:without|no|ohne|kein\w*) (?:power|electricity|strom)|no (?:trains|flights|buses|ferries)|(?:is|are|do|does|did|was|were) not (?:run|sail|fly|operat)\w*|(?:fahr|verkehr|flieg)\w* (?:\w+ ){0,5}nicht|fahr\w* (?:\w+ ){0,3}kein\w*|kein\w* (?:\w+ )?(?:zuge|fluge|busse)|(?:as|than) (?:\w+ ){0,3}expected|had expected)\b', ' ', p); p = re.sub(r'\b(?:falls|war)\b', ' ', p) if tongue_ == 'en' else p
        return dict(no=bool(_NOT.search(p)), denied=bool(_DENIED.search(p)), claimed=bool(_CLAIMED.search(p)), maybe=bool(_MAYBE.search(p) or re.search(r'\bcould\b(?! not)', p) or re.search(r'(?<![.!?] )(?<!^)\bmay\b', raw) or re.search(r'(?i)\b(?:könnte|dürfte)\w*', raw)), will=bool(_WILL.search(p)), done=bool(_DONE.search(p)))
    settled = False   # “nobody was hurt” against “no injuries”, whatever else the sentence tells
    for g in _FATE:
        a, b = [{bool(_NOT.search(p)) for p in all_ if g in _said(p, l)[0]} for all_, l in ((re.split(r', |\n', '\n'.join(p for p in _CUT.split(s) if p)), lang), (re.split(r', |\n', '\n'.join(parts)), other))]
        if a and b and not a & b: return 'whether anybody was %s' % g
        settled = settled or a == b == {True}
    he, she = r'\b(?:man|mann|boy|junge)\b', r'\b(?:woman|frau|girl|madchen)\b'
    if any(re.search(x, s) and not re.search(x, here) and re.search(y, here) and not re.search(y, s) for x, y in ((he, she), (she, he))): return 'whether it is a man or a woman'
    raw_of = lambda p: next((l for q in quotes for l in [flat(q)] if p in plain(l)), cased)
    if not parts: return ''
    for part in [p for p in _CUT.split(s) if p and len(p.split()) > 1]:
        g, w = _said(part, lang); mine = {x for x in g if x not in ('all', 'caused')}; me = mood(part, said_, lang)
        def weight(p):
            gp, wp = _said(p, other); return sum(3 if g[x] else 1 for x in mine & set(gp)) + sum(1 for x, y in w if not y and not skip(x) and any(_alike(x, z) for z, _ in wp)) + 2 * len(_days(part) & _days(p, True)) + 3 * sum(any(_equal(c['v'], h['v'], c['unit']) and c['unit'] == h['unit'] for h in counts(p, other)) for c in counts(part, lang))
        scored = [(weight(p), p) for p in parts]; best = max(x for x, _ in scored)
        if not best: continue
        def not_yet(p):
            """What the sentence tells as done stands there only behind a “will” or “plans to”."""
            ahead = ' '.join(m[0] for m in re.finditer(_WILL.pattern + r'[^,;]*', p)); free_ = _WILL.sub(' ', p.replace(ahead, ' ')) if ahead else p
            told = {x for x in mine & set(_said(p, other)[0]) if g[x]}; done = {x for n, _, r in _GROUP for x in [n] if x in told for m in r.finditer(part) if _DONE.search(m[0]) or _DONE.search(' '.join(part[:m.start()].split()[-4:]))}
            return not (done or told) or any(x not in _said(free_, other)[0] for x in done or told)
        if re.search(r'\b(?:can|kann|konnen)\b(?! not)', part): me['maybe'] = True
        def fits(p):
            it = mood(p, raw_of(p), other)
            if it['denied'] and not (me['denied'] or me['no']) or it['claimed'] and not (me['claimed'] or me['maybe'] or me['denied']) or it['maybe'] and not (me['maybe'] or me['claimed'] or me['denied']): return False
            if it['no'] != me['no'] and not settled and not (it['denied'] or me['denied']): return False
            if 'unknown' in _said(p, other)[0] and 'unknown' not in g and not (me['no'] or me['maybe'] or me['claimed']): return False
            if it['will'] and not (me['will'] or me['maybe'] or me['claimed']) and me['done'] and not_yet(p): return False
            if re.search(r'\b(?:announc|kundigt)\w* ', p): it['will'] = True   # “announces the closure”: it will close
            return not (me['will'] and not me['maybe'] and it['done'] and not it['will'] and not it['maybe'])
        if not any(fits(p) for x, p in scored if x == best): return 'it as certain, as done or as denied as you tell it'
    if wrong := _reversed(s, quotes, lang, other): return wrong
    # who did it to whom
    for g in ('won', 'attacked', 'bought', 'sued', 'approved', 'rejected'):
        r = next(r for n, _, r in _GROUP if n == g); a, b = r.search(s), r.search(here)
        if not a or not b or re.search(r'\b(?:by|von|vom)\b', s) or re.search(r'\b(?:by|von|vom)\b', here): continue
        who = names | {s.split()[0]}; order = lambda t, at: ({w for w in who if w in t[:at.start()]}, {w for w in who if w in t[at.end():]}); (x, y), (p, q) = order(s, a), order(here, b)
        if x & q - p and y & p - q: return 'who did it to whom'
    return ''


_AGAIN = re.compile(r"\b(?:re-?open\w*|resum(?:ed|es)|(?:open|running|back) again|wieder (?:offen|geoffnet|frei|in betrieb)|lauft .{0,30}\bwieder)\b")
_FROM, _TO = r'(?:since|from|as of|starting|seit|ab)', r'(?:until|till|through|bis)'


def _span_of(s, here):
    """What a sentence says otherwise about time than the quotes, both plain: since a day or until it, every Sunday or the first one, still closed or open again. A reason, or ''."""
    dated = lambda t, how: {d for m in re.finditer(r'\b%s (?:\w+ ){0,2}?([a-z]+)\b' % how, t) if m[1] in _WEEK or m[1] in _MONTHS for d in _days(m[1])}
    for mine, other in ((_FROM, _TO), (_TO, _FROM)):
        if (dated(s, mine) & dated(here, other)) - dated(here, mine): return 'whether it is from that day on or until then'
    day = r'(?:%s|day|tag|week|woche|month|monat)\b' % '|'.join(_WEEK); some = r'\b(?:first|second|third|fourth|last|every other|erste\w*|zweite\w*|dritte\w*|letzte\w*) '
    if re.search(r'\b(?:every|each|jede\w*) ' + day, s) and not re.search(r'\b(?:every|each|jede\w*) (?!other)' + day, re.sub(some + day + r'(?: (?:of|in|im|des) (?:every|each|jede\w*) \w+)?', ' ', here)) and re.search(some + day, here) and not re.search(some + day, s): return 'which days it is'
    shut = re.search(r"\b(?:still|remains?|stays?|is|are|bleib\w*|ist|sind|weiterhin)\b(?! no longer| not)[^,;.]{0,25}\b(?:closed|shut|gesperrt|geschlossen)\b", s)
    return 'whether it is open again' if shut and _AGAIN.search(here) and not _AGAIN.search(s) and not re.search(r'\b(?:but|except|aber|ausser|still closed|remains? closed|stays? closed|bleib\w* .{0,20}(?:gesperrt|geschlossen))\b', here) else ''


def advice(sentence, known=''):
    """Whether a sentence only advises, and tells nothing: no figure, no name that was not read, nothing that happened."""
    s = plain(sentence)
    return bool(ADVICE.match(flat(sentence))) and not (SELF.search(sentence) or EVERY.search(s) or _DONE.search(s) or counts(s, tongue(s)) or _days(sentence)) and all(plain(w) in plain(known) for w in re.findall(r"(?<!^)(?<![.!?] )\b[A-Z][\w-]+", flat(sentence)) if tongue(sentence) != 'de')


def alike(sentence, text):
    """How much of a sentence stands in one line of a text: 0 to 1. For what is the word of the page and not of the answer."""
    lang = tongue(sentence); mine = [(w, g) for w, g in _said(sentence, lang)[1] if (g or w not in _LOOSE) and len(w) > 2]; best = 0
    if len(mine) < 2: return 0
    for l in pieces(text):
        there = _said(l, tongue(l))[1]; groups = {x for _, g in there for x in g}; best = max(best, sum(bool(g & groups) or any(_alike(w, x) for x, _ in there) for w, g in mine) / len(mine))
    return best


_READY = re.compile(r'\b(?:ready|pick(?:ed)?[ -]?up|available|collect(?:ion)?|arriv\w+|deliver\w*|get it|abhol\w*)\b.*\b(?:by|from|at|after|before|ab|bis)\b', re.I)
_LACKS = re.compile(r"\b(?:(?:is |are |must be |to be )?(?:sold|bought|ordered|available|purchased) separately|(?:is |are )?(?:not|never) (?:included|in the box|part of (?:it|the (?:set|box)))|(?:is|are)n['’]?t (?:included|in the box)|(?:is |are )?required|requires|(?:ist |sind )?nicht (?:enthalten|dabei|inklusive|im lieferumfang(?: enthalten)?)|(?:ist |sind )?separat(?: (?:erhältlich|zu kaufen))?)\b", re.I)
_WITH = re.compile(r'\b(?:included|includes?|comes with|in the box|enthalten|inklusive|im lieferumfang|liegt bei|dabei)\b', re.I)
_BARE_OF = re.compile(r"\b(?:does(?: not|n['’]?t) (?:include|come with|have)|comes? without|(?:includes|comes with) no|(?:is |are )?(?:sold|shipped|delivered) without|(?:lieferung|geliefert|verkauf|verkauft|wird|werden) ohne|ohne|kommt ohne|enthält kein\w*|no|without|kein\w*)\b\s*(?:an? |any |the |eine?n? |das |die |den )?", re.I)


def _holds(line):
    """(what is missing, what comes with it) as one line says it: “No cable included” is not “cable included”."""
    needs, has = [], []
    for p in filter(None, map(flat, re.split(r'[;•|]\s*|,\s+|\.\s+|\b(?:but|aber|while)\b', line))):
        name = lambda *rs: (lambda x: re.sub(r'^(?:and|und|the|a|an|ein\w*|der|die|das)\s+', '', x, flags=re.I))(flat(re.sub('|'.join(r.pattern for r in rs), ' ', p, flags=re.I)).strip(' .:,-()')) or p
        none = _BARE_OF.search(p); lacks = _LACKS.search(p)
        if none and re.search(r'\b(?:required|requires|needed|necessary|nötig|erforderlich)\b', p, re.I): continue   # “no tools required”
        if none and (_WITH.search(p) or none.end() < len(p) and (none.start() == 0 and len(p) < 40 and re.match(r'(?:without|ohne|does|comes)', none[0], re.I) or re.match(r'does|comes?|includes|is|are|sold|shipped|delivered|wird|werden|kommt|enthält|lieferung|geliefert|verkauf', none[0], re.I))): needs.append(name(_BARE_OF, _WITH))
        elif lacks: needs.append(name(_LACKS))
        elif _WITH.search(p): has.append(name(_WITH))
    return ', '.join(needs), ', '.join(has)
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
        lacks_, has = _holds(line)
        if lacks_: out['needs'] = lacks_
        if has: out['includes'] = has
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
                k, q = max(times, key=lambda t: t[1][1]); use(k); when = LATER.search(own[k]['quote']); on = another_day(own[k]['quote'], l.get('on', '')) if l.get('day') == 'today' else ''
                if on == 'later': row['why'].append('ready only later: “%s”' % own[k]['quote'][:80]); continue
                if on == 'open' and not (when and not NAMED_DAY.fullmatch(when[0])): row['open'].append('it is ready on a day that has to be checked: “%s”' % own[k]['quote'][:80]); continue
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
