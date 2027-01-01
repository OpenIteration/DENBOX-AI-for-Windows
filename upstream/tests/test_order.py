"""An order from its review to a verified end (checkout.py): the review and its button, one yes for one order, a price that goes up after the yes, lost and repeated answers, a restart, the same things twice, orders from
before, and the shop's own checkout page. Against a made-up shop and a made-up provider (tests/till.py), at 127.0.0.1 only: no money, no account.    build/runtime/bin/python3 -I tests/test_order.py"""
import dataclasses, json, os, pathlib, random, re, runpy, signal, subprocess, sys, tempfile, threading, time, types
HERE = pathlib.Path(__file__).resolve().parents[1]; C, T = (types.SimpleNamespace(**runpy.run_path(str(HERE / n))) for n in ('checkout.py', 'tests/till.py')); began = time.time()

if sys.argv[1:2] == ['buy']:   # another process, which is ended by force after it has sent
    a = T.Sandbox(None, C, bank=sys.argv[2], shop=sys.argv[3]); c = C.Checkout(a, C.Orders(sys.argv[4]), 't'); q = c.quote('A-7'); g = c.allow(q, 'pm_1', 1, c.review(q)); print('go', flush=True); c.pay(g, 1); sys.exit()


def no(f, says, kind=C.No):
    try: f()
    except kind as e: assert says in str(e), e; return e
    raise AssertionError('allowed: ' + says)


SEEN = []   # everything that a person or a log would get
def scan(folder, *more):
    """No made-up secret in any file, log line or answer."""
    text = '\n'.join([*SEEN, *map(repr, more)]) + '\n'.join(p.read_text(errors='replace') for p in pathlib.Path(folder).rglob('*') if p.is_file())
    for k, v in T.SECRETS.items():
        for m in re.finditer(re.escape(v), text): raise AssertionError((k, text[max(0, m.start() - 60):m.end() + 40]))


tmp = tempfile.TemporaryDirectory(); at, count = pathlib.Path(tmp.name), iter(range(10 ** 6))
def begin(how='', **k):
    t = T.Till(how); path = at / ('o%d' % next(count)) / 'orders.json'; return t, path, lambda task='t', **m: C.Checkout(T.Sandbox(t, C, **dict(k, **m)), C.Orders(path), task)
def buy(c, o='A-1'):
    q = c.quote(o); r = c.pay(c.allow(q, 'pm_1', 1, c.review(q)), 1); SEEN.append(C.told(r)); return r


# ---- the review
till, path, new = begin(); c = new(); q = c.quote('A-1'); card = c.review(q); rows = dict(card['rows']); SEEN.append(json.dumps(card, ensure_ascii=False))
assert card['yes'] == 'Pay $284.60 to Example Store' and rows['Total'] == '$284.60 (USD)' and rows['Paid with'] == 'Blue card, Visa ending in 4242' and rows['Goes to'] == 'Home, San Mateo' and rows['Arrives'] == 'Free delivery by Friday · by Friday, January 1, 2027' and rows['Returns'] == 'Free within 30 days' and rows['Shop'] == 'Example Store (shop.example)' and '$16.00' in rows['The discount rests on'], card
assert rows['Sony WH-1000XM5 headphones, black, new'] == '$263.00' and rows['Tax'] == '$21.60' and rows['Shipping'] == '$0.00' and card['flags'] == []; assert C.review(q, hand=True)['yes'] == 'Go to the checkout page of shop.example' and 'Pay $' not in json.dumps(C.review(q, hand=True))
full = dataclasses.replace(q, extras=(('subscription', 'Example Care', 0, '$9.99 each month from February 1, 2027'), ('membership', 'Example Plus', 0, '$79.00 each year'), ('warranty', 'Two more years', 2500, ''), ('fee', 'Handling', 100, '')), total=q.total + 2600, returns='', recurring='$5.00 each month')
f = ' '.join(C.review(full)['flags']); assert all(x in f for x in ('starts a subscription: Example Care, $9.99 each month', 'signs you up for a paid membership', 'warranty is in it: Two more years, $25.00 now', 'charged again later: $5.00', 'does not say how it can be sent back')) and 'Handling' not in f and dict(C.review(full)['rows'])['Fee: Handling'] == '$1.00 now' and dict(C.review(full)['rows'])['Returns'] == 'The shop does not say', f
for field in ('method', 'destination'): no(lambda: C.review(dataclasses.replace(q, **{field: ''})), 'It is not known')
for bad, says in ((dict(method='Visa 4242 4242 4242 4242'), 'last four'), (dict(destination='12 Juniper Walk Street, San Mateo'), 'not the address'), (dict(destination='San Mateo, CA 94499'), 'not the address'), (dict(destination='Hauptstraße 5'), 'not the address'), (dict(by='Friday'), 'date'), (dict(by='2027-02-30'), 'date'), (dict(extras=(('gift', 'x', 0, ''),)), 'what else'),
                  (dict(extras=(('subscription', 'x', 0, ''),)), 'what else'), (dict(extras=(('warranty', 'x', 5, ''),)), 'add up'), (dict(extras=(('warranty', 'x', True, ''),)), 'amounts'), (dict(recipient='Example\u202eerotS', merchant='x'), 'safely'), (dict(merchant='Example\nStore'), 'safely'), (dict(lines=(('A\u200bB', 1, q.total - q.tax),)), 'safely'), (dict(member=None), 'not complete')): no(lambda: dataclasses.replace(q, **bad), says)
assert C.Quote.of(json.loads(json.dumps(dataclasses.asdict(full)))).digest() == full.digest(); assert C.ADAPTERS == {}
print('ok   the review shows all of the order, names what comes again, and its button says what it does; a card number or an address does not get into it')

# ---- every part of an order is in the yes, and each change is said
other = dict(order='A-2', merchant='Sample Store', host='other.example', recipient='Somebody Else', handover='At the counter', cancel='Never', recurring='$1.00 each week', method='Red card, Mastercard ending in 4444', destination='Work, Oakland', promise='Soon', by='2027-01-05', returns='No returns', member='', lines=(('Sony WH-1000XM4 headphones', 1, 26300),), extras=(('warranty', 'Two more years', 0, ''),), currency='CAD', until=1.0)
said = {}
for k, v in {**other, 'tax': 2161, 'delivery': 1, 'tip': 1, 'total': 0}.items():
    if k == 'total': continue
    p = dataclasses.replace(q, **{k: v}, **(dict(total=q.total + 1) if k in ('tax', 'delivery', 'tip') else {})); w = said[k] = C.changes(q, p)
    assert (p.digest() == q.digest()) == (k == 'until') == (w == []), (k, w)
