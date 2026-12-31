"""Web pages as they are drawn, for an answer in a chat (docs/CHAT_AGENT.md). It has the same three doors as publicweb.py, so that gate.py (Leave) decides about it in the same way.

Every page is opened in DENBOX's own browser: nothing of the person's browser is in it, no sign-ins and no cookies, and it forgets all when it ends. Several of them work at the
same time, each alone with its page. Their windows are not seen until the person wants to see the page. Where that browser cannot be used, the text of the page is fetched as before
and is marked as such: what a page only draws with its own program is missing then."""
import contextlib, pathlib, re, runpy, threading, time, urllib.parse

_of = lambda name: runpy.run_path(str(pathlib.Path(__file__).resolve().with_name(name)))
PUBLIC = _of('publicweb.py')
Refused, LONG = PUBLIC['Refused'], PUBLIC['LONG']
MOST = 3        # pages at the same time
SETTLE = 6      # seconds for what a page brings in after it was loaded
CONTROL = re.compile(r'\[(\d+) (link|button|tick box|text field|list|file picker) "((?:[^"\\]|"(?!\]|,| =| options:))*)"([^\]\n]*)\] ?')
ENDED = re.compile(r'window (?:was closed|could not be started)|^The page crashed')   # DENBOX's own browser is gone, or the part of it that showed the page. The site has nothing to do with it
BUSY = re.compile(r'\b(loading|please wait|checking (?:stock|availability|price)|wird geladen|bitte warten)\b[ .…]*$', re.I | re.M)


def told(text):
    """The words of a page without the numbers of its controls, and these controls: (text, [(number, kind, name, rest)])."""
    controls = [(int(n), k, name, rest.strip(' ,')) for n, k, name, rest in CONTROL.findall(text)]
    words = CONTROL.sub(lambda m: m[3] + ' ' if m[2] == 'link' else ('%s%s ' % (m[3], ': ' + v[1] if (v := re.match(r'\s*= "([^"]*)"', m[4])) else '')) if m[2] in ('text field', 'list', 'tick box') else '', text)
    return '\n'.join(l for l in (re.sub(r'[ \t]+', ' ', l).strip(' |') for l in words.split('\n')) if l), controls


