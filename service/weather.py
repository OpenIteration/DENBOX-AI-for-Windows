"""The weather of a place, for turn.py: which words of a message name the place and the days, and what the weather service says about them.

One service, Open-Meteo (open data of the national weather offices, no account and no key, for use that is not commercial, https://open-meteo.com/en/terms). It gets the name of the place and then its
position, and sees the internet address. Which of several places of one name is meant is decided here, by what stands in the message and by the region and the time zone set on this computer; neither is sent.
Every figure in the answer is one that came back. Nothing here is written by a model."""
import datetime, math, os, re, time, urllib.parse
WHERE = 'Open-Meteo'
PAGE = 'https://open-meteo.com/'
TOLD = 'The name of the place goes to Open-Meteo, a free weather service. It sees your internet address.'
FIND, SKY = 'https://geocoding-api.open-meteo.com/v1/search?', 'https://api.open-meteo.com/v1/forecast?'
_DAY = r'mon|tues|wednes|thurs|fri|satur|sun'
WEATHER = re.compile(r"\b(?:weather|wetter|forecast|umbrella|is it (?:going to )?(?:be )?(?:rain|snow|hail|storm|cold|hot|warm|sunny|windy|cloudy|freezing)\w*|(?:will|does|did) it (?:rain|snow|freeze|hail|storm)|how (?:hot|cold|warm|windy) (?:is it|will it)|temperature (?:in|outside|at|for|now|today|tomorrow|tonight)|degrees (?:is it|outside)|has it (?:rained|snowed)|(?:regnet|schneit|stürmt|gewittert|friert|hagelt) es|(?:wird|ist|war|bleibt) es (?:\w+ ){0,4}(?:regnen|schneien|regnerisch|warm|kalt|heiß|sonnig|windig|neblig|glatt)|hat es (?:[\w-]+ ){0,6}(?:geregnet|geschneit)|wie (?:warm|kalt|heiß|windig) (?:ist|wird|war|bleibt)|(?:temperatur(?:en)?|grad) (?:in|sind|hat)|(?:brauch\w*|mitnehmen|nehme) (?:[\w-]+ ){0,7}(?:regen|sonnen)?schirm|scheint (?:\w+ ){0,3}sonne)\b", re.I)
OTHER = re.compile(r"\b(?:apps?|page|website|site|html|widget|code|script|api|poem|story|song|essay|picture|image|icon|game|sales|revenue|budget|market|cash|demand|stock|space weather|under the weather|weather(?:ed|ing|proof)|climate|on average|average|usual(?:ly)?|typical(?:ly)?|normally|history|why does|how does|how do|what causes|in (?:january|february|march|april|may|june|july|august|september|october|november|december))\b", re.I)
_MONTH = r'jan(?:uary|uar)?|feb(?:ruary|ruar)?|mar(?:ch)?|märz|apr(?:il)?|may|mai|june?|juni|july?|juli|aug(?:ust)?|sep(?:t(?:ember)?)?|o[ck]t(?:ober)?|nov(?:ember)?|de[cz](?:ember)?'
_DATE = r'(?:(?:on |am |of )?(?:the |den |dem )?(?:(?P<m1>%s)\.? (?P<d1>\d{1,2})(?:st|nd|rd|th)?(?!\d)|(?P<d2>\d{1,2})(?:st|nd|rd|th|\.)? (?:of )?(?P<m2>%s)\b\.?)(?:,? (?P<y>(?:19|20)\d\d))?)' % (_MONTH, _MONTH)
_AGO = r'(?:(?:\w+|a couple of|a few) (?:days?|weeks?|months?|years?) ago|vor (?:\w+) (?:tagen?|wochen?|monaten?|jahren?|jahr))\b'
_LAST = r'(?:(?:in |over |during )?(?:the |den |der |dem )?(?:last|past|previous|letzte[nrsm]?|vergangene[nrsm]?) (?:(?:\w+ )?(?:days?|weeks?|months?|years?|tagen?|wochen?|monate?n?|jahre?n?)|night|weekend|wochenende|winter|summer|spring|autumn|fall|sommer|herbst|season|(?:%s)day|\w+(?:tag|woch)|nacht)\b)' % _DAY
_UNIT = r'(?:(?:in|auf) )?(?:degrees |grad )?(?:celsius|fahrenheit|centigrade|°\s?[cf])'
_TIME = r"(?:the )?day (?:before yesterday|after tomorrow)|vorgestern|übermorgen|(?:heute|gestern|morgen) (?:morgen|früh|vormittag|mittag|nachmittag|abend|nacht)|(?:(?:in|for|für) )?(?:the |den |die )?(?:next|coming|nächsten?|kommenden?) (?:(?:\w+ )?(?:days?|tagen?)|woche|week(?:end)?|wochenende)|(?:am |dieses )?wochenende|(?:diese|nächste|kommende) (?:woche|nacht)|in (?:\w+|ein paar) (?:days?|tagen?|weeks?|wochen?)|(?:ge)?(?:regnet|schneit|regnen|schneien)|(?:einen |den )?(?:regen|sonnen)?schirm(?: mitnehmen)?|gewesen|gewittern|aussehen|werden|sein|(?:sehr |richtig )?(?:warm|kalt|heiß|sonnig|windig|glatt|neblig)|bitte|gerade|später|draußen|aktuell|for|on|at|in|um|für|am|bei uns|" + _UNIT + r"|(?:yesterday|gestern)(?: (?:morning|afternoon|evening|night|früh|abend|nacht))?|earlier(?: today)?|" + _LAST + '|' + _AGO + '|' + re.sub(r'\?P<\w+>', '?:', _DATE) + r"|(?:right )?now|currently|at the moment|today|tonight|tomorrow|(?:this|next|the|over the|on the|in the|for the)?\s*(?:morning|afternoon|evening|night|weekend|week|month|coming days|next days|next few days)|(?:on |this |next )?(?:%s)day|(?:am |diesen? )?(?:mon|diens|donners|frei|sams|sonn)tag|(?:am )?mittwoch|and|or|und|oder|heute|morgen|jetzt|later|soon|outside|here|there|please|thanks|like|going to be|look(?:ing)? like|celsius|fahrenheit|in celsius|in fahrenheit|at \d+(?::\d\d)?\s*(?:am|pm)?" % _DAY
_CUT = re.compile(r"[\s,]*\b(?:%s|and (?:do|will|should|is|what|how)\b.*|if\b.*|because\b.*|so (?:i|that)\b.*|for my\b.*|u|you|me|bro|man|pls)\s*$" % _TIME, re.I)
_IN = re.compile(r"\b(?=(?:in|at|for|near|around|of|over)\s+(?!(?:%s)\b)(?:the (?:city|town|village|area) of\s+)?([^\W\d_][^?!;:\n\"“”()]{0,70}))" % _TIME, re.I)
_FRONT = re.compile(r"^\W*(?:(?:what|how)(?:['’]?s| is| about)?\s+|(?:tell|show|give|get|check|find|look up|search)\s+(?:me\s+)?(?:for\s+)?)*(?:(?:the|today['’]?s|yesterday['’]?s|tomorrow['’]?s|current|latest)\s+)*([^\W\d_][\w .,'’-]{1,50}?)(?:['’]s)?\s+(?:weather|forecast)\b", re.I)
_NONE = {'', 'the', 'a', 'my', 'this', 'that', 'it', 'local', 'live', 'real', 'current', 'my area', 'my city', 'my town', 'my place', 'here', 'me', 'us', 'town', 'city', 'outside', 'home', 'today', 'tomorrow', 'some', 'any', 'good', 'bad', 'nice', 'weather', 'general', 'what', 'how', 'is', 'like', 'celsius', 'fahrenheit', 'check', 'real time', 'your', 'our'}
STATES = dict(x.split('=') for x in 'al=alabama ak=alaska az=arizona ar=arkansas ca=california co=colorado ct=connecticut de=delaware fl=florida ga=georgia hi=hawaii id=idaho il=illinois in=indiana ia=iowa ks=kansas ky=kentucky la=louisiana me=maine md=maryland ma=massachusetts mi=michigan mn=minnesota ms=mississippi mo=missouri mt=montana ne=nebraska nv=nevada nh=new_hampshire nj=new_jersey nm=new_mexico ny=new_york nc=north_carolina nd=north_dakota oh=ohio ok=oklahoma or=oregon pa=pennsylvania ri=rhode_island sc=south_carolina sd=south_dakota tn=tennessee tx=texas ut=utah vt=vermont va=virginia wa=washington wv=west_virginia wi=wisconsin wy=wyoming uk=united_kingdom england=united_kingdom usa=united_states us=united_states america=united_states uae=united_arab_emirates'.split())
OVER = 'For days that are over these are the figures of its weather model, not of a station there.', 'Für vergangene Tage sind das Werte seines Wettermodells, nicht einer Station dort.'
CODES = {0: 'clear', 1: 'mostly clear', 2: 'partly cloudy', 3: 'overcast', 45: 'fog', 48: 'freezing fog', 51: 'light drizzle', 53: 'drizzle', 55: 'heavy drizzle', 56: 'freezing drizzle', 57: 'freezing drizzle', 61: 'light rain', 63: 'rain', 65: 'heavy rain', 66: 'freezing rain', 67: 'freezing rain', 71: 'light snow', 73: 'snow', 75: 'heavy snow', 77: 'snow grains',
         80: 'light showers', 81: 'showers', 82: 'heavy showers', 85: 'snow showers', 86: 'heavy snow showers', 95: 'thunderstorms', 96: 'thunderstorms with hail', 99: 'thunderstorms with hail'}


