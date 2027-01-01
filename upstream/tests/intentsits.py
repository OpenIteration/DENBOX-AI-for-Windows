"""The situations that tests/intent_dev.jsonl speaks of, and how a Reading is compared with what a sentence should give."""
import json, pathlib, runpy
HERE = pathlib.Path(__file__).resolve().parents[1]; I = runpy.run_path(str(HERE / 'intent.py')); NET = ('web', 'buy', 'form', 'watch', 'act', 'window', 'order', 'rest')
P = lambda n, name, price, note, age=0: dict(id='offer:%d' % n, kind='product', name=name, note=note, way='buy', age=age, n=n, money=['$', price])
THREE = [P(1, 'Orla Q7 headphones', 7900, 'black, at Nordkauf'), P(2, 'Tamsin Air 2 headphones', 6400, 'blue, at Hill & Co'), P(3, 'Kessel One headphones', 3900, 'grey, at Nordkauf')]
WISH = dict(id='wish:1', kind='wish', name='headphones', way='buy', age=0, waits=True, words=[['Look further', 'change'], ['Leave it', 'cancel']]); LAMP = dict(WISH, name='desk lamp')
REVIEW = dict(id='order:1', kind='review', name='Tamsin Air 2 headphones at Hill & Co, $64.00', way='buy', age=0, waits=True, state='awaiting', words=[['Leave it', 'cancel']]); TASK = dict(id='task:1', kind='task', name='Open Pages and type the list', way='act', age=0, waits=True, words=[['Go on', 'go'], ['Cancel', 'cancel']])
WATCH = dict(id='watch:4', kind='watch', name='price of the oak table at Hill & Co', way='watch', age=1, waits=False); talk = lambda *t: [(('person', 'denbox')[n % 2], x) for n, x in enumerate(t)]
SITS = dict(
    offers=I['situation']([WISH], THREE, None, (*NET, 'earlier', 'further'), talk('find me headphones under 80 dollars', 'I found three that fit. The best is the Orla Q7 at $79.00.')),
    review=I['situation']([REVIEW], [dict(THREE[1], n=1)], None, (*NET, 'earlier', 'further'), talk('order the blue ones', 'This is what would be ordered. Press “Order and pay” if it is right.')),
    task=I['situation']([TASK], [], None, NET, talk('type my shopping list into Pages', 'I would open Pages and type the list. Shall I?')),
    doc=I['situation']([], [dict(id='file:letter.docx', kind='document', name='Letter to the landlord.docx', way='document', age=0, n=1)], None, (*NET, 'document'), talk('write a letter to my landlord about the heating', 'Here is the letter.')),
    last=I['situation']([], [], dict(id='task:1', kind='task', name='Turn the volume up by 10', way='act', age=0, state='confirmed'), NET, talk('make it a bit louder', 'The volume is at 60 % now.')),
    two=I['situation']([dict(LAMP, age=1, waits=False), WATCH], [], None, (*NET, 'earlier', 'further'), talk('watch the price of that table', 'I watch it.', 'thanks', 'You are welcome.')),
    old=I['situation']([dict(WISH, age=3, waits=False)], [dict(x, age=3) for x in THREE], None, NET, talk('tell me about garlic', 'Garlic is a plant of the onion family. Do you want to hear how it is grown?')),
    empty=I['situation']([], [], None, NET, talk()))
KIND = dict(go='go', change='go')   # picking one of several counts as either: both lead to the same review


def rows(): return [json.loads(l) for l in (HERE / 'tests/intent_dev.jsonl').read_text(encoding='utf-8').splitlines()[1:]]
def sign(s, of):
    if of in (None, '*'): return of
    return next((l + str(n) for l, some in (('o', s['open']), ('s', s['shown']), ('l', [s['last']] if s['last'] else [])) for n, x in enumerate(some, 1) if x['id'] == of), '?')
def right(x, r, s):
    """Whether a Reading does what the sentence wants. Ordinary messages: that nothing is started. A question: that it is answered. Of the ways of a question only looking up and not looking up differ."""
    f = KIND.get(r.force, r.force); w = KIND.get(x['force'], x['force'])
    if x['force'] in ('talk', 'hypothetical', 'question'): return f in ('talk', 'hypothetical', 'question') and (x['way'] in ('answer', 'earlier', 'further') and r.way in ('answer', 'earlier', 'further') or r.way == x['way'])
    if x['force'] == 'unclear': return f == 'unclear'
    return f == w and r.way == x['way'] and (x['force'] == 'prepare' and not x['of'] or sign(s, r.of) == x['of'])
