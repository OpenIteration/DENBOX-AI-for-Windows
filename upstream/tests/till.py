"""A made-up shop and a made-up payment provider (a sandbox of our own) for tests of checkout.py: two small servers at 127.0.0.1. People, cards and addresses are invented. Nothing leaves this Mac and no money exists.

The shop makes one order for each payment it hears of, so a second payment is seen as a second order. The provider charges one key once, as real ones promise it. how, for the next payments:
  ''         all is well                          'lost'     charged, and the line is cut before the answer
  'timeout'  charged, and the answer comes late   'double'   the provider tells the shop twice, with the same word
  'decline'  the card is refused                  'mute'     charged, and the shop is not told
  'other'    the provider answers about another order
What the shop asks for can be changed between the review and the payment: raised(), expired(), later(), recurring(). Pages for a person: /checkout, /signin, /pay/card, /pay/code, /done (class Tab walks through them)."""
import http.server, json, re, threading, time, urllib.parse, urllib.request
http.server.socket.getfqdn = str
# no marker can come up by chance in a time or a key, so each one that is found is a real leak
SECRETS = dict(card='4242424242424242', spaced='4242 4242 4242 4242', code='K7X-9204', word='tulip-Lantern-88', address='12 Juniper Walk', postcode='CA 94499', person='Ada Quillfeather', mail='ada.quillfeather@example.org')
HEAD = '<!doctype html><meta charset=utf-8><title>%s</title><h1>%s</h1>'
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def ask(url, v=None, timeout=8):
    return json.load(OPENER.open(urllib.request.Request(url, None if v is None else json.dumps(v).encode()), timeout=timeout))


class Server:
    def __init__(self, get, post):
        class H(http.server.BaseHTTPRequestHandler):
            def body(self):
                b = self.rfile.read(int(self.headers.get('Content-Length') or 0)).decode(); return json.loads(b) if b[:1] == '{' else dict(urllib.parse.parse_qsl(b))
            def say(self, v):
                if v is None: self.connection.close(); return
                if isinstance(v, tuple): self.send_response(303); self.send_header('Location', v[0]); self.send_header('Content-Length', '0'); self.end_headers(); return
                b = (v if isinstance(v, str) else json.dumps(v)).encode(); self.send_response(200); self.send_header('Content-Type', 'text/html; charset=utf-8' if isinstance(v, str) else 'application/json'); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
            def do_GET(self): self.say(get(self.path))
            def do_POST(self): self.say(post(self.path, self.body()))
            def log_message(self, *a): pass
            def handle(self):
                try: super().handle()
                except OSError: pass
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); self.server.daemon_threads = True; threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.host = '127.0.0.1:%d' % self.server.server_port; self.base = 'http://' + self.host


