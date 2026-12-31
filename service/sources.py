"""Places that DENBOX may go to straight away, for scores and news: when the search does not answer, or for a topic that has one. A small list, chosen by a person.

A site is in it only if its robots.txt lets a program such as DENBOX in, and its terms do not forbid a program that opens a page because its owner asked, for private use. Both were read on 31 December 2026
(docs/SOURCES.md). At each use the rules are asked again (robots.py), and a place that shuts programs out by then is left out. These few pages are not the web: `limits` says so in the answer."""
import datetime, re, urllib.parse
_LIGA = 'https://www.openligadb.de/Matches/%s/{season}/'
PLACES = {   # topic: [(name, address, time zone of the times on the page)]. {season}: the year in which the season began
    'nfl': [('NFL', 'https://www.nfl.com/scores', '')],
    'bundesliga': [('OpenLigaDB', _LIGA % 'bl1', 'Europe/Berlin')], '2. bundesliga': [('OpenLigaDB', _LIGA % 'bl2', 'Europe/Berlin')], 'premier league': [('OpenLigaDB', _LIGA % 'pl', 'Europe/Berlin')], 'del': [('OpenLigaDB', _LIGA % 'del', 'Europe/Berlin')],
    'news': [('Wikipedia, current events', 'https://en.wikipedia.org/wiki/Portal:Current_events', 'UTC'), ('UN News', 'https://news.un.org/en/', '')],
    'news de': [('tagesschau', 'https://www.tagesschau.de/', 'Europe/Berlin')]}
SAID = {'OpenLigaDB': 'OpenLigaDB is kept up by volunteers.'}   # what the person should know about a place
LEFT_OUT = {   # never opened from this list, and why. A page of them that a search finds is another matter: pages.py asks their robots.txt if it is told to
    'espn.com': 'its terms forbid access by automated means', 'bbc.com': 'it forbids programs that answer with its content', 'bbc.co.uk': 'it forbids programs that answer with its content', 'apnews.com': 'it shuts out programs that open pages for a person',
    'nba.com': 'it shuts such programs out of most pages, and its terms allow scores only in narrow cases', 'mlb.com': 'its terms forbid automated programs', 'nhl.com': 'its terms forbid automated programs', 'mlssoccer.com': 'its terms forbid reading by programs',
    'premierleague.com': 'its terms forbid links from applications to its pages', 'ncaa.com': 'it shuts such programs out', 'wnba.com': 'it shuts such programs out', 'theguardian.com': 'it forbids use by AI programs', 'aljazeera.com': 'it forbids use by AI programs',
    'dw.com': 'it forbids use by AI programs', 'npr.org': 'it does not answer programs'}
NEWS = re.compile(r"\b(?:news|headlines?|what(?:['’]?s| is| has)? (?:happened|happening|going on)|latest (?:on|about|from)|breaking|nachrichten|schlagzeilen|was ist (?:passiert|los)|neues (?:zu|aus|von))\b", re.I)
_GERMAN = re.compile(r'\b(?:nachrichten|schlagzeilen|was ist|neues|heute|gestern|deutschland|der|die|das|und|nach)\b', re.I)


def barred(url):
    """Why a page is not opened by DENBOX's own choice, or ''. For results of a search: the owner may still type such an address."""
    host = urllib.parse.urlsplit(str(url)).hostname or ''
    return next((why for h, why in LEFT_OUT.items() if host == h or host.endswith('.' + h)), '')


def topic(text, leagues=()):
    """The topic of a question, or ''. leagues: those that live.wanted() found possible for the teams in it; if there are several, a search has to help."""
    t = str(text)[:600]
    for name, words in (('2. bundesliga', r'(?i:\b(?:2\.|zweite[nr]?|second)\s*(?:fu(?:ß|ss)ball-)?bundesliga)'), ('del', r'\bDEL\b')):
        if re.search(words, t): return name
    if len(leagues) == 1: return leagues[0]
    return ('news de' if _GERMAN.search(t) else 'news') if not leagues and NEWS.search(t) else ''


def places(topic, robots, now=None):
    """[dict(name, url, zone, said)] that may be opened now for a topic, and [name] of those that do not let DENBOX in now: (places, closed)."""
    now = now or datetime.datetime.now(); season = now.year - (now.month < 7); out, closed = [], []
    for name, address, zone in PLACES.get(topic, ()):
        url = address.replace('{season}', str(season))
        if robots.welcome(url): out.append(dict(name=name, url=url, zone=zone, said=SAID.get(name, '')))
        else: closed.append(name)
    return out, closed


def earlier(url):
    """The page with the games before those of this one, or ''. A league page of OpenLigaDB shows the next games as soon as the last ones are over."""
    m = re.fullmatch(r'(https://www\.openligadb\.de/Matches/\w+/\d{4}/)(\d{1,2})', url or '')
    return '%s%d' % (m[1], int(m[2]) - 1) if m and int(m[2]) > 1 else ''


def zone(url):
    """The time zone of the times on a page of this list, or ''."""
    host = lambda a: urllib.parse.urlsplit(a).hostname
    return next((z for all_ in PLACES.values() for _, a, z in all_ if host(a) == host(url)), '')


def limits(looked, closed=()):
    """What the answer says about how little was looked at. looked: names of the places that were read."""
    both = lambda names: ', '.join(names[:-1]) + ' and ' * (len(names) > 1) + names[-1]; looked, closed = list(dict.fromkeys(looked)), list(dict.fromkeys(closed))
    return ' '.join(filter(None, ('I looked at %s, not the whole web.' % both(looked) if looked else 'I could not look at any page for this.', *(SAID.get(n, '') for n in looked), '%s did not let DENBOX in.' % both(closed) if closed else '')))
