"""The two records of what was ordered, damaged in every way: nothing is paid a second time, nothing is denied, and an ordinary end of the program raises no doubt.
Real files and the real checkout.py and ledger.py; the provider is made up, and no money exists here.    build/runtime/bin/python3 -I tests/test_records.py"""
import itertools, pathlib, random, runpy, shutil, sys, tempfile, time, types
sys.dont_write_bytecode = True; HERE = pathlib.Path(__file__).resolve().parents[1]; C = types.SimpleNamespace(**runpy.run_path(str(HERE / 'checkout.py'))); T = runpy.run_path(str(HERE / 'truth.py')); L = C.L; FILES = ('orders.json', 'ledger.jsonl', 'ledger.went'); rnd = random.Random(7)
ok = lambda t: print('ok  ', t, flush=True)


class Till:
    """how: 'lost', the answer does not come back. finds: what it says when it is asked for an identifier."""
    name = 'Sandbox'
    def __init__(self, how='', finds=None): self.charges, self.how, self.finds, self.keys = {}, how, finds, []
    def quote(self, order): return C.Quote(order=order, merchant='Example Store', host='shop.example', recipient='Example Store', lines=(('Garden lamp L-20', 1, 3000),), currency='USD', tax=250, delivery=0, tip=0, total=3250, handover='Delivery', cancel='Until it ships', recurring='', until=time.time() + 900, method='Visa', destination='Home', promise='', by='', returns='', member='')
    def pay(self, q, m, key):
        self.keys.append(key)
        if key in self.charges: return self.charges[key]   # as providers promise it
        self.charges[key] = dict(state='captured', key=key, order=q.order, total=q.money(q.total), reference='SB-%04d' % (len(self.charges) + 1))
        if self.how: raise TimeoutError
        return self.charges[key]
    def look(self, key):
        if self.finds is None: raise TimeoutError
        return self.finds(self.charges.get(key), key) if callable(self.finds) else self.finds


def begin(folder, till): led = L['Ledger'](folder / 'ledger.jsonl'); return C.Checkout(till, C.Orders(folder / 'orders.json', led), 't')
def end(c): led = c.orders.ledger; led.mine and led.mine.close(); led.mine = None
def buy(c, order, settle=False):
    """A new card and a new yes. settle: the person says that they looked, wherever they are asked. Returns what stopped it, or ''."""
    q = c.quote(order); asked = []
    for _ in range(4):
        try: card = c.review(q); c.pay(c.allow(q, 'pm_1', 1, card), 1); return '', asked
        except C.Doubt as e:
            if not settle: return str(e), asked
            asked.append('doubt'); c.orders.settle(q, 'button:%d-%d' % (time.time_ns(), len(asked)))
        except C.Unsettled as e:
            if not settle: return str(e), asked
            asked.append('open'); c.orders.release(e.name, time.time())
        except C.No as e: return str(e), asked
    return 'no end', asked


