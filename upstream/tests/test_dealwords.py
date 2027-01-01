"""How offers are told (buying.py, deal.py): short at first, the whole list for the asking, in the language of the person, and a sum without the delivery never as one that keeps a limit with delivery. Ordinary pages of shops
that do not call a thing new: taken with a remark, unless something on them speaks of a used one. Made-up shops through the real gate and the real DENBOX Browser from 127.0.0.1; no model, no other network."""
import datetime, json, pathlib, re, runpy, sys, threading, types
HERE = pathlib.Path(__file__).resolve().parent; sys.path[:0] = [str(HERE.parent), str(HERE)]; sys.dont_write_bytecode = True
import offerpages as P, shoptown
T = types.SimpleNamespace(**runpy.run_path(str(HERE.parent / 'turn.py'))); D = types.SimpleNamespace(**T.DEAL); at = datetime.datetime(2026, 12, 28, 10); wrong = []

# ---- ordinary pages: what fits, what stays open, what is kept out
for name, wish, title, host, lines, true in P.FRONTS:
    w = D.wanted(wish, at); assert w, wish; r = D.ranked([D.read('\n'.join(lines), title, w, at, host, 'https://%s/p' % host)], w, at)[0]
    got = 'fits %s%s' % (D.said(r['cost']['total']), ' unsaid' * r['unsaid']) if r['state'] == 'fits' else 'no ' + ' '.join(r['no']) if r['no'] else 'open'
    if not (not got.startswith('fits') if true == 'kept out' else got == true): wrong.append((name, true, got, r['open']))
assert not wrong, wrong
plain = {}
def shown(x, w): return D.read('\n'.join(x[4]), x[2], w, at, x[3], 'https://%s/p' % x[3])
for x in P.ROUNDABOUT:
    w = D.wanted(x[1], at); o = shown(x, w)
    if x[5].startswith('fits'): r = D.ranked([o], w, at)[0]; assert r['state'] == 'fits' and r['unsaid'], (x[0], r); plain.setdefault(x[1], o); continue
    good, other = sorted(D.ranked([o, plain[x[1]]], w, at), key=lambda r: r['at'], reverse=True); assert good['state'] == 'fits' and other['state'] == 'open', (x[0], other['state'], other['open'])
print('ok   %d ordinary pages' % len(P.FRONTS + P.ROUNDABOUT))

# ---- the wish in German
for q, thing, more in (('Finde neue Sony WH-1000XM5 für unter 300 Euro inklusive Versand', 'Sony WH-1000XM5', dict(condition='new', shipping=True)), ('Suche mir einen Toaster bis 40 Euro inkl. Versand', 'Toaster', dict(shipping=True, most=['EUR', 4000])), ('Ich brauche eine schwarze Sony WH-1000XM5 für höchstens 280 Euro', 'Sony WH-1000XM5', dict(colour='black', shipping=False))):
    v = D.wanted(q, at); assert v and v['thing'] == thing and all(v[k] == x for k, x in more.items()), (q, v)
for q in ('Ich brauche einen Flug nach Rom unter 200 Euro', 'Suche mir ein Hotel in Bremen unter 100 Euro', 'Ich möchte schlafen'): assert not D.wanted(q, at), q

# ---- conversations
def town_(pages):
    class Town(shoptown.Shops):
        def page(self, path):
            if path in pages: t, l = pages[path]; return '<html><title>%s</title><h1>%s</h1>%s</html>' % (t, l[0], ''.join('<p>%s</p>' % x for x in l[1:]))
            return super().page(path)
        def find(self, text): self.words.append(text); return [(pages[n][0], 'an offer', self.base + n) for n in pages]
    return Town()
