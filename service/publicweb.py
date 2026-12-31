"""Search and pages for a task that works by itself (work.py). What may be searched for and opened is decided in gate.py (Leave), never here.

Services are the ones DENBOX already asks (research.py), and those the owner added (searchers.py). Pages come by the rules of webpage.py: https, public addresses, no cookies, no
redirect to another site. Everything that comes back is data."""
import pathlib, re, runpy, time, urllib.parse
ONLINE = __import__('runpy').run_path(str(__import__('pathlib').Path(__file__).with_name('online.py')))   # what to say when there is no internet

_of = lambda name: runpy.run_path(str(pathlib.Path(__file__).resolve().with_name(name)))
PAGE = _of('webpage.py')
RESEARCH = _of('research.py')
SERVICES = [dict(name='Wikipedia', ask=RESEARCH['wikipedia'], host='en.wikipedia.org', told='Wikipedia sees the search words and your internet address.', terms='https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use', privacy='https://foundation.wikimedia.org/wiki/Policy:Privacy_policy'),
            dict(name='Crossref', ask=RESEARCH['crossref'], host='api.crossref.org', told='Crossref, a register of scientific papers, sees the search words and your internet address.', terms='', privacy='https://www.crossref.org/operations-and-sustainability/privacy/')]   # as in searchers.py
LONG = 80000   # characters of one page
Refused = PAGE['Refused']


class Reader(PAGE['Text']):
    """The text of a page with its tables as rows and with its links."""
    def __init__(self):
        super().__init__()
        self.links, self.at, self.cells = [], None, 0

    def handle_starttag(self, tag, attrs):
        if not self.skip:
            if tag == 'tr': self.cells = 0
            if tag in ('td', 'th'):
                self.out.append(' | ' if self.cells else '')
                self.cells += 1
                attrs = dict(attrs)
                if 'hidden' not in attrs and 'none' not in (attrs.get('style') or ''): return
                attrs = list(attrs.items())
        super().handle_starttag(tag, attrs)
        if tag == 'a' and not self.skip and (href := dict(attrs).get('href')):
            self.at = (href, len(self.out))

    def handle_endtag(self, tag):
        if tag in ('td', 'th') and not self.skip: return
        if tag == 'a' and self.at and not self.skip:
            href, n = self.at
            self.links.append((' '.join(''.join(self.out[n:]).split())[:120], href))
            self.at = None
        super().handle_endtag(tag)


class Web:
    """services, fetch and resolve can be made up for tests."""
    def __init__(self, services=None, fetch=None, resolve=None, clock=time.time):
        self.services, self.fetch, self.resolve, self.clock = [s if isinstance(s, dict) else dict(name=s[0], ask=s[1], host='', general=True) for s in (SERVICES if services is None else services)], fetch or PAGE['request'], resolve, clock
        self.companies = [s['name'] for s in self.services]   # each stands on the start card
        self.card = [dict({k: s.get(k, '') for k in ('name', 'host', 'told', 'terms', 'privacy')}, paid=bool(s.get('paid'))) for s in self.services]
        self.general = any(s.get('general') for s in self.services)   # whether anybody is asked who knows shops, news and the rest of the web
        self.where = ', '.join(self.companies[:-1]) + ' and ' * (len(self.companies) > 1) + ''.join(self.companies[-1:])
        self.missing = {}   # services for the whole web that did not search the last time they were asked: {name: why}
        self.last = []   # what each service answered to the last search: [(name, how many results or what was wrong)]

    same_site = staticmethod(PAGE['same_site'])
    Refused = Refused

    def host(self, address): return urllib.parse.urlsplit(address).hostname or ''

    def clean(self, address):
        """The address in the one form used everywhere, or ''."""
        try: return PAGE['address'](address)[0]
        except Refused: return ''

    def search(self, text):
        out, failed, seen, self.last = [], 0, set(), []
        for s in self.services:
            name = s['name']
            try: found = s['ask'](text)
            except Exception as e:
                failed += 1
                self.last.append((name, str(e)[:160] if type(e).__name__ in ('Trouble', 'Refused') else 'It did not answer.'))
                if s.get('general'): self.missing[name] = self.last[-1][1]
                continue
            self.last.append((name, len(found))); self.missing.pop(name, None)
            for title, about, address in found:
                a = self.clean(address)
                if a and a not in seen:
                    seen.add(a)
                    out.append(dict(title=' '.join(str(title).split())[:160], text=' '.join(str(about).split())[:300], url=a, service=name, keep=s.get('keep', True)))
        if failed and failed == len(self.services): raise Refused(ONLINE['why']('The search did not answer. ' + ' '.join('%s: %s' % l for l in self.last)))
        return out

    def read(self, address, stopped=lambda: False, may=lambda url: None):
        """may: raises an error if an address that the site sends on to must not be opened (Leave.read in gate.py)."""
        def fetch(*a):
            if stopped(): raise Refused('Stopped.')
            r = self.fetch(*a)
            codes.append(r[0])
            return r
        codes = []
        try: url, host, kind, raw = PAGE['bring'](address, fetch, may=may, **(dict(resolve=self.resolve) if self.resolve else {}))
        except Refused as e:
            e.busy = bool(codes) and codes[-1] in (429, 500, 502, 503, 504) or 'too long to answer' in str(e) or 'could not be reached' in str(e)   # worth a second try
            raise
        reader = Reader()
        title, text = PAGE['extract'](raw, kind, reader)
        text = '\n'.join(l for l in text.split('\n') if l.strip(' |'))
        if len(text) < 20: raise Refused('The page has almost no readable text. It may need a browser to show its content.')
        links = {}
        for words, href in reader.links:
            try: a = self.clean(urllib.parse.urljoin(url, href)) if re.match(r'(https:|/|[^:]*$)', href) else ''
            except ValueError: a = ''
            if a and a != url and words: links.setdefault(a, words)
        return dict(url=url, host=host, title=title or host, text=text[:LONG], cut=len(text) > LONG, links=[(w, a) for a, w in list(links.items())[:80]], at=self.clock())