assert said['by'] == ['The delivery date went from Friday, January 1, 2027 to Tuesday, January 5, 2027.'] and said['method'] == ['The way to pay was “Blue card, Visa ending in 4242” and is “Red card, Mastercard ending in 4444” now.'] and said['tax'] == ['The total went from $284.60 to $284.61.', 'The tax went from $21.60 to $21.61.'] and 'is gone' in said['member'][0], said
assert set(said) | {'total'} == {f.name for f in dataclasses.fields(C.Quote)}; print('ok   each of the %d parts of an order changes the yes, and is said in words' % (len(said) - 1))

# ---- the first of the two that the owner asked for: $284.60 becomes $301.20
g = c.allow(q, 'pm_1', 1, card); till.raised(); e = no(lambda: c.pay(g, 1), 'Nothing was paid', C.Changed); SEEN.append(str(e.what))
assert e.what[0] == 'The total went from $284.60 to $301.20.' and any('$263.00 to $279.00' in w for w in e.what) and e.quote.total == 30120; no(lambda: c.pay(g, 1), 'no yes'); no(lambda: c.pay(g, 1), 'no yes')
assert till.asked == 0 and not till.charges and not till.orders and not path.exists() and c.review(e.quote)['yes'] == 'Pay $301.20 to Example Store'; no(lambda: c.allow(e.quote, 'pm_1', 1, card), 'another order')
print('ok   a price raised from $284.60 to $301.20 after the yes: nothing is sent, the old yes is void, and the new total needs a new one')
for change, says in (('expired', 'What the discount rests on is gone. It was “Member price of Example Store, $16.00 less than the public price”.'), ('later', 'The delivery date went from Friday, January 1, 2027 to Tuesday, January 5, 2027.'), ('recurring', 'New in the order: subscription, Example Care, $9.99 each month from February 1, 2027.')):
    t, p, n = begin(); c = n(); x = c.quote('A-1'); g = c.allow(x, 'pm_1', 1, c.review(x)); getattr(t, change)(); e = no(lambda: c.pay(g, 1), 'Nothing was paid', C.Changed); assert says in e.what and not t.asked and not p.exists(), e.what
print('ok   an ended member discount, a later delivery and a subscription that slipped in: the same')

# ---- the second one: one valid purchase, one order at the shop
till, path, new = begin(); c = new(); r = buy(c); assert r['state'] == 'captured' and till.orders == [dict(order='A-1', number='EX-4471', total='284.60 USD', key=r['key'])] and len(till.charges) == till.asked == 1
assert C.told(r) == 'Paid: 284.60 USD, number PAY-100. The shop has your order, number EX-4471. To cancel it, send it back or get money back is a decision of its own.', C.told(r)
no(lambda: buy(c), 'sent before'); assert any('ordered the same thing before: order A-1 at shop.example' in f for f in c.review(c.quote('A-2'))['flags']) and len(till.orders) == 1
print('ok   one valid purchase makes exactly one order at the shop, and a later one of the same thing is pointed out')
till, path, new = begin('double'); c = new(); r = buy(c); assert till.told == 2 and len(till.orders) == len(till.charges) == 1; before = path.read_text(); word = till.charges[r['key']]
assert c.heard(word) == c.heard(word) == 'shop.example|A-1' and path.read_text() == before and c.heard(dict(word, key='x')) is c.heard(None) is None; c.heard(dict(word, state='pending')); c.heard(dict(word, state='declined')); assert path.read_text() == before; print('ok   the same word of the provider twice changes nothing, at the shop and here')
till, path, new = begin('decline'); c = new(); r = buy(c); assert r['state'] == 'declined' and C.told(r) == 'The payment was declined. Nothing was charged.' and not till.orders; first = r['key']; till.how = ''; r = buy(c); assert r['state'] == 'captured' and len(till.orders) == 1 and r['key'] != first
c.heard(dict(till.charges[r['key']], key=first, reference='PAY-7')); late = [x for x in C.Orders(path).all().values() if x['key'] == first][0]; assert late['state'] == 'captured' and len(C.Orders(path).all()) == 2; print('ok   a refused card is said, only a new yes tries again, and a charge that shows up late for the first try is not lost')

# ---- nobody knows
for how, k in (('timeout', dict(timeout=.2)), ('lost', {})):
    till, path, new = begin(how, **k); c = new(); a = c.adapter; ask_, a.look, a.record = a.record, lambda key: 1 / 0, lambda o: 1 / 0; r = buy(c); s = C.told(r); assert r['state'] == 'unknown' and s.startswith('I couldn’t confirm whether you were charged. I won’t retry.') and all(x in s for x in ('Confirmed: I sent this payment once, over 284.60 USD', 'Not known: whether shop.example took it', 'Look at the page of the shop or your bank')) and 'Paid' not in s, s
    assert len(till.charges) == till.asked == 1; no(lambda: buy(c), 'not settled yet'); q = c.quote('A-1'); no(lambda: c.pay(c.allow(q, 'pm_1', 1), 1), 'sent before: I couldn’t confirm whether you were charged. I won’t retry. It is not sent again.'); no(lambda: c.review(c.quote('A-2')), 'order A-1 at shop.example, 284.60 USD'); q = c.quote('A-2'); no(lambda: c.pay(c.allow(q, 'pm_1', 1), 1), 'not settled yet'); assert till.asked == 1
    again = new(); got = again.look()['shop.example|A-1']; assert got['state'] == 'captured' and got['number'] == 'EX-4471' and till.asked == 1 == len(till.orders); assert again.look() == {}; again.review(again.quote('A-2'))
