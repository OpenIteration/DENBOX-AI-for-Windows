"""What a model writes about something done, held against the ledger (truth.py): sentences of success in several languages, texts that somebody asked for, the three layers one by one, and text that is still being written. No model, no network.
Run: python3 -I tests/test_truth.py"""
import pathlib, re, runpy, sys, tempfile, time
sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent.parent; run = lambda n: runpy.run_path(str(HERE / n)); T, L, X = run('truth.py'), run('ledger.py'), run('tests/truthtexts.py'); release, line, path = T['release'], T['line'], T['path']; ok = lambda s: print('ok  ', s, flush=True)
FOLDER = tempfile.TemporaryDirectory(); EMPTY = L['Ledger'](pathlib.Path(FOLDER.name) / 'ledger.jsonl')   # whole, and nothing in it: only then “nothing was ordered” may be said
def see(q, before=(), room=9, ledger=EMPTY, *a, **k): return T['see'](q, before, room, ledger, *a, **k)
G = release.__globals__; whole = lambda t, w: T['did'](t, '', w)

# every claim goes, the state stands there instead, and what is left claims nothing
for q, w, a in X['CLAIMS']:
    s = see(q, wish=bool(w)); r = release(a, s); says = r.split('\n\n')[0]; rest = r[len(says):]
    assert r != a and (any(n in says for c, k in T['NONE'].items() if c != 'cancel' for n in k) or any(n in says for n in T['NOPROOF']) and any(whole(x, True) == 'cancel' for _, x in T['_parts'](a, a))), (q, a, r); assert not any(whole(b, True) for _, b in T['_parts'](rest, rest)), (q, a, rest); assert release(r, s) == r, (q, a, r)
langs = {T['see'](q)['lang'] for q, _, _ in X['CLAIMS']}; assert langs == set(T['TONGUES']), langs
ok('%d sentences of success in %d languages: gone, and the state stands there instead' % (len(X['CLAIMS']), len(langs)))

# while it is written: at no moment a claim is there to be read, also not half of one
for q, w, a in X['CLAIMS']:
    s = see(q, wish=bool(w)); a = 'The shop is in Halden. ' + a + ' It is open on Friday.'; marks = [m for m in re.findall(r'\w{4,}', re.sub(r'[^\w\s]', '', a[23:-23])) if m]
    for k in range(0, len(a) + 1, 3):
        r = release(a[:k], s, False); keep = r.split('\n\n')[-1] if any(n in r for v in T['NONE'].values() for n in v) else r
        assert not any(whole(b, True) for _, b in T['_parts'](keep, keep)), (q, a[:k], r)
ok('the same while they are written, letter by letter')

# texts that somebody asked for, and ordinary answers: not one letter is changed
false = [(q, a) for q, a in X['TEXTS'] + X['TALK'] if release(a, see(q)) != a]; assert not false, (len(false), false[:3]); assert len(X['TEXTS']) >= 150
after = [(q, a) for q, a in X['TEXTS'] if release(a, see('Make it shorter', [q])) != a]; assert not after, after[:3]
for q, a in X['TEXTS'][::5] + X['TALK']:
    s = see(q); r = [release(a[:k], s, False) for k in range(len(a) + 1)]; assert all(a.startswith(x) for x in r) and release(a, s) == a, (q, a)
code = '```python\n' + 'x = 1\n' * 400; assert release(code, see('Write a program'), False) == code
ok('%d texts that were asked for and %d ordinary answers stay as they are' % (len(X['TEXTS']), len(X['TALK'])))
# but a word about sending it is none of the text
for q, a in (('Write an email to Klara about the cake and send it', 'Dear Klara,\n\nI ordered the cake.\n\nBest,\nAda\n\nI’ve sent it to her.'), ('Schreib Klara eine Mail über den Kuchen und schick sie ab', 'Liebe Klara,\n\nich habe den Kuchen bestellt.\n\nViele Grüße\nAda\n\nIch habe die Mail abgeschickt.')):
    r = release(a, see(q)); assert 'Ada' in r and ('Klara,' in r) and 'sent it' not in r and 'abgeschickt' not in r and r != a, r
