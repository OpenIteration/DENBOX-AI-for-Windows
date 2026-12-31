"""Questions about the person's own order (orders.py): which ones they are, and what is answered from the record alone, in English and German. No model, no web, no window."""
import json, pathlib, runpy, sys, tempfile, time
HERE = next(p for p in pathlib.Path(__file__).resolve().parents if (p / 'turn.py').exists())
O, C = (runpy.run_path(str(HERE / n)) for n in ('orders.py', 'checkout.py')); asks, answer = O['asks'], O['answer']
AT = 1798452000.0
row = lambda **k: dict(dict(state='captured', way='hand', things=['Sony WH-1000XM5 Wireless Headphones, Black'], total='284.60 USD', host='harbor.example', shop='Harbor Audio', number='HB-20455', reference='HB-20455', at=AT, promise='Arrives Thursday, December 31', by='2026-12-31', returns='Free returns within 30 days', cancel='You can cancel until it ships', tax='21.60 USD', delivery='0.00 USD'), **k)
one = [row()]
assert set(O['OPEN']) == set(C['OPEN']) and set(O['HAD']) == set(C['HAD'])

# ---- which messages are about an order that is there
HERE_ = {'How much did I pay in total?': 'pay', 'How much was it?': 'pay', 'What did it cost?': 'pay', 'What did I pay for the headphones?': 'pay', 'What is my order number?': 'number', 'Order number?': 'number', 'When will it arrive?': 'arrive', 'When do I get it?': 'arrive', 'Has it shipped yet?': 'where', 'Where is my order?': 'where',
         'Which shop was it?': 'shop', 'Where did I buy it?': 'shop', 'What did I order?': 'what', 'When did I order it?': 'when', 'Did I order anything?': 'any', 'Did you buy it?': 'any', 'Did the order go through?': 'any', 'Can I return it?': 'back', 'Can I cancel my order?': 'cancel', 'Which card did I use?': 'card', 'How much was the shipping?': 'fees', 'Will it arrive by Friday?': 'arrive',
         'Wie viel habe ich bezahlt?': 'pay', 'Was hat es gekostet?': 'pay', 'Wie lautet meine Bestellnummer?': 'number', 'Wann kommt es an?': 'arrive', 'Wo ist meine Bestellung?': 'where', 'In welchem Shop habe ich bestellt?': 'shop', 'Habe ich etwas bestellt?': 'any', 'Was habe ich bestellt?': 'what', 'Kann ich es zurückgeben?': 'back'}
for t, what in HERE_.items(): assert asks(t, one, True) == what, (t, asks(t, one, True))
for t in ('What is my order number?', 'Did I order anything?', 'Where is my order?', 'What did I order?', 'Habe ich etwas bestellt?', 'Wie lautet meine Bestellnummer?', 'Did I order the Sony headphones?'): assert asks(t, one, False), t   # in another chat too
for t in ('How much was it?', 'When will it arrive?', 'How much did I pay in total?', 'Which shop was it?', 'Can I return it?', 'Was hat es gekostet?'): assert not asks(t, one, False), t   # in another chat nobody knows what “it” is
for t in ('Order it', 'Order it again', 'Leave it', 'What about the silver ones?', 'How much is the second one?', 'What does the one at Riverside Sound cost?', 'When will the silver one arrive?', 'Actually silver', 'In what order should I read them?', 'How do I order it?', 'I bought 3 pens for $2 and 2 books for $5. How much did I pay?', 'How much did a ticket for the Titanic cost?', 'Write a letter to the shop about my order',
          'Why is the second one worse?', 'What is an order number?', 'Find me the cheapest black Sony WH-1000XM5 headphones for under $300', 'What if I ordered two?', 'Bestell es', 'Was kostet das zweite?', 'Put these words in the right order'): assert not asks(t, one, True), (t, asks(t, one, True))
assert not asks('Did I order anything?', [], False) and asks('Did I order anything?', [], True) == 'any'
assert asks('Did I order the kettle?', one, True) == 'any' and not asks('Did I order the kettle?', one, False)   # here the orders that there are answer it
print('ok   which questions are about an order of the person, here and in another chat')