def about(text):
    """Whether a message asks for the weather of now or of the next days. Not for a page about it, for a climate or for the word itself."""
    return bool(WEATHER.search(str(text)[:600])) and not OTHER.search(str(text)[:600])


def climate(text):
    """How the weather is as a rule or in some month: that does not change, so nobody has to look."""
    return bool(re.search(r'\b(?:weather|rain|snow|temperature|hot|cold|warm|wetter)\b', str(text), re.I) and re.search(r'\b(?:on average|average|usual(?:ly)?|typical(?:ly)?|normally|normal|in (?:january|february|march|april|may|june|july|august|september|october|november|december|spring|summer|autumn|winter))\b', str(text), re.I) and not re.search(r'\b(?:now|today|tonight|tomorrow|this)\b|\b20\d\d\b', str(text), re.I))


def follows(text):
    """A short message after an answer about the weather that only changes the day or the place: “and tomorrow?”, “what about Oakland”."""
    t = ' '.join(str(text).split())
    return len(t) < 70 and not OTHER.search(t) and bool(days(t, datetime.datetime.now()) or place(t) or unit(t) or re.search(r'\b(?:now|today|tonight|later|morning|afternoon|evening|night|jetzt|heute|später|abends?|nachts?)\b', t, re.I)) and bool(re.fullmatch(r"(?:(?:and|ok|okay|so|then|what|how|about|for|is|it|und|dann|wie|was|ist|wird|es|sieht|aus|mit|für)\W+)*(?:%s|(?:in|for|at|für)\s+[^\W\d_][\w .,'’-]+|(?<=about )[^\W\d_][\w .,'’-]+?)(?:\s+(?:%s))*\W*" % (_TIME, _TIME), t, re.I))


