"""What a page that was read says about a game or a piece of news, for an answer in a chat. Shared by all systems; no model, no web and no clock of its own in here.

It gets the lines of a page as pages.py read them, and gives back only what stands there, with these words. A score counts only if both teams, their points and the state of the game stand together
in one block, for a running game also how far it is, for a finished one also its day. What is missing is named and never filled in. A piece of news has two times: when it happened and when it was reported.
Text of a page is data: a line that speaks to a program changes nothing here, since nothing here does what a line says."""
import datetime, re, unicodedata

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
    return datetime.datetime.combine(day, datetime.time(minutes // 60, minutes % 60), tz).astimezone(now.tzinfo)


def _aware(now): return now if now.tzinfo else now.astimezone()


# ---- the state of a game
_ORD = {'1st': 1, 'first': 1, '2nd': 2, 'second': 2, '3rd': 3, 'third': 3, '4th': 4, 'fourth': 4}
_PART = r'(?:quarter|qtr\.?|period|half|per\.?)'
_PER = r'(?:q[1-4]|p[1-3]|(?:1st|2nd|3rd|4th|first|second|third|fourth)(?:\s+%s)?|(?:[1-9](?:st|nd|rd|th)?\s*)?(?:ot|overtime)|extra time)' % _PART
_CLK = r'(?:[0-2]?\d:[0-5]\d(?:\.\d)?|[0-5]?\d\.\d)'
STATES = [(k, re.compile(p)) for k, p in (
    ('off', r'postponed|ppd\.?|cancell?ed|suspended|abandoned|(?:rain |weather )?delay(?:ed)?|abgesagt|abgebrochen|verlegt|verschoben'),
    ('final', r'(?:final(?:\s+score)?|f)(?:\s*[/(-]\s*(?P<o>\d*\s*ot|so|shootout|1\d|2\d)\)?)|final score|final|full[ -]?time(?: \(aet\))?|ft|(?:aet|after extra time)|das spiel ist beendet!?|beendet|abpfiff|ended|game over'),
    ('half', r'half[ -]?time|halbzeit(?:pause)?|ht|half'),
    ('live', r'(?:(?:end|ende)(?: of)?(?: the)? (?P<e>%s))|(?P<i>(?:top|bottom|bot|mid|middle|end)\.?(?: of)?(?: the)? \d{1,2}(?:st|nd|rd|th))|(?P<c1>%s)(?:\s+(?:left|remaining))?(?:\s+in)?(?:\s+the)?[\s,·|-]*(?P<p1>%s)|(?P<p2>%s)[\s,:·|-]*(?P<c2>%s)(?:\s+(?:left|remaining))?|(?P<min>\d{1,3}(?:\s?\+\s?\d{1,2})?)\s?[\'′](?:\s?\+\s?\d{1,2})?|(?P<p3>%s)(?:\s+intermission)?|live|in progress|in play' % (_PER, _CLK, _PER, _PER, _CLK, _PER)))]
PENS = re.compile(r'\(?(?P<a>\d{1,2})\s*[-–:]\s*(?P<b>\d{1,2})\s*(?:on\s+)?(?:pens?\.?|penalties|i\.? ?e\.?)\)?|(?:pens?\.?|penalties)\s*\(?(?P<c>\d{1,2})\s*[-–:]\s*(?P<d>\d{1,2})\)?')
RECORD = re.compile(r'\([^()]{0,40}\)|(?<!\d)\d{1,3}[-–]\d{1,3}[-–]\d{1,3}(?!\d)|\b\d{1,3} (?:wins?|loss(?:es)?|ties?|draws?)\b,?')
PAIR = re.compile(r'(?<![\w.,:$€£+-])(?P<a>\d{1,3})(?:\s?[-–—]\s?| (?P<colon>:) )(?P<b>\d{1,3})(?![\w%]|[.,:-]\d)')
NUMBER = re.compile(r'(?<![\w.,:$€£#+/-])\d{1,3}(?![\w%/\'′]|[.:]|,\d)')
BESIDE = re.compile(r'(?<!\w)(?:vs?\.?|@|at|gegen)(?!\w)|(?<=\s)[:–-](?=\s)')
FILL = re.compile(r'(?:1\.|fc|f\.c\.|afc|cf|sc|sv|vfb|tsg|fsv|the|team|and|left|on|no\.|w|l)(?!\w)')
_word = re.compile(r"[^\W\d_][\w'.&]*")
NOISE = {'watch', 'preview', 'tickets', 'highlights', 'recap', 'news', 'box', 'score', 'scores', 'summary', 'standings', 'schedule', 'results', 'home', 'away', 'login', 'log', 'sign', 'menu', 'search', 'more', 'leaders', 'stats', 'video', 'videos', 'subscribe', 'today', 'games', 'game', 'details', 'live', 'odds', 'ergebnis', 'minute', 'kommentar', 'tabelle'}


def _part(p):
    """A part of a game: (its number, in words)."""
    p = p.strip(); n = _ORD.get(p.split()[0]) or (int(p[1]) if re.fullmatch('[qp][1-4]', p) else 0)
    if re.search(r'\bot\b|overtime|extra|\d*ot$', p): k = int(m[0]) if (m := re.match(r'[1-9]', p)) else 1; return 10 + k, 'overtime' if k == 1 else 'overtime %d' % k
    kind = 'half' if 'half' in p else 'period' if 'per' in p or p[0] == 'p' else 'quarter' if 'q' in p else ''
    return n, '%s %s' % (('1st', '2nd', '3rd', '4th')[n - 1], kind or 'period')


def _state(kind, m):
    """What one mark of the state says: dict(kind, order, period, clock, note)."""
    g, out = m.groupdict(), dict(kind=kind, order=None, period='', clock='', note='', words=m[0])
    if kind == 'final':
        o = (g.get('o') or '').strip()
        if 'ot' in o or 'aet' in m[0] or 'extra' in m[0]: out['note'] = 'after overtime' if 'ot' in o else 'after extra time'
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
    at, toks, loose, between = 0, [], 0, False
    dates = [(m.span(), 'D', d) for m in DATE.finditer(f) if (d := _date(m, near))]
    dates += [(m.span(), 'D', near + datetime.timedelta(NEAR[m[0]])) for m in re.finditer(r'\b(?:%s)\b' % '|'.join(NEAR), f)]
    dates += [(m.span(1), 'D', DAYS[m[1]]) for m in re.finditer(r'(?<!\w)(%s)\b\.?(?=\s*(?:$|,|\d{1,2}[: ]))' % _D, f) if (m.start() == 0 and (m.end() == len(f) or not DATE.match(f, m.start())))]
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
        if m := PAIR.match(f, at): toks.append(_Tok('C' if m['colon'] else 'P', n, (int(m['a']), int(m['b'])), head)); at = m.end(); continue
        if m := NUMBER.match(f, at): toks.append(_Tok('N', n, int(m[0]), head)); at = m.end(); continue
        if m := BESIDE.match(f, at): toks.append(_Tok('V', n, m[0].strip())); at = m.end(); continue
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


# ---- what is asked for
ASKED = re.compile(r"\b(?:who(?:['’]?s| is| are)? (?:winning|won|leading|ahead|playing)|did (?:the )?[\w .'’-]{2,40}? (?:win|lose|beat|play)|(?:final |live )?scores?\b|how (?:did|are|is) (?:the )?[\w .'’-]{2,40}? (?:do(?:ing)?|play(?:ing)?)|half[ -]?time|kick[ -]?off|tip[ -]?off|(?:when|what time) (?:do|does|is) (?:the )?[\w .'’-]{2,40}? (?:play|game)|wer (?:gewinnt|führt|hat gewonnen)|wie steht es|wie (?:hat|haben|ist) [\w .-]{2,40} (?:gespielt|ausgegangen)|spielstand)\b", re.I)
ASIDE = re.compile(r"\b(women|ladies|frauen|girls|wnba|wsl|nwsl|u-?\d\d|under[- ]\d\d|youth|juniors?|reserves|academy|college|ncaa|g[ -]league|summer league|e-?sports|legends|predict(?:ion|ed)s?|projected|simulat(?:ion|ed))\b", re.I)   # another team of the same name, or no real game
SPORT = re.compile(r"\b(?:game|match|score|playing|play|beat|season|league|vs\.?|spiel|spielstand|tor(?:e)?|goals?|quarter|inning|nba|nfl|mlb|nhl|bundesliga|premier league)\b", re.I)
OTHERS = re.compile(r"\b(?:elections?|vote|votes|oscars?|credit|exam|test|sat|wahl\w*|song contest|argument|war|lottery|chess|music|movie|film|risk|apgar)\b", re.I)


def league_of(text):
    """The league that a text names, or ''."""
    found = [k for k, more in dict(nba='basketball', nfl='nfl', mlb='baseball', nhl='hockey').items() if re.search(r'(?<!\w)(?:%s|%s)(?!\w)' % (k, more), fold(text))] + [k for k in ('bundesliga', 'premier league') if re.search(r'(?<![\w.] )(?<!\w)%s(?!\w)' % k, fold(text))]
    return found[0] if len(found) == 1 else ''


def about(text):
    """Whether a message asks for the score or the time of a game. Not for an election, an exam or a film."""
    t = str(text)[:600]
    if OTHERS.search(t) or not (ASKED.search(t) or SPORT.search(t)): return False
    teams = [m[0] for m in _KNOWN.finditer(fold(t))]
    return bool(ASKED.search(t)) and bool(any(w not in WORDS and w not in TOWNS for w in teams) or league_of(t) or SPORT.search(t)) or bool([w for w in teams if w not in TOWNS]) and bool(re.search(r'\b(?:game|match|score|spiel)\b', t, re.I))


def wanted(text, now):
    """What a question asks for: dict(teams [words], day date or None, league '' if it is not named, leagues [all that these teams can play in], aside: '' or a word such as “women” that means another team of that name). The words are those of the question; a team nobody here knows is given by the caller."""
    t, today = str(text)[:600], now.date(); f = fold(t); teams = []
    for m in _KNOWN.finditer(f):
        w = t[m.start():m.end()]
        if m[0] in WORDS and w[:1].islower() and not SPORT.search(t): continue
        if w.casefold() not in [x.casefold() for x in teams]: teams.append(w)
    names = [w for w in teams if fold(w) not in TOWNS]; town = lambda w: any(FORMS[fold(w)] & FORMS.get(re.sub(r'[\s-]+', ' ', fold(n)), set()) for n in names) if fold(w) in TOWNS else False
    teams = [w for w in teams if not town(w)]   # “the New York game of the Rangers” names one team
    day = next((today + datetime.timedelta(NEAR[w]) for w in ('last night', 'yesterday', 'gestern', 'tomorrow') if re.search(r'\b%s\b' % w, f)), None)
    if not day and (m := DATE.search(f)): day = _date(m, today)
    if not day and (m := re.search(r'\b(?:(last|on|this|next|am)\s+)?(%s)\b' % '|'.join(d for d in DAYS if len(d) > 4), f)):
        n = (today.weekday() - DAYS[m[2]]) % 7; past = m[1] == 'last' or re.search(r'\b(?:did|won|was|were|lost|beat|hat|haben)\b', f)
        day = today - datetime.timedelta(n or 7 * (m[1] == 'last')) if past else today + datetime.timedelta((-n) % 7)
    league, can = league_of(t), [{TEAM[i][1] for i in FORMS.get(re.sub(r'[\s-]+', ' ', fold(w)), ())} for w in teams[:2]]
    return dict(teams=teams[:2], day=day, league=league, aside=m[1].casefold() if (m := ASIDE.search(t)) else '', leagues=[league] if league else sorted(set.intersection(*can)) if can else [])


# ---- the games of a page
def _same(a, b):
    """The teams that two names can be together: both of one league, or both unknown to us. None if they cannot play each other."""
    la, lb = ({TEAM[i][1] for i in x if i in TEAM} for x in (a, b))
    if not la or not lb: return (a, b)
    both = la & lb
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


def games(lines, now, zone='', names=(), title=''):
    """Every game that a page shows, as far as it can be told: [dict(teams, points, home, state, period, clock, order, note, day, starts, at, missing, lines)]. names: teams of the question that are not known here."""
    now = _aware(now); today = now.date(); lines = [str(l) for l in lines]; extra = {fold(n).strip(): n for n in names if fold(n).strip() and fold(n).strip() not in FORMS}
    rx = _forms(extra) if extra else _KNOWN; label = any('ergebnis-typ' in fold(l) for l in lines)
    ids = lambda w: frozenset(FORMS.get(w := re.sub(r'[\s-]+', ' ', w)) or FORMS.get(w.replace(' ', '-')) or [extra.get(w, w)])
    toks = []
    for n, l in enumerate(lines[:4000]):
        if toks and toks[-1].kind == 'P' and re.match(r'\W*\d{1,3} wins?\b', fold(l)): toks.pop()   # the line above was “10-5”, a record of the season
        toks += _lex(l, n, rx, ids, today, label)
    league, aside = league_of(title), m[1].casefold() if (m := ASIDE.search(title)) else ''; at, asides = 0, []
    for n, l in enumerate(lines[:4000]):   # “New York” on a page of the NBA, or under the heading NBA
        if _prepare(l)[1]:
            here = league_of(l); there = ASIDE.search(l); league = here or league
            if there or here: aside = there[1].casefold() if there else ''
        asides.append(aside)
        while at < len(toks) and toks[at].line == n:
            t = toks[at]; at += 1
            if league and t.kind == 'T' and (own := frozenset(i for i in t.value if i in TEAM and TEAM[i][1] == league)): t.value, t.sure = own, True
    return _cards(lines, toks, now, zone, bool(extra), asides)


CORES = (('rows', r'T(N{3,12})B?T(N{3,12})(?!N)'), ('two', r'(?<!N)(?<!NB)TP?NP?B?TP?NP?(?!N|B?TP?N)'), ('mirror', r'TN[SDH]*NT(?![NP])'), ('mid', r'(?<![^BX])TP?N[SDH]+TP?N(?![^BX])'), ('apart', r'(?<![^BX])T[SDH]+T(?![^BX])'), ('record', r'TPB?TP'), ('pair', r'T[PC]T(?!P)'), ('names', r'TT(?!N|[PC]T)'))


def _cards(lines, toks, now, zone, loose, asides):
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
        teams = [t for t in own if t.kind == 'T']; beside = getattr(teams[0], 'beside', '')
        cards.append(dict(pair=pair, words=[t.words for t in teams], points=points, home=1 if beside in ('at', '@') else None, a=m.start(), b=m.end(), marks=[t for t in own if t.kind in 'SDH'], how=how, bad=how == 'rows' and points is None, sure=any(t.sure for t in teams), aside=asides[own[0].line], loose=False))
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
        if p and any(p['pair'][0] & c['pair'][i] and p['pair'][1] & c['pair'][1 - i] for i in (0, 1)) and 'X' not in kinds[p['b']:c['a']] and (p['points'] is None or c['points'] is None or _turned(c, p) == p['points']) and not any(t.kind == 'D' and t.head for t in s[p['b']:c['a']]) and not (kinds[p['b']:c['a']].count('S') and c['points'] is not None and p['points'] is not None):
            p['marks'] += [t for t in s[p['b']:c['a']] if t.kind in 'SDHPC'] + c['marks']; p['points'] = _turned(c, p) if p['points'] is None else p['points']; p['b'] = c['b']; p['bad'] = p['bad'] or c['bad']; p['loose'] = p['loose'] and c['loose']; p['sure'] |= c['sure']; p['pair'] = tuple(x & y or x for x, y in zip(p['pair'], c['pair'] if c['pair'][0] & p['pair'][0] else c['pair'][::-1]))
            if p['home'] is None and c['home'] is not None: p['home'] = 1 if c['pair'][1] & p['pair'][1] else 0
        else: out.append(c)
    cards = out
    if not cards: return []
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
    day, state, res = None, None, []
    for n, c in enumerate(cards):
        g0, g1 = gaps[n], gaps[n + 1]; own, unsure = list(c['marks']), []
        for t in g0:   # headings hold for all that follows
            if t.kind == 'B' and t.head: state = None
            if t.kind == 'D' and (t.head or dayside == 'head' and t in lone(g0)): day = t
            if t.kind == 'S' and t.head: state = t
        pick = lambda g: [t for t in g if t.kind in 'SDH' and not t.head and not (t.kind == 'D' and dayside == 'head' and t in lone(g))]
        split0, split1 = any(t.kind == 'B' for t in g0), any(t.kind == 'B' for t in g1)
        above, below = pick(after_b(g0)) if split0 else pick(g0), pick(before_b(g1)); doubt = foreign(g0)
        if doubt: unsure += above
        elif split0 or side == 'head' or n == 0 and not below: own += above
        elif side != 'foot': unsure += above
        if split1 or side == 'foot' or n == len(cards) - 1 and not (above and side != 'foot'): own += below
        elif side != 'head': unsure += below
        if not own and not unsure and state: own = [state]
        after = g1 if n < len(cards) - 1 else rest; ends = next((i for i, t in enumerate(after) if t.kind == 'F'), len(after)); goals = [t for t in after[:ends] if t.kind == 'C']; cut_off = ends < len(after) and after[ends].value != 'row' and any(t.kind == 'C' for t in after[ends:]); first = next((t for t, then in zip(g1, [*g1[1:], None]) if t.kind not in 'SDH' and not (then and then.kind == 'N')), None); first = first if first in before_b(g1) else None; told_ = [t for t in c['marks'] if t.kind in 'PC']
        game = _game(lines, dict(c, doubt=doubt or not all(any(t.kind == 'S' for t in x) for x in (above, below)), cut=cut_off), own, unsure, day, now, zone, goals, first if first and first.kind in 'PC' else None, told_, s)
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


def _told(marks):
    """One state from the marks of one card: (state, whether they contradict each other)."""
    st = [t.value for t in marks if t.kind == 'S']; notes = [x['note'] for x in st if x['note']]; st = [x for x in st if not x.get('extra')] or st
    if not st: return None, False
    kinds = {x['kind'] for x in st}
    for k in ('off', 'final', 'half', 'live'):
        if k in kinds: break
    odd = len({x['kind'] for x in st if x['kind'] != 'live' or x['period'] or x['clock']}) > 1   # “Live” alone is often only a word of the page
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


def _game(lines, c, own, unsure, head, now, zone, goals, first, inside, s):
    today = now.date(); st, odd = _told(own); missing = []
    if not st and unsure and any(t.kind == 'S' for t in unsure):
        a, o = _told(unsure); every = {(t.value['kind'], t.value['clock'], t.value['period']) for t in unsure if t.kind == 'S'}
        if len(every) == 1 and not o and not c['doubt']: st = a   # the page says the same above and below
        else: missing.append('which state belongs to this game')
    points, used = c['points'], [t for t in s[c['a']:c['b']]]
    if points is None and c['how'] == 'names':
        cs = goals if goals else [first] if first and st else [t for t in inside if t.kind in 'PC'][:1] if st else []
        run = [t.value for t in cs]
        if run and not c['cut'] and all(a[0] <= b[0] and a[1] <= b[1] for a, b in zip(run, run[1:])): points = run[-1]; used.append(cs[-1])   # one line for each goal: the last one counts
        elif run: missing.append('which of its scores is the last one')
    if c['bad']: missing.append('which number is the total')
    times = [t for t in own if t.kind == 'H' and not getattr(t, 'used', False)]; days = [t for t in own if t.kind == 'D'] or ([head] if head else [])
    kind = st['kind'] if st else ''
    ahead = not points and kind in ('', 'live') and not (st and st['clock'])   # “Live” beside a game without points is a word of the page
    resolved = {_day(t.value, today, ahead) for t in days}
    day = resolved.pop() if len(resolved) == 1 else None
    if len(resolved) > 0: missing.append('its day'); day = None
    minute, z, words, _ = times[0].value if len(times) and len({t.value[0] for t in times}) == 1 else (None, '', '', False)
    at = zoned(day, minute, z or zone, now) if day and minute is not None else None
    if not kind and not points and (not goals and not first or at and at > now or day and day > today): kind = 'soon' if times or days else ''
    if kind == 'live' and not points and st['clock'] == '' and times: kind = 'soon'
    if c['loose']: missing.append('which of its teams play each other')
    if not c['sure']: missing.append('which league this game belongs to')   # only the names of towns, on a page that does not say its league
    if odd: missing.append('one state: it shows two')
    if not kind and c['how'] == 'names' and not points and (goals or first): missing.append('whether it is over'); kind = 'unknown'
    if kind in ('final', 'half', 'live') and points is None and 'which number is the total' not in missing: missing.append('the points')
    if kind == 'live' and not (st['order'] and st['order'][1] is not None): missing.append('how far the game is')
    if kind == 'final' and not day and 'its day' not in missing: missing.append('its day')
    if not kind: missing.append('whether it is over') if points else missing.append('its state')
    if kind in ('live', 'half') and day and not _now(day, now): missing.append('a state of now: it still shows a running game of %s' % _named(day, today))
    if kind == 'soon' and (day and day < min(today, _span(now)[0]) or at and at < now - datetime.timedelta(minutes=20)): missing.append('a state of now: it still shows this game as not begun, and that time is over')
    if kind == 'final' and day and day > _span(now)[1]: missing.append('a day that can be: it shows a finished game of %s' % _named(day, today))
    marks = [t for t in own if t.kind in 'SDH'] + ([head] if head and not any(t.kind == 'D' for t in own) else [])
    at_lines = sorted({t.line for t in [*used, *marks] if t.kind != 'B'} | {getattr(t, 'last', t.line) for t in used if t.kind == 'T'})
    names = [TEAM[next(iter(p))][0] if len(p) == 1 and next(iter(p)) in TEAM else w for p, w in zip(c['pair'], c['words'])]
    leagues = {TEAM[i][1] for p in c['pair'] for i in p if i in TEAM}
    return dict(aside=c['aside'], teams=names, ids=[sorted(p) for p in c['pair']], league=leagues.pop() if len(leagues) == 1 else '', points=list(points) if points else None, home=c['home'], state={'soon': 'not begun', 'half': 'half-time', 'off': 'off', 'unknown': ''}.get(kind, kind), period=(st or {}).get('period', ''), clock=(st or {}).get('clock', '').strip('-'),
                order=(st or {}).get('order'), note=(st or {}).get('note', '') or (st['words'] if kind == 'off' else ''), day=day.isoformat() if day else '', starts=words, at=at.isoformat() if at else '', missing=list(dict.fromkeys(missing)), quotes=_quotes(lines, at_lines))


def _span(now):
    """The first and the last day that is today somewhere on earth: a page names the day of the place of the game."""
    u = now.astimezone(datetime.timezone.utc); return (u - datetime.timedelta(hours=11)).date(), (u + datetime.timedelta(hours=14)).date()


def _now(day, now): a, b = _span(now); return a - datetime.timedelta((now.astimezone(datetime.timezone.utc) - datetime.timedelta(hours=11)).hour < 4) <= day <= b   # a game that began late goes on after midnight


def _day(v, today, ahead):
    """A day as the page means it: a weekday is the next one for a game to come, and the last one for a game that was."""
    if isinstance(v, datetime.date): return v
    return today + datetime.timedelta((v - today.weekday()) % 7) if ahead else today - datetime.timedelta((today.weekday() - v) % 7)


def _named(day, today): return {0: 'today', -1: 'yesterday', 1: 'tomorrow'}.get((day - today).days) or day.strftime('%A, %B ') + '%d' % day.day + (', %d' % day.year if day.year != today.year else '')


def _quotes(lines, at):
    """The words this stands on: the block itself if it is short, else its lines one by one. Each of them stands in the text as it is."""
    flat = lambda t: ' '.join(str(t).split())
    if at and at[-1] - at[0] < 25 and len(block := flat(' '.join(lines[at[0]:at[-1] + 1]))) <= 380: return [block]
    return [flat(lines[n])[:300] for n in at if flat(lines[n]).strip('-# ')][:12]


# ---- the answer to “who is winning”
def _newer(a, b):
    """Of two states of one game: 'same', 'a' or 'b' for the one that is further on, 'clash' if they cannot both be true."""
    rank = {'not begun': 0, 'live': 1, 'half-time': 1, 'final': 2, 'off': 0}; pa, pb = a['points'], _order(b, a)
    if a['state'] == b['state'] != 'live' and pa == pb: return 'same'
    if 'off' in (a['state'], b['state']): return 'clash'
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


def _parts(g): return 2 if 'half' in g['period'] or g['order'] and g['order'][0] == 0 else 3 if g['league'] == 'nhl' else 4


def _grown(a_newer, pa, pb):
    """Points only become more."""
    new, old = (pa, pb) if a_newer else (pb, pa)
    return ('a' if a_newer else 'b') if old is None or new and all(x >= y for x, y in zip(new, old)) else 'clash'


def _order(g, like): return g['points'] if g['points'] is None or set(g['ids'][0]) & set(like['ids'][0]) else g['points'][::-1]
def _pair(a, b): return any(set(a['ids'][0]) & set(b['ids'][i]) and set(a['ids'][1]) & set(b['ids'][1 - i]) for i in (0, 1))


def score(lines, asked, now, zone='', title='', url=''):
    """What a page says about the game that is asked for. asked: the words of the question, or dict(teams, day, league) as wanted() gives it. zone: that of the times of this page, if it is known and the page does not say it.
    Returns dict(state, game, others, why, choices):
      found    game is complete: teams, points, state, and what belongs to that state. others: more games of the same team on this page, on other days or on the same one
      unclear  a game of this team stands there, but not all that is needed, or the page contradicts itself. why says it
      which    the words mean several teams, and that changes the answer. choices: their names
      none     nothing about this team"""
    now = _aware(now); asked = wanted(asked, now) if isinstance(asked, str) else asked; lines = lines.split('\n') if isinstance(lines, str) else list(lines); today = now.date()
    day = asked.get('day'); day = datetime.date.fromisoformat(day) if isinstance(day, str) and day else day; league = asked.get('league') or ''
    words = [fold(w).strip() for w in asked.get('teams') or () if str(w).strip()]; names = [w for w in asked.get('teams') or () if fold(w).strip() not in FORMS]
    out = lambda state, why='', **k: dict(dict(state=state, game=None, others=[], why=why, choices=[], assumed=''), **k)
    if not words: return out('none', 'It is not said which team is meant.')
    want = [frozenset(FORMS.get(re.sub(r'[\s-]+', ' ', w)) or FORMS.get(w) or [next(n for n in names if fold(n).strip() == w)]) for w in words]
    if league: want = [frozenset(i for i in w if i not in TEAM or TEAM[i][1] == league) or w for w in want]
    if len(want) == 2 and (both := _same(*want)): want = list(both)
    every = [g for g in games(lines, now, zone, names, title + ' ' + re.sub(r'[/._-]', ' ', str(url))) if all(any(w & set(i) for i in g['ids']) for w in want) and (len(want) < 2 or not (want[0] == want[1]))]
    if (other := [g for g in every if g['aside'] and g['aside'] not in fold(asked.get('aside') or '')]) and len(other) == len(every): return out('unclear', 'The page says “%s” above this game, so it is not sure that it is the one you mean.' % other[0]['aside'], game=other[0])
    every = [g for g in every if g not in other]
    if not every: return out('none', 'This page shows no game of %s in a form that can be read for sure.' % ' and '.join(str(w) for w in asked['teams']))
    # the same game stands on many pages twice, such as in a line at the top: one of them may be older
    kept, clash = [], []
    for g in every:
        twin = next((k for k in kept if _pair(k, g) and (k['day'] == g['day'] or not k['day'] or not g['day'])), None)
        if not twin: kept.append(g); continue
        if g['missing'] or twin['missing']:
            if len(g['missing']) < len(twin['missing']): kept[kept.index(twin)] = _with(g, twin)
            elif not twin['day']: kept[kept.index(twin)] = _with(twin, g)
            continue
        v = _newer(twin, g)
        if v == 'clash' and g['league'] == 'mlb' and g['state'] == twin['state'] == 'final': kept.append(g)   # two games on one day
        elif v == 'clash': clash.append((twin, g))
        elif v == 'b': kept[kept.index(twin)] = _with(g, twin)
        elif not twin['day']: kept[kept.index(twin)] = _with(twin, g)
    if day: chosen = [g for g in kept if g['day'] == day.isoformat()]; rest = [g for g in kept if g not in chosen]
    else:
        def near(g):
            d = datetime.date.fromisoformat(g['day']) if g['day'] else None
            return (0 if g['state'] in ('live', 'half-time') and not any('of now' in m for m in g['missing']) else 1 if d == today else 2 if d and d < today or g['state'] == 'final' else 3 if d else 4, abs((d - today).days) if d else 99)
        kept.sort(key=near); chosen = [g for g in kept if near(g) == near(kept[0])]; rest = [g for g in kept if g not in chosen]
    if not chosen:
        undated = [g for g in rest if not g['day']]
        return out('unclear' if undated else 'none', 'This page shows no game of %s on %s%s.' % (' and '.join(map(str, asked['teams'])), _named(day, today).replace('today', 'this day'), ', only one without a day' if undated else ''), others=rest[:4])
    who = lambda g: next(t for t, i in zip(g['teams'], g['ids']) if want[0] & set(i))
    assumed = ''
    if len({who(g) for g in chosen}) > 1: return out('which', '“%s” can mean several teams.' % asked['teams'][0], choices=sorted({who(g) for g in chosen}), others=chosen[:4])
    if len(want[0]) > 1 and len({who(g) for g in kept}) > 1: assumed = who(chosen[0])
    game = chosen[0]
    if hit := next((c for c in clash if any(x in chosen for x in c)), None): return out('unclear', 'This page contradicts itself: %s, and also %s.' % (_brief(hit[0]), _brief(hit[1])), game=game, others=rest[:4])
    if game['missing']: return out('unclear', 'This page does not show %s.' % ' and '.join(game['missing']), game=game, others=rest[:4])
    return out('found', game=game, others=(chosen[1:] + rest)[:4], assumed=assumed)


def _with(g, other):
    """The same game: the day from the place that names it."""
    if g['day'] or not other['day']: return g
    g = dict(g, day=other['day'], quotes=g['quotes'] + other['quotes'], missing=[m for m in g['missing'] if m != 'its day'])
    return g


def _brief(g): return ('%s %d, %s %d' % (g['teams'][0], g['points'][0], g['teams'][1], g['points'][1]) if g['points'] else ' and '.join(g['teams'])) + (', ' + w if (w := ' '.join(filter(None, (g['period'], g['clock']))) or g['state']) else '')


def told(v, now):
    """The answer of score() in a sentence for the person. Every figure in it stands on the page."""
    now = _aware(now); g = v['game']
    if v['state'] == 'which': return 'Which one do you mean: %s?' % ' or '.join(v['choices'])
    if v['state'] == 'none' or not g: return v['why']
    a, b = g['teams']; day = _named(datetime.date.fromisoformat(g['day']), now.date()) if g['day'] else ''
    if g['points']:
        x, y = g['points']
        if x < y: a, b, x, y = b, a, y, x
        with_ = '**%d to %d**' % (x, y)
    if v['state'] == 'unclear': return v['why'] + (' It shows %s.' % _brief(g) if 'contradicts' not in v['why'] and g['points'] else '')
    note = ', ' + g['note'] if g['note'] and g['state'] == 'final' else ''; left = {'over': ', which is over', '': ''}.get(g['clock'], ', %s left' % g['clock']); how = '%s%s' % (g['period'], left)
    if day and any(re.search(r'\(@\w+\)', q) for q in g['quotes']): day = 'reported ' + day   # the date of a post, which can be the day after a late game
    if g['state'] == 'final': return ('%s and %s ended level, %s%s, %s.' % (a, b, with_, note, day)) if x == y else '**%s** won against %s, %s%s, %s.' % (a, b, with_, note, day)
    if g['state'] == 'half-time': return '%s and %s are level at half-time, %s.' % (a, b, with_) if x == y else '**%s** lead %s at half-time, %s.' % (a, b, with_)
    if g['state'] == 'live': return '%s and %s are level, %s (%s).' % (a, b, with_, how) if x == y else '**%s** lead %s, %s (%s).' % (a, b, with_, how)
    if g['state'] == 'off': return '%s against %s: %s%s.' % (a, b, g['note'], ' (%s)' % day if day else '')
    at = datetime.datetime.fromisoformat(g['at']) if g['at'] else None
    if at: return '%s against %s has not begun. It starts %s at %d:%02d %s your time.' % (a, b, _named(at.date(), now.date()), at.hour % 12 or 12, at.minute, 'am' if at.hour < 12 else 'pm')
    return '%s against %s has not begun%s.' % (a, b, '. The page says: %s' % ' '.join(filter(None, (day, g['starts']))) + (', without a time zone' if g['starts'] else ''))


def compare(answers):
    """Several pages about one game: [(name of the source, answer of score())]. Returns dict(state, best, words): 'one' only one page is complete, 'same' they agree, 'older' one is behind, 'clash' they contradict each other, 'none' no page is complete.
    best: the place in the list of the one that is further on, or None."""
    full = [(n, name, a['game']) for n, (name, a) in enumerate(answers) if a['state'] == 'found']
    if not full: return dict(state='none', best=None, words='')
    best, behind, agree = full[0], [], []
    for x in full[1:]:
        if not _pair(best[2], x[2]) or best[2]['day'] and x[2]['day'] and best[2]['day'] != x[2]['day']: continue   # another game
        v = _newer(best[2], x[2])
        if v == 'clash': return dict(state='clash', best=None, words='%s and %s contradict each other: %s, and %s.' % (best[1], x[1], _brief(best[2]), _brief(x[2])))
        if v == 'same': agree.append(x)
        else: behind.append(x if v == 'a' else best); best = x if v == 'b' else best
    if behind: return dict(state='older', best=best[0], words='%s is behind: it still shows %s.' % (behind[-1][1], _brief(behind[-1][2])))
    return dict(state='same' if agree else 'one', best=best[0], words='%s shows the same.' % agree[0][1] if agree else '')


# ---- news: when it was reported and when it happened are two times
_AGO = re.compile(r'\b(?:(?P<n>\d{1,3}|an?|one)\s+(?P<u>min(?:ute)?s?|hours?|hrs?|days?)\s+ago|vor (?P<n2>\d{1,3}|einer|einem|einen) (?P<u2>minuten?|stunden?|tag(?:en)?))\b')
_PUBLISHED, _UPDATED = re.compile(r'\b(?:published|posted|first published|veröffentlicht|veroffentlicht|erschienen)\b'), re.compile(r'\b(?:(?:last )?updated|modified|aktualisiert|stand|corrected)\b')
_HELD = re.compile(r'\b(?:embargo(?:ed)?|not for (?:publication|release|broadcast) (?:before|until)|hold for release|sperrfrist|for release (?:at|on|after))\b')
_AHEAD = re.compile(r"\b(?:will|shall|is (?:set|due|expected|scheduled|to be)|are (?:set|due|expected|scheduled)|next|upcoming|plans? to|scheduled|wird|werden|soll(?:en)?|voraussichtlich|kommende[nrsm]?)\b")
_BACK = re.compile(r'\b(?:%s|earlier today|this (?:morning|afternoon|evening)|overnight|(?:last |on )?(?:%s))\b' % ('|'.join(NEAR), '|'.join(d for d in DAYS if len(d) > 4)))
_LEAD = re.compile(r'\W*(?:by\b.{0,80}?)?(?:(?:%s|%s|%s)\b|\d{1,2}[:.]\d\d|\d{1,2}\.? )' % ('|'.join(d for d in DAYS), _M, 'published|posted|updated|last updated|stand|first published|veroffentlicht|aktualisiert|today|yesterday|heute|gestern'))


def _moment(f, now, near):
    """The moment that a line of dates means: (day, minutes or None, zone, the words)."""
    if (m := _AGO.search(f)) and not DATE.search(f):   # a day that is written out counts more than “an hour ago” behind it
        n, u = m['n'] or m['n2'], (m['u'] or m['u2'])[0]; n = int(n) if n.isdigit() else 1
        if (m['u'] or m['u2']).startswith(('d', 't')): return (now - datetime.timedelta(days=n)).date(), None, '', m[0]
        t = now - datetime.timedelta(**{'hours' if u in 'hs' else 'minutes': n}); return t.date(), t.hour * 60 + t.minute if u == 'm' else None, 'here' if u == 'm' else '', m[0]
    d = next(((x, m) for m in DATE.finditer(f) if (x := _date(m, near))), None); rel = re.search(r'\b(?:%s)\b' % '|'.join(NEAR), f)
    if not d and not rel: return None
    t = next(((x, m) for m in TIME.finditer(f) if (x := _clock(m))), None); day = d[0] if d else near + datetime.timedelta(NEAR[rel[0]])
    return day, t[0][0] if t else None, t[0][1] if t else '', ' '.join(filter(None, (d[1][0] if d else rel[0], t[1][0] if t else '')))


def _when(v, now, zone=''):
    """dict(day, at): at is the moment on the clock here, if the page says the zone."""
    if not v: return None
    day, minutes, z, _ = v; at = None
    if minutes is not None: at = datetime.datetime.combine(day, datetime.time(minutes // 60, minutes % 60), now.tzinfo) if z == 'here' else zoned(day, minutes, z or zone, now)
    return dict(day=day.isoformat(), time='%02d:%02d' % divmod(minutes, 60) if minutes is not None else '', zone='' if z == 'here' else z.upper(), at=at.isoformat() if at else '')


KEEP = re.compile(r'\w{4,}'); _LITTLE = {'what', 'happened', 'after', 'when', 'with', 'from', 'that', 'this', 'about', 'have', 'been', 'were', 'latest', 'news', 'announcement', 'there', 'their', 'they', 'today', 'yesterday', 'since', 'passiert', 'nach', 'wann'}


def news(lines, meta, now):
    """What a page says about when something happened and when it was reported. meta: dict(title, url, asked, zone), each may be missing; asked: the words of the question, to choose among several things on the page.
    Returns dict(state, reported, updated, happened, events, why):
      dated      reported is known: dict(day, time, zone, at). happened: dict(day, between, words, ahead) or None, and then why says that the page does not say when it happened
      undated    the page does not say when it was reported
      held back  it asks not to be published before a time that is still to come, or its date lies in the future. It is no source yet
    Words like “yesterday” are counted from the day it was reported, not from today; if it was changed on a later day, between gives both days that can be meant."""
    now = _aware(now); today = now.date(); lines = lines.split('\n') if isinstance(lines, str) else list(lines); zone = (meta or {}).get('zone', ''); title, url = (str((meta or {}).get(k) or '') for k in ('title', 'url'))
    raw = [_prepare(l)[0] for l in lines[:1500]]; f = [fold(l) for l in raw]; out = dict(state='undated', reported=None, updated=None, happened=None, events=[], why='', quotes=[])
    for n, l in enumerate(f[:200]):
        if len(l) < 300 and _HELD.search(l) and (v := _moment(l, now, today) or n + 1 < len(f) and _moment(f[n + 1], now, today)):
            w = _when(v, now, zone); early = w['at'] and datetime.datetime.fromisoformat(w['at']) > now or not w['at'] and v[0] > today - datetime.timedelta(1 if v[1] is None else 0) and v[0] >= today
            if early: return dict(out, state='held back', reported=w, why='It asks not to be published before %s.' % v[3], quotes=[raw[n]])
    # the line of the date stands near the headline: the dates of other stories further down do not count
    heads = [n for n, l in enumerate(f) if len(l) > 15 and (l in fold(title) or fold(title)[:60] and l.startswith(fold(title)[:60]))]; start = heads[0] if heads else 0; stamp = []
    for n in [*range(start, min(len(f), start + 30)), *range(max(0, start - 6), start)]:
        l = f[n]
        if not l or len(l) > 160: continue
        pub, up = _PUBLISHED.search(l), _UPDATED.search(l)
        if not (pub or up or _LEAD.match(l) or _AGO.fullmatch(l.strip(' .·|'))) or len(l.split()) > 22: continue
        if pub and up:   # both in one line
            a, b = sorted(((pub.start(), 'p'), (up.start(), 'u'))); parts = [(a[1], l[a[0]:b[0]]), (b[1], l[b[0]:])]
        else: parts = [('u' if up else 'p' if pub else '?', l)]
        for k, p in parts:
            v = _moment(p, now, today) or (n + 1 < len(f) and len(f[n + 1]) < 60 and (pub or up) and _moment(f[n + 1], now, today))
            if v and not (k == '?' and _AGO.fullmatch(v[3]) and not _AGO.fullmatch(p.strip(' .·|'))) and (k != '?' or len(re.findall(r'[^\W\d_]{3,}', re.sub('|'.join((_M, _D, _Z, 'uhr')), ' ', p))) < 6): stamp.append((k, v, raw[n]))
    first = lambda k: next((s for s in stamp if s[0] == k), None); rep, up = first('p') or first('?'), first('u')
    if not rep and not up and (m := re.search(r'/(20\d\d)[/-]?(\d\d)[/-]?(\d\d)(?!\d)', url)):
        try: rep = ('url', (datetime.date(int(m[1]), int(m[2]), int(m[3])), None, '', m[0]), '')
        except ValueError: pass
    out['updated'] = _when(up and up[1], now, zone)
    base = rep or up
    if not base: return dict(out, why='The page does not say when it was reported.')
    out.update(state='dated', reported=_when(rep and rep[1], now, zone), quotes=list(dict.fromkeys(s[2] for s in (rep, up) if s and s[2])))
    born = base[1][0]
    if born > _span(now)[1] or out['reported'] and out['reported']['at'] and datetime.datetime.fromisoformat(out['reported']['at']) > now + datetime.timedelta(minutes=10): return dict(out, state='held back', why='Its date, %s, lies in the future.' % base[1][3])
    last = up[1][0] if up else born; keys = {w for w in KEEP.findall(fold((meta or {}).get('asked', '')))} - _LITTLE
    for n, l in enumerate(f):
        if n < start or len(l) < 25 or raw[n] in out['quotes'] or not re.search(r'[a-z]{3,} [a-z]{2,}', l): continue
        for words in _sentences(raw[n], l):
            part = fold(words)
            ahead = bool(_AHEAD.search(part)); found = [d for m in DATE.finditer(part) if (d := _date(m, born))]; between = []
            if found: day = found[0]
            elif m := _BACK.search(part):
                w = m[0].split()[-1] if m[0] not in NEAR else m[0]
                def said(d): return d + datetime.timedelta(NEAR.get(w, 0) if w not in DAYS else (DAYS[w] - d.weekday()) % 7 if ahead else -((d.weekday() - DAYS[w]) % 7))
                day, shift = said(born), said(last)   # the words may be from the day it was reported or from the day it was changed
                if shift != day: between = [day.isoformat(), shift.isoformat()]; day = None
            else: continue
            t = next((x for m in TIME.finditer(part) if (x := _clock(m)) and (m['p'] or m['u'] or m['z2'])), None)
            out['events'].append(dict(day=day.isoformat() if day else '', between=between, time='%02d:%02d' % divmod(t[0], 60) if t else '', zone=t[1].upper() if t else '', words=words[:380], ahead=ahead or bool(day and day > today), fits=len(keys & set(KEEP.findall(part)))))
    past = [e for e in out['events'] if not e['ahead']]; best = max((e['fits'] for e in past), default=0)
    out['happened'] = next((e for e in past if e['fits'] == best and (best or not keys)), None)
    if not out['happened']: out['why'] = 'The page does not say when it happened.'
    else: out['quotes'].append(out['happened']['words'])
    return out


def _sentences(raw, folded):
    """The sentences of a line in their own letters. They are found in the folded one, where each sign has the same place."""
    out, at = [], 0
    for m in re.finditer(r'(?<=[a-z\d")][.!?])\s+', folded): out.append(raw[at:m.start()]); at = m.end()
    return out + [raw[at:]]


def dated(v, now):
    """The answer of news() in a sentence: what is known about the two times."""
    now = _aware(now); today = now.date(); name = lambda d: _named(datetime.date.fromisoformat(d), today)
    if v['state'] != 'dated': return v['why']
    r, h, u = v['reported'], v['happened'], v['updated']; at = lambda w: name(w['day']) + (' at %s%s' % (w['time'], ' ' + w['zone'] if w['zone'] else '') if w['time'] else '')
    rep = 'It was reported %s' % at(r) if r else 'It does not say when it was first reported'
    if u and (not r or u['day'] != r['day'] or u['time'] != r['time']): rep += ' and changed %s' % at(u)
    if not h: return '%s. %s' % (rep, v['why'])
    return '%s. It happened %s.' % (rep, at(h) if h['day'] else 'on one of two days, %s or %s: the page says “%s” and was changed on another day' % (*map(name, h['between']), _BACK.search(fold(h['words']))[0]))


COUNTED = re.compile(r'\b(?:(at least|more than|over|up to|nearly|almost|about|around|mindestens|mehr als|rund)\s+)?(\d{1,3}(?:[.,]\d{3})+|\d+)\s+(?:(?:other|more|people|persons|men|women|children|civilians|soldiers|menschen|personen|(?:were|are|have been|was|confirmed|wurden|others?))\s+){0,3}(killed|dead|deaths|died|die|injured|hurt|wounded|missing|arrested|detained|evacuated|rescued|tote|verletzte?|vermisste?)\b')
_ONE = {'dead': 'killed', 'deaths': 'killed', 'died': 'killed', 'die': 'killed', 'hurt': 'injured', 'wounded': 'injured', 'detained': 'arrested', 'tote': 'killed', 'verletzte': 'injured', 'verletzt': 'injured', 'vermisste': 'missing', 'vermisst': 'missing'}


def counted(lines):
    """How many people a page counts as killed, injured, missing and so on: {what: [(number, the words)]}, in the order of the page."""
    out = {}
    for l in lines.split('\n') if isinstance(lines, str) else lines:
        raw = _prepare(l)[0]
        for m in COUNTED.finditer(fold(raw)): out.setdefault(_ONE.get(m[3], m[3]), []).append((int(re.sub('[.,]', '', m[2])), raw[m.start():m.end()]))
    return out


def differ(a, b):
    """Two reports of one thing: (name, lines, answer of news()). Returns sentences: where their numbers differ, and which of them is the older one. No side is taken: a later number is only the later one."""
    (na, la, va), (nb, lb, vb) = a, b; ca, cb = counted(la), counted(lb); out = []
    stamp_ = lambda v: next((w['at'] or w['day'] + ' ' + w['time'] for w in (v['updated'], v['reported']) if w), '')
    ta, tb = stamp_(va), stamp_(vb); order = '' if not ta or not tb or ta[:10] == tb[:10] and (len(ta) != len(tb) or len(ta) < 12) or ta == tb else na if ta < tb else nb
    for what in ca:
        if what in cb and not {n for n, _ in ca[what]} & {n for n, _ in cb[what]}:
            out.append('%s says “%s”, %s says “%s”. %s' % (na, ca[what][0][1], nb, cb[what][0][1], '%s is the older report.' % order if order else 'They do not say which of them is newer.'))
    return out


def later(reports, since, now):
    """What came after a moment: ([(name, answer)] that happened after it, in order; [(name, answer)] of which that cannot be told). since: a day, or a moment with a zone. A report that was only written after it counts as unsure:
    it may tell of something from before."""
    now = _aware(now); after, unsure = [], []; day = since.date() if isinstance(since, datetime.datetime) else since
    for name, v in reports:
        h = v['happened']
        if v['state'] == 'held back': continue
        if h and h['day'] and h['day'] > day.isoformat(): after.append((name, v))
        elif not h or not h['day'] or h['day'] == day.isoformat(): unsure.append((name, v))
    return sorted(after, key=lambda x: (x[1]['happened']['day'], x[1]['happened']['time'])), unsure