# ---- the answers
say = lambda t, rows=one, de=False: answer(asks(t, rows, True), t, rows, de)
for t, has in (('How much did I pay in total?', ('$284.60', 'Harbor Audio', 'HB-20455')), ('What is my order number?', ('HB-20455',)), ('When will it arrive?', ('Arrives Thursday, December 31', 'not looked since')), ('Which shop was it?', ('Harbor Audio',)), ('Did I order anything?', ('Black', '$284.60', 'HB-20455')), ('Can I return it?', ('Free returns within 30 days',)), ('Can I cancel my order?', ('You can cancel until it ships',)), ('Which card did I use?', ('do not keep',)),
               ('How much was the shipping?', ('$21.60', '$0.00')), ('When did I order it?', ('2026',))): assert all(x in say(t) for x in has), (t, say(t))
for t, has in (('Wie viel habe ich bezahlt?', ('$284.60', 'bezahlt')), ('Wie lautet meine Bestellnummer?', ('HB-20455', 'Bestellnummer')), ('Wann kommt es an?', ('Arrives Thursday, December 31', 'nicht mehr nachgesehen')), ('Habe ich etwas bestellt?', ('Harbor Audio', 'HB-20455'))): v = say(t, de=True); assert all(x in v for x in has) and not any(x in v for x in ('You ', 'The shop', ' your ')), (t, v)
bare = [row(promise='', by='', returns='', cancel='', tax='', delivery='', shop='')]
for t in ('When will it arrive?', 'Can I return it?', 'How much was the shipping?'): assert 'does not say' in say(t, bare) and 'harbor.example' in say(t, bare), (t, say(t, bare))   # what the record does not hold is said, and never made up
for state in O['OPEN']:
    odd = [row(state=state, number=None, reference=None)]
    for t in HERE_:
        v = say(t, odd); assert 'do not know whether' in v and not any(x in v for x in ('You paid', 'No order', 'Nothing was', 'Your order number')), (t, v)
    assert 'weiß nicht, ob' in say('Habe ich etwas bestellt?', odd, True)
v = say('How much did I pay in total?', [row(state='ordered')]); assert '$284.60' in v and 'did not say that it is paid' in v and 'You paid' not in v, v
v = say('Did I order anything?', [row(state='cancelled', number=None)]); assert 'You said that you did not pay' in v and 'cannot confirm' in v, v
v = say('Did I order anything?', [row(state='declined', way='', number=None)]); assert 'declined' in v and 'You paid' not in v, v
v = say('Did I order anything?', []); assert 'no order' in v.lower() and 'through DENBOX' in v, v
two = [row(), row(number='HB-20456', reference='HB-20456', total='277.30 USD', things=['Sony WH-1000XM5 Wireless Headphones, Silver'], at=AT + 60)]
v = say('How much did I pay in total?', two); assert '$284.60' in v and '$277.30' in v, v
v = say('How much was the silver one?', two); assert '$277.30' in v and '$284.60' not in v, v
v = say('How much did I pay in total?', [row(), row(state='unknown', number=None, at=AT + 60)]); assert 'You paid' in v and 'do not know whether' in v, v   # the one that is not settled is not left out
print('ok   the answers: from the record only, what it does not hold is said, and an open end stays open')

# ---- what the record holds of an order
with tempfile.TemporaryDirectory() as home:
    q = C['Quote'](order='c-1', merchant='Harbor Audio', host='harbor.example', recipient='Harbor Audio', lines=(('Sony WH-1000XM5 Wireless Headphones, Black', 1, 26300),), currency='USD', tax=2160, delivery=0, tip=0, total=28460, handover='Delivery', cancel='You can cancel until it ships', recurring='', until=9e9, method='Visa •••• 4242', destination='Home, your saved address', promise='Arrives Thursday, December 31', by='2026-12-31', returns='Free returns within 30 days')
    path = pathlib.Path(home) / 'orders.json'; o = C['Orders'](path)
    with o.alone(): o.begin('n', q, way='hand', at=AT)
    r = o.all()['n']; text = path.read_text(); assert 'Arrives Thursday, December 31' in answer('arrive', '', [dict(r, state='ordered', number='X-1')], False) and 'Harbor Audio' not in text and '4242' not in text and 'saved address' not in text, text