print('ok   charged, and no answer: said as unknown, not sent again, also not for the same things under another number; after a restart it is cleared up by asking')
till, path, new = begin('lost'); c = new(); c.adapter.look = lambda key: {}; r = buy(c); assert r['state'] == 'captured' and r['reference'] == 'EX-4471'; print('ok   the shop’s own record of a paid order is enough where the provider is silent')
till, path, new = begin('mute'); c = new(); r = buy(c); assert r['state'] == 'captured' and r['number'] == '' and 'has not shown me its own order yet' in C.told(r); print('ok   paid, and the shop shows no order yet: both are said')
till, path, new = begin('other'); c = new(); r = buy(c); assert r['state'] == 'unknown' and 'Paid' not in C.told(r) and 'EX-9999' not in path.read_text(); assert new().look()['shop.example|A-1']['state'] == 'captured'; till, path, new = begin('mute'); c = new(); c.adapter.record = lambda o: dict(order=o, total='1.00 USD', number='EX-1', paid=True); assert buy(c)['number'] == ''; print('ok   a record of another order, or over another amount, is not believed')
till, path, new = begin('lost'); c = new(); c.adapter.record = c.adapter.look = lambda k: {}; r = buy(c); row = c.orders.release('shop.example|A-1', time.time()); assert 'can be ordered again' in C.told(row); no(lambda: buy(c), 'sent before'); no(lambda: c.orders.release('shop.example|A-9', 1), 'no open payment'); till.how = ''; assert buy(c, 'A-2')['state'] == 'captured'; print('ok   the person can say that nothing was charged; the same things can be bought again, the old order is never sent again')
# the provider is still working on it, or has only reserved the amount: the order and the money are told apart, and an end of the program leaves both unknown
till, path, new = begin(); c = new(); pay, look = c.adapter.pay, c.adapter.look; both = lambda o: [(r['kind'], r['state']) for r in o.ledger.all()]; c.adapter.record = lambda o: {}; c.adapter.pay = lambda q, m, key: dict(pay(q, m, key), state='pending'); c.adapter.look = lambda key: dict(look(key), state='pending')   # it is asked before the next review, and still works on it
r = buy(c); assert r['state'] == 'pending' and 'Paid' not in C.told(r) and both(c.orders) == [('order', 'submitted'), ('payment', 'submitted')], (r, both(c.orders)); no(lambda: buy(c), 'not settled yet'); assert till.asked == 1
c.orders.ledger.mine.close(); c2 = new(); assert both(c2.orders) == [('order', 'unknown'), ('payment', 'unknown')]; c2.adapter.look = lambda key: dict(look(key), state='authorized'); c2.adapter.record = lambda o: {}
r = c2.look()['shop.example|A-1']; assert r['state'] == 'authorized' and 'not charged yet' in C.told(r) and both(c2.orders) == [('order', 'confirmed'), ('payment', 'unknown')] and till.asked == 1, (r, both(c2.orders))
r = c2.take('shop.example|A-1', look(c2.orders.all()['shop.example|A-1']['key'])); assert r['state'] == 'captured' and both(c2.orders) == [('order', 'confirmed'), ('payment', 'confirmed')], (r, both(c2.orders)); print('ok   sent, reserved and paid are told apart, also after a new start')
till, path, new = begin('timeout'); till.wait = 5; p = subprocess.Popen([sys.executable, '-I', __file__, 'buy', till.bank.base, till.shop.base, str(path)], stdout=subprocess.PIPE, text=True); p.stdout.readline(); end = time.time() + 20
while not till.orders and time.time() < end: time.sleep(.01)
os.kill(p.pid, signal.SIGKILL); p.wait(); p.stdout.close(); assert C.Orders(path).all()['shop.example|A-7']['state'] == 'unknown'; till.how = ''; c = new(); look_, c.adapter.look = c.adapter.look, lambda key: 1 / 0; record_, c.adapter.record = c.adapter.record, lambda o: 1 / 0; no(lambda: buy(c, 'A-8'), 'not settled yet'); c.adapter.look, c.adapter.record = look_, record_; assert c.look()['shop.example|A-7']['state'] == 'captured' and till.asked == len(till.orders) == 1; print('ok   ended by force in the middle: one order, found again after the restart')
till, path, new = begin(); c = new(); q = c.quote('A-1'); g = c.allow(q, 'pm_1', 1); quote = c.adapter.quote; c.adapter.quote = lambda o: (c.cancel(), quote(o))[1]; no(lambda: c.pay(g, 1), 'You stopped it'); assert not till.asked and not path.exists()
c.adapter.quote = quote; pay = c.adapter.pay; heard = []; c.adapter.pay = lambda *a: (heard.append(c.cancel()), pay(*a))[1]; assert buy(c)['state'] == 'captured' and heard == [True] and c.cancel() is False; no(lambda: c.allow(q, '4242 4242 4242 4242', 1), 'never takes a card'); c.adapter.quote = lambda o: dataclasses.replace(quote(o), until=0); no(lambda: c.pay(c.allow(q, 'pm_1', 1), 1), 'no longer valid'); print('ok   Stop before it is sent: nothing goes out. Stop after that: it is said that it is too late')

till, path, new = begin(); a, b = new('a'), new('b'); q = b.quote('A-2'); g = b.allow(q, 'pm_1', 1, b.review(q)); buy(a); no(lambda: b.pay(g, 1), 'ordered after I showed you this order: order A-1'); assert len(till.orders) == 1 and buy(b, 'A-2')['state'] == 'captured' and len(till.orders) == 2; print('ok   the same thing bought in another chat after the yes: that yes is void too; a new one, with the first order in view, is taken')

# the same thing under another title, in another window, and a clock that is set
A5 = 'Sony WH-1000XM5 Wireless Headphones, Black'
for a_, b_, want in (('Sony WH-1000XM5 Headphones Black', A5, 'same'), ('SONY WH1000XM5/B Noise Cancelling', A5, 'same'), ('Kopfhörer WH 1000 XM5 schwarz', A5, 'same'), ('WH-1000XM5 Wireless Headphones with Case', A5, 'same'), ('Galaxy S24', 'Samsung Galaxy S24 128GB', 'same'), ('Sony WH-1000XM5 Wireless Headphones, Silver', A5, 'near'), ('Sony Noise Cancelling Headphones (B09XS7JWHH)', A5, 'near'), ('Sony Wireless Noise Cancelling Headphones, Black', A5, 'near'), ('Sony XM5 headphones', A5, 'near'),
                     ('Over-Ear Kopfhörer schwarz', A5, 'near'), ('Acme steel kettle 1.7 L', 'ACME Kettle, brushed', 'near'), ('iPhone 15 128GB', 'iPhone 15 256GB', 'near'), ('Ear pads for WH-1000XM5', 'WH-1000XM5 replacement ear cushions', 'near'), ('Sony WH-1000XM4', A5, 'other'), ('Sony WF-1000XM5 earbuds', A5, 'other'), ('Bose QuietComfort headphones', A5, 'other'), ('Ear pads for Sony WH-1000XM5', A5, 'other'), ('Acme kettle K2, steel', A5, 'other'), ('Lark 14 charger', A5, 'other'), ('Garden hose 10 m', A5, 'other')): assert C.kin(a_, b_) == C.kin(b_, a_) == want, (a_, b_, C.kin(a_, b_), C.kin(b_, a_))