with tempfile.TemporaryDirectory() as t:
    home = pathlib.Path(t); n = itertools.count(); fresh = lambda: (f := home / str(next(n)), f.mkdir())[0]
    # one order went out, and its answer is lost; and the same with an order that the provider confirmed
    was = {}
    for how in ('lost', ''):
        f = fresh(); old = home / ('old' + how); c = begin(f, Till('')); q = c.quote('A-1'); c.orders.shown(q); end(c); shutil.copytree(f, old); (old / 'orders.json').exists() or (old / 'orders.json').write_text('{}'); (old / 'ledger.went').exists() or (old / 'ledger.went').write_text('')
        till = Till(how); c = begin(f, till); assert buy(c, 'B-77')[0] == '' and len(till.charges) == 1; end(c); assert all((f / x).exists() for x in FILES); was[how] = f, old
    def damage(f, old, name, kind):
        p = f / name; data = p.read_bytes()
        if kind == 'gone': p.unlink()
        elif kind == 'empty': p.write_bytes(b'')
        elif kind == 'older': p.write_bytes((old / name).read_bytes())
        elif kind == 'junk': p.write_bytes(rnd.randbytes(len(data)))
        elif kind == 'zeros': p.write_bytes(bytes(len(data)))
        elif kind == 'a line': lines = data.splitlines(keepends=True); k = rnd.randrange(len(lines)); p.write_bytes(b''.join(lines[:k] + lines[k + 1:]))
        elif kind == 'a bit': k = rnd.randrange(len(data)); p.write_bytes(data[:k] + bytes([data[k] ^ 1 << rnd.randrange(8)]) + data[k + 1:])
        else: p.write_bytes(data[:kind])
    def holds(f, old, how, what):
        """After the damage: the same order, and the same things under another number, are not paid; the person can settle one, and then only that one goes out."""
        g = fresh(); shutil.copytree(f, g, dirs_exist_ok=True); [damage(g, old, *w) for w in what]; till = Till(); c = begin(g, till)
        first = [buy(c, o)[0] for o in ('B-77', 'B-99')]
        if how: assert not till.charges and all(first), (what, first)   # nobody knows how the first one ended
        else: assert not any(k for k in till.charges if till.charges[k]['order'] == 'B-77'), (what, first)   # it was paid. The same things once more, with that order on the card, may be bought
        doubt = c.orders.gaps() if not till.charges else None; end(c); return doubt, c, till, g
    # the ledger or the second file or the orders, cut off at every place
    count = 0
    for how, (f, old) in was.items():
        for name in FILES:
            size = (f / name).stat().st_size
            for k in sorted({0, 1, size // 2, size - 2, size - 1, *rnd.sample(range(size), min(size, 40))}): holds(f, old, how, [(name, k)]); count += 1
            for kind in ('gone', 'empty', 'older', 'junk', 'zeros', *['a line'] * 6, *['a bit'] * 25): holds(f, old, how, [(name, kind)]); count += 1
        for a, b in itertools.permutations(FILES, 2):
            for x, y in itertools.product(('gone', 'empty', 'older', 'junk', 'half'), repeat=2): holds(f, old, how, [(m, (f / m).stat().st_size // 2 if z == 'half' else z) for m, z in ((a, x), (b, y))]); count += 1
    ok('%d kinds of damage to one or two of the three files: the order that went out is not paid again' % count)

    # one record knows of a step that went out and the other does not: nothing at all is paid, also when the first payment was proven, and the person is told why
    count = 0
    for how, (f, old) in was.items():
        data = (f / 'ledger.jsonl').read_bytes(); lines = data.splitlines(keepends=True); first = next(k for k, l in enumerate(lines) if b'"executing"' in l); ends = [len(b''.join(lines[:k])) for k in range(len(lines) + 1)]
        cuts = [*ends[:first + 1], *(rnd.randrange(ends[first]) for _ in range(25))]
        for what in (*([('ledger.jsonl', k)] for k in cuts), *([('ledger.jsonl', k), ('ledger.went', 'gone')] for k in cuts), [('orders.json', 'gone')], [('orders.json', 'none')], [('orders.json', 'older')], [('orders.json', 'gone'), ('ledger.went', 'gone')]):
            g = fresh(); shutil.copytree(f, g, dirs_exist_ok=True)
            for name, kind in what: (g / name).write_text('{}') if kind == 'none' else damage(g, old, name, kind)
            till = Till(); c = begin(g, till); said = [buy(c, o)[0] for o in ('B-77', 'B-99', 'B-77')]; end(c); c = begin(g, till); said += [buy(c, 'B-99')[0]]; end(c); count += 1
            assert not till.charges and all(said), (how, what, said); assert all('I can’t tell whether this was already paid' in x or 'not settled yet' in x for x in said), (how, what, said)
    ok('%d records that are shorter than the other one, or empty: nothing is paid, also after a start, and the person is told why' % count)

    # what the person says settles this one order, once
    f, old = was['lost']; size = (f / 'ledger.jsonl').stat().st_size
    for what in ([('ledger.jsonl', size // 4)], [('orders.json', 'gone')], [('orders.json', 'junk')], [('ledger.jsonl', 'gone'), ('ledger.went', 'gone')], [('orders.json', 'gone'), ('ledger.jsonl', 'gone')]):
        doubt, c, till, g = holds(f, old, 'lost', what); assert doubt, what; said = buy(c := begin(g, till), 'B-99')[0]; assert ('I can’t tell whether this was already paid' in said or 'not settled yet' in said) and not till.charges, (what, said)
        said, asked = buy(c, 'B-99', True); assert said == '' and 'doubt' in asked and len(till.charges) == 1, (what, said, asked)
        assert buy(c, 'B-99', True)[0] and len(till.charges) == 1, what   # the same order never goes out again
        said, _ = buy(c, 'B-100'); assert said and len(till.charges) == 1, (what, said); end(c); c = begin(g, till); assert buy(c, 'B-101')[0] and len(till.charges) == 1; end(c)   # another order is asked about anew, also after a start
        if what == [('orders.json', 'junk')]: assert list(g.glob('orders.damaged-*.json')), 'thrown away'
        for bad in ('model:1', 'gate:1-1', ''):
            try: c.orders.settle(c.quote('B-102'), bad); raise SystemExit('settled without a press')
            except C.No: pass
    ok('the person looks and says so: that order goes out once, any other is asked about again')

    k = next(k for k in range(size) if (f / 'ledger.jsonl').read_bytes()[:k].count(b'"authorized"') == 2 and (f / 'ledger.jsonl').read_bytes()[k - 1:k] == b'\n'); doubt, c, till, g = holds(f, old, 'lost', [('ledger.jsonl', k)]); assert doubt; c = begin(g, till); said, asked = buy(c, 'B-99', True); assert said == '' and asked == ['doubt', 'open'] and len(till.charges) == 1, (said, asked); end(c); ok('cut off right before the step: the record is not whole, and that order is open as well')

    # everything is gone, and only a number kept elsewhere knows of it
    f, old = was['lost']; led = L['Ledger'](f / 'ledger.jsonl'); n_ = led.sent(); assert n_ == 2
    g = fresh(); till = Till(); c = begin(g, till); c.orders.ledger.expect(0); assert not c.orders.gaps(); c.orders.ledger.expect(n_); c.orders.ledger.expect(n_); assert c.orders.gaps() and c.orders.ledger.damaged() == 1 and buy(c, 'B-77')[0] and not till.charges; end(c); ok('all three are gone: the number that the app keeps in the history still stops it')

    # while the record is not whole, the program does not say that nothing was ordered
    for q in ('Did you order it?', 'order it', 'Hast du sie bestellt?', 'क्या आपने ऑर्डर कर दिया?'):
        s = T['see'](q, room=1, ledger=c.orders.ledger, wish=True); says = T['stand'](s); assert says not in T['NONE']['order'] and says in T['DOUBT'], says
        r = T['release']('I have ordered the garden lamp.', s); assert 'have ordered' not in r and 'Nothing has been ordered' not in r, r
    ok('“nothing was ordered” is not said then either')

    # the identifier: made at the press, on the disk in both records before anything goes out, one for the order and one for its payment, and the same one for the very same thing after the person's word
    g = fresh(); there = []; till = Till('lost'); real = till.pay; c = begin(g, till)
    till.pay = lambda q, m, key: (there.append([(x in (g / 'ledger.jsonl').read_text(), key in (g / 'orders.json').read_text()) for x in (c.orders.ledger.all()[-2]['tx'],)]), real(q, m, key))[1]
    assert buy(c, 'I-1')[0] == '' and there == [[(True, True)]]; o, p = c.orders.ledger.all()[-2:]; assert o['tx'] and p['tx'] == till.keys[0] == L['pays_tx'](o['tx']) != o['tx'] and o['pair'] == p['id']; end(c)
    c = begin(g, till); assert buy(c, 'I-1')[0] and buy(c, 'I-2')[0] and len(till.keys) == 1   # after a start, in another window, under another number
    said, asked = buy(c, 'I-1', True); assert 'sent before' in said and asked == ['open'] and len(till.keys) == 1, 'also after the word of the person this very order is not sent again'
    assert c.orders.identifier(c.quote('I-1')) == o['tx'] != c.orders.identifier(c.quote('I-2'))
    a = c.orders.ledger; i_ = a.propose('order', 'x', L['digest']('another'), pays='1 USD'); a.show(i_, L['digest']('another'))
    try: a.authorize(i_, 'button:z', L['digest']('another'), tx=o['tx']); raise SystemExit('an identifier for two things')
    except L['Refused']: end(c)
    ok('one identifier for the order and one for its payment, on the disk before it goes out, and the same after a start')

    # before the person is asked, the provider is, by the identifier; and only its own word about this payment opens a new try
    own = lambda was, key: was; no = lambda was, key: dict(state='declined', key=key)
    for finds, well in ((None, 0), ({}, 0), (dict(error=404), 0), (dict(state='declined'), 0), (dict(state='declined', key='another'), 0), (dict(state='absent'), 0), (lambda w, k: dict(w, total='1.00 USD'), 0), ('none', 0), (no, 1), (own, 2)):
        g = fresh(); till = Till('lost'); c = begin(g, till); assert buy(c, 'R-1')[0] == ''; till.finds = finds; till.how = ''; end(c); c = begin(g, till); said = buy(c, 'R-2')[0]; first = next(iter(c.orders.all().values())); paid = len(till.charges)
        assert (bool(said), paid, first['state']) == ((True, 1, 'unknown') if not well else (False, 2, 'declined') if well == 1 else (False, 2, 'captured')), (finds, said, paid, first['state']); end(c)
    ok('the provider is asked first. No answer, an unknown identifier and a word about something else leave it open')

    # a copy of an earlier state of everything: the count and the last checksum that the app keeps in the history no longer stand there
    g = fresh(); till = Till('lost'); c = begin(g, till); assert buy(c, 'S-1')[0] == ''; c.orders.ledger.wake(); end(c); old_ = fresh(); [shutil.copy(g / x, old_ / x) for x in FILES]; c = begin(g, till); c.orders.release(next(iter(c.orders.all())), 5); head = c.orders.ledger.head(); assert c.orders.ledger.holds(head) and not c.orders.gaps(); end(c)
    [shutil.copy(old_ / x, g / x) for x in FILES]; c = begin(g, till); assert not c.orders.ledger.holds(head) and not c.orders.gaps(); c.orders.ledger.expect(0, head); assert c.orders.gaps(); end(c)
    f_ = fresh(); c = begin(f_, till); [c.orders.ledger.begin('file', 'x', L['digest'](str(k)), 'gate:%d' % k) for k in range(3)]; head = c.orders.ledger.head(); c.orders.ledger.wipe(('file',)); c.orders.ledger._again(); c.orders.ledger.expect(0, head); assert not c.orders.ledger.damaged(); c.orders.ledger.expect(0, c.orders.ledger.head()); assert not c.orders.ledger.damaged(); end(c)
    ok('an older copy of all files is noticed by the count and the last checksum; a file that was only tidied is none')

    # the folder takes nothing, or the disk is full at any place: nothing goes out, or it is known as open
    g = fresh(); till = Till(); c = begin(g, till); q = c.quote('W-1'); card = c.review(q); yes = c.allow(q, 'pm_1', 1, card); g.chmod(0o500); [p.chmod(0o400) for p in g.iterdir()]
    try:
        try: c.pay(yes, 1); raise SystemExit('paid without a record')
        except C.No as e: assert not till.charges, e
    finally: g.chmod(0o700); [p.chmod(0o600) for p in g.iterdir()]
    end(c); O_ = L['os']; real = O_.write, O_.fsync
    for k in range(60):
        g = fresh(); till = Till(); c = begin(g, till); n_ = [0]
        def full(*a, f): n_[0] += 1; return f(*a) if n_[0] <= k else (_ for _ in ()).throw(OSError(28, 'full'))
        O_.write = lambda *a: full(*a, f=real[0]); O_.fsync = lambda *a: full(*a, f=real[1])
        try: said = buy(c, 'F-1')[0]
        except (OSError, L['Refused']) as e: said = str(e)
        finally: O_.write, O_.fsync = real
        end(c); c = begin(g, till); c.orders.ledger.wake(); again = buy(c, 'F-1')[0]; assert len(till.charges) == 1 or not till.charges and again, (k, said, again, len(till.charges)); end(c)
        if n_[0] <= k: break
    ok('a folder that cannot be written and a disk that is full at each of %d places: never two charges' % k)

    # a message, a booking, a form: where only one file is damaged, the other still names what was sent, and only that is held. Where nobody knows what is missing, each is asked about
    for kind in ('message', 'booking', 'form'):
        g = fresh(); led = L['Ledger'](g / 'ledger.jsonl'); d, e = L['digest']('one'), L['digest']('two'); i = led.begin(kind, 'to somebody', d, 'gate:1'); led.lose(i); led.mine.close(); whole = {x: (g / x).read_bytes() for x in FILES[1:]}
        def tries(**cut):
            [(g / x.replace('_', '.')).write_bytes(whole[x.replace('_', '.')][:k]) for x, k in cut.items()]; x = L['Ledger'](g / 'ledger.jsonl'); out = []
            for what in (d, e):
                try: x.begin(kind, 'to somebody', what, 'gate:%d' % rnd.randrange(10 ** 9)); out.append('sent')
                except L['Refused'] as why: out.append(type(why).__name__)
            x.mine and x.mine.close(); [(g / f).write_bytes(b) for f, b in whole.items()]; [p.unlink() for p in g.glob('*damaged*')]; return out, x
        for k in range(0, len(whole['ledger.jsonl']) - 1, 37): assert tries(ledger_jsonl=k)[0] == ['Twice', 'sent'], (kind, k)
        for k in range(0, len(whole['ledger.went']), 29): assert tries(ledger_went=k)[0] in (['Doubt', 'Doubt'], ['Twice', 'sent']) and (k < len(whole['ledger.went']) - 1) , (kind, k)
        (g / 'ledger.jsonl').write_bytes(b''); (g / 'ledger.went').write_bytes(b'#\n'); x = L['Ledger'](g / 'ledger.jsonl'); assert x.unsure(kind, e); x.settle(e, 'button:a-1'); x.begin(kind, 'to somebody', e, 'gate:77')
        try: x.begin(kind, 'to somebody', d, 'gate:78'); raise SystemExit('sent in doubt')
        except L['Doubt']: x.mine.close()
    ok('messages, bookings and forms: what is named in either file is not sent again, and in doubt the person is asked')

    # what is damaged is put aside as it was, and no name stays there when its chat goes
    f, old = was['lost']; g = fresh(); shutil.copytree(f, g, dirs_exist_ok=True); data = (g / 'ledger.jsonl').read_bytes(); hurt = data[:700] + b'#' + data[701:]; (g / 'ledger.jsonl').write_bytes(hurt); c = begin(g, Till()); assert buy(c, 'B-99')[0]; c.orders.ledger.wake(); c.orders.settle(c.quote('B-99'), 'button:k-1')
    kept = sorted(g.glob('ledger.damaged-*.jsonl')); assert len(kept) == 1 and kept[0].read_bytes() == hurt and kept[0].stat().st_mode & 0o777 == 0o600; c.orders.ledger.forget(1); i = c.orders.ledger.begin('file', 'x', L['digest']('x'), 'gate:1', room=7); c.orders.ledger.forget(7); assert b'Garden lamp' not in kept[0].read_bytes() and len(list(g.glob('ledger.damaged-*.jsonl'))) == 1; end(c)
    ok('a damaged file is kept as it was found, once')

    # an ordinary order, seen from outside after every single write: a program that ends there leaves no false doubt, and never two charges
    seen = []; f = fresh(); till = Till(); c = begin(f, till); real = (L['os'].fsync, L['os'].replace)
    def snap(*a, f=f): g = fresh(); [shutil.copy(p, g / p.name) for p in f.iterdir() if p.name in FILES]; seen.append((g, len(till.charges)))
    wrote = L['os'].write; L['os'].write = lambda fd, b: (n := wrote(fd, b[:len(b) // 2 or 1]), snap())[0]   # half of it, then the rest
    L['os'].fsync = lambda fd: (real[0](fd), snap())[0]; L['os'].replace = lambda a, b: (real[1](a, b), snap())[0]
    pay = till.pay; till.pay = lambda *a: (snap(), pay(*a), snap())[1]   # before it is sent, and when it is charged and nobody has heard of it
    try: assert buy(c, 'C-1')[0] == ''
    finally: L['os'].fsync, L['os'].replace = real; L['os'].write = wrote
    for g, charged in seen:
        d = begin(g, till2 := Till()); assert not d.orders.gaps(), (seen.index((g, charged)), [(r['kind'], r['state']) for r in d.orders.ledger.all()]); d.orders.ledger.wake(); r = next((x for x in d.orders.ledger.all() if x['kind'] == 'payment' and x['went']), None); assert not charged or r and (r['state'] == 'unknown' or r['state'] == 'confirmed' and r['proof']), r; assert not r or r['state'] in ('confirmed', 'unknown') or r['state'] == 'failed' and r['proof'], r; said = buy(d, 'C-1')[0]; assert not (charged and till2.charges), said; end(d)
    ok('%d places where the program can end: no false doubt, and no second charge' % len(seen)); end(c)

    # the two records from different moments, and then everything that can follow: a retry, a question, a late word of the provider, the word of the person. Never an internal error, and never a second charge
    n_ = 0
    for a, b in [(rnd.randrange(len(seen)), rnd.randrange(len(seen))) for _ in range(250)] + [(k, k) for k in range(len(seen))]:
        g = fresh(); [shutil.copy(seen[k][0] / x, g / x) for k, x in ((a, 'orders.json'), (b, 'ledger.jsonl'), (b, 'ledger.went')) if (seen[k][0] / x).exists()]; charged = max(seen[a][1], seen[b][1]); d = begin(g, later := Till()); key = next(iter(till.charges))
        if rnd.random() < .5: d.orders.ledger.wake()
        after = [lambda: buy(d, 'C-1'), d.look, lambda: d.heard(dict(till.charges[key])), lambda: [C.told(r) for r in d.orders.all().values()], lambda: d.orders.release('shop.example|C-1', 1), lambda: d.shop('shop.example|C-1'), lambda: d.orders.gaps(), lambda: buy(d, 'C-2')]; rnd.shuffle(after)
        if charged or a != b: after = [x for x in after]
        for step in after:
            try: step()
            except (C.No, L['Refused']): pass
            n_ += 1
        went = [x['order'] for x in later.charges.values()]; assert went.count('C-1') + charged <= 1 or not charged and len(set(went)) == len(went), (a, b, went, charged); end(d)
    ok('%d steps after records from different moments: no internal error and no second payment of an order' % n_)

    # the provider has an order of the same things that no record here knows: it stands on the card, and one that comes later makes the yes void
    g = fresh(); till = Till(); there = []; till.alike = lambda q: list(there); c = begin(g, till); there.append(dict(order='OLD-1', total='32.50 USD', key='k')); q = c.quote('N-1'); card = c.review(q); assert any('OLD-1' in f and 'second' in f for f in card['flags']), card['flags']
    yes = c.allow(q, 'pm_1', 1, card); there.append(dict(order='OLD-2', total='32.50 USD', key='l'))
    try: c.pay(yes, 1); raise SystemExit('paid with a yes for another card')
    except C.Changed: assert not till.charges
    assert buy(c, 'N-1')[0] == '' and len(till.charges) == 1 and len(c.others(c.quote('N-2'))) == 2; end(c); ok('an order that only the provider knows stands on the card before anything is paid')
print('PASS a record that is damaged or missing pays nothing')