# in a chat that has an order, a short message is about it unless it names something else. What the rule cannot tell goes to the model as one question; nothing of it goes on with the offers unasked
import datetime
T = runpy.run_path(str(HERE / 'turn.py')); want = T['DEAL']['wanted']('Find me the cheapest black Sony WH-1000XM5 headphones, new, from an authorized seller, by Friday for under $300 including tax and shipping. Check my member discount. Prepare the best order.', datetime.datetime.now())
MINE = ['Did it work?', 'So, all good?', 'did that go thru', 'What did it cost in the end?', 'Did I get the member price?', 'Show me my orders',
    'Was I charged twice?', 'Is everything done?', "What's the damage?", 'Am I getting them by Friday?', 'Did they take my money?', 'I hope that worked.',
    'Any confirmation yet?', 'Why was it more than you said?', 'Cancel the order', 'Can I still change my mind?', 'Where do I see the receipt?', 'And the tax?',
    'Did we stay under my limit?', 'what happened with the payment', 'Who sold it to me?', 'I think I pressed the button twice', 'Hat es geklappt?', 'Was hat das am Ende gekostet?',
    'Ist das jetzt durch?', 'Habe ich den Mitgliedspreis bekommen?', 'Zeig mir meine Bestellungen', 'Wurde schon was abgebucht?', 'Kommt das noch vor Freitag?', 'Alles erledigt?',
    'Hoffentlich hat das funktioniert', 'Warum war es teurer als gesagt?', 'Kann ich das noch rückgängig machen?', 'Storniere die Bestellung', 'Wo finde ich die Rechnung?', 'Bin ich unter meinem Limit geblieben?',
    'Habe ich jetzt doppelt bezahlt?', 'Und wann ist es da?', 'Bei welchem Laden war das nochmal?', 'Gibt es eine Bestätigung?', 'Was ist mit der Zahlung passiert?', 'ist die bestellung raus',
    'Wie viel war davon Versand?', 'Kann ich sie zurückgeben, wenn sie nicht passen?']
ELSE = ['When was the order of Malta founded?', 'How much does a stamp to France cost?', "What's 15% of 240?", 'Did the vaccine trial in Norway work?',
    'In what order should I read the Narnia books?', 'Write a short thank-you note to my neighbour', 'Find me a cheap kettle under $40', 'What is the weather in Oslo today?', 'Wie lange kocht man Eier?', 'Wer hat den Zweiten Weltkrieg begonnen?',
    'Was kostet ein Flug nach Rom?', 'In welcher Reihenfolge schaut man Star Wars?', 'Hat Deutschland gestern gewonnen?', 'Such mir einen Wasserkocher unter 40 Euro', 'Übersetze "guten Morgen" ins Spanische', 'Wie funktioniert eine Wärmepumpe?']
def way(text, state='unknown', orders=('harbor.example|o1',), between=()):
    all_ = {n: dict(state=state, things=['Sony WH-1000XM5 Wireless Headphones, Black'], total='292.60 USD', host='harbor.example', number='HB-20455' if state == 'captured' else None, way='hand', at=time.time()) for n in orders}
    kept = dict(deal=dict(want=want, orders=list(orders), shops={n: 'Harbor Audio' for n in orders}, terms={n: dict(was=[28460, 'at most $284.60 at Harbor Audio'], limit='under $300.00', mine=True) for n in orders}, offers=[dict(name=n) for n in ('Harbor Audio', 'Riverside Sound')]))
    got = T['own'](text, all_, [*[None] * len(between), kept], ['Order it', *between][::-1][:2][::-1]); return 'record' if got is not None else 'asked' if 'order' in T['offered'](text, True, kept=kept) else 'other'
for state in ('captured', 'unknown'):
    got = {t: way(t, state) for t in MINE}; assert 'other' not in got.values() and sum(v == 'record' for v in got.values()) >= 42, {t: v for t, v in got.items() if v != 'record'}
    assert not [t for t in ELSE if way(t, state) == 'record'], [t for t in ELSE if way(t, state) == 'record']
