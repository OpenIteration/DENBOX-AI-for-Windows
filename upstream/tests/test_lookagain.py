"""A page that is watched is really looked at again, a watch that does not begin says so, and a search service that did not search is named. The real turnroom.py, turn.py, gate.py, watch.py and publicweb.py; the pages, the search and the model are made up."""
import datetime, json, os, pathlib, runpy, sqlite3, sys, threading, types
HERE = next(p for p in pathlib.Path(__file__).resolve().parents if (p / 'turn.py').exists()); os.chdir(HERE); R = runpy.run_path(str(HERE / 'turnroom.py')); T, WORK = R['TURN'], R['WORK']; G = WORK['GATE']; W = runpy.run_path(str(HERE / 'publicweb.py')); wrong = []
def check(ok, *what): ok or wrong.append(what)
AT = datetime.datetime(2026, 12, 30, 16, 30)


class Pages:
    """The pages of a made-up shop. rules: as pages.py asks them before it opens one."""
    got, price = [], '$89.00'
    where, general, missing, asked, known = 'Made-up search', True, {}, [], True
    def __init__(self, web, window, browse, stop, local=False, rules=None): self.rules = rules
    host = staticmethod(lambda a: a.split('/')[2]); same_site = staticmethod(lambda a, b: a == b); clean = staticmethod(lambda a: a)
    def read(self, address, stopped=None, may=None):
        if self.rules and not self.rules(address): raise G['Refused']('The rules of the site do not let a program open this page.')
        self.got.append(address); return dict(url=address, host=self.host(address), title='Trail shoe', text='Trail shoe\nPrice: %s\nIn stock today' % self.price, links=[], at=AT.timestamp(), rendered=True)
    def close(self): pass


class Turns(R['Turns']):
    def __init__(self, robots=None):
        self.db = sqlite3.connect(':memory:'); self.db.execute('create table turns(id integer primary key,stats text)'); self.news = []
        self.agent = types.SimpleNamespace(journal=None, db=self.db, emit=lambda v: self.news.append(v['agent']['news'])); self.web = lambda: None; self.window = self.browse = None; self.local = True; self.robots = robots; self.now = lambda: AT
        self.PAGES = dict(Pages=Pages); self.watches = T['LATER']['Watches'](self.look, self.watched, wait=lambda stop, s: stop.wait(5))


def watching(text, url, given=True, pages=None, full=False):
    """The answer to a message that asks to watch this page, with a model that reads its price."""
    def tell(messages, limit, form, images=()):
        d = json.loads(messages[1]['content']); at = {l: int(n) for n, l in d.get('lines', {}).items()}
        return json.dumps(dict(things=[dict(about='asked', name='Trail shoe', lines=[dict(line=n, what='price') for l, n in at.items() if 'Price' in l])]))
    leave = G['Leave'](G['Gate'](threading.Event()), lambda **q: (True, False, ''), text); leave.covered = frozenset(('search', 'read'))
    t = T['Turn'](text, 'watch', tell, leave, pages or Pages(None, None, None, None), lambda kind, **k: None, now=lambda: AT); t.full = lambda: full; st = t.go(); return st, T['answer'](st)


# ---- the address of a size or a colour, as shops write it, is opened again like any other; one that would do something each time is not, and that is said at once
SHOP = 'https://shop.example/products/shoe'
for more in ('', '?variant=4123', '?th=1&psc=1', '?skuId=88-2', '?color=blue&size=42', '?pf_rd_p=ab12&ref_=x', '?dwvar_shoe_farbe=blau', '?artikel=77', '?id=4&tab=2'):
    url = SHOP + more; st, says = watching('Watch %s and tell me if it drops below $80' % url, url); w = st.get('watch') or {}; check(w.get('url') == url and w.get('mine') and 'tell you here' in says, 'watched', more, says)
    Pages.got.clear()
    for mine in (True, False):
        try: check('$89.00' in Turns().look(url, threading.Event(), *([True] if mine else [])), 'looked at', more)
        except Exception as e: check(False, 'looked at again', more, mine, str(e))
    check(Pages.got == [url] * 2, 'opened', more, Pages.got)
for more in ('?add-to-cart=12', '?action=delete&id=4', '?variant=4&buy=1', '?bestellen=ja', '?token=ab12', '?id=4&do=unsubscribe'):
    url = SHOP + more; st, says = watching('Watch %s and tell me if it drops below $80' % url, url); check(not st.get('watch') and 'I do not watch it' in says and 'tell you here' not in says, 'not promised', more, says); Pages.got.clear()
    try: Turns().look(url, threading.Event(), True); check(False, 'opened again', more)
    except G['Refused'] as e: check(not Pages.got and 'again and again' in str(e), 'why', str(e))