def named(q, title, **k): return dataclasses.replace(q, lines=((title, 1, q.lines[0][2]),), **k)
for title, says in (('SONY WH1000XM5/B', 'ordered the same thing before'), ('Sony Wireless Noise Cancelling Headphones', 'can be the same'), ('Sony WH-1000XM5, Silver', 'can be the same')):
    till, path, new = begin(); buy(new('a')); b = new('b'); q = named(b.quote('A-2'), title, host='river.example'); card = b.review(q); assert len(card['flags']) == 1 and says in card['flags'][0] and 'A-1' in card['flags'][0] and len(card['seen']) == 1, card; b.adapter.quote = lambda o: q
    no(lambda: b.pay(b.allow(q, 'pm_1', 1, C.review(q)), 1), 'after I showed you this order'); no(lambda: b.pay(b.allow(q, 'pm_1', 1), 1), 'after I showed you this order'); assert len(till.orders) == 1 and b.orders.free(q, card['seen']) is None
till, path, new = begin(); c = new(); q = named(c.quote('A-2'), 'Acme kettle K2'); buy(c); assert c.review(q)['flags'] == [] == c.review(q)['seen']
till, path, new = begin('lost'); c = new(); c.adapter.record = c.adapter.look = lambda k: {}; buy(c); no(lambda: c.review(named(c.quote('A-2'), 'SONY WH1000XM5/B', host='river.example')), 'not settled yet'); assert 'can be for the same thing is not settled' in c.review(named(c.quote('A-2'), 'Sony Wireless Noise Cancelling Headphones'))['flags'][0]
print('ok   the same thing under another title, at another shop: on the card, or stopped while the first one is open; a card without it is no yes')
for way in ('till', 'hand'):   # window B shows its card, window A orders, B says yes
    till, path, new = begin(); a, b = new('a'), new('b'); q = b.quote('A-2'); o = C.Orders(path); card = o.card(q, way == 'hand'); w = dict(url='https://shop.example/x', private=False)
    first = C.Handoff(a.quote('A-1'), o, lambda: w, lambda: None, seen=o.card(a.quote('A-1'), True)['seen']); first.begin(first.q); o.looks(first.name); o.end(first.name, 'captured', C.L['proof']('shop', 'HB-1'), number='HB-1', reference='HB-1')
    if way == 'till': no(lambda: b.pay(b.allow(q, 'pm_1', 1, card), 1), 'order HB-1', C.Changed)
    else: no(lambda: C.Handoff(q, o, lambda: w, lambda: None, seen=card['seen']).begin(q), 'order HB-1', C.Changed)
    assert not till.asked and any('HB-1' in f for f in o.card(q)['flags'])
real, wall = [1000.0], [time.time()]; till, path, new = begin(); c = C.Checkout(T.Sandbox(till, C), C.Orders(path), 't', lambda: wall[0], lambda: real[0]); q = c.quote('A-1'); g = c.allow(q, 'pm_1', 1, c.review(q)); real[0] += 86400; wall[0] -= 1; no(lambda: c.pay(g, 1), 'too long ago')
h = C.Handoff(q, C.Orders(path), lambda: dict(url='https://shop.example/x', private=False), lambda: None, lambda: wall[0], steady=lambda: real[0]); real[0] += 121; no(lambda: h.begin(q), 'too long ago'); assert not till.asked and not path.exists(); x = C.steady(); time.sleep(.01); assert 0 < C.steady() - x < 5
print('ok   an order from another window after the card was drawn makes the yes void, in both ways of buying; a yes ends also if the clock was set back')

path = at / 'many' / 'orders.json'; put = "import runpy,sys;C=runpy.run_path(sys.argv[1]);o=C['Orders'](sys.argv[2]);[o.put('%s|%d'%(sys.argv[3],n),state='unknown',total='1.00 USD') for n in range(60)]"
many = [subprocess.Popen([sys.executable, '-I', '-c', put, str(HERE / 'checkout.py'), str(path), 'p%d' % k]) for k in range(4)]; assert [p.wait(60) for p in many] == [0] * 4 and len(C.Orders(path).all()) == 240; print('ok   four programs write to the record at once: nothing of it is lost')

# ---- clicks, stops and lost answers in any order
tried = dict.fromkeys(('captured', 'declined', 'unknown', 'none', 'stopped'), 0)
for seed in range(120):
    rnd = random.Random(seed); how = rnd.choice(('', 'lost', 'timeout', 'double', 'decline', 'mute')); till, path, new = begin(how, timeout=.12); till.wait = .2; a, b = new('a'), new('b'); out, events, broke = [], [], []   # two chats
    grants = [(c, c.allow(c.quote(o), 'pm_1', 1)) for c, o in ((a, 'A-1'), (b, rnd.choice(('A-1', 'A-2'))))]; naps = {c: [rnd.random() * .03 for _ in range(4)] for c in (a, b)}
    for c in (a, b):
        c.adapter.pay = lambda *v, c=c, go=c.adapter.pay: (events.append(('sent', c)), go(*v))[1]
        c.adapter.quote = lambda o, n=rnd.random() * .03, go=c.adapter.quote: (go(o), time.sleep(n))[0]   # the shop takes its time to say the price once more: a Stop can fall in there
        if seed % 2: c.adapter.record = lambda o: 1 / 0   # the shop's list cannot be read either
    def press(c, g, nap):
        time.sleep(nap)
        try: out.append(c.pay(g, 1)['state'])
        except C.No as e: out.append(str(e))
        except Exception as e: broke.append(repr(e))
    def stop(c, nap): time.sleep(nap); late = c.cancel(); events.append((late, c))
    many = [threading.Thread(target=press, args=(c, g, n)) for c, g in grants for n in naps[c]] + [threading.Thread(target=stop, args=(c, rnd.random() * .03)) for c in (a, b) if rnd.random() < .5]; rnd.shuffle(many); [x.start() for x in many]; [x.join() for x in many]; assert not broke, (seed, broke)
    taken = len(till.taken()); assert taken <= 1 and len(till.charges) == till.asked, (seed, how, out)
    for n, (what, c) in enumerate(events): assert what is not False or ('sent', c) not in events[n:], (seed, how, 'sent after a Stop that said nothing was on its way')
    if how != 'decline': assert till.asked <= 1 and len(till.orders) == (taken if how != 'mute' else 0), (seed, how, out)
    till.how = '' ; fresh = new('c'); fresh.look(); states = [r['state'] for r in C.Orders(path).all().values()]; assert states.count('captured') == taken and not set(states) & set(C.OPEN), (seed, how, states)
    for s in out: tried[s if s in tried else 'stopped' if 'stopped' in s else 'none'] += 1