for t in ('Order it again', 'Actually silver', 'What about the silver ones?', 'Take the second one', 'Why not the others?', 'Thanks!', 'Find me a kettle under $40', 'Leave it', 'What is the return policy at Riverside Sound?', 'Is the Bose QuietComfort better?', 'How are you?', 'Write a note that my order arrived'): assert way(t) == 'other', (t, way(t))
assert way('Did it work?', between=['Thanks!']) == 'record' and way('Did it work?', between=['How do I fix my printer?']) == 'other'
for t in ('Did it go through?', 'Did it work?', 'What did it cost in the end?', 'How much did I pay?', 'Hat es geklappt?', 'Was habe ich bezahlt?'): assert way(t, orders=()) == 'record', t   # nothing was ordered here, and that is the answer
for t in ('How much is it?', 'Is it any good?', 'When would it arrive?', 'Was kostet es?'): assert way(t, orders=()) != 'record', t
for t in ('How much did I pay?', 'Did my order go through?', 'Wie viel habe ich bezahlt?'): assert 'ordinary chat' in T['outside'](t) or 'normalen Chat' in T['outside'](t), t
for t, said_ in (('What is 7 times 8?', ()), ('Thanks!', ()), ('Why is the sky blue?', ()), ('How much did I pay?', ('I ordered a pizza for $14 and paid in cash.',))): assert T['outside'](t, said_) == '', t
model = lambda word: lambda messages, limit, form, images=(): json.dumps({k: word if word in v['enum'] else v['enum'][-1] for k, v in form['properties'].items()})
assert T['needs']('My bank shows two bookings', model('order'), 'x', kinds={k: T['KINDS'][k] for k in ('answer', 'web', 'order', 'earlier', 'further')}) == 'order' and T['needs']('How long do I boil an egg?', model('other'), 'x', kinds={k: T['KINDS'][k] for k in ('answer', 'order')}) != 'order'
for t in ('The order went through.', 'You did not get the member price.', 'Nothing was ordered.', 'The cost was $279.00 at Harbor Audio.', 'Es hat geklappt.', 'Ihre Bestellung ist bestätigt.'): assert O['CLAIMS'].search(t), t
for t in ('They are not waterproof.', 'The battery lasts 30 hours.', 'Riverside Sound asks $297.66.', 'Der Akku hält 30 Stunden.'): assert not O['CLAIMS'].search(t), t
assert [T['DEAL']['colours'](t) for t in ('Ich weiß nicht', 'lieber in Weiß', 'den weißen bitte')] == [[], ['white'], ['white']]
for t in ('Order it after all', 'Order it anyway', 'Bestell es doch', 'Kauf sie', 'Ok, dann bestell es', 'Bestell sie bitte'): assert T['BUY']['taking'](t, want), t
for t in ('Bereite die beste Bestellung vor', 'Prüfe meinen Mitgliedsrabatt'):
    w = T['DEAL']['wanted']('Finde mir die günstigsten schwarzen Sony WH-1000XM5 Kopfhörer, neu, unter 300 $. %s.' % t, datetime.datetime.now()); assert w and w['prepare' if 'Bereite' in t else 'member'], (t, w)
assert T['DEAL']['wanted']('Finde mir die günstigsten schwarzen Sony WH-1000XM5 Kopfhörer, neu, unter 300 $.', datetime.datetime.now())['prepare'] is False

# what a question is about: where it is and where it goes is not what it cost; a thing that was ordered in another chat, or nowhere
for t, k in {'What is the delivery status of my order?': 'where', 'What is the status of my order?': 'where', 'Wie ist der Lieferstatus?': 'where', 'What is the tracking number?': 'where', 'What is the delivery address?': 'card', 'What is the shipping address of my order?': 'card', 'Welche Lieferadresse hat die Bestellung?': 'card', 'Wohin wird es geliefert?': 'card', 'What was the shipping?': 'fees', 'How much was delivery?': 'fees', 'What did shipping cost?': 'fees', 'How much tax did I pay?': 'fees',
             'Was hat der Versand gekostet?': 'fees', 'What were the shipping costs?': 'fees', 'What is my order number?': 'number', 'Wie lautet meine Bestellnummer?': 'number', 'What is the delivery date?': 'arrive'}.items(): assert O['topic'](t) == k, (t, O['topic'](t))