# ---- the address that the person gave counts as theirs at each look, also where a site shuts programs out; one that was found does not
shut = types.SimpleNamespace(may=lambda a: False); Pages.got.clear()
try: check('$89.00' in Turns(shut).look(SHOP, threading.Event(), True), 'the person\'s own address')
except G['Refused'] as e: check(False, 'the person\'s own address', str(e))
try: Turns(shut).look(SHOP, threading.Event()); check(False, 'opened against the rules')
except G['Refused'] as e: check('rules of the site' in str(e) and len(Pages.got) == 1, str(e))
seen = []; L = T['LATER']; [L['Watches'](lambda *a: seen.append(a) or 'Price: $1', None).look(dict(url='u', value='$1', quote='Price: $1', **k), 's') for k in ({}, dict(mine=True))]; check(seen == [('u', 's'), ('u', 's', True)], 'what a look is told', seen)

# ---- a fourth page: nobody stopped it, it never began
r = Turns(); view = dict(url=SHOP, name='Trail shoe', value='$89.00', quote='Price: $89.00', limit=None, until=AT.timestamp() + 900, every=60, at=AT.timestamp())
for i in range(1, 5): r.db.execute('insert into turns values(?,?)', (i, '{}')); r.watch(dict(turn=i, watch=dict(view)))
said = json.loads(r.db.execute('select stats from turns where id=4').fetchone()[0])['watch']; check('You stopped' not in said['said'] and 'three pages are watched already' in said['said'] and said['state'] != 'on', 'the fourth', said['said'])
st, says = watching('Watch %s and tell me if it drops below $80' % SHOP, SHOP, full=True); check(not st.get('watch') and 'three pages are watched already' in says and 'tell you here' not in says, 'said before it is promised', says)
r.watches.may = lambda turn: False; r.watches.stop(1); check('You stopped this' in json.loads(r.db.execute('select stats from turns where id=1').fetchone()[0])['watch']['said'], 'the person stopped it'); r.close = None; r.watches.close()
off = L['line'](dict(view, state='stopped', off=True, gaps=[], note=''), AT.timestamp())[0]; check('You stopped' not in off and 'switched off' in off, 'web access was switched off', off)

# ---- the service that knows the whole web did not search: the answer says so, whatever else was found
class Trouble(ValueError): pass
def ask(q, why, found=(), needs='web'):
    def closed(words): raise Trouble(why)
    web = W['Web']([dict(name='DuckDuckGo', ask=closed if why else lambda w: list(found), general=True), dict(name='Wikipedia', ask=lambda w: list(found)), dict(name='Crossref', ask=lambda w: [])])
    pages = R['Turns'].__init__.__globals__['runpy'].run_path(str(HERE / 'pages.py'))['Pages'](web, None, dict(WEB=dict(public=lambda h: None)), threading.Event()); pages.read = lambda a, *_: dict(url=a, host='a.example', title='Louvre', text='Louvre\nOpen today until 6 pm, says the page.', links=[], at=AT.timestamp(), rendered=True)
    step = [dict(kind='search', words='Louvre opening hours today'), dict(kind='answer')]
    def tell(messages, limit, form, images=()):
        d = json.loads(messages[1]['content']); props = form.get('properties', {})
        if 'things' in props: return json.dumps(dict(things=[dict(about='asked', name='Louvre', lines=[dict(line=int(n), what='closes') for n, l in d['lines'].items() if 'Open today' in l])]))
        if 'clauses' in props: return json.dumps(dict(clauses=[dict(text='It is open today until 6 pm.', facts=[d['facts'][0]['ref']])] if d.get('facts') else [], open=[]))
        return json.dumps(dict(step.pop(0) if step else dict(kind='answer'), revision=form['anyOf'][0]['properties']['revision']['const']))
    leave = G['Leave'](G['Gate'](threading.Event()), lambda **s: (True, False, ''), q); leave.covered = frozenset(('search', 'read'))
    st = T['Turn'](q, needs, tell, leave, pages, lambda kind, **k: None, now=lambda: AT, line=lambda: True).go(); return st, T['answer'](st)
PERSON = 'DuckDuckGo wants to know first whether a person is there. DENBOX does not answer that in your place.'
st, says = ask('When does the Louvre close today?', PERSON); check('DuckDuckGo did not search' in says and 'Only Wikipedia and Crossref' in says and 'person is there' in says, 'nothing found', says)
st, says = ask('Wann schließt der Louvre heute?', PERSON); check('DuckDuckGo hat nicht gesucht' in says and 'Nur Wikipedia und Crossref' in says and 'Mensch' in says and 'wants' not in says, 'in German', says)
st, says = ask('When does the Louvre close today?', PERSON, [('Louvre', 'Hours', 'https://a.example/louvre')]); check('DuckDuckGo did not search' in ' '.join(st['remarks']) and '6 pm' in says, 'something was found all the same', says, st['remarks'])
st, says = ask('When does the Louvre close today?', '', [('Louvre', 'Hours', 'https://a.example/louvre')]); check('did not search' not in says + ' '.join(st['remarks']), 'it did search', says, st['remarks'])
for w in wrong: print('FAIL', *[str(x)[:300] for x in w])
if wrong: raise SystemExit('%d wrong' % len(wrong))
print('PASS a watched page is looked at again, a watch that does not begin says why, and a service that did not search is named')
