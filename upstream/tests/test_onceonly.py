"""The same thing is not ordered twice unawares (checkout.py): windows, restarts, lost answers, both ways of buying, orders from elsewhere, pages of old orders and a clock that is set, in random order. A made-up shop keeps what
really happened, and after each step it is compared with what DENBOX showed and said. No network, no money.    build/runtime/bin/python3 -I tests/test_onceonly.py [walks]"""
import contextlib, dataclasses, datetime, pathlib, random, runpy, sys, tempfile, types
HERE = pathlib.Path(__file__).resolve().parents[1]; C, S = (types.SimpleNamespace(**runpy.run_path(str(HERE / n))) for n in ('checkout.py', 'shoppages.py'))
TITLES = ['Sony WH-1000XM5 Wireless Headphones, Black', 'Sony WH-1000XM5 Headphones Black', 'SONY WH1000XM5/B Noise Cancelling', 'Kopfhörer WH 1000 XM5 schwarz', 'Sony Wireless Noise Cancelling Headphones, Black', 'Sony Noise Cancelling Headphones (B09XS7JWHH)', 'Sony WH-1000XM5 Wireless Headphones, Silver']
OTHERS = ['Acme kettle K2, steel', 'Sony WH-1000XM4 Headphones, Black', 'Ear pads for Sony WH-1000XM5', 'Garden hose, 10 m']; ITEM = dict(model='WH-1000XM5', brand='Sony', kind='headphones', colour='black')


class Shop:
    """What is true. orders: all that were made, each with a price of its own, so that it can be found on a card."""
    def __init__(self, rnd): self.rnd, self.orders, self.n, self.real = rnd, [], 0, 1_798_000_000.0
    def make(self, title, total, key='', by='outside'): self.n += 1; o = dict(title=title, total=total, number='HB-%d' % (20400 + self.n), at=self.real, key=key, by=by); self.orders.append(o); return o
    def day(self, o): d = datetime.datetime.fromtimestamp(o['at']); return '%s %d, %d' % (d.strftime('%B'), d.day, d.year)
    def list(self): return 'Your orders\n%d orders placed in the past 3 months\n' % len(self.orders) + '\n'.join('Order placed %s | Order # %s\nDelivered\n%s\nTotal: $%.2f' % (self.day(o), o['number'], o['title'], o['total'] / 100) for o in self.orders)
    def thanks(self, o): return 'Thank you! Your order was placed\nOrder number: %s\n%s\nOrder total: $%.2f\nPayment received' % (o['number'], o['title'], o['total'] / 100)
    def detail(self, o): return 'Order details\nOrder placed %s\nOrder confirmed\nOrder number: %s\n%s\nOrder total: $%.2f\nPaid with Visa' % (self.day(o), o['number'], o['title'], o['total'] / 100)