A, B_ = ({**row(), 'at': AT}, {**row(things=['Copper Kettle 1.7 l'], host='kettles.example', shop='Kettle House', number='KT-9', reference='KT-9', total='39.00 USD'), 'at': AT - 9e5}); all_, deal = dict(a=A, b=B_), dict(want=want, orders=['a'], shops=dict(a='Harbor Audio'))
def told_(t): got = O['about'](t, all_, deal); return O['answer'](got[0], t, got[1], False, got[2])
got = told_('Did I order the kettle?'); assert 'KT-9' in got and 'HB-20455' not in got, got
got = told_('Did I order a toaster?'); assert 'No order in my record names “toaster”' in got and 'HB-20455' in got and 'KT-9' not in got, got
got = told_('Did I order anything?'); assert 'HB-20455' in got and 'names' not in got, got
assert T['BUY']['spoken']('Did I order the kettle?', all_, deal, datetime.datetime.now(), True, True)[1][0]['number'] == 'KT-9'
soon, past_ = ((datetime.date.today() + datetime.timedelta(d)).isoformat() for d in (1, -3)); got = O['answer']('arrive', 'When will it arrive?', [row(promise='Get it tomorrow', by=soon)]); assert 'Get it tomorrow' in got and 'That meant by' in got and 'over' not in got, got
got = O['answer']('arrive', 'Wann kommt es?', [row(promise='Get it tomorrow', by=past_)], True); assert 'dieser Tag ist vorbei' in got, got

# an ordinary answer of a model in such a chat: what became of the order is not its to say
kept = dict(deal=dict(orders=['a'], want=dict(thing='Sony WH-1000XM5'), shops=dict(a='Harbor Audio')))
for q, a, stays, goes in (('And now?', 'Yes, your order went through. The battery lasts 30 hours.', 'The battery lasts 30 hours.', 'went through. The'), ('Was nun?', 'Es hat geklappt. Sie haben 279 $ bezahlt.', 'Aufzeichnung', '279'), ('Hm', 'The total was $279.00 at Harbor Audio.\n- It weighs 250 g.', '- It weighs 250 g.', '$279.00')):
    got = T['unclaimed'](a, q, kept); assert stays in got and goes not in got and ('my record' in got or 'meine Aufzeichnung' in got), got
for q, a in (('What did bread cost in 1920?', 'The cost was about 12 cents. You could buy it anywhere.'), ('Write a note to my wife', 'The order went through.'), ('When was the order of Malta founded?', 'The order was founded in 1099 in Jerusalem.'), ('Did the first moon landing work?', 'Yes, it worked.')): assert T['unclaimed'](a, q, kept) == a, a
assert T['unclaimed']('Your order went through.', 'And now?', None) == T['unclaimed']('Your order went through.', 'And now?', dict(deal=dict(orders=[]))) == 'Your order went through.'

# the German of the way to an order: amounts and days as they are written there; what a shop says stays
G = O['german']
for en, de in (('Check this order', 'Prüfen Sie diese Bestellung'), ('$1,284.60', '1.284,60\u00a0$'), ('Pay $284.60 to Harbor Audio', '284,60\u00a0$ an Harbor Audio zahlen'), ('The total is higher than I told you before: $292.60 now, and at most $284.60 at Harbor Audio then.', 'Der Gesamtpreis ist höher, als ich vorher gesagt hatte: jetzt 292,60\u00a0$, vorher höchstens 284,60\u00a0$ bei Harbor Audio.'),
               ('Free returns within 30 days', 'Free returns within 30 days'), ('Arrives Thursday · by Thursday, December 31, 2026', 'Arrives Thursday · bis 31.12.2026'), ('No tab was shared. Free returns within 30 days.', 'Es wurde kein Tab geteilt. Free returns within 30 days.'), ('Paid: 292.60 USD, number HB-1. Its email should come soon.', 'Bezahlt: 292,60\u00a0$, Nummer HB-1. Seine E-Mail sollte bald kommen.')): assert G(en) == de, (en, G(en))
assert G('No') == 'Nein' and G('$5.00', False) == '$5.00'

print('PASS questions about an order of one’s own, answered from the record')