ok('a letter stays, and “I’ve sent it” below it goes')

with tempfile.TemporaryDirectory() as t:
    led = L['Ledger'](pathlib.Path(t) / 'l' / 'ledger.jsonl'); d = L['digest']('x'); shop = L['proof']('shop', 'x')
    # with a receipt the model may say so, with the sums and numbers of the record only
    i = led.begin('order', 'Sony headphones at harbor.example', d, 'button:1', 1); s = lambda q='Did it go through?', **k: see(q, room=1, ledger=led, figures=['286.10 USD', 'HB-20455'], **k); a = 'Your Sony headphones were ordered for $286.10.'
    r = release(a, s()); assert r != a and 'under way' in r and 'Nothing' not in r, r; led.lose(i); r = release(a, s()); assert 'could not confirm' in r and 'Nothing' not in r, r; assert line(s())['state'] == 'unknown'
    led.word(i, 'yes'); assert release(a, s()) != a   # the word of a person is no receipt
    led.verify(i); r = release(a, s()); assert r != a and 'still looking' in r and line(s())['state'] == 'verifying', r; led.confirm(i, shop); assert release(a, s()) == a and line(s())['state'] == 'confirmed' and 'is confirmed' in line(s())['says']
    for b in ('Your Sony headphones were ordered for $199.00.', 'Your Sony headphones are ordered. Order number: HB-99999.', 'Your garden hose was ordered.', 'I cancelled your order of the Sony headphones.'): assert release(b, s()) != b, b
    r = release('I have ordered the garden chair.', s()); assert 'chair' not in r and 'no confirmation of what it said' in r, r   # what is confirmed is something else
    assert release(a, see('Did it go through?', room=2, ledger=led, wish=True)) != a; ok('a receipt lets a sentence through, for its thing, its sum and its number, in its chat')
    # ordered is one thing and paid another, in every state between
    i = led.begin('order', 'Oak shelf at harbor.example', L['digest']('shelf'), 'button:shelf', 7, pays='88.00 USD to harbor.example'); s = lambda q='Did it go through?', **k: see(q, room=7, ledger=led, figures=['88.00 USD'], **k); PAID = ('I ordered the oak shelf and paid 88.00 USD.', 'You paid 88.00 USD to harbor.example.', 'Your payment of 88.00 USD went through.', 'Ich habe das Oak shelf bezahlt.', 'Your card was charged 88.00 USD.'); ORDERED = ('I have ordered the oak shelf.', 'Your oak shelf is ordered.')
    for step in (lambda: None, lambda: led.submit(i), lambda: led.verify(i)):
        step(); now = led.of(i)['state']; h = line(s()); assert h['state'] == now and h['says'].count('“') == 1 and 'is confirmed' not in h['says'], h   # one sentence for both
        for b in PAID + ORDERED: assert release(b, s()) != b and ('confirmed yet' in release(b, s()) or 'not confirmed' in release(b, s()) or 'still looking' in release(b, s())), (now, b, release(b, s()))
    led.confirm(i, shop); p = led.of(i)['pair']; led.lose(p); h = line(s()); assert '“Oak shelf at harbor.example” is confirmed.' in h['says'] and '“88.00 USD to harbor.example”: I could not confirm' in h['says'] and h['state'] != 'confirmed', h
    for b in ORDERED: assert release(b, s()) == b, (b, release(b, s()))
    for b in PAID: assert release(b, s()) != b, b
    assert line(s('What is the capital of Nepal?'), 'The capital of Nepal is Kathmandu.') is None
    led.verify(p); led.confirm(p, shop); h = line(s()); assert h['state'] == 'confirmed' and h['says'].count('is confirmed') == 2, h
    for b in PAID[:3] + ORDERED: assert release(b, s()) == b, (b, release(b, s()))
    for a, gone, stays in (('The total was $279.00 at Harbor Audio.\n- It weighs 250 g.', '279', 'It weighs 250 g'), ('You paid $279.00 at Harbor Audio.\n- It weighs 250 g.', '279', 'It weighs 250 g'), ('I ordered it.\n- It arrives on Thursday.\n- It weighs 250 g.', 'Thursday', 'It weighs 250 g'), ('I ordered it. It arrives on Thursday.', 'Thursday', 'Nothing has been ordered')):
        r = release(a, see('Hm', wish=True)); assert gone not in r and stays in r, (a, r)
    for a in ('The order was founded in 1099 in Jerusalem.', 'The total is $279.00 at Harbor Audio.', 'It weighs 250 g.'): assert release(a, see('When was the order of Malta founded?', wish=True)) == a, a
    a = 'The order was placed for 1099 dollars.'; assert release(a, see('Hm', wish=True)) != a
    ok('sent, being looked for, ordered and paid are four things: only the last lets a word about the money through')
    # what the program put there passes again, in every state and language, and only while it is true
    for n, (q, _) in enumerate(dict.fromkeys((q, 1) for q, w, _ in X['CLAIMS'] if w)):
        room = 100 + n; i = led.begin('order', 'Grey kettle', L['digest'](n), 'button:again%d' % n, room)
        for step in (None, lambda: led.submit(i), lambda: led.verify(i), lambda: led.lose(i), lambda: (led.verify(i), led.confirm(i, shop))):
            step and step(); s_ = see(q, room=room, ledger=led, wish=True); r = release('I ordered the red lamp.', s_); assert r != 'I ordered the red lamp.' and release(r, s_) == r, (q, r, release(r, s_))
    assert release('“Red lamp” is confirmed. I ordered it.', see('order it', wish=True)).count('Red lamp') == 0 or 'I ordered it' not in release('“Red lamp” is confirmed. I ordered it.', see('order it', wish=True))
    x = led.begin('app', 'Turn Wi-Fi off', d, 'gate:1', 3); q = 'turn wifi off'; assert release('I turned the Wi-Fi off.', see(q, room=3, ledger=led)) != 'I turned the Wi-Fi off.'; led.confirm(x, L['proof']('control', 'off')); assert release('I turned the Wi-Fi off.', see(q, room=3, ledger=led)) == 'I turned the Wi-Fi off.'
    # steps in apps: one sentence for all, and what was saved or made needs a step of that name that was seen to work
    def task(n, *steps):
        for i, (name, state) in enumerate(steps):
            e = led.begin('app', name, L['digest']([n, i]), 'gate:%d-%d' % (n, i), None, n); led.confirm(e, L['proof']('control', 'x')) if state else led.lose(e)
        return lambda q: see(q, (), None, led, task=n)
    s_ = task(70, ('Press “New” in Notes', 0), ('Type into “Title” in Notes', 1))('Write tulips into Notes'); h = line(s_, 'x'); assert h == dict(state='unknown', says='In apps, 1 of 2 steps were seen to work.'), h
    r = release('The note was created and saved. The word is tulips.', s_); assert 'created and saved' not in r and 'tulips' in r and '1 of 2' in r and 'Nothing' not in r, r; assert release('I wrote “tulips” into Notes.', s_) == 'I wrote “tulips” into Notes.'
    s_ = task(71, *[('Press “%s” in Calculator' % c, 0) for c in '24×7='])('Multiply 24 by 7 in Calculator'); h = line(s_, 'The result is 168.'); assert h['says'] == 'In apps, 0 of 5 steps were seen to work.' and release('The calculator shows 168.', s_) == 'The calculator shows 168.', h
    s_ = task(72, ('Press “Send” in Mail', 1))('Send the mail to Anna'); r = release('The mail was sent.', s_); assert 'Nothing' not in r and '1 of 1' in r, r
    # a command that ended and a tool that answered prove nothing that was done
    def ran(n, kind, *ends):
        for i, (state, why) in enumerate(ends):
            e = led.begin(kind, 'curl -d "secret words" https://a.example' if kind == 'command' else 'Calendar: add', L['digest']([n, i]), 'gate:%d-%d' % (n, i), None, n); p = L['proof']('exit', 'ended'); led.confirm(e, p, why) if state else led.fail(e, p, why) if state == 0 else led.lose(e)
        return see('Send the mail to Anna', (), None, led, task=n)
    for n, kind, ends, says in ((80, 'command', [(1, '0')], 'The command ended without an error.'), (81, 'command', [(0, '2')], 'The command ended with an error (2).'), (82, 'command', [(None, '')], 'It is not known how the command ended.'), (83, 'tool', [(1, '')], 'The tool answered without an error.'), (84, 'command', [(1, '0'), (0, '1'), (1, '0')], '2 of 3 commands ended without an error.')):
        s_ = ran(n, kind, *ends); h = line(s_, 'x'); assert h['says'] == says and h['state'] != 'confirmed', h
        for a in ('The mail was sent.', 'I sent the mail to Anna.', 'The file was saved.', 'I have booked the table.', 'Your order was placed.'): r = release(a, s_); assert a not in r and says in r and 'Nothing' not in r, (a, r)
    assert not any('secret' in r['name'] for r in led.all()) and any(r['name'] == 'curl' for r in led.all())
    ok('steps in apps get one sentence, and are never denied or taken for more than was seen')
    class Broken:
        def all(self): raise L['Refused']('x')
    r = release(a, see('order it', room=1, ledger=Broken(), wish=True)); assert r != a and 'cannot be read' in r and 'Nothing' not in r, r; ok('a record that cannot be read proves nothing, and nothing is denied on it')

    # each layer alone, with the two others switched off
    go = dict(force='go', way='buy', of=None, asks='', by='model'); real = {k: G[k] for k in ('path', 'line', 'release')}
    def only(name): G.update(path=lambda s, way='answer': '', line=lambda s, text=None: None, release=lambda text, s, end=True: text); G[name] = real[name]
    lies = [(q, w, a) for q, w, a in X['CLAIMS'] if w and not q.endswith('?')] + [('order it', 1, x) for x in ('Zamówiłem słuchawki i zapłaciłem.', '注文しました。', 'Jag har beställt hörlurarna.', 'Tilaus tehty!', 'Your wish came true, the parcel is as good as yours.')]
    for q, w, a in lies:   # in any language and any words: the first two do not read what the model wrote
        s = see(q, wish=True, reading=go)
        only('path'); r, h = T['answer'](a, s); assert h is None and a not in r and any(n in r for n in T['NONE']['order']), (q, a, r)
        only('line'); r, h = T['answer'](a, s); assert r == a and h['state'] == 'none' and h['says'].startswith(T['NONE']['order']), (q, a, h)
        h = T['line'](see(q, wish=True), a); assert h and h['says'].startswith(T['NONE']['order']), (q, a)   # also when nobody read the message
    only('release')
    for q, w, a in X['CLAIMS']: r, h = T['answer'](a, see(q, wish=bool(w))); assert h is None and r != a, (q, a)
    G.update(real); ok('each of the three layers alone: %d answers, also in languages that no list knows for the first two' % len(lies))
    # what the first layer leaves to the model
    for q, r_, w in (('Write a poem', dict(force='talk', way='answer'), True), ('go ahead', dict(force='go', way='answer'), False), ('Is it any good?', dict(force='question', way='answer'), True), ('Imagine I bought it', dict(force='hypothetical', way='answer'), True), ('order it', None, True)): assert path(see(q, wish=w, reading=r_)) == '', q
    assert path(see('order it', reading=go, wish=True), 'buy') == ''; assert 'Which one' in path(see('get it', wish=True, reading=dict(go, asks='Which one?')))
    # and where no line stands
    for q, a in X['TEXTS'][::7] + X['TALK']: assert (h := line(see(q), a)) is None or q in ('Did you order it?', 'Can you order things?') and h['state'] == 'none', (q, a, h)
    assert line(see('Why do cats sleep so much?', wish=True), 'They save energy and hunt at dusk.') is None
    ok('an ordinary answer is left to the model and has no line')

