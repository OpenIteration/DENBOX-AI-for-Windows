"""What became of a step (ledger.py): only the steps of the table, a crash at every point, the same thing twice, a damaged file, two programs, a restart, a full disk. No model, no window, no network.
Run: python3 -I tests/test_ledger.py"""
import contextlib, itertools, json, os, pathlib, random, runpy, signal, subprocess, sys, tempfile, time
sys.dont_write_bytecode = True
HERE = pathlib.Path(__file__).resolve().parent.parent; L = runpy.run_path(str(HERE / 'ledger.py')); New, dig, proof = L['Ledger'], L['digest'], L['proof']; ok = lambda s: print('ok  ', s, flush=True)
A, B = dig('headphones 249.00'), dig('headphones 259.00'); shop = lambda: proof('shop', 'Order 4711 confirmed')


def no(f, *a, of=L['Refused'], **k):
    try: f(*a, **k)
    except of as e: return str(e)
    raise AssertionError('allowed: %s %s' % (getattr(f, '__name__', f), a))


def to(led, state, kind='order', d=A, n=itertools.count(), room=1):
    """An action that was brought into this state by the ways that there are."""
    i = led.propose(kind, 'Headphones at Fjord Audio', d, room)
    if state == 'proposed': return i
    if state == 'cancelled': led.cancel(i); return i
    led.show(i, d)
    if state == 'awaiting': return i
    led.authorize(i, 'button:%d' % next(n), d)
    if state == 'authorized': return i
    led.execute(i, d); p = proof('file', 'sum') if kind == 'file' else proof('control', 'on') if kind == 'app' else proof('exit', 'ended') if kind in ('command', 'tool') else proof('provider', 'answer 7') if kind == 'question' else shop()
    if state == 'submitted': led.submit(i)
    if state == 'verifying' or state in ('confirmed', 'failed') and p['kind'] in L['LOOKED']: led.verify(i)
    if state == 'confirmed': led.confirm(i, p)
    if state == 'failed': led.fail(i, p)
    if state == 'unknown': led.lose(i)
    return i