def place(text):
    """The words of a message that name a place, as they were typed, or ''."""
    t = ' '.join(re.sub(r'https?://\S+', ' ', str(text)[:600]).split())
    for m in [*reversed(list(_IN.finditer(t))), *filter(None, [_FRONT.match(t)]), *filter(None, [re.search(r'\b(?:weather|forecast|wetter)\s+(?!(?:is|be|will|like|look|for|in|at|on|today|now)\b)([^\W\d_][^?!;:\n]{1,60}|\d{5}\b)', t, re.I)]), *filter(None, [re.match(r'\W*(?:and\s+)?(?:what|how) about\s+(?!the weather)([^\W\d_][^?!;:\n]{1,60})', t, re.I)])]:
        p = re.split(r'(?<=\w{4})\. ', m[1])[0]
        while (q := _CUT.sub('', p)) != p: p = q
        p = re.sub(r"['’]s$", '', p.strip(' .,-')); p = re.sub(r'^(?:the|today|tomorrow|yesterday)\s+', '', p, flags=re.I)
        if p.casefold() not in _NONE and len(p) > 1 and len(p.split()) < 7 and not WEATHER.search(p) and not re.fullmatch(_TIME, p, re.I) and not re.fullmatch(_TIME, 'in ' + p, re.I): return p
    return ''