assert tried['captured'] and tried['unknown'] and tried['declined'] and tried['stopped'], tried; print('ok   120 times two chats with four clicks each, stops and lost answers in any order: never more than one payment, and its end is found', tried)

# ---- ordered before?
item = dict(model='WH-1000XM5', brand='Sony', kind='headphones', colour='black')
for name, want in {'Sony WH-1000XM5 Wireless Headphones, Black': 'same', 'WH1000XM5/B': 'same', 'Sony WH 1000 XM5': 'same', 'sony wh‑1000xm5 noise canceling headphones with carrying case': 'same', 'Sony WH-1000XM5 + USB cable': 'same', 'Sony WH-1000XM4 Headphones': 'other', 'Sony WF-1000XM5 earbuds': 'other', 'Sony WH-1000XM50': 'other', 'Sony WH-1000XM5 II': 'other', 'Bose QuietComfort': 'other', 'Garden hose': 'other',
                   'Ear pads for Sony WH-1000XM5': 'part', 'WH-1000XM5 ear pads': 'part', 'Sony WH-1000XM5 replacement ear cushions, black': 'part', 'Hard case for WH-1000XM5 headphones': 'part', 'WH-1000XM5 case': 'part', 'Sony WH-1000XM5 Headphones Case': 'part', 'Case compatible with Sony WH-1000XM4 and WH-1000XM5': 'part', 'WH-1000XM5 protection plan': 'part',
                   'Sony WH1000XM5B': 'unsure', 'Sony XM5 headphones': 'unsure', 'Sony wireless headphones': 'unsure', 'Sony WH-10…': 'unsure', 'Something for WH-1000XM5': 'unsure', 'Sony WH-1000XM5 Headphones, case': 'unsure', '': 'unsure'}.items(): assert C.same(item, name) == want, (name, C.same(item, name))
assert C.same(dict(model='iPhone 15'), 'Apple iPhone 15 Pro 128 GB') == 'other' and C.same(dict(model='iPhone 15'), 'iPhone 15 128 GB') == 'same' and C.same(dict(model='iPhone 1'), 'iPhone 15') == 'other' and C.same(dict(model='S24'), 'Galaxy S24+') == 'other' and C.same(dict(model='wh1000xm5'), 'WH-1000XM5') == 'same'
past = lambda *o, **k: dict(dict(complete=True, since='the last 12 months', orders=list(o)), **k); one = lambda name, **k: dict(dict(name=name, number='112-77', date='November 3, 2026', state='Delivered November 5'), **k)
kind, r = C.duplicates(past(one('Sony WH-1000XM5 Headphones, Silver'), one('Garden hose')), item); assert kind == 'found' and r['standing'] == 'ordered' and r['words'] == 'You have ordered this before: “Sony WH-1000XM5 Headphones, Silver” on November 3, 2026, order 112-77. It is in silver, not in black.', r
assert 'does not say in which colour' in C.duplicates(past(one('Sony WH-1000XM5')), item)[1]['words'] and C.duplicates(past(one('Sony WH-1000XM5, black')), item)[1]['words'].endswith('order 112-77.')
for state, want in (('Cancelled', 'cancelled'), ('Your order was canceled on November 4', 'cancelled'), ('Returned', 'returned'), ('Refund issued', 'returned'), ('Delivered. Can be returned until December 5', 'ordered'), ('Not cancelled', 'ordered'), ('Cancel order', 'ordered'), ('Return window closed', 'ordered'), ('1 of 2 returned', 'ordered'), ('', 'ordered'), (None, 'ordered')): kind, r = C.duplicates(past(one('Sony WH-1000XM5 black', state=state)), item); assert kind == 'found' and r['standing'] == want, (state, r)
kind, r = C.duplicates(past(one('WH-1000XM5', state='Cancelled', number='1'), one('WH-1000XM5', number='2')), item); assert r['number'] == '2' and r['more'] == 1 and 'There is 1 more order of it' in r['words']; assert 'there can be a later one' in C.duplicates(past(one('WH-1000XM5', state='Cancelled'), complete=False), item)[1]['words'] and 'was cancelled' in C.duplicates(past(one('WH-1000XM5', state='Cancelled')), item)[1]['words']
assert C.duplicates(past(one('Sony WH-1000XM4'), one('Ear pads for Sony WH-1000XM5')), item) == ('none', 'There is no order of a WH-1000XM5 in the last 12 months that this page shows (2 orders).') and C.duplicates(past(one('', items=['Hose', 'Sony WH-1000XM5'])), item)[0] == 'found' and C.duplicates(past(empty='You have not placed any orders.'), item)[0] == 'none'
for h, says in ((None, 'could not read'), ({}, 'could not read'), (dict(orders=None, why='you are signed out.'), ': you are signed out,'), (past(one('Hose'), complete=False, why='only the first page came'), 'only the first page came'), (past(one('Hose'), complete='yes'), 'could not read all'), (past(one('Hose'), complete=1), 'could not read all'), (past(one('Hose'), {}), 'could not read all'), (past(one('Hose'), 'x'), 'could not read all'), (past(one('Hose', items=['Hose', None])), 'could not read all'),
                (past(), 'shows no order at all'), (past(one('Hose'), since=''), 'how far back'), (past(one('Sony XM5 headphones')), 'cannot tell whether that is the same model')): kind, why = C.duplicates(h, item); assert kind == 'unknown' and says in why, (h, kind, why)
