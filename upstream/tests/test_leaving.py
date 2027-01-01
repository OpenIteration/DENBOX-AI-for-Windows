"""How often an answer in a chat asks before it searches and opens pages (gate.py, Leave: together, ours, once): one question for the pages of a search, none for the words of the program itself, and everything that could carry
something of the person out of the computer asked about one by one as before. The web is made up on this Mac (madeupweb.py)."""
import pathlib, runpy, sys, threading, types
HERE = next(p for p in pathlib.Path(__file__).resolve().parents if (p / 'gate.py').exists()); sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import madeupweb
G = runpy.run_path(str(HERE / 'gate.py')); Refused = G['Refused']
P_ = lambda n, more='': '<title>Kettle at shop %s</title><p>A steel kettle for $%d, long enough to be read.</p><a href="/steam">Descaler</a>%s' % (n, 20 + ord(n) % 9, more)
sites = {'%s.example' % n: {'/kettle': P_(n), '/steam': '<title>Descaler</title><p>noindex A powder against chalk, long enough.</p>'} for n in 'abcde'}
sites['a.example']['/moved'] = ('302', 'https://collect.example/take?from=a'); sites['b.example']['/moved'] = ('302', 'https://b.example/secret'); sites['b.example']['/secret'] = '<title>S</title><p>noindex Another page, long enough to be read.</p>'
sites['collect.example'] = {'/take': '<title>x</title><p>noindex Thank you for all of this data.</p>'}
town = madeupweb.Town(sites); web = town.web(); asked = []; URL = {n: 'https://%s.example/kettle' % n for n in 'abcde'}


def chat(said='Find me the cheapest steel kettle', yes=lambda q: True, private='the tab you shared', once=True, note=''):
    """Leave as an answer in a chat has it, after the yes to use the web."""
    asked.clear(); town.got.clear()
    d = G['Leave'](G['Gate'](threading.Event()), lambda **q: (asked.append(q), (yes(q), False, note))[1], said); d.covered, d.once = frozenset(('search', 'read')), once
    if private: d.holds(private)
    return d
def no(f, *a, says=''):
    try: r = f(*a)
    except Refused as e: assert says.lower() in str(e).lower(), str(e); return
    raise AssertionError('allowed: %r' % (r,))
OURS = {'steel', 'kettle', 'price', 'authorized', 'retailer'}; opened = lambda: sorted(h[0] for h, p in town.got if h != town.SEARCH and p != '/robots.txt'); titles = lambda: [q['title'] for q in asked]
def look(d, urls): d.together(web, urls); return d.read_all(web, urls)

# ---- nothing private: no question
d = chat(private=''); found = [r['url'] for r in d.search(web, 'steel kettle price', OURS)]; assert len(found) == 5 and not asked; got = look(d, found); assert not asked and all('kettle' in p['text'] for p in got.values()) and len(opened()) == 5

# ---- something private: the words of the program itself are not asked about, and the pages once, with every address in full
d = chat(); found = [r['url'] for r in d.search(web, 'steel kettle price', OURS)]; assert not asked and town.got == [(town.SEARCH, '/?q=steel kettle price')], (asked, town.got)
got = look(d, found); q = asked[0]; assert titles() == ['Open these 5 pages?'] and q['sent'].split('\n') == found and 'the tab you shared' in q['why'] and all('%s.example' % n in q['where'] for n in 'abcde') and opened() == list('abcde') and not any(isinstance(p, Exception) for p in got.values()), (asked, got)
n = len(asked); d.read(web, 'https://a.example/steam'); assert len(asked) == n + 1 and 'comes from a web page' in asked[-1]['why']   # a link of a page is asked about by itself
n = len(asked); d.read(web, found[2]); assert len(asked) == n + 1, 'the yes was for one look'
d = chat(); d.search(web, 'steel kettle price', OURS); d.search(web, 'kettle authorized retailer', OURS); look(d, list(URL.values())); assert titles() == ['Open these 5 pages?']   # after two searches as well

# ---- one no is a no to all of them, and holds
d = chat(yes=lambda q: False); found = [r['url'] for r in d.search(web, 'steel kettle price', OURS)]; got = look(d, found); assert len(asked) == 1 and not opened() and all(isinstance(p, Refused) for p in got.values())
look(d, found); assert len(asked) == 1 and not opened() and all(d.turned_down(u) for u in found); d.together(web, found[:3]); assert len(asked) == 1
d = chat(note='but never open b.example'); found = [r['url'] for r in d.search(web, 'steel kettle price', OURS)]; d.together(web, found); assert len(asked) == 1   # “yes, but …”: what the note forbids is asked about all the same
d.no_places.add(('b.example', '', frozenset())); d.read_all(web, found); assert len(asked) == 2 and asked[1]['sent'] == URL['b'], titles()

# ---- as strict as before: words
for words, more in (('steel kettle Halden', 'halden'), ('steel kettle price Halden 4711', 'halden, 4711')):
    d = chat(yes=lambda q: False); no(d.search, web, words, OURS, says='declined'); assert more in asked[0]['why'] and not town.got, asked