with tempfile.TemporaryDirectory(prefix='ledger-') as t:
    T = pathlib.Path(t); new = lambda c=itertools.count(): T / ('l%d' % next(c)) / 'ledger.jsonl'

    # every step from every state: those of the table are taken, all others are refused and change nothing
    ways = dict(proposed=lambda l, i: l.change(i, B), awaiting=lambda l, i: l.show(i, l.of(i)['digest']), authorized=lambda l, i: l.authorize(i, 'button:x', l.of(i)['digest']), executing=lambda l, i: l.execute(i, l.of(i)['digest']),
                submitted=lambda l, i: l.submit(i), verifying=lambda l, i: l.verify(i) if l.of(i)['state'] != 'verifying' else l._step(i, 'verifying'), confirmed=lambda l, i: l.confirm(i, proof('provider', 'answer 7')), failed=lambda l, i: l.fail(i, proof('provider', 'answer 7')), cancelled=lambda l, i: l.undo(i, shop()) if l.of(i)['state'] == 'confirmed' else l.cancel(i), unknown=lambda l, i: l.lose(i)); taken = refused = 0
    for a in L['STATES']:
        for b in L['STATES']:
            led = New(new()); i = to(led, a); size = led.path.stat().st_size; assert led.of(i)['state'] == a
            if b in L['STEPS'][a]: ways[b](led, i); assert led.of(i)['state'] == b == New(led.path).of(i)['state'], (a, b); taken += 1
            else: assert no(ways[b], led, i) and led.of(i)['state'] == a and led.path.stat().st_size == size, (a, b); refused += 1
    assert taken == 26 and refused == 74, (taken, refused)
    assert not any('confirmed' in v for k, v in L['STEPS'].items() if k not in (*L['LIVE'], 'unknown', 'failed')) and L['STEPS']['cancelled'] == ()
    led = New(new()); i, j = to(led, 'confirmed'), to(led, 'failed', d=B); no(led.cancel, i); no(led.undo, i, proof('control', 'x')); no(led.undo, i, None); no(led.undo, j, shop()); f = to(led, 'failed', 'file'); no(led.confirm, f, proof('file', 'x'))   # after an end only the provider or the shop has another word
    ok('all 100 pairs of states: %d steps of the table, %d refused without a trace' % (taken, refused))

    # what a yes and a proof are
    led = New(new()); i = to(led, 'awaiting')
    for r in ('', 'model:1', 'yes', None, 'before:1', 'gate:1-1'): no(led.authorize, i, r, A)   # a permission of the gate is none for an order
    no(led.authorize, i, 'button:1', B); led.change(i, B); no(led.authorize, i, 'button:1', B); led.show(i, B); led.authorize(i, 'button:1', B); led.change(i, A); no(led.execute, i, A); led.show(i, A); no(led.authorize, i, 'button:1', A); led.authorize(i, 'button:2', A); no(led.execute, i, B); led.execute(i, A)
    for p in (None, 'it worked', {}, dict(kind='model', digest=A, at=1), dict(kind='person', digest=A, at=1), dict(kind='shop'), dict(kind='shop', digest='yes', at=1), dict(kind='record', digest=A, at=1), proof('file', 'x'), proof('page', 'x'), proof('control', 'x'), proof('unsent', 'x')): no(led.confirm, i, p)
    for bad in ('model', 'person', 'record', ''): no(proof, bad, 'x')
    no(proof, 'shop', ''); assert led.of(i)['state'] == 'executing' and led.word(i, 'yes')['state'] == 'executing' and led.lose(i)['word'] == 'yes' and led.word(i, 'yes')['state'] == 'unknown' and not led.done(1); no(led.word, i, 'maybe'); no(led.cancel, i)
    no(led.confirm, i, shop()); led.verify(i); assert led.verify(i)['state'] == 'verifying'; led.confirm(i, shop()); assert led.of(i)['proof']['kind'] == 'shop' and led.done(1, 'order'); no(led.fail, i, shop()); no(led.word, i, 'no')
    f = led.begin('file', 'plan.txt', A, 'gate:7-1', 1, 7, under='button:9'); no(led.begin, 'file', 'plan.txt', A, 'gate:7-1'); g = led.begin('file', 'plan.txt', A, 'gate:7-2', 1, 7, under='button:9'); assert [r['id'] for r in led.task(7)] == [f, g] and led.of(g)['under'] == 'button:9'
    for r in ('gate:1', 'model:1', ''): no(led.begin, 'payment', 'x', A, r)
    no(led.begin, 'wish', 'x', A, 'button:5'); no(led.begin, 'order', 'x', 'what was shown', 'button:5'); no(led.confirm, 'nobody', shop())
    ok('a yes is a button or the gate, once and for exactly what was shown; a proof is of a listed kind, and nobody’s word is one')

    # the same thing twice
    led = New(new())
    for kind in L['KINDS']:
        a = led.begin(kind, 'x', A, 'button:%s1' % kind); once = kind in L['ONCE']
        if once: assert no(led.begin, kind, 'x', A, 'button:%s2' % kind, of=L['Twice'])
        led.lose(a); b = led.propose(kind, 'x', A); led.show(b, A); led.authorize(b, 'button:%s3' % kind, A)
        if once: no(led.execute, b, A, of=L['Twice']); led.word(a, 'yes'); no(led.execute, b, A, of=L['Twice']); led.word(a, 'no')
        led.execute(b, A); led.begin(kind, 'y', B, 'button:%s4' % kind)
    ok('the same order, payment, message, booking or form is not sent while the first is open, and another one is')

    # a chat
    led = New(new()); assert led.open(1) == led.done(1) == led.all() == [] and led.last(1) is None and led.of('x') is None
    a = to(led, 'confirmed'); time.sleep(.002); b = to(led, 'proposed', 'form', B); time.sleep(.002); c = to(led, 'unknown', 'message', B); to(led, 'executing', 'file', room=2); d = to(led, 'cancelled')
    assert [r['id'] for r in led.open(1)] == [c, b] and led.last(1)['id'] == c and led.last(2)['kind'] == 'file' and [r['id'] for r in led.done(1)] == [a]
    led.propose('payment', 'Card 4111 1111 1111 1111 at Fjord Audio', A); assert '4111' not in led.path.read_text()
    led.forget(1); two = New(led.path); left = [l for l in led.path.read_bytes().splitlines() if b'Headphones' in l and b'"room": 2' not in l]; assert len(left) == 1 and a.encode() in left[0]   # of an order that went out the thing and the shop stay known, and nothing else of that chat
    assert not led.open(1) and two.of(a)['state'] == 'confirmed' and two.of(c)['state'] == 'unknown' and two.of(a)['name'] and two.of(a)['room'] is None and two.of(c)['name'] == two.of(b)['name'] == '' and two.last(2)['name']; no(two.begin, 'message', 'x', B, 'button:z', of=L['Twice'])
    led.keep([2]); assert New(led.path).last(2)['name']; led.keep([]); assert not New(led.path).last(2)
    with open(led.path, 'ab') as f: f.write(b'x\n')
    g = led.begin('file', 'plan.txt', B, 'gate:77', 3); led.forget(3); x = New(led.path); assert 'plan.txt' not in led.path.read_text() and x.damaged() == led.damaged() == 1 and x.of(g)['state'] == 'executing' and x.of(a)['state'] == 'confirmed'   # damage stays to be seen
    if os.name == 'posix': assert led.path.stat().st_mode & 0o77 == 0 and led.path.parent.stat().st_mode & 0o77 == 0
    ok('open, last and done of a chat; after it is deleted the names are gone and the states stay; no card number, and only the owner can read the file')

    # an order and its payment: one yes, one way out, and two ends
    led = New(new()); pay = lambda: led.of(led.of(i)['pair']); i = led.propose('order', 'Headphones at Fjord Audio', A, 1, 5, pays='284.60 USD to Fjord Audio'); assert (pay()['kind'], pay()['pair'], pay()['task'], pay()['room']) == ('payment', i, 5, 1) and pay()['digest'] != A
    led.show(i, A); d = pay()['digest']; led.change(i, B, pays='270.00 USD to Fjord Audio'); assert pay()['state'] == 'proposed' and pay()['digest'] != d and pay()['name'].startswith('270'); led.show(i, B); p = pay()['id']
    for f in (lambda: led.authorize(p, 'button:own', pay()['digest']), lambda: led.cancel(p), lambda: led.propose('form', 'x', A, pays='1 USD')): no(f)   # never by itself
    led.authorize(i, 'button:1', B); led.execute(i, B); assert pay()['state'] == 'executing' and pay()['receipt'] == 'button:1' and led.by('button:1')['id'] == i and [r['id'] for r in led.open(1)] == [i] and led.last(1)['id'] == i
    led.submit(i); led.verify(i); assert pay()['state'] == 'verifying'; led.confirm(i, shop()); assert pay()['state'] == 'verifying' and [r['kind'] for r in led.done(1)] == ['order']   # ordered is not paid
    led.lose(p); assert (led.of(i)['state'], pay()['state']) == ('confirmed', 'unknown') and not led.open(1) and not led.done(1, 'payment'); no(led.confirm, p, shop()); led.verify(p); led.confirm(p, shop()); assert pay()['state'] == 'confirmed'
    led.undo(i, shop()); assert (led.of(i)['state'], pay()['state']) == ('cancelled', 'confirmed'); led.undo(p, proof('provider', 'refund 3')); assert pay()['state'] == 'cancelled'   # taken back is not refunded
    i = led.begin('order', 'x', A, 'button:2', 1, pays='9.00 USD to X'); no(led.begin, 'order', 'x', A, 'button:3', pays='9.00 USD to X', of=L['Twice']); led.verify(i); led.fail(i, shop()); no(led.begin, 'order', 'x', A, 'button:4', pays='9.00 USD to X', of=L['Twice'])   # there is no order, and the money can be gone
    led.word(pay()['id'], 'no'); i = led.begin('order', 'x', A, 'button:5', 1, pays='9.00 USD to X'); led.confirm(i, proof('provider', 'order 8')); led.lose(pay()['id']); i = led.begin('order', 'x', A, 'button:6', 1, pays='9.00 USD to X')   # placed once more on purpose
    led.fail(i, proof('unsent', 'no connection')); assert pay()['state'] == 'failed'; i = led.begin('order', 'x', A, 'button:7', pays='9.00 USD to X'); led.lose(i); led.word(i, 'no'); assert pay()['state'] == 'unknown' and pay()['word'] == 'no'
    i = led.propose('order', 'x', A, pays='9.00 USD to X'); led.show(i, A); led.cancel(i); assert pay()['state'] == 'cancelled'; a = led.adopt('order', 'x', B, 'confirmed', pays='9.00 USD to X'); assert led.of(led.of(a)['pair'])['state'] == 'unknown'; two = New(led.path); two.wipe(); two._again(); assert [(r['id'], r['state'], r['pair']) for r in New(led.path).all()] == [(r['id'], r['state'], r['pair']) for r in led.all()]
    ok('an order and its payment: one yes, never one without the other before they are out, and a proof for each')

    # a crash after every byte that was written: the state is one from before, or unknown, and never better than what had happened
    led = New(new()); names = [A, B]; at = []
    i = led.propose('order', 'x', A, 1); at.append((led.path.stat().st_size, 'proposed')); led.show(i, A); at.append((led.path.stat().st_size, 'awaiting')); led.authorize(i, 'button:1', A); at.append((led.path.stat().st_size, 'authorized')); led.execute(i, A); at.append((led.path.stat().st_size, 'executing')); led.submit(i); at.append((led.path.stat().st_size, 'submitted')); led.verify(i); at.append((led.path.stat().st_size, 'verifying')); led.confirm(i, shop()); at.append((led.path.stat().st_size, 'confirmed'))
    led.mine.close(); data = led.path.read_bytes(); went = led.went.read_bytes(); p = new(); p.parent.mkdir(); n = 0; second = p.with_suffix('.went')
    for k in range(len(data) + 1):
        p.write_bytes(data[:k]); second.write_bytes(went if k >= at[2][0] else b''); x = New(p); r = x.of(i); want = next((s for z, s in reversed(at) if z <= k + 1), None)   # only the end of the line is missing: all of it stands there
        assert (r and r['state']) == ('unknown' if want in L['LIVE'] or want == 'authorized' and k >= at[2][0] else want) and x.damaged() == 0, (k, r, want)
        if k % 7 == 0 or k + 1 in [z for z, _ in at]:
            j = x.propose('form', 'later', B); y = New(p); assert y.of(j)['state'] == 'proposed' and y.damaged() == 0 and (y.of(i) or {}).get('state') == (r and r['state']), k; n += 1; x.mine and x.mine.close()
    ok('cut off after each of %d bytes: no step is invented, what was on its way is unknown, and %d times the file went on without damage' % (len(data), n))

    # one damaged byte anywhere, and one missing line
    rnd = random.Random(4); better = 0; rank = dict(proposed=0, awaiting=1, authorized=2, unknown=3, confirmed=4)
    for k in range(0, len(data)):
        v = bytearray(data); v[k] ^= 1 << rnd.randrange(8); p.write_bytes(v); x = New(p); r = x.of(i); assert (r or {}).get('state') in ('unknown', None) + (('confirmed',) if at[0][0] <= k < at[5][0] or k == len(data) - 1 else ()), (k, r)   # the line with the proof is whole, and what it is about is known
        assert x.damaged() or k == len(data) - 1, k
        if x.damaged(): assert 'damaged' in no(x.begin, 'order', 'x', B, 'button:7') and 'damaged' in no(x.begin, 'payment', 'x', B, 'button:7'); j = x.begin('file', 'x', B, 'gate:8'); assert New(p).of(j)['state'] == 'executing'; bad = New(p).damaged(); assert bad == x.damaged(), k; x.mine.close()
    lines = data.splitlines(keepends=True)
    for k in range(len(lines) - 1): p.write_bytes(b''.join(lines[:k] + lines[k + 1:])); x = New(p); assert (x.of(i) or {}).get('state') in (('unknown',) if not k else ('confirmed',)) and x.damaged(), k
    p.write_bytes(data[:at[3][0]].replace(b'"state": "executing"', b'"state": "confirmed"')); assert New(p).of(i)['state'] == 'unknown'
    ok('each of %d bytes damaged and each line lost: found, never read as a success, and no order or payment goes out' % len(data))

    # programs that are killed, and programs side by side
    say = "import runpy,sys,time;L=runpy.run_path(sys.argv[1]);l=L['Ledger'](sys.argv[2]);d=L['digest'](sys.argv[3]);"
    def other(code, *a, **k): return subprocess.Popen([sys.executable, '-I', '-c', say + code, str(HERE / 'ledger.py'), *map(str, a)], stdout=subprocess.PIPE, text=True, **k)
    p = new(); led = New(p); q = other("i=l.begin('order','x',d,'button:k',1);print(i,flush=True);time.sleep(60)", p, 'one'); i = q.stdout.readline().strip(); assert led.of(i)['state'] == 'executing' and not led.wake(); no(led.begin, 'order', 'x', dig('one'), 'button:2', of=L['Twice'])
    q.kill(); q.wait(); assert led.of(i)['state'] == 'unknown'; no(led.begin, 'order', 'x', dig('one'), 'button:2', of=L['Twice']); assert [r['id'] for r in led.wake()] == [i] and led.wake() == [] and New(p).rows == {} and New(p).of(i)['why'] == 'ended' and not list(p.parent.glob('*.on')); no(led.confirm, i, shop()); led.verify(i); led.confirm(i, shop())
    for step in ('submit', 'verify'):   # killed after it was sent, or while the proof was looked for
        p = new(); q = other("i=l.begin('order','x',d,'button:k',1,pays='9.00 USD to X');l.%s(i);print(i,flush=True);time.sleep(60)" % step, p, 'one'); i = q.stdout.readline().strip(); led = New(p); now = L['STEPS'] and {'submit': 'submitted', 'verify': 'verifying'}[step]; assert [r['state'] for r in led.all()] == [now, now]
        no(led.begin, 'order', 'x', dig('one'), 'button:2', of=L['Twice']); assert not led.done(1); q.kill(); q.wait(); assert [r['state'] for r in New(p).all()] == ['unknown'] * 2; no(led.begin, 'order', 'x', dig('one'), 'button:2', of=L['Twice']); no(led.submit, i); assert {r['id'] for r in led.wake()} == {i, led.of(i)['pair']} and [r['state'] for r in New(p).all()] == ['unknown'] * 2
    for point in ("l.propose('order','x',d,1)", "i=l.propose('order','x',d,1);l.show(i,d)", "i=l.propose('order','x',d,1);l.show(i,d);l.authorize(i,'button:p',d)", "l.begin('order','x',d,'button:p',1)", "i=l.begin('order','x',d,'button:p',1);l.lose(i)", "i=l.begin('order','x',d,'button:p',1);l.verify(i);l.confirm(i,L['proof']('shop','y'))"):
        p = new(); q = other(point + ";print(1,flush=True);time.sleep(60)", p, 'one'); q.stdout.readline(); q.kill(); q.wait(); x = New(p); assert [r['state'] for r in x.all()][0] == ('unknown' if 'begin' in point and 'confirm' not in point else 'confirmed' if 'confirm' in point else 'authorized' if 'authorize' in point else 'awaiting' if 'show' in point else 'proposed'), point
        x.wake(); assert x.all()[0]['state'] == ('unknown' if 'begin' in point and 'confirm' not in point else 'confirmed' if 'confirm' in point else 'cancelled' if 'show' in point else 'proposed'), point   # a question that nobody answered is over
    p = new(); qs = [other("print(1,flush=True);sys.stdin.read()\nfor n in range(60):\n i=l.begin('file','x',d,'gate:%s-%d'%(sys.argv[3],n));l.confirm(i,L['proof']('file','s'))", p, k, stdin=subprocess.PIPE) for k in 'ab']; [q.stdout.readline() for q in qs]; [q.stdin.close() for q in qs]; [q.wait(60) for q in qs]
    x = New(p); assert len(x.all()) == 120 and {r['state'] for r in x.all()} == {'confirmed'} and not x.damaged()
    p = new(); race = "print(1,flush=True);sys.stdin.read()\ntry: l.begin('payment','x',d,'button:'+sys.argv[4]);print('sent',flush=True);time.sleep(1)\nexcept L['Twice']: print('no',flush=True)"
    qs = [other(race, p, 'same', k, stdin=subprocess.PIPE) for k in 'ab']; [q.stdout.readline() for q in qs]; [q.stdin.close() for q in qs]; assert sorted(q.stdout.read().strip() for q in qs) == ['no', 'sent']; [q.wait(20) for q in qs]
    ok('killed at every point, 120 steps of two programs at once, and one payment when both want the same')

    # with ... as end: every way out has an end; a full disk
    class Unsent(Exception): nothing = True
    led = New(new())
    def ready(d=A, kind='form', c=itertools.count()): i = led.propose(kind, 'x', d); led.show(i, d); led.authorize(i, 'button:w%d' % next(c), d); return i
    a = ready()
    with led.doing(a, A) as end: led.verify(a); end(proof('page', 'Thank you'))
    b = ready()
    with led.doing(b, A): pass
    led.word(b, 'no'); c = ready()
    with contextlib.suppress(ValueError):
        with led.doing(c, A): raise ValueError
    led.word(c, 'no'); d = ready()
    with contextlib.suppress(Unsent):
        with led.doing(d, A): raise Unsent
    e = ready()
    with led.doing(e, A) as end: end(proof('provider', 'declined'), False)
    assert [led.of(x)['state'] for x in (a, b, c, d, e)] == ['confirmed', 'unknown', 'unknown', 'failed', 'failed'] and led.of(d)['proof']['kind'] == 'unsent'
    real = os.write; went = []; g = ready(B)
    def full(fd, data): real(fd, data[:20]); raise OSError(28, 'No space left on device')
    os.write = full
    try:
        with led.doing(g, B): went.append(1)
    except L['Unwritten']: pass
    finally: os.write = real
    assert not went and led.of(g)['state'] == 'authorized' and led.damaged() == 0
    with led.doing(g, B): os.write = full; went.append(1)
    os.write = real; assert went and led.of(g)['state'] == New(led.path).of(g)['state'] == 'unknown' or led.of(g)['state'] == 'unknown'; assert led.damaged() == 0
    ok('every way out of a step has an end; when the disk is full nothing goes out, and what went out is unknown')

    # records from before, tidying
    now = [1e9]; led = New(new(), lambda: now[0]); a = led.adopt('order', 'x', A, 'confirmed', at=5); b = led.adopt('order', 'y', B, 'pending', at=6); c = led.adopt('order', 'z', dig('z'), 'ordered', at=7, word='yes'); assert [(r['state'], r['word']) for r in led.all()] == [('confirmed', ''), ('unknown', ''), ('unknown', 'yes')]
    s = led.begin('app', 'x', A, 'gate:1'); led.confirm(s, proof('control', 'on')); now[0] += L['KEEP'] + 1; f = led.begin('file', 'x', A, 'gate:2'); led.tidy(); assert [r['id'] for r in New(led.path).all()] == [a, b, c, f] and led.of(f)['state'] == 'executing'; m = led.begin('message', 'x', A, 'gate:3'); s = led.begin('app', 'x', A, 'gate:4'); led.lose(s); led.wipe(); assert [r['id'] for r in New(led.path).all()] == [a, b, c, f, m]
    ok('a record from before counts as proven only with its proof, and old steps in apps go')

    # long walks at random with ends of the program in between, against a plain picture of it
    for seed in range(60):
        rnd = random.Random(seed); p = new(); led = New(p); know, sent, n = {}, {}, 0
        for _ in range(60):
            n += 1; i = rnd.choice([*know, None]) if know else None; r = led.of(i) if i else None; do = rnd.choice(['propose', 'show', 'authorize', 'execute', 'submit', 'verify', 'confirm', 'fail', 'lose', 'cancel', 'change', 'crash', 'word']); d = rnd.choice([A, B])
            try:
                if do == 'propose' or not i: i = led.propose(rnd.choice(['order', 'form']), 'x', d, 1); know[i] = 'proposed'; continue
                if do == 'crash':
                    if led.mine: led.mine.close()
                    led = New(p); know = {k: 'unknown' if s in L['LIVE'] else s for k, s in know.items()}; continue
                if do == 'word': led.word(i, rnd.choice(['yes', 'no'])); assert know[i] in L['WENT']; continue
                want = dict(show='awaiting', authorize='authorized', execute='executing', submit='submitted', verify='verifying', confirm='confirmed', fail='failed', lose='unknown', cancel='cancelled', change='proposed')[do]; dg = r['digest']; pr = shop() if r['kind'] == 'order' else proof('page', 'x')
                dict(show=lambda: led.show(i, dg), authorize=lambda: led.authorize(i, 'button:%d' % n, dg), execute=lambda: led.execute(i, dg), submit=lambda: led.submit(i), verify=lambda: led.verify(i), confirm=lambda: led.confirm(i, pr), fail=lambda: led.fail(i, pr), lose=lambda: led.lose(i), cancel=lambda: led.undo(i, pr) if know[i] == 'confirmed' else led.cancel(i), change=lambda: led.change(i, d))[do]()
                assert want in L['STEPS'][know[i]] and not (do in ('confirm', 'fail') and know[i] not in ('verifying', 'failed')) or do == 'verify' == {'verifying': 'verify'}.get(know[i]); know[i] = want
            except L['Twice']: assert do == 'execute' and any(k != i and know[k] in L['WENT'] and led.of(k)['digest'] == r['digest'] for k in know)
            except L['Refused']: assert do == 'word' and know[i] not in L['WENT'] or do != 'word' and (want not in L['STEPS'][know[i]] or do in ('confirm', 'fail') and know[i] not in ('verifying', 'failed') or r['kind'] == 'form' and know[i] in ('failed', 'confirmed')), (do, know[i])
            assert {x['id']: x['state'] for x in led.all()} == know == {x['id']: x['state'] for x in New(p).all()}
            for x in led.all():
                if x['state'] == 'confirmed': assert x['proof'] and x['receipt']
        if led.mine: led.mine.close()
    for walk in range(60):   # orders with their payments
        p = new(); led, at_, sent = New(p), {}, 0
        for n in range(60):
            rows = {r['id']: r for r in led.all()}; mine = [r for r in rows.values() if r['kind'] == 'order']; r = rnd.choice(mine) if mine else None; pay_ = r and rows[r['pair']]; do = rnd.choice(['new', 'show', 'authorize', 'execute', 'execute', 'submit', 'verify', 'confirm', 'paid', 'fail', 'lose', 'cancel', 'word', 'crash']); x = r and r['id']
            with contextlib.suppress(L['Refused']):
                if do == 'new' or not r: led.propose('order', 'x', rnd.choice([A, B]), 1, pays='9.00 USD to X')
                elif do == 'crash': led.mine and led.mine.close(); led = New(p)
                elif do == 'execute':
                    led.execute(x, r['digest']); sent += 1
                    assert not [o for o in mine if o['id'] != x and o['digest'] == r['digest'] and o['word'] != 'no' and (o['state'] in L['WENT'] or o['state'] != 'confirmed' and rows[o['pair']]['state'] in L['WENT'] and rows[o['pair']]['word'] != 'no')], walk
                else: dict(show=lambda: led.show(x, r['digest']), authorize=lambda: led.authorize(x, 'button:%d-%d' % (walk, n), r['digest']), submit=lambda: led.submit(x), verify=lambda: led.verify(x), confirm=lambda: led.confirm(x, shop()), paid=lambda: led.confirm(pay_['id'], shop()), fail=lambda: led.fail(x, shop()), lose=lambda: led.lose(x), cancel=lambda: led.cancel(x), word=lambda: led.word(x, rnd.choice(['yes', 'no'])))[do]()
            now = {r['id']: r for r in led.all()}
            for o in now.values():
                if o['kind'] == 'order' and (o['state'] in L['BEFORE'] or now[o['pair']]['state'] in L['BEFORE']): assert o['state'] == now[o['pair']]['state'], (walk, n, do)
                if o['state'] == 'confirmed': assert o['proof'] and o['receipt']
            if r and do == 'confirm': assert now[r['pair']]['state'] == pay_['state'] or pay_['state'] == 'unknown' or now[r['pair']]['state'] != 'confirmed'   # the proof of an order never pays
        led.mine and led.mine.close()
    ok('120 walks of 60 steps with ends of the program in between, half of them with orders and their payments')