assert C.duplicates(past(one('Hose')), {})[0] == 'unknown'; print('ok   ordered before: the exact model only, colour and cancelled orders are told, and “none” is said only of a list that was read to its end')

# ---- the shop's own checkout page
def hand(order='H-11', word='', **k):
    till, path, _ = begin(); till.word = word; a = T.Sandbox(till, C, host=till.shop.host); q = a.quote(order); tab = T.Tab('%s/checkout/%s' % (till.shop.base, order)); log = SEEN; h = C.Handoff(q, C.Orders(path), tab.where, tab.read, log=log.append, local=True, **k); return till, path, a, q, tab, h
def seen(v): SEEN.append(json.dumps(v, ensure_ascii=False)); return v
till, path, a, q, tab, h = hand(); assert h.state == 'reviewed'; v = seen(h.begin(a.quote('H-11'))); assert v['state'] == 'yours' and v['title'] == 'Your turn on the checkout page of ' + till.shop.host and '$284.60' in v['says'] and 'never sees your card' in v['says']; no(lambda: h.begin(q), 'in your hands')
base = till.shop.base
def through(tab, till, order):
    """What a person does there; before each step somebody asks for a look."""
    yield tab.open('%s/signin/%s' % (till.shop.base, order)); yield tab.open('%s/signin/%s' % (till.shop.base, order), dict(password=T.SECRETS['word'])); yield tab.open('%s/pay/card/%s' % (till.bank.base, order), dict(cc=T.SECRETS['card'])); yield tab.open('%s/pay/code/%s' % (till.bank.base, order), dict(code=T.SECRETS['code']))
for n, _ in enumerate(through(tab, till, 'H-11')):
    if n < 3:
        for done in (False, True): v = seen(h.look(done)); assert v['state'] == 'yours' and tab.reads == [], (n, v)
        assert ('field for a password' in v['says']) == (n == 0) and ('is not at 127.0.0.1' in v['says']) == (n > 0), v
        fresh = C.Handoff(q, C.Orders(path), tab.where, tab.read, log=SEEN.append, local=True); assert fresh.state == 'yours'; scan(at, h.now())
v = seen(h.look()); assert v['state'] == 'confirmed' and tab.reads == ['%s/done/H-11' % base], v; row = C.Orders(path).all()[h.name]; assert row['state'] == 'captured' and row['number'] == 'EX-4471' and v['says'].startswith('Paid: 284.60 USD, number EX-4471.') and len(till.orders) == 1 and h.look(True)['state'] == 'confirmed' and len(tab.reads) == 1
h2 = C.Handoff(q, C.Orders(path), tab.where, tab.read, local=True); no(lambda: h2.begin(a.quote('H-11')), 'begun before'); print('ok   the shop’s own page: not one look during sign-in, card and code, also not when asked; then the confirmation only, and one order')
fresh.look(True); assert fresh.state == 'confirmed'
till, path, a, q, tab, h = hand(); till.raised(); e = no(lambda: h.begin(a.quote('H-11')), 'did not hand it over', C.Changed); assert e.what[0] == 'The total went from $284.60 to $301.20.' and h.state == 'reviewed' and not path.exists(); tab.open(till.bank.base + '/pay/card/H-11'); no(lambda: h.begin(q), 'not the checkout page'); tab.gone = True; no(lambda: h.begin(q), 'not the checkout page'); assert not tab.reads; assert h.stop()['says'] == 'Nothing was ordered or paid.' and not path.exists()
print('ok   another total, or another site: the page is not handed over')
good = '<p>Thank you! Your order is confirmed.</p><p>Order number: EX-5</p><p>Sony WH-1000XM5 headphones</p><p>Subtotal $263.00</p><p>Order total</p><p>$284.60</p>'
for word, state, says, know in ((good, 'ordered', 'confirms your order: number EX-5, 284.60 USD. It does not say that you have paid', ()), (good + '<p>Payment received.</p><p>This order cannot be cancelled.</p>', 'captured', 'Paid: 284.60 USD, number EX-5', ()), (good + '<p>You will be charged once it is sent. It is not paid yet.</p>', 'ordered', 'does not say that you have paid', ()), (good.replace('284.60', '301.20'), 'unknown', 'number EX-5 over $301.20, and you had looked at $284.60', ()), (good, 'unknown', 'does not show a confirmation', ('EX-5',)),
                               (good.replace('WH-1000XM5', 'WH-1000XM4'), 'unknown', 'cannot tell that it is this one', ()), (good.replace('XM5', 'XM4').replace('EX-5', 'H-11'), 'ordered', 'number H-11', ()), ('<p>Thank you for your visit.</p>', 'unknown', 'Not known: whether you paid there', ()), (good.replace('Your order is confirmed.', 'Thanks for shopping with us.'), 'unknown', 'does not show a confirmation', ()), (good.replace('is confirmed', 'will be placed after the payment'), 'unknown', 'does not show a confirmation', ()), ('<p>Your order: WH-1000XM5</p><p>Thank you! Total $284.60</p>', 'unknown', 'Look at the page of the shop or your bank', ()), (good.replace('Order number: EX-5', 'Order number: 4242424242424242'), 'unknown', 'cannot tell', ()),
                               (good + '<p>Your card was declined.</p>', 'unknown', 'does not show a confirmation', ()), ('<p>Your card was declined.</p>', 'pending', 'something did not work', ()), (good + '<p>Order number: EX-6</p>', 'unknown', 'cannot tell', ())):
    till, path, a, q, tab, h = hand(word=word, known=know); h.begin(q); tab.open(till.shop.base + '/done/H-11'); auto = seen(h.look()); assert auto['state'] in ('yours', 'confirmed'); v = seen(h.look(True)); row = C.Orders(path).all()[h.name]; assert row['state'] == state and says in v['says'], (word, row, v); assert ('Paid' in v['says']) == (state == 'captured'), v
    if state == 'unknown': b = C.Handoff(a.quote('H-22'), C.Orders(path), tab.where, tab.read, local=True); no(lambda: b.begin(a.quote('H-22')), 'not settled yet'); assert v['yes'] == 'Look again' and h.look()['state'] == 'unclear'; till.word = good; tab.open(till.shop.base + '/done/H-11'); assert h.look(True)['state'] == ('confirmed' if not know else 'unclear')