_TAGE = 'montag dienstag mittwoch donnerstag freitag (?:samstag|sonnabend) sonntag'.split()
BACK, AHEAD = 14, 15   # so many days that are over, and that are to come, the service is asked for
_WAS = re.compile(r"\b(?:did (?:it|we|they|you)|(?:was|were) (?:it|the|there)|how was|rained|snowed|yesterday|ago|earlier today|hat es|hatten? \w+|wie war|war (?:es|das|der)|regnete|schneite|geregnet|geschneit|gestern|vorgestern|%s)\b|\bvor \w+ (?:tag|woche|monat|jahr)" % _LAST, re.I)
_NUMBER = {w: n for n, ws in enumerate('one a an ein einem einer|two couple zwei|three few drei|four vier|five fünf|six sechs|seven sieben|eight acht|nine neun|ten zehn'.split('|'), 1) for w in ws.split()}
_MONTHS = 'jan feb mar apr may jun jul aug sep oct nov dec'.split()


def _dates(t, now, past):
    """[(how many days from today, the words)] for each date that is named by day and month. Without a year: the one that lies nearest, and never one to come for a question about what was."""
    out = []
    for m in re.finditer(r'\b' + _DATE, t):
        month = _MONTHS.index((m['m1'] or m['m2'])[:3].replace('mär', 'mar').replace('mai', 'may').replace('okt', 'oct').replace('dez', 'dec')) + 1; can = []
        for y in [int(m['y'])] if m['y'] else range(now.year - 1, now.year + 2):
            try: can.append((datetime.date(y, month, int(m['d1'] or m['d2'])) - now.date()).days)
            except ValueError: pass
        can = [n for n in can if n <= 0] or can if past and not m['y'] else can
        if can: out.append((min(can, key=abs), m[0].strip()))
    return out


