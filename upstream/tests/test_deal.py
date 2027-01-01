"""One thing to buy (deal.py, buying.py): what is taken from the wish, what a page may say, and the whole conversation through the real gate and the real DENBOX Browser with made-up shops. Nothing is ordered here; that is tests of the order."""
import datetime, json, pathlib, runpy, sys, threading, types
HERE = next(p for p in pathlib.Path(__file__).resolve().parents if (p / 'turn.py').exists()); sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import shoptown
T = types.SimpleNamespace(**runpy.run_path(str(HERE / 'turn.py'))); D = types.SimpleNamespace(**T.DEAL); Q = shoptown.Q; at = datetime.datetime(2026, 12, 28, 10)

# ---- the wish
w = D.wanted(Q, at)
assert (w['thing'], w['models'], w['colour'], w['condition'], w['seller'], w['by'], w['most'], w['rule'], w['ways'], w['count']) == ('Sony WH-1000XM5 headphones', ['WH1000XM5'], 'black', 'new', 'authorized', '2027-01-01', ['USD', 30000], 'under', ['delivery'], 1), w
assert all(w[k] for k in ('tax', 'shipping', 'address', 'member', 'orders', 'tab', 'prepare'))
for t, thing, more in (('I need a USB-C cable under $10', 'USB-C cable', {}), ('Get me the Bosch GSR 12V-15 for less than 120 euros by Saturday', 'Bosch GSR 12V-15', dict(by='2027-01-02', most=['EUR', 12000])), ('Buy two pairs of Sony WF-1000XM5 for at most $400', 'Sony WF-1000XM5', dict(count=2, rule='at most')), ('Where can I get the cheapest Lark 14 R2 charger?', 'Lark 14 R2 charger', dict(most=None))):
    v = D.wanted(t, at); assert v and v['thing'] == thing and all(v[k] == x for k, x in more.items()), (t, v)
for t in ('Find a recipe for soup', 'What is the capital of Nepal?', 'Buy me a coffee', 'I want to sleep', 'Explain why prices rise', 'Find the cheapest black ones, new, under $300'): assert not D.wanted(t, at), t
for s in D.searches(w): assert '300' not in s and 'address' not in s and 'Friday' not in s, s
assert D.models('Sony WH-1000XM5, wh1000xm5 with USB-C, 30 hours, 40mm') == ['WH1000XM5'] and D.models('5G and WiFi6, 1080p') in ([], ['5G'])

# the program vouches for its own fixed words, the person's words, a known maker and the model, and for no other word of a search
W_ = lambda t: set(__import__('re').findall(r'\w+', t.casefold()))
for text in (Q, 'Find me the cheapest black Sony WH-1000XM5 headphones, new, from an authorized seller, under $300. I want to pick them up.', 'Buy the cheapest silver Bose QC45', 'cheapest new WH1000XM5 under $300', 'günstigste schwarze Sony WH-1000XM5 Kopfhörer, neu', 'Find the cheapest steel kettle under $40'):
    v = D.wanted(text, at); assert v, text
    for s in D.searches(v, 'Oakland'): assert W_(s) <= D.ours(v, [text], 'Oakland'), (s, W_(s) - D.ours(v, [text], 'Oakland'))
assert {'sony', '1000xm5', 'price', 'retailer', 'black'} <= D.ours(w, []) and not {'headphones', 'berg', 'under', '300', 'oakland'} & D.ours(w, []) and 'berg' not in D.ours(dict(w, thing='Berg Sony WH-1000XM5'), [Q])

# ---- a page: only what is written there, and nothing that looks alike
def read(title, *lines, want=w): return D.read('\n'.join((title, *lines)), title, want, at, 'shop.example')
def judge(title, *lines, want=w, member=False): return D.judged(read(title, *lines, want=want), want, at, member)
good = ('Color: Black', 'Condition: New', 'Authorized Sony dealer', 'Free shipping', 'Tax $20.00', 'Arrives December 31'); X = 'Sony WH-1000XM5, Black | Shop'
assert judge(X, 'Price: $270.00', *good)['state'] == 'fits'
for price, state in (('$279.99', 'fits'), ('$280.00', 'no'), ('$280.01', 'no')): assert judge(X, 'Price: ' + price, *good)['state'] == state, price   # exactly $300.00 is not under it
assert 'exactly the limit' in judge(X, 'Price: $280.00', *good)['no']['cost']
for title, lines, key in (('Sony WH-1000XM4, Black | Shop', ('Works like the WH-1000XM5',), 'model'), ('Case for Sony WH-1000XM5 | Shop', (), 'model'), ('Sony WH-1000XM5 replacement ear pads', (), 'model'), ('Sony WH-1000XM5 (Renewed), Black | Shop', (), 'condition'), (X, ('Not an authorized dealer',), 'seller'), (X, ('Out of stock',), 'stock')):
    j = judge(title, 'Price: $100.00', *(l for l in good if not (key == 'seller' and 'Authorized' in l or key == 'condition' and 'New' in l)), *lines); assert key in j['no'], (title, lines, j['no'], j['open'])