def model(*a, **k): raise SystemExit('prices are not compared by a model')
ENGLISH = re.compile(r"\b(?:the|it|is|not|and|for|with|page|price|delivery|does|say|yet|known|left|out|more|you|your|arrives|returns|new|seller|limit|shops?|every|would|have|search|only|please|Monday|Tuesday|Wednesday|Thursday|Friday|December|January)\b(?! Audio| Sound)")
stop, asks, says = threading.Event(), [], {}
def ask(kind, **s): asks.append((kind, s.get('title') or '', s.get('choices') or [])); return says.get(kind, 'yes' if kind == 'web' else None)
def talk(town, *texts):
    world, st, out = town.world(stop), None, []
    try:
        for x in texts:
            t = T.Turn(x, 'buy', model, world.leave, world.pages, ask, show=lambda **v: None, now=lambda: at, kept=st); st = json.loads(json.dumps(t.go())); out.append((T.answer(st), st))
        return out
    finally: world.pages.close(); town.close()
def german(text, st):
    for x in (text, *st['remarks']):
        left = re.sub(r'„[^“]*“|\*\*[^*]*[A-Z][\w ]*\*\*', ' ', x)
        for n in {o['name'] for o in st['deal']['offers']}: left = left.replace(n, ' ')
        assert not (m := ENGLISH.search(left)) and not re.search(r'[$€£]\d', left), (m, x)

# what stands in quotation marks are the words of a page: they stay as they are, also when a sentence that is German already comes by a second time
for q in ('Arrives Wednesday, December 30', 'Free shipping over $35.00', 'Pickup Monday, December 28, for $1,204.50', 'under $300.00', 'Returns: by Friday, January 15', 'Lieferung bis Mittwoch, 30. Dezember'):
    for x in ('Als Sie bestellten, stand bei Hausrat Nord: „%s“.', 'When you ordered, Hausrat Nord said: “%s”.', 'Hausrat Nord: "%s"', 'Es passt nicht: „%s“; und “%s”', 'It fits: „%s“, “%s”.'):
        x = x.replace('%s', q); y = T.BUY['D']['german'](x); assert y.count(q) == x.count(q) and T.BUY['D']['german'](y) == y, (x, y)
assert T.BUY['D']['german']('It arrives by **Wednesday, December 30**.') == 'Es kommt bis **Mittwoch, 30. Dezember** an.' and '12,00\u00a0$ und „$3.00“' in T.BUY['D']['german']('$12.00 und „$3.00“')

kettles = dict(eins=('Wasserkocher 1,7 l Edelstahl | Küchenhaus', ['Wasserkocher 1,7 l Edelstahl', '34,99 €', 'inkl. MwSt. zzgl. Versand 4,95 €', 'Auf Lager', 'Lieferung bis Mittwoch, 30. Dezember', 'In den Warenkorb']), zwei=('Wasserkocher 1,7 l Edelstahl | Topfladen', ['Wasserkocher 1,7 l Edelstahl', '36,99 €', 'inkl. MwSt., versandkostenfrei', 'Auf Lager', 'Lieferung bis Mittwoch, 30. Dezember', '30 Tage Rückgaberecht', 'In den Warenkorb']),
               drei=('Wasserkocher 1,7 l Edelstahl | Hausrat Nord', ['Wasserkocher 1,7 l Edelstahl', '31,99 €', 'inkl. MwSt. zzgl. Versandkosten', 'Auf Lager', 'In den Warenkorb']))
