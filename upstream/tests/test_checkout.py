"""One order is paid at most once (checkout.py), against a made-up till in a process of its own that counts what it charges. It is our own fixture and no sandbox of a payment provider: no money, no account, no
network beyond 127.0.0.1.    build/runtime/bin/python3 -I tests/test_checkout.py"""
import http.server, json, os, pathlib, runpy, signal, subprocess, sys, tempfile, threading, time, types, urllib.request
HERE = pathlib.Path(__file__).resolve().parents[1]; C = types.SimpleNamespace(**runpy.run_path(str(HERE / 'checkout.py'))); http.server.socket.getfqdn = str


class Till:
    """Charges a key once, as providers promise it. how: what goes wrong."""
    def __init__(self):
        me = self; self.charges, self.price, self.how = {}, 8740, ''; self.asked = 0
        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                v = json.loads(self.rfile.read(int(self.headers['Content-Length']))); out = {}
                if self.path == '/quote': out = dict(price=me.price)
                if self.path == '/look': out = me.charges.get(v['key'], {})
                if self.path == '/pay':
                    me.asked += 1; out = dict(state='declined', key=v['key']) if me.how == 'decline' else me.charges.setdefault(v['key'], dict(state='captured', key=v['key'], total=v['total'], reference='PAY-%d' % (100 + len(me.charges))))
                    if me.how == 'wrong': out = dict(out, total='1.00 USD')
                    if me.how == 'lost': self.connection.close(); return
                    if me.how == 'slow': time.sleep(3)
                b = json.dumps(out).encode(); self.send_response(200); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
            def log_message(self, *a): pass
            def handle(self):
                try: super().handle()
                except OSError: pass
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); self.server.daemon_threads = True; self.port = self.server.server_port; threading.Thread(target=self.server.serve_forever, daemon=True).start()


class Adapter:
    def __init__(self, port, clock=time.time): self.port, self.clock = port, clock
    def go(self, path, v): return json.load(urllib.request.build_opener(urllib.request.ProxyHandler({})).open(urllib.request.Request('http://127.0.0.1:%d%s' % (self.port, path), json.dumps(v).encode()), timeout=8))
    def quote(self, order):
        n = self.go('/quote', {})['price']; return C.Quote(order=order, merchant='Pine Street Computers', host='pine.example', recipient='Pine Street Computers', lines=(('65 W charger kit', 1, n - 640),), currency='USD', tax=640, delivery=0, tip=0, total=n, handover='Pickup by 5:40 pm', cancel='Until it is picked up', recurring='', until=self.clock() + 600, method='Blue card', destination='Home')
    def pay(self, q, method, key): return self.go('/pay', dict(key=key, total=q.money(q.total)))
    def look(self, key): return self.go('/look', dict(key=key))


if sys.argv[1:2] == ['buy']:   # another process, which is killed after it has sent
    c = C.Checkout(Adapter(int(sys.argv[2])), C.Orders(sys.argv[3]), 't'); q = c.quote('o9'); g = c.allow(q, 'pm_1', 1, c.review(q)); print('go', flush=True); c.pay(g, 1); sys.exit()


def shown(c, q):
    """The card that the person looks at before a yes; None if there is none, because an earlier order is open."""
    try: return c.review(q)
    except C.No: return None


def no(f, says, kind=C.No):
    try: f()
    except kind as e: assert says in str(e), e; return e
    raise AssertionError('allowed: ' + says)