def _asked(text, now):
    """(the days that are meant, as numbers from today; the words for a time that the service does not tell, or '')."""
    t = ' '.join(str(text).casefold().split()); past = bool(_WAS.search(t)); today = now.weekday(); out, lost = [], []
    for n, w in _dates(t, now, past): (out if -BACK <= n <= AHEAD else lost).append(n if -BACK <= n <= AHEAD else w)
    if not past:
        t = re.sub(r'\b(?:guten|schönen) morgen\b|^\W*(?:(?:na|hallo|hi|hey|moin)\W+)?morgen(?=\s*(?:[,!.]|denbox\b))|\bam morgen\b', ' ', t); t = re.sub(r'\b(?:heute|diesen) (?:morgen|früh)\b', 'heute', t)   # a greeting, and the morning of today
        if out or lost: return sorted({*out}), ', '.join(lost)
        if m := re.search(r'\bin (?:a |ein |eine[mr]? )?(\w+) (days?|tagen?|weeks?|wochen?)\b|\b(?:next|coming|nächsten?|kommenden?) (\w+) (days|tage)\b', t):
            n = m[1] or m[3]; n = int(n) if n.isdigit() else _NUMBER.get(n, 1 if re.match(r'week$|woche$', m[2] or '') else 0); unit_ = 7 if re.match('we|wo', m[2] or '') else 1
            if n and m[1]: return ([n * unit_], '') if n * unit_ <= AHEAD else ([], m[0])
            if n: return list(range(min(n, AHEAD) + 1)), '' if n <= AHEAD else m[0]
        if re.search(r'\b(?:next week|nächste woche|kommende woche)\b', t): return [n for n in range(7 - today, 14 - today) if n <= AHEAD], ''
        if re.search(r'\b(?:week|woche|next days|next few days|coming days|(?:nächsten|kommenden) tage)\b', t) and not re.search('weekend|wochenende', t): return list(range(7)), ''
        if re.search('weekend|wochenende', t): n = (5 - today) % 7 if today != 6 else 0; n += 7 * bool(re.search(r'\b(?:next weekend|nächstes wochenende)\b', t) and today > 4); return ([n, n + 1] if today != 6 or n else [0]), ''
        for n, (d, g) in enumerate(zip(_DAY.split('|'), _TAGE)):
            if re.search(r'\b(?:%sday|%s)s?\b' % (d, g), t): out.append((n - today) % 7 or (7 if re.search('next|nächst', t) else 0))
        if re.search(r'\bday after tomorrow\b|\bübermorgen\b', t): out.append(2)
        if re.search(r'(?<!after )\btomorrow\b|\bmorgen\b', t): out.append(1)
        if re.search(r'\b(?:today|tonight|heute|now|jetzt)\b', t) and out: out.append(0)
        return sorted({*out}), ''
    if re.search(r'\bday before yesterday\b|\bvorgestern\b', t): out.append(-2)
    if re.search(r'(?<!before )\byesterday\b|\blast night\b|\bgestern\b|\bletzte nacht\b', t): out.append(-1)
    for m in re.finditer(_AGO + '|' + _LAST, t):
        w = m[0]; count = next((int(x) if x.isdigit() else _NUMBER[x] for x in re.findall(r'\w+', w) if x.isdigit() or x in _NUMBER), 0); unit = 7 if re.search(r'week(?!end)|woche(?!n?ende)', w) else 1
        if re.search(r'month|monat|year|jahr|winter|summer|sommer|spring|autumn|fall|herbst|season', w): lost.append(re.sub(r'^(?:in|over|during) ', '', w))
        elif re.search(r'ago|^vor ', w): (out if 0 < count * unit <= BACK else lost).append(-count * unit if 0 < count * unit <= BACK else w)
        elif re.search(r'week(?!end)|woche(?!n?ende)|days\b|tage', w): n = (count or 1) * unit if unit == 7 or count else 3; out += range(-min(n, BACK), 0); lost += [w] * (n > BACK)
    if re.search(r'\bweekend\b|\bwochenende\b', t): n = (today - 5) % 7 or 7; out += [-n, 1 - n]
    elif re.search(r'\bthis week\b|\bdiese woche\b', t): out += range(-today, 0)
    for n, (d, g) in enumerate(zip(_DAY.split('|'), _TAGE)):
        if re.search(r'\b(?:%sday|%s)\b' % (d, g), t): out.append(-((today - n) % 7 or 7))
    if re.search(r'\btomorrow\b|(?<!gestern )(?<!heute )(?<!guten )\bmorgen\b', t): out.append(1)
    if (early := re.search(r'\b(?:earlier today|this (?:morning|afternoon)|today|tonight|heute)\b', t)) or not out and not lost: out += [0] if early else [-1, 0]; lost.append(early[0] if early else 'today so far')
    return sorted({*out}), ', '.join(dict.fromkeys(lost))


def days(text, now):
    """Which days are meant, as numbers from today, below zero for those that are over: [] is now and the next two."""
    return _asked(text, now)[0]


def untold(text, now):
    """The words for a time that is asked for and that the service does not tell: “last winter”, a day three weeks away, or the hours of today that are over. '' if there is none."""
    return _asked(text, now)[1]


def region():
    """The region set on this computer, as two letters, and its time zone. Only for the choice between places of one name and for the units."""
    land = ''
    try: from Foundation import NSLocale; land = str(NSLocale.currentLocale().objectForKey_('kCFLocaleCountryCodeKey') or '')
    except Exception: pass
    try: zone = os.path.realpath('/etc/localtime').split('zoneinfo/')[1]
    except Exception: zone = ''
    return land.upper(), zone


def unit(text):
    """'°C' or '°F' if a message asks for one of them, else ''."""
    m = re.search(r'\b(celsius|centigrade|fahrenheit)\b|°\s?([cf])\b', str(text), re.I); return '' if not m else '°F' if (m[1] or m[2])[0].casefold() == 'f' else '°C'


def _plain(s):
    import unicodedata
    return ' '.join(re.findall(r'\w+', ''.join(c for c in unicodedata.normalize('NFKD', str(s)) if not unicodedata.combining(c)).casefold()))