class Walk:
    def __init__(self, seed, folder):
        self.rnd = random.Random(seed); self.shop = Shop(self.rnd); self.wall = 0.0; self.path = folder / ('w%d' % seed) / 'orders.json'; self.windows, self.price, self.log, self.count = [None] * 2, 20000, [], dict.fromkeys(('sent', 'said', 'blocked', 'void', 'late', 'confirmed', 'none', 'found'), 0)
        for t in self.rnd.sample(TITLES + OTHERS, 3): self.shop.make(t, self.money()); self.shop.real += 86400 * self.rnd.randint(1, 9)
        self.shop.real += 86400 * 3
    def money(self): self.price += 137; return self.price
    clock = lambda s: s.shop.real + s.wall
    steady = lambda s: s.shop.real - 1_700_000_000
    orders = lambda s: C.Orders(s.path)
    def quote(self, title, total, order, host): return C.Quote(order=order, merchant='M', host=host, recipient='M', lines=((title, 1, total - 100),), currency='USD', tax=100, delivery=0, tip=0, total=total, handover='Delivery', cancel='No', recurring='', until=self.clock() + 9e5, method='Visa', destination='Home')

    def draw(self, w):
        """A card is drawn in one of two windows. All that DENBOX made of this thing has to stand on it, and what the list of the shop shows."""
        way = self.rnd.choice(('till', 'hand')); title = self.rnd.choice(TITLES[:4]); q = self.quote(title, self.money(), 'cart-%d' % self.price, self.rnd.choice(('shop.example', 'river.example')))
        h = S.orders(self.shop.list(), datetime.datetime.fromtimestamp(self.shop.real)); is_, got = C.duplicates(h, ITEM); mine = [o for o in self.shop.orders if o['title'] in TITLES]; sure = [o for o in mine if 'XM5' in o['title'] or 'XM5' in o['title'].replace(' ', '')]
        assert (is_ == 'none') == (not mine) and (is_ == 'found') == bool(sure), (is_, got, mine); self.count[is_ if is_ in self.count else 'said'] += 1
        adapter = types.SimpleNamespace(name='T', quote=lambda o: self.now(w), pay=lambda *a: self.pay(w, *a), look=self.asked); c = C.Checkout(adapter, self.orders(), 't%d' % w, self.clock, self.steady)
        try: card = self.orders().card(q, way == 'hand', [got['words'] if is_ == 'found' else got] if is_ != 'none' else [])
        except C.Unsettled as e:
            self.count['blocked'] += 1
            if self.rnd.random() < .3 and not any(o['key'] and o['key'] == e.row.get('key') for o in self.shop.orders): self.orders().release(e.name, self.clock()); self.windows = [None if v and v.h and v.h.name == e.name else v for v in self.windows]   # who says that it did not go through does not press there any more
            return
        made = [o for o in self.shop.orders if o['by'] == 'denbox']; text = ' '.join(card['flags'])
        for o in made: assert '%.2f USD' % (o['total'] / 100) in text, ('an earlier order is not on the card', o, card['flags'], self.log[-9:])
        self.windows[w] = types.SimpleNamespace(way=way, q=q, card=card, c=c, at=self.shop.real, yes=None, there=len(self.shop.orders), known=S.numbers(self.shop.list()) if self.rnd.random() < .85 else None, h=None, new=None)
    def now(self, w): return self.windows[w].q
    def asked(self, key): o = next((o for o in self.shop.orders if o['key'] == key), None); return dict(state='captured', key=key, total='%.2f USD' % (o['total'] / 100), reference='PAY-' + o['number']) if o else {}
    def unseen(self, v): return [o for o in self.shop.orders if o['by'] == 'denbox' and '%.2f USD' % (o['total'] / 100) not in ' '.join(v.card['flags'])]   # an order that stood there as not settled was seen too
    def pay(self, w, q, method, key):
        v = self.windows[w]; assert not self.unseen(v), ('an order came after the card, and it went out all the same', self.log[-9:]); assert self.steady() - v.yes < C.FRESH, 'the yes was over'
        how = self.rnd.choice(('', '', 'lost', 'declined', 'never')); self.count['sent'] += 1
        if how == 'declined': return dict(state='declined', key=key)
        if how != 'never': self.shop.make(q.lines[0][0], q.total, key, 'denbox')
        if how: raise TimeoutError
        return self.asked(key)

    def yes(self, w):
        v = self.windows[w]
        if v is None or v.yes is not None: return
        v.yes = self.steady()
        if v.way == 'till': v.grant = v.c.allow(v.q, 'pm', 1, v.card)
        else: v.tab = dict(url='https://%s/checkout' % v.q.host, text='Checkout'); v.h = C.Handoff(v.q, self.orders(), lambda: dict(url=v.tab['url'], private=False), lambda: dict(v.tab, controls=v.tab.get('controls', ()), private=False), self.clock, v.known, seen=v.card['seen'], steady=self.steady)
    def go(self, w):
        v = self.windows[w]
        if v is None or v.yes is None or v.h and v.h.state != 'reviewed': return
        try: v.c.pay(v.grant, 1) if v.way == 'till' else v.h.begin(v.q)
        except C.Changed: self.count['void'] += 1
        except C.Unsettled: self.count['blocked'] += 1
        except C.No as e: self.count['late'] += 'too long' in str(e)
        else:
            if v.way == 'hand': assert not self.unseen(v) and self.steady() - v.yes < C.FRESH, self.log[-9:]; self.count['sent'] += 1; return
        self.windows[w] = None
    def press(self, w):
        """The person presses the button of the shop."""
        v = self.windows[w]
        if v and v.h and v.h.state in ('yours', 'unclear') and not v.new: assert not self.unseen(v), self.log[-9:]; v.new = self.shop.make(v.q.lines[0][0], v.q.total, '', 'denbox')
    def look(self, w):
        """“I am done”, with any page of the shop open."""
        v = self.windows[w]
        if not v or not v.h or v.h.state not in ('yours', 'unclear'): return
        o = self.rnd.choice([v.new, *self.shop.orders] if v.new else self.shop.orders); alike = dict(o, total=v.q.total, title=v.q.lines[0][0]) if o in self.shop.orders[:v.there] and self.rnd.random() < .6 else o   # an order from before can be for the same thing over the same amount
        show = self.rnd.choice(('thanks', 'detail', 'list')); v.tab.update(title='Your orders | M' if show == 'list' and self.rnd.random() < .5 else 'M', text=self.shop.list() if show == 'list' else getattr(self.shop, show)(alike)); out = v.h.look(True)
        if out['state'] == 'confirmed':
            assert show != 'list' and v.new and o is v.new, ('an order from before was taken for the new one', o, v.new, show, self.log[-9:]); self.count['confirmed'] += 1; self.windows[w] = None
        elif v.new and o is v.new and show != 'list' and v.known is not None: raise AssertionError(('the new order was not recognised', out, o, v.tab))
    def leave(self, w):
        v = self.windows[w]
        if v and v.h and v.h.state in ('yours', 'unclear'): v.h.stop(unpaid=self.rnd.random() < .5)   # people err: the order can be there all the same
        self.windows[w] = None
    def restart(self, w): self.windows = [None] * 2
    def ask(self, w): C.Checkout(types.SimpleNamespace(name='T', look=self.asked), self.orders(), 'x', self.clock).look()
    def time(self, w): self.shop.real += self.rnd.choice((5, 30, 130, 7200, 90000))
    def back(self, w): self.wall = self.rnd.choice((0, -3600, -86400, 50))
    def outside(self, w):
        if self.rnd.random() < .3: self.shop.make(self.rnd.choice(OTHERS), self.money())

    def run(self, steps=45):
        for _ in range(steps):
            f = self.rnd.choices(('draw', 'yes', 'go', 'press', 'look', 'leave', 'restart', 'ask', 'time', 'back', 'outside'), (6, 7, 9, 5, 6, 2, 1, 2, 2, 2, 1))[0]; w = self.rnd.randrange(2); self.log.append((f, w)); getattr(self, f)(w)
        rows = C.Orders(self.path).all(); keys = {r.get('key') for r in rows.values()}
        assert all(o['key'] in keys for o in self.shop.orders if o['key']), 'an order went out and was not written down'


if __name__ == '__main__':
    total = {}
    with tempfile.TemporaryDirectory() as t:
        for seed in range(int(sys.argv[1]) if sys.argv[1:] else 400):
            w = Walk(seed, pathlib.Path(t))
            try: w.run()
            except BaseException: print('walk', seed, w.log[-12:]); raise
            for k, v in w.count.items(): total[k] = total.get(k, 0) + v
    assert all(total.values()), total; print('PASS the same thing is not ordered twice unawares: %d walks' % (seed + 1), total)
