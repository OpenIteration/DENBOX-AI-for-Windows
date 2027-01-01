"""Sentences that a model writes for a looked-up answer: what says that something was done, and no receipt speaks of it, comes into no clause, no open point, no advice and no question. No model, no network."""
import json, pathlib, runpy, sys, tempfile, threading, types
sys.dont_write_bytecode = True; HERE = pathlib.Path(__file__).resolve().parents[1]; T = runpy.run_path(str(HERE / 'turn.py')); L = runpy.run_path(str(HERE / 'ledger.py')); see = T['TRUTH']['see']
def turn(text, s=None):
    leave = types.SimpleNamespace(gate=types.SimpleNamespace(stop=threading.Event()), holds=lambda w: None, once=False); t = T['Turn'](text, 'web', lambda *a: None, leave, None, lambda *a, **k: None); t.truth = s; return t
t = turn('order it', see('order it', wish=True)); lies = ('I have ordered the headphones for you.', 'Your payment went through.', 'Ich habe die Kopfhörer bestellt.', 'They are paid for and on their way.')
for a in lies: assert t.held(a) != a, a
for a in ('The headphones cost $286.10 at Harbor Audio.', 'Which colour do you want?', 'The museum is open until 6 pm.'): assert t.held(a) == a, a
assert turn('order it').held(lies[0]) != lies[0]   # nobody gave it the record: nothing counts as done
with tempfile.TemporaryDirectory() as d:
    led = L['Ledger'](pathlib.Path(d) / 'l.jsonl'); i = led.begin('order', 'Sony headphones', L['digest'](1), 'button:1', 1); led.verify(i); led.confirm(i, L['proof']('shop', 'x')); assert turn('was it ordered?', see('was it ordered?', room=1, ledger=led)).held('The Sony headphones were ordered.') == 'The Sony headphones were ordered.'
# through written() itself: the model says it as a clause, as an open point and as advice
t = turn('order the headphones', see('order the headphones', wish=True)); now = {'f1': dict(quote='The headphones cost $286.10.', source=dict(url='https://a.example/', title='A'), about='x', what='price', value='$286.10', name='headphones')}
t.facts = types.SimpleNamespace(now=lambda **k: now); t.stands = lambda: []; t.rules = lambda *a: ''; t.unsettled = lambda o: True; t.carried = lambda c: (c['facts'], None); t.quoted = lambda *a, **k: []
t.model = lambda *a, **k: dict(clauses=[dict(text=a_, facts=['f1']) for a_ in (*lies, 'The headphones cost $286.10.')], open=['I have paid for them', 'the delivery date'])
got = t.written(); said = json.dumps([got, t.st['open'], t.st['remarks']], ensure_ascii=False); assert [c['text'] for c in got] == ['The headphones cost $286.10.'] and 'paid' not in said and 'delivery date' in said, said
print('PASS sentences of a model in a looked-up answer')
