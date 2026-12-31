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
WEATHER = re.compile(r"\b(?:weather|wetter|forecast|umbrella|is it (?:going to )?(?:be )?(?:rain|snow|hail|storm|cold|hot|warm|sunny|windy|cloudy|freezing)\w*|(?:will|does|did) it (?:rain|snow|freeze|hail|storm)|how (?:hot|cold|warm|windy) (?:is it|will it)|temperature (?:in|outside|at|for|now|today|tomorrow|tonight)|degrees (?:is it|outside)|regnet es|schneit es)\b", re.I)
OTHER = re.compile(r"\b(?:apps?|page|website|site|html|widget|code|script|api|poem|story|song|essay|picture|image|icon|game|sales|revenue|budget|market|cash|demand|stock|space weather|under the weather|weather(?:ed|ing|proof)|climate|on average|average|usual(?:ly)?|typical(?:ly)?|normally|history|why does|how does|how do|what causes|in (?:january|february|march|april|may|june|july|august|september|october|november|december))\b", re.I)
_TIME = r"(?:right )?now|currently|at the moment|today|tonight|tomorrow|(?:this|next|the|over the|on the|in the|for the)?\s*(?:morning|afternoon|evening|night|weekend|week|month|coming days|next days|next few days)|(?:on |this |next )?(?:%s)day|heute|morgen|jetzt|later|soon|outside|here|there|please|thanks|like|going to be|look(?:ing)? like|celsius|fahrenheit|in celsius|in fahrenheit|at \d+(?::\d\d)?\s*(?:am|pm)?" % _DAY
_CUT = re.compile(r"[\s,]*\b(?:%s|and (?:do|will|should|is|what|how)\b.*|if\b.*|because\b.*|so (?:i|that)\b.*|for my\b.*|u|you|me|bro|man|pls)\s*$" % _TIME, re.I)
_IN = re.compile(r"\b(?=(?:in|at|for|near|around|of|over)\s+(?!(?:%s)\b)(?:the (?:city|town|village|area) of\s+)?([^\W\d_][^?!;:\n\"“”()]{0,70}))" % _TIME, re.I)
_FRONT = re.compile(r"^\W*(?:(?:what|how)(?:['’]?s| is| about)?\s+|(?:tell|show|give|get|check|find|look up|search)\s+(?:me\s+)?(?:for\s+)?)*(?:(?:the|today['’]?s|tomorrow['’]?s|current|latest)\s+)*([^\W\d_][\w .,'’-]{1,50}?)(?:['’]s)?\s+(?:weather|forecast)\b", re.I)
_NONE = {'', 'the', 'a', 'my', 'this', 'that', 'it', 'local', 'live', 'real', 'current', 'my area', 'my city', 'my town', 'my place', 'here', 'me', 'us', 'town', 'city', 'outside', 'home', 'today', 'tomorrow', 'some', 'any', 'good', 'bad', 'nice', 'weather', 'general', 'what', 'how', 'is', 'like', 'celsius', 'fahrenheit', 'check', 'real time', 'your', 'our'}
STATES = dict(x.split('=') for x in 'al=alabama ak=alaska az=arizona ar=arkansas ca=california co=colorado ct=connecticut de=delaware fl=florida ga=georgia hi=hawaii id=idaho il=illinois in=indiana ia=iowa ks=kansas ky=kentucky la=louisiana me=maine md=maryland ma=massachusetts mi=michigan mn=minnesota ms=mississippi mo=missouri mt=montana ne=nebraska nv=nevada nh=new_hampshire nj=new_jersey nm=new_mexico ny=new_york nc=north_carolina nd=north_dakota oh=ohio ok=oklahoma or=oregon pa=pennsylvania ri=rhode_island sc=south_carolina sd=south_dakota tn=tennessee tx=texas ut=utah vt=vermont va=virginia wa=washington wv=west_virginia wi=wisconsin wy=wyoming uk=united_kingdom england=united_kingdom usa=united_states us=united_states america=united_states uae=united_arab_emirates'.split())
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
    return len(t) < 70 and not OTHER.search(t) and bool(days(t, datetime.datetime.now()) or place(t) or re.search(r'\b(?:now|today|tonight|later|morning|afternoon|evening|night)\b', t, re.I)) and bool(re.fullmatch(r"(?:(?:and|ok|okay|so|then|what|how|about|for|is|it)\W+)*(?:%s|(?:in|for|at)\s+[^\W\d_][\w .,'’-]+|(?<=about )[^\W\d_][\w .,'’-]+?)(?:\s+(?:%s))*\W*" % (_TIME, _TIME), t, re.I))