till, path, a, q, tab, h = hand(); h.begin(q); tab.gone = True; assert h.look()['state'] == 'yours' and h.look(True)['state'] == 'unclear'; assert 'could not look at the page any more' in seen(h.now())['says']
for unpaid, says, state in ((False, 'Not known: whether you paid there', 'unknown'), (True, 'You said that you did not pay. I did not look at the page', 'cancelled')): till, path, a, q, tab, h = hand(); h.begin(q); v = seen(h.stop(unpaid)); assert v['state'] == 'stopped' and says in v['says'] and C.Orders(path).all()[h.name]['state'] == state and not tab.reads, v
c = C.Checkout(a, C.Orders(path), 't'); assert c.look() == {}; print('ok   an order over another amount, an older one, a thank-you without a number, a closed tab, a stop: said as what it is, and “paid” only where the page says so')

till, path, a, q, tab, h = hand(word=good); h.begin(q); tab.open(till.shop.base + '/done/H-11'); page = tab.read(); h.read = lambda: dict(page, controls=[(3, 'button', 'Place your order', '')]); assert 'still has a button that pays' in seen(h.look(True))['says'] and h.state == 'yours'; h.read = lambda: dict(page, controls=[(3, 'button', 'Buy again', '')]); assert h.look()['state'] == 'confirmed'

# how shops put it: what is done is told from what is still to come, in the same sentence too
N_ = '<p>Order number: EX-5</p><p>Sony WH-1000XM5 headphones</p><p>Order total</p><p>$284.60</p>'
def end(word, controls=(), method=None):
    till, path, a, q, tab, h = hand(word=word); q = dataclasses.replace(q, method=method) if method else q; h = C.Handoff(q, C.Orders(path), tab.where, tab.read, log=SEEN.append, local=True); a.quote = lambda o, q=q: q
    h.begin(q); tab.open(till.shop.base + '/done/H-11'); page = tab.read(); h.read = lambda: dict(page, controls=[*(page.get('controls') or ()), *controls]); v = h.look(True); return C.Orders(path).all()[h.name]['state'], v['says']
ends = lambda many, state, **k: [(w, got) for w in many if (got := end('<p>%s</p>%s' % (w, N_), **k))[0] != state]
assert not (bad := ends(('We’ve received your order and will email you when it ships.', 'We have received your order, and we will write to you once it is on its way.', 'Vielen Dank für Ihre Bestellung und Ihr Vertrauen.', 'Ihre Bestellung ist eingegangen und wird jetzt bearbeitet.', 'Thank you for your order! Orders cannot be combined after they are placed.', 'Thanks for your order. This order cannot be combined with another one.', 'Your order is confirmed; you can expect it on Friday.', 'Ihre Bestellung wurde bestätigt, und wir melden uns, sobald sie unterwegs ist.'), 'ordered')), bad
assert not (bad := [(w, got) for w in ('Once your order is confirmed, we will email you.', 'You will get a message when your order has been received.', 'If your order was placed before noon, it ships today.', 'Your order will be confirmed by email.', 'As soon as your payment arrives, your order is confirmed.', 'Sobald Ihre Bestellung bestätigt ist, schreiben wir Ihnen.', 'Your order is not confirmed yet.', 'Your order could not be placed.', 'Ihre Bestellung wird noch bestätigt.') if (got := end('<p>%s</p>%s' % (w, N_)))[0] in C.HAD]), bad
OPEN_ = ('The invoice must be paid within 14 days.', 'We ship your order as soon as payment is received.', 'Die Rechnung muss innerhalb von 14 Tagen bezahlt werden.', 'Your order ships after payment has been received.', 'Please pay the invoice within 7 days. Orders paid by noon ship today.', 'Bitte überweisen Sie den Betrag. Bezahlt wird per Vorkasse.', 'Amount due: $284.60. Payment confirmed later.', 'Awaiting your payment. Paid orders ship first.', 'Sobald der Betrag bezahlt ist, versenden wir.', 'Payment received? Then we ship. The invoice is due on January 14.', 'Payment is to be confirmed within two days.')
assert not (bad := ends(['Thank you for your order. ' + w for w in OPEN_], 'ordered')), bad
assert not (bad := ends(['Thank you for your order. ' + w for w in ('Payment received.', 'Paid with Visa ending in 4242.', 'Your card was charged and your parcel will leave tomorrow.', 'You paid by card.', 'Bezahlt mit Visa.', 'Payment confirmed. Amount due: $0.00', 'We have received your payment. Payment successful.')], 'captured')), bad
assert end('<p>Thank you for your order. Payment confirmed.</p>' + N_, method='Invoice')[0] == 'ordered' and end('<p>Thank you for your order. Payment confirmed.</p>' + N_)[0] == 'captured'
for c in ((9, 'button', 'Subscribe', ''), (9, 'button', 'Buy now', ''), (9, 'button', 'Check out', ''), (9, 'button', 'Donate', ''), (9, 'link', 'Harbor Credit Card', ''), (9, 'link', 'Warranty expiration', ''), (9, 'button', 'Apply for our credit card', '')): assert end(good, [c])[0] == 'ordered', (c, end(good, [c]))
for c, says in (((9, 'button', 'Place your order', ''), 'still has a button that pays'), ((9, 'button', 'Pay $284.60', ''), 'still has a button that pays'), ((9, 'text field', 'Card number', ''), 'still a field for a password'), ((9, 'combobox', 'Expiration month', ''), 'still a field for a password')): assert says in (got := end(good, [c]))[1] and got[0] == 'pending', (c, got)
assert 'still has a button that pays' in end('<p>Review your cart.</p>', [(9, 'button', 'Buy now', '')])[1] and 'button' not in end('<p>Review your cart.</p>', [(9, 'button', 'Subscribe', '')])[1]
print('ok   what shops say at the end: received and paid, or still to be paid, beside other buttons and links')
for a, b, want in (('Samsung Galaxy S24+', 'Samsung Galaxy S24', 'other'), ('Samsung Galaxy S24+ 256 GB', 'Samsung Galaxy S24 256 GB', 'other'), ('Xiaomi Redmi Note 13 Pro+', 'Xiaomi Redmi Note 13 Pro', 'near'), ('Samsung Galaxy S24+', 'Samsung Galaxy S24 Plus', 'same'), ('Sony WH-1000XM5 + case', 'Sony WH-1000XM5', 'same'), ('Samsung Galaxy S24', 'Samsung Galaxy S24', 'same')): assert C.kin(a, b) == C.kin(b, a) == want, (a, b, C.kin(a, b))