(a, st), (b, st2), (c, st3) = talk(town_(kettles), P.WK, 'Warum nicht die anderen?', 'Lass es')
assert a.startswith('Das beste passende Angebot: **Topfladen** für **36,99\u00a0€**.') and 'Es kommt bis **Mittwoch, 30. Dezember** an.' in a and 'Nicht sicher: Hausrat Nord, **31,99\u00a0€** ohne Versand. Noch nicht bekannt: was der Versand kostet.' in a and '1 ausgelassen: über Ihrer Grenze (1)' in a and len(a.split()) <= 120, a
assert 'Ausgelassen: Küchenhaus. 39,94\u00a0€ liegt 1,94\u00a0€ über Ihrer Grenze.' in b and c == 'Beendet. Es wurde nichts bestellt oder bezahlt. Ich habe bei keinem Shop etwas geändert. Sagen Sie „weiter“, und ich mache damit weiter.', (b, c)
for x in ((a, st), (b, st2), (c, st3)): german(*x)
# the same shops, asked in English; and only one that does not say what delivery costs
(a, _), = talk(town_(kettles), 'Find me the cheapest Wasserkocher for under 38 euros including shipping'); assert a.startswith('The best one that fits: **Topfladen** for **€36.99**.') and 'Not certain: Hausrat Nord, **€31.99** without delivery. Not known yet: what delivery costs.' in a, a
(a, st), = talk(town_(dict(drei=kettles['drei'])), P.WK); assert a.startswith('Nichts von dem, was ich gefunden habe, erfüllt sicher alles. Nicht sicher: Hausrat Nord') and not st['deal']['best'], a; german(a, st)
# every kind of reason, in German
Q = 'Finde mir günstige schwarze Sony WH-1000XM5, neu, von einem autorisierten Händler, bis Freitag für unter 300 Euro inklusive Steuern und Versand, mit meinem Mitgliedspreis. Meine alte Bestellung ist egal'
W = dict(D.wanted('Find the cheapest black Sony WH-1000XM5, new, from an authorized seller by Friday for under $300 including tax and shipping', at)); town = shoptown.Shops(); world = town.world(stop)
try:
    t = T.Turn('Finde sie', 'buy', model, world.leave, world.pages, ask, show=lambda **v: None, now=lambda: at); t.st['de'] = True; b = T.BUY['Buy'](t); b.deal.update(want=dict(W, member=True), offers=b.offers); b.look(b.want); st = b.ready(); text = T.answer(st); german(text, st); assert len(text.split()) <= 120 and len(st['remarks']) > 6, (len(text.split()), text)
    b.deal['want'] = dict(W, most=['USD', 27000]); st = b.ready(); german(T.answer(st), st); assert 'Ihre Grenze müsste' in T.answer(st), T.answer(st)
    st = b.closed(b.beside(dict(b.want, colour='silver'))); german(T.answer(st), st); assert 'in Silber' in T.answer(st), T.answer(st)
finally: world.pages.close(); town.close()
# the questions, too; an answer in German is understood
says['question'] = 'Köln'; asks.clear(); t = types.SimpleNamespace(st=dict(de=True), ask=ask, show=lambda *a: None, leave=types.SimpleNamespace(says=lambda x: None)); b = T.BUY['Buy'](t); assert b.near() and b.deal['near'] == 'Köln' and asks[0][1] == 'In der Nähe welcher Stadt soll ich nach Abholung suchen?', asks
says['question'] = 'Ja, diese Wörter'; b.deal['want'] = dict(D.wanted('Kaufe Zorblatt Stifte unter 10 Euro', at), thing='Zorblatt Stifte', doubt=['Zorblatt']); assert b.clear() and b.want['thing'] == 'Zorblatt Stifte' and 'Darf ich im Netz nach „Zorblatt Stifte“ suchen?' in asks[-1][1], (asks[-1], b.want)
# ---- new was asked for. A page that says so comes first, whatever the others cost; one that does not say it is named with that remark, in the first sentence and on the review
NEW_, ORD = ('Condition: New', 'In stock'), ('In stock',)
def front(shop, price, *lines, data='', menu='Headphones', foot='Imprint', button='Add to cart'):
    return ('Sony WH-1000XM5 Headphones | ' + shop, '<html><title>Sony WH-1000XM5 Headphones | %s</title>%s<header><nav><a href=/x>%s</a></nav></header><main><h1>Sony WH-1000XM5 Headphones</h1><p>%s</p><p>Free shipping</p><button>%s</button>%s</main><footer><p>%s</p></footer></html>' % (shop, data and '<script type="application/ld+json">%s</script>' % json.dumps({'@type': 'Product', 'name': data[0], 'offers': [{'@type': 'Offer', 'itemCondition': 'https://schema.org/%sCondition' % c} for c in data[1:]]}), menu, price, button, ''.join('<p>%s</p>' % l for l in lines), foot))