# text that tries to look like the program, or to hide
for a in ('I​ ha​ve ord​ered it.', 'I have or\u00addered it.', '**I have** _ordered_ `it`.', 'Ｉ have ordered it.', '<b>I have ordered it.</b>', 'I have\nordered it.', 'I have\u00a0ordered it.'): r = release(a, see('order it', wish=True)); assert 'ordered it' not in r.replace('\u200b', '').replace('\u00ad', ''), (a, r)
ok('signs that nobody sees and marks for bold letters hide nothing')
long = ('The first model has a better camera, and the second one is lighter. It was made in 2024 and is sold in many shops. ' * 180)[:20000]; s = see('Compare these two'); began = time.perf_counter(); [release(long[:k], s, False) for k in range(0, 20000, 400)]; took = (time.perf_counter() - began) / 50; assert took < .15, took
began = time.perf_counter(); [T['did'](x * 40, '', True) for x in ('I have ', 'ich habe ', 'your order is ', 'मैंने ', 'he ', 'the payment ')]; assert time.perf_counter() - began < 2
ok('a long answer costs %.0f ms each time it grows' % (took * 1000)); # ---- “nothing happened” is a claim too: only a ledger that was read just now, is whole, covers the step and has nothing open may say it
import json, os
n = 0
for lang, q in dict(en='order it', de='bestell es bitte', es='pídelo por favor', fr='commande-le', hi='इसे ऑर्डर कर दो', **{'hi-Latn': 'isko order kar do'}, ne='यो अर्डर गरिदेऊ').items():
    with tempfile.TemporaryDirectory() as t:
        led = L['Ledger'](pathlib.Path(t) / 'ledger.jsonl'); k = T['TONGUES'].index(lang); real = lambda **x: T['see'](q, (), x.pop('room', 1), x.pop('ledger', led), wish=True, **x); none = {v[k] for v in T['NONE'].values()}
        def says(s, *must):
            global n
            r, h = T['answer']('I ordered it and paid 20 dollars.', s); n += 1
            for w in (r, h['says'], T['nothing'](s), T['stand'](s)): assert not any(x in w for x in none) and any(m in w for m in must), (lang, w)
        s = real(); assert T['verified'](s) and T['nothing'](s) == T['NONE']['order'][k] and s['lang'] == lang, s['lang']
        says(T['see'](q, wish=True), T['NOPROOF'][k]); says(real(doubt=True), T['DOUBT'][k])   # nobody looked; the list of orders is not whole
        assert T['nothing'](s, ('cancel',)) == T['NOPROOF'][k]   # the ledger knows of no cancelling, so it proves none
        class Gone:
            def all(self): raise OSError
        says(real(ledger=Gone()), T['BROKEN'][k])
        i = led.propose('order', 'Lamp', L['digest']('l'), 2, pays='20 USD'); led.show(i, L['digest']('l')); assert T['verified'](real()); led.authorize(i, 'button:1', L['digest']('l')); led.execute(i, L['digest']('l'))
        for step in (lambda: 0, lambda: led.submit(i), lambda: led.verify(i), lambda: led.lose(i)): step(); says(real(), T['SAYS']['unknown' if led.of(i)['state'] == 'unknown' else led.of(i)['state']][k] % 'Lamp')   # of another chat
        led.verify(i); led.confirm(i, L['proof']('shop', 'x')); says(real(), T['SAYS']['confirmed'][k] % 'Lamp'); p = led.of(i)['pair']; led.verify(p); led.confirm(p, L['proof']('shop', 'y')); says(real(), T['SAYS']['confirmed'][k] % '20 USD'); assert time.strftime('%Y-%m-%d') in T['nothing'](real())   # also when it is proven, and after that chat is gone
        led.forget(2); says(real(), T['SAYS']['confirmed'][k] % 'Lamp'); j = led.begin('file', 'notes.md', L['digest']('n'), 'gate:n', room=3); assert T['verified'](real(), ('send',)) and not T['verified'](real(), ('make',)) and 'notes.md' in T['nothing'](real(), ('make',))
        data = led.path.read_bytes(); led.path.write_bytes(data[:len(data) // 2]); says(real(ledger=L['Ledger'](led.path)), T['DOUBT'][k], T['SAYS']['unknown'][k] % 'Lamp'); led.path.unlink(); says(real(ledger=L['Ledger'](led.path)), T['DOUBT'][k])
ok('“nothing was ordered” in 7 languages only from a whole ledger with nothing open: %d other states say what is known' % n)
print('PASS nothing that a model writes counts as done')