with tempfile.TemporaryDirectory() as t:
    l = L['Ledger'](pathlib.Path(t) / 'l.jsonl'); heard = []; a = l.begin('app', 'Press', A, 'gate:7-3', task=7); assert l.by('gate:7-3')['id'] == a and l.by('gate:7-4') is None; l.told = lambda r: (heard.append((r['id'], r['state'], l.of(r['id'])['state'])), 1 / 0); l.lose(a); assert heard == [(a, 'unknown', 'unknown')]
    q = l.begin('question', 'A question to a service', A, 'gate:8-1', task=8); l.lose(q)
    try: l.begin('question', 'A question to a service', A, 'gate:8-2', task=8); assert 0
    except L['Twice'] as e: assert e.first['id'] == q if isinstance(e.first, dict) else e.first == q
    c = l.begin('command', 'KEY=abc /usr/bin/git commit -m "to Anna"', B, 'gate:9-1', task=9); assert l.of(c)['name'] == 'git'; l.confirm(c, proof('exit', 'ended'), '0'); assert l.of(c)['why'] == '0'
    for k in ('message', 'app', 'order'):
        x = l.begin(k, 'x', dig(k), 'button:%s-1' % k); refused = 0
        try: l.confirm(x, proof('exit', 'ended'))
        except L['Refused']: refused = 1
        assert refused, k
print('ok   a step is found by its permission, an unknown one is told, and an end of a program proves no order, message or press')
print('PASS what was proposed, allowed, begun and proven')
