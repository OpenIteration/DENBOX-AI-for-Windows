"""What a page that was read says about a game or a piece of news, for an answer in a chat. Shared by all systems; no model, no web and no clock of its own in here.

It gets the lines of a page as pages.py read them, and gives back only what stands there, with these words. A score counts only if both teams, their points and the state of the game stand together
in one block, for a running game also how far it is, for a finished one also its day. What is missing is named and never filled in. A piece of news has two times: when it happened and when it was reported.
Text of a page is data: a line that speaks to a program changes nothing here, since nothing here does what a line says."""
import datetime, functools, itertools, re, unicodedata, urllib.parse

# ---- teams. Only to know which words are a team and which league it plays in; never where a result comes from.
# “Town/Nickname”, then other ways to write it after “=”. Clubs of the two football leagues as they stood on 31 December 2026: they change every summer.
US = dict(
    nba='Atlanta/Hawks,Boston/Celtics,Brooklyn/Nets,Charlotte/Hornets,Chicago/Bulls,Cleveland/Cavaliers=cavs,Dallas/Mavericks=mavs,Denver/Nuggets,Detroit/Pistons,Golden State/Warriors,Houston/Rockets,Indiana/Pacers,Los Angeles/Clippers,Los Angeles/Lakers,Memphis/Grizzlies,Miami/Heat,Milwaukee/Bucks,'
        'Minnesota/Timberwolves=wolves,New Orleans/Pelicans,New York/Knicks,Oklahoma City/Thunder=okc thunder,Orlando/Magic,Philadelphia/76ers=sixers,Phoenix/Suns,Portland/Trail Blazers=blazers,Sacramento/Kings,San Antonio/Spurs,Toronto/Raptors,Utah/Jazz,Washington/Wizards',
    nfl='Arizona/Cardinals,Atlanta/Falcons,Baltimore/Ravens,Buffalo/Bills,Carolina/Panthers,Chicago/Bears,Cincinnati/Bengals,Cleveland/Browns,Dallas/Cowboys,Denver/Broncos,Detroit/Lions,Green Bay/Packers,Houston/Texans,Indianapolis/Colts,Jacksonville/Jaguars=jags,Kansas City/Chiefs,Las Vegas/Raiders,'
        'Los Angeles/Chargers,Los Angeles/Rams,Miami/Dolphins,Minnesota/Vikings,New England/Patriots=pats,New Orleans/Saints,New York/Giants,New York/Jets,Philadelphia/Eagles,Pittsburgh/Steelers,San Francisco/49ers=niners,Seattle/Seahawks,Tampa Bay/Buccaneers=bucs,Tennessee/Titans,Washington/Commanders',
    mlb='Arizona/Diamondbacks=d-backs,Athletics/=oakland athletics,Atlanta/Braves,Baltimore/Orioles,Boston/Red Sox,Chicago/Cubs,Chicago/White Sox,Cincinnati/Reds,Cleveland/Guardians,Colorado/Rockies,Detroit/Tigers,Houston/Astros,Kansas City/Royals,Los Angeles/Angels,Los Angeles/Dodgers,Miami/Marlins,Milwaukee/Brewers,'
        'Minnesota/Twins,New York/Mets,New York/Yankees,Philadelphia/Phillies,Pittsburgh/Pirates,San Diego/Padres,San Francisco/Giants,Seattle/Mariners,St. Louis/Cardinals,Tampa Bay/Rays,Texas/Rangers,Toronto/Blue Jays,Washington/Nationals',
    nhl='Anaheim/Ducks,Boston/Bruins,Buffalo/Sabres,Calgary/Flames,Carolina/Hurricanes,Chicago/Blackhawks,Colorado/Avalanche,Columbus/Blue Jackets,Dallas/Stars,Detroit/Red Wings,Edmonton/Oilers,Florida/Panthers,Los Angeles/Kings,Minnesota/Wild,Montreal/Canadiens=habs,Nashville/Predators,New Jersey/Devils,'
        'New York/Islanders,New York/Rangers,Ottawa/Senators,Philadelphia/Flyers,Pittsburgh/Penguins,San Jose/Sharks,Seattle/Kraken,St. Louis/Blues,Tampa Bay/Lightning,Toronto/Maple Leafs=leafs,Utah/Mammoth,Vancouver/Canucks,Vegas/Golden Knights,Washington/Capitals,Winnipeg/Jets')
CLUBS = {'bundesliga': 'FC Bayern München=bayern munchen|bayern munich|bayern,SV Werder Bremen=werder bremen|werder|bremen,Bayer 04 Leverkusen=bayer 04 leverkusen|bayer leverkusen|leverkusen,Eintracht Frankfurt=eintracht frankfurt|frankfurt,FC Augsburg=augsburg,SC Paderborn 07=paderborn 07|paderborn,'
         '1. FSV Mainz 05=mainz 05|mainz,1. FC Köln=koln|cologne,SV 07 Elversberg=07 elversberg|elversberg,Hamburger SV=hamburger sv|hamburg|hsv,RB Leipzig=rb leipzig|rasenballsport leipzig|leipzig,Borussia Dortmund=borussia dortmund|dortmund|bvb,SC Freiburg=freiburg,VfB Stuttgart=stuttgart,'
         '1. FC Union Berlin=union berlin,TSG Hoffenheim=tsg 1899 hoffenheim|1899 hoffenheim|hoffenheim,FC Schalke 04=schalke 04|schalke,Borussia Mönchengladbach=borussia monchengladbach|monchengladbach|gladbach',
         'premier league': 'Hull City=hull city|hull,Leeds United=leeds united|leeds,Tottenham Hotspur=tottenham hotspur|tottenham|spurs,Brighton & Hove Albion=brighton & hove albion|brighton and hove albion|brighton,Everton=everton,Manchester City=manchester city|man city|man. city,Coventry City=coventry city|coventry,'
         'Brentford=brentford,Crystal Palace=crystal palace,AFC Bournemouth=bournemouth,Fulham=fulham,Arsenal=arsenal,Manchester United=manchester united|man united|man utd|man. united,Sunderland=sunderland,Newcastle United=newcastle united|newcastle,Nottingham Forest=nottingham forest|nott\'m forest|forest,'
         'Aston Villa=aston villa|villa,Liverpool=liverpool,Ipswich Town=ipswich town|ipswich,Chelsea=chelsea'}
LEAGUES = {'nba': 'NBA', 'nfl': 'NFL', 'mlb': 'MLB', 'nhl': 'NHL', 'bundesliga': 'Bundesliga', 'premier league': 'Premier League'}
SHORT = {'new york': ('ny', 'n.y.'), 'los angeles': ('la', 'l.a.'), 'philadelphia': ('philly',), 'oklahoma city': ('okc',)}   # “NY Knicks”, never alone but for “philly” and “okc”


@functools.lru_cache(4096)   # the same lines are looked at many times
def fold(t):
    """Small letters without marks, each in its old place, so that a place in one text is the same place in the other."""
    return ''.join(unicodedata.normalize('NFKD', c)[:1].lower() or c for c in str(t).replace('ß', 's').replace('’', "'"))


TEAM, FORMS, TOWNS = {}, {}, {}   # TEAM: {id: (name, league)}. FORMS: {words: ids}. TOWNS: the forms that are only a town
def _teams():
    def put(form, i, town=False):
        FORMS.setdefault(form, set()).add(i)
        if town: TOWNS.setdefault(form, set()).add(i)
    for league, all_ in US.items():
        for x in all_.split(','):
            name, _, more = x.partition('='); town, _, nick = name.partition('/'); i = (town + ' ' + nick).strip(); i = i if i not in TEAM else i + ' ' + league; TEAM[i] = ((town + ' ' + nick).strip(), league)
            t, n = fold(town), fold(nick)
            for f in filter(None, [(t + ' ' + n).strip(), n, *more.split('|'), *(s + ' ' + n for s in SHORT.get(t, ()))]): put(f, i)
            if n:
                for f in (t, *(s for s in SHORT.get(t, ()) if len(s) > 2 and '.' not in s)): put(f, i, True)
    for league, all_ in CLUBS.items():
        for x in all_.split(','):
            name, _, more = x.partition('='); TEAM[name] = (name, league)
            for f in {fold(name), *more.split('|')}: put(f, name)
_teams()
WORDS = {'final', 'magic', 'heat', 'wild', 'stars', 'forest', 'thunder', 'kings', 'reds', 'blues', 'jazz', 'nets', 'flames', 'rays', 'twins', 'hull', 'villa', 'spurs', 'lightning', 'avalanche', 'indiana', 'utah', 'texas', 'florida', 'washington'}   # also plain words: in a question they count only beside a word of sport


def _forms(more=()):
    """One search for all names, the longest first."""
    return re.compile(r'(?<![\w/])(?:%s)(?![\w/]|\.\w)' % '|'.join(re.escape(f).replace(r'\ ', r'[\s-]+') for f in sorted({*FORMS, *more}, key=len, reverse=True)))
_KNOWN = _forms()


# ---- days and times on a page
MONTHS = {m: n for n, ms in enumerate('jan january januar janner|feb february februar|mar march marz|apr april|may mai|jun june juni|jul july juli|aug august|sep sept september|oct october okt oktober|nov november|dec december dez dezember'.split('|'), 1) for m in ms.split()}
DAYS = {d: n for n, ds in enumerate('mon monday montag|tue tues tuesday dienstag|wed weds wednesday mittwoch|thu thur thurs thursday donnerstag|fri friday freitag|sat saturday samstag|sun sunday sonntag'.split('|')) for d in ds.split()}
_M, _D = '|'.join(sorted(MONTHS, key=len, reverse=True)), '|'.join(sorted(DAYS, key=len, reverse=True))
_ZONE = {'et': 'America/New_York', 'ct': 'America/Chicago', 'mt': 'America/Denver', 'pt': 'America/Los_Angeles', 'gmt': 0, 'utc': 0, 'bst': 1, 'cet': 1, 'cest': 2, 'mez': 1, 'mesz': 2, 'est': -5, 'edt': -4, 'cst': -6, 'cdt': -5, 'mst': -7, 'mdt': -6, 'pst': -8, 'pdt': -7}
_Z = '|'.join(sorted(_ZONE, key=len, reverse=True))
DATE = re.compile(r'(?<![\w.-])(?:(?:(?P<w1>%s)\.?,?\s+)?(?:(?P<m1>%s)\.?\s+(?P<d1>\d{1,2})(?:st|nd|rd|th)?(?!\d|:)(?:,?\s+(?P<y1>20\d\d))?|(?P<d2>\d{1,2})(?:st|nd|rd|th|\.)?\s+(?:of\s+)?(?P<m2>%s)\b\.?(?:,?\s+(?P<y2>20\d\d))?)|(?P<y3>20\d\d)-(?P<m3>\d\d)-(?P<d3>\d\d)|(?P<d4>\d{1,2})\.(?P<m4>\d{1,2})\.(?P<y4>\d{4}|\d\d)?)(?:(?!\w)|(?=\d{1,2}:\d\d))' % (_D, _M, _M))
TIME = re.compile(r'(?<![\w.:+-])(?P<h>\d{1,2})(?:[:.](?P<m>[0-5]\d))?\s*(?P<p>a\.?m\b\.?|p\.?m\b\.?|uhr\b)(?:\s*\(?(?P<z>%s)\b\)?)?|(?<![\w.:+-])(?P<h2>[01]?\d|2[0-3]):(?P<m2>[0-5]\d)(?![\d:])(?:\s*(?P<u>uhr)\b)?(?:\s*\(?(?P<z2>%s)\b\)?)?' % (_Z, _Z))
NEAR = {'today': 0, 'tonight': 0, 'heute': 0, 'yesterday': -1, 'gestern': -1, 'last night': -1, 'tomorrow': 1, 'morgen': 1}


def _date(m, near):
    """The day that a match of DATE means, or None. Without a year: the one nearest to `near`."""
    g = m.groupdict(); mon = g['m1'] or g['m2']; day = int(g['d1'] or g['d2'] or g['d3'] or g['d4']); month = MONTHS[mon] if mon else int(g['m3'] or g['m4']); year = g['y1'] or g['y2'] or g['y3'] or g['y4']
    try:
        if year: return datetime.date(int(year) + 2000 * (len(year) == 2), month, day)
        return min((datetime.date(near.year + n, month, day) for n in (-1, 0, 1) if not (month, day) == (2, 29)), key=lambda d: abs((d - near).days), default=None)
    except ValueError: return None


def _clock(m):
    """(minutes since midnight, the zone or '') of a match of TIME."""
    h, mi, p = int(m['h'] or m['h2']), int(m['m'] or m['m2'] or 0), (m['p'] or '').replace('.', '')
    if p in ('am', 'pm'):
        if not 1 <= h <= 12: return None
        h = h % 12 + 12 * (p == 'pm')
    return (h * 60 + mi, m['z'] or m['z2'] or '') if h < 24 else None