class Pages:
    """web: the Web of publicweb.py, which searches and stands in for the browser. window(): a new one of browse.py (Window, quiet). browse: that module, for its rules of addresses.
    rules(address): whether the site lets a program open it (robots.py), asked before a page is opened. None: nobody is asked."""
    def __init__(self, web, window, browse, stop, public=None, local=False, most=MOST, clock=time.time, rules=None):
        self.web, self.make, self.browse, self.stop, self.local, self.most, self.clock = web, window, browse, stop, local, most, clock
        self.public, self.rules = public or browse['WEB']['public'], rules
        self.over = False   # close() was called: no browser is started any more
        self.free, self.all, self.lock, self.at, self.out = [], [], threading.Condition(), {}, ''   # at: {address: the window that shows it}. out: why the browser cannot be used
        for s in web.services:
            if 'bind' in s: s['bind'](self.raw, stop.wait)   # a search that is itself a page (searchpage.py)

    where = property(lambda s: s.web.where)
    general = property(lambda s: s.web.general)
    last = property(lambda s: s.web.last)
    missing = property(lambda s: s.web.missing)
    asked = property(lambda s: s.web.companies)
    known = property(lambda s: any(x.get('general') and x['name'] not in s.web.missing for x in s.web.services))   # whether another service for the whole web did search
    same_site = staticmethod(PUBLIC['PAGE']['same_site'])
    here = lambda self, a: self.local and bool(re.match(r'http://(127\.0\.0\.1|localhost):\d+(/|$)', str(a)))

    def host(self, address): return urllib.parse.urlsplit(address).hostname or ''
    def clean(self, address): return str(address) if self.here(address) else self.web.clean(address)
    def search(self, text): return self.web.search(text)

    def take(self, address):
        with self.lock:
            while True:
                if self.stop.is_set(): raise Refused('Stopped.')
                if (w := self.at.get(address)) in self.free: self.free.remove(w); return w
                if len(self.all) < self.most: w = self.make(); self.all.append(w); return w
                if self.free: return self.free.pop(0)
                self.lock.wait(.1)

    def give(self, w):
        with self.lock: self.free.append(w); self.lock.notify()

    def look(self, w, op, host, **k):
        """One question to a browser window. A page that crashed in it is an end like that of the browser, not an answer of the site."""
        v = w.ask(op, self.stop, allow=[host], **k)
        if ENDED.search(v.get('failed') or ''): raise self.browse['Trouble'](v['failed'])
        return v

    def again(self, once):
        """once() reads a page. If DENBOX's own browser ends or does not start meanwhile, it is started once more: reading has no effect, so nothing happens twice. Forms and presses never go this way (webforms.py, browse.py)."""
        try: return once()
        except self.browse['Trouble'] as e:
            if not ENDED.search(str(e)) or self.stop.is_set() or self.over: raise
        return once()

    def raw(self, address):
        """A page as the browser gives it, with its status and all links in their order: for searchpage.py, which reads a list of results. Nothing is thrown away or judged here."""
        host = self.host(address)
        if not self.here(address): self.public(host)
        w = self.take(address)
        try:
            def once():
                v = self.look(w, 'open', host, url=address); first = dict(status=v.get('status') or 0, blocked=v.get('blocked'), failed=v.get('failed'))
                before, until = None, time.monotonic() + SETTLE
                while not first['blocked'] and not first['failed']:
                    v = self.look(w, 'read', host)
                    if v.get('text') == before and before or time.monotonic() > until: break
                    before = v.get('text'); self.stop.wait(.35)
                return dict(first, url=v.get('url') or address, title=v.get('title') or '', text=v.get('text') or '', links=v.get('links') or [], gate=bool(v.get('gate')))
            return self.again(once)
        except self.browse['Trouble'] as e: raise Refused('Stopped.' if self.stop.is_set() else str(e))
        finally: self.give(w)

    def read(self, address, stopped=lambda: False, may=lambda url: None):
        def allowed(a):
            if self.rules and not self.here(a) and not self.rules(a): raise Refused('The rules of the site do not let a program open this page.')
        if self.rules: known = may; may = lambda a: (known(a), allowed(a))   # also where the site sends on to
        allowed(address)
        if self.out: return dict(self.web.read(address, stopped, may), rendered=False, why=self.out)
        host = self.host(address)
        if not self.here(address): self.public(host)   # looked up only now, after the permission
        w = self.take(address)
        try:
            def once():
                def go(to):
                    """Opens it. Where the page sends on to is asked about before it is loaded, each time."""
                    for _ in range(10):
                        v = self.look(w, 'open', host, url=to, ask=True)
                        if v.get('blocked') or not v.get('onward'): return v
                        to = v['onward']; may(to)
                    raise Refused('The page sends you on again and again.')
                v = go(address)
                if v.get('blocked'): raise Refused('The page sends you on to %s, which is another site, so it was not opened.' % v['blocked'])
                if v.get('failed'):
                    e = Refused('The page could not be loaded: ' + v['failed']); e.busy = True; raise e
                if (code := v.get('status') or 0) >= 400:
                    e = Refused('The page is not there any more (%d).' % code if code in (404, 410) else 'The site lets nobody in without a sign-in (%d).' % code if code in (401, 403) else 'The site is too busy now (%d).' % code if code in (429, 503) else 'The site answered with an error (%d).' % code); e.busy = code in (429, 500, 502, 503, 504); raise e
                url = v.get('url') or address
                if url != address: may(url)
                text, before, until = '', None, time.monotonic() + SETTLE
                while True:
                    v = self.look(w, 'read', host)
                    if v.get('onward') and time.monotonic() < until: may(v['onward']); go(v['onward']); before = None; continue   # a page that goes on by itself after it was drawn
                    text = v.get('text') or ''
                    if text == before and len(text) > 20 and not BUSY.search(text) or time.monotonic() > until: break
                    before = text
                    self.stop.wait(.35)
                words, controls = told(text)
                if v.get('gate') and len(words) < 1500: raise Refused('The page wants to know first whether a person is there. Only you can answer that.')
                if len(words) < 3: raise Refused('The page has no readable text.')
                url = v.get('url') or url
                links = {}
                for name, a in v.get('links') or []:
                    a = self.clean(a) if a.startswith('https:') or self.here(a) else ''
                    if a and a != url and name: links.setdefault(a, name)
                with self.lock: self.at = {a: x for a, x in self.at.items() if x is not w}; self.at[address] = self.at[url] = w
                return dict(url=url, host=self.host(url), title=v.get('title') or host, text=words[:LONG], cut=len(words) > LONG, links=[(n, a) for a, n in links.items()][:120], controls=controls, at=self.clock(), rendered=True, edge=told(v.get('edge') or '')[0][:LONG], offers=[(str(n), str(c)) for n, c in v.get('offers') or []])
            return self.again(once)
        except self.browse['Trouble'] as e:
            if self.stop.is_set(): raise Refused('Stopped.')
            if 'could not be started' in str(e) and not self.here(address):
                self.out = 'DENBOX’s browser could not be started, so only the plain text of the page was read.'
                return dict(self.web.read(address, stopped, may), rendered=False, why=self.out)
            raise Refused(str(e))
        finally: self.give(w)

    def picture(self, address, path):
        """A picture of the visible part of a page that was read, for what stands only in a picture. False if the page is no longer shown."""
        w = self.at.get(address)
        return bool(w and w.alive() and w.ask('shot', self.stop, path=str(path)).get('ok'))

    def show(self, address):
        """Brings the window of a page to the front, because the person asked to see it."""
        w = self.at.get(address)
        if w and w.alive(): w.ask('front', threading.Event()); return True
        return False

    def close(self):
        self.over = True
        with self.lock: every, self.all, self.free, self.at = self.all, [], [], {}
        for w in every:
            with contextlib.suppress(Exception): w.close()
