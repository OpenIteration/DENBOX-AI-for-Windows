"""Limits, numbers of pieces, days and colours in the words of a person, amounts and pieces on pages of shops, and what a later message does to a wish: evidence.py, deal.py, shoppages.py and buying.py.
Made-up shops, people and pages; the turn, its web and its questions are stand-ins; no network, no model, no browser."""
import contextlib, datetime, pathlib, runpy, sys, threading, time, types
HERE = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parents[1]; sys.dont_write_bytecode = True; sys.path.insert(0, str(HERE))
S = runpy.run_path(str(HERE / 'shoppages.py')); B = runpy.run_path(str(HERE / 'buying.py')); D = B['D']; E = runpy.run_path(str(HERE / 'evidence.py')); at = datetime.datetime(2026, 12, 28, 10); said = E['said']
W = 'Find me the cheapest black Sony WH-1000XM5 headphones, new, under $300 including tax and shipping, by Friday'; w = D['wanted'](W, at); bad = []; num = 0
def same(name, got, want):
    global num
    num += 1
    if got != want: bad.append('%s: %r and not %r' % (name, got, want))
rows = lambda t: [l.strip() for l in t.strip().split('\n')]

# ---- a limit: the most stays the most, wherever its “not” stands
for rule, lines in (('at most', """I don't want to spend more than $300 · can't spend more than $300 · don't go over $300 · never pay more than $300 · I really can't go above $300 for these · please make sure it doesn't cost more than $300 · It shouldn't be more than $300 in total
    nothing that costs more than $300 please · I'm not willing to pay more than $300 · Anything above $300 is too much for me · more than $300 is out of the question · over $300? no way · If it costs more than $300, skip it · without paying more than $300 · I refuse to spend over $300 · the price must not exceed $300
    price can't be higher than $300 · Don't buy anything that is more expensive than $300 · not a cent over $300 · My wife says no to anything over $300 · avoid offers over $300 · not more than $300 · up to $300 · $300 or less
    Ich will nicht mehr als 300 Euro ausgeben · ich möchte keine 300 Euro überschreiten · auf keinen Fall über 300 € · Es darf nicht mehr als 300 Euro kosten · Mehr als 300 Euro möchte ich nicht ausgeben · über 300 Euro geht gar nicht · Es soll auf keinen Fall teurer als 300 Euro sein
    bitte nichts über 300 € · Mehr als 300 Euro ist mir zu teuer · Wenn es mehr als 300 Euro kostet, lass es · Der Preis darf 300 Euro nicht übersteigen · ohne mehr als 300 Euro zu zahlen · keine Angebote über 300 Euro"""),
        ('over', "a watch over $500 · I want one over $500, not used · No, over $500 please · eine Uhr über 500 Euro · I don't like the cheap ones, show me one over $500"), ('under', "under $300 · I can't find any under $300 · nothing good under $300 so far? · I don't have much, so under $300 · Why not get one under $300?"),
        ('at least', "nichts unter 50 Euro · I don't want one under $50 · not less than $50"), (None, "I don't mind paying more than $300 · Why is that one over $300? · Warum kostet das mehr als 300 Euro? · Es ist mir egal, ob es mehr als 300 Euro kostet")):
    for t in (x.strip() for l in lines.split('\n') for x in l.split('·')): same(t, [l['rule'] for l in E['limits'](t, at)], [rule] if rule else [])
for t, most, n in (('Buy two pairs of Sony WH-1000XM5 under $300 each', 60000, 2), ('Buy 2 Sony WH-1000XM5 at most $250 per pair', 50000, 2), ('Kaufe zwei Sony WH-1000XM5 für je höchstens 300 Euro', 60000, 2), ('Kaufe zwei Sony WH-1000XM5 unter 300 Euro pro Stück', 60000, 2), ('Kaufe 2 Sony WH-1000XM5 unter 300 Euro', 30000, 2), ('Buy 3 Sony WH-1000XM5, each under $300', 90000, 3),
        ('Buy a Sony WH-1000XM5, my budget is $280', 28000, 1), ('Buy 2 Sony WH-1000XM5, I can spend $500', 50000, 2), ('Buy a Sony WH-1000XM5 over $100 but under $300', 30000, 1), ('Sony WH-1000XM5 kaufen, mein Budget liegt bei 280 Euro', 28000, 1), ("Buy a Sony WH-1000XM5, I don't want to spend more than $300", 30000, 1), ('Buy two Sony WH-1000XM5 under $600 for both', 60000, 2)):
    v = D['wanted'](t, at); same(t, (v['most'][1], v['count'], v['rule'] in ('under', 'at most')), (most, n, True))