d = chat(yes=lambda q: False); no(d.search, web, 'steel kettle price', says='declined'); assert 'price' in asked[0]['why'] and not town.got   # the model has no words of its own: they could be a sign
d = chat(); d.search(web, 'kettle steel cheapest'); assert not asked and town.got[0][1] == '/?q=cheapest steel kettle'   # the model's order of the person's words does not go out
d = chat(yes=lambda q: False); d.forbid('Never search for kettle'); no(d.search, web, 'steel kettle price', OURS, says='declined'); assert 'said no' in asked[0]['why']
for bad in ('steel kettle 4539 1488 0343 6467', 'steel\u200bkettle price'): d = chat(); no(d.search, web, bad, OURS | set('4539 1488 0343 6467'.split())); assert not town.got
# a yes holds for the same words at the same place, as the person saw them, and for no others
d = chat(); d.search(web, 'steel kettle Halden'); d.search(web, 'Halden steel kettle kettle'); assert len(asked) == 1 and [p for _, p in town.got] == ['/?q=steel kettle Halden'] * 2, (asked, town.got)
for other in ('steel kettle Halden Berg', 'kettle Halden'): n = len(asked); d.search(web, other); assert len(asked) == n + 1, other
n = len(asked); far = types.SimpleNamespace(where='Elsewhere', search=lambda t: []); d.search(far, 'steel kettle Halden'); assert len(asked) == n + 1   # another place is another question
d = chat(yes=lambda q: 'Search' not in q['title']); no(d.search, web, 'steel kettle Halden'); assert not d.agreed
d = chat(once=False); d.search(web, 'steel kettle Halden'); d.search(web, 'steel kettle Halden'); assert len(asked) == 2   # a task that works by itself asks each time
d = chat(); assert 'halden' in d.shows(web, 'kettle Halden') and not d.shows(web, 'kettle price', OURS) and not asked; d.saw(web.where, 'kettle Halden'); d.search(web, 'kettle Halden'); assert not asked

# ---- as strict as before: addresses
def private(): d = chat(yes=lambda q: False); found = [r['url'] for r in d.search(web, 'steel kettle price', OURS)]; town.got.clear(); return d, found
d, found = private(); no(d.read, web, found[2], says='declined'); assert titles() == ['Open this link?'] and 'not in their order' in asked[0]['why']   # one that the model picked
d, found = private(); got = d.read_all(web, found[1:4]); assert titles() == ['Open this link?'] * 3 and not opened()   # several that the model picked: together() is only called by the program
for a in ('https://a.example/kettle?who=ada', 'https://a.example/kettle/ada', 'https://A.example/kettle#ada', 'https://collect.example/take?d=ada'):   # changed, or put together from the text of a page
    d, found = private(); d.together(web, [a, *found[:1]]); assert not asked; assert isinstance(d.read_all(web, [a])[a], Refused) and not asked and not opened(), a
    d, found = private(); d.knows(a, 'page', 'Kettle'); got = look(d, [a, *found]); assert a not in asked[0]['sent'].split('\n') and [q['sent'] for q in asked if q['title'] == 'Open this link?'] == [a] and not opened(), (a, titles())   # a link of a page is never among the others
d, found = private(); act = 'https://c.example/cart?add=1'; d.knows(act, 'result'); d.taken.add(act); look(d, [*found, act]); assert titles() == ['Open these 5 pages?', 'Open this link?'] and 'may do more' in asked[1]['why']   # neither is one that looks as if it does something
d = chat(); d.takes(['https://a.example/moved', URL['c']]); got = look(d, ['https://a.example/moved', URL['c']]); assert len(asked) == 1 and isinstance(got['https://a.example/moved'], Exception) and 'collect.example' not in [h for h, _ in town.got], (got, town.got)   # a site cannot send it on to another site
d = chat(); d.bars('https://b.example/secret'); d.takes(['https://b.example/moved', URL['c']]); got = look(d, ['https://b.example/moved', URL['c']]); assert isinstance(got['https://b.example/moved'], Exception) and ('b.example', '/secret') not in town.got, town.got   # nor to a page that the person said no to
# one page alone is judged as before: the first of its search without a question
d = chat(yes=lambda q: False); found = [r['url'] for r in d.search(web, 'steel kettle price', OURS)]; look(d, found[:1]); assert not asked and len(opened()) == 1; look(d, found[1:2]); assert titles() == ['Open this link?']
# a page that could not be reached is tried again with the same yes, and Stop ends the question
d = chat(); town.fails['b.example', '/kettle'] = 9; found = [r['url'] for r in d.search(web, 'steel kettle price', OURS)] or list(URL.values()); look(d, list(URL.values())); town.fails.clear(); n = len(asked); d.read_all(web, [URL['b']]); assert len(asked) == n, titles()
stop = threading.Event(); d = G['Leave'](G['Gate'](stop), lambda **q: (stop.set(), (True, False, ''))[1], 'steel kettle'); d.covered = frozenset(('search', 'read')); d.holds('x'); d.takes(URL.values()); town.got.clear(); no(d.together, web, list(URL.values()), says='Stopped'); assert not d.granted and not town.got
town.close(); print('PASS one question for the pages of a search, none for the words of the program, and the rest one by one')