# a page that turns private or foreign in the very moment of the look, and an unsure reader
till, path, a, q, tab, h = hand(); h.begin(q); S = T.SECRETS; leak = ' '.join(S.values()); home = till.shop.base + '/x'
for w, page in ((dict(url=home, private=False), dict(url=home, private=True, text=good + leak)), (dict(url=home, private=False), dict(url=till.bank.base, private=False, text=good + leak)), (dict(url=home, private=False), dict(url=home, private=False, text=good + leak, controls=[(1, 'text field', 'Card number', '= "%s"' % S['card'])])), (dict(url=home, private=None), 0), (dict(url=home), 0), (dict(url='https://' + S['card'] + '.example/' + S['code'], private=False), 0), (dict(url=home.replace('//', '//x@'), private=False), 0), (dict(url='http://[', private=False), 0), (None, 0)):
    h.where, h.read = (lambda: w), (lambda: page or 1 / 0); v = seen(h.look()); assert v['state'] == 'yours' and h.state == 'yours', w
    if page: v = seen(h.look(True)); assert v['state'] == 'yours', v
assert C.at('https://www.shop.example:443/x') == C.at('https://shop.example') == 'shop.example' and not C.at('http://shop.example') and not C.at('http://127.0.0.1:1') and C.at('https://shop.example.evil.example') != 'shop.example'; scan(at, {k: v for k, v in vars(h).items() if k not in ('where', 'read')})
# any walk through the pages: a look never happens at a page that is not the shop's or is private
pages = [(d, p, x) for d in (till.shop.base, till.bank.base, 'https://elsewhere.example') for p in (True, False, None) for x in (good + leak, leak, '')]; looks = 0
for seed in range(400):
    rnd = random.Random(seed); till2, now = None, [None]; path = at / ('w%d' % seed) / 'orders.json'
    def where(): return dict(url=now[0][0] + '/' + S['code'], private=now[0][1])
    def read():
        global looks
        looks += 1; assert now[0][0] == till.shop.base and now[0][1] is not True and (now[0][1] is False or sure), now[0]; return dict(url=now[0][0], text=now[0][2].replace('</p>', '\n').replace('<p>', ''), private=now[0][1])
    now[0], sure = pages[0], False; h = C.Handoff(q, C.Orders(path), where, read, log=SEEN.append, local=True); h.begin(q)
    for _ in range(12):
        now[0] = rnd.choice(pages); sure = rnd.random() < .3
        if rnd.random() < .1: h = C.Handoff(q, C.Orders(path), where, read, log=SEEN.append, local=True)   # a restart
        SEEN.append(json.dumps(h.stop() if rnd.random() < .04 else h.look(sure), ensure_ascii=False))
assert looks > 200; scan(at); assert len(list(at.rglob('orders.json'))) > 400 and not list(at.rglob('.orders-*')); print('ok   %d looks in 400 walks, none of them at a private page or another site; no made-up card number, code, password, name or address in any file, log or answer' % looks)
# which page is that of the new order
q = dataclasses.replace(q, lines=((A5, 1, 26300),)); day = lambda n: (lambda d: '%s %d, %d' % (d.strftime('%B'), d.day, d.year))(__import__('datetime').date.today() - __import__('datetime').timedelta(n)); tail = '\n%s\nTotal: $284.60\nPaid with Visa' % A5; known = ('HB-20377', 'HB-20391'); N = '\nOrder number: HB-20455'
for text, title, links in (('Thank you! Your order was placed' + N, '', ()), ('Home\nYour orders\nCart\nThank you for your order' + N, 'Order received | H', ('Home', 'Your orders', 'Cart')), ('Your order is confirmed\nOrder placed ' + day(0) + N, 'H', ()), ('Thank you for your order' + N + '\nArrives %s\nReturn until %s' % (day(-5), day(-30)), 'H', ()), ('Order confirmed' + N + '\nOrdered\nShipped\nDelivered', 'Order confirmation - H', ()), ('Vielen Dank für Ihre Bestellung\nIhre Bestellung ist eingegangen\nBestellnummer: HB-20455', 'Danke', ())): v = C.confirms(text + tail, q, known, title, links); assert (v['kind'], v['number']) == ('yes', 'HB-20455'), (text, v)
for text, title in (('Your orders\nOrder received' + N, 'H'), ('Order placed ' + day(0) + N, 'My Orders - H'), ('Purchase history\nThank you for your order' + N, 'H'), ('Orders (3)\nYour order is confirmed' + N, 'H'), ('Meine Bestellungen\nBestellung eingegangen' + N, 'H'), ('Thank you for your order\nOrder number: HB-20377', 'H'), ('Thank you for your order\nOrder number: hb20377', 'H'), ('Your order is confirmed\nOrder placed ' + day(32) + N, 'H'), ('Your order is confirmed\nOrder date\n' + day(32) + N, 'H'), ('Order confirmed' + N + '\nDelivered ' + day(9), 'H'), ('Order placed' + N + '\nOrder number: HB-20377', 'H'), ('Thank you for your order' + N + '\nOrder number: HB-20456', 'H')): v = C.confirms(text + tail, q, known, title); assert v['kind'] != 'yes', (text, v)
t = 'Thank you! Your order was placed' + N + tail; v = C.confirms(t, q, None); assert v['kind'] == 'unclear' and v['blind']; assert C.confirms(t, q, known, whole=False)['kind'] == 'yes' and C.confirms(t.replace('Thank you! Your order was placed', 'Order placed'), q, known, whole=False)['kind'] == 'unclear'; print('ok   the page of a finished order is known from a list of orders, from the page of an old one, and from one that nobody could compare')
tmp.cleanup(); print('PASS an order from its review to its end (a made-up shop and a made-up provider), %d s' % (time.time() - began))