base = dict(order='o', merchant='M', host='m.example', recipient='M', lines=(('Kit', 2, 1000),), currency='USD', tax=100, delivery=0, tip=0, total=2100, handover='Today', cancel='No', recurring='', until=9e9)
for change, says in ((dict(tax=None), 'not complete'), (dict(total=2100.0), 'not complete'), (dict(total=True, lines=(('x', 1, 0),), tax=1), 'not complete'), (dict(total=2101), 'do not add up'), (dict(currency='XXX'), 'currency'), (dict(handover=''), 'not complete'), (dict(lines=()), 'not complete'), (dict(tax=-1), 'not complete')): no(lambda: C.Quote(**dict(base, **change)), says)
for cur, n, says in (('USD', 8740, '87.40 USD'), ('USD', 5, '0.05 USD'), ('JPY', 1200, '1200 JPY'), ('KWD', 1234, '1.234 KWD')): assert C.Quote(**dict(base, currency=cur)).money(n) == says
assert C.ADAPTERS == {}; print('ok   an incomplete offer cannot be paid, minor units are whole numbers, and the app has no way to pay by itself')
with tempfile.TemporaryDirectory() as t:
    till, now = Till(), [time.time()]; path = pathlib.Path(t) / 'orders.json'; new = lambda task='t': C.Checkout(Adapter(till.port, lambda: now[0]), C.Orders(path), task, clock=lambda: now[0]); c = new()
    def buy(o, c=c): q = c.quote(o); return c.pay(c.allow(q, 'pm_1', 1, shown(c, q)), 1)
    r = buy('o1'); assert r['state'] == 'captured' and len(till.charges) == 1 and '87.40 USD' in C.told(r) and 'PAY-100' in C.told(r); no(lambda: buy('o1'), 'sent before'); assert len(till.charges) == till.asked == 1; print('ok   paid once, with the total and the number; the same order again is refused')
    q = c.quote('o2'); g = c.allow(q, 'pm_1', 1, shown(c, q)); till.price = 9235; e = no(lambda: c.pay(g, 1), 'changed', C.Changed); assert e.quote.total == 9235; no(lambda: c.pay(g, 1), 'no yes'); assert till.asked == 1; till.price = 8740; print('ok   another total: nothing is paid, and the old yes is void')
    g = c.allow(q, 'pm_1', 1); now[0] += 121; no(lambda: c.pay(g, 1), 'too long ago'); g = c.allow(c.quote('o2'), 'pm_1', 1); no(lambda: c.pay(g, 2), 'earlier state'); g = c.allow(c.quote('o2'), 'pm_1', 1); c.cancel(); no(lambda: c.pay(g, 1), 'no yes'); g = c.allow(c.quote('o2'), 'pm_1', 1); no(lambda: new('other').pay(g, 1), 'no yes'); no(lambda: c.pay('approved', 1), 'no yes'); no(lambda: c.allow(q, '', 1), 'no way to pay'); assert till.asked == 1; print('ok   an old, cancelled, foreign or made-up yes pays nothing')
    till.how = 'decline'; r = buy('o3'); assert r['state'] == 'declined' and 'Nothing was charged' in C.told(r); till.how = ''; assert buy('o3')['state'] == 'captured' and len(till.charges) == 2; print('ok   declined is said; only a new yes tries again')
    q = c.quote('o4'); g = c.allow(q, 'pm_1', 1, shown(c, q)); out = []
    def press():
        try: out.append(c.pay(g, 1)['state'])
        except C.No: out.append('no')
    many = [threading.Thread(target=press) for _ in range(12)]; [x.start() for x in many]; [x.join() for x in many]; assert sorted(out) == ['captured'] + ['no'] * 11 and len(till.charges) == 3; print('ok   twelve clicks at once: one payment')
    till.how = 'lost'; asked = till.asked; r = buy('o5'); assert r['state'] == 'unknown' and C.told(r).startswith('I couldn’t confirm whether you were charged. I won’t retry.') and till.asked == asked + 1; till.how = ''; no(lambda: buy('o5'), 'sent before'); assert till.asked == asked + 1; new().look(); r = C.Orders(path).all()['pine.example|o5']; assert r['state'] == 'captured' and till.asked == asked + 1 and len(till.charges) == 4; print('ok   a lost answer: said as it is, never sent again, and cleared up by asking')
    till.how = 'wrong'; r = buy('o6'); assert r['state'] == 'unknown'; till.how = ''; asked = till.asked; ask = Adapter.look; Adapter.look = lambda *a: {}   # the till does not know the identifier: that is no proof
    try: no(lambda: buy('o7'), 'not settled yet')
    finally: Adapter.look = ask
    q = c.quote('o7'); card = c.review(q); assert till.asked == asked and C.Orders(path).all()['pine.example|o6']['state'] == 'captured' and any('o6' in f for f in card['flags']); print('ok   a confirmation over another amount is not believed, and until it is cleared up the same things are not paid for under another number. The till is asked before that, and what it proves stands on the card')
    till.how = 'slow'; asked, had = till.asked, len(till.charges); p = subprocess.Popen([sys.executable, '-I', __file__, 'buy', str(till.port), str(path)], stdout=subprocess.PIPE, text=True); p.stdout.readline()
    while till.asked == asked: time.sleep(.01)
    os.kill(p.pid, signal.SIGKILL); p.wait(); till.how = ''; row = C.Orders(path).all()['pine.example|o9']; assert row['state'] == 'unknown'; fresh = new(); no(lambda: buy('o9', fresh), 'sent before'); fresh.look(); assert C.Orders(path).all()['pine.example|o9']['state'] == 'captured' and len(till.charges) == had + 1 and till.asked == asked + 1; print('ok   ended by force after it was sent: one charge, found again after the start')
    assert not any(x in path.read_text() for x in ('pm_1', 'Pine Street')); path.write_text('{'); asked = till.asked; no(lambda: buy('o10'), 'cannot be read'); assert till.asked == asked; print('ok   a damaged record pays nothing; the record names no way to pay')
print('PASS paying at most once (a made-up till)')