# ---- how many. What can belong to the name of the thing is not sure, and is asked
for t, n, sure in (('Buy 2 new Sony WH-1000XM5 headphones under $400', 2, 1), ('Buy two Sony WH-1000XM5', 2, 1), ('Buy 2x Sony WH-1000XM5', 2, 1), ('Kaufe zwei Sony WH-1000XM5', 2, 1), ('Kaufe zwei Paar Sony WH-1000XM5 unter 400 Euro', 2, 1), ('Kaufe 2 Stück Sony WH-1000XM5', 2, 1), ('Order 3 steel kettles under $90', 3, 1), ('I need four chairs under $200', 4, 1), ('Sony WH-1000XM5 x2 under $500, please buy', 2, 1),
        ('Find Sony WH-1000XM5, quantity 3, under $900', 3, 1), ('Buy a couple of USB-C cables under $20', 2, 1), ('Buy me one for me and one for my son: Sony WH-1000XM5', 2, 1), ('Kaufe zwei schwarze Toaster bis 60 Euro', 2, 1), ('Buy a 2 slice toaster under $40', 1, 1), ('Buy a 12 inch pan under $30', 1, 1), ('Find a 2-pack of HDMI cables under $15', 1, 1), ('Order a set of 6 glasses under $30', 1, 1),
        ('Get the LEGO 75192 set for less than $700', 1, 1), ('Buy 2 TB SSD under $150', 1, 1), ('Find 3 offers for the Sony WH-1000XM5', 1, 1), ('Need it within 2 days: Sony WH-1000XM5', 1, 1), ('Buy 7 Wonders board game under $50', 7, 0), ('Buy 2 slot toaster under $50', 2, 0), ('Buy headphones for 2', 2, 0)):
    k = D['pieces'](t, (D['wanted'](t, at, sure=True) or {}).get('thing', '')) if 'pieces' in D else (D['count'](t), True); same(t, (k[0], bool(k[1])), (n, bool(sure)))
same('an iPad', (D['wanted']('Buy an iPad under $400', at) or {}).get('thing'), 'iPad'); same('weiß', D['wanted']('Kaufe weiße Nike Air Max 90 unter 130 Euro', at)['colour'], 'white')

