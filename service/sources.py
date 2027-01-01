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
    'dw.com': 'it forbids use by AI programs', 'dw.de': 'it forbids use by AI programs', 'npr.org': 'it does not answer programs'}
NEWS = re.compile(r"\b(?:news|headlines?|what(?:['’]?s| is| has)? (?:happened|happening|going on)|latest (?:on|about|from|reports?)|breaking|anything new (?:on|about|from|with)|nachrichten|schlagzeilen|neuigkeiten|(?:neueste|aktuelle|letzte)n? meldungen|was (?:ist|war) (?:[^\W\d_][\w-]* ){0,7}(?:passiert|geschehen|los(?! mit (?:dir|euch|mir)\b))|was (?:geschah|passierte)|was gibt(?:['’]?s| es)(?: \w+)? neues|(?:gibt(?:['’]?s| es)|irgend)(?: ?(?:et)?was)? neues|(?:et)?was neues (?:zu[mr]?|aus|vo[nm]|über|beim?)|neues (?:zu[mr]?|aus|vo[nm]|im (?:fall|streit|prozess)))\b", re.I)
_GERMAN = re.compile(r'\b(?:nachrichten|schlagzeilen|neuigkeiten|meldungen|was (?:ist|war|geschah|passierte)|neues|heute|gestern|deutschland|der|die|das|und|nach)\b', re.I)

_DE = re.compile(r"\b(?:wer|wie|wann|wo|warum|welche[rsn]?|hat|haben|hatte|ist|sind|es|und|oder|nicht|der|das|den|dem|ein|eine|im|am|beim?|gegen|von|zu|noch|jetzt|schon|heute|gestern|morgen|vorgestern|abend|gewonnen|verloren|gespielt|spielt|spielen|führ(?:t|en)|gewinn(?:t|en)|verlier(?:t|en)|lieg(?:t|en)|vorne?|die|für|wird|war|waren|wurden?|bist|bitte|mit|nach|vom|was|gibt|neues|neuigkeiten|nachrichten|schlagzeilen|meldungen|endstand|ergebnisse|aus|über|warum|passiert|geschah|wetter|regnet|schneit|regen|schnee|steht|läuft|vorbei|spiel|spielstand|ergebnis|letzte[ns]?|nächste[ns]?)\b", re.I)
_EN = re.compile(r"\b(?:who|what|when|how|which|did|does|do|is|are|was|were|the|of|win|won|winning|lost|score|game|match|last|next|now|today|tonight|yesterday|play|playing|against|and|still|over)\b", re.I)


def german(text): return len(_DE.findall(text := str(text)[:600])) > len(_EN.findall(text))   # which of the two languages an answer that the program writes itself is given in

def foreign(text): return len(_EN.findall(text := str(text)[:600])) > 1 and not {w.casefold() for w in _DE.findall(text)} - {'was', 'die', 'war', 'am', 'hat'}   # English, for an answer in German


_KIN = re.compile(r'(?:^|\.)(?:%s|(espn)[a-z]*)\.(?:com|net|tv|(?:com?\.)?[a-z]{2})$' % '|'.join(sorted({re.escape(h.split('.')[0]) for h in LEFT_OUT if len(h.split('.')[0]) > 3 or h.startswith('bbc.')})))   # the same house in another country, or under a second name


def barred(url):
    """Why a page is not opened by DENBOX's own choice, or ''. For results of a search: the owner may still type such an address."""
    host = (urllib.parse.urlsplit(str(url)).hostname or '').rstrip('.'); kin = _KIN.search(host); name = kin and (kin[1] or re.sub(r'^\.', '', kin[0]).split('.')[0])
    return next((why for h, why in LEFT_OUT.items() if host == h or host.endswith('.' + h) or name and h.split('.')[0] == name), '')


def topic(text, leagues=()):
    """The topic of a question, or ''. leagues: those that live.wanted() found possible for the teams in it; if there are several, a search has to help."""
    t = str(text)[:600]
    for name, words in (('2. bundesliga', r'(?i:\b(?:2\.|zweite[nr]?|second)\s*(?:fu(?:ß|ss)ball-)?bundesliga)'), ('del', r'\bDEL\b')):
        if re.search(words, t): return name
    if len(leagues) == 1: return leagues[0]
    return ('news de' if _GERMAN.search(t) else 'news') if not leagues and NEWS.search(t) else ''


def places(topic, robots, now=None):
    """[dict(name, url, zone, said)] that may be opened now for a topic, and [name] of those that do not let DENBOX in now: (places, closed). One that cannot be reached is in neither; if none can, the error is raised."""
    now = now or datetime.datetime.now(); season = now.year - (now.month < 7); out, closed, gone = [], [], None
    for name, address, zone in PLACES.get(topic, ()):
        url = address.replace('{season}', str(season))
        try: fine = robots.welcome(url)
        except Exception as e:
            if type(e).__name__ != 'Refused': raise
            gone = e; continue
        if fine: out.append(dict(name=name, url=url, zone=zone, said=SAID.get(name, '')))
        else: closed.append(name)
    if gone and not out: raise gone
    return out, closed


def earlier(url):
    """The page with the games before those of this one, or ''. A league page of OpenLigaDB shows the next games as soon as the last ones are over."""
    m = re.fullmatch(r'(https://www\.openligadb\.de/Matches/\w+/\d{4}/)(\d{1,2})', url or '')
    return '%s%d' % (m[1], int(m[2]) - 1) if m and int(m[2]) > 1 else ''


def zone(url):
    """The time zone of the times on a page of this list, or ''."""
    host = lambda a: urllib.parse.urlsplit(a).hostname
    return next((z for all_ in PLACES.values() for _, a, z in all_ if host(a) == host(url)), '')


def limits(looked, closed=(), de=False):
    """What the answer says about how little was looked at. looked: names of the places that were read. de: in German."""
    both = lambda names: ', '.join(names[:-1]) + ' and ' * (len(names) > 1) + names[-1]; looked, closed = list(dict.fromkeys(looked)), list(dict.fromkeys(closed))
    if de:
        both = lambda names: ', '.join(names[:-1]) + ' und ' * (len(names) > 1) + names[-1]
        return ' '.join(filter(None, ('Ich habe %s angesehen, nicht das ganze Web.' % both(looked) if looked else 'Ich konnte dafür keine Seite ansehen.', *({'OpenLigaDB': 'OpenLigaDB wird von Freiwilligen gepflegt.'}.get(n, '') for n in looked), '%s %s DENBOX nicht hinein.' % (both(closed), 'lassen' if len(closed) > 1 else 'lässt') if closed else '')))
    return ' '.join(filter(None, ('I looked at %s, not the whole web.' % both(looked) if looked else 'I could not look at any page for this.', *(SAID.get(n, '') for n in looked), '%s did not let DENBOX in.' % both(closed) if closed else '')))
