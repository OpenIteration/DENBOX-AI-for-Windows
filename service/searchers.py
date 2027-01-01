"""Search services that the owner can add for tasks that work by themselves (work.py). None is on by itself, and DENBOX has no account with any of them.

A service is a dict: name, ask(words) -> [[title, text, address]], host (who gets the words), told (what the company may do with them, for the start card),
terms and privacy (addresses of its pages), general (whether it searches the whole web), keep (whether its results may be written down).
- A SearXNG address of the owner: their own server, or one whose operator allows programs to ask it. It has to give answers as JSON (`search: formats:` in its settings.yml).
- A service with a key of the owner. The key comes in when a task starts, goes only into the header of the request to that one host, and stands in no
  address, record, message or command line.
Nothing here follows a redirect: a key and the words reach only the host that was named. If a service has no searches left, that is said; no other
service is asked instead. Result pages of search engines that forbid it to programs (Google, Bing and others) are never read; the one that does not is in searchpage.py. Shared by all systems.

What `told` says was read on the companies' pages on 23 December 2026 through a tool that summarises them; read them again before a release."""
import http.client, ipaddress, json, pathlib, re, runpy, ssl, urllib.parse

MOST, WAIT = 1500000, 10   # bytes and seconds for one answer


FLIGHT = runpy.run_path(str(pathlib.Path(__file__).with_name('flight.py')))['shared']()
KEY = re.compile(r'[\x21-\x7e]{8,300}')


class Trouble(ValueError):
    """The service cannot be used. The text is for the owner and never holds the key."""


def _host(name):
    """(the host as it is written in an address, whether it is this computer or the owner's own network)"""
    if name == 'localhost': return '127.0.0.1', True
    try: ip = ipaddress.ip_address(name)
    except ValueError:
        if not re.fullmatch(r'(?=.*[a-z])[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*', name): raise Trouble('That is not an address of a search service.')
        return name, False
    if ip.is_unspecified or ip.is_multicast: raise Trouble('That is not an address of a search service.')
    return '[%s]' % ip if ip.version == 6 else str(ip), ip.is_private or ip.is_loopback


def searx_address(text):
    """The address of a SearXNG in one form. Without encryption only on this computer or a numbered address of the owner's own network."""
    try:
        u = urllib.parse.urlsplit(text.strip() if '://' in text else 'https://' + text.strip()); port = u.port
    except ValueError: raise Trouble('That is not an address of a search service.')
    if u.scheme not in ('http', 'https') or u.username is not None or u.query or u.fragment or not u.hostname or not re.fullmatch(r'[\w./~-]*', u.path): raise Trouble('That is not an address of a search service.')
    host, near = _host(u.hostname)
    if u.scheme == 'http' and not near: raise Trouble('That address is not encrypted, so everybody on the way could read what you search for. Use one that starts with https://.')
    return '%s://%s%s%s' % (u.scheme, host, ':%d' % port if port else '', re.sub(r'/(search/?)?$', '', u.path))


def get(address, headers, name, body=None):
    """One request without a redirect, a proxy or a cookie. Returns the JSON."""
    u = urllib.parse.urlsplit(address)
    c = http.client.HTTPSConnection(u.hostname, u.port, timeout=WAIT, context=ssl.create_default_context()) if u.scheme == 'https' else http.client.HTTPConnection(u.hostname, u.port, timeout=WAIT)
    try: FLIGHT.hold(FLIGHT.out('D31', to=address), c)
    except FLIGHT.Grounded as e: raise Trouble(str(e))
    try:
        c.request('POST' if body else 'GET', u.path + ('?' + u.query if u.query else ''), None if body is None else json.dumps(body).encode(), {'Accept': 'application/json', 'User-Agent': 'DENBOX-AI/1.0', **({'Content-Type': 'application/json'} if body else {}), **headers})
        r = c.getresponse(); raw = r.read(MOST + 1)
    except (OSError, http.client.HTTPException): raise Trouble(str(FLIGHT.Grounded('D31')) if FLIGHT.was_cut(c) else '%s did not answer.' % name)
    finally: c.close()
    if r.status != 200:
        raise Trouble({401: '%s did not accept your key.', 403: '%s refused the search. A SearXNG has to allow answers as JSON, and a key has to be allowed to search.', 422: '%s did not accept your key.', 429: '%s allows no more searches for now.', 432: '%s allows no more searches with your key for now.', 433: '%s allows no more searches with your key for now.'}.get(r.status, '%%s answered with an error (%d).' % r.status) % name)
    try: v = json.loads(raw) if len(raw) <= MOST else None
    except (ValueError, RecursionError): v = None
    if not isinstance(v, dict): raise Trouble('%s gave an answer that cannot be read.' % name)
    return v