for left, says in (('Tax $20.00', 'the tax'), ('Free shipping', 'delivery costs'), ('Arrives December 31', 'arrives is not known'), ('Condition: New', 'that it is new'), ('Authorized Sony dealer', 'authorized')):
    j = judge(X, 'Price: $200.00', *(l for l in good if l != left)); assert j['state'] == 'open' and any(says in o for o in j['open']), (left, j)
j = judge(X, 'Price: $200.00', *good[:-1], 'Arrives December 20'); assert 'when it arrives is not known' in j['open'] and not j['no'], j   # an old page, and not next year
j = judge(X, 'Price: $200.00', *good[:-1], 'Arrives Jan 4'); assert j['no'] == {'day': 'it arrives by Monday, January 4'}, j
assert D.latest('Dec 30 – Jan 2', at) == (datetime.date(2027, 1, 2), False) and D.latest('3-5 business days', at) == (datetime.date(2027, 1, 4), True) and D.latest('Friday', datetime.datetime(2027, 1, 1, 9))[0] is None
o = read(X, 'Price: $270.00', '12 payments of $25.00 per month', 'You save $130.00', 'Save $20 with code HELLO', 'Premium membership required, $49.00 per year', 'Subscribe and pay $9.99 monthly', *good, 'You might also like', 'Sony WH-1000XM5 case', 'Price: $15.00')
assert o['price']['v'] == ('USD', 27000) and {x['kind'] for x in o['extras']} >= {'again'} and len(o['extras']) == 2, o
o = read(X, 'Price: $270.00', 'Protection plan $29.99, added to your cart', *good); assert D.cost(o, w)['total'] == ('USD', 27000 + 2000 + 2999)   # what the shop slipped in counts
o = read(X, 'Price: $290.00', 'Member price: $250.00, ended December 20', *good); assert 'member' not in o and o['expired']
o = read(X, 'Price: $290.00', 'Member price: $250.00, ends January 5', *good); r = D.ranked([o], w, at); assert r[0]['member'] and r[0]['state'] == 'fits' and r[0]['cost']['most'] and 'at most $270.00, which is $40.00 less' in D.against(r), D.against(r)
rows = D.ranked([read(X, 'Price: $290.00', *good), dict(read('Sony WH-1000XM5 Black | Later', 'Price: $200.00', *good[:-1], 'Arrives Jan 4'))], w, at); c = D.change(rows, w)
assert [k for k, _ in c] == ['day', 'cost'] and 'Monday, January 4' in c[0][1] and '$310.00' in c[1][1], c

# things without a model name of their own: the numbers, a “Pro” that was not asked for, the storage and the size
def like(wish, title, *lines): return read(title, 'Price: $100.00', *lines, want=D.wanted(wish, at))
for wish, title, lines, is_ in (('cheapest iPhone 17 Pro 256GB in blue', 'Apple iPhone 17 Pro 256GB Blue | Shop', (), True), ('cheapest iPhone 17 Pro 256GB in blue', 'Apple iPhone 16 Pro 256GB Blue | Shop', (), False), ('cheapest iPhone 17 Pro 256GB in blue', 'Apple iPhone 17 Pro Max 256GB Blue | Shop', (), False), ('cheapest iPhone 17 256GB', 'iPhone 17 Pro 256GB | Shop', (), False), ('cheapest iPhone 17 Pro 256GB', 'iPhone 17 Pro 512 GB | Shop', (), False),
        ('cheapest iPhone 17 Pro 256GB', 'iPhone 17 Pro | Shop', (), None), ('cheapest iPhone 17 Pro 256GB', 'iPhone 17 Pro | Shop', ('Storage: 256 GB', 'Storage: 512 GB'), None), ('buy me white Nike Air Max 90 size 43 under $130', 'Nike Air Max 90 White | Shop', ('Size: 43',), True), ('buy me white Nike Air Max 90 size 43 under $130', 'Nike Air Max 95 White | Shop', ('Size: 43',), False), ('Get the LEGO 75192 set for under 700 euros', 'LEGO 75192 Millennium | Shop', (), True), ('cheapest kettle Acme Boil under $40', 'Garden chairs | Shop', (), None)):
    o = like(wish, title, *lines); assert o['matches'] is is_, (wish, title, o['matches'], o['why'])