def place(text):
    """The words of a message that name a place, as they were typed, or ''."""
    t = ' '.join(re.sub(r'https?://\S+', ' ', str(text)[:600]).split())
    for m in [*reversed(list(_IN.finditer(t))), *filter(None, [_FRONT.match(t)]), *filter(None, [re.search(r'\b(?:weather|forecast|wetter)\s+(?!(?:is|be|will|like|look|for|in|at|on|today|now)\b)([^\W\d_][^?!;:\n]{1,60})', t, re.I)]), *filter(None, [re.match(r'\W*(?:and\s+)?(?:what|how) about\s+(?!the weather)([^\W\d_][^?!;:\n]{1,60})', t, re.I)])]:
        p = re.split(r'(?<=\w{4})\. ', m[1])[0]
        while (q := _CUT.sub('', p)) != p: p = q
        p = re.sub(r"['’]s$", '', p.strip(' .,-')); p = re.sub(r'^(?:the|today|tomorrow)\s+', '', p, flags=re.I)
        if p.casefold() not in _NONE and len(p) > 1 and len(p.split()) < 7 and not WEATHER.search(p) and not re.fullmatch(_TIME, p, re.I): return p
    return ''


def days(text, now):
    """Which days are meant, as numbers from today: [] is now and the next two."""
    t = str(text).casefold()
    if re.search(r'\b(?:week|next days|next few days|coming days)\b', t) and 'weekend' not in t: return list(range(7))
    if 'weekend' in t: n = (5 - now.weekday()) % 7 if now.weekday() != 6 else 0; return [n, n + 1] if now.weekday() != 6 else [0]
    for n, d in enumerate(_DAY.split('|')):
        if re.search(r'\b%sday\b' % d, t): return [(n - now.weekday()) % 7 or (7 if 'next' in t else 0)]
    return [1] if re.search(r'\btomorrow\b', t) or re.search(r'\bmorgen\b', t) else []


def region():
    """The region set on this computer, as two letters, and its time zone. Only for the choice between places of one name and for the units."""
    land = ''
    try: from Foundation import NSLocale; land = str(NSLocale.currentLocale().objectForKey_('kCFLocaleCountryCodeKey') or '')
    except Exception: pass
    try: zone = os.path.realpath('/etc/localtime').split('zoneinfo/')[1]
    except Exception: zone = ''
    return land.upper(), zone


def _plain(s):
    import unicodedata
    return ' '.join(re.findall(r'\w+', ''.join(c for c in unicodedata.normalize('NFKD', str(s)) if not unicodedata.combining(c)).casefold()))


class Lost(Exception):
    """There is no such place. The words are for the person."""


