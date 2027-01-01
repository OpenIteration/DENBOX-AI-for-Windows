"""What is read from pages of shops, from the last page before paying and from the words of a wish: made-up shops, people and streets, no network, no model. Pages and what is true on them: offerpages.py."""
import datetime, json, pathlib, re, runpy, sys, types
HERE = pathlib.Path(__file__).resolve().parent; sys.path[:0] = [str(HERE.parent), str(HERE)]; sys.dont_write_bytecode = True
import offerpages as P
T = types.SimpleNamespace(**runpy.run_path(str(HERE.parent / 'turn.py'))); D = types.SimpleNamespace(**T.DEAL); S = runpy.run_path(str(HERE.parent / 'shoppages.py')); at = datetime.datetime(2026, 12, 28, 10); wrong = []
KEPT = ('Quillfeather', 'Juniper', '94499')

# ---- offers
for name, wish, title, host, lines, true in P.PAGES:
    w = D.wanted(wish, at); r = D.ranked([D.read('\n'.join(lines), title, w, at, host or 'shop.example')], w, at)[0]; c = r['cost']['total']
    if not (r['state'] == 'open' if true == 'open' else r['state'] == 'no' and true[3:] in r['no'] if true.startswith('no ') else r['state'] == 'fits' and c and 'fits ' + D.E['said'](c) == true): wrong.append((name, true, r['state'], c, r['no'], r['open']))
assert not wrong, wrong
o = D.read('Condition: New\n$263.00\nFree shipping\nArrives Thursday, December 31 to Ada Quillfeather, 12 Juniper Walk, Oakland 94499', 'Sony WH-1000XM5 | Harbor', D.wanted(P.W, at), at, 'x.example'); assert o['arrives']['v'] == '2026-12-31' and not any(x in str(o) for x in KEPT), o
print('ok   %d pages of offers' % len(P.PAGES))

# ---- the last page before paying
w = D.wanted(P.W, at)
for name, inside, day, changes, true in P.BASKETS:
    b = S['basket'](P.last(inside, day, changes), at, w); got = ' | '.join(S['right'](b, w, at) + b['open']) or 'goes on'
    if not (got == 'goes on' if true == 'goes on' else true in got): wrong.append((name, true, got))
    if any(x in json.dumps(b, default=str) for x in KEPT): wrong.append((name, 'an address is kept', b))
assert not wrong, wrong
b = S['basket'](P.last('', 'Arriving Thursday, December 31 to Ada Quillfeather, 12 Juniper Walk, Oakland, CA 94499', ()), at, w); assert b['by'] == '2026-12-31' and not any(x in str(b) for x in KEPT), b
print('ok   %d last pages before paying' % len(P.BASKETS))

# ---- only the thing goes into a search
for q, private in P.WISHES:
    w = D.wanted(q, at); out = ' '.join(D.searches(w)).casefold() if w else ''
    if any(re.search(r'\b%s\b' % re.escape(p), out) for p in private.split()): wrong.append((q, out))
assert not wrong, wrong
for q, thing in (('Order two boxes of Lavazza coffee beans for less than 40 dollars', 'lavazza coffee beans'), ('Buy a Sony WH-1000XM5 and send it to Ada Quillfeather at 12 Juniper Walk, Oakland, under $300', 'sony wh-1000xm5'), ('cheapest waterproof hiking boots for women under $90', 'waterproof hiking boots'),
                 ('Get the LEGO 75192 set for under 700 euros', 'lego 75192'), ('Kaufe eine Kaffeemaschine unter 200 Euro', 'kaffeemaschine'), ('cheapest iPhone 17 Pro 256GB in blue', 'iphone 17 pro 256gb'), ('cheapest case for Sony WH-1000XM5 under $30', 'case for sony wh-1000xm5')):
    assert thing in D.searches(D.wanted(q, at))[0].casefold(), (q, D.searches(D.wanted(q, at)))
print('ok   %d wishes' % len(P.WISHES))

# ---- the town for pickup, and a word that may be somebody's name: asked for, and nothing goes out before
class Bag:
    def __init__(self, *says): self.says, self.asked, self.out = list(says), [], []; self.leave = types.SimpleNamespace(says=self.out.append)
    def ask(self, kind, **s): self.asked.append(s); assert not self.out; return self.says.pop(0) if self.says else None
    def show(self, *a, **k): pass
def buy(want, *says):
    t = Bag(*says); t.st = {}; t.clock = lambda: at; b = T.BUY['Buy'](t); b.deal.update(dict(want=want) if want else {}); return t, b
for says, town, n in ((['Oakland'], 'Oakland', 1), (['Oakland, CA'], 'Oakland, CA', 1), (['Hillsboro, OR'], 'Hillsboro, OR', 1), (['Leipzig, Germany'], 'Leipzig, Germany', 1), (['12 Juniper Walk', 'Oakland'], 'Oakland', 2), (['12 Juniper Walk', 'no'], '', 2), ([None], '', 1), (['no'], '', 1), (['anywhere'], '', 1), (['near me', 'Köln'], 'Köln', 2), (['New York'], 'New York', 1), (['Ada Quillfeather', 'Oakland'], 'Oakland', 2), (['Walnut Creek', 'Walnut Creek'], 'Walnut Creek', 2), (['Oakland, 1200 Oak Street 94607', 'Oakland'], 'Oakland', 2)):
    t, b = buy(None, *says); ok = T.BUY['Buy'].near(b); assert ok == bool(town) and b.deal.get('near', '') == town and len(t.asked) == n and t.out == ([town] if town else []) and bool(b.limits) == (not town), (says, ok, b.deal, t.asked, t.out)
odd = next(w for q, _ in P.WISHES if (w := D.wanted(q, at)) and w['doubt']); words = odd['doubt']
for says, kept in ((None, False), ('Yes, these words', True)):
    t, b = buy(json.loads(json.dumps(odd)), says); T.BUY['Buy'].clear(b); out = ' '.join(D.searches(b.want)); assert len(t.asked) == 1 and all((x in out) == kept for x in words) and not b.want['doubt'], (says, words, out)
t, b = buy(D.wanted(P.W, at)); assert T.BUY['Buy'].clear(b) and not t.asked
print('PASS: offers, last pages, wishes and towns, read only as far as they say something')