for t in ('cheapest hotel in Oakland tonight', 'Find me a cheap flight to Rome under $400', 'Help me find a gift idea for my dad under $50'): assert not D.wanted(t, at), t
v = D.wanted('Order two boxes of Lavazza coffee beans for less than 40 dollars', at); assert v['thing'] == 'Lavazza coffee beans' and v['count'] == 2, v
assert D.wanted('find the lowest price for a new Kindle Paperwhite', at)['thing'] == 'Kindle Paperwhite' and D.wanted('best deal on a Dyson V15 right now?', at)['thing'] == 'Dyson V15'

# ---- the next message
for t, k in (('Actually, pickup is fine too,', 'ways'), ('What about the silver ones?', 'colour'), ('Take the silver one', 'recolour'), ('Leave it.', 'leave'), ('ok never mind', 'leave'), ('up to $320 then', 'limit'), ('by Saturday is ok', 'day'), ('Why not the first one?', ''), ('Why not the others?', 'others'), ('What about the rest?', 'others'), ('Warum nicht die anderen?', 'others'), ('Welche hast du ausgelassen?', 'others'), ('Why not silver?', 'colour'), ('Why not Friday?', ''), ('Do not leave it at the door', '')): assert D.follows(t, w, at)[0] == k, (t, D.follows(t, w, at)[0])
assert D.follows('Actually, pickup is fine too', w, at)[1]['ways'] == ['delivery', 'pickup'] and w['ways'] == ['delivery']

# ---- which way a message takes: the words are a hint, the state says what is possible, and the model decides (intent.py)
kept = dict(deal=dict(want=w)); I = types.SimpleNamespace(**T.INTENT); says = lambda force, of, way: lambda messages, limit, form: json.dumps({'is': force + ('-' + way if force == 'prepare' else ''), 'of': of})
assert 'buy' in T.hints(Q) and 'buy' not in T.hints('Is the pharmacy open now?') and 'buy' in T.hints('Leave it', True, kept=kept) and 'buy' not in T.hints('Leave it', True)
now = I.situation(can=['web', 'buy'], hints=T.hints(Q))
assert I.read(Q, now, says(force='prepare', of='none', way='buy'))[:2] == ('prepare', 'buy') and I.read(Q, now, says(force='talk', of='none', way='answer')).way == 'answer'
now = I.situation([dict(id='wish:1', kind='wish', name='black headphones', way='buy', waits=True)], can=['web', 'buy'], hints=T.hints('What about the silver ones?', True, kept=kept))
assert I.read('What about the silver ones?', now, says(force='change', of='o1', way='buy'))[:3] == ('change', 'buy', 'wish:1') and I.read('What about the silver ones?', now, says(force='talk', of='none', way='answer')).way == 'answer'
def silent(*a): raise SystemExit('the model was asked before something was ended')
assert I.read('Leave it', now, silent)[:3] == ('cancel', 'buy', 'wish:1')