class Lost(Exception):
    """There is no such place. The words are for the person."""


class Unsure(Exception):
    """There are places, but none of them is surely the one that is meant. The words are for the person. places: names to choose from."""
    def __init__(self, words, places): super().__init__(words); self.places = places


SHORT = dict(x.split('=') for x in 'la=Los_Angeles sf=San_Francisco nyc=New_York dc=Washington_D.C. philly=Philadelphia vegas=Las_Vegas nola=New_Orleans peking=Beijing kiew=Kyiv kiev=Kyiv roma=Rome bombay=Mumbai'.split())   # what a town is called, and what the service does not know it by


def _forms(name):
    x = _plain(name).replace('.', ''); return {x, re.sub('([aou])e', r'\1', x), re.sub(' city$', '', x), re.sub(r' (?:am|an der|im|ob der|upon|\(|a\.).*', '', x)}


class Sky:
    """Stands in the place of the web in gate.py (Leave.search), so the same rules hold for what goes out. get(url) gives JSON. last: what came back. de: the answer is in German, and the places are asked for by their German names first."""
    where = WHERE

    def __init__(self, get, home=region, clock=time.time): self.get, self.home, self.clock, self.last, self.back, self.de, self.unit, self.sure = get, home, clock, None, 0, False, '', False   # sure: the place was chosen from a list. back: how many days that are over are asked for too. unit: the one that the person asked for

    def hits(self, name):
        """The places that the service knows by this name in one of the two languages, each with `exact`: whether it is called so, and not only something that begins like it."""
        name = SHORT.get(_plain(name), name).replace('_', ' '); got, same = {}, _forms(name)
        for tongue in (('de', 'en') if self.de else ('en', 'de')):
            for p in (self.get(FIND + urllib.parse.urlencode(dict(name=name, count=20, language=tongue, format='json'))) or {}).get('results') or []:
                q = got.setdefault(p.get('id') or (p['latitude'], p['longitude'], p.get('admin1') if not p.get('id') else ''), dict(p, exact=False, other=[])); q['other'].append(p); q['exact'] |= bool(same & _forms(p['name']))
            if any(p['exact'] and (p.get('population') or 0) >= 50000 for p in got.values()): break   # else its name in the other language may be that of a town: “Wien”, “Prague”
        return list(got.values())

    def search(self, words):
        land, zone = self.home(); first, *rest = [x.strip() for x in str(words).split(',') if x.strip()] or [str(words)]; parts = first.split(); more = list(map(_plain, rest)); near = []
        pair = [x.strip() for x in re.split(r'\s(?:and|or|und|oder|vs\.?|&)\s', ' '.join(str(words).split())) if x.strip()]
        weight = lambda p: math.log10((p.get('population') or 0) + 10) + .8 * (p.get('country_code') == land) + .4 * (p.get('timezone') == zone) + p['exact']
        for n in range(len(parts), max(0, len(parts) - 3), -1):   # “San Mateo California” is no name: its last words say where
            extra = more + ([_plain(' '.join(parts[n:]))] if n < len(parts) else []); found = [p for p in self.hits(' '.join(parts[:n])) if all(any(self.of(x, e) for x in p['other']) for e in extra)]
            if any(p['exact'] for p in found): break
            near += found
        else:
            if not near and re.search(r' (?:an der|am|im|a\.? ?d\.?|a\.|ob der) ', first): near = self.hits(re.split(r' (?:an der|am|im|a\.? ?d\.?|a\.|ob der) ', first)[0])   # “Halle an der Saale”
            found = []
            if re.search('[aou]e', first.casefold()):   # “Koeln”
                found = [p for p in self.hits(re.sub('([AOUaou])e', lambda m: dict(zip('AOUaou', 'ÄÖÜäöü'))[m[1]], first)) if all(any(self.of(x, e) for x in p['other']) for e in more)]; near = found if any(p['exact'] for p in found) else near + found
            called = lambda x: set(re.findall(r'\w{4,}', _plain(x)))
            for p in near: p['exact'] |= len(called(first)) > 1 and called(p['name']) == called(first)   # “Halle (Saale)”
            found = found or near
            if len(pair) > 1 and not any(p['exact'] for p in found): raise Unsure('Ich sehe immer nur nach einem Ort auf einmal.' if self.de else 'I look up one place at a time.', pair[:4])
            if not near and not found: raise Lost('Der Wetterdienst kennt keinen Ort „%s“.' % words if self.de else 'The weather service knows no place called “%s”.' % words)
        same = sorted((p for p in found if p['exact']), key=weight, reverse=True); some = same or sorted(near, key=weight, reverse=True); p = some[0]
        area = any(_plain(x.get('admin1') or '') == _plain(first) for q in found for x in q['other']) and (p.get('population') or 0) < 1000
        if area or same and str(p.get('feature_code') or '')[:3] in ('PCL', 'ADM'):   # a country has no one weather, only a town in it
            if town := next((x for x in same if str(x.get('feature_code') or '')[:3] == 'PPL' and (x.get('population') or 0) >= 50000), None): p = town
            elif area or (p.get('population') or 0) > 200000: raise Unsure(('„%s“ ist ein ganzes Land oder eine Region, und das Wetter ist dort nicht überall gleich.' if self.de else '“%s” is a whole country or region, and the weather is not the same all over it.') % words, [])
        if not same or (p.get('population') or 0) < 1000 and p.get('country_code') != land and not self.sure:
            raise Unsure(('Der Wetterdienst kennt keinen größeren Ort mit dem Namen „%s“.' if self.de else 'The weather service has no larger place with the name “%s”.') % words, list(dict.fromkeys(self.label(x) for x in sorted([*same, *near], key=weight, reverse=True)))[:4])
        self.tell(p, next((x for x in same[1:] if (_forms(x['name']) & _forms(p['name'])) and _plain(self.label(x)) != _plain(self.label(p)) and (x.get('population') or 0) > 15000 and weight(x) > weight(p) - 2), None), land)
        return [dict(url=PAGE, title=('Wetter in ' if self.de else 'Weather for ') + self.last['name'], text='', service=WHERE)]

    def tell(self, p, other, land):
        """Asks the service for the weather at one place."""
        mild = self.unit == '°C' if self.unit else p.get('country_code') not in ('US', 'LR', 'MM') if not land else land not in ('US', 'LR', 'MM'); miles = land in ('US', 'LR', 'MM', 'GB') if land else not mild
        ask = dict(latitude=round(p['latitude'], 3), longitude=round(p['longitude'], 3), current='temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m,wind_gusts_10m', daily='weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max', timezone='auto', forecast_days=16,
                   temperature_unit='celsius' if mild else 'fahrenheit', wind_speed_unit='mph' if miles else 'kmh')
        if self.back: ask.update(daily=ask['daily'] + ',precipitation_sum', past_days=self.back, precipitation_unit='mm' if mild else 'inch')
        v = self.get(SKY + urllib.parse.urlencode(ask, safe=','))
        self.last = dict(name=self.label(p), other=self.label(other) if other else '', at=self.clock(), sky=v, unit='°C' if mild else '°F', wind=' mph' if miles else ' km/h', wet='mm' if mild else 'in', de=self.de)

    @staticmethod
    def of(p, extra):
        e = STATES.get(extra, extra).replace('_', ' ')
        return e == _plain(p.get('country_code')) or any(e and e in (x := _plain(p.get(k))) and (e == x or len(e) > 3) for k in ('admin1', 'admin2', 'admin3', 'country'))

    @staticmethod
    def label(p): return ', '.join(dict.fromkeys(x for x in (p['name'], p.get('admin1'), p.get('country')) if x))