def zoned(day, minutes, zone, now):
    """This moment on the clock of `now`, or None if the page does not say the zone or this computer does not know it."""
    z = _ZONE.get(zone, zone or None)
    if z is None or now.tzinfo is None: return None
    if isinstance(z, int): tz = datetime.timezone(datetime.timedelta(hours=z))
    else:
        try:
            import zoneinfo
            tz = zoneinfo.ZoneInfo(z)
        except Exception: return None   # a system without the list of zones: nothing is guessed
    return _local(datetime.datetime.combine(day, datetime.time(minutes // 60, minutes % 60), tz), now)


def _aware(now): return now if now.tzinfo else now.astimezone()


def _local(moment, now):
    """A moment on the clock of `now`. That often carries only the hours that hold today; where they are those of this computer, its own rules say what holds on the other day, after the clocks have changed."""
    return moment.astimezone() if isinstance(now.tzinfo, datetime.timezone) and now.astimezone().utcoffset() == now.utcoffset() else moment.astimezone(now.tzinfo)


# ---- the state of a game
_ORD = {'1st': 1, 'first': 1, '2nd': 2, 'second': 2, '3rd': 3, 'third': 3, '4th': 4, 'fourth': 4}
_PART = r'(?:quarter|qtr\.?|period|half|per\.?)'
_PER = r'(?:[1-4]\. (?:viertel|halbzeit|drittel)|q[1-4]|p[1-3]|(?:1st|2nd|3rd|4th|first|second|third|fourth)(?:\s+%s)?|(?:[1-9](?:st|nd|rd|th)?\s*)?(?:ot|overtime)|extra time)' % _PART
_CLK = r'(?:[0-2]?\d:[0-5]\d(?:\.\d)?|[0-5]?\d\.\d)'
STATES = [(k, re.compile(p)) for k, p in (
    ('off', r'postponed|ppd\.?|cancell?ed|suspended|abandoned|(?:rain |weather )?delay(?:ed)?|abgesagt|abgebrochen|unterbrochen|verlegt|verschoben'),
    ('final', r'(?:final(?:\s+score)?|f)(?:\s*[/(-]\s*(?P<o>\d*\s*ot|so|shootout|1\d|2\d)\)?)|final score|final|full[ -]?time(?: \(aet\))?|ft|(?:aet|after extra time|n\. ?v\.|nach verlangerung)|das spiel ist beendet!?|(?:(?:spiel|match|game) )?(?:beendet|ended|finished)|abpfiff|schlusspfiff|spielende|endstand|game over|ende(?=\W*$)'),
    ('half', r'half[ -]?time|halbzeit(?:pause)?|ht|half'),
    ('live', r'(?:(?:end|ende)(?: of)?(?: the)? (?P<e>%s))|(?P<i>(?:top|bottom|bot|mid|middle|end)\.?(?: of)?(?: the)? \d{1,2}(?:st|nd|rd|th))|(?P<c1>%s)(?:\s+(?:left|remaining))?(?:\s+in)?(?:\s+the)?[\s,·|-]*(?P<p1>%s)|(?P<p2>%s)[\s,:·|-]*(?P<c2>%s)(?:\s+(?:left|remaining))?|(?P<min>\d{1,3}(?:\s?\+\s?\d{1,2})?)(?:\s?[\'′](?:\s?\+\s?\d{1,2})?|\. ?(?:spiel)?min(?:ute|\.)?(?!\w))|(?P<p3>%s)(?:\s+intermission)?|live|in progress|in play' % (_PER, _CLK, _PER, _PER, _CLK, _PER)))]
PENS = re.compile(r'\(?(?P<a>\d{1,2})\s*[-–:]\s*(?P<b>\d{1,2})\s*(?:on\s+)?(?:pens?\.?|penalties|i\. ?e\.?|n\. ?e\.?)\)?|(?:pens?\.?|penalties|i\. ?e\.|n\. ?e\.|(?:im )?elfmeterschie(?:s|ss)en:?)\s*\(?(?P<c>\d{1,2})\s*[-–:]\s*(?P<d>\d{1,2})\)?')
RECORD = re.compile(r'\([^()]{0,40}\)|(?<!\d)\d{1,3}[-–]\d{1,3}[-–]\d{1,3}(?!\d)|\b\d{1,3} (?:wins?|loss(?:es)?|ties?|draws?)\b,?')
PAIR = re.compile(r'(?<![\w.,:$€£+-])(?P<a>\d{1,3})(?:\s?[-–—]\s?| (?P<colon>:) |(?<=[7-9]\d):(?=\d\d)|(?<=1\d\d):(?=\d\d)|:(?=\d(?!\d)))(?P<b>\d{1,3})(?![\w%]|[.,:-]\d)')   # “3:1” and “92:88” are no time of day
NUMBER = re.compile(r'(?<![\w.,:$€£#+/-])\d{1,3}(?![\w%/\'′]|[.:]|,\d)')
BESIDE = re.compile(r'(?<!\w)(?:vs?\.?|@|at|gegen)(?!\w)|(?<=\s)[:–-](?=\s)')
FILL = re.compile(r'(?:1\.|fc|f\.c\.|afc|cf|sc|sv|vfb|tsg|fsv|the|team|and|left|on|no\.|w|l)(?!\w)')
_LETTER, _BEFORE = re.compile(r'[wlsn](?![\w.&\'’-])'), re.compile(r'[\s,:]{1,4}\d{1,3}\s?[-–:]\s?\d'); _LETTERS = dict(w='w', win='w', won='w', s='w', sieg='w', l='l', loss='l', lost='l', n='l', niederlage='l')
_word = re.compile(r"[^\W\d_][\w'.&]*")
NOISE = {'watch', 'preview', 'tickets', 'highlights', 'recap', 'news', 'box', 'score', 'scores', 'summary', 'standings', 'schedule', 'results', 'home', 'away', 'login', 'log', 'sign', 'menu', 'search', 'more', 'leaders', 'stats', 'video', 'videos', 'subscribe', 'today', 'games', 'game', 'details', 'live', 'odds', 'ergebnis', 'minute', 'kommentar', 'tabelle', 'play', 'gamecast', 'spielbericht', 'aufstellung'}


def _part(p):
    """A part of a game: (its number, in words)."""
    p = p.strip()
    if m := re.match(r'([1-4])\. (viertel|halbzeit|drittel)', p): return int(m[1]), '%s %s' % (('1st', '2nd', '3rd', '4th')[int(m[1]) - 1], dict(viertel='quarter', halbzeit='half', drittel='period')[m[2]])
    n = _ORD.get(p.split()[0]) or (int(p[1]) if re.fullmatch('[qp][1-4]', p) else 0)
    if re.search(r'\bot\b|overtime|extra|\d*ot$', p): k = int(m[0]) if (m := re.match(r'[1-9]', p)) else 1; return 10 + k, 'overtime' if k == 1 else 'overtime %d' % k
    kind = 'half' if 'half' in p else 'period' if 'per' in p or p[0] == 'p' else 'quarter' if 'q' in p else ''
    return n, '%s %s' % (('1st', '2nd', '3rd', '4th')[n - 1], kind or 'period')


def _state(kind, m):
    """What one mark of the state says: dict(kind, order, period, clock, note)."""
    g, out = m.groupdict(), dict(kind=kind, order=None, period='', clock='', note='', words=m[0])
    if kind == 'final':
        o = (g.get('o') or '').strip()
        if 'ot' in o or re.search('aet|extra|v[.e]', m[0]): out['note'] = 'after overtime' if 'ot' in o else 'after extra time'
        elif o: out['note'] = 'after a shootout' if o.startswith('s') else 'after %s innings' % o
    if kind == 'live':
        if g['e']: n, w = _part(g['e']); out.update(order=(n, 0.0), period=w, clock='over')
        elif g['i']:
            side, n = g['i'].split()[0].rstrip('.'), int(re.search(r'\d+', g['i'])[0]); s = {'top': 0, 'mid': 1, 'middle': 1, 'bot': 2, 'bottom': 2, 'end': 3}[side]
            out.update(order=(n, float(s)), period=g['i'], clock='-')
        elif g['min']: n = [int(x) for x in re.findall(r'\d+', m[0])]; out.update(order=(0, float(n[0]) + (n[1] / 100 if len(n) > 1 else 0)), period='minute %s' % '+'.join(map(str, n)), clock='-')
        elif p := g['p1'] or g['p2'] or g['p3']:
            n, w = _part(p); out['period'] = w; out['order'] = (n, None)
            if c := g['c1'] or g['c2']: out.update(clock=c, order=(n, -_seconds(c)))
    return out


def _seconds(c): a, _, b = c.partition(':'); return float(a) if not b else int(a) * 60 + float(b)


class _Tok:
    """One thing on a page: kind T a team, N a number, P two numbers with a dash, C two with a colon, S a state, D a day, H a time of day, B a border between two things, x anything else."""
    def __init__(self, kind, line, value=None, head=False, whole=False, words='', sure=True): self.kind, self.line, self.value, self.head, self.whole, self.words, self.sure = kind, line, value, head, whole, words, sure
    def __repr__(self): return '%s%r' % (self.kind, self.value)


def _prepare(line):
    """(the line without its marks, whether it is a heading, whether something new begins with it)"""
    t = re.sub(r'\[picture:[^\]]*\]', ' ', str(line)).strip()
    new = t == '-' or t.startswith('- '); t = t[1:].strip() if new else t
    head = t.startswith('# ') or t == '#'
    return ' '.join(t.lstrip('#').split()), head, new


ROW = re.compile(r"(?P<a>[^\W\d_][^:@\d]{1,40}?)(?:\s+(?P<x>\d{1,3})\s?[-–:]\s?(?P<y>\d{1,3})\s+| (?P<v>vs?\.?|@|at|:|gegen|[-–]) )(?P<b>[^\W\d_][^:@\d]{1,40})$")
_MID = {'de', 'la', 'el', 'of', 'the', 'and', '&', 'den', 'der', 'van', 'von', 'do', 'da', 'del', 'di', 'al', 'st.'}


def _name(t):
    """Whether a line can be the name of a team or a player."""
    return bool(re.fullmatch(r"(?:\d\. )?[^\W\d_][\w.'’&-]*(?: [\w.'’&-]+){0,4}", t)) and all(w[0].isupper() or w in _MID or re.fullmatch(r'\d\.|\d\d', w) for w in t.split())


def _row(m, n, rx, names):
    """A whole game in one line with a team that nobody here knows: its tokens. A border if it is a game of two others, None if it is something else or both are known."""
    sides, known = (m['a'].strip(), m['b'].strip()), []
    for t in sides:
        f = fold(t); k = rx.search(f); known.append(k if k and not re.sub(r'(?:%s|\W)+' % FILL.pattern, '', f[:k.start()] + ' ' + f[k.end():]).strip() else None)
        if not known[-1] and (not _name(t) or {*re.findall(r'\w+', f)} & NOISE): return None
    if all(known): return None
    if any(rx.search(fold(t)) and not k for t, k in zip(sides, known)): return [_Tok('F', n, 'row')] if m['x'] or m['v'] not in ('at', '-', '–') else None   # “Houston Cougars” are not the ones of Houston in this list
    if not any(known): return [_Tok('F', n, 'row')] if m['x'] or m['v'] not in ('at', '-', '–') else None
    if m['v'] in ('at', '-', '–') or not all(_open(names(k[0])) for k in known if k): return None
    side = [_Tok('T', n, names(k[0]) if k else frozenset([t]), words=t, sure=not k or fold(k[0]) not in TOWNS) for t, k in zip(sides, known)]
    if m['v']: side[0].beside = m['v']; return side
    return [side[0], _Tok('P', n, (int(m['x']), int(m['y']))), side[1]]


def _open(ids): return all(i not in TEAM or TEAM[i][1] in CLUBS for i in ids)   # a team that also plays against teams that are not in this list: clubs of football play in cups


def _short(caps, name):
    """Whether some capitals can stand for a team: they begin like its name and follow its letters."""
    it, f = iter(fold(name)), fold(caps); return f[0] == fold(name)[0] and all(c in it for c in f)


def _lex(line, n, rx, names, near, label_half):
    text, head, new = _prepare(line); f, out = fold(text), []
    if new: out.append(_Tok('B', n))
    if not f: return out
    if len(f) > 600: return out + [_Tok('x', n)]   # no line of a list of games
    if (m := ROW.match(text)) and not head and (row := _row(m, n, rx, names)): return out + row
    at, toks, loose, between, letter = 0, [], 0, False, ''
    dates = [(m.span(), 'D', d) for m in DATE.finditer(f) if (d := _date(m, near))]
    dates += [(m.span(), 'D', near + datetime.timedelta(NEAR[m[0]])) for m in re.finditer(r'\b(?:%s)\b' % '|'.join(NEAR), f)]
    dates += [(m.span(1), 'D', DAYS[m[1]]) for m in re.finditer(r'(?<!\w)(%s)\b\.?(?=\s*(?:$|,|\d{1,2}[: ]))' % _D, f) if (m.start() == 0 and (m.end() == len(f) or not DATE.match(f, m.start()))) and not DATE.match(f, m.end() + re.match(r'[.,\s]*', f[m.end():]).end())]
    dates = {a: (b, k, v) for (a, b), k, v in sorted(dates, key=lambda x: x[0][0] - x[0][1], reverse=True)}
    while at < len(f):
        c = f[at]
        if not (c.isalnum() or c in '([@:–-'): at += 1; continue
        if at in dates: b, k, v = dates[at]; toks.append(_Tok(k, n, v, head)); at = b; continue
        if m := PENS.match(f, at): toks.append(_Tok('S', n, dict(kind='final', order=None, period='', clock='', note='%s to %s on penalties' % ((m['a'], m['b']) if m['a'] else (m['c'], m['d'])), words=m[0], extra=True), head)); at = m.end(); continue
        if m := RECORD.match(f, at): loose += 9 * bool(re.fullmatch(r'\((?:w|women|ladies|frauen|u-?\d\d|res\w*|ii|b)\)', m[0]))
        if m:
            if 'win' in m[0] and toks and toks[-1].kind == 'P': toks.pop()   # “10-5 10 wins, 5 losses”
            at = m.end(); continue
        if m := rx.match(f, at):
            t = _Tok('T', n, names(m[0]), head, words=text[at:m.end()], sure=re.sub(r'[\s-]+', ' ', m[0]) not in TOWNS); short = re.search(r'(?<![\w.])([A-Z]{2,4}) $', text[:at])
            if short and not FILL.fullmatch(fold(short[1])) and not any(_short(short[1], TEAM[i][0]) for i in t.value if i in TEAM): loose += 9   # “LSU Tigers” are not those of Detroit
            if toks and toks[-1].kind == 'T' and not toks[-1].sure and not text[:at][-1:].strip() and text[:at].rstrip().endswith(toks[-1].words) and not toks[-1].value & t.value: loose += 9   # nor are “Memphis Tigers”
            if not t.sure and re.match(r', ?[A-Z]', text[m.end():]): loose += 5   # “New York, NY” is where it is played
            toks.append(t); at = m.end(); continue
        for kind, p in STATES:
            if (m := p.match(f, at)) and not (m.end() < len(f) and (f[m.end()].isalnum() or f[m.end()] == '-' and f[m.end():m.end() + 2].strip('-').isalpha())) and not (kind == 'half' and label_half): break
        else: m = None
        if m and TIME.match(f, at) and TIME.match(f, at).end() >= m.end(): m = None   # 7:30 pm
        if m: toks.append(_Tok('S', n, _state(kind, m), head)); at = m.end(); continue
        if (m := TIME.match(f, at)) and (v := _clock(m)): toks.append(_Tok('H', n, (*v, m[0].strip(), bool(m['p'] or m['u'] or m['z2'])), head)); at = m.end(); continue
        if m := PAIR.match(f, at): 
            toks.append(_Tok('C' if m['colon'] else 'P', n, (int(m['a']), int(m['b'])), head)); at = m.end()
            if letter: toks[-1].letter, letter = letter, ''
            continue
        if m := NUMBER.match(f, at): toks.append(_Tok('N', n, int(m[0]), head)); at = m.end(); continue
        if m := BESIDE.match(f, at): toks.append(_Tok('V', n, m[0].strip())); at = m.end(); continue
        if m := _LETTER.match(f, at):   # “L 110-104”: who won is said by the letter, not by the order of the numbers
            ahead = _BEFORE.match(f, m.end())
            if ahead and (m[0] in 'wl' or text[at].isupper()): letter = m[0]
            elif toks and toks[-1].kind == 'P' and not hasattr(toks[-1], 'letter') and not f[:at].rstrip()[-1:].isalpha(): toks[-1].letter = m[0]
            if ahead or m[0] in 'wl': at = m.end(); continue
        if m := FILL.match(f, at): at = m.end(); continue
        if m := _word.match(f, at):
            w = text[at:m.end()]; at = m.end()
            if re.fullmatch(r'[A-Z]{1,4}', w): continue   # a short name beside the long one, a channel
            loose += 1; between = between or any(t.kind == 'T' for t in toks) and rx.search(f, at) is not None
            continue
        loose += c.isalnum(); at = max(at + 1, (m.end() if (m := re.compile(r'[\w.,:%/+-]+').match(f, at)) else at + 1))   # a sum, a rate, a number of something else
    teams = [t for t in toks if t.kind == 'T']
    if loose >= 9 and not head: return out + [_Tok('F', n)]   # the name of another team
    if loose:   # words of its own: a sentence or a button. Its numbers count nothing, and names only if they stand side by side
        if loose > 4 or between or len(teams) == 1 and not head: teams = []
        toks = [t for t in toks if t in teams or t.kind == 'V' and len(teams) > 1 or t.kind == 'D' and head or t.kind in 'DH' and toks[0].kind in 'DH' and loose < 4]
        if not teams and _name(text) and not {*re.findall(r'\w+', f)} & NOISE: toks.append(_Tok('u', n, frozenset([text]), head, words=text))
    if len(toks) == 1: toks[0].whole = True
    out += toks if toks else [_Tok('x', n)]
    if head and not any(t.kind == 'B' for t in out): out.insert(0, _Tok('B', n, head=True))
    return out


_OFF = {'postponed': r'postponed|ppd|rescheduled|put off|verschoben|verlegt|neu angesetzt', 'called off': r'called off|cancell?ed|scrapped|abgesagt|fallt\b.{0,30}\baus|fiel\b.{0,30}\baus|ausgefallen|ausfallen', 'abandoned': r'abandoned|abgebrochen', 'suspended': r'suspended|unterbrochen'}
_CALLED = [(k, re.compile(r'\b(?:%s)(?!\w)' % p)) for k, p in _OFF.items()]
_MAYBE = re.compile(r"\b(?:not|never|nicht|kein\w*|if|falls|wenn|could|may|might|would|konnte|unless|whether|ob|were|originally|ursprunglich|previously|fears?|risk|nearly|almost|fast|first|zunachst|(?:postponed|rescheduled|moved|verlegt|verschoben) (?:\w+ ){0,2}(?:from|vom|von)|make-?up|make up of|nachholspiel|resumed?|fortgesetzt|(?:after|before|during|nach|vor|wahrend) (?:the|this|tonight's|today's|dem|des) (?:\w+ )?(?:game|match|spiels?))\b|n't\b|\?")
_SHOOT = re.compile(r'\b(?:penalt(?:y|ies)|pens|shoot-?out)\b|\b(?:elfmeter|penalty|neunmeter)schies+en\b')
_WINS = re.compile(r'\b(?:(?P<l>lost|loses?|losing|(?:were|was|are) (?:beaten|knocked out|eliminated)|go(?:es)? out|went out|verlier\w*|verlor\w*|unterl\w+|scheide\w* .{0,30}\baus|schied\w* .{0,30}\baus)|won|wins?|beat|beats|advanc\w+|progress\w*|prevail\w*|(?:go|goes|went|are|is) through|through (?:to|on|after)|gewinnt|gewann\w*|gewonnen|siegt\w*|schlag\w*|schlug\w*)\b')
_THIS = re.compile(r"\b(?:(?:this|the|tonight's|today's|that|das|dieses|die|diese|der|heutige\w*) (?:\w+ ){0,2}?(?:game|match|matchup|contest|fixture|spiel|partie|begegnung)|^(?:game|match|spiel|partie)|kick-?off|tip-?off|anpfiff|spiel (?:wurde|wird|ist)|(?:game|match) (?:has been|was|is))\b")


def _shootout(line, rx, ids):
    """What a sentence says about a game that was decided by penalties: (the team that it is about, whether that one won, (its goals, the others') or None), or None. “Chelsea won 4-3 on penalties”."""
    f = fold(_prepare(line)[0])
    if len(f.split()) > 30 or not _SHOOT.search(f) or re.search(r'\b(?:not|never|nie|nicht|could|would|might|if|falls|wenn|last|previous\w*|earlier|ever|always|record|season|saison|(?:19|20)\d\d|years?|will|goals?)\b|\?', f) or not (w := _WINS.search(f)): return None
    before = [m for m in rx.finditer(f, 0, w.start()) if m[0] not in WORDS or m.start() < 3]
    if not before: return None
    pens = [(int(a), int(b)) for a, b in re.findall(r'(?<![\d:.-])(\d{1,2})(?:\s?[-–:]\s?| to | zu )(\d{1,2})(?![\d:-])', f) if a != b]
    return ids(before[-1][0]), not w['l'], tuple(sorted(pens[-1], reverse=not w['l'])) if pens else None


def _called(line, near, rx):
    """What a sentence says about a game that is not played as planned: (dict of a state as _state() gives it, the teams it names), or None. “This game has been postponed because of snow”, “Postponed to January 4”, “Das Spiel fällt aus”. Not one that could be, was not, or was moved here from another day."""
    t = _prepare(line)[0]; f = fold(t)
    if not 1 < len(f.split()) < 41 or _MAYBE.search(f) or any(p.fullmatch(f) for _, p in STATES): return None
    if not (hit := next(((k, m) for k, p in _CALLED if (m := p.search(f))), None)): return None
    k, m = hit; teams = [x[0] for x in rx.finditer(f) if x[0] not in WORDS]; ends = [x.end() for x in _THIS.finditer(f, 0, m.start())]
    if not (m.start() < 3 and re.match(r'\W*$| (?:due|because|until|wegen|bis)\b| (?:to|on|auf|for)\b(?=.{0,20}\d)|\s*[-–:(,]', f[m.end():]) or ends and len(re.sub(r'\w', '', f[ends[-1]:m.start()])) < 9 and not re.search('[.!;]', f[ends[-1]:m.start()]) or k != 'suspended' and len(teams) > 1): return None   # a player can be suspended too
    to = next((d for x in DATE.finditer(f, m.end()) if re.search(r'\b(?:to|until|for|on|auf(?: den)?|am|bis)(?: \w+\.?,?)?\s*$', f[:x.start()]) and (d := _date(x, near)) and d >= near), None)
    return dict(kind='off', order=None, period='', clock='', note='', words=k, to=to.isoformat() if to else ''), teams


_JOIN = r'\W*(?:%s)?\W*(?:(?:vs?|at|gegen|visit|host)\b\.?|[@:–-]|\d{1,3}\s?[-:–]\s?\d{1,3}(?:\s*\([^()]*\))?)\W*(?:(?:the|1\. ?fc|fc|sc|sv|vfb|vfl|tsg|afc|rb)\b\W*)*'
_JOIN = re.compile(_JOIN % r'(?:fc|afc|cf|sc)\b')
_EARLIER = re.compile(r"\b(?:last|previous|earlier|prior|past|recent|letzte[nrs]?|vorherige[nrs]?|bisherige) (?:\w+ )?(?:meetings?|matchups?|games?|match(?:es)?|encounters?|results?|duelle?|begegnung(?:en)?|spiele?|time)\b|\bhead[- ]to[- ]head\b|\bh2h\b|\bseason series\b|\blast (?:five|ten|5|10)\b|\bdirekter vergleich\b")


def _titled(title, url, rx, ids, now):
    """The one game that a title or an address names, as (its two teams, its day or None, whether it is the page of its figures). “Warriors vs. Pelicans - Final Score - December 07, 2026”. The day of a report is no day of a game, so an address counts only where the day follows the names, and no title that looks ahead."""
    def two(f):
        hits = list(rx.finditer(f))
        for a, b in zip(hits, hits[1:]):
            if _JOIN.fullmatch(f, a.end(), b.start()) and (pair := _same(ids(a[0]), ids(b[0]))) and pair[0] != pair[1]: return pair, b.end()
    f = fold(title); slug = [re.sub(r'[-_]+', ' ', x) for x in re.split(r'[/?#]', fold(urllib.parse.unquote(str(url))))[3:]]; got, days, box = None, [], False; late = r'\b(?:recap|report|highlights|news|takeaways|video|updates?|live|blog|spielbericht|zusammenfassung)\b'   # what is written about a game later has a day of its own
    if re.search(r"\b(?:preview|predict\w*|odds|tickets?|how to watch|where to watch|what to (?:know|expect)|live updates|vorschau|prognose)\b", f): return None
    if v := two(f):
        got = v[0]; days += [d for m in DATE.finditer(f) if (d := _date(m, now.date())) and not re.search(late, f)]; box = bool(re.search(r'\bbox ?score\b|\bfinal score\b', f))
    for s in slug:
        if (v := two(s)) and (not got or _twins(got, v[0])):
            got = got or v[0]
            if not re.search(late, s) and (d := _url_day(s[v[1]:].strip().replace(' ', '-'))): days.append(d)
    return (got, days[0] if len(set(days)) == 1 else None, box) if got else None


def _twins(a, b): return any(a[0] & b[i] and a[1] & b[1 - i] for i in (0, 1))


def _board(url):
    """The day of a page that lists the games of one day, from its address: /scoreboard/_/date/20261230, /scores/2026-12-30. None for a report."""
    p = fold(urllib.parse.unquote(str(url))).split('://')[-1].partition('/')[2]
    return _url_day(p) if re.search(r'(?:^|[/_-])(?:scoreboards?|scores?|fixtures|results|games|ergebnisse|spieltag)(?:[/_=?-]|$)', p) and not re.search(r'[a-z]+(?:-[a-z]+){4}', p) else None


# ---- what is asked for
_WHO = r"(?:the |die |der |den )?[\w .,&'’-]{2,60}?"
ASKED = re.compile(r"\b(?:who(?:['’]?s| is| are)? (?:winning|won|leading|ahead|playing)|did %s (?:win|lose|beat|play)|(?:is|are) %s (?:winning|losing|leading|ahead|playing)|(?:has|have|had) %s (?:won|lost|played|beaten)|(?:final |live )?scores?\b|how (?:did|are|is|have|has) %s (?:do(?:ne|ing)?|get(?:ting)? on|play(?:ed|ing)?)|half[ -]?time|kick[ -]?off|tip[ -]?off|(?:when|what time) (?:do|does|is) %s (?:play|game)"
                   r"|wer (?:gewinnt|führt|hat (?:%s )?gewonnen)|wie steht es|wie (?:hat|haben|ist) %s (?:gespielt|ausgegangen)|(?:hat|haben) %s (?:gewonnen|verloren|gespielt)|(?:führt|führen|gewinnt|gewinnen|spielt|spielen|verliert|verlieren) %s(?=\W|$)|spielstand"
                   r"|(?:is|are) %s (?:behind|tied|drawing|(?:still )?level)|(?:do|does|will) %s play(?: \w+)? (?:today|tonight|tomorrow|again|next|this|on)|how did %s (?:end|finish|turn out)|(?:final |full[ -]time )?results?"
                   r"|(?:liegt|liegen) %s (?:vorne?|hinten|zurück|in führung)|wer (?:liegt|ist) (?:gerade |jetzt )?(?:vorne?|in führung)|wie steht['’]?s|wie ging(?:en)? %s aus|(?:end)?ergebnis(?:se)?|endstand|(?:der|aktueller?|zwischen)?stand (?:bei[m]?|von|zwischen)|anpfiff|spielbeginn|steht es (?:\w+ )?unentschieden)\b" % ((_WHO,) * 14), re.I)
# another team of the same name, or no real game: (what it is, the words for it)
ASIDES = [(k, re.compile(r"\b(%s)(?:['’]?s)?\b" % p, re.I)) for k, p in (
    ('predicted', r"predict(?:ion|ed|s|ing)?s?|classic (?:game|match|replay)|throwback|re-?broadcast|from the archives?|(?:score )?predictor|projected|projections?|simulat(?:ion|ed)|forecast(?:ed)?(?! ?:? ?-?\d)|prognosen?|vorhersagen?|unser(?:e)? tipps?|hypothetical|expected (?:final )?score|what[- ]if|(?<!draft )(?<!round )(?<!\d )(?<!overall )pick(?:s\b|(?!s))(?!(?:[- ](?:up|six|6|and[- ]roll|of|in|for)\b))"),
    ('esports', r"e-?sports|e-?football|(?:nba )?2k(?:\d\d)?(?: league)?|madden(?: nfl)?|ea sports fc|virtual (?:bundesliga|league|football)"),
    ('women', r"women|womens|ladies|frauen|damen|girls|wnba|wsl|nwsl|uwcl|femenin[oa]|f[ée]minin(?:e|es)?|femminile"), ('under', r"u-?\d\d|under[- ]\d\d"),
    ('youth', r"youth|juniors?|academy|academies|primavera|junior(?:en|innen)|nachwuchs"), ('reserves', r"reserves|premier league 2|pl2|g[ -]league|summer league|development (?:league|squad)|amateure"), ('college', r"college|ncaa"), ('legends', r"legends|veterans"))]
SPORT = re.compile(r"\b(?:game|match|score|playing|play|beat|season|league|vs\.?|spiel|spielstand|endstand|anpfiff|tor(?:e)?|goals?|quarter|inning|nba|nfl|mlb|nhl|bundesliga|premier league)\b", re.I)
OTHERS = re.compile(r"\b(?:elections?|vote|votes|oscars?|credit|exam|test|sat|wahl\w*|song contest|argument|war|lottery|chess|music|movie|film|risk|apgar|merger|takeover|lawsuit|trial|poll|survey|study|umfrage|studie|search results?|suchergebnis\w*|lab results?|earnings|quartals?\w*)\b", re.I)
OWN = re.compile(r"\bhow many (?!games\b)\w+|\bwho scored\b|\btop[- ]scorers?\b|\bscorers?\b|\bmvp\b|\b(?:assists|rebounds|touchdowns|stats|statistics|line-?ups?|injur(?:y|ies))\b|\bwie viele\b|\btorschützen?\b", re.I)   # about a player or a count: the score is no answer to that


GUESS = re.compile(r"""\b(?:(?P<a>(?:our|my) (?:score |final |expert |best )?(?:picks?|prediction)|the (?:score |final |expert )?(?:prediction|picks?(?= ?:))|(?:our|the|my) (?:computer |betting )?(?:model|computer|simulations?|algorithm)(?= (?:has|have|ran|runs|projects|simulated|gives|likes|says|sees|expects|leans|shows|picks|is high))|(?:we|i) (?:have|see|like|expect|are taking|'m taking|'re taking|take|are backing|are going with|'re going with) (?:the )?[\w .'-]{2,40}?(?: (?:winning|to win|beating|to beat|to cover|covering|on top|by \d+)\b)|(?:we|i|which|that|it) (?:ran|run|simulated|simulates|played out) (?:each|the|this|every|these|all) (?:game|match|matchup|contest|games|season)|\d[\d,.]* (?:simulations|simulated|times on (?:our|a|the) computer|runs of)|should (?:win|end|finish) (?:\w+ ){0,4}\d|win probability(?=.{0,20}model)|if we had to (?:guess|pick)|how we see it"""
                   r"""|(?:wir|ich) (?:tippen|tippe|erwarten|erwarte|rechnen mit|sehen)\b|(?:mein|unser|der) (?:ergebnis-?)?tipp\b|(?:ergebnis-?)?tipp(?= ?:)|so konnte es ausgehen|tausendmal|\d[\d.,]* mal (?:durchgespielt|simuliert|berechnet)))""")   # sentences that make a guess of a score, and not one that was played


@functools.lru_cache(4096)
def guess(text):
    """The words of a line that make a guess, as they stand there, or ''."""
    t = ' '.join(str(text).split()); return t[m.start('a'):m.end('a')] if len(t) < 600 and (m := GUESS.search(fold(t))) else ''


@functools.lru_cache(4096)
def aside_of(text):
    """(the word, what it is) if a text says that this is another team of the same name, or no real game. ('', '') otherwise."""
    if len(t := str(text)) > 400: return '', ''
    for kind, p in ASIDES:
        if m := p.search(t): return m[1].casefold(), (kind + re.sub(r'\D', '', m[1]) if kind == 'under' else kind)
    return (w, 'predicted') if (w := guess(t)) else ('', '')


def _alike(a, b): return a == b or {a[:5], b[:5]} == {'youth', 'under'}   # “the youth team” and U18


@functools.lru_cache(4096)
def league_of(text):
    """The league that a text names, or ''."""
    found = [k for k, more in dict(nba='basketball', nfl='nfl', mlb='baseball', nhl='hockey').items() if re.search(r'(?<!\w)(?:%s|%s)(?!\w)' % (k, more), fold(text))] + [k for k in ('bundesliga', 'premier league') if re.search(r'(?<![\w.] )(?<!\w)%s(?!\w)' % k, fold(text))]
    return found[0] if len(found) == 1 else ''


def about(text):
    """Whether a message asks for the score or the time of a game. Not for an election, an exam or a film, and not for what one player did in it."""
    t = str(text)[:600]
    if OTHERS.search(t) or OWN.search(t) or not (ASKED.search(t) or SPORT.search(t)): return False
    teams = [m[0] for m in _KNOWN.finditer(fold(t))]
    return bool(ASKED.search(t)) and bool(any(w not in WORDS and w not in TOWNS for w in teams) or league_of(t) or SPORT.search(t)) or bool([w for w in teams if w not in TOWNS]) and bool(re.search(r'\b(?:game|match|score|spiel)\b', t, re.I))


# ---- the names in a question. What stands beside a team that is known here can make another team of it, or be the other side of the game
_STOP = {*"""who what when where how why which whose whats whos hows did does do done is are was were be been has have had will would can could should the a an of in on at to for from with and or but by about against versus vs v not no any some if than as so there then it its he she they them him us we you i me my our your his her their
this that these those tonight today yesterday tomorrow tonights todays yesterdays night morning evening afternoon day days week weeks weekend month year years season ago now still already yet far right again ever just only also please tell show give get got getting going go check find google search look need want know update news latest current live big great good well bad badly huge real-time actual exact overall full whole entire
beat beats beaten defeat defeats defeated play plays played playing win wins won winning lose loses lost losing lead leads leading ahead behind up down over out end ended finished finish done begin began begun start starts started happen happened score scores scored scoring final finals result results game games match matches team teams club side sides series round matchday quarter half time clock kickoff kick tip off point points goal goals home road away last next first second third previous upcoming past
everyone everybody anyone anybody expectations spread odds record title trophy cup hi hey hello yo ok okay thanks thank hope think say said says between denbox denbo either both each one two three four five six seven
wer wie wann was wo warum welche welcher hat haben hatte ist sind war waren wird der die das den dem des ein eine einen gegen im am an auf aus von vom zu zum zur und oder mit nach bei fur spiel spiele spielt spielen spielte gespielt gewonnen gewinnt gewinnen gewann verloren verliert verlor fuhrt fuhren steht stand es ergebnis spielstand letzte letzten letztes letzter nachste nachsten nachstes heute gestern morgen vorgestern abend jetzt noch schon ausgegangen vorbei zuende ihr ihre sein seine bitte sag mir vor tag tage tagen woche wochen wochenende
nba nfl mlb nhl bundesliga premier league basketball baseball hockey football soccer fussball fc sc sv afc cf vfb tsg fsv st""".split(), *MONTHS, *DAYS}
CUPS = re.compile(r"\b(champions league|europa league|conference league|(?:women['’]?s |dfb[- ]|fa |league |carabao |efl |nba |emirates |world |club world |super ?|spanish super |leagues )cup|dfb-?pokal|supercup|club world cup|community shield|in-season tournament|play-?offs?|pre-?season|friendl(?:y|ies)|testspiel|super bowl|world series|stanley cup|(?:nba |conference |division )finals?|semi-?finals?|quarter-?finals?|wild ?card|relegation)\b", re.I)
_NTH = {w: n for n, ws in enumerate('one first 1st eins erste ersten erstes hin|two second 2nd zwei zweite zweiten zweites ruck|three third 3rd drei dritte dritten drittes|four fourth 4th vier|five fifth 5th funf|six sixth 6th sechs|seven seventh 7th sieben'.split('|'), 1) for w in ws.split()}
NTH = re.compile(r"\b(?:game|spiel)\s+(?P<a>[1-7]|one|two|three|four|five|six|seven|eins|zwei|drei|vier|funf|sechs|sieben)\b(?!\s*(?:-|:|to|zu)\s*\d)|\b(?P<b>first|1st|second|2nd)\s+(?:game|leg|half)\s+(?:of|in)\s+(?:the\s+|a\s+|their\s+|today['’]?s\s+)?(?:double-?header|series|day)\b|\b(?P<c>hin|ruck)spiel\b|\b(?P<d>first|1st|second|2nd|third|3rd|fourth|4th|erste[ns]?|zweite[ns]?|dritte[ns]?) (?:leg|game|match|spiel)\b")
PART = re.compile(r"\b(?:(first|1st|second|2nd|third|3rd|fourth|4th|erste[nr]?|zweite[nr]?|dritte[ns]?|vierte[ns]?) (half|quarter|period|inning|halbzeit|viertel|drittel)|(half[ -]?time|halbzeitstand|zur halbzeit|at the half))\b", re.I)
ROUND = re.compile(r"\b((?:week|round|matchday|matchweek|spieltag|woche|runde)\s+\d{1,2}|\d{1,2}\. (?:spieltag|runde))\b", re.I)


def _names(t, f):
    """(the teams of a question in its own words, those that are known here first; the names and words beside them that this program did not use). t: the question, f: the same, folded."""
    has = []
    for m in _KNOWN.finditer(f):
        w = t[m.start():m.end()]
        if m[0] in WORDS and w[:1].islower() and not SPORT.search(t): continue
        ids = FORMS.get(re.sub(r'[\s-]+', ' ', m[0])) or FORMS.get(m[0].replace(' ', '-')) or set(); has.append([m.start(), m.end(), w, 'town' if m[0] in TOWNS else 'club' if ids and all(TEAM[i][1] in CLUBS for i in ids) else 'nick'])
    caps = any(w[:1].isupper() for _, _, w, _ in has); inside = lambda a, b: any(a < y and x < b for x, y, _, _ in has)
    def free(w, a, b, small=False):
        """Whether a word can be a part of a name."""
        k = re.sub(r"'s?$", '', fold(w)).split()[-1]; return k not in _STOP and not inside(a, b) and (w[0].isupper() or small or not caps) and not aside_of(w)[0] and len(k) > 1
    def run(at, small=False):
        """The name that begins here, up to four words."""
        got, end = [], at
        for _ in range(5):
            m = re.compile(r"\s*((?:(?:FC|AC|AS|SC|CF|SV|SS|US|CA|RC)\.? )?[^\W\d_][\w.'’&-]*)").match(t, end)
            if not m or got and t[end:end + 1] != ' ': break
            if not (free(m[1], m.start(1), m.end(1), small) or got and m[1] in _MID and (n := re.compile(r"\s+([^\W\d_][\w.'’&-]*)").match(t, m.end())) and free(n[1], n.start(1), n.end(1), small)): break
            got.append(m[1]); end = m.end()
        return re.sub(r"['’]s?$", '', ' '.join(got)).rstrip('.,'), end
    more, taken = [], []
    for h in has:   # “Inter Miami”, “Glasgow Rangers”, “Boston College” are other teams than those of the list; beside a football club stands the other side
        a = h[0]
        while (m := re.search(r"([^\W\d_][\w.'’&-]*) $", t[:a])) and not re.search(r"['’]s?$", m[1]) and free(m[1], m.start(1), m.end(1)): a = m.start(1)
        after, b = run(h[1]) if t[h[1]:h[1] + 1] == ' ' else ('', h[1])
        if a < h[0] and h[3] == 'club': more.append(t[a:h[0]].strip()); taken.append((a, h[0]))
        elif a < h[0]: h[2], h[3] = t[a:h[1]], 'other'; taken.append((a, h[0]))
        if after and h[3] == 'town': h[2], h[3] = h[2] + ' ' + after, 'other'; taken.append((h[1], b))
        elif after: more.append(after); taken.append((h[1], b))
    strong, weak = r"\b(?:against|versus|gegen|beat|beaten|defeat|defeated|vs?\.?)\s+(?:by\s+)?(?:the\s+|den\s+|die\s+)?", r"(?:\b(?:to|over|play|played|playing|facing|and|und)|\s[-–@:])\s+(?:the\s+|den\s+|die\s+)?"
    for p, small in ((strong, True), (weak, False)):
        for m in re.finditer(p, t, re.I):
            if not any(x <= m.end() < y for x, y in taken) and (caps or small):
                name, b = run(m.end(), small)
                if name: more.append(name); taken.append((m.end(), b))
    for m in re.finditer(r"\b(?:did|does|has|have|will|can|is|are|hat|haben|for)\s+(?:the\s+)?(?=[^\W\d_])", t, re.I):   # “Did Real Madrid beat Arsenal?”
        if caps and not any(x <= m.end() < y for x, y in taken):
            name, b = run(m.end())
            if name and re.match(r"\s*(?:beat|win|won|lose|lost|play|defeat|gegen|against|and|und|vs?\b)", t[b:], re.I): more.append(name); taken.append((m.end(), b))
    where = [n for m in re.finditer(r"\b(?:at|in|im|with|mit)\s+(?:the\s+)?(?=[^\W\d_])", t) if caps and not any(x <= m.end() < y for x, y in taken) and (n := run(m.end())[0]) and not CUPS.search(n)]
    teams = []
    for _, _, w, kind in sorted(has, key=lambda h: h[3] == 'other'):
        if w.casefold() not in [x.casefold() for x in teams]: teams.append(w)
    names = [w for w in teams if fold(w) in FORMS and fold(w) not in TOWNS]; town = lambda w: any(FORMS[fold(w)] & FORMS.get(re.sub(r'[\s-]+', ' ', fold(n)), set()) for n in names) if fold(w) in TOWNS else False
    teams = [w for w in teams if not town(w)]   # “the New York game of the Rangers” names one team
    for n in more:
        if n.casefold() not in ' | '.join(teams).casefold(): teams.append(n)
    return teams, list(dict.fromkeys(where))


# ---- the day of a question
_COUNT = {**{str(n): n for n in range(1, 61)}, **{w: n for n, ws in enumerate('one a an ein einem einer|two a couple of couple of zwei|three drei|four vier|five funf|six sechs|seven sieben|eight acht|nine neun|ten zehn'.split('|'), 1) for w in (ws.split() if n != 2 else ['two', 'a couple of', 'couple of', 'zwei'])}}
_CW = '|'.join(sorted(_COUNT, key=len, reverse=True))
def _easter(y):
    a, b, c = y % 19, y // 100, y % 100; d = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30; e = (32 + 2 * (b % 4) + 2 * (c // 4) - d - c % 4) % 7; m = (a + 11 * d + 22 * e) // 451
    return datetime.date(y, (d + e - 7 * m + 114) // 31, (d + e - 7 * m + 114) % 31 + 1)
def _nth_day(month, day, n): return lambda y: (lambda first: first + datetime.timedelta((day - first.weekday()) % 7 + 7 * (n - 1)))(datetime.date(y, month, 1)) if n > 0 else (lambda last: last - datetime.timedelta((last.weekday() - day) % 7))(datetime.date(y, month + 1, 1) - datetime.timedelta(1))
_on = lambda m, d: lambda y: datetime.date(y, m, d)
FEASTS = [(re.compile(r'\b(?:%s)\b' % p), f) for p, f in (
    (r"christmas eve|heiligabend|heiligen? abend", _on(12, 24)), (r"christmas(?: day)?|xmas(?: day)?|(?:ersten? )?weihnachts(?:tag|feiertag)|weihnachten", _on(12, 25)), (r"boxing day|(?:zweite[nr]?|2\.) weihnachts(?:tag|feiertag)", _on(12, 26)), (r"new year'?s'? eve|silvester", _on(12, 31)), (r"new year'?s(?:'? day)?|neujahr(?:stag)?", _on(1, 1)),
    (r"thanksgiving(?: day)?", _nth_day(11, 3, 4)), (r"black friday", lambda y: _nth_day(11, 3, 4)(y) + datetime.timedelta(1)), (r"halloween", _on(10, 31)), (r"independence day|(?:the )?fourth of july", _on(7, 4)), (r"valentine'?s(?: day)?|valentinstag", _on(2, 14)), (r"mlk day|martin luther king(?: jr\.?)?(?: day)?", _nth_day(1, 0, 3)), (r"presidents'? day", _nth_day(2, 0, 3)),
    (r"memorial day", _nth_day(5, 0, 0)), (r"labor day", _nth_day(9, 0, 1)), (r"good friday|karfreitag", lambda y: _easter(y) - datetime.timedelta(2)), (r"easter monday|ostermontag", lambda y: _easter(y) + datetime.timedelta(1)), (r"easter(?: sunday)?|ostersonntag|ostern", _easter))]


def _days(f, now):
    """The days that a question names, in their order: [(first, last, its words)]. A span is as wide as the words are. f: the folded question."""
    today = now.date(); far = datetime.timedelta; soon = bool(re.search(r'\b(?:will|next|when (?:do|does|is|are)|what time (?:do|does|is|are)|wann (?:spiel\w*|ist)|wird|werden|nachste[ns]?)\b', f)); out = []
    past = bool(re.search(r'\b(?:did|won|was|were|lost|beat|played|last|hat|haben|ging|gewann|letzte[nrs]?)\b', f) or not soon and re.search(r'\b(?:(?:final )?scores?|results?|ergebnis\w*|spielstand|endstand|ausgegangen)\b', f))   # “the score of Monday's game” is that of a game that was
    def nearest(can):   # of the same day in several years or months: the last one for a game that was, the next one for a game to come
        can = sorted(can); return (max((d for d in can if d <= today), default=None) if past else min((d for d in can if d >= today), default=None) if soon else None) or min(can, key=lambda d: abs((d - today).days), default=None)
    def every(month, day):
        for y in range(today.year - 4, today.year + 5):
            try: yield datetime.date(y, month, day)
            except ValueError: pass
    def put(m, a, b=None): out.append((m.start(), m.end(), a, b or a, m[0]))
    late = now.hour < 5   # after midnight “tonight” is still the evening before
    for p, n in ((r'(?:the )?day before yesterday|vorgestern', -2), (r'(?:the )?day after tomorrow|ubermorgen', 2), (r'last night|yesterday|gestern', -1), (r'tonight|heute (?:abend|nacht)', -1 if late and past else 0), (r"today|heute|this (?:morning|afternoon|evening)", 0), (r'tomorrow|(?<!heute )(?<!am )(?<!guten )morgen', 1)):
        for m in re.finditer(r'\b(?:%s)\b' % p, f): put(m, today + far(n))
    for m in re.finditer(r'\b(%s) (day|night|week)s? ago\b|\bvor (%s) (tag|woche)(?:en|n)?\b' % (_CW, _CW), f):
        n = _COUNT[m[1] or m[3]]
        if (m[2] or m[4]) in ('week', 'woche'): put(m, today - far(7 * n + 1 + 2 * (n > 1)), today - far(7 * n - 1 - 2 * (n > 1)))   # “a week ago” is seldom meant to the day
        else: put(m, today - far(n))
    for m in DATE.finditer(f):
        g = m.groupdict()
        if d := _date(m, today) if g['y1'] or g['y2'] or g['y3'] or g['y4'] else nearest(every(MONTHS[g['m1'] or g['m2']] if g['m1'] or g['m2'] else int(g['m4']), int(g['d1'] or g['d2'] or g['d4']))) if int(g['m4'] or 1) in range(1, 13) else None: put(m, d)
    us = any(TEAM[i][1] in US for m in _KNOWN.finditer(f) if m[0] not in WORDS or not any(k in f for k in CLUBS) for i in FORMS.get(re.sub(r'[\s-]+', ' ', m[0]), ()) if i in TEAM)
    for m in re.finditer(r'(?<![\w/.-])(\d{1,2})/(\d{1,2})(?:/((?:20)?\d\d))?(?![\w/-])', f):   # “12/25”: the month first where only that can be, and for the teams of America
        a, b = int(m[1]), int(m[2]); a, b = (a, b) if b > 12 or a < 13 and us else (b, a)
        if m[0] == '24/7' or not (0 < a < 13 and 0 < b < 32): continue
        if d := nearest([x for x in every(a, b) if not m[3] or x.year % 100 == int(m[3]) % 100]): put(m, d)
    for m in re.finditer(r"\b(?:(?:on|of|from) the|am|vom) (\d{1,2})(?:st|nd|rd|th|\.)(?![\w.]|\s*(?:of\b|quarter|period|inning|half|minute|game|round|week|down|day\b|leg\b|spieltag|runde|viertel|minute|weihnacht|advent|%s|\d))" % _M, f):   # “on the 25th”
        can = []
        for k in range(-3, 4):
            y, i = divmod(today.year * 12 + today.month - 1 + k, 12)
            try: can.append(datetime.date(y, i + 1, int(m[1])))
            except ValueError: pass
        if can: put(m, nearest(can))
    for p, day in FEASTS:
        for m in p.finditer(f):
            all_ = sorted(day(y) for y in range(today.year - 1, today.year + 2)); put(m, max(d for d in all_ if d <= today) if past else min(d for d in all_ if d >= today) if re.search(r'\b(?:will|next|when|what time|do|does|wann|spielen|spielt)\b', f) else min(all_, key=lambda d: abs((d - today).days)))
    monday = today - far(today.weekday())
    for m in re.finditer(r'\b(?:(last|past|letzte[ns]?|vergangene[ns]?|this|diese[ns]?|next|nachste[ns]?|kommende[ns]?|at the|on the|over the|am) )?(weekend|wochenende)\b', f):
        n = -1 if re.match('last|past|letz|verg', m[1] or '') or past and today.weekday() < 5 else 1 if re.match('next', m[1] or '') else 0; put(m, monday + far(5 + 7 * n - (n < 1)), monday + far(6 + 7 * n))   # with the Friday evening, if it is over
    for m in re.finditer(r'\b(last|past|letzte[nr]?|vergangene[nr]?|this|diese[nr]?|next|nachste[nr]?|kommende[nr]?) (week|woche|month|monat|season|year|jahr)\b', f):
        n = -1 if re.match('last|past|letz|verg', m[1]) else 1 if re.match('next|nach|komm', m[1]) else 0
        if m[2] in ('week', 'woche'): put(m, monday + far(7 * n - 1), monday + far(7 * n + 6))
        elif m[2] in ('month', 'monat'): y, k = divmod(today.year * 12 + today.month - 1 + n, 12); put(m, datetime.date(y, k + 1, 1), datetime.date(y + (k == 11), (k + 1) % 12 + 1, 1) - far(1))
        elif m[2] in ('year', 'jahr'): put(m, datetime.date(today.year + n, 1, 1), datetime.date(today.year + n, 12, 31))
        elif n: put(m, datetime.date(today.year - (today.month < 8) + n, 8, 1), datetime.date(today.year - (today.month < 8) + n + 1, 7, 31))
    for m in re.finditer(r'\b(?:in|im|last|letzten) (%s)\b(?!\.? ?\d{1,2}(?!\d))(?:[.,]? (?:of )?(20\d\d)\b)?|\b(%s)\.?,? (20\d\d)\b' % (_M, _M), f):
        k = MONTHS[m[1] or m[3]]; y = int(m[2] or m[4]) if m[2] or m[4] else today.year - (k > today.month if past else 0) + (k < today.month if not past else 0); put(m, datetime.date(y, k, 1), datetime.date(y + (k == 12), k % 12 + 1, 1) - far(1))
    for m in re.finditer(r'\b(?:in |the |im jahr |season )?((?:19|20)\d\d)\b(?![-/.]\d)', f): put(m, datetime.date(int(m[1]), 1, 1), datetime.date(int(m[1]), 12, 31))
    for m in re.finditer(r'\b(?:(last|on|this|next|am|letzten|nachsten) )?(%s)\b' % '|'.join(d for d in DAYS if len(d) > 4), f):
        n = (today.weekday() - DAYS[m[2]]) % 7; last = m[1] in ('last', 'letzten'); put(m, today - far(n or 7 * last) if past or last else today + far((-n) % 7))
    out.sort(key=lambda x: (x[0], x[0] - x[1])); got, end = [], -1
    for a, b, x, y, w in out:
        if a >= end and (x, y) not in [g[:2] for g in got]: got.append((x, y, w))
        end = max(end, b)
    return got


def wanted(text, now):
    """What a question asks for: dict(teams [words], day date or None, league '' if it is not named, leagues [all that these teams can play in], aside: '' or a word such as “women” that means another team of that name). The words are those of the question; a team nobody here knows is given by the caller.
    Also what narrows it down: span (first day, last day) for “last week”, nth for “game 1”, cup for “the FA Cup”, beside [names and rounds that the page has to confirm], and also [words for what one answer about one game leaves out: a third team, a second day], part: “first half”, if the question is about that and not about the whole."""
    t = str(text)[:600]; f = fold(t); teams, beside = _names(t, f); days = _days(f, now); n = NTH.search(f); day = days[0] if days else None
    each = re.search(r'\b(?:and|und|&)\b.{2,40}\b(?:win|won|lose|lost|gewonnen|verloren|doing)\b(?!.{0,30}\b(?:game|match|spiel|against|gegen|vs)\b)', f) if len(teams) > 1 and not re.search(r'\b(?:between|zwischen|against|gegen|vs?|or|oder|game|match|spiel)\b', f) else None   # “Did the Knicks and the Lakers win?” asks for two games
    own = lambda w: m[0] if (m := re.search(re.escape(w), t, re.I)) else w
    also = teams[1 if each else 2:] + [own(w) for _, _, w in days[1:]]
    if m := re.search(r'\b(?:last|past|letzten?|next|nachsten?) (%s) (?:games|matches|spiele)\b' % _CW, f): also += [own(m[0])] if _COUNT[m[1]] > 1 else []
    teams = teams[:1] if each else teams[:2]; cup = m[1] if (m := CUPS.search(t)) else ''; beside += [m[1] for m in ROUND.finditer(t)]
    league, can = league_of(t), [{TEAM[i][1] for i in FORMS.get(re.sub(r'[\s-]+', ' ', fold(w)), ())} for w in teams]
    return dict(teams=teams, day=day[0] if day and day[0] == day[1] else None, span=[d.isoformat() for d in day[:2]] if day and day[0] != day[1] else None, league=league, aside=aside_of(t)[0], leagues=[league] if league else sorted(set.intersection(*can)) if can else [],
                nth=_NTH.get(x, 0) or int(x) if n and (x := n['a'] or n['b'] or n['c'] or n['d']) else 0, cup=cup, beside=beside, also=also, part=m[0] if (m := PART.search(t)) else '')


# ---- the games of a page
def _same(a, b):
    """The teams that two names can be together: both of one league, or both unknown to us. None if they cannot play each other."""
    la, lb = ({TEAM[i][1] for i in x if i in TEAM} for x in (a, b))
    if not la or not lb: return (a, b)
    both = la & lb
    if not both and la & {*CLUBS} and lb & {*CLUBS}: return tuple(frozenset(i for i in x if TEAM[i][1] in CLUBS) for x in (a, b))   # clubs of two countries meet in a cup
    if not both: return None
    return tuple(frozenset(i for i in x if TEAM[i][1] in both) for x in (a, b))


def _rows(lines, toks, k):
    """Points from a table of the parts of a game: the column that is called T, Total, Pts or R, or the last one if it is the sum of all others. None if neither is so."""
    first = toks[0].line; near = [(_prepare(l)[0]) for l in lines[max(0, first - k - 3):first]]
    labels = [w.casefold() for l in near for w in l.split()][-k:]
    rows = [[t.value for t in toks if t.kind == 'N'][i:i + k] for i in (0, k)]
    for name in ('t', 'total', 'tot', 'pts', 'r', 'final'):
        if len(labels) == k and labels.count(name) == 1: return tuple(r[labels.index(name)] for r in rows)
    return tuple(r[-1] for r in rows) if k > 2 and all(r[-1] == sum(r[:-1]) for r in rows) else None


def _url_day(url):
    """The day that stands in an address, or None: /2026/12/25/, 2026-12-25, 20261225, /2026/dec/25/, dec-25-2026."""
    u = fold(urllib.parse.unquote(str(url)))
    for p in (r'(?<!\d)(20\d\d)([/_.-]?)(0\d|1[0-2])\2([0-3]\d)(?!\d)', r'(?<!\d)(20\d\d)([/_.-])([a-z]+)\2([0-3]?\d)(?!\d)', r'(?<![a-z])(?:(?P<m>[a-z]+)[/_.-](?P<d>[0-3]?\d)|(?P<d2>[0-3]?\d)[/_.-](?P<m2>[a-z]+))[/_.-](?P<y>20\d\d)(?!\d)'):
        for m in re.finditer(p, u):
            y, mon, d = (m['y'], m['m'] or m['m2'], m['d'] or m['d2']) if 'y' in m.groupdict() else (m[1], m[3], m[4])
            try: return datetime.date(int(y), MONTHS[mon] if mon in MONTHS else int(mon), int(d))
            except ValueError: continue


def _labels(lines, n):
    """How many lines from here on are only the head of a table of quarters, one label in each: 1, 2, 3, 4, T or Q1, Q2, Q3, Q4, TOT. 0: this is no such head."""
    k, at = 1, n
    while at < len(lines) and re.fullmatch(r'q?%d|%dq|%d(?:st|nd|rd|th)' % (k, k, k), fold(_prepare(lines[at])[0])): k, at = k + 1, at + 1
    while k > 2 and at < len(lines) and re.fullmatch(r'\d?ot\d?|so', fold(_prepare(lines[at])[0])): at += 1
    return at - n + 1 if k > 2 and at < len(lines) and re.fullmatch(r't|tot|total|f|final|r|pts', fold(_prepare(lines[at])[0])) else 0


def _stamped(line): f = fold(line); return 5 < len(f) < 160 and bool((_PUBLISHED.search(f) or _UPDATED.search(f)) and (DATE.search(f) or _AGO.search(f) or TIME.search(f)))


def _written(lines, title, url, now):
    """When a page was last written, as far as it says so: (day, the line that says it, or ''), or (None, ''). Lines such as “Updated December 25, 2026”, else its address, else its title. A date alone at the top does not count: many sites print the day of today there."""
    today, found = now.date(), []
    for raw in lines[:80]:
        t = _prepare(raw)[0]; f = fold(t)
        if _stamped(raw) and (v := _moment(f, now, today)): found.append((v[0], t))
    if d := _url_day(url): found.append((d, ''))
    if not found and (m := DATE.search(fold(title))) and (d := _date(m, today)): found.append((d, ''))
    return max(found, key=lambda x: x[0], default=(None, ''))


_MENU = NOISE | {'men', 'women', 'teams', 'players', 'fantasy', 'shop', 'store', 'tv', 'play', 'draft', 'injuries', 'transactions', 'playoffs', 'rankings', 'betting', 'picks', 'predictions', 'podcasts', 'photos', 'history', 'football', 'basketball', 'baseball', 'hockey', 'soccer', 'nba', 'nfl', 'nhl', 'mlb', 'wnba', 'college', 'ncaa', 'expert', 'forum', 'apps', 'app', 'follow', 'share', 'overview', 'lineups', 'matchup', 'tennis', 'golf', 'cricket', 'olympics'}


def _menu(lines, n):
    """Whether a line of one or two words is one of a list of buttons: another such line stands beside it."""
    w = lambda i: re.findall(r"[\w'’]+", fold(_prepare(lines[i])[0])) if 0 <= i < len(lines) and not _prepare(lines[i])[1] else []
    return 0 < len(w(n)) < 3 and any(0 < len(x) < 3 and x[-1] in _MENU for x in (w(n - 1), w(n + 1)))


def _beside(lines, first, last, before, after, rx, foot):
    """What the short lines beside a game say about it, if it is another team of that name or no real game: those between it and the border above, and the next two below. foot: the page writes the competition below its games."""
    def says(n, kinds=None):
        t = _prepare(lines[n])[0]
        if word := guess(t): return word
        if not t or len(t.split()) > 12 or _menu(lines, n): return ''
        word, kind = aside_of(t); return word if word and (not kinds or kind in kinds) else ''
    for n in range(first, last + 1):   # in the block itself: “Knicks 110 (projected)”
        if word := says(n, ('predicted', 'esports')): return word
    for n in range(first - 1, max(before, first - 9), -1):
        if (word := says(n)) and not (rx.search(fold(lines[n])) and not aside_of(lines[n])[1] == 'predicted'): return word
        if _prepare(lines[n])[1]: break
    for n in [*range(first - 1, max(before, first - 13), -1), *range(last + 1, min(after, last + 13))]:   # a sentence that makes a guess holds for the game it stands with
        if word := guess(_prepare(lines[n])[0]): return word
    seen = 0
    for n in range(last + 1, after):
        t, head, new = _prepare(lines[n])
        if head or new or seen == 2: break
        if not t or DATE.fullmatch(fold(t)) or any(p.fullmatch(fold(t)) for _, p in STATES): continue
        seen += 1
        if word := says(n, None if foot else ('predicted', 'esports')): return word
    return ''


def _whose(lines, title, rx, ids):
    """The one team that a page is about, by its title or else its first heading that names one: a frozenset of ids, empty if there is none or more than one."""
    for h in [title, *[t for l in lines[:400] for t, head, _ in [_prepare(l)] if head][:6]]:
        if found := [ids(m[0]) for m in rx.finditer(fold(h))]: return frozenset.intersection(*found)
    return frozenset()


_KICK = r'(?:pens?|penalties|penalty shoot-?out|shoot-?out|pso|[in]\. ?e|[in]e|(?:im |nach )?elfmeterschies+en)\b\.?'
_FIELD = re.compile(r'\b%s\s*[:(]?\s*(?P<a>\d{1,2})\s*[-–:]\s*(?P<b>\d{1,2})(?![\d:])|\(\s*(?P<c>\d{1,2})\s*[-–:]\s*(?P<d>\d{1,2})\s*(?:p|%s)\s*\)|(?<![\d:.-])(?P<e>\d{1,2})\s*[-–:]\s*(?P<f>\d{1,2})\s*(?:on |im |nach )?%s' % (_KICK, _KICK, _KICK))
_KICKED = re.compile(r"\b(?:(?:on|after|by|via|final ?/|ft ?/|aet ?/) ?(?:pens?|penalties|pso|(?:a )?(?:penalty )?shoot-?out)|pens|pso|penalty shoot-?out|[in]\. ?e\.|n\. ?elfm|(?:im|nach|n\.) ?elfmeterschies+en|elfmeterschies+en)(?!\w)")
_KICKEND = re.compile(r'(?:final|ft|aet|full[ -]time|after|won|beendet|ende|nach|n\.)\W{0,3}(?:(?:pens?|penalties|pso|(?:a )?(?:penalty )?shoot-?out|elfmeterschies+en|elfm)\b)|^\W*n\. ?e\.')


def _kicks(lines, g, stop, rx, ids):
    """A level game that was decided by penalties, from what stands with it: with the name of the winner, or with that as an open point. stop: the line where the next game begins."""
    if not g['points'] or g['points'][0] != g['points'][1] or g['state'] not in ('final', '') or ' won ' in g['note']: return g
    beside = [(n, int(m[1]), int(m[2])) for n in range(g['block'][0], min(stop, g['block'][1] + 1, len(lines))) for m in re.finditer(r'(?<![\d:.-])(\d{1,2}) ?\((\d{1,2})\)', lines[n])]   # “1 (4)” and “1 (2)”: more than the goals of the game cannot be those at half-time
    if len(beside) == 2 and g['state'] == 'final' and all(x[1] == g['points'][0] for x in beside) and any(x[2] > x[1] for x in beside) and (a := beside[0][2]) != (b := beside[1][2]):
        return dict(g, note='%s won %d to %d on penalties' % (g['teams'][b > a], max(a, b), min(a, b)), quotes=list(dict.fromkeys(g['quotes'] + _quotes(lines, [x[0] for x in beside]))))
    for n in range(g['block'][0], min(stop, g['block'][1] + 4, len(lines))):
        f = fold(_prepare(lines[n])[0])
        if len(f.split()) > 14 or re.search(r"\b(?:last|previous\w*|will|would|could|if|falls|wenn|record)\b|\?|\d{1,3}['’]", f) or re.search(r'\b(?:19|20)\d\d\b', f) and _WINS.search(f) or (who := [ids(m[0]) for m in rx.finditer(f) if m[0] not in WORDS]) and not any(w & {*g['ids'][0], *g['ids'][1]} for w in who): continue   # of another year, or of other teams
        two = [(ids(m[1]), int(m[2])) for m in re.finditer(r'(%s)\s+(\d{1,2})\b' % rx.pattern, f)] if re.search(_KICK, f) else []; over = g['state'] == 'final' or bool(_KICKEND.search(f)); m = _FIELD.search(f)
        if not over or not (m or len(two) == 2 or _KICKED.search(f)): continue
        k = pens = None
        if len(two) == 2 and two[0][1] != two[1][1]: k = next((k for k in (0, 1) if max(two, key=lambda x: x[1])[0] & {*g['ids'][k]}), None); pens = tuple(sorted((x[1] for x in two), reverse=True))
        elif m:
            a, b = (int(x) for x in m.groups() if x is not None); pens = (max(a, b), min(a, b)) if a != b and max(a, b) < 25 else None
            if pens and (m['e'] is None or a < b or re.search(r'[in]\. ?e\b', m[0])): k = int(b > a)   # “4-3 on pens”, without a name, can also begin with the winner
        missing = [x for x in g['missing'] if x != 'whether it is over'] + ['its day'] * (g['state'] == '' and not g['day'] and 'its day' not in g['missing']) + ['who won the shoot-out'] * (k is None)
        return dict(g, state='final', note='decided %son penalties' % ('%d to %d ' % pens if pens else '') if k is None else '%s won %son penalties' % (g['teams'][k], '%d to %d ' % pens if pens else ''), missing=missing, quotes=list(dict.fromkeys(g['quotes'] + _quotes(lines, [n]))))
    return g


def games(lines, now, zone='', names=(), title='', url=''):
    """Every game that a page shows, as far as it can be told: [dict(teams, points, home, state, period, clock, order, note, day, starts, at, missing, lines)]. names: teams of the question that are not known here."""
    now = _aware(now); named = title; title = title + ' ' + re.sub(r'[/._-]', ' ', str(url)); lines = [str(l) for l in lines]; extra = {fold(n).strip(): n for n in names if fold(n).strip() and fold(n).strip() not in FORMS}
    rx = _forms(extra) if extra else _KNOWN; label = any('ergebnis-typ' in fold(l) for l in lines)
    ids = lambda w: frozenset(FORMS.get(w := re.sub(r'[\s-]+', ' ', w)) or FORMS.get(w.replace(' ', '-')) or [extra.get(w, w)])
    toks = []
    page = _written(lines, title, url, now); today = min(page[0] or now.date(), now.date())   # “yesterday” and “December 30” on an old page are counted from its own day
    past, says, shoots = 0, [], []; digits = lambda n: n < len(lines) and re.fullmatch(r'\d{1,3}', _prepare(lines[n])[0])
    for n, l in enumerate(lines[:4000]):
        if n < past: continue
        if m := _labels(lines, n):   # a table begins: neither points nor a quarter that runs. “Final” right above it is its own, unless a game ends there
            past = n + m; own = len(toks) > 1 and toks[-1].kind == 'S' and toks[-1].line == n - 1 and toks[-2].kind not in 'TNP' or len(toks) == 1 and toks[0].kind == 'S'; toks.insert(len(toks) - own, _Tok('B', n - own)); continue
        if digits(n) and digits(n + 2) and lines[n + 1].strip() in (':', '-', '–') and any(rx.search(fold(x)) for x in lines[max(0, n - 6):n]):   # “0”, “:” and “2”, each in a line of its own
            past = n + 3; toks.append(_Tok('P', n, (int(digits(n)[0]), int(digits(n + 2)[0])))); toks[-1].last = n + 2; continue
        if len(l.split()) < 6 and _EARLIER.search(fold(l)) and not _menu(lines, n): toks.append(_Tok('B', n, 'earlier')); continue   # “Last meeting”: another game than the one above
        if _PAUSE.fullmatch(fold(_prepare(l)[0])) and any(p.fullmatch(fold(_prepare(x)[0])) for x in lines[max(0, n - 6):n + 7] for k, p in STATES if k == 'final'): toks.append(_Tok('x', n)); continue   # “Half Time: 1-1” beside “Full Time”
        if v := _shootout(l, rx, ids): shoots.append((n, *v)); toks.append(_Tok('x', n)); continue
        if v := _called(l, today, rx): says.append((n, *v)); toks.append(_Tok('x', n) if v[1] else _Tok('S', n, v[0])); continue
        if toks and toks[-1].kind == 'P' and re.match(r'\W*\d{1,3} wins?\b', fold(l)): toks.pop()   # the line above was “10-5”, a record of the season
        toks += [_Tok('x', n)] if _stamped(l) and not rx.search(fold(l)) else _lex(l, n, rx, ids, today, label)   # when the page was written is no day of a game
    titled = [ids(m[0]) for m in rx.finditer(fold(named))]; its = lambda own: hits.pop() if len(own) > 1 and len(titled) < 3 and len(hits := {own & x for x in titled if len(own & x) == 1}) == 1 else own   # “Mets vs Red Sox”: there “New York” is the Mets
    league, (aside, kind) = league_of(title), aside_of(title); at, asides, labels = 0, [], []; whole = kind == 'predicted' and not re.search(r'\b(?:scores|results|schedule|scoreboard|ergebnisse)\b', title, re.I); small = None; first = aside if whole else ''
    for n, l in enumerate(lines[:4000]):   # “New York” on a page of the NBA, or under the heading NBA
        t, head, _ = _prepare(l); here = league_of(l); there = aside_of(l)[0]
        if head:
            league = here or league; small = None
            if there or here: aside = there or first
        elif (cup := _CUP.search(t)) and len(t.split()) < 7 and not rx.search(fold(t)) and not re.search(r'\d[:–-]\d', t):   # the name of a competition in a plain line holds for the games below it
            labels.append(n)
            if not _menu(lines, n) and not (labels[-2:-1] == [n - 1]): small = there
        asides.append(aside if small is None else small or first)
        while at < len(toks) and toks[at].line == n:
            t = toks[at]; at += 1
            if league and t.kind == 'T' and (own := frozenset(i for i in t.value if i in TEAM and TEAM[i][1] == league)): t.value, t.sure = its(own), True
    for i, a in enumerate(toks):   # “1st Period”, “2nd Period”: the heads of a list of who scored, and no state
        part = lambda t: t.kind == 'S' and t.whole and t.value['kind'] == 'live' and t.value['period'] and not t.value['clock']
        if part(a) and (b := next((t for t in toks[i + 1:] if t.kind != 'x'), None)) and part(b) and b.value['order'][0] == a.value['order'][0] + 1: a.kind, b.dead = 'x', True
    run = []
    for t in [*toks, _Tok('B', None)]:
        if t.kind == 'x' and run and run[-1].line == t.line - 1: continue
        if t.kind == 'D' and not t.head: run.append(t); continue
        if len(run) > 2 and len({_day(x.value, today, False) for x in run}) > 1:   # days in a row are there to be chosen: which of them is shown is not said
            for x in run: x.dead = True
        run = []
    for t in toks:
        if hasattr(t, 'dead'): t.kind = 'x'
    whose = _whose(lines, named, rx, ids)
    for t in toks:
        if t.kind == 'P' and not hasattr(t, 'letter') and (up := next((x for l in reversed(lines[max(0, t.line - 2):t.line]) if (x := fold(_prepare(l)[0]).strip(' .:,'))), '')) in _LETTERS: t.letter = up
        if hasattr(t, 'letter'): t.whose = whose
    about = _titled(named, url, rx, ids, now); got = _cards(lines, toks, now, zone, bool(extra), asides, page, rx, labels, (about, None if about else _board(url), says))
    rows = _list(lines, now, named, url, zone, rx, ids, today, asides, aside); hit = lambda g: any(r['block'][0] <= g['block'][1] and g['block'][0] <= r['block'][1] for r in rows)
    got = [g for g in got if not hit(g)] + rows
    for n, who, won, pens in shoots:
        near = [(abs(n - (g['block'][1] if n > g['block'][1] else g['block'][0])), i, g, k) for i, g in enumerate(got) for k in (0, 1) if who & {*g['ids'][k]} and g['points'] and g['points'][0] == g['points'][1] and g['state'] in ('final', '') and g['block'][0] - 4 < n < g['block'][1] + 8]
        if not near: continue
        _, i, g, k = min(near, key=lambda x: x[:2]); name = g['teams'][k if won else 1 - k]; more = [] if g['state'] else ['its day'] * (not g['day'])
        got[i] = dict(g, state='final', note='%s won %son penalties' % (name, '%d to %d ' % tuple(sorted(pens, reverse=True)) if pens else ''), missing=list(dict.fromkeys([m for m in g['missing'] if m != 'whether it is over'] + more)), quotes=g['quotes'] + _quotes(lines, [n]))
    return [_kicks(lines, g, min((x['block'][0] for x in got if x['block'][0] > g['block'][1]), default=len(lines)), rx, ids) for g in got]


_CUP = re.compile(r"\b(?:(?:super |premier |national |champions |europa |conference |regional)?(?:league|liga)|[\w'’]*cup|trophy|championship|bundesliga|division|serie [abc]|ligue [12]|eredivisie|international|friendl(?:y|ies)|tournament|pokal|nba|wnba|nfl|nhl|mlb|wsl|nwsl|uwcl|pl2|ncaa)\b", re.I)
CORES = (('rows', r'TP?(N{3,12})B?TP?(N{3,12})(?!N)'), ('two', r'(?<!N)(?<!NB)TP?NP?B?TP?NP?(?!N|B?TP?N)'), ('mirror', r'TP?N[SDH]*NT(?:P(?!T)|(?![NP]))'), ('mid', r'(?:(?<![^BX])|(?<=^D)|(?<=[BX]D))TP?N[SDH]+TP?N(?![^BXF]|F[NPSDH])'), ('apart', r'(?<![^BX])T[SDH]+T(?![^BX])'), ('record', r'TPB?TP'), ('pair', r'T[PC]T(?!P)'), ('parts', r'T[PC][PC]T(?![PC])'), ('names', r'TT(?!N|[PC]T)'))


def _cards(lines, toks, now, zone, loose, asides, page, rx, labels, told=(None, None, ())):
    # the stream, with one team that is named twice in a row taken once, and long stretches of other text as one border
    s, away = [], 0
    for t in toks:
        if t.kind in 'xVu':
            away += t.kind != 'V'
            if away == 6: s.append(_Tok('X', t.line))
            if t.kind == 'u': s.append(t)
            if t.kind == 'V' and s and s[-1].kind == 'T': s[-1].beside = t.value
            continue
        if t.kind == 'T' and s and s[-1].kind == 'T' and s[-1].value & t.value and not getattr(s[-1], 'beside', ''): s[-1].value &= t.value; s[-1].sure |= t.sure; s[-1].last = t.line; continue
        away = 0; s.append(t)
    # names in a row without anything else are a menu, not games
    i = 0
    while i < len(s):
        j = i
        while j < len(s) and (s[j].kind == 'T' or s[j].kind == 'u' and j > i): j += 1
        if len({t.value for t in s[i:j] if t.kind == 'T'}) > 2:
            for t in s[i:j]: t.kind = 'x'
        i = max(j, i + 1)
    s = [t for t in s if t.kind != 'x']
    def goal(before):
        """Whether a list of goals goes on here: “1 : 0”, and below it who scored and in which minute."""
        for t in reversed(before):
            if t.kind in 'CTFBX': return t.kind == 'C'
    _others(s, loose); near = []
    for i, t in enumerate(s):   # the names of a game that nobody here knows are a border: what follows them is not told of the game before
        if t.kind != 'u': near.append(t)
        elif near and near[-1].kind == 'T': continue
        elif goal(near) and not re.match('uNuN[SDH]', ''.join(x.kind for x in s[i:i + 5])): continue   # who scored, and how
        elif i + 1 < len(s) and s[i + 1].kind in 'uNPF' or near and near[-1].kind == 'F': t.kind = 'F'; near.append(t)
    s = near; kinds, cards, at = ''.join(t.kind for t in s), [], 0
    while at < len(s):
        for how, p in CORES:
            if (m := re.compile(p).match(kinds, at)) and not ('B' in m[0] and kinds[at - 1:at] not in ('', 'B', 'X')) and (pair := _same(*[t.value for t in s[m.start():m.end()] if t.kind == 'T'])) and pair[0] != pair[1]: break
        else: at += 1; continue
        own = s[m.start():m.end()]; points = None
        if how == 'rows': points = _rows(lines, own, len(m[1])) if len(m[1]) == len(m[2]) else None
        elif how in ('two', 'mirror', 'mid'): points = tuple(t.value for t in own if t.kind == 'N')
        elif how == 'pair': points = own[1].value
        elif how == 'parts':   # “0:2” and below it “0:1”, how it stood at half-time
            x, y = own[1].value, own[2].value; points = x if all(i in TEAM and TEAM[i][1] in CLUBS for p in pair for i in p) and max(x) < 16 and x[0] >= y[0] and x[1] >= y[1] else None
        teams = [t for t in own if t.kind == 'T']; beside = getattr(teams[0], 'beside', '')
        cards.append(dict(pair=pair, words=[t.words for t in teams], points=points, home=1 if beside in ('at', '@') else None, a=m.start(), b=m.end(), marks=[t for t in own if t.kind in 'SDH'], how=how, bad=how in ('rows', 'parts') and points is None, sure=any(t.sure for t in teams), aside=asides[own[0].line], loose=False))
        at = m.end()
    # without borders, a team that is left over means that the pairs may be cut in the wrong places
    end = 0
    for i, t in enumerate([*s, _Tok('B', 0)]):
        if t.kind not in 'BXF': continue
        here = [c for c in cards if end <= c['a'] < i]
        if any(x.kind == 'T' and not x.head and not any(c['a'] <= j < c['b'] for c in here) for j, x in enumerate(s[end:i], end)):
            for c in here: c['loose'] = len({x.line for x in s[c['a']:c['b']]}) > 1
        end = i + 1
    # one card often names its teams several times
    out = []
    for c in cards:
        p = out[-1] if out else None
        if p and any(p['pair'][0] & c['pair'][i] and p['pair'][1] & c['pair'][1 - i] for i in (0, 1)) and 'X' not in kinds[p['b']:c['a']] and not any(t.value == 'earlier' for t in s[p['b']:c['a']] if t.kind == 'B') and (p['points'] is None or c['points'] is None or _turned(c, p) == p['points']) and not any(t.kind == 'D' and t.head and t.line != s[p['b'] - 1].line for t in s[p['b']:c['a']]) and not (kinds[p['b']:c['a']].count('S') and c['points'] is not None and p['points'] is not None):
            p['marks'] += [t for t in s[p['b']:c['a']] if t.kind in 'SDHPC'] + c['marks']; p['points'] = _turned(c, p) if p['points'] is None else p['points']; p['b'] = c['b']; p['bad'] = p['bad'] or c['bad']; p['loose'] = p['loose'] and c['loose']; p['sure'] |= c['sure']; p['pair'] = tuple(x & y or x for x, y in zip(p['pair'], c['pair'] if c['pair'][0] & p['pair'][0] else c['pair'][::-1]))
            if p['home'] is None and c['home'] is not None: p['home'] = 1 if c['pair'][1] & p['pair'][1] else 0
        else: out.append(c)
    cards = out
    if not cards: return []
    ends = [(min(t.line for t in x), max(getattr(t, 'last', t.line) for t in x)) for c in cards for x in [s[c['a']:c['b']]]]; foot = not any(n < ends[0][0] for n in labels) and any(_CUP.search(t) or aside_of(t)[0] for t in lines[ends[-1][1] + 1:ends[-1][1] + 4])   # the last game has its label too
    about, board, says = told; met = False
    for n, c in enumerate(cards):
        a, b = ends[n]; twin = bool(about) and _twins(about[0], c['pair']); early = any(_EARLIER.search(fold(_prepare(lines[i])[0])) for i in range(max(0, a - 5), b + 1))
        c['day'], c['box'] = (about[1], about[2]) if twin and not met and not early else (board if not early else None, None); met |= twin and not early; c['early'] = early   # only the first game of these two: the ones below are often those before
        if any(t.kind == 'S' for t in c['marks']) or c['points']: continue
        for line, state, teams in says:   # a sentence that names the teams of this game, not far from it
            i = [{*TEAM} & FORMS.get(re.sub(r'[\s-]+', ' ', w), set()) for w in teams]
            if i and all(x & (c['pair'][0] | c['pair'][1]) for x in i) and (len(i) > 1 and any(x & c['pair'][0] for x in i) and any(x & c['pair'][1] for x in i) or -4 < line - b < 9): c['marks'].append(_Tok('S', line, state)); break
    for n, c in enumerate(cards): c['lines'] = ends[n]; c['aside'] = c['aside'] or _beside(lines, *ends[n], ends[n - 1][1] if n else -1, ends[n + 1][0] if n + 1 < len(ends) else len(lines), rx, foot)
    # what stands between two cards belongs to the one above or the one below. That is told by borders, or by how the page begins and ends; if neither tells it, it belongs to nobody
    for a, b, c in ((cards[n - 1]['b'] if n else 0, cards[n]['a'] if n < len(cards) else len(s), cards[n - 1] if n else None) for n in range(len(cards) + 1)):
        for i, t in enumerate(s[a:b], a):   # numbers that belong to no game here belong to another one
            if not goal(s[:i]) and (t.kind == 'N' and sum(x.kind == 'N' and x.line == t.line for x in s[a:b]) < 3 or t.kind == 'P') and (not c or c['points']): t.kind = 'F'
    kinds = ''.join(t.kind for t in s)
    gaps = [s[(cards[n - 1]['b'] if n else 0):(cards[n]['a'] if n < len(cards) else len(s))] for n in range(len(cards) + 1)]
    cut = lambda g, i: g[i + 1:]
    if 'X' in (k := ''.join(t.kind for t in gaps[0])): gaps[0] = cut(gaps[0], k.rindex('X'))
    tail = ''.join(t.kind for t in gaps[-1]); rest = gaps[-1]
    if 'X' in tail: gaps[-1] = rest[:tail.index('X')]
    lone = lambda g: [t for i, t in enumerate(g) if t.kind == 'D' and t.whole and not any(x.kind == 'H' for x in g[max(0, i - 1):i + 2])]   # a day that stands alone: over a list of games, or in a card
    after_b = lambda g: g[max((i for i, t in enumerate(g) if t.kind == 'B'), default=-1) + 1:]
    foreign = lambda g: any(t.kind == 'F' for t in after_b(g))
    before_b = lambda g: g[:next((i for i, t in enumerate(g) if t.kind in 'BF'), len(g))]
    tells = lambda g, last: [t for t in (before_b(g) if last else after_b(g)) if t.kind in 'SH']
    side = 'head' if tells(gaps[0], False) and not tells(gaps[-1], True) else 'foot' if tells(gaps[-1], True) and not tells(gaps[0], False) else ''
    dayside = 'head' if lone(gaps[0]) and not lone(before_b(gaps[-1])) else 'foot' if lone(before_b(gaps[-1])) and not lone(gaps[0]) else ''
    every = lambda g: [t for t in g if t.kind == 'D' and t.whole]   # also a day beside a time
    if len(cards) > 1 and every(gaps[0]) and not every(before_b(gaps[-1])): dayside, lone = 'head', every   # the page begins with a day and does not end with one: each stands over its games
    under = len(cards) > 1 and not every(gaps[0]) and not any(t.kind == 'D' and t.head for g in gaps for t in g) and all(every(before_b(g)) for g in gaps[1:])   # and here each stands below its game
    day, state, res = None, None, []
    for n, c in enumerate(cards):
        g0, g1 = gaps[n], gaps[n + 1]; own, unsure = list(c['marks']), []
        for t in g0:   # headings hold for all that follows
            if t.kind == 'B' and t.head: state = None
            if t.kind == 'D' and (t.head or dayside == 'head' and t in lone(g0)): day = t
            if t.kind == 'S' and t.head: state = t
        pick = lambda g: [t for t in g if t.kind in 'SDH' and not t.head and not (t.kind == 'D' and (dayside == 'head' and t in lone(g) or under and t.whole))]
        split0, split1 = any(t.kind == 'B' for t in g0), any(t.kind == 'B' for t in g1)
        above, below = pick(after_b(g0)) if split0 else pick(g0), pick(before_b(g1)); doubt = foreign(g0); alone = len(cards) == 1 and not (any(t.kind == 'S' for t in above) and any(t.kind == 'S' for t in below))   # one game on the page: what stands above and below it is its own
        if doubt: unsure += above
        elif split0 or side == 'head' or n == 0 and (not below or alone): own += above
        elif side != 'foot': unsure += above
        if split1 or side == 'foot' or n == len(cards) - 1 and (alone or not (above and side != 'foot')): own += below
        elif side != 'head': unsure += below
        if under: own += every(before_b(g1))[:1]
        if not own and not unsure and state: own = [state]
        after = g1 if n < len(cards) - 1 else rest; ends = next((i for i, t in enumerate(after) if t.kind == 'F'), len(after)); goals = [t for t in after[:ends] if t.kind == 'C']; cut_off = ends < len(after) and after[ends].value != 'row' and any(t.kind == 'C' for t in after[ends:]); first = next((t for t, then in zip(g1, [*g1[1:], None]) if t.kind not in 'SDH' and not (then and then.kind == 'N')), None); first = first if first in before_b(g1) else None; told_ = [t for t in c['marks'] if t.kind in 'PC']
        game = _game(lines, dict(c, doubt=doubt or not all(any(t.kind == 'S' for t in x) for x in (above, below)), cut=cut_off, page=page), own, unsure, day, now, zone, goals, first if first and first.kind in 'PC' else None, told_, s)
        res.append(game)
    return res


def _turned(c, p): return c['points'] if c['points'] is None or c['pair'][0] & p['pair'][0] else c['points'][::-1]


def _others(s, loose):
    """Names of teams that nobody here knows: taken as the other side of a team only where the page leaves no doubt, in a block of exactly two between two borders. loose: a team of the question is itself not known here."""
    k = ''.join(t.kind for t in s)
    for m in re.finditer(r'(?:^|(?<=[SDHBXF]))(?=(TNuN|uNTN|TNNu|uNNT|TPu|uPT|TCu|uCT|Tu|uT)(?:[SDHBXF]|$))', k):
        if loose or all(_open(t.value) for t in s[m.start(1):m.end(1)] if t.kind == 'T'):
            for t in s[m.start(1):m.end(1)]:
                if t.kind == 'u': t.kind = 'T'


def _names_after(lines, n):
    """Whether a word stands over or before a list of people: “Suspended: J. Smith”, or their names in the next line."""
    after = next((t for l in lines[n + 1:n + 3] if (t := _prepare(l)[0])), ''); f = fold(after)
    return bool(re.search(r':\s*[^\W\d]', _prepare(lines[n])[0]) if n < len(lines) else False) or bool(_name(after)) and not {*re.findall(r'\w+', f)} & NOISE and not _KNOWN.search(f) and not DATE.search(f) and not any(p.match(f) for _, p in STATES)


def _told(marks, lines=()):
    """One state from the marks of one card: (state, whether they contradict each other). lines: the page."""
    st = [t.value for t in marks if t.kind == 'S']; notes = [x['note'] for x in st if x['note']]; st = [x for x in st if not x.get('extra')] or st
    if not st: return None, False
    kinds = {x['kind'] for x in st}
    for k in ('off', 'final', 'half', 'live'):
        if k in kinds: break
    odd = len({x['kind'] for x in st if x['kind'] != 'live' or x['period'] or x['clock']}) > 1   # “Live” alone is often only a word of the page
    if odd and k == 'off' and kinds <= {'off', 'half', 'live'} and len({(x['kind'], x['period'], x['clock']) for x in st if x['kind'] != 'off'}) == 1:   # “Suspended Q2”: it was stopped there. That is one state, unless the word heads a list of players
        off, at = [t for t in marks if t.kind == 'S' and t.value['kind'] == 'off'], {t.line for t in marks if t.kind == 'S' and t.value['kind'] in ('half', 'live')}
        odd = not all(re.match(r'suspended|abandoned|(?:rain |weather )?delay|unterbrochen|abgebrochen', t.value['words']) and (t.line in at or at & {t.line - 1, t.line + 1} and not _names_after(lines, t.line)) for t in off)
    of = [x for x in st if x['kind'] == k]
    if k != 'live': return dict(of[0], note=', '.join(dict.fromkeys(notes))), odd
    full = [x for x in of if x['clock']]; part = [x for x in of if x['period'] and not x['clock']]
    if len({(x['order'], x['clock']) for x in full}) > 1: odd = True
    if full: return full[0], odd
    if part:   # “3rd Quarter” and, beside it, “5:21”
        i = next(i for i, t in enumerate(marks) if t.kind == 'S' and t.value is part[0])
        near = [t for t in marks[max(0, i - 1):i + 2] if t.kind == 'H' and not t.value[3] and t.value[0] <= 20 * 60]
        if len(near) == 1: c = near[0].value[2]; near[0].used = True; return dict(part[0], clock=c, order=(part[0]['order'][0], -_seconds(c))), odd
        return part[0], odd
    return of[0], odd


def _soon(lines, head, s, day, league, now):
    """Whether the day over a finished game is only that of today, as many sites print it at the top: at this hour no game of that day can be over where it is played, or there are other words between that line and the first game, and it is not evening there."""
    club = league in CLUBS; there = now.astimezone(datetime.timezone.utc) + datetime.timedelta(hours=1 if club else -5)
    if day != there.date(): return day > there.date()
    first = min((t.line for t in s if t.kind == 'T' and t.line is not None and t.line > (head.line or 0)), default=None); between = [t for l in lines[head.line + 1:first] for t in [fold(_prepare(l)[0]).strip()] if t] if first is not None and head.line is not None else []
    return there.hour < ((17 if club else 21) if any(t not in map(fold, LEAGUES.values()) and not DATE.search(t) and not TIME.search(t) and not any(p.fullmatch(t) for _, p in STATES) for t in between) else 13 if club else 12)


def _game(lines, c, own, unsure, head, now, zone, goals, first, inside, s):
    today = now.date(); st, odd = _told(own, lines); missing = []; written, said = c['page']; near = min(written or today, today)
    if not st and unsure and any(t.kind == 'S' for t in unsure):
        a, o = _told(unsure, lines); every = {(t.value['kind'], t.value['clock'], t.value['period']) for t in unsure if t.kind == 'S'}
        if len(every) == 1 and not o and not c['doubt']: st = a   # the page says the same above and below
        else: missing.append('which state belongs to this game')
    points, used = c['points'], [t for t in s[c['a']:c['b']]]
    if not st and any(getattr(t, 'letter', '') and t.value[0] != t.value[1] for t in [*used, *inside, *goals, *([first] if first else [])] if t.kind in 'PC'): st = dict(kind='final', order=None, period='', clock='', note='', words='')   # “W 110-104” is said of a game that is over
    if points is None and c['how'] == 'names':
        cs = goals if goals else [first] if first and st else [t for t in inside if t.kind in 'PC'][:1] if st else []
        run = [t.value for t in cs]
        if run and not c['cut'] and all(a[0] <= b[0] and a[1] <= b[1] for a, b in zip(run, run[1:])): points = run[-1]; used.append(cs[-1])   # one line for each goal: the last one counts
        elif run: missing.append('which of its scores is the last one')
    if points and (t := next((t for t in used if getattr(t, 'letter', '') and sorted(t.value) == sorted(points)), None)) and points[0] != points[1]:
        sides = [bool(t.whose & p) for p in c['pair']]   # the letter is that of the team of the page. Whose page it is not said, nobody can tell who won
        if sum(sides) == 1: points = tuple(sorted(points, reverse=(_LETTERS[t.letter] == 'w') == sides[0]))
        else: points = None; missing.append('who won: beside the points it only has the letter %s' % t.letter[0].upper())
    if c['bad']: missing.append('which number is the total')
    times = [t for t in own if t.kind == 'H' and not getattr(t, 'used', False)]; days = [t for t in own if t.kind == 'D'] or ([head] if head else [])
    kind = st['kind'] if st else ''; leagues = {TEAM[i][1] for p in c['pair'] for i in p if i in TEAM}; league = leagues.pop() if len(leagues) == 1 else ''
    ahead = not points and kind in ('', 'live') and not (st and st['clock'])   # “Live” beside a game without points is a word of the page
    resolved = {_day(t.value, near, ahead) for t in days}; hung = bool(head) and days == [head]
    day = next(iter(resolved)) if len(resolved) == 1 else None; its = c.get('day')
    if its and not day and (not resolved or its in resolved) or its and hung and day != its and kind == 'final' and c['box'] is not None: used.append(_Tok('D', next((n for n, l in enumerate(lines) if any(_date(m, near) == its for m in DATE.finditer(fold(l)))), None), its)); day, hung = its, False   # the title or the address names the day of this game
    elif len(resolved) > 1 or its and hung and day != its and not head.head: missing.append('its day'); day = None
    minute, z, words, _ = times[0].value if len(times) and len({t.value[0] for t in times}) == 1 else (None, '', '', False)
    at = zoned(day, minute, z or zone, now) if day and minute is not None else None
    if not kind and points and c.get('box') and its and day == its and day < today and not _now(day, now, league): kind = 'final'   # the page of the figures of a game that was played on a day before
    if not kind and not points and (not goals and not first or at and at > now or day and day > today): kind = 'soon' if times or days else ''
    if kind == 'live' and not points and st['clock'] == '' and times: kind = 'soon'
    if c['loose']: missing.append('which of its teams play each other')
    if not c['sure']: missing.append('which league this game belongs to')   # only the names of towns, on a page that does not say its league
    if odd: missing.append('one state: it shows two')
    if not kind and c['how'] == 'names' and not points and (goals or first): missing.append('whether it is over'); kind = 'unknown'
    if kind in ('final', 'half', 'live') and points is None and 'which number is the total' not in missing and not any(m.startswith('who won') for m in missing): missing.append('the points')
    if kind == 'live' and not (st['order'] and st['order'][1] is not None): missing.append('how far the game is')
    if kind == 'final' and not day and 'its day' not in missing: missing.append('its day')
    if not kind: missing.append('whether it is over') if points else missing.append('its state')
    if kind in ('live', 'half') and 'its day' not in missing:   # a page can be old and still show a game that runs
        own_ = day
        if not day and written: day = written
        if not day: missing.append('its day')
        elif not _now(day, now, league) or (hung or not own_) and written and not _now(written, now, league): day = min(day, written or day); missing.append('a state of now: it still shows a running game %s' % ('of %s' % _named(day, today) if day != today else 'at an hour when none is played there'))
        elif not own_ and said: used.append(_Tok('D', next(n for n, l in enumerate(lines) if _prepare(l)[0] == said), day))
    if kind == 'final' and league == 'nba' and points and max(points) < 50: missing.append('which number is the total')   # the games won in a series, or the points of a quarter
    if kind == 'final' and hung and day and written and day > written + datetime.timedelta(1): day = None; missing.append('its day')   # the day at the top of the page is that of today
    if kind == 'final' and hung and day and _soon(lines, head, s, day, league, now): day = None; missing.append('its day')
    from_ = ''
    if kind == 'final' and missing == ['its day'] and said and written <= today: from_ = written.isoformat(); used.append(_Tok('D', next(n for n, l in enumerate(lines) if _prepare(l)[0] == said), written))   # not the day of the game, but it cannot be much later
    if kind == 'soon' and (not day and written and written < _span(now)[0] or day and day < min(today, _span(now)[0]) or at and at < now - datetime.timedelta(minutes=20)): missing.append('a state of now: it names a time for this game, that time is over, and it shows no result that can be read for sure')
    if kind == 'final' and day and day > _span(now)[1]: missing.append('a day that can be: it shows a finished game of %s' % _named(day, today))
    marks = [t for t in own if t.kind in 'SDH'] + ([head] if head and not any(t.kind == 'D' for t in own) else [])
    at_lines = sorted({t.line for t in [*used, *marks] if t.kind != 'B' and t.line is not None} | {t.last for t in [*used, *marks] if hasattr(t, 'last')})
    names = [TEAM[next(iter(p))][0] if len(p) == 1 and next(iter(p)) in TEAM else w for p, w in zip(c['pair'], c['words'])]
    return dict(early=c.get('early', False), to=(st or {}).get('to', ''), dated=bool(days) or bool(its), of='', aside=c['aside'], block=list(c['lines']), teams=names, ids=[sorted(p) for p in c['pair']], league=league, points=list(points) if points else None, home=c['home'], state={'soon': 'not begun', 'half': 'half-time', 'off': 'off', 'unknown': ''}.get(kind, kind), period=(st or {}).get('period', ''), clock=(st or {}).get('clock', '').strip('-'),
                order=(st or {}).get('order'), note=(st or {}).get('note', '') or (st['words'] if kind == 'off' else ''), day=day.isoformat() if day else '', page=from_, starts=words, at=at.isoformat() if at else '', missing=list(dict.fromkeys(missing)), quotes=_quotes(lines, at_lines))


_SEASON = re.compile(r'(?<!\d)20(\d\d)\s?[-/–]\s?(?:20)?(\d\d)(?![\d/-])')
_NUMBER_DAY = re.compile(r'(?P<m>1[0-2]|0?[1-9])/(?P<d>[0-3]?\d)(?:/(?P<y>(?:20)?\d\d))?(?![\d/])')
_RESULT = re.compile(r'(?:\W*\d{1,2}-\d{1,2}(?:-\d{1,2})?)?\W*(?<!\w)(?P<r>won|win|lost|loss|w|l|t|d|s|u|n)(?![a-z])\W{0,4}(?P<x>\d{1,3})\s?[-–:]\s?(?P<y>\d{1,3})(?![-:]?\d)(?:\W{0,4}(?P<o>\d?ot|so|aet|n\. ?v\.)\b)?')
_CLUB = r'(?:(?:the|1\. ?fc|fc|sc|sv|vfb|vfl|tsg|afc|rb|cf)\b\W*)*'


_PAUSE = re.compile(r'\W*(?:half[ -]?time|ht|halbzeit(?:stand)?|(?:zur )?pause)\W*\(?\d{1,3}\s?[-:–]\s?\d{1,3}\)?')
_ITS = re.compile(r'\b(?:last|recent|latest|results?|schedule|form|games|matches|log|letzte\w*|spiele|ergebnisse|spielplan)\b')   # words beside a team over a list of its games
_PIECE = re.compile(r'\b(?:(?:first|second|1st|2nd|erste|zweite) (?:half|quarter|period|halbzeit)|half-?time|quarters?|innings?|halbzeit(?:en)?|series|playoff history|against the spread|ats|over[ /]?under|betting)\b')   # lists of something else than whole games


def _begins(line, near, season):
    """The day with which a line begins, as a list of games by day has it: (day, whether its year is sure, the rest of the line), or None. “Wed, Dec 30”, “Wed 12/30”, “Sa., 19.12.2026”, “30 DEC FT”. A day of the week has to fit; it tells the year where the page does not."""
    t = _prepare(line)[0]; f = fold(t)
    if len(t) > 160 or not (f[:1].isalnum()): return None
    w = re.match(r'(%s)\b\.?,?\s+(?=\w)' % _D, f) or re.match(r'(mo|di|mi|do|fr|sa|so)\b\.?,?\s+(?=\d)', f); at = w.end() if w else 0; week = DAYS.get(w[1], 'modimidofrsaso'.index(w[1][:2]) // 2 if w[1] not in DAYS else 0) if w else None
    m = DATE.match(f) or w and DATE.match(f, at)
    if m: g = m.groupdict(); year = g['y1'] or g['y2'] or g['y3'] or g['y4']; first = _date(m, near); week = DAYS[g['w1']] if g['w1'] else week
    elif w and (m := _NUMBER_DAY.match(f, at)):
        year = m['y']
        try: first = datetime.date(2000 + int(year) % 100 if year else near.year, int(m['m']), int(m['d']))
        except ValueError: return None
    else: return None
    if not first: return None
    if year: return (first, True, t[m.end():]) if week is None or first.weekday() == week else None
    can = []
    for y in range(near.year - 6, near.year + 2):
        try: d = first.replace(year=y)
        except ValueError: continue
        if (week is None or d.weekday() == week) and (not season or season[0] <= d <= season[1]): can.append(d)
    return (min(can, key=lambda d: abs((d - near).days)), week is not None or bool(season), t[m.end():]) if can else None


_CODES = dict(phx='phoenix', bkn='brooklyn', brk='brooklyn', okc='oklahoma city', wsh='washington', mtl='montreal', nsh='nashville', jax='jacksonville', wpg='winnipeg', cgy='calgary')
def _code(caps, league):
    """The team of a league of the USA for which some capitals stand (HOU, LAL, GSW), or None: its first letters or those of its words, and no other team of that league has them."""
    f = fold(caps); names = {i: fold(n) for i, (n, l) in TEAM.items() if l == league}; one = lambda some: some[0] if len(some) == 1 else None
    return one([i for i, n in names.items() if ''.join(w[0] for w in n.split()) == f]) or one([i for i, n in names.items() if n.startswith(_CODES.get(f, f))])


_BARE = re.compile(r'(?P<label>[a-z][a-z ]{2,24}: ?)?(?:(?P<w>%s)\b\.?,?\s+)?(?P<a>[0-3]?\d)(?:/|(?P<dash>-)(?=\d\d? (?:vs?\b|@|at\b)))(?P<b>[0-3]?\d)(?:/(?P<y>(?:20)?\d\d))?(?![\d/])[^\w@]*' % _D)
_TWO = re.compile(r'[a-z]{2,4} \d{1,3}\W+[a-z]{2,4} \d{1,3}\b')
def _bare(lines, n, near, season, us):
    """A row that begins with a day in numbers alone, “12/30 vs HOU W 106-105”, in the form of _begins(), with a fourth value: whether its day is clear. “7/8 made” is none: the other side has to follow, or two scores. us: a league of the USA, where the month comes first."""
    t = _prepare(lines[n])[0]; f = fold(t); m = _BARE.match(f)
    if not m or len(t) > 160: return None
    rest = f[m.end():]
    for l in lines[n + 1:n + 5]:
        l, head, _ = _prepare(l); l = fold(l)
        if head or _BARE.match(l) or _begins(l, near, season): break
        rest += ' ' + l
    rest = rest.lstrip()
    if not re.match(r'(?:vs?\b\.?|@|(?:at|gegen)\b)\W*[^\W\d]', rest) and not re.match(r'[^\W\d][^\d]{1,24}?\W' + _RESULT.pattern, rest) and not _TWO.match(rest): return None
    a, b = int(m['a']), int(m['b']); can = []
    for month, d in dict.fromkeys([(a, b), (b, a)] if not us else [(a, b)] if a < 13 else [(b, a)]):
        for y in [2000 + int(m['y']) % 100] if m['y'] else range(near.year - 6, near.year + 2):
            try: x = datetime.date(y, month, d)
            except ValueError: continue
            if (not m['w'] or x.weekday() == DAYS[m['w']]) and (m['y'] or not season or season[0] <= x <= season[1]): can.append(x)
    if not can: return None
    clear = (us or a > 12 or b > 12 or a == b) and not m['dash']; past = [x for x in can if x <= near]
    return min(can, key=lambda x: abs((x - near).days)) if clear or not past else max(past), bool(season or m['w'] or m['y']), t[m.end():], bool(clear)


def _list(lines, now, title, url, zone, rx, ids, near, asides, first):
    """The games of a list by day, a block of a few lines for each: that of one team, where only the other side is named (“Wed, Dec 30”, “vs. Houston Rockets”, “W 106-105”), or one with both teams and their points. At least two of them, or it is no list. Each stands there with its own day, so nothing is taken from the line before or after."""
    f = fold(title); heads = [fold(_prepare(l)[0]) for l in lines[:400] if _prepare(l)[1]]; today = now.date(); names = lambda t: [ids(m[0]) for m in rx.finditer(t)]
    s = _SEASON.search(f) or next((m for h in heads[:6] if (m := _SEASON.search(h))), None); season = (datetime.date(2000 + int(s[1]), 7, 1), datetime.date(2000 + int(s[2]), 7, 31)) if s and int(s[2]) == int(s[1]) + 1 else None
    if any(_PIECE.search(h) for h in [f, *heads[:6]]): return []
    def one(found):   # the team of the page: all that is named there is that team
        if not found: return None
        both = frozenset.intersection(*found); return both if both else frozenset()
    its = one(names(f)); its = its if its is not None else next((x for h in heads[:6] if (x := one(names(h))) is not None), None)
    us = next((x for x in [{TEAM[i][1] for i in its if i in TEAM and TEAM[i][1] in US}] if len(x) == 1), {''}).pop() if its else ''
    starts = [(n, (*b, True)[:4]) for n, l in enumerate(lines[:4000]) if (b := _begins(l, near, season) or its and _bare(lines, n, near, season, us))]
    if len(starts) < 2 or not starts[-1][1][2].strip() and not any(_prepare(l)[0].strip() for l in lines[starts[-1][0] + 1:starts[-1][0] + 4]) and any(rx.search(fold(l)) for l in lines[max(0, starts[0][0] - 5):starts[0][0]] if not _prepare(l)[1]): return []   # or each day stands below its game
    own, both, named, lost, seen = [], [], 0, [], 0
    def team(t, at):
        """A team that begins here: (ids, its words, where it ends)."""
        at += re.match(r'\W*' + _CLUB, t[at:]).end(); return (ids(m[0]), m[0], m.end()) if (m := rx.match(t, at)) else None
    for (n, (day, sure, rest, clear)), after in zip(starts, [*(n for n, _ in starts[1:]), len(lines)]):
        for l in lines[max(seen, n - 12):n]:   # “Rockets last five”: the list below is that of another team
            if 1 < len(l.split()) < 9 and not _begins(l, near, season) and _ITS.search(h := fold(_prepare(l)[0])) and (x := one(names(h))): its = x
        seen = n; parts, last = [' '.join(rest.split())] * bool(rest.strip()), [n] * bool(rest.strip())
        for i in range(n + 1, min(after, n + 12)):
            t, head, new = _prepare(lines[i])
            if head: break
            if t: parts.append(' '.join(t.split())); last.append(i)
        raw = ' '.join(parts); t = fold(raw); t = re.sub(r'\([^()]*\)', lambda m: ' ' * len(m[0]), t); at = re.match(r'[^\w@]*', t).end(); clock = None
        if len(t) != len(raw): continue
        if (m := TIME.match(t, at)) and _clock(m): clock, at = m, m.end() + re.match(r'[^\w@]*', t[m.end():]).end()
        upto = lambda end: next((k for k, x in zip(last, itertools.accumulate(len(p) + 1 for p in parts)) if x > end), n)   # the last line that was used
        m = re.match(r'(?:vs?|at|gegen)\b\.?|@', t[at:]) if its else None; lost.append((day, n, last[-1] if last else n, raw, its))
        if not clear: continue
        if m or its and (o := team(t, at)) and not o[0] & its and (_RESULT.match(t, o[2]) or TIME.match(t, o[2] + re.match(r'\W*', t[o[2]:]).end())):   # a home game often stands there without “vs.”
            joined = m[0] if m else ''; o = team(t, at + len(joined))
            if not o and us and (c := re.match(r'\W*([A-Z]{2,4})(?![\w.])', raw[at + len(joined):])) and (i := _code(c[1], us)): o = frozenset([i]), fold(c[1]), at + len(joined) + c.end()   # “vs HOU”
            if not o and _open(its) and (u := re.match(r"\W*([^\W\d][^\d@|]{1,40}?)(?=\s+(?:(?:won|win|lost|loss|w|l|t|d|s|u|n)\W{0,4})?\d|\s*$)", t[at + len(joined):])) and _name(raw[at + len(joined) + u.start(1):at + len(joined) + u.end(1)]): o = frozenset([raw[at + len(joined) + u.start(1):at + len(joined) + u.end(1)]]), u[1], at + len(joined) + u.end(1)   # a club from a league that is not in this list
            pair = o and _same(its, o[0])
            if not pair: named += 1; continue
            if pair[0] == pair[1]: return []   # the list is not that of this team
            named += 1
            away = joined.startswith(('at', '@')); state, points, note, stop, starts_ = '', None, '', o[2], ''
            if r := _RESULT.match(t, o[2]):
                x, y = int(r['x']), int(r['y']); lo, hi = sorted((x, y)); k = {'w': 'w', 's': 'w', 'l': 'l', 'n': 'l'}.get(r['r'][0], 'd')
                if (k == 'd') != (lo == hi): continue
                if 'nba' in {TEAM[i][1] for i in pair[1] if i in TEAM} and hi < 60: return []   # games won in a series, or a part of a game
                points, state, stop = (hi, lo) if k == 'w' else (lo, hi), 'final', r.end(); note = {'': '', 's': 'after a shootout'}.get((r['o'] or '')[:1], 'after extra time' if r['o'] and re.search('aet|v', r['o']) else 'after overtime')
            elif (r := re.match(r'(?:\W*\d{1,2}-\d{1,2}(?:-\d{1,2})?)?\W*(%s)(?!\w)' % '|'.join(p for p in _OFF.values()), t[o[2]:])): state, stop, note = 'off', o[2] + r.end(), next(k for k, p in _CALLED if p.search(r[1]))
            elif c := clock or TIME.match(t, o[2] + re.match(r'\W*', t[o[2]:]).end()): state, clock, stop = 'not begun', c, max(o[2], c.end())
            if state in ('', 'not begun') and day < now.date() and sure and not _now(day, now, next((TEAM[i][1] for i in pair[1] if i in TEAM), '')): state, stop = 'final', o[2]   # it is over, but how it ended is not said in a way that can be read
            if state: own.append((n, upto(stop), day, sure, pair, [TEAM[next(iter(pair[0]))][0] if len(pair[0]) == 1 and next(iter(pair[0])) in TEAM else title, raw[t.rfind(o[1], 0, o[2]):o[2]]], points, 1 if away else 0 if joined else None, state, note, clock)); lost.pop()
            continue
        m = re.match(r'(ft|aet|final|n\. ?v\.|beendet|full[- ]time)\b\W*', t[at:]); at += m.end() if m else 0
        if m and len(parts) == 1 and (r := re.match(r'([^\d:|]{2,40}?)\s+(\d{1,2})(?:\s?[-:–]\s?|\s+)(\d{1,2})\s+([^\d:|]{2,40})$', raw[at:])):   # “FT Real Madrid 2 0 Arsenal”
            side = [(k[0] if (k := team(t, at + r.start(i))) and k[2] == at + r.end(i) else frozenset([r[i]]) if _name(r[i]) else None) for i in (1, 4)]
            if all(side) and any(i in TEAM for x in side for i in x) and all(_open(x) for x in side) and (pair := _same(*side)) and pair[0] != pair[1]: both.append((n, n, day, sure, pair, [r[1], r[4]], (int(r[2]), int(r[3])), None, 'final', '', None)); lost.pop(); continue
        if not (a := team(t, at)): continue
        r = re.match(r'\W*(\d{1,3})(?:\s?[-–:]\s?|\s+)(\d{1,3})(?=\s)', t[a[2]:]); b = team(t, a[2] + (r.end() if r else re.match(r'\W*(?:(?:vs?|gegen|at|@)(?!\w))?', t[a[2]:]).end()))
        if not b or not (pair := _same(a[0], b[0])) or pair[0] == pair[1]: continue
        stop = b[2]; from_ = a[2] if r else b[2]; skip = lambda i: i + re.match(r'\W*', t[i:]).end()
        if not r and (r := re.match(r'\W*(\d{1,3})\s?[-–:]\s?(\d{1,3})(?![\d:]|\s?(?:uhr|am|pm)\b)', t[b[2]:])): stop = b[2] + r.end()
        over = m or re.match(r'\W*(?:\(?\d+[-:]\d+\)?\W*)?(?:ft|aet|final|beendet|endstand)\b', t[stop:]); other = not over and next((p for k, p in STATES if k != 'final' and p.match(t, stop + re.match(r'\W*', t[stop:]).end())), None)
        hour = clock or TIME.match(t, skip(b[2]))
        if r and re.fullmatch(r'\W*(?:[01]?\d|2[0-3]):[0-5]\d', r[0]) and not (over and not _open([*pair[0], *pair[1]])): r, hour, stop = None, TIME.match(t, skip(from_)), b[2]   # “17:30” is a time of day, unless the game is over and not one with goals
        if not r and hour and _clock(hour) and not over and not other:
            rest = max(b[2], hour.end())
            if not PAIR.search(t, rest) and not any(p.match(t, skip(rest)) for _, p in STATES): both.append((n, upto(rest), day, sure, pair, [raw[t.rfind(x[1], 0, x[2]):x[2]] for x in (a, b)], None, None, 'not begun', '', hour)); lost.pop()
            continue
        if not r or other or not over and _now(day, now): continue   # who plays today can still be playing: that needs its state
        both.append((n, upto(stop), day, sure, pair, [raw[t.rfind(x[1], 0, x[2]):x[2]] for x in (a, b)], (int(r[1]), int(r[2])), None, 'final', '', None)); lost.pop()
    rows = [*(own if named > 1 else []), *(both if len(both) > 1 else [])]; out = []
    if any(x[8] == 'final' and x[2] > _span(now)[1] and x[3] for x in rows): return [] if not rows else [dict(_entry(lines, x, now, zone, near), aside='predicted') for x in rows]   # results of days to come are guesses, and so are those beside them
    done = lambda i: max((x[2] for x in rows if x[8] == 'final' and i & (x[4][0] | x[4][1])), default=None)   # a row that could not be read hides that the newest one that could is not the last
    for day, n, end, raw, its in lost:
        if its and (d := done(its)) and d < day <= today and len(raw.split()) < 14 and (_RESULT.search(f := fold(raw)) or _TWO.match(f) or re.search(r'\W[wl]$', f) or not _now(day, now) and re.match(r'\W*(?:(?:vs?|at|gegen)\b|@)', f)) and not any(x[2] == day for x in rows): rows.append((n, end, day, True, (its, frozenset(['?'])), [title, ' '.join(raw.split()[:6])], None, None, 'final', '', None))
    for x in rows:
        if x[8] == 'final' and x[2] > _span(now)[1]:   # no year on the page: the last one that is over
            try: x = (*x[:2], x[2].replace(year=x[2].year - 1), *x[3:])
            except ValueError: continue
        out.append(dict(_entry(lines, x, now, zone, near), aside=asides[x[0]] or first, of=sorted(x[4][0]) if x in own else ''))
    return out


def _entry(lines, x, now, zone, near):
    """One line of such a list, in the form of _game()."""
    n, last, day, _, pair, words, points, home, state, note, clock = x; leagues = {TEAM[i][1] for p in pair for i in p if i in TEAM}; missing = []; at = None
    if clock: minute, z = _clock(clock); at = zoned(day, minute, z or zone, now)
    if state == 'not begun' and (at < now if at else day < now.date()): missing.append('a state of now: it names a time for this game, that time is over, and it shows no result that can be read for sure')
    names = [TEAM[next(iter(p))][0] if len(p) == 1 and next(iter(p)) in TEAM else w for p, w in zip(pair, words)]
    if state == 'final' and not points: missing.append('the points')
    return dict(early=False, to='', dated=True, of='', aside='', block=[n, last], teams=names, ids=[sorted(p) for p in pair], league=leagues.pop() if len(leagues) == 1 else '', points=list(points) if points else None, home=home, state=state, period='', clock='', order=None, note=note, day=day.isoformat(), page='', starts=clock[0].strip() if clock and state == 'not begun' else '', at=at.isoformat() if at and state == 'not begun' else '', missing=missing, quotes=_quotes(lines, list(range(n, last + 1))))


def _span(now):
    """The first and the last day that is today somewhere on earth: a page names the day of the place of the game."""
    u = now.astimezone(datetime.timezone.utc); return (u - datetime.timedelta(hours=11)).date(), (u + datetime.timedelta(hours=14)).date()


def _now(day, now, league=''):
    """Whether a game of this day can be running now. One that began late goes on after midnight, until four by the clock of its place at the latest."""
    a, b = _span(now); u = now.astimezone(datetime.timezone.utc)
    return ((u - datetime.timedelta(hours=11 + 4)) if league not in LEAGUES else u - datetime.timedelta(hours=8 + 4) if league in US else u - datetime.timedelta(hours=3)).date() <= day <= b


def _day(v, today, ahead):
    """A day as the page means it: a weekday is the next one for a game to come, and the last one for a game that was."""
    if isinstance(v, datetime.date): return v
    return today + datetime.timedelta((v - today.weekday()) % 7) if ahead else today - datetime.timedelta((today.weekday() - v) % 7)


_GDAYS, _GMONTHS = 'Montag Dienstag Mittwoch Donnerstag Freitag Samstag Sonntag'.split(), 'Januar Februar März April Mai Juni Juli August September Oktober November Dezember'.split()


def _named(day, today, de=False):
    near = (day - today).days
    if de: return {0: 'heute', -1: 'gestern', 1: 'morgen'}.get(near) or 'am %s, %d. %s' % (_GDAYS[day.weekday()], day.day, _GMONTHS[day.month - 1]) + (' %d' % day.year if day.year != today.year else '')
    return {0: 'today', -1: 'yesterday', 1: 'tomorrow'}.get(near) or day.strftime('%A, %B ') + '%d' % day.day + (', %d' % day.year if day.year != today.year else '')


_GERMAN = [(re.compile(p), g) for p, g in (   # what _state(), _part() and _game() say, in German
    (r'(\d)(?:st|nd|rd|th) quarter', r'\1. Viertel'), (r'(\d)(?:st|nd|rd|th) half', r'\1. Halbzeit'), (r'(\d)(?:st|nd|rd|th) period', r'\1. Abschnitt'), (r'overtime (\d)', r'\1. Verlängerung'), (r'after (?:overtime|extra time)', 'nach Verlängerung'), (r'overtime|extra time', 'Verlängerung'), (r'minute ([\d+]+)', r'\1. Minute'),
    (r'after a shootout', 'nach Penaltyschießen'), (r'^(.+) won (\d+) to (\d+) on penalties', r'\1 gewann \2 zu \3 im Elfmeterschießen'), (r'^(.+) won on penalties', r'\1 gewann im Elfmeterschießen'), (r'(\d+) to (\d+) on penalties', r'\1 zu \2 im Elfmeterschießen'), (r'after (\d+) innings', r'nach \1 Innings'), (r'^postponed|^ppd\.?', 'verschoben'), (r'^cancell?ed|^called off', 'abgesagt'), (r'^suspended', 'unterbrochen'), (r'^abandoned', 'abgebrochen'), (r'^(?:rain |weather )?delay(?:ed)?', 'verzögert'),
    (r'^final$', 'beendet'), (r'^half-time$', 'Halbzeit'), (r'^not begun$', 'noch nicht begonnen'), (r'^live$', 'läuft'),
    (r'^its day$', 'den Tag'), (r'^the points$', 'den Spielstand'), (r'^who won the shoot-out$', 'wer das Elfmeterschießen gewonnen hat'), (r'^decided (?:(\d+) to (\d+) )?on penalties$', 'im Elfmeterschießen entschieden'), (r'^how far the game is$', 'wie weit das Spiel ist'), (r'^whether it is over$', 'ob es vorbei ist'), (r'^who won: beside the points it only has the letter (\w)$', r'wer gewonnen hat: neben den Punkten steht nur der Buchstabe \1'), (r'^whether “(.+)” is (.+) or another team of that name$', r'ob mit „\1“ \2 oder eine andere Mannschaft dieses Namens gemeint ist'), (r'^its state$', 'ob es läuft oder vorbei ist'), (r'^which number is the total$', 'welche Zahl die Summe ist'), (r'^which state belongs to this game$', 'welcher Stand zu diesem Spiel gehört'), (r'^which of its scores is the last one$', 'welcher Spielstand der letzte ist'),
    (r'^which of its teams play each other$', 'wer gegen wen spielt'), (r'^which league this game belongs to$', 'zu welcher Liga das Spiel gehört'), (r'^one state: it shows two$', 'einen eindeutigen Stand, sondern zwei'), (r'^a state of now: it still shows a running game.*', 'einen Stand von jetzt: das Spiel, das dort noch läuft, muss schon vorbei sein'), (r'^a state of now.*', 'einen Stand von jetzt: das Spiel hätte schon beginnen müssen'), (r'^a day that can be.*', 'einen Tag, der stimmen kann'))]


def _de(text, de=True):
    for p, g in _GERMAN if de else (): text = p.sub(g, text)
    return text


def _quotes(lines, at):
    """The words this stands on: the block itself if it is short, else its lines one by one. Each of them stands in the text as it is."""
    flat = lambda t: ' '.join(str(t).split())
    if at and at[-1] - at[0] < 25 and len(block := flat(' '.join(lines[at[0]:at[-1] + 1]))) <= 380: return [block]
    return [flat(lines[n])[:300] for n in at if flat(lines[n]).strip('-# ')][:24]


# ---- the answer to “who is winning”
def _newer(a, b):
    """Of two states of one game: 'same', 'a' or 'b' for the one that is further on, 'clash' if they cannot both be true."""
    rank = {'not begun': 0, 'live': 1, 'half-time': 1, 'final': 2, 'off': 0}; pa, pb = a['points'], _order(b, a)
    if a['state'] == b['state'] != 'live' and pa == pb: return 'same'
    if 'off' in (a['state'], b['state']):
        off, rest, name = (a, b, 'ba') if a['state'] == 'off' else (b, a, 'ab')
        if rest['state'] == 'not begun': return name[1]   # a page that still shows the time is behind
        if rest['state'] == 'final' and re.match(r'(?:rain |weather )?delay|suspended|unterbrochen', off['note']): return name[0]   # it went on, and is over
        return 'same' if rest['state'] == 'off' else 'clash'
    ra, rb = rank[a['state']], rank[b['state']]
    if ra == rb == 1 and 'half-time' in (a['state'], b['state']):   # half-time lies after the first half
        h = lambda g: (2 if _parts(g) > 2 else 1, 1e9) if g['state'] == 'half-time' else g['order']
        if not (a['order'] or b['order']) or a['state'] == b['state']: return 'clash'
        live, half = (a, b) if a['state'] == 'live' else (b, a); n, m = live['order']; early = n in (0,) and m <= 46 or n and n <= (2 if _parts(live) > 2 else 1); newest = half if early else live
        return _grown(newest is a, pa, pb)
    if ra == rb == 1:
        if a['order'][0] == b['order'][0] and a['order'] == b['order']: return 'same' if pa == pb else 'clash'
        return _grown(tuple(a['order']) > tuple(b['order']), pa, pb)
    if ra == rb: return 'clash' if ra else 'same'
    return _grown(ra > rb, pa, pb)


def _far(g):
    """How far a game is on a page, to put pages in an order."""
    if g['state'] == 'half-time': return 2, (0, 46.0) if g['league'] in CLUBS else (_parts(g) // 2, 1e9)
    return {'final': 4, 'off': 3, 'live': 2}.get(g['state'], 1), tuple(x or 0.0 for x in g['order'] or (0, 0.0)) if g['state'] == 'live' else (0, 0.0)


def _parts(g): return 2 if 'half' in g['period'] or g['order'] and g['order'][0] == 0 else 3 if g['league'] == 'nhl' else 4


def _grown(a_newer, pa, pb):
    """Points only become more."""
    new, old = (pa, pb) if a_newer else (pb, pa)
    return ('a' if a_newer else 'b') if old is None or new and all(x >= y for x, y in zip(new, old)) else 'clash'


def _order(g, like): return g['points'] if g['points'] is None or set(g['ids'][0]) & set(like['ids'][0]) else g['points'][::-1]
def _pair(a, b): return any(set(a['ids'][0]) & set(b['ids'][i]) and set(a['ids'][1]) & set(b['ids'][1 - i]) for i in (0, 1))


def alike(a, b):
    """Whether two pages can mean one and the same game: the same teams on the same day, and points that can be those of one game. A day that is only that of the page can be one off after midnight; in baseball the same teams play each other for days."""
    if not _pair(a, b) or not a['points'] or not b['points']: return False
    days = [datetime.date.fromisoformat(g['day']) for g in (a, b) if g['day']]; far = abs((days[0] - days[1]).days) if len(days) > 1 else 0
    return (not far or far == 1 and not (a['dated'] and b['dated']) and 'mlb' not in (a['league'], b['league'])) and _newer(a, b) != 'clash'


def fits(g, want):
    if want == 'next' and g['state'] == 'off': return bool(g['to'])   # the new day of a game that was put off
    return g['state'] != 'not begun' if want == 'past' else g['state'] == 'not begun' if want == 'next' else True   # “did they win” is not answered by the game that comes next


def running(g): return g['state'] in ('live', 'half-time') and not any('of now' in m for m in g['missing'])


def rank(g, want, now):
    """Which of several games a question means: the one with the smallest rank. want: 'past' the last one, 'next' the one to come, '' the one of now. One that runs comes first, unless the last or the next one is asked for; then the newest that is over, or the earliest to come.
    It never depends on which page came first."""
    d = datetime.date.fromisoformat(g['day']) if g['day'] else None; today = _aware(now).date(); gap = abs((d - today).days) if d else 999; run = running(g)
    if want == 'next' and g['state'] == 'off' and g['to']: return 0, abs((datetime.date.fromisoformat(g['to']) - today).days)
    if want == 'next': return (0, gap) if g['state'] == 'not begun' and d and d >= _span(_aware(now))[0] else (1, 0) if g['state'] == 'not begun' else (6, gap)
    if want == 'past': return (1, gap) if g['state'] == 'final' and d else (2, gap) if g['state'] == 'off' and d and d <= today else (3, 0) if g['state'] == 'final' else (4, 0) if run else (6, gap)
    if run and d: return (0, len(g['missing']) > 0)
    return (1, 0) if d == today else (2, gap) if d and d < today or g['state'] == 'final' else (3, gap) if d else (4, 0)


def _meets(g, first, last, now):
    """How well the day of a game fits the days that are asked for: 2, 0, or 1 where it was that day by the clock of the person, far east of the place."""
    if not g['day']: return 0
    d = datetime.date.fromisoformat(g['day'])
    if first <= d <= last or g['at'] and first <= datetime.datetime.fromisoformat(g['at']).date() <= last or running(g) and first <= now.date() <= last: return 2
    east = now.utcoffset().total_seconds() / 3600 - (-5 if g['league'] in US else 1) if g['league'] else 0
    return int(east >= 5 and first <= d + datetime.timedelta(1) <= last)


def _above(lines, g, title, cup):
    """(the number of a game in its series or on its day, the competition) as the page writes them over it; 0 and '' where it does not."""
    a, b = g['block']; nth = 0
    for n in [*range(a, b + 1), *range(a - 1, max(-1, a - 5), -1)]:
        f = fold(_prepare(lines[n])[0])
        if m := re.search(r'^\W*(?:[\w ]{0,20}\W+)?(?:game|spiel) ([1-7])\b(?! ?[-:])|^\W*(?:[\w ]{0,20}\W+)?(first|1st|second|2nd|hin|ruck)(?: leg|spiel)\b', f): nth = int(m[1] or {'f': 1, '1': 1, 'h': 1}.get(m[2][0], 2)); break
        if n < a and (re.fullmatch(r'\W*\d{1,3}\W*', f) or _KNOWN.search(f)): break
    if not cup: return nth, ''
    for n in range(b, max(-1, a - 80), -1):
        l = _prepare(lines[n])[0]
        if len(l.split()) < 9 and (m := CUPS.search(l)): return nth, m[1]
        if len(l.split()) < 5 and league_of(l): return nth, league_of(l)
    return nth, m[1] if (m := CUPS.search(title)) else ''


def score(lines, asked, now, zone='', title='', url='', want='', de=False):
    """What a page says about the game that is asked for. asked: the words of the question, or dict(teams, day, league) as wanted() gives it. zone: that of the times of this page, if it is known and the page does not say it. want: which of several games, see rank().
    Returns dict(state, game, others, why, choices, left, doubt, live):
      found    game is complete: teams, points, state, and what belongs to that state. others: more games of the same team on this page, on other days or on the same one
      unclear  a game of this team stands there, but not all that is needed, or the page contradicts itself. why says it
      which    the words mean several teams, and that changes the answer. choices: their names
      none     nothing about this team
    left: words of the question that the page does not confirm for this game. doubt: a game of theirs that may be running, but the page does not show all of it. de: why is said in German."""
    now = _aware(now); asked = wanted(asked, now) if isinstance(asked, str) else asked; lines = lines.split('\n') if isinstance(lines, str) else list(lines); today = now.date(); say = lambda en, ge: ge if de else en
    date = lambda d: datetime.date.fromisoformat(d) if isinstance(d, str) and d else d; day = date(asked.get('day')); span = [date(d) for d in asked.get('span') or ()] or [day, day] if day or asked.get('span') else None; league = asked.get('league') or ''
    words = [fold(w).strip() for w in asked.get('teams') or () if str(w).strip()]; names = [w for w in asked.get('teams') or () if fold(w).strip() not in FORMS]; every_name = say(' and ', ' und ').join(str(w) for w in asked.get('teams') or ())
    out = lambda state, why='', **k: dict(dict(state=state, game=None, others=[], why=why, choices=[], assumed='', left=[], doubt=None, live=None), **k)
    if not words: return out('none', say('It is not said which team is meant.', 'Es ist nicht gesagt, welche Mannschaft gemeint ist.'))
    want_ = [frozenset(FORMS.get(re.sub(r'[\s-]+', ' ', w)) or FORMS.get(w) or [next(n for n in names if fold(n).strip() == w)]) for w in words]
    if league: want_ = [frozenset(i for i in w if i not in TEAM or TEAM[i][1] == league) or w for w in want_]
    if len(want_) == 2 and (both := _same(*want_)): want_ = list(both)
    every = [g for g in games(lines, now, zone, names, title, url) if all(any(w & set(i) for i in g['ids']) for w in want_) and (len(want_) < 2 or not (want_[0] == want_[1]))]
    mine = aside_of(asked.get('aside') or '')[1]; other = [g for g in every if (k := aside_of(g['aside'])[1] or 'predicted' * bool(g['aside'])) and not (mine and _alike(k, mine)) or not k and mine not in ('', 'predicted')]
    if other and len(other) == len(every):
        g = other[0]
        return out('unclear', say('The page says “%s” beside this game, so it is not sure that it is the one you mean.', 'Die Seite schreibt „%s“ zu diesem Spiel, also ist nicht sicher, dass es das gemeinte ist.') % g['aside'] if g['aside'] else say('The page does not say “%s” beside this game, so it is not sure that it is the one you mean.', 'Die Seite schreibt nicht „%s“ zu diesem Spiel, also ist nicht sicher, dass es das gemeinte ist.') % asked['aside'], game=g)
    every = [g for g in every if g not in other]
    if not every: return out('none', say('This page shows no game of %s in a form that can be read for sure.', 'Diese Seite zeigt kein Spiel von %s, das sicher zu lesen ist.') % every_name)
    cup, nth = asked.get('cup') or '', asked.get('nth') or 0; plain = lambda c: re.sub(r"\W+|play-?offs?$", lambda m: 'playoff' if m[0][0].isalpha() else '', fold(c))
    for g in every:
        g['nth'], g['cup'] = _above(lines, g, title, cup)
        for w in want_:   # “New York” on a page with all games of baseball can be the Mets or the Yankees
            n = next((n for n, i in enumerate(g['ids']) if w & set(i)), None)
            if n is not None and 'which league this game belongs to' not in g['missing'] and any(i in TEAM for i in {*g['ids'][n]} - w) and (it := sorted(TEAM[i][0] for i in w & {*g['ids'][n]} if i in TEAM)): g['missing'] = [*g['missing'], 'whether “%s” is %s or another team of that name' % (g['teams'][n], it[0])]
    # the same game stands on many pages twice, such as in a line at the top: one of them may be older
    kept, clash, lacks = [], [], lambda g: (bool(g['missing']), not g['points'], len(g['missing']))
    for g in every:
        twin = next((k for k in kept if _pair(k, g) and (k['day'] == g['day'] or (not k['day'] or not g['day']) and k['early'] == g['early'] and not _other(k, g, now)) and not (k['nth'] and g['nth'] and k['nth'] != g['nth'])), None)
        if not twin: kept.append(g); continue
        if g['missing'] or twin['missing']:
            if lacks(g) < lacks(twin): kept[kept.index(twin)] = _with(g, twin, now)
            elif not twin['day']: kept[kept.index(twin)] = _with(twin, g, now)
            continue
        v = _newer(twin, g)
        if v == 'clash' and g['league'] == 'mlb' and 'final' in (g['state'], twin['state']) and 'off' not in (g['state'], twin['state']): kept.append(g)   # two games on one day
        elif v == 'clash': clash.append((twin, g))
        elif v == 'b': kept[kept.index(twin)] = _with(g, twin, now)
        elif not twin['day']: kept[kept.index(twin)] = _with(twin, g, now)
    kept.sort(key=lambda g: rank(g, want, now)); chosen = kept; doubt = next((g for g in kept if g['state'] in ('live', 'half-time') and g['missing'] and running(g)), None); live = next((g for g in kept if running(g) and not g['missing']), None)
    if span:
        meets = {id(g): _meets(g, *span, now) for g in kept}
        chosen = next((x for x in ([g for g in kept if meets[id(g)] == n and (fits(g, want) or not strict)] for strict in (True, False) for n in (2, 1)) if x), [])
    if not chosen:
        undated = [g for g in kept if not g['day']]; which = _named(span[0], today, de) if span[0] == span[1] else say('from %s to %s', 'von %s bis %s') % tuple(_named(d, today, de) for d in span)
        return out('unclear' if undated else 'none', say('This page shows no game of %s %s%s.', 'Diese Seite zeigt kein Spiel von %s %s%s.') % (every_name, which if de or ' ' not in which or which[:5] == 'from ' else 'on ' + which, say(', only one without a day', ', nur eines ohne Tag') if undated else ''), others=kept[:4], doubt=doubt, live=live)
    if not span and want != 'next' and chosen[0]['state'] == 'final' and chosen[0]['day'] and chosen[0]['day'] < (today - datetime.timedelta(1)).isoformat() and (newest := next((g for g in kept if g['state'] == 'final' and g['points'] and not g['day'] and not g['early'] and _pair(g, chosen[0])), None)): chosen = [newest]   # it can be the last one, and is not hidden behind an older one
    for asked_, key, says in ((nth, 'nth', lambda g: say('game %d', 'Spiel %d') % g['nth']), (plain(cup), 'cup', lambda g: LEAGUES.get(g['cup'], g['cup']))):
        if not asked_: continue
        same = lambda g: (plain(g['cup']) if key == 'cup' else g['nth']) == asked_
        if any(map(same, chosen)): chosen = [g for g in chosen if same(g)]
        elif known := [g for g in chosen if g[key]]:
            chosen = [g for g in chosen if not g[key]]
            if not chosen: return out('none', say('This page shows %s of %s, not %s.', 'Diese Seite zeigt %s von %s, nicht %s.') % (says(known[0]), every_name, cup if key == 'cup' else say('game %d', 'Spiel %d') % nth), others=kept[:4], doubt=doubt, live=live)
    top = [g for g in chosen if rank(g, want, now) == rank(chosen[0], want, now)]; rest = [g for g in kept if g not in top]; who = lambda g: next(t for t, i in zip(g['teams'], g['ids']) if want_[0] & set(i))
    assumed = ''
    if len({who(g) for g in top}) > 1: return out('which', say('“%s” can mean several teams.', '„%s“ kann mehrere Mannschaften meinen.') % asked['teams'][0], choices=sorted({who(g) for g in top}), others=top[:4])
    if len(want_[0]) > 1 and len({who(g) for g in kept}) > 1: assumed = who(top[0])
    game = top[0]; more = (top[1:] + rest)[:4]; around = fold(' '.join([*map(str, lines[max(0, game['block'][0] - 15):game['block'][1] + 10]), title, re.sub(r'[/._-]', ' ', str(url))]))
    left = [*([say('game %d', 'Spiel %d') % nth] if nth and not game['nth'] else []), *([cup] if cup and plain(game['cup']) != plain(cup) else []), *(b for b in asked.get('beside') or () if not re.search(r'(?<!\w)%s(?!\w)' % re.escape(fold(b)), around))]
    if hit := next((c for c in clash if any(x in top for x in c)), None): return out('unclear', say('This page contradicts itself: %s, and also %s.', 'Diese Seite widerspricht sich: %s, und auch %s.') % (_brief(hit[0], de), _brief(hit[1], de)), game=game, others=more)
    if game['missing']:
        old = say(', so this can be an older game', ', also kann es ein älteres Spiel sein') if game['state'] in ('live', 'half-time') and 'its day' in game['missing'] else ''
        return out('unclear', say('This page does not show %s%s.', 'Diese Seite zeigt nicht %s%s.') % (say(' and ', ' und ').join(_de(m, de) for m in game['missing']), old), game=game, others=more, left=left, doubt=doubt)
    return out('found', game=game, others=more, assumed=assumed, left=left, doubt=doubt, live=live)


def _other(a, b, now):
    """Whether two of the same teams, only one of them with a day, are two games by their points. One that can be running on that day may only have gone on."""
    if not a['points'] or not b['points'] or _order(b, a) == a['points']: return False
    return not _now(datetime.date.fromisoformat(a['day'] or b['day']), now, a['league']) or _newer(a, b) == 'clash'


def _with(g, other, now):
    """The same game: the day from the place that names it. A state of now takes it only if that day is now."""
    if g['day'] or not other['day'] or g['state'] in ('live', 'half-time') and not _now(datetime.date.fromisoformat(other['day']), now, g['league']): return g
    return dict(g, day=other['day'], quotes=g['quotes'] + other['quotes'], missing=[m for m in g['missing'] if m != 'its day'])


def _brief(g, de=False): return ('%s %d, %s %d' % (g['teams'][0], g['points'][0], g['teams'][1], g['points'][1]) if g['points'] else (' und ' if de else ' and ').join(g['teams'])) + (', ' + w if (w := ' '.join(_de(x, de) for x in (g['period'], g['clock']) if x) or _de(g['state'], de)) else '')


def told(v, now, de=False):
    """The answer of score() in a sentence for the person, in English or German. Every figure in it stands on the page."""
    now = _aware(now); g = v['game']; say = lambda en, ge: ge if de else en
    if v['state'] == 'which': return say('Which one do you mean: %s?', 'Welche ist gemeint: %s?') % say(' or ', ' oder ').join(v['choices'])
    if v['state'] == 'none' or not g: return v['why']
    a, b = g['teams']; day = _named(datetime.date.fromisoformat(g['day']), now.date(), de) if g['day'] else ''
    if g['points']:
        x, y = g['points']
        if x < y: a, b, x, y = b, a, y, x
        with_ = say('**%d to %d**', '**%d zu %d**') % (x, y)
    if v['state'] == 'unclear': return v['why'] + (say(' It shows %s.', ' Sie zeigt %s.') % (_brief(g, de) + (', ' + day if day and g['state'] == 'final' else '')) if 'contradicts' not in v['why'] and 'widerspricht' not in v['why'] and g['points'] and not (g['aside'] and (aside_of(g['aside'])[1] or 'predicted') in ('predicted', 'esports')) else '') + (say(' The page itself is from %s.', ' Die Seite selbst ist von %s.') % _named(datetime.date.fromisoformat(g['page']), now.date(), de).removeprefix('am ') if g['page'] else '')
    note = ', ' + _de(g['note'], de) if g['note'] and g['state'] == 'final' else ''; left = {'over': say(', which is over', ', das vorbei ist'), '': ''}.get(g['clock'], say(', %s left', ', noch %s') % g['clock']); how = '%s%s' % (_de(g['period'], de), left)
    if day and any(re.search(r'\(@\w+\)', q) for q in g['quotes']): day = say('reported ', 'gemeldet ') + day   # the date of a post, which can be the day after a late game
    if g['state'] == 'final':
        if x == y and (w := re.fullmatch(r'(.+) won (?:(\d+) to (\d+) )?on penalties', g['note'])):
            won, lost = (a, b) if w[1] == a else (b, a); return say('**%s** won against %s on penalties%s, after **%d to %d**, %s.', '**%s** hat gegen %s im Elfmeterschießen gewonnen%s, nach **%d zu %d**, %s.') % (won, lost, say(', %s to %s', ', %s zu %s') % (w[2], w[3]) if w[2] else '', x, y, day)
        if x == y: return say('%s and %s ended level, %s%s, %s.', '%s gegen %s endete unentschieden, %s%s, %s.') % (a, b, with_, note, day)
        return say('**%s** won against %s, %s%s, %s.', '**%s** hat gegen %s gewonnen, %s%s, %s.') % (a, b, with_, note, day)
    if g['state'] == 'half-time':
        if x == y: return say('%s and %s are level at half-time, %s.', '%s gegen %s steht zur Halbzeit unentschieden, %s.') % (a, b, with_)
        return say('**%s** lead %s at half-time, %s.', '**%s** führt zur Halbzeit gegen %s, %s.') % (a, b, with_)
    if g['state'] == 'live':
        if x == y: return say('%s and %s are level, %s (%s).', '%s gegen %s steht unentschieden, %s (%s).') % (a, b, with_, how)
        return say('**%s** lead %s, %s (%s).', '**%s** führt gegen %s, %s (%s).') % (a, b, with_, how)
    if g['state'] == 'off': return say('%s against %s: %s%s%s.', '%s gegen %s: %s%s%s.') % (a, b, _de(g['note'], de), ' (%s)' % day if day else '', say(', new day: ', ', neuer Termin: ') + _named(datetime.date.fromisoformat(g['to']), now.date(), de).removeprefix('am ') if g['to'] else '')
    at = datetime.datetime.fromisoformat(g['at']) if g['at'] else None
    if at and de: return '%s gegen %s hat noch nicht begonnen. Es beginnt %s um %d:%02d Uhr hiesiger Zeit.' % (a, b, _named(at.date(), now.date(), de), at.hour, at.minute)
    if at: return '%s against %s has not begun. It starts %s at %d:%02d %s your time.' % (a, b, _named(at.date(), now.date()), at.hour % 12 or 12, at.minute, 'am' if at.hour < 12 else 'pm')
    lacks = say(' and ', ' und ').join([say('without a day', 'ohne Tag')] * (not day) + [say('without a time zone', 'ohne Zeitzone')] * bool(g['starts']))
    return say('%s against %s has not begun%s.', '%s gegen %s hat noch nicht begonnen%s.') % (a, b, say('. The page says: %s%s', '. Die Seite schreibt: %s%s') % (' '.join(filter(None, (day, g['starts']))), ', ' + lacks if lacks else '') if day or g['starts'] else '')


def _site(name):
    """The site of a host without its parts in front, “www.” or “scores.”: two pages of one site are one voice. A name that is no host, or an address in figures, stays as it is."""
    p = re.sub(r'^(?:www|m|mobile|amp|en|de)\.', '', str(name).lower()).split('.')
    return '.'.join(p[-3 if len(p[-1]) == 2 and len(p[-2]) < 4 else -2:]) if len(p) > 2 and not p[-1].split(':')[0].isdigit() else '.'.join(p)


def compare(answers, de=False):
    """Several pages about one game: [(name of the source, answer of score())]. Returns dict(state, best, words): 'one' only one page is complete, 'same' they agree, 'older' one is behind, 'clash' they contradict each other, 'none' no page is complete.
    best: the place in the list of the one that is further on, or None. Two pages of one site are one source: that they agree says nothing. Games of different days are not compared: which of them is meant is chosen before (rank)."""
    full = [(n, name, a['game']) for n, (name, a) in enumerate(answers) if a['state'] == 'found']; say = lambda en, ge: ge if de else en
    if not full: return dict(state='none', best=None, words='')
    full.sort(key=lambda x: _far(x[2]), reverse=True); best, behind, agree = full[0], [], []   # each is compared with the one that is furthest on: two old states that differ say nothing against a final one
    for x in full[1:]:
        if not _pair(best[2], x[2]) or best[2]['day'] and x[2]['day'] and best[2]['day'] != x[2]['day']: continue   # another game
        v = _newer(best[2], x[2]); twin = _site(best[1]) == _site(x[1])
        if v == 'clash':
            two = say(' They can also be two games of one day.', ' Es können auch zwei Spiele eines Tages sein.') if best[2]['league'] == 'mlb' else ''
            return dict(state='clash', best=None, words=(say('Two pages of %s contradict each other: %s, and %s.', 'Zwei Seiten von %s widersprechen sich: %s, und %s.') % (best[1], _brief(best[2], de), _brief(x[2], de)) if twin else say('%s and %s contradict each other: %s, and %s.', '%s und %s widersprechen sich: %s, und %s.') % (best[1], x[1], _brief(best[2], de), _brief(x[2], de))) + two)
        if v == 'same': agree += [] if twin else [x]
        else: old = x if v == 'a' else best; behind.append((old, twin)); agree = [] if v == 'b' else agree; best = x if v == 'b' else best
    if behind: (_, name, g), twin = behind[-1]; return dict(state='older', best=best[0], words=(say('Another page of %s is behind: it still shows %s.', 'Eine andere Seite von %s ist älter: sie zeigt noch %s.') if twin else say('%s is behind: it still shows %s.', '%s ist älter: dort steht noch %s.')) % (name, _brief(g, de)))
    return dict(state='same' if agree else 'one', best=best[0], words=say('%s shows the same.', '%s zeigt dasselbe.') % agree[0][1] if agree else '')


# ---- news: when it was reported and when it happened are two times
_AGO = re.compile(r'\b(?:(?P<n>\d{1,3}|an?|one)\s+(?P<u>min(?:ute)?s?|hours?|hrs?|days?)\s+ago|vor (?P<n2>\d{1,3}|einer|einem|einen) (?P<u2>minuten?|stunden?|tag(?:en)?))\b')
_PUBLISHED, _UPDATED = re.compile(r'\b(?:published|posted|first published|veröffentlicht|veroffentlicht|erschienen)\b'), re.compile(r'\b(?:(?:last )?updated|modified|aktualisiert|stand|corrected)\b')
_HELD = re.compile(r'^\W*(?:(?:strictly|under|press|media|news)\s+)*embargo(?:ed)?\s*(?::|until|till|bis)\s*(?=[\w,. ]{0,16}\d)|\b(?:under|strict) embargo (?:until|till)\b|\bnot (?:for|to be) (?:publication|published|release|released|broadcast) (?:before|until)\b|\bhold for release\b|^\W*for release\s*(?::|at|on|after)\s*(?=[\w,. ]{0,16}\d)|\bsperrfrist\b')   # a line that asks for it, not a report about an arms embargo or a film that is set for release
_AHEAD = re.compile(r"\b(?:will|shall|is (?:set|due|expected|scheduled|to be)|are (?:set|due|expected|scheduled)|next|upcoming|plans? to|scheduled|wird|werden|soll(?:en)?|voraussichtlich|kommende[nrsm]?)\b")
_DOUBT = re.compile(r"\b(?:could|might|would|fear(?:s|ed)?|den(?:y|ies|ied|ying|ial)|alleg\w+|reportedly|rumou?r\w*|unconfirmed|unverified|claim(?:s|ed|ing)?|accus\w+|suspected|supposed(?:ly)?|apparently|possibl[ey]|perhaps|maybe|likely|unlikely|believed|whether|if|hoax|false(?:ly)?|warn(?:s|ed|ing)?|threat\w*|propos\w+|planned|plans?|"
                    r"angeblich\w*|mutmasslich\w*|mutmaslich\w*|gerucht\w*|unbestatigt\w*|bestreit\w*|bestritt\w*|dementier\w*|behaupt\w+|befurcht\w*|moglich\w*|vielleicht|wahrscheinlich|ob|falls|drohte?n?|geplant\w*)\b")   # what is feared, denied or only said to be so has not happened by that
_NEVER = re.compile(r"\b(?:not|no|nobody|none|never|without|cannot|\w+n't|nicht|kein\w*|niemand\w*|nie|ohne)\b")
_SAYING = re.compile(r'\b(?:said|says|told (?:\w+ ){1,3}|announced|stated|wrote|tweeted|sagte\w*|teilte\w*|berichtete\w*|erklarte\w*|kundigte\w*|schrieb\w*)(?:\W+\w+){0,3}?\W+(?:on |late |early |am )?$')   # right before a day: the day of the words, not of the thing
_WAS = re.compile(r"\b(?:was|were|had|has|have|did|(?!need|expect|schedul|speed|embed)\w{2,}ed|fell|sank|struck|hit|shut|won|lost|beat|broke|began|left|took|went|came|gave|made|met|rose|cut|fled|shot|burst|caught|found|held|led|sent|set|spoke|swept|tore|blew|sold|quit|shook|stood|drove|flew|ran|grew|threw|became|put|"
                  r"wurden?|war|waren|hat|haben|hatten?|(?:ist|sind) (?:\S+ ){0,6}?\w*ge\w+(?:t|en)|kam|kamen|fiel|fielen|starb|starben|brach|brachen|ging|gingen|stiess|trat|traten|gewann|verlor|schlug|(?!heute|sagte|konnte|sollte|wollte|leute|beste|letzte|erste|zweite|rechte)\w{3,}te[n]?)\b")
_BACK = re.compile(r'\b(?:%s|earlier today|this (?:morning|afternoon|evening)|overnight|(?:last |on )?(?:%s))\b' % ('|'.join(NEAR), '|'.join(d for d in DAYS if len(d) > 4)))
_LEAD = re.compile(r'\W*(?:by\b.{0,80}?)?(?:(?:%s|%s|%s)\b|\d{1,2}[:.]\d\d|\d{1,2}\.? |\d{1,2}/\d{1,2}/20\d\d|20\d\d-\d\d-\d\d)' % ('|'.join(d for d in DAYS), _M, 'published|posted|updated|last updated|stand|first published|veroffentlicht|aktualisiert|today|yesterday|heute|gestern'))


def _moment(f, now, near):
    """The moment that a line of dates means: (day, minutes or None, zone, the words)."""
    if (m := _AGO.search(f)) and not DATE.search(f):   # a day that is written out counts more than “an hour ago” behind it
        n, u = m['n'] or m['n2'], (m['u'] or m['u2'])[0]; n = int(n) if n.isdigit() else 1
        if (m['u'] or m['u2']).startswith(('d', 't')): return (now - datetime.timedelta(days=n)).date(), None, '', m[0]
        t = now - datetime.timedelta(**{'hours' if u in 'hs' else 'minutes': n}); return t.date(), t.hour * 60 + t.minute if u == 'm' else None, 'here' if u == 'm' else '', m[0]
    d = next(((x, m) for m in DATE.finditer(f) if (x := _date(m, near))), None)
    if not d and (m := re.search(r'\b(\d{1,2})/(\d{1,2})/(20\d\d)\b', f)) and (int(m[1]) > 12) != (int(m[2]) > 12) and max(int(m[1]), int(m[2])) < 32 and int(m[1]) * int(m[2]):   # 12/30/2026 can be read in one way only, 4/5/2026 in two
        a, b = int(m[1]), int(m[2])
        try: d = datetime.date(int(m[3]), *((a, b) if b > 12 else (b, a))), m
        except ValueError: pass
    rel = re.search(r'\b(?:%s)\b' % '|'.join(NEAR), f)
    if not d and not rel: return None
    t = next(((x, m) for m in TIME.finditer(f) if (x := _clock(m))), None); day = d[0] if d else near + datetime.timedelta(NEAR[rel[0]])
    return day, t[0][0] if t else None, t[0][1] if t else '', ' '.join(filter(None, (d[1][0] if d else rel[0], t[1][0] if t else '')))


def _when(v, now, zone=''):
    """dict(day, at): at is the moment on the clock here, if the page says the zone."""
    if not v: return None
    day, minutes, z, _ = v; at = None
    if minutes is not None: at = datetime.datetime.combine(day, datetime.time(minutes // 60, minutes % 60), now.tzinfo) if z == 'here' else zoned(day, minutes, z or zone, now)
    return dict(day=day.isoformat(), time='%02d:%02d' % divmod(minutes, 60) if minutes is not None else '', zone='' if z == 'here' else z.upper(), at=at.isoformat() if at else '')


def _around(part, day):
    """The part of a sentence that a day stands in, and the others: “as the agencies met on Sunday” is another thing than the rain before it."""
    flat = list(part)   # the commas around a date cut nothing: “am Montag, dem 28. Dezember, gesperrt”
    for m in (*re.finditer(r'\b(?:%s),' % _D, part), *DATE.finditer(part)):
        for i in (m.end() - 1, m.end()):
            if i < len(part) and part[i] == ',' and not re.match(r'\s*(?:but|and|though|while|aber|und|doch|sondern)\b', part[i + 1:]): flat[i] = ' '
    flat = ''.join(flat); cuts = [0, *(m.start() for m in re.finditer(r'[,;:]\s|\s[-–—]\s|\b(?:when|while|after|before|as|als|nachdem|wahrend)\s', flat)), len(part)]; bounds = [(a, b) for a, b in zip(cuts, cuts[1:]) if a < b]
    n = next((n for n, b in enumerate(bounds) if b[0] <= day < b[1]), 0); here = bounds[n] if bounds else (0, len(part))
    bare = lambda b: not [w for w in re.findall(r'[a-z]{3,}', part[slice(*b)]) if w not in MONTHS and w not in DAYS and w != 'the' and not re.fullmatch(_Z, w)]
    while n + 1 < len(bounds) and bare(here): n += 1; here = here[0], bounds[n][1]   # “On Monday, 28 December 2026, a house collapsed”
    return part[slice(*here)], [part[a:b] for a, b in bounds if not here[0] <= a < here[1]]


def _byline(part, day):
    """Whether a full date only closes a line, as in “Ferry sinks off Peru Harbor Post 29 DEC 2026”: that is the day of the report that a link leads to, not the day of what it tells."""
    m = DATE.match(part, day); before = re.sub(r'\W*(?:\b(?:%s)\b)?\W*$' % _D, '', part[:day]).split()
    return bool(m and re.search(r'\d{4}', m[0]) and not part[m.end():].strip(' ()|·-') and len(before) > 3 and before[-1] not in ('on', 'am', 'since', 'until', 'till', 'by', 'from', 'to', 'of', 'the', 'before', 'after', 'late', 'early', 'seit', 'bis', 'vom', 'ab', 'zum', 'dem', 'den', 'der', 'and', 'und') and not re.search(r'(?:ed|fell|died|sank|broke|began|came|won|lost|left|ran|went|down|up|off|out|in|ein|ab|aus)$', before[-1]))


def _tells(part, raw, day):
    """Whether a sentence says that something happened on its day: 'yes', 'said' (the day is that of the words, as in “the town said on Monday”), 'doubt' (feared, denied, a rumour, or “not”) or '' (nothing that happened). part: folded; day: where the words of the day begin."""
    piece, others = _around(part, day); own = re.compile(r'\W*(?:and|but|while|und|aber|wahrend)\b')
    others = ' '.join(o for o in others if not own.match(o)) if not own.match(piece) else ''
    if _SAYING.search(part[:day]) and re.search(r'\w', part[:day]): return 'said'
    if _DOUBT.search(piece) or _DOUBT.search(others) or _NEVER.search(piece) or re.search(r'(?<!^)\bmay\b(?! \d)', raw) or re.search(r'(?i)\b(?:könnte|dürfte)', raw): return 'doubt'
    return 'yes' if _WAS.search(piece) or not re.search(r'[a-z]{4}', piece.replace(part[day:day + 9], '')) and _WAS.search(others) else ''


KEEP = re.compile(r'\w{4,}'); _LITTLE = {'what', 'happened', 'after', 'when', 'with', 'from', 'that', 'this', 'about', 'have', 'been', 'were', 'latest', 'news', 'announcement', 'there', 'their', 'they', 'today', 'yesterday', 'since', 'passiert', 'nach', 'wann', 'nachrichten', 'neueste', 'neuesten', 'neues', 'aktuelle', 'aktuellen', 'aktuell', 'sind', 'gibt', 'heute', 'gestern', 'seit', 'welche', 'ankundigung', 'uber', 'oder', 'nicht', 'wurde', 'geschah', 'geschehen'}


def news(lines, meta, now):
    """What a page says about when something happened and when it was reported. meta: dict(title, url, asked, zone), each may be missing; asked: the words of the question, to choose among several things on the page.
    Returns dict(state, reported, updated, happened, events, why):
      dated      reported is known: dict(day, time, zone, at). happened: dict(day, between, words, ahead) or None, and then why says that the page does not say when it happened
      undated    the page does not say when it was reported
      held back  it asks not to be published before a time that is still to come, or its date lies in the future. It is no source yet
    Words like “yesterday” are counted from the day it was reported, not from today; if it was changed on a later day, between gives both days that can be meant."""
    now = _aware(now); today = now.date(); lines = lines.split('\n') if isinstance(lines, str) else list(lines); zone = (meta or {}).get('zone', ''); title, url = (str((meta or {}).get(k) or '') for k in ('title', 'url'))
    raw = [_prepare(l)[0] for l in lines[:1500]]; f = [re.sub(r'\b(20\d\d-\d\d-\d\d)t(\d\d:\d\d)(?::\d\d(?:\.\d+)?)?(z)?(?:[+-]\d\d:?\d\d)?', lambda m: '%s %s%s' % (m[1], m[2], ' utc' if m[3] else ''), fold(l)) for l in raw]; out = dict(state='undated', reported=None, updated=None, happened=None, events=[], why='', quotes=[])
    for n, l in enumerate(f[:200]):
        if len(l) < 300 and _HELD.search(l) and (v := _moment(l, now, today) or n + 1 < len(f) and _moment(f[n + 1], now, today)):
            w = _when(v, now, zone); early = w['at'] and datetime.datetime.fromisoformat(w['at']) > now or not w['at'] and v[0] > today - datetime.timedelta(1 if v[1] is None else 0) and v[0] >= today
            if early: return dict(out, state='held back', reported=w, why='It asks not to be published before %s.' % v[3], quotes=[raw[n]])
    # the line of the date stands near the headline: the dates of other stories further down do not count
    heads = [n for n, l in enumerate(f) if len(l) > 15 and (l in fold(title) or fold(title)[:60] and l.startswith(fold(title)[:60]))]; start = heads[0] if heads else 0; stamp, masthead, both = [], False, ''
    for n in [*range(start, min(len(f), start + 30)), *range(max(0, start - 6), start)]:
        l = f[n]
        if not l or len(l) > 160: continue
        pub, up = _PUBLISHED.search(l), _UPDATED.search(l)
        if n and not pub and not up and f[n - 1].strip(' :') in ('date', 'dates', 'datum', 'when', 'wann'): continue   # the day of what is told, in a table
        if not (pub or up or _LEAD.match(l) or _AGO.fullmatch(l.strip(' .·|'))) or len(l.split()) > 22: continue
        if pub and up:   # both in one line
            a, b = sorted(((pub.start(), 'p'), (up.start(), 'u'))); parts = [(a[1], l[a[0]:b[0]]), (b[1], l[b[0]:])]
        else: parts = [('u' if up else 'p' if pub else '?', l)]
        for k, p in parts:
            v = _moment(p, now, today) or (n + 1 < len(f) and len(f[n + 1]) < 60 and (pub or up) and _moment(f[n + 1], now, today))
            if not v and (m := re.search(r'\b\d{1,2}/\d{1,2}/20\d\d\b', p)): both = both or m[0]
            headed = v and v[1] is not None and n > (heads[0] if heads else 0) and any(len(re.findall(r'[^\W\d_]{2,}', x)) > 3 for x in f[max(0, n - 3):n]) and not 0 <= now.hour * 60 + now.minute - v[1] < 10   # with a time and under a headline it is the article's, unless it is the clock of the page
            if v and k == '?' and not headed and n < (heads[0] if heads else len(f)) and v[0] == today and not _AGO.search(p) and not (not heads and n and _LEAD.match(l) and l.startswith('by ')): masthead = True; continue   # the date of today at the top of a page is that of the page, not of the article
            if v and not (k == '?' and _AGO.fullmatch(v[3]) and not _AGO.fullmatch(p.strip(' .·|'))) and (k != '?' or len(re.findall(r'[^\W\d_]{3,}', re.sub('|'.join((_M, _D, _Z, 'uhr')), ' ', p))) < 6): stamp.append((k, v, raw[n]))
    for n, l in enumerate(f):
        if _EDITED.search(l) and (v := _moment(l, now, today)): stamp.append(('u', v, raw[n]))
    first = lambda k: next((s for s in stamp if s[0] == k), None); rep, up = first('p') or first('?'), first('u')
    if m := re.search(r'/(20\d\d)[/-]?(\d\d)[/-]?(\d\d)(?!\d)', url):   # the day in the address is the one it was first put there
        try: there = ('url', (datetime.date(int(m[1]), int(m[2]), int(m[3])), None, '', m[0]), '')
        except ValueError: there = None
        if there and there[1][0] <= today and (not rep or rep[0] == '?' and (rep[1][0] - there[1][0]).days > 1): rep, up = there, up or rep
    out['updated'] = _when(up and up[1], now, zone)
    base = rep or up
    if not base: return dict(out, why='The page does not say when it was reported.' + (' It only shows the date of today at its top.' if masthead else ' It shows the date %s, which can be read in two ways.' % both if both else ''))
    loose = not rep and not re.search(r'\bstand\b', fold(up[2]))   # only the day of its last change is known, and “Monday” can be from long before that. “Stand:” says that all of it is as of then
    out.update(state='dated', reported=_when(rep and rep[1], now, zone), quotes=list(dict.fromkeys(s[2] for s in (rep, up) if s and s[2])))
    born = base[1][0]
    if born > _span(now)[1] or out['reported'] and out['reported']['at'] and datetime.datetime.fromisoformat(out['reported']['at']) > now + datetime.timedelta(minutes=10): return dict(out, state='held back', why='Its date, %s, lies in the future.' % base[1][3])
    last = up[1][0] if up else born; keys = {w for w in KEEP.findall(fold((meta or {}).get('asked', '')))} - _LITTLE
    for n, l in enumerate(f):
        if n < start or len(l) < 25 or raw[n] in out['quotes'] or not re.search(r'[a-z]{3,} [a-z]{2,}', l): continue
        if _NOTE.search(l): continue
        for words in _sentences(raw[n], l):
            part = fold(words)
            ahead = bool(_AHEAD.search(part)); found = [(d, m.start()) for m in DATE.finditer(part) if (d := _date(m, born))]; between, called = [], ''
            m = _BACK.search(part)
            if m and m.start() and m[0] in ('today', 'tomorrow', 'yesterday', 'heute', 'gestern') and words[m.start()].isupper() and re.search(r'[\w’\']\s$', part[:m.start()]): m = None   # “USA TODAY reported” is a name, no day
            if found and not (m and found[0][0] > today): day, at = found[0]   # “was extended on Tuesday until January 31”: Tuesday
            elif m:
                w = m[0].split()[-1] if m[0] not in NEAR else m[0]; at = m.start()
                def said(d): return d + datetime.timedelta(NEAR.get(w, 0) if w not in DAYS else (DAYS[w] - d.weekday()) % 7 if ahead else -((d.weekday() - DAYS[w]) % 7))
                day, shift = said(born), said(last)   # the words may be from the day it was reported or from the day it was changed
                if shift != day: between = [day.isoformat(), shift.isoformat()]; day = None
                elif loose: day, called = None, re.sub(r'(?i)^(?:on|last) ', '', words[m.start():m.end()])
            else: continue
            t = next((x for m in TIME.finditer(part) if (x := _clock(m)) and (m['p'] or m['u'] or m['z2'])), None)
            out['events'].append(dict(day=day.isoformat() if day else '', between=between, time='%02d:%02d' % divmod(t[0], 60) if t else '', zone=t[1].upper() if t else '', words=words[:380], ahead=ahead or bool(day and day > today), fits=sum(any(w[:5] == k[:5] for w in KEEP.findall(_around(part, at)[0])) for k in keys), tells='said' if _byline(part, at) else _tells(part, words, at), called=called))
    past = [e for e in out['events'] if not e['ahead'] and e['tells'] == 'yes']; best = max((e['fits'] for e in past), default=0)
    out['happened'] = max((e for e in past if e['fits'] == best and 2 * best >= len(keys)), key=lambda e: e['day'], default=None)
    if not out['happened']:
        doubt = next((e for e in out['events'] if e['tells'] == 'doubt' and (e['fits'] or not keys)), None); other = next((e for e in past if e['day']), None)
        out['why'] = 'The page does not say for certain that it happened' if doubt else 'It speaks of %s: “%s”' % (_named(datetime.date.fromisoformat(other['day']), today), other['words']) if other and len(other['words']) < 170 else 'The page names no single day on which it happened.' if other else 'The page does not say when it happened.'
        if doubt: out['why'] += '.'
        elif other and '“' in out['why']: out['quotes'].append(other['words'])
    else: out['quotes'].append(out['happened']['words'])
    return out


_WARUM = {'The page does not say when it was reported.': 'Die Seite sagt nicht, wann es gemeldet wurde.', 'The page does not say when it was reported. It only shows the date of today at its top.': 'Die Seite sagt nicht, wann es gemeldet wurde. Oben steht nur das Datum von heute.',
          'The page does not say for certain that it happened.': 'Die Seite sagt nicht sicher, dass es geschehen ist.', 'The page names no single day on which it happened.': 'Die Seite nennt keinen einzelnen Tag, an dem es geschah.', 'The page does not say when it happened.': 'Die Seite sagt nicht, wann es geschah.'}


def _warum(why, de):
    """A reason of news(), in German if de."""
    m = re.match(r'It speaks of .*?: “(.*)”$', why, re.S) if de else None
    if de and (d := re.search(r'It shows the date (\S+), which', why)): return 'Die Seite sagt nicht, wann es gemeldet wurde. Sie zeigt das Datum %s, das man auf zwei Arten lesen kann.' % d[1]
    return 'Einen Tag nennt sie hier: „%s“' % m[1] if m else _WARUM.get(why, why) if de else why


def days(lines, now):
    """The days of a page that tells of many things under headings with a date, such as a list of current events: [(line, day)], the newest first, or [] for any other page."""
    now = _aware(now); lines = lines.split('\n') if isinstance(lines, str) else lines; out = []
    for n, l in enumerate(lines):
        f = fold(_prepare(l)[0])
        if 5 < len(f) < 45 and (m := DATE.search(f)) and not re.search(r'[a-z\d]', re.sub(r'\b(?:%s)\b' % _D, '', f[:m.start()] + f[m.end():])) and (d := _date(m, now.date())) and d <= _span(now)[1]: out.append((n, d))
    fine = len(out) > 1 and all(a[1] > b[1] for a, b in zip(out, out[1:])) and out[-1][0] - out[0][0] >= 6 * (len(out) - 1)   # a date under each headline of a list is another thing
    return out if fine else []


def under(lines, words, now):
    """The day of the heading that some words of such a page stand under, or None."""
    lines = lines.split('\n') if isinstance(lines, str) else lines; at = days(lines, now); flat = lambda t: ' '.join(str(t).split())
    n = next((n for n, l in enumerate(lines) if flat(words) and flat(words) in flat(l)), None) if at else None
    return next((d for k, d in reversed(at) if n is not None and k < n), None)


def _sentences(raw, folded):
    """The sentences of a line in their own letters. They are found in the folded one, where each sign has the same place."""
    out, at = [], 0
    for m in re.finditer(r'(?<=[a-z\d")][.!?])\s+(?!(?<=\d\.\s)(?:%s)\b)' % _M, folded): out.append(raw[at:m.start()]); at = m.end()
    return out + [raw[at:]]


def dated(v, now, happened=True, de=False, said=''):
    """The answer of news() in a sentence: what is known about the two times. happened=False: only when it was reported, for a page that tells of many things. said: a day that the answer has named already; it is not named again."""
    now = _aware(now); today = now.date(); say = lambda en, ge: ge if de else en
    def name(d):   # what was reported already is not of tomorrow: there the next day has begun
        day = datetime.date.fromisoformat(d); return _named(day, today, de) if day <= today else say('on %s by the clock of that place', '%s nach der dortigen Uhr') % _named(day, day - datetime.timedelta(9), de)
    if v['state'] != 'dated': return _warum(v['why'], de)
    r, h, u = v['reported'], v['happened'], v['updated']; local = lambda w: w if not w.get('at') or w['day'] <= today.isoformat() else dict(w, day=(t := datetime.datetime.fromisoformat(w['at']).astimezone(now.tzinfo)).date().isoformat(), time=t.strftime('%H:%M'), zone='here')   # “tomorrow at 02:00 UTC” is this evening here
    at = lambda w: ('' if (w := local(w))['day'] == said else name(w['day'])) + (say(' at %s%s', ' um %s%s') % (w['time'], ' ' + {'here': 'Uhr hier'}.get(w['zone'], w['zone']) if de and w['zone'] else ' ' + w['zone'] if w['zone'] else say('', ' Uhr')) if w['time'] else '')
    rep = say('It was reported %s', 'Gemeldet wurde es %s') % at(r) if r else say('It does not say when it was first reported', 'Es steht nicht da, wann es zuerst gemeldet wurde')
    if u and u == last(v) and (not r or u['day'] != r['day'] or u['time'] != r['time']): rep += say(' and changed %s', ', geändert %s') % at(u)
    if said:   # only what the day does not say yet: the time, and another day
        r_, u_ = [at(w).strip() if w else '' for w in (r, u if u and u == last(v) and (not r or u['day'] != r['day'] or u['time'] != r['time']) else None)]
        rep = say('It was reported %s', 'Gemeldet wurde es %s') % r_ + (say(' and changed %s', ', geändert %s') % u_ if u_ else '') if r_ else say('It was changed %s', 'Geändert wurde es %s') % u_ if u_ else ''
        if not happened: return rep + '.' * bool(rep)
        if h and h['day'] == said and not h.get('called'): return rep + '.' * bool(rep)
        if not rep: x = _warum(v['why'], de) if not h else dated(v, now, happened, de).split('. ', 1)[1]; return x
    if not happened: return rep + '.'
    if not h: return '%s. %s' % (rep, _warum(v['why'], de))
    if h.get('called'): return say('%s. The page says “%s” for when it happened. That can be from long before the change.', '%s. Wann es geschah, nennt die Seite nur mit „%s“. Das kann lange vor der Änderung gewesen sein.') % (rep, h['called'])
    return say('%s. It happened %s.', '%s. Geschehen ist es %s.') % (rep, at(h) if h['day'] else say('on one of two days, %s or %s: the page says “%s” and was changed on another day', 'an einem von zwei Tagen, %s oder %s: die Seite schreibt „%s“ und wurde an einem anderen Tag geändert') % (*map(name, h['between']), re.sub(r'(?i)^on ', '', h['words'][(b := _BACK.search(fold(h['words']))).start():b.end()])))


_NOTE = re.compile(r'^\W*(?:jump up|retrieved|archived|accessed|abgerufen|archiviert)\b|\b(?:retrieved|accessed|abgerufen am) (?:on )?\d')   # a footnote: its days are those of its sources
_EDITED = re.compile(r'\b(?:page|article) was last (?:edited|modified|updated) on\b|\bdiese seite wurde zuletzt am\b')
_FEW = dict({w: n for n, w in enumerate('two three four five six seven eight nine ten eleven twelve'.split(), 2)}, **{w: n for n, w in enumerate('zwei drei vier funf sechs sieben acht neun zehn elf zwolf'.split(), 2)})
COUNTED = re.compile(r'\b(?:(at least|more than|over|up to|nearly|almost|about|around|mindestens|mehr als|rund)\s+)?(\d{1,3}(?:[.,]\d{3})+|\d+|%s)\s+(?:(?:other|more|people|persons|men|women|children|civilians|soldiers|menschen|personen|(?:were|are|have been|was|confirmed|wurden|others?))\s+){0,3}(killed|dead|deaths|died|die|injured|hurt|wounded|missing|arrested|detained|evacuated|rescued|tote|verletzte?|vermisste?)\b' % '|'.join(_FEW))
_THEN = re.compile(r'\b(?:earlier|previous(?:ly)?|last (?:year|month)|(?:years?|months?) ago|anniversary|so far this year|since (?:19|20)\d\d|fruher\w*|letztes jahr|vor \w+ jahren|jahrestag)\b')   # numbers of another time
_ONE = {'dead': 'killed', 'deaths': 'killed', 'died': 'killed', 'die': 'killed', 'hurt': 'injured', 'wounded': 'injured', 'detained': 'arrested', 'tote': 'killed', 'verletzte': 'injured', 'verletzt': 'injured', 'vermisste': 'missing', 'vermisst': 'missing'}


def counted(lines, year=0):
    """How many people a page counts as killed, injured, missing and so on: {what: [(number, the words)]}, in the order of the page. year: of the report; a sentence that speaks of another year, or of something earlier, is left out."""
    out = {}
    for l in lines.split('\n') if isinstance(lines, str) else lines:
        for raw in _sentences(p := _prepare(l)[0], fold(p)):
            f = fold(raw)
            if year and (_THEN.search(f) or {int(y) for y in re.findall(r'\b(?:19|20)\d\d\b', f)} - {year}): continue
            for m in COUNTED.finditer(f): out.setdefault(_ONE.get(m[3], m[3]), []).append((_FEW.get(m[2]) or int(re.sub('[.,]', '', m[2])), raw[m.start():m.end()]))
    return out


_ANY = _LITTLE | set('people persons police said officials authorities killed dead deaths died injured hurt wounded missing arrested evacuated rescued least more than report reported reports news published updated monday tuesday wednesday thursday friday saturday sunday january february march april june july august september october november december were menschen personen polizei teilte sagte verletzt verletzte getotet montag dienstag mittwoch donnerstag freitag samstag sonntag wurden mindestens'.split())


def _subject(name, lines, words):
    """What a report is about: the words of its headings and of the line with a number, each by its beginning."""
    lines = lines.split('\n') if isinstance(lines, str) else lines
    return {w[:6] for l in [name, *(l for l in lines[:60] if _prepare(l)[1]), *(l for l in lines if words in _prepare(l)[0])] for w in KEEP.findall(fold(l)) if w not in _ANY and not w.isdigit()}


def last(v):
    """The time that a page stands for: when it was changed last, or else when it was reported. A change from before that is only that of its frame."""
    r, u = (v or {}).get('reported'), (v or {}).get('updated'); return u if u and (not r or u['day'] >= r['day']) else r


def as_of(v, now, de=False):
    """The time that a page stands for, in brackets behind its name: when it was changed last, or else when it was reported."""
    w = last(v)
    if not w: return '(ohne Datum)' if de else '(no date)'
    return '(%s%s)' % (_named(datetime.date.fromisoformat(w['day']), _aware(now).date(), de), ((' um %s' if de else ' at %s') % w['time'] + (' ' + w['zone'] if w['zone'] else '')) if w['time'] else '')


def order(va, vb):
    """-1: the first of two reports is the older one, 1: the second. 0: they do not say."""
    stamp_ = lambda v: (w := last(v)) and (w['at'] or w['day'] + ' ' + w['time']) or ''; ta, tb = stamp_(va), stamp_(vb)
    return 0 if not ta or not tb or ta[:10] == tb[:10] and (len(ta) != len(tb) or len(ta) < 12) or ta == tb else -1 if ta < tb else 1


# what a thing can be, and its opposite: open or closed, running or not, going on or over, allowed or not
_AGAIN = r"again|reopen\w*|resum\w*|restor\w*|back in|wieder"
SIDES = [(re.compile(r'\b(?:%s)\b' % a), re.compile(r'\b(?:%s)\b' % b)) for a, b in (
    (r"open(?:s|ed|ing)?|reopen(?:s|ed)?|runs?|running|sail(?:s|ed|ing)|operat(?:es|ing|ed)|in (?:service|operation|betrieb)|resum(?:es|ed)|restored|unblocked|(?:goes|going|went) ahead|takes? place|works?|working|geoffnet|offen|offnet\w*|fahrt|fahren|fuhr\w*|verkehr(?:t|en)|lauft|laufen|freigegeben|findet .{0,40}\bstatt",
     r"closed|closes|shut|stopped|halted|suspended|cancell?ed|called off|grounded|blocked|out of (?:service|operation|order)|(?:stay|stays|remain|remains) in (?:port|the harbou?r)|broken down|no longer (?:runs?|sails?|open)|geschlossen|gesperrt|eingestellt|ausgefallen|fall(?:t|en) .{0,40}\baus|abgesagt|gestrichen|ausser betrieb|bleib(?:t|en) .{0,40}\b(?:zu|im hafen)|steht still"),
    (r"continu(?:es|ed|ing)|goes on|ongoing|dauert .{0,30}\ban|geht .{0,30}\bweiter|halt .{0,30}\ban", r"is over|has ended|ended|ends|called off|beendet|zu ende|vorbei"),
    (r"allowed|permitted|legal|erlaubt|gestattet", r"banned|forbidden|prohibited|illegal|verboten|untersagt"),
    (r"approved|passed|accepted|adopted|genehmigt|angenommen|beschlossen", r"rejected|voted down|turned down|refused|abgelehnt"),
    (r"safe|sicher", r"unsafe|dangerous|unsicher|gefahrlich"),
    (r"survived|alive|uberlebt|am leben", r"died|dead|gestorben|tot"),
    (r"found|gefunden", r"still missing|not been found|noch vermisst|weiter vermisst"))]
_NOT = re.compile(r"\b(?:not|no longer|never|cannot|nicht|kein\w*|nie)\b|n't\b"); _LATER = re.compile(r"\b(?:will|shall|to|should|could|may|might|plan\w*|soll\w*|wird|werden|konnte\w*|until|bis|(?:ab|from|starting) (?:%s|%s|tomorrow|morgen|\d))\b" % (_D, _M))
_HOURS = re.compile(r"\b(?:daily|every day|mondays|tuesdays|wednesdays|thursdays|fridays|saturdays|sundays|weekdays|weekends|holidays|taglich|montags|dienstags|mittwochs|donnerstags|freitags|samstags|sonntags|feiertags?|werktags|ruhetag)\b|\d ?(?:am|pm|a\.m\.|p\.m\.) (?:to|and|until|-)|\b(?:open|clos|offnet|schlies)\w* (?:at|um|ab) \d|\d uhr bis|bis \d+(?:[:.]\d\d)? uhr|\b(?:on|an|over|at|uber) (?:new year|christmas|easter|thanksgiving|neujahr|weihnachten|ostern|feiertagen)|(?:open|clos|offnet|schlos)\w* (?:in|im jahr|since|seit) (?:1\d|20)\d\d\b")
_SMALL = set('the and was has had have are its his her their all any per for with from into onto near out off but not after before during because since until will would could should again today yesterday now said says told der die das den dem des ein eine einer einem einen und ist war sind waren hat haben wird wurde wurden bei nach von vom zum zur mit auf aus fur wegen heute gestern jetzt wieder nicht kein keine sagte teilte laut'.split())


def side(text):
    """[(which pair of SIDES, 1 or -1, the words that name the thing)] of one sentence. Nothing for a plan, a guess, opening hours, or a sentence that says both."""
    f = fold(_prepare(text)[0]); out = []
    if _HOURS.search(f): return []
    f, doubt = re.sub(r'\(.*?\)', lambda m: ' ' * len(m[0]), f), bool(_DOUBT.search(re.sub(r'\bas planned\b|\bwie geplant\b', '', f)))
    for n, (yes, no) in enumerate(SIDES):
        a, b = [m for m in yes.finditer(f) if not any(x.start() <= m.start() < x.end() for x in no.finditer(f))], list(no.finditer(f))
        if not a and not b or doubt and n != 3: continue   # “rejected” is a doubt about other things, and here the thing itself
        ahead = lambda m: bool(_LATER.search(f[max(0, m.start() - 24):m.start()])); denied = lambda m: bool(_NOT.search(f[max(0, m.start() - 22):m.start()]) or re.match(r'\w* (?:[\w-]+ ){0,4}(?:nicht|kein\w*)\b', f[m.start():]) and re.search(r'\b(?:der|die|das|ist|fahrt|kein|nicht)\b', f))
        up = [m for m in a if not ahead(m) and not denied(m)] + [m for m in b if denied(m)]; down = [m for m in b if not denied(m) and (not ahead(m) or 'in port' in m[0] or 'hafen' in m[0] or 'zu' in m[0])] + [m for m in a if denied(m)]
        if up and down:
            if not re.search(r'\b(?:%s)\b' % _AGAIN, f): continue
            down = []
        if up or down:
            m = (up or down)[0]; at = m.start(); what = re.match(r' (?:the|an?|its|their|his|her|two|three|\d+|den|die|das|einen?|ihre[nr]?|seine[nr]?)\b((?: [\w-]+){1,3})', f[m.end():]); words = lambda t: {w[:6] for w in re.findall(r'\w{3,}|\w*\d\w*', t) if w not in _SMALL and w not in _ANY and not yes.fullmatch(w) and not no.fullmatch(w)}
            out.append((n, 1 if up else -1, words(f[:at]) | words(what[1] if what else '') or words(f[at:])))   # “the company closed its shop” tells of the shop
    return out


def clash(la, lb):
    """Two lists of sentences: (a sentence of the first, one of the second that says the opposite of the same thing, which pair of SIDES, the side of the first), or None."""
    parts = lambda ls: [s.strip() for l in ls for p in [_prepare(l)[0]] for s in _sentences(p, fold(p)) if s.strip()]; lb = parts(lb)
    return next(((x, y, n, p) for x in parts(la) for y in lb for n, p, u in side(x) for k, q, w in side(y) if n == k and p != q and u and w and (u <= w or w <= u) and len(u ^ w) < 2), None)


def against(a, b, now, de=False, told=''):
    """Two pages about one thing: (name, texts, answer of news() or None). told: the answer so far; what stands there is not said twice. (a sentence that names what they say against each other, whether they do not say which is newer or are of one day), or None."""
    (na, la, va), (nb, lb, vb) = a, b; two = clash(la, lb)
    if not two: return None
    o = order(va, vb); day = lambda v: (last(v) or {}).get('day'); x, y = (re.sub(r'^[#\s*•–-]+', '', t).strip() for t in two[:2]); end = '' if re.search(r'[.!?…]$', y) else '.'
    both = '. ' if x in told and y in told else (': „%s“ und „%s“%s ' if de else ': “%s” and “%s”%s ') % (x, y, end)
    return ('%s %s und %s %s widersprechen sich%s%s' if de else '%s %s and %s %s say opposite things%s%s') % (na, as_of(va, now, de), nb, as_of(vb, now, de), both, ('%s ist der ältere Bericht.' if de else '%s is the older report.') % (na if o < 0 else nb) if o else 'Welcher neuer ist, steht nicht da.' if de else 'They do not say which of them is newer.'), not o or day(va) == day(vb)


_TOLL = re.compile(r'\b(?:death toll|toll|number of (?:dead|deaths|people killed)|zahl der (?:toten|todesopfer))\b[^.]{0,60}?\b(?:to|at|is|stands at|reached|surpassed|auf|bei)\s+(\d{1,3}(?:[.,]\d{3})+|\d+|%s)\b' % '|'.join(_FEW))


def counts(raw):
    """{what: number} of one sentence: how many were killed, injured and so on."""
    f = fold(raw); out = {}
    for m in COUNTED.finditer(f): out.setdefault(_ONE.get(m[3], m[3]), _FEW.get(m[2]) or int(re.sub('[.,]', '', m[2])))
    if m := _TOLL.search(f): out.setdefault('killed', _FEW.get(m[1]) or int(re.sub('[.,]', '', m[1])))
    return out


_MORE = re.compile(r'\b(?:toll|rises?|rose|risen|raise[sd]?|climb(?:s|ed)?|updat(?:e|es|ed)|now|in all|in total|total|gestiegen|steigt|stieg|erhoht|inzwischen|insgesamt|mittlerweile|zahl der)\b')


def _proper(raw):
    """The names in an English sentence, each by its beginning: the words with a capital, without the first one, the source in brackets and the days."""
    return {fold(w)[:6] for w in re.findall(r"(?<=[\w,;'’–—-] )[A-Z][\w'’-]{2,}", re.sub(r'\([^)]*\)', ' ', raw))} - {d[:6] for d in (*DAYS, *MONTHS)} - _SMALL


def recount(lines, words, now):
    """Another number for the same thing on the same page: (its sentence, its day or None, the day of the words or None), or None. An older one than that of the words is not told.
    Many pages tell of several accidents of one kind. So the other sentence has to say itself that it counts on (“the death toll rises to”), name nothing that the words do not name, and tell of the same kind of thing."""
    lines = lines.split('\n') if isinstance(lines, str) else lines; mine = {}
    for s in _sentences(p := _prepare(words)[0], fold(p)): mine = mine or counts(s)
    if not mine: return None
    stems = lambda t: {w[:6] for w in KEEP.findall(fold(t)) if w not in _ANY and w not in _SMALL and not w.isdigit()}; has, own, best = stems(words), under(lines, words, now), None
    for l in lines:
        for s in _sentences(p := _prepare(l)[0], fold(p)):
            if len(s) > 500 or s in words or words in s or _THEN.search(fold(s)): continue
            other = counts(s)
            if not any(k in mine and mine[k] != n for k, n in other.items()) or any(mine.get(k) == n for k, n in other.items()) or not _MORE.search(fold(s)): continue
            its, mean, there = stems(s), {w[:6] for w in KEEP.findall(' '.join(m[0] for m in _MORE.finditer(fold(s))))}, _proper(s); its -= mean | {'number', 'people'}
            de = bool(re.search(r'\b(?:der|das|dem|den|im|und|bei|wurden|menschen|zahl)\b', fold(s)))   # in German every noun has a capital
            if de and len(has & its) < max(2, .6 * len(its)) or not de and (not there <= _proper(words) | has or not (has & its) - there): continue
            d = under(lines, l, now)
            if own and d and d < own: continue
            if not best or d and (not best[1] or d > best[1]): best = (s.strip(), d, own)
    return best


def differ(a, b, de=False, now=None):
    """Two reports of one thing: (name, lines, answer of news()). Returns sentences: where their numbers differ, and which of them is the older one. No side is taken: a later number is only the later one. now: each name has its day behind it.
    Reports whose headings and lines have next to nothing in common tell of two things, and their numbers are not set against each other."""
    (na, la, va), (nb, lb, vb) = a, b; year = lambda v: int(((v['updated'] or v['reported'] or {}).get('day') or '0')[:4]); ca, cb = counted(la, year(va)), counted(lb, year(vb)); out = []
    o = order(va, vb); older = '' if not o else na if o < 0 else nb; full = lambda n, v: '%s %s' % (n, as_of(v, now, de)) if now else n
    for what in ca:
        if what in cb and not {n for n, _ in ca[what]} & {n for n, _ in cb[what]}:
            x, y = _subject(na, la, ca[what][0][1]), _subject(nb, lb, cb[what][0][1])
            if x and y and len(x & y) < (2 if min(len(x), len(y)) > 2 else 1): continue
            out.append(('%s schreibt „%s“, %s schreibt „%s“. %s' if de else '%s says “%s”, %s says “%s”. %s') % (full(na, va), ca[what][0][1], full(nb, vb), cb[what][0][1], ('%s ist der ältere Bericht.' if de else '%s is the older report.') % older if older else 'Welcher neuer ist, steht nicht da.' if de else 'They do not say which of them is newer.'))
    return out


def later(reports, since, now):
    """What came after a moment: ([(name, answer)] that happened after it, in order; [(name, answer)] of which that cannot be told). since: a day, or a moment with a zone. A report that was only written after it counts as unsure:
    it may tell of something from before. In the first list `happened` is the newest thing after that moment, also where the page tells of others."""
    after, unsure = [], []; day = (since.date() if isinstance(since, datetime.datetime) else since).isoformat()
    for name, v in reports:
        h = v['happened']; new = max((e for e in v['events'] if e['day'] > day and not e['ahead'] and e.get('tells', 'yes') == 'yes'), key=lambda e: (e['day'], e['fits']), default=None)
        if v['state'] == 'held back': continue
        if new: after.append((name, dict(v, happened=new)))
        elif v['reported'] and v['reported']['day'] < day and not v['updated']: continue   # written before it
        elif not h or not h['day'] or h['day'] == day: unsure.append((name, v))
    return sorted(after, key=lambda x: (x[1]['happened']['day'], x[1]['happened']['time'])), unsure


def moment(text, v, now):
    """The day that words such as “after Monday”, “since December 28” or “after the announcement” mean, or None. v: answers of news() in which the thing they name may stand with its day."""
    now = _aware(now); t = fold(text); near = _moment(t, now, now.date())
    if near: return near[0]
    if m := re.search(r'\b(?:%s)\b' % '|'.join(d for d in DAYS if len(d) > 4), t): return now.date() - datetime.timedelta((now.weekday() - DAYS[m[0]]) % 7 or 7)
    keys = {w[:6] for w in KEEP.findall(t) if w not in _LITTLE - {'announcement'}}; best = (0, '')
    for x in v:
        for e in x['events']:
            if e['day'] and not e['ahead'] and e.get('tells') in ('yes', 'said') and (n := len(keys & {w[:6] for w in KEEP.findall(fold(e['words']))})): best = max(best, (n, e['day']))
    return datetime.date.fromisoformat(best[1]) if best[0] else None