class Sky:
    """Stands in the place of the web in gate.py (Leave.search), so the same rules hold for what goes out. get(url) gives JSON. last: what came back."""
    where = WHERE

    def __init__(self, get, home=region, clock=time.time): self.get, self.home, self.clock, self.last = get, home, clock, None

    def search(self, words):
        land, zone = self.home(); first, *rest = [x.strip() for x in str(words).split(',') if x.strip()]; parts = first.split(); more = list(map(_plain, rest)); found = []
        for n in range(len(parts), max(0, len(parts) - 3), -1):   # “San Mateo California” is no name: its last words say where
            extra = more + ([_plain(' '.join(parts[n:]))] if n < len(parts) else [])
            got = (self.get(FIND + urllib.parse.urlencode(dict(name=' '.join(parts[:n]), count=20, language='en', format='json'))) or {}).get('results') or []
            found = [p for p in got if all(self.of(p, e) for e in extra)]
            if found: break
        if not found: raise Lost('The weather service knows no place called “%s”.' % words)
        weight = lambda p: math.log10((p.get('population') or 0) + 10) + .8 * (p.get('country_code') == land) + .4 * (p.get('timezone') == zone) + (_plain(p['name']) == _plain(' '.join(parts[:n])))
        found.sort(key=weight, reverse=True); p = found[0]; mild = p.get('country_code') not in ('US', 'LR', 'MM') if not land else land not in ('US', 'LR', 'MM')
        ask = dict(latitude=round(p['latitude'], 3), longitude=round(p['longitude'], 3), current='temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m,wind_gusts_10m', daily='weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max', timezone='auto', forecast_days=9,
                   temperature_unit='celsius' if mild else 'fahrenheit', wind_speed_unit='mph' if not mild or land == 'GB' else 'kmh')
        v = self.get(SKY + urllib.parse.urlencode(ask, safe=','))
        other = next((x for x in found[1:] if _plain(x['name']) == _plain(p['name']) and _plain(self.label(x)) != _plain(self.label(p)) and (x.get('population') or 0) > 15000 and weight(x) > weight(p) - 2), None)
        self.last = dict(name=self.label(p), other=self.label(other) if other else '', at=self.clock(), sky=v, unit='°C' if mild else '°F', wind=' mph' if ask['wind_speed_unit'] == 'mph' else ' km/h')
        return [dict(url=PAGE, title='Weather for ' + self.last['name'], text='', service=WHERE)]

    @staticmethod
    def of(p, extra):
        e = STATES.get(extra, extra).replace('_', ' ')
        return e == _plain(p.get('country_code')) or any(e and e in (x := _plain(p.get(k))) and (e == x or len(e) > 3) for k in ('admin1', 'admin2', 'admin3', 'country'))

    @staticmethod
    def label(p): return ', '.join(dict.fromkeys(x for x in (p['name'], p.get('admin1'), p.get('country')) if x))


def said(last, which):
    """[(sentence, what it rests on)] from what the service sent. Raises ValueError if that is not what it should be."""
    num = lambda x: '%d' % math.floor(x + .5) if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) else (_ for _ in ()).throw(ValueError('no number'))
    v, u, w, out = last['sky'], last['unit'], last['wind'], []
    try:
        d, today = v['daily'], datetime.date.fromisoformat(v['current']['time'][:10]); c = v['current']; sky = lambda n: CODES.get(n, 'mixed weather')
        at = datetime.datetime.fromisoformat(c['time']); clock = '%d:%02d %s' % (at.hour % 12 or 12, at.minute, 'pm' if at.hour > 11 else 'am')
        if not which or 0 in which:
            wind = 'Wind %s%s%s' % (num(c['wind_speed_10m']), w, ', gusts up to %s%s' % (num(c['wind_gusts_10m']), w) if c['wind_gusts_10m'] > c['wind_speed_10m'] + 5 else '')
            out.append('**%s**: **%s %s** and %s at %s there. It feels like %s %s. %s, humidity %s%%.' % (last['name'], num(c['temperature_2m']), u, sky(c['weather_code']), clock, num(c['apparent_temperature']), u, wind, num(c['relative_humidity_2m'])))
        for n in which or [0, 1, 2]:
            day = today + datetime.timedelta(n); k = d['time'].index(day.isoformat()); name = 'Today' if n == 0 else 'Tomorrow' if n == 1 else day.strftime('%A'); rain = d['precipitation_probability_max'][k]
            out.append('%s: %s, %s to %s %s%s.' % (('**%s**, %s' % (last['name'], name.lower() if n < 2 else name)) if not out else name, sky(d['weather_code'][k]), num(d['temperature_2m_min'][k]), num(d['temperature_2m_max'][k]), u, ', %s%% chance of rain or snow' % num(rain) if rain is not None else ''))
    except (KeyError, TypeError, IndexError, ValueError) as e: raise ValueError('The weather service sent something else than the weather.') from e
    return out