# ---- the conversation
town, stop, shown, asks = shoptown.Shops(), threading.Event(), [], []
def model(*a, **k): raise SystemExit('prices are not compared by a model')
def ask(kind, **s): asks.append((kind, s.get('title'))); return {'web': 'yes', 'question': 'Oakland, 1200 Oak Street 94607'}.get(kind)
def say(text, w_, kept=None, **k): t = T.Turn(text, 'buy', model, w_.leave, w_.pages, ask, show=lambda **v: shown.append(v), now=lambda: at, kept=kept, **k); st = json.loads(json.dumps(t.go())); return st, T.answer(st)
world = town.world(stop)
try:
    st, text = say(Q, world)
    for piece in ('The best one that fits: **Harbor Audio** in black for **$286.10**.', '$263.00 for the price plus $23.10 for tax', 'It fits: new, authorized seller, under $300.00.', 'It arrives by **Thursday, December 31**.', 'Returns: “Free returns within 30 days”', 'Also fits: Riverside Sound for **$297.66**', '6 left out: another thing or a part (2)', 'I could not see a member price', 'I compared 8 shops', 'cannot see your earlier orders'):
        assert piece.casefold() in text.casefold(), (piece, text)
    assert len(text.split()) <= 120, (len(text.split()), text)
    # the whole list: behind the sources, and for the asking
    stw, textw = say('Why not the others?', world, json.loads(json.dumps(st)))
    for piece in ('Cheap Sound. It is the WH-1000XM4', 'it is a part or an accessory', 'It is not new', 'A discount at Old Coupon Audio is over', 'Import Corner. The seller is not authorized', 'over your limit', 'Slowbox. It arrives by Wednesday, January 6'):
        assert piece.casefold() in textw.casefold() and any(piece.casefold() in r.casefold() for r in st['remarks']), (piece, textw, st['remarks'])
    assert stw['deal']['want'] == st['deal']['want'] and stw['deal']['best'] == st['deal']['best'] and len(town.words) == 2
    _, textw = say('Why not Import Corner?', world, json.loads(json.dumps(st))); assert textw.startswith('Left out: Import Corner.') and 'Padly' not in textw, textw
    _, textw = say('Why not Fennel Radio?', world, json.loads(json.dumps(st))); assert textw == 'I did not look at an offer of Fennel Radio.', textw
    assert 'no previous order' not in text.casefold() and 'did not order' not in text.casefold() and any('spoke to an AI' in r for r in st['remarks'])
    assert all(st['facts'][k]['quote'] and st['facts'][k]['source']['url'] for c in st['clauses'] for k in c['facts']) and st['clauses'][0]['facts']
    assert any(v.get('plan') for v in shown) and any(v['found'] and 'Checking the others' in v['doing'] for v in shown), 'the first offer was not shown before the end'
    assert not any(x in ' '.join(town.words) for x in ('300', 'address', 'Friday')) and not town.sent
    # pickup too: what was found stays, only local stock is looked for, and the street and postcode go nowhere
    n, words = len(town.got), len(town.words); st2, text2 = say('Actually, pickup is fine too', world, st)
    assert 'The best one that fits: **Oak Street Audio** in black for **$270.80**' in text2 and 'pick it up on **Monday, December 28**' in text2 and 'Also fits: Harbor Audio for **$286.10**' in text2, text2
    assert len(town.words) == words + 1 and not any(x in town.words[-1] for x in ('1200', '94607')) and [g for g in town.got[n:] if 'favicon' not in g] == ['/pick'], (town.words[words:], town.got[n:])
    # silver, only beside it
    st3, text3 = say('What about the silver ones?', world, st2); assert 'In silver the best is: **Harbor Audio** for **$277.30**' in text3 and '$6.50 more than the black one at Oak Street Audio' in text3 and 'Your black one stays as it was' in text3 and st3['deal']['want']['colour'] == 'black' and st3['deal']['best'] == st2['deal']['best'], text3
    # ten minutes later one price has moved: seen before it is used
    for o in st['deal']['offers']: o['at'] -= 700
    town.prices['harbor'] = '$279.00'; st4, text4 = say('up to $299 is my limit', world, json.loads(json.dumps(st))); assert text4.startswith('Harbor Audio went up by $16.00, to $302.10.') and 'The best one that fits: **Riverside Sound**' in text4, text4
    # leave it: nothing more is asked of anybody, and it says what was changed
    n, q = len(town.got), len(asks); st5, text5 = say('Leave it.', world, st4); assert text5 == 'Stopped. Nothing was ordered or paid. I changed nothing at any shop. Say “go on” to take it up again.' and len(town.got) == n and len(asks) == q, text5
    # the wish rests: only what speaks of it takes it up again
    assert st5['deal']['over'] and all('buy' in T.hints(x, True, kept=st5) for x in ('Order it', 'Take the silver one', 'Actually silver', 'What about the silver ones?')), T.hints('Order it', True, kept=st5)
    for x in ('Why do cats sleep so much?', 'Thanks!', 'What is the weather in Halden today?', 'Write a poem about silver', 'What is on at the cinema on Friday?'): assert 'buy' not in T.hints(x, True, kept=st5), (x, T.hints(x, True, kept=st5))
    # nothing qualifies: which one thing would have to change
    town.prices['harbor'] = '$263.00'; st6, text6 = say(Q.replace('$300', '$270'), town.world(stop)); assert 'Nothing I found fits all of it' in text6 and 'You would have to change one thing.' in text6 and 'Your limit would have to be more than $286.10: Harbor Audio' in text6 and '“#' not in text6, text6
    print('PASS: the wish, the pages, the comparison and the conversation about one thing to buy')
finally: stop.set(); world.pages.close(); town.close()