class Till:
    def __init__(self, how=''):
        self.how, self.lock, self.charges, self.orders, self.told, self.asked, self.wait = how, threading.RLock(), {}, [], 0, 0, .5
        self.price, self.tax, self.member, self.by, self.promise, self.extra, self.word = 26300, 2160, 'Member price of Example Store, $16.00 less than the public price', '2027-01-01', 'Free delivery by Friday', [], ''
        self.shop, self.bank = Server(self.shopget, self.shoppost), Server(self.bankget, self.bankpost)

    # ---- what can change after the review
    def raised(self): self.price, self.tax = 27900, 2220   # $284.60 becomes $301.20
    def expired(self): self.raised(); self.member = ''
    def later(self): self.by, self.promise = '2027-01-05', 'Free delivery by Tuesday'
    def recurring(self): self.extra = [['subscription', 'Example Care', 0, '$9.99 each month from February 1, 2027']]

    total = property(lambda s: s.price + s.tax + sum(x[2] for x in s.extra))
    def offer(self, order): return dict(order=order, price=self.price, tax=self.tax, member=self.member, by=self.by, promise=self.promise, extra=self.extra, total=self.total)

    # ---- the shop
    def shopget(self, path):
        u = urllib.parse.urlsplit(path); order = u.path.split('/')[-1]
        if u.path.startswith('/quote/'): return self.offer(order)
        if u.path.startswith('/record/'):
            if self.how == 'other': return dict(order='B-9', number='EX-9999', total=money(self.total), paid=True)
            with self.lock: return next((dict(order=o['order'], number=o['number'], total=o['total'], paid=True) for o in self.orders if o['order'] == order), {})
        if u.path.startswith('/checkout/'): return HEAD % (('Checkout',) * 2) + '<p>Sony WH-1000XM5 headphones, black</p><p>Total $%.2f</p><a href=/signin/%s>Sign in and pay</a>' % (self.total / 100, order)
        if u.path.startswith('/signin/'): return HEAD % (('Sign in',) * 2) + '<p>Welcome back, %s</p><form method=post action=/signin/%s><input name=mail value="%s"><input name=password type=password value="%s"><button>Sign in</button></form>' % (SECRETS['person'], order, SECRETS['mail'], SECRETS['word'])
        if u.path.startswith('/done/'):
            with self.lock: o = next((o for o in self.orders if o['order'] == order), None)
            if self.word: return HEAD % (('Example Store',) * 2) + self.word
            return HEAD % (('Order',) * 2) + ('<p>Thank you, %s! Your order is confirmed.</p><p>Order number: %s</p><p>Sony WH-1000XM5 headphones, black</p><p>Order total $%s</p><p>Paid with Visa %s</p><p>Delivered to %s, San Mateo, %s</p><p>We wrote to %s.</p>'
                    % (SECRETS['person'], o['number'], o['total'].split()[0], SECRETS['spaced'], SECRETS['address'], SECRETS['postcode'], SECRETS['mail']) if o else '<p>We are waiting for your payment.</p>')
        return HEAD % (('No page',) * 2)

    def shoppost(self, path, v):
        if path == '/callback':   # one order for each payment, however often it is told
            with self.lock:
                self.told += 1
                if not any(o['key'] == v['key'] for o in self.orders): self.orders.append(dict(order=v['order'], number='EX-%d' % (4471 + len(self.orders)), total=v['total'], key=v['key']))
            return dict(ok=True)
        return ('%s/pay/card/%s?back=%s' % (self.bank.base, path.split('/')[-1], self.shop.host),)   # signed in: on to the provider

    # ---- the provider
    def bankget(self, path):
        order = urllib.parse.urlsplit(path).path.split('/')[-1]
        if path.startswith('/pay/card/'): return HEAD % (('Your card',) * 2) + '<form method=post action=/pay/card/%s><label>Card number <input name=cc autocomplete=cc-number value="%s"></label><button>Pay</button></form><p>%s</p>' % (order, SECRETS['spaced'], SECRETS['address'])
        if path.startswith('/pay/code/'): return HEAD % (('Is it you?',) * 2) + '<p>We sent the code %s</p><form method=post action=/pay/code/%s><input name=code autocomplete=one-time-code><button>Confirm</button></form>' % (SECRETS['code'], order)
        return {}

    def bankpost(self, path, v):
        if path == '/look':
            with self.lock: return self.charges.get(v['key'], {})
        if path == '/pay':
            with self.lock: self.asked += 1
            out = self.charge(v['key'], v['order'], v['total'], v['method'])
            if self.how == 'timeout': time.sleep(self.wait)
            return None if self.how == 'lost' else dict(out, order='B-9') if self.how == 'other' else out
        order = path.split('/')[-1]
        if path.startswith('/pay/card/'): return ('/pay/code/%s?id=%s' % (order, SECRETS['code']),)
        self.charge('hand-%d' % len(self.charges), order, money(self.total), 'pm'); return ('%s/done/%s' % (self.shop.base, order),)

    def charge(self, key, order, total, method):
        with self.lock:
            if key in self.charges: return self.charges[key]
            if self.how == 'decline' or method == 'pm_refused' or total != money(self.total): out = self.charges[key] = dict(state='declined', key=key, order=order); return out
            out = self.charges[key] = dict(state='captured', key=key, order=order, total=total, reference='PAY-%d' % (100 + len(self.charges)))
        if self.how != 'mute':
            for _ in range(2 if self.how == 'double' else 1): ask(self.shop.base + '/callback', dict(key=key, order=order, total=total))
        return out

    def taken(self):
        with self.lock: return [c for c in self.charges.values() if c['state'] == 'captured']


def money(n): return '%d.%02d USD' % divmod(n, 100)


class Sandbox:
    """The adapter that a provider would need, against the made-up one. It stands only here: checkout.ADAPTERS is empty in the app."""
    name = 'sandbox'
    def __init__(self, till, C, clock=time.time, timeout=8, host='shop.example', bank='', shop=''): self.C, self.clock, self.timeout, self.host, self.bank, self.shop = C, clock, timeout, host, bank or till.bank.base, shop or till.shop.base
    def quote(self, order):
        v = ask('%s/quote/%s' % (self.shop, order))
        return self.C.Quote(order=order, merchant='Example Store', host=self.host, recipient='Example Store', lines=(('Sony WH-1000XM5 headphones, black, new', 1, v['price']),), currency='USD', tax=v['tax'], delivery=0, tip=0, total=v['total'], handover='To your door', cancel='Until it is sent', recurring='', until=self.clock() + 600,
                            method='Blue card, Visa ending in 4242', destination='Home, San Mateo', promise=v['promise'], by=v['by'], returns='Free within 30 days', member=v['member'], extras=tuple(map(tuple, v['extra'])))
    def pay(self, q, method, key): return ask(self.bank + '/pay', dict(key=key, order=q.order, total=q.money(q.total), method=method), self.timeout)
    def look(self, key): return ask(self.bank + '/look', dict(key=key), self.timeout)
    def record(self, order): return ask('%s/record/%s' % (self.shop, order), timeout=self.timeout)


class Tab:
    """The tab of a person who walks through the pages. where() and read() are what Handoff gets; read() notes at which page it was called, so a test sees a look at the wrong moment."""
    def __init__(self, url): self.reads, self.gone = [], False; self.open(url)
    def open(self, url, v=None):
        with OPENER.open(urllib.request.Request(url, None if v is None else urllib.parse.urlencode(v).encode()), timeout=8) as r: self.url, self.html = r.url, r.read().decode()
    private = property(lambda s: bool(re.search(r'type=password|cc-number|one-time-code', s.html)))
    def where(self):
        if self.gone: raise OSError('the tab is closed')
        return dict(url=self.url, private=self.private)
    def read(self):
        self.reads.append(self.url)
        if self.gone: raise OSError('the tab is closed')
        return dict(url=self.url, title='', text=re.sub(r'<[^>]*>', '', re.sub(r'<title>.*?</title>|</(?:p|h1)>', '\n', self.html)), controls=[], private=self.private)