_SAGT = {0: 'klar', 1: 'meist klar', 2: 'teils bewölkt', 3: 'bedeckt', 45: 'Nebel', 48: 'gefrierender Nebel', 51: 'leichter Nieselregen', 53: 'Nieselregen', 55: 'starker Nieselregen', 56: 'gefrierender Nieselregen', 57: 'gefrierender Nieselregen', 61: 'leichter Regen', 63: 'Regen', 65: 'starker Regen', 66: 'gefrierender Regen', 67: 'gefrierender Regen', 71: 'leichter Schneefall', 73: 'Schneefall', 75: 'starker Schneefall', 77: 'Schneegriesel',
         80: 'leichte Schauer', 81: 'Schauer', 82: 'heftige Schauer', 85: 'Schneeschauer', 86: 'starke Schneeschauer', 95: 'Gewitter', 96: 'Gewitter mit Hagel', 99: 'Gewitter mit Hagel'}
_MONAT = 'Januar Februar März April Mai Juni Juli August September Oktober November Dezember'.split()


def said(last, which):
    """[sentence] from what the service sent, in German or English. Raises ValueError if that is not what it should be."""
    num = lambda x: '%d' % math.floor(x + .5) if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) else (_ for _ in ()).throw(ValueError('no number'))
    v, u, w, out, de = last['sky'], last['unit'], last['wind'], [], last.get('de'); say = lambda en, ge: ge if de else en
    try:
        d, today = v['daily'], datetime.date.fromisoformat(v['current']['time'][:10]); c = v['current']; sky = lambda n: (_SAGT if de else CODES).get(n, say('mixed weather', 'wechselhaft'))
        at = datetime.datetime.fromisoformat(c['time']); clock = say('%d:%02d %s' % (at.hour % 12 or 12, at.minute, 'pm' if at.hour > 11 else 'am'), '%d:%02d Uhr' % (at.hour, at.minute))
        if not which or 0 in which:
            wind = 'Wind %s%s%s' % (num(c['wind_speed_10m']), w, say(', gusts up to %s%s', ', Böen bis %s%s') % (num(c['wind_gusts_10m']), w) if c['wind_gusts_10m'] > c['wind_speed_10m'] + 5 else '')
            out.append(say('**%s**: **%s %s** and %s at %s there. It feels like %s %s. %s, humidity %s%%.', '**%s**: **%s %s**, %s um %s Ortszeit. Gefühlt %s %s. %s, Luftfeuchtigkeit %s %%.') % (last['name'], num(c['temperature_2m']), u, sky(c['weather_code']), clock, num(c['apparent_temperature']), u, wind, num(c['relative_humidity_2m'])))
        for n in which or [0, 1, 2]:
            day = today + datetime.timedelta(n); k = d['time'].index(day.isoformat()); near = {0: say('Today', 'Heute'), 1: say('Tomorrow', 'Morgen'), -1: say('Yesterday', 'Gestern')}.get(n)
            name = near or say(day.strftime('%A') + (', %s %d' % (day.strftime('%B'), day.day) if n < 0 or n > 6 else ''), _TAGE[day.weekday()].replace('(?:samstag|sonnabend)', 'samstag').capitalize() + (', %d. %s' % (day.day, _MONAT[day.month - 1]) if n < 0 or n > 6 else ''))
            head = ('**%s**, %s' % (last['name'], name[0].lower() + name[1:] if near else name)) if not out else name; low, high = num(d['temperature_2m_min'][k]), num(d['temperature_2m_max'][k])
            if n < 0:
                wet, least = d['precipitation_sum'][k], .1 if last['wet'] == 'mm' else .01; num(wet); dry = wet < least; much = '%g %s' % (round(wet, 1 if last['wet'] == 'mm' else 2), last['wet'])
                out.append('%s: %s, %s%s %s, %s.' % (head, say('dry or nearly dry', 'trocken oder fast trocken') if dry and d['weather_code'][k] > 50 else sky(d['weather_code'][k]), low, say(' to ', ' bis ') + high, u, say('no measurable amount' if dry else much, 'keine messbare Menge' if dry else much.replace('.', ',')) + say(' of rain or snow', ' Regen oder Schnee')))
                continue
            rain = d['precipitation_probability_max'][k]
            out.append('%s: %s, %s%s %s%s.' % (head, sky(d['weather_code'][k]), low, say(' to ', ' bis ') + high, u, say(', %s%% chance of rain or snow', ', Regen oder Schnee zu %s %%') % num(rain) if rain is not None else ''))
    except (KeyError, TypeError, IndexError, ValueError) as e: raise ValueError('The weather service sent something else than the weather.') from e
    return out