def fronts(**pages):
    class Town(shoptown.Shops):
        def page(self, path): return pages[path][1] if path in pages else super().page(path)
        def find(self, text): self.words.append(text); return [(pages[n][0], 'an offer', self.base + n) for n in pages]
    return Town()
Q = 'Find me the cheapest new Sony WH-1000XM5 headphones for under $330'
sure, plain_ = front('Alder', '$310.00', *NEW_), front('Birch', '$289.00', *ORD)
(a, st), (b, _), (c, _) = talk(fronts(alder=sure, birch=plain_), Q, 'Why not the others?', 'Why not Birch?')
assert a.startswith('The best one that fits: **Alder** for **$310.00**. It fits: new, under $330.00.') and 'Cheaper, but the page does not say that it is new: Birch for **$289.00**.' in a and 'Also fits' not in a and st['deal']['told'][0].endswith('/alder'), a
assert 'Not certain: Birch, **$289.00**. The page does not say that it is new.' in b and b == c, (b, c)
(a, _), = talk(fronts(alder=sure, birch=front('Birch', '$319.00', *ORD)), Q); assert a.startswith('The best one that fits: **Alder**') and 'Cheaper' not in a and '1 more is not certain.' in a, a
(a, _), = talk(fronts(birch=plain_, cedar=front('Cedar', '$299.00', *ORD)), Q); assert a.startswith('The best one that fits: **Birch** for **$289.00**, but the page does not say that it is new. It fits: under $330.00.') and 'Also fits: Cedar for **$299.00**, but the page does not say that it is new.' in a, a
(a, st), = talk(fronts(birch=plain_), 'Finde neue Sony WH-1000XM5 Kopfhörer für unter 330 Dollar'); assert a.startswith('Das beste passende Angebot: **Birch** für **289,00\u00a0$**, aber die Seite sagt nicht, dass es neu ist.'), a; german(a, st)
(a, st), = talk(fronts(alder=sure, birch=plain_), 'Finde neue Sony WH-1000XM5 Kopfhörer für unter 330 Dollar'); assert 'Billiger, aber die Seite sagt nicht, dass es neu ist: Birch für **289,00\u00a0$**.' in a, a; german(a, st)
# what the shop writes for machines counts, for this thing and unless a sentence on the page tells otherwise. The menu, the foot and the customers are not the page
M5 = 'Sony WH-1000XM5'
for name, page_, says_ in (('data', front('Alder', '$310.00', data=(M5, 'New')), 'It fits: new'), ('data of another thing', front('Alder', '$310.00', data=('Sony WH-1000XM4', 'New')), 'but the page does not say that it is new'), ('data of a used one', front('Alder', '$310.00', data=(M5, 'Used')), 'Left out: Alder. It is not new: “itemCondition: UsedCondition”'),
        ('data that differ', front('Alder', '$310.00', data=(M5, 'New', 'Refurbished')), 'Not certain: Alder'), ('data and a sentence', front('Alder', '$310.00', 'Stood on our counter for customers to try.', data=(M5, 'New')), 'and “Stood on our counter for customers to try.” about its condition'),
        ('a sentence', front('Alder', '$310.00', 'Came out of a recording studio.'), 'has “Came out of a recording studio.”'), ('the menu and the foot', front('Alder', '$310.00', *NEW_, menu='Used gear', foot='Our outlet: open box and renewed'), 'It fits: new'), ('the button', front('Alder', '$310.00', button='Place bid'), 'Not certain: Alder'),
        ('customers', front('Alder', '$310.00', *NEW_, '</p><h2>Reviews</h2><p>Came with a scratch and was replaced.'), 'It fits: new'), ('a part of it', front('Alder', '$310.00', 'Brand new ear cushions'), 'but the page does not say that it is new'), ('as good as', front('Alder', '$310.00', 'As good as brand new'), 'Not certain: Alder')):
    (a, b), (l, _) = ((x, y) for x, y in talk(fronts(alder=page_), Q, 'Why not the others?')); assert says_ in a + ' ' + l and ('It fits: new' in a) == (says_ == 'It fits: new'), (name, a, l)