# ---- a later message
def later(t, want=w): k, n = D['follows'](t, want, at); return k, n['colour'], '%s %d' % (n['rule'], n['most'][1] // 100), n['by'], n['count'], '+'.join(n['ways'])
old = ('black', 'under 300', '2027-01-01', 1, 'delivery')
def stays(kind, *ts):
    for t in ts: k = later(t); same(t, k if kind != 'ask' else k[0], (kind, *old) if kind != 'ask' else 'ask')
stays('', 'Why is that one over $300?', 'Can I return it by January 31?', 'Is the first one really under $250?', 'Are all of them over $300?', 'When would it arrive, by Monday?', 'Does the second shop deliver by January 9?', 'Did it cost more than $350 last month?', 'Can I exchange it until February 1?', 'Ist das wirklich unter 300 Euro?',
      'Warum kostet der zweite mehr als 300 Euro?', 'Kann ich es bis zum 15. Januar umtauschen?', 'Is free shipping only over $50?', 'Who sells it for under $260?', 'Does pickup cost extra?', 'Rose likes them', 'Meine Tochter Rosa freut sich', 'I pay with my gold card', 'Send it to my home address')
if 'changes' in D: same('a day for the way back', (later('I need to be able to return it by January 31')[1:], ), (old, ))
stays('new', 'Find me a steel kettle under $40', 'Finde mir einen Wasserkocher unter 40 Euro', 'Now find me a toaster under $50', 'I also need a phone case under $15', 'Buy a red bicycle helmet under $60', 'Look for the WH-1000XM4 under $200', 'Ich brauche noch eine Lampe unter 30 Euro', 'Bestell mir eine rote Jacke bis 80 Euro', 'Find me a red kettle')
stays('ask', 'Show me the ones over $300', 'at least $200 please', 'The Harbor one costs up to $400', 'It says it arrives by January 9', 'Zeig mir welche über 300 Dollar', 'Find a xylophone under $40')
stays('elsewhere', 'Order it and send it to my sister Rose', 'Ship it to 14 Green Lane', 'Bestell es und schick es an Frau Rose Braun', 'Send it to my aunt Violet Brown', 'Please deliver it to 5 White Horse Road', 'Can you ship it to my neighbour?')
stays('stay', "No, I don't want the silver one", 'Nein, nicht das silberne', 'Not silver please', 'anything but silver', 'Kein Silber bitte', 'The silver one is ugly')
for t, *new in (('up to $320 then', 'limit', 'black', 'at most 320'), ('Can you find something under $250?', 'limit', 'black', 'under 250'), ("ok but don't spend more than $310", 'limit', 'black', 'at most 310'), ('my limit is $280 now', 'limit', 'black', 'at most 280'), ('Gibt es eins unter 280 Dollar?', 'limit', 'black', 'under 280'), ('Why is that one so dear? Find me one under $240.', 'limit', 'black', 'under 240'),
        ('Take the silver one', 'recolour', 'silver', 'under 300'), ('No, the silver one', 'recolour', 'silver', 'under 300'), ("I don't want black, I want white", 'recolour', 'white', 'under 300'), ('Find silver ones under $280', 'recolour', 'silver', 'under 280'), ('statt schwarz lieber weiß', 'recolour', 'white', 'under 300'), ('Lieber in Hellblau', 'recolour', 'blue', 'under 300'), ('Doch in Rosa', 'recolour', 'pink', 'under 300'), ('What about white under $320?', 'colour', 'white', 'at most 320'[:0] + 'under 320')): same(t, later(t)[:3], tuple(new))
for t, day in (('by Saturday is ok', '2027-01-02'), ('Can I have it by Saturday?', '2027-01-02'), ('Bis Samstag reicht', '2027-01-02')): same(t, later(t)[::3][:2], ('day', day))
for t, n in (('Make it two', 2), ('order two of them', 2), ('zwei Stück bitte', 2), ('Doch lieber zwei Paar', 2), ('Nimm drei', 3)): same(t, later(t)[::5][:1] + later(t)[4:5], ('count', n))
same('each, and then two', D['follows']('make it two', dict(w, each=30000), at)[1]['most'], ['USD', 60000])

# ---- a page: a total, parts of a price, a measure, a tax, a fee
X = 'Sony WH-1000XM5, Black | Shop'; G = ('Color: Black', 'Condition: New', 'Arrives December 31'); F = ('Free shipping', 'Tax $20.00'); wide = dict(w, most=['USD', 90000])
def page(*lines, want=wide, title=X): j = D['judged'](D['read']('\n'.join((title.split(' |')[0], *lines)), title, want, at, 'shop.example'), want, at); return j['state'], said(j['cost']['total']) if j['cost']['total'] else None
same('a total without what comes on top', page('Price: $249.00', 'Total: $249.00', 'Shipping: $9.99', 'Taxes calculated at checkout', *G), ('open', '$258.99')); same('Gesamt', page('$249.00', 'Gesamt: $249.00', *G), ('open', '$249.00'))
same('a whole total', page('$249.00', 'Tax $20.00', 'Shipping $9.99', 'Total $278.99', *G), ('fits', '$278.99')); same('a total without shipping', page('$249.00', 'Tax $20.00', 'Total $269.00', 'Shipping $9.99', *G), ('fits', '$278.99'))
for l in ('4 x $62.25', '36 x $9.69', '$62.25 x 4', '$20.75 for 12 months', '6 x $41.50', '$41.50 × 6', '4 easy payments of $62.25', '4 mal $62.25', '24 Raten à $10.38'): same(l, page(l, 'interest-free', *F, *G), ('open', None)); same(l + ' beside the price', page('$249.00', l, *F, *G), ('fits', '$269.00'))
c = D['wanted']('Buy Lavazza coffee beans under $40', at); more = dict(want=c, title='Lavazza coffee beans | Shop')
for l in (('$17.99 ($0.51 / oz)',), ('$17.99', '$1.02 / 100 g'), ('$17.99', '(1 kg = $35.98)'), ('$17.99', '$0.45 per serving'), ('17.99 USD', '35.98 USD/kg')): same(l, page(*l, 'Free shipping', 'In stock', **more), ('fits', '$17.99'))
same('only by weight', page('$8.16 / lb', 'Free shipping', 'In stock', **more), ('open', None))
for l in ('$249.00 + tax', '$249.00 + VAT'): same(l, page(l, 'Free shipping', *G), ('open', '$249.00')); same(l + ', named', page(l, 'Tax: $20.00', 'Free shipping', *G), ('fits', '$269.00'))
same('one fee, named twice', page('$240.00', 'A $4.99 handling fee applies', 'Handling fee: $4.99', *F, *G), ('fits', '$264.99')); same('two fees', page('$240.00', 'Recycling fee: $4.99', 'Handling fee: $4.99', *F, *G), ('fits', '$269.98'))
u = dict(w, ways=['delivery', 'pickup']); same('picked up', page('Price: $280.00', 'Color: Black', 'Condition: New', 'Tax $15.00', 'Shipping $12.95', 'Arrives December 31', 'Free pickup today', want=u), ('fits', '$295.00')); same('sent', page('Price: $280.00', 'Tax $15.00', 'Shipping $12.95', *G), ('fits', '$307.95'))

# ---- a line about what comes with it, and a day beside a time
for l, needs, has in (('No cable included', 'cable', None), ('kein Kabel enthalten', 'Kabel', None), ('Does not include a power adapter', 'power adapter', None), ('USB-C cable included, charger sold separately', 'charger', 'USB-C cable'), ('Comes without a charging brick', 'charging brick', None), ('ohne Kabel', 'Kabel', None), ('Cable included', None, 'Cable'), ('No tools required', None, None)): m = E['marks'](l); same(l, (m.get('needs'), m.get('includes')), (needs, has))
for q, state in (('Pickup ready by 5 pm on January 5', 'no'), ('Ready by 5 pm on 1/5', 'no'), ('Abholbereit am 5. Januar ab 17 Uhr', 'no'), ('Ready December 28 by 5 pm', 'fits'), ('Ready by 5 pm on 12/28', 'fits'), ('Ready in 3 days by 5 pm', 'open'), ('Ready by 5 pm today', 'fits'), ('Ready by 5 pm', 'fits')):
    f, src = E['Facts'](), dict(ref='R1', title='', url='u'); f.add('offer', 'Oak', 'total', '$75.00', '$75.00 including tax', src, 0.0); f.add('offer', 'Oak', 'ready', '5 pm', q, src, 0.0); same(q, E['offers'](f, E['limits']('charger by 6 pm today under $90 including tax', at), [])[0]['state'], state)

# ---- a sentence that turns its source round
for a, q in (('The mayor resigned.', 'The mayor refused to resign.'), ('The company sold the plant.', 'The company declined to sell the plant.'), ('Profits fell to 20 percent.', 'Profits fell by 20 percent.'), ('Adults pay $12 and children pay $20.', 'Adults pay $20 and children pay $12.'), ('The museum opens Monday and closes Friday.', 'The museum opens Friday and closes Monday.'), ('The judge released the files.', 'The judge declined to release the files.'),
        ('Der Minister trat zurück.', 'Der Minister weigerte sich zurückzutreten.'), ('Der Konzern verkaufte die Tochter.', 'Der Konzern lehnte den Verkauf der Tochter ab.'), ('Die Preise stiegen auf 5 Prozent.', 'Die Preise stiegen um 5 Prozent.')): same(a, bool(E['carried'](a, [q])), True)
for a, q in (('The mayor refused to resign.', 'On Monday the mayor refused to resign.'), ('The strike began on Monday.', 'After the talks failed to bring a deal, the strike began on Monday.'), ('Profits fell by 20 percent.', 'Profits fell by 20 percent to $4 million.'), ('The tour costs $20 and the ticket costs $50.', 'The ticket costs $50 and the tour costs $20.'), ('The company sold the plant.', 'The company sold the plant for $5 million and declined to comment.'),
        ('Kinder zahlen 12 Euro.', 'Erwachsene zahlen 20 Euro und Kinder zahlen 12 Euro.')): same(a, E['carried'](a, [q]), '')

# ---- the basket and the list of orders
N = 'Sony WH-1000XM5 Wireless Headphones, Black'; two = ('Subtotal $526.00', 'Shipping Free', 'Tax $0.00', 'Total $526.00'); one = ('Subtotal $263.00', 'Shipping Free', 'Tax $0.00', 'Total $263.00')
def cart(*lines, want=wide): b = S['basket']('\n'.join(('Checkout', *lines, 'Ship to: Home', 'Paying with Visa ending 4417')), at, want); r = S['right'](b, want, at); return 'two' if any('There are 2' in x for x in r) else 'open' if b['open'] else '; '.join(r) or 'goes on'
for l in ((N, 'Qty', '2', '$526.00'), (N, 'Menge', '2', '$526.00'), (N, 'Quantity', '−', '2', '+', '$526.00'), (N, 'Qty: 2 | Remove | Save for later', '$526.00'), (N, '$526.00', 'Qty', '2'), ('2 x ' + N, '$526.00'), ('2 ' + N, '$526.00'), (N + ' x 2', '$526.00'), (N + ', 2 pcs', '$526.00'), ('2 Stück ' + N, '$526.00'), (N + ' x 2 $526.00',), ('Item', 'Price', 'Qty', 'Total', N, '$263.00', '2', '$526.00')): same(l, cart(*l, *two), 'two')
for l in ((N, 'Qty', '1', '2', '3', '$526.00'), (N, 'Quantity', '$526.00'), ('Your cart (2)', N, '$526.00')): same(l, cart(*l, *two), 'open')
same('two items', cart(N, '$526.00', 'Subtotal (2 items) $526.00', *two[1:]), 'open'); same('two wanted', cart(N, 'Qty', '2', '$526.00', *two, want=dict(wide, count=2)), 'goes on')
for l in ('You save $136.99', 'Free shipping on orders over $50', 'Available store credit: $10.00', 'You earn 263 points worth $2.63', 'Sie sparen $40.00', 'Versandkostenfrei ab $50', 'Your cart (1 item)'): same(l, cart(l, N, '$263.00', *one), 'goes on')
same('a credit that is used', cart(N, '$263.00', 'Store credit −$25.00', *one[:3], 'Total $238.00'), 'goes on'); same('a saving that does not explain it', cart(N, '$263.00', 'You save $40.00', *one[:3], 'Total $283.00'), 'open')
for l, whole in ((('Order placed November 3, 2026 | 3 items | Total $618.50 | Order # HB-1',), False), (('Order placed November 3, 2026 | Order # HB-1', 'Delivered November 6 · 2 items'), False), (('Bestellt am 3.11.2026 | 3 Artikel | Order # HB-1',), False), (('Order placed November 3, 2026 | Order # HB-1 | + 2 more',), False), (('Order placed November 3, 2026 | 1 item | Total $41.20 | Order # HB-1',), True)):
    same(l, S['orders']('\n'.join(('Your orders', '1 order placed in the past 3 months', *l, 'Acme kettle K2, steel')), at)['complete'], whole)

# ---- the chat, with a stand-in for the turn, its pages and its questions
class Turn:
    def __init__(self, web, kept=None, answers=(), last=()):
        self.st = kept or dict(facts={}, refs={}, said=[], rev=0); self.st.update(open=[], remarks=[], done=[]); self.web, self.answers, self.asked, self.searched, self.read_ = web, list(answers), [], [], []
        self.pages = types.SimpleNamespace(general=True, where='a service', last=list(last), host=lambda u: u.split('/')[2], clean=lambda a: a); self.leave = types.SimpleNamespace(secret=lambda: False, agreed=set(), says=lambda x: None); self.facts = E['Facts'](self.st['facts']); self.given, self.fails, self.local, self.plan, self.early, self.reader = [], {}, False, [], [], None
    clock = lambda self: at
    show = remark = lambda self, *a, **k: None
    cleaned = lambda self, text: (text, 0)
    lead = lambda self: ''
    def ask(self, kind, title='', choices=(), **k): self.asked.append((title, list(choices))); return self.answers.pop(0) if self.answers else None
    def tried(self, what, f, sent): return f(), ''
    def again(self, old): return {u: self.page(u) for u in old}
    def page(self, u): self.read_.append(u); t, lines = self.web[u]; return dict(url=u, host=u.split('/')[2], title=t, text='\n'.join(lines), at=time.time(), rendered=True)
    def search(self, words, ours=None, later=None):
        self.searched.append(words)
        for u in self.web:
            if not self.st['refs'].get(u, {}).get('read'): self.st['refs'][u] = dict(read=True); self.reader(u, self.page(u))
    def closed(self, clauses): self.st.update(state='done', phase='completed', clauses=clauses); return self.st
class Order:
    """Notes what would be prepared."""
    def __init__(self): self.got = []
    standing = lambda self, *a: None
    became = lambda self: ('', '')
    leave = lambda self, d: []
    def own(self, text, *more): return ''
    def void(self, d): d.pop('cart', None)
    def best(self, buy): rows = [r for r in buy.rows() if r['state'] == 'fits']; pick = buy.deal.get('pick'); return next((r for r in rows if not pick or r['offer']['url'] == pick), None)
    def prepare(self, buy): r = self.best(buy); self.got.append((r['offer']['name'], buy.want['colour'], buy.want['count'])); return [dict(text='PREPARED', facts=[])]
shop = lambda name, price, *lines, colour='Black': ('https://%s.example/x' % name.lower(), ('Sony WH-1000XM5, %s | %s Audio' % (colour, name), ('Sony WH-1000XM5, ' + colour, 'Color: ' + colour, 'Condition: New', 'Price: ' + price, 'Free shipping', 'Tax $10.00', 'Arrives December 31', *lines)))
WEB = dict([shop('Alder', '$250.00'), shop('Birch', '$260.00'), shop('Cedar', '$265.00')]); order = Order()
def chat(text, kept=None, web=WEB, answers=(), last=(), shared=None):
    t = Turn(web, kept, answers, last); t.st['de'] = E['tongue'](text) == 'de'; t.st['said'].append(text); b = B['Buy'](t, shared, order); b.first = True; st = b.go(text); return t, st, ' '.join(x['text'] for x in st['clauses'])
Q = 'Find me the cheapest black Sony WH-1000XM5 headphones, new, under $300 including tax and shipping'
t, st, text = chat(Q); same('the first answer', 'Alder Audio** in black for **$260.00' in text, True)
# a question or a turned down colour changes nothing, and another thing is looked for by itself
for m in ("No, I don't want the silver one", 'Order it and send it to my sister Rose'): t, st, text = chat(m, st); same(m, (st['deal']['want']['colour'], order.got, 'stays as it was' in text or 'saved at the shop' in text), ('black', [], True))
t, st, text = chat('Show me the ones over $300', st, answers=['No, keep it']); same('it is asked before a limit is lifted', (len(t.asked), st['deal']['want']['most'], 'I changed nothing' in text), (1, ['USD', 30000], True)); t, st, text = chat('Show me the ones over $300', st); same('no answer is no yes', st['deal']['want']['rule'], 'under')
t, st, text = chat('Find me a steel kettle under $40', st, web={}); same('another wish', (st['deal']['want']['thing'], st['deal']['want']['most']), ('steel kettle', ['USD', 4000]))
t, st, text = chat('Find a xylophone under $40', chat(Q)[1], answers=['Something new'], web={}); same('asked, and new', st['deal']['want']['thing'], 'xylophone'); t, st, text = chat('Find me a red kettle', chat(Q)[1], web={}); same('new without a limit', (st['deal']['want']['thing'], st['deal']['want']['colour'], st['deal']['want']['most']), ('kettle', 'red', None))
# only what was named can be “the second one”
vague = dict([shop('Alder', '$250.00'), ('https://birch.example/x', ('Sony WH-1000XM5 | Birch Audio', ('Sony WH-1000XM5', 'Condition: New', 'Price: $245.00', 'Free shipping', 'Tax $10.00'))), ('https://dogwood.example/x', ('Sony WH-1000XM5 | Dogwood Audio', ('Sony WH-1000XM5', 'Condition: New', 'Price: $246.00', 'Free shipping', 'Tax $10.00'))), shop('Cedar', '$265.00')])
order.got.clear(); t, st, text = chat(Q, web=vague); named = [n for n in ('Alder', 'Birch', 'Cedar', 'Dogwood') if n in text]; t, st2, text2 = chat('Order the second one', st, web=vague); same('the second one is the second that was named', order.got, [('Cedar Audio', 'black', 1)]); same('told', len(st['deal']['told']), len(named))
order.got.clear(); t, st3, text3 = chat('Order the last one', st, web=vague); same('the last one is not certain', order.got, []); chat('Why not the others?', st, web=vague); t, st4, text4 = chat('Order the second one', st, web=vague); same('after a second list', (order.got, 'do not know which offer' in text4), ([], True))
# another colour that a page names, which was read before
both = dict(WEB, **{'https://elm.example/x': ('Sony WH-1000XM5 | Elm Audio', ('Sony WH-1000XM5', 'Black $250.00', 'Silver $240.00', 'Condition: New', 'Free shipping', 'Tax $10.00', 'Arrives December 31'))})
t, st, text = chat(Q, web=both); t, st, text = chat('What about the silver ones?', st, web=both); same('silver at the same page', ('In silver the best is: **Elm Audio** for **$250.00**' in text, t.read_, st['deal']['want']['colour']), (True, ['https://elm.example/x'], 'black'))
# how many
t, st, text = chat('Buy 2 Sony WH-1000XM5 under $300 each'); same('two, each with its tax', ('**$520.00**' in text, 'That is for 2 pieces, $250.00 each.' in text), (True, True))
t, st, text = chat('Buy 7 Wonders board game under $50', web={}, answers=['1']); same('asked how many', (t.asked[:1], st['deal']['want']['count']), ([('How many do you want?', ['1', '7'])], 1))
# “go on” after the stop at an earlier order
class Shared:
    n = 0
    def before(self, buy): self.n += 1; return [dict(text='I stopped here. Say “go on” if you want another one.', facts=[])] if buy.want['orders'] else None
    def end(self, why): pass
for go in ('go on', 'yes, go on', 'I want another one', 'weiter', 'Ja, mach weiter', 'Trotzdem kaufen'):
    sh = Shared(); t, st, text = chat(Q + '. Tell me if I bought one before, and share my tab.', shared=sh); same('stopped', (t.searched, 'halt' in st['deal']['want'], st['deal']['want']['orders']), ([], True, True)); t, st, text = chat(go, st, shared=sh); same(go, ('Alder Audio' in text, bool(t.searched), 'halt' in st['deal']['want']), (True, True, False))
same('without a stop “go on” is nothing', D['follows']('go on', w, at)[0], '')
# a service that did not answer is named
t, st, text = chat(Q, last=[('DuckDuckGo', 'DuckDuckGo wants to know first whether a person is there.'), ('Wikipedia', 4)]); same('a silent service', [x for x in st['open'] if 'DuckDuckGo' in x and 'Wikipedia' not in x] != [], True)
t, st, text = chat('Finde mir den günstigsten schwarzen Sony WH-1000XM5 Kopfhörer, neu, unter 300 Dollar', last=[('DuckDuckGo', 'DuckDuckGo wants to know first whether a person is there.')]); same('in German', ([x for x in st['open'] if 'did not' in x], any('nicht geholfen' in x for x in st['open'])), ([], True))
t, st, text = chat('Zeig mir welche über 300 Dollar', st, answers=['Nein, so lassen']); same('the question in German', (t.asked[0][0].startswith('Ihre Grenze war unter 300,00'), 'Ich habe nichts geändert' in text), (True, True))

# ---- negated words are no wishes, and a range is a limit
for t, *want in (('Find me Sony WH-1000XM5 headphones, not refurbished, under $300', 'new', [], ['delivery'], 30000), ('Find me Sony WH-1000XM5 headphones, new, in any colour except black, under $300', 'new', ['black'], ['delivery'], 30000), ('Find me Sony WH-1000XM5 headphones, new or used, under $300', 'any', [], ['delivery'], 30000), ('Buy Sony WH-1000XM5, no used ones, delivered and not picked up', 'new', [], ['delivery'], 0),
        ('Buy Sony WH-1000XM5, it does not have to be new', 'any', [], ['delivery'], 0), ("I don't want to spend more than $300 on new Sony WH-1000XM5 headphones, please find some", 'new', [], ['delivery'], 30000), ('Finde Sony WH-1000XM5 Kopfhörer, keine gebrauchten, nicht in Silber, unter 300 Euro', 'new', ['silver'], ['delivery'], 30000), ("Buy Sony WH-1000XM5, don't look for pickup", '', [], ['delivery'], 0), ('Kaufe Sony WH-1000XM5, alles außer Rosa, nicht zur Abholung', '', ['pink'], ['delivery'], 0), ('Buy Sony WH-1000XM5 between $200 and $280', '', [], ['delivery'], 28000), ('Sony WH-1000XM5 kaufen, zwischen 200 und 280 Euro', '', [], ['delivery'], 28000),
        ('Buy a Sony WH-1000XM5 for around $300', '', [], ['delivery'], 30000), ('Buy a Sony WH-1000XM5 under three hundred dollars', '', [], ['delivery'], 30000), ('Kaufe Sony WH-1000XM5 unter dreihundertfünfzig Euro', '', [], ['delivery'], 35000), ('Buy a Sony WH-1000XM5 from $200 to $280', '', [], ['delivery'], 28000), ('Buy a used Sony WH-1000XM5, pick it up, under $200', 'any', [], ['pickup'], 20000)):
    v = D['wanted'](t, at); same(t, (v['condition'], v['against'], v['ways'], (v['most'] or ['', 0])[1]), tuple(want))
hard = dict(w, seller='authorized', ways=['delivery'], seen=['Alder Audio', 'Birch Sound', 'Cedar Audio'])
for t, key_, value in (('Not from Birch Sound', 'noshop', ['Birch Sound']), ("I don't trust Birch", 'noshop', ['Birch Sound']), ('Nicht von Alder Audio', 'noshop', ['Alder Audio']), ('Anything but Cedar Audio please', 'noshop', ['Cedar Audio']), ('Only from Alder Audio', 'only', ['Alder Audio']), ('Used is fine too', 'condition', 'any'), ('Gebraucht ist auch ok', 'condition', 'any'), ('It does not have to be new', 'condition', 'any'), ('The date does not matter any more', 'by', ''), ("There's no rush", 'by', ''), ('Der Termin ist egal', 'by', ''),
        ('It does not have to be an authorized seller', 'seller', ''), ('Any seller is fine', 'seller', ''), ('Der Händler muss nicht autorisiert sein', 'seller', ''), ('Any colour is fine', 'colour', ''), ('Make it $320', 'most', ['USD', 32000]), ('Raise it to $350', 'most', ['USD', 35000]), ('Could you go to $330?', 'most', ['USD', 33000]), ('I can pay between $310 and $340', 'most', ['USD', 34000])): k, v = D['follows'](t, hard, at); same(t, (bool(k) and k not in ('unclear', 'ask'), v.get(key_)), (True, value))
for t in ('I would rather have it delivered than pick it up', 'No pickup please', 'Lieber liefern statt abholen', 'I do not want to collect it'): same(t, D['follows'](t, dict(w, ways=['delivery', 'pickup']), at)[1]['ways'], ['delivery'])
for t in ('With a longer cable please', 'Not that one', 'I want the version with a case', 'Bitte mit längerem Kabel', 'It has to come with a warranty', 'Only the kind with a jack'): same(t, D['follows'](t, hard, at)[0], 'unclear')
for t in ('Why not from Birch Sound?', 'Is Birch Sound a good shop?', 'Thank you!', 'Tell me more about Alder Audio', 'No problem', 'Not bad', 'nice', 'I like the first one', 'That one looks good', 'Das zweite gefällt mir'): same(t, D['follows'](t, hard, at)[0] in ('', 'others'), True)
same('no limit is asked about', D['follows']('Money is no object', hard, at)[0], 'ask')

# ---- what was not taken in stands between “order it” and the order
def went(text, st): st['said'].append(text); return st   # a message that turn.py sent another way: it is only kept
for m in ('Not from Alder Audio', 'With a longer cable please', 'Ohne die rote Tasche', 'Make it two'):
    st = chat(Q)[1]; order.got.clear(); t, st, text = chat('Order it', went(m, st)); same('missed: ' + m, (len(t.asked), m in t.asked[0][0] if t.asked else '', order.got, 'I ordered nothing' in text), (1, True, [], True))
    t, st, text = chat('Order it', st); same('it is asked again', (len(t.asked), order.got), (1, [])); t, st, text = chat('Order it', st, answers=['Yes, order this one']); same('and with a yes it goes on', order.got, [('Alder Audio', 'black', 1)]); order.got.clear(); t, st, text = chat('Order it', st); same('and is not asked for ever', (t.asked, order.got), ([], [('Alder Audio', 'black', 1)]))
for m in ('Is the noise cancelling good?', 'Thanks, that helps', 'Tell me more about the first one', 'Vergleiche bitte die Akkus', 'I like the first one', 'The second one sounds great'): st = chat(Q)[1]; order.got.clear(); t, st, text = chat('Order it', went(m, st)); same('no change: ' + m, (t.asked, order.got), ([], [('Alder Audio', 'black', 1)]))
st = chat(Q)[1]; order.got.clear(); t, st, text = chat('With a longer cable please', st); same('it says what still counts', all(x in text for x in ('did not understand “With a longer cable please”', 'in black', 'new', 'under $300.00')), True); t, st, text = chat('Order it', st); same('and does not order', (len(t.asked), order.got), (1, []))
st = chat(Q)[1]; order.got.clear(); t, st, text = chat('Order it in silver', went('Not from Alder Audio', st), web=both); same('an order with another colour asks too', order.got, [])
st = chat(Q)[1]; t, st, text = chat('Not from Alder Audio', st); same('a shop that is ruled out', ('nothing from Alder Audio' in text, '**Birch Audio**' in text), (True, True)); order.got.clear(); chat('Order it', st); same('is not ordered from', order.got, [('Birch Audio', 'black', 1)])
t, st, text = chat('Order the one from Alder Audio', st); same('also not by name', ('do not want it from there' in text, order.got), (True, [('Birch Audio', 'black', 1)]))
st = chat(Q, web=both)[1]; t, st, text = chat('What about the silver ones?', st, web=both); t, st, text = chat('No silver please', st, web=both); order.got.clear(); t, st, text = chat('Order it', st, web=both); same('no silver is no silver', (t.asked, order.got), ([], [('Alder Audio', 'black', 1)]))
t, st, text = chat('Finde mir schwarze Sony WH-1000XM5 Kopfhörer, neu, unter 300 Dollar'); t, st, text = chat('Bitte mit längerem Kabel', st); same('German', ('nicht als Änderung verstanden' in text and 'in Schwarz; neu; unter 300,00' in text), True); t, st, text = chat('Bestell es', st); same('German question', t.asked[0][0].startswith('Sie schrieben auch „Bitte mit längerem Kabel“') if t.asked else None, True)
# what lies in a cart is not forgotten with a new wish, and a pickup without a town is none
st = chat(Q)[1]; st['deal']['did'] = ['the Sony WH-1000XM5 headphones went into your cart at Alder Audio']; t, st, text = chat('Find me a steel kettle under $40', st, web={}); t, st, text = chat('Leave it', st, web={}); same('the cart of the wish before', 'went into your cart at Alder Audio' in text and 'I changed nothing' not in text, True)
near = dict([('https://fir.example/x', ('Sony WH-1000XM5, Black | Fir Audio', ('Sony WH-1000XM5, Black', 'Color: Black', 'Condition: New', 'Price: $240.00', 'Tax $10.00', 'Pickup today at Fir Audio, Oakland'))), shop('Alder', '$250.00')])
st = chat(Q + ', by Friday', web=near)[1]; t, st, text = chat('Pickup is fine too', st, web=near); t, st, text = chat('By Thursday', st, web=near); same('no town, no pickup', ('**Alder Audio**' in text, [x for x in t.searched if 'pickup' in x]), (True, []))
st = chat(Q + ', by Friday', web=near)[1]; t, st, text = chat('Pickup is fine too', st, web=near, answers=['Oakland']); same('and with a town it says where', '**Fir Audio**' in text and 'Where: “Pickup today at Fir Audio, Oakland”' in text, True)
t, st, text = chat('Buy a Sony WH-1000XM5, I think $300 was on the sign'); same('a sum that is not understood is named', any('You named $300.00' in x for x in st['open']), True)

# ---- a sentence about two pages
T = runpy.run_path(str(HERE / 'turn.py')); f = E['Facts'](); [f.add('offer', n, 'price', p, 'Price: ' + p, dict(ref='R%d' % i, title='Sony WH-1000XM5, Black | ' + n, url='https://%d.example/x' % i), 0.0) for i, (n, p) in enumerate((('Alder', '$249.00'), ('Birch', '$229.00')))]
me = types.SimpleNamespace(facts=f, rows=lambda: [], clock=lambda: at, asks=lambda: 'Which two are the cheapest?', allowed=lambda c: set()); keys = list(f.now())
for t, good in (('Alder is $249.00 and Birch $229.00.', 1), ('Alder kostet $249.00 und Birch $229.00.', 1), ('Alder is $229.00 and Birch $249.00.', 0), ('Alder is $249.00 and is the cheapest at $229.00.', 0), ('Alder and Birch are both $249.00.', 0), ('Alder is $229.00.', 0)): on, why = T['Turn'].carried(me, dict(text=t, facts=keys)); same(t, (on is not None, bool(why)), (bool(good), not good))

# ---- long words end soon
start = time.monotonic()
for x in ('Find ' + 'a kettle not ' * 400, '4 x ' * 900, 'send it to ' * 500, 'don\'t ' * 900 + 'over $300', '2 ' * 1500, 'one for me and ' * 300): D['wanted'](x, at); D['follows'](x[:300], w, at); E['limits'](x, at); D['hues'](x); D.get('plainly', str)(x); D.get('shops_of', lambda *a: 0)(x, w); S['basket'](x, at, w); E['marks'](x)
same('time', time.monotonic() - start < 20, True)
if bad: print('%d of %d are wrong' % (len(bad), num), *bad, sep='\n  '); raise SystemExit(1)
print('PASS: %d limits, numbers, days, colours, pages and later messages' % num)
