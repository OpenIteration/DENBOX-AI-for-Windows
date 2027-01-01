"""What the rules of a site (its robots.txt) allow a program to open, by RFC 9309. DENBOX asks them before it searches (searchpage.py), before it goes to a place of its own list (sources.py), and where
pages.py is told to.

The rules are read from the site at most once a day, the way webpage.py reads a page: https, public addresses, no cookies. Where the site answers but its rules cannot be read, the answer is no; where a site has none, it is yes.
Where nothing came back at all, there is no answer: the error goes on to the caller as it is, and nothing of it is kept, so that a connection that was gone for a moment closes no site.
Such rules are a wish of the site and no contract: what its terms say was read by a person for the few places that DENBOX chooses itself, see sources.py."""
import pathlib, re, runpy, threading, time, urllib.parse
PAGE = runpy.run_path(str(pathlib.Path(__file__).resolve().with_name('webpage.py')))
AGENT = 'DENBOX-AI'
FOR_A_PERSON = ('ChatGPT-User', 'Claude-User', 'Perplexity-User')   # programs that open a page because a person asked: a site that shuts these out means DENBOX as well
DAY, SOON, MOST = 86400, 600, 512 * 1024   # seconds that rules are good for, seconds after which a site that answered with an error is asked again, and how much of the file counts
GONE = re.compile(r'could not be (?:reached|found)|too long to answer|no internet connection|switched off in Preferences|flight mode', re.I)   # words of webpage.py: nothing came back from the site


def plain(path):
    """A path in the one form in which paths and rules are compared: signs beyond ASCII and escaped letters written in one way."""
    t = re.sub(r'%([0-9a-fA-F]{2})', lambda m: c if re.fullmatch(r'[A-Za-z0-9._~-]', c := chr(int(m[1], 16))) else '%' + m[1].upper(), path)
    return ''.join(c if ord(c) < 128 else urllib.parse.quote(c) for c in t)


def fits(rule, path):
    """Whether a rule fits the beginning of a path. * stands for any signs, $ at the end for the end of the path. Part by part, so that no rule can make this slow."""
    end = rule.endswith('$'); parts = (rule[:-1] if end else rule).split('*')
    if not path.startswith(parts[0]): return False
    at = len(parts[0])
    if len(parts) == 1: return not end or at == len(path)
    for p in parts[1:-1]:
        if (n := path.find(p, at)) < 0: return False
        at = n + len(p)
    return path.endswith(parts[-1]) and len(path) - len(parts[-1]) >= at if end else path.find(parts[-1], at) >= 0


def groups(text):
    """{name in small letters: [(allowed, rule)]}. Several groups for one name count as one."""
    out, now, rules = {}, [], True
    for line in text.removeprefix('\ufeff').splitlines():
        key, colon, value = line.split('#')[0].partition(':'); key, value = key.strip().lower(), value.strip()
        if not colon: continue
        if key in ('user-agent', 'useragent', 'user agent'):
            if rules: now, rules = [], False
            m = re.match(r'[\w-]+|\*', value); now.append(m[0].lower() if m else ''); out.setdefault(now[-1], [])
        elif key in ('allow', 'disallow') and now:
            rules = True
            if value:   # an empty rule says nothing
                for n in now: out[n].append((key == 'allow', plain(value if value[0] in '/*$' else '/' + value)))
    return out


def allowed(all_, url, agent=AGENT):
    """What these groups say about an address: the longest rule that fits, and of two that are as long the one that allows."""
    u = urllib.parse.urlsplit(url); path = plain((u.path or '/') + ('?' + u.query if u.query else ''))
    if path == '/robots.txt': return True
    own = all_.get(agent.lower()); own = all_.get('*', []) if own is None else own
    return max(((len(r), yes) for yes, r in own if fits(r, path)), default=(0, True))[1]


class Robots:
    """may(address): whether DENBOX may open it now. Raises the error of webpage.py if the site could not be reached at all. fetch, resolve and clock can be made up for tests."""
    def __init__(self, fetch=None, resolve=None, clock=time.time):
        self.fetch, self.resolve, self.clock, self.had, self.lock = fetch or PAGE['request'], resolve, clock, {}, threading.Lock()

    def _get(self, host):
        """The groups of a site, None if they cannot be known now. A site may send on to another place for them, five times at most."""
        url = 'https://%s/robots.txt' % host
        for _ in range(6):
            url, at = PAGE['address'](url); code, headers, raw = self.fetch(url, at, PAGE['public'](at, **(dict(resolve=self.resolve) if self.resolve else {})))
            if code in (301, 302, 303, 307, 308) and headers.get('location'): url = urllib.parse.urljoin(url, headers['location']); continue
            if code == 200: return groups(raw[:MOST].decode('utf-8', 'replace'))
            return {} if 400 <= code < 500 and code not in (401, 403, 429) else None   # RFC 9309 would let a program in after 401 and 403 too. DENBOX takes a closed door as a no
        return {}   # as RFC 9309 says of a chain that does not end

    def rules(self, host):
        with self.lock: v = self.had.get(host)
        if v and self.clock() < v[1]: return v[0]
        try: got = self._get(host)
        except PAGE['Refused'] as e:
            if GONE.search(str(e)): raise   # not a word of the site
            got = None
        with self.lock: self.had[host] = (got, self.clock() + (DAY if got is not None else SOON))
        return got

    def may(self, url, agent=AGENT):
        try: url, host = PAGE['address'](url)
        except PAGE['Refused']: return False
        got = self.rules(host)
        return got is not None and allowed(got, url, agent)

    def welcome(self, url):
        """Stricter, for the places that DENBOX chooses itself: also none of the programs that open pages for a person may be shut out there."""
        return all(self.may(url, a) for a in (AGENT, *FOR_A_PERSON))