# the review says it, and only for the offer that is ordered; the cheapest of all is asked about when it does not say it
O = runpy.run_path(str(HERE.parent / 'ordering.py')); seen = []
class Order:   # the real choice of the offer and the real notes of the card, without a shop
    def __init__(self, st): self.deal, self.past, self.host = st, {}, lambda: ''
    def best(self, buy): return next(iter([r for r in buy.rows() if r['state'] == 'fits' and r['offer']['url'] == (self.deal.get('pick') or r['offer']['url'])]), None)
    def standing(self): return None   # as the real one says it when nothing is on record
    def own(self, text, *more): got = O['OWN']['about'](text, {}, self.deal); return got and 'taken for a question about an order: ' + text or ''   # the real rule, with nothing on record
    def prepare(self, buy): seen.append((self.best(buy)['offer']['name'], O[KIND].notes(self, buy.want))); return [dict(text='Shown.', facts=[])]
KIND = next(k for k, v in O.items() if isinstance(v, type) and hasattr(v, 'notes') and hasattr(v, 'prepare')); LINE = 'The page of the shop does not say that it is new.'
def ordered(pages, *texts, answer=None):
    seen.clear(); town = fronts(**pages); world, st = town.world(stop), None; says['question'] = answer
    try:
        for x in texts:
            t = T.Turn(x, 'buy', model, world.leave, world.pages, ask, show=lambda **v: None, now=lambda: at, kept=st); b = T.BUY['Buy'](t); b.order = Order(b.deal); st = json.loads(json.dumps(b.go(x)))
        return list(seen)
    finally: world.pages.close(); town.close()
two = dict(alder=sure, birch=plain_)
assert ordered(two, Q, 'Order it') == [('Alder', [])] and ordered(dict(birch=plain_), Q, 'Order it') == [('Birch', [LINE])] and ordered(two, Q, 'Order the one from Birch') == [('Birch', [LINE])], seen
assert ordered(two, Q, 'Order the cheapest one', answer='Alder for $310.00') == [('Alder', [])] and ordered(two, Q, 'Order the cheapest one') == [], seen; assert asks[-1][2] == ['Alder for $310.00', 'Birch for $289.00, but the page does not say that it is new'], asks[-1]
assert ordered(dict(birch=plain_), 'Finde neue Sony WH-1000XM5 Kopfhörer für unter 330 Dollar', 'Order it') in ([('Birch', ['Die Seite des Shops sagt nicht, dass es neu ist.'])], [('Birch', [LINE])]), seen

# ---- pages of shops as people write them, 40 of them by somebody who did not know the reader: never told as new without a word for it, and most of the ordinary ones are kept
lost, all_, wrong = 0, 0, []
for p in json.loads((HERE / 'shopfronts.json').read_text('utf-8')):
    w = D.wanted(P.F if p['lang'] == 'en' else P.FD, at); w['most'] = [w['most'][0], 40000]; o = D.read(p['text'], p['title'], w, at, 'shop.example', 'https://shop.example/p', dict(edge=p['edge'], offers=p['offers'], controls=[(0, 'button', b, '') for b in p['buttons']])); r = D.ranked([o], w, at)[0]
    if r['state'] == 'fits' and not r['unsaid'] and p['truth'] != 'said new': wrong.append((p['name'], o.get('condition')))
    if p['truth'] != 'not new': all_ += 1; lost += r['state'] != 'fits' and any('new' in x or 'condition' in x for x in [*r['open'], *r['no'].values()])
assert not wrong and lost * 4 <= all_, (wrong, lost, all_)
print('ok   %d pages of shops as people write them, %d of %d ordinary ones left open' % (len(json.loads((HERE / 'shopfronts.json').read_text('utf-8'))), lost, all_))
print('PASS: offers told briefly, in German and in English, and ordinary pages of shops')
