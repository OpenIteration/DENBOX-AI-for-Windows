"""Searching the web without a key: the page of DuckDuckGo for browsers without scripts, opened in DENBOX's own browser as a person would open it. A service in the form of searchers.py.

It is offered only if no other service for the whole web is set (searchers.chosen), and the person is asked first and told who gets the words. It is asked only while the rules of the site allow it (robots.py),
once in three seconds at most, and as often in one task as gate.py lets any search happen. DuckDuckGo's rules for its services say nothing about programs, and they forbid to show parts of its pages inside something else: so this
is not a use that DuckDuckGo agreed to, the list never goes to the person, and only pages that were opened from it are quoted. If the page wants to know whether a person is there, that is the end of it: DENBOX says so,
does not answer in the person's place, and leaves the site alone for a while."""
import pathlib, re, runpy, threading, time, urllib.parse
_of = lambda name: runpy.run_path(str(pathlib.Path(__file__).resolve().with_name(name)))
PAGE, Trouble = _of('webpage.py'), _of('searchers.py')['Trouble']
NAME, HOST = 'DuckDuckGo', 'html.duckduckgo.com'
FORM = 'https://' + HOST + '/html/'
EVERY, REST, MOST = 3, 900, 10   # seconds between two searches, seconds of rest after a question whether a person is there, and results of one search
PERSON = 'DuckDuckGo wants to know first whether a person is there. DENBOX does not answer that in your place.'
_ASKS = re.compile(r"bots use duckduckgo too|complete the following challenge|confirm (?:that )?(?:this search was made by a human|you(?:'|’)re (?:a )?human)|are you (?:a )?(?:human|robot)|not a robot|unusual traffic|captcha", re.I)
_NONE = re.compile(r'\bno (?:more )?results\b', re.I)
_ADS = re.compile(r'(?:^|\.)(?:doubleclick\.net|googleadservices\.com|googlesyndication\.com)$')
_lock, _at = threading.Lock(), dict(last=float('-inf'), rest=float('-inf'))   # for all tasks of this program together


def target(address):
    """Where a link of the list leads: an https address on the web, or '' for an advertisement, a link of DuckDuckGo itself and all that DENBOX does not open."""
    try:
        u = urllib.parse.urlsplit(urllib.parse.urljoin(FORM, str(address).strip())); host = (u.hostname or '').lower()
        if host == 'duckduckgo.com' or host.endswith('.duckduckgo.com'):
            to = urllib.parse.parse_qs(u.query).get('uddg', []) if u.path.rstrip('/') == '/l' else []
            if len(to) != 1: return ''
            u = urllib.parse.urlsplit(to[0]); host = (u.hostname or '').lower()
            if host == 'duckduckgo.com' or host.endswith('.duckduckgo.com'): return ''
        if u.scheme != 'https' or _ADS.search(host) or host.endswith('bing.com') and u.path.startswith('/aclick'): return ''
        return PAGE['address'](urllib.parse.urlunsplit(u))[0]
    except (ValueError, PAGE['Refused']): return ''


def results(page):
    """[[title, words about it, address]] from the page as the browser read it: dict(text, links)."""
    marked, title = set(), ''   # titles over which the page writes that they are advertisements
    for line in (re.sub(r'\[\d+ link "((?:[^"\\]|"(?!\]))*)"[^\]]*\]', r'\1', l).strip() for l in str(page.get('text') or '').split('\n')):
        if line.startswith('#'): title = ' '.join(line.strip('# ').split())
        elif re.fullmatch(r'(?:Ad|Ads|Advertisement|Sponsored|Anzeige)', line): marked.add(title)
    found = {}
    for name, address in page.get('links') or []:
        if (name := ' '.join(str(name).split())) and (a := target(address)): found.setdefault(a, []).append(name)
    out = [[names[0], names[-1] if len(names) > 2 else '', a] for a, names in found.items() if names[0] not in marked]
    return out[:MOST]


def service(robots, clock=time.monotonic, wait=None):
    """The service. It can search only after pages.Pages gave it its browser (`bind`); without one it says so. robots: a Robots of robots.py."""
    has = {}
    def bind(open_, pause): has.update(open=open_, pause=pause)
    def ask(words):
        if not has: raise Trouble('DuckDuckGo can only be asked with DENBOX’s browser.')
        with _lock:   # one after the other
            if clock() < _at['rest']: raise Trouble(PERSON)
            if not robots.may(url := FORM + '?' + urllib.parse.urlencode(dict(q=words))): raise Trouble('The rules of DuckDuckGo’s site do not allow this now, or could not be read.')
            if (left := _at['last'] + EVERY - clock()) > 0: (wait or has['pause'])(left)
            try: page = has['open'](url)
            except Exception as e: raise Trouble(str(e) if type(e).__name__ in ('Refused', 'Trouble') else 'DuckDuckGo did not answer.')
            finally: _at['last'] = clock()
            text = str(page.get('text') or ''); found = results(page); code = page.get('status') or 0; at = urllib.parse.urlsplit(str(page.get('url') or ''))
            if page.get('gate') or code == 202 or not found and _ASKS.search(text): _at['rest'] = clock() + REST; raise Trouble(PERSON)
        if page.get('blocked') or at.hostname != HOST or at.path.rstrip('/') != '/html': raise Trouble('DuckDuckGo sent DENBOX on to another page, so nothing was searched for.')
        if code in (403, 418, 429, 503): raise Trouble('DuckDuckGo allows no more searches for now.')
        if code >= 400 or page.get('failed'): raise Trouble('DuckDuckGo answered with an error (%s).' % (code or str(page['failed'])[:60]))
        if not found and not _NONE.search(text): raise Trouble('DuckDuckGo answered with a page that DENBOX cannot read.')
        return found
    return dict(name=NAME, ask=ask, bind=bind, host=HOST, general=True, keep=False, terms='https://duckduckgo.com/terms', privacy='https://duckduckgo.com/privacy',
                told='DuckDuckGo gets the search words and sees your internet address. DENBOX opens its page in its own browser, without your sign-ins or cookies. DuckDuckGo has not agreed to this use and may stop it.')