def rows(found, title, text, address, most=8):
    """Only what has the right form counts; everything stays data."""
    out = [[r[title], re.sub(r'<[^>]{0,200}>', '', r.get(text) or '') if isinstance(r.get(text), str) else '', r[address]] for r in found if isinstance(r, dict) and isinstance(r.get(title), str) and isinstance(r.get(address), str)] if isinstance(found, list) else []
    return out[:most]


def searx(text):
    base = searx_address(text); host = urllib.parse.urlsplit(base).hostname; name = 'SearXNG at ' + host
    return dict(name=name, host=host, general=True, keep=True, terms='', privacy='', told='Whoever runs it sees the search words and your internet address, and passes the words to other search engines.',
                ask=lambda words: rows(get(base + '/search?' + urllib.parse.urlencode(dict(q=words, format='json')), {}, name).get('results'), 'title', 'content', 'url'))


def tavily(key):
    return lambda words: rows(get('https://api.tavily.com/search', {'Authorization': 'Bearer ' + key}, 'Tavily', dict(query=words, max_results=8)).get('results'), 'title', 'content', 'url')


def brave(key):
    def ask(words):
        web = get('https://api.search.brave.com/res/v1/web/search?' + urllib.parse.urlencode(dict(q=words, count=8)), {'X-Subscription-Token': key}, 'Brave Search').get('web')
        return rows(web.get('results') if isinstance(web, dict) else None, 'title', 'description', 'url')
    return ask


KEYED = dict(   # in the order in which they are offered. The contract, the price and the limits are between the owner and the company
    tavily=dict(name='Tavily', make=tavily, host='api.tavily.com', keep=True, terms='https://www.tavily.com/terms', privacy='https://www.tavily.com/privacy',
                told='Tavily sees the search words and your internet address, may keep them, and may use them to train AI models.', setup='An account at Tavily is needed, for adults only. It has a free amount each month without a payment card.'),
    brave=dict(name='Brave Search', make=brave, host='api.search.brave.com', keep=False, terms='https://api-dashboard.search.brave.com/terms-of-service', privacy='https://api-dashboard.search.brave.com/privacy-policy',
               told='Brave sees the search words and your internet address, and keeps the words for up to 90 days with your account.', setup='An account at Brave with a payment card is needed. It has a credit each month.'))
KEYLESS = {}   # services that a company offers to everybody without an account. None: no company has said that an app like this one may use it


def chosen(settings, key=lambda name: '', standard=(), page=None):
    """The services of one task from what the owner chose: {"searx": address, "service": "tavily", "only": true}. `key(name)` reads the key from the
    system's own safe. A chosen service comes first; "only" leaves out the ones DENBOX asks otherwise. A choice that cannot be used is said, never skipped.
    page: a service that needs no key (searchpage.py), for a task that has DENBOX's browser. It comes in only if the owner chose no other one for the whole web."""
    out = []
    if settings.get('searx'): out.append(searx(str(settings['searx'])))
    if name := settings.get('service'):
        if name not in KEYED: raise Trouble('DENBOX does not know the search service “%s”.' % str(name)[:40])
        v = dict(KEYED[name]); k = str(key(name) or '').strip()
        if not k: raise Trouble('There is no key for %s. Add it, or choose another search service.' % v['name'])
        if not KEY.fullmatch(k): raise Trouble('The key for %s has signs that no key has.' % v['name'])
        v.pop('setup'); out.append(dict(v, ask=v.pop('make')(k), general=True, paid=True))   # paid: each search counts on the account of the owner
    if page and not any(s.get('general') for s in out): standard = [page, *standard]
    return out if out and settings.get('only') else [*out, *standard]
