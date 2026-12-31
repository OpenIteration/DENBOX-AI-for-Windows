"""Questions about the person's own order (orders.py): which ones they are, and what is answered from the record alone, in English and German. No model, no web, no window."""
import json, pathlib, runpy, sys, tempfile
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
print('PASS questions about an order of one’s own, answered from the record')
