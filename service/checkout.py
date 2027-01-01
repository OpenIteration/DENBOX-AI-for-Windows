"""One order, paid at most once (docs/CHAT_AGENT.md, “Paying”). Shared by all systems. No payment provider is joined to it in the app: ADAPTERS is empty, so DENBOX itself never pays, and the person does it on the
shop's own page (Handoff). Checkout is the part that an adapter would have to go through; tests/test_checkout.py and tests/test_order.py hold it against made-up tills.

A total counts only as whole minor units of a known currency, with everything that belongs to it. A yes is for exactly one such quote, one way to pay and one order, for a short time and once; it is void as
soon as anything changes, and then the change is said in words. The order is written down before anything is sent. After that DENBOX only asks what became of it, and never sends it again: not after a lost
answer, a crash, a second click or a restart, and not under another order number while the first is open. “Paid” is said only after a record of the provider or the shop.
Every earlier order that is, or can be, for the same thing stands on the card that the person agrees to (Orders.card), whatever the shop calls the thing. One that comes after the card was drawn makes the yes void."""
import contextlib, dataclasses, datetime, functools, hashlib, json, os, pathlib, re, runpy, secrets, sys, tempfile, threading, time, unicodedata, urllib.parse

_of = lambda name: runpy.run_path(str(pathlib.Path(__file__).resolve().with_name(name)))
E, _card, L = _of('evidence.py'), _of('folder.py')['card'], _of('ledger.py')
said, moneys = E['said'], E['moneys']
ADAPTERS = {}      # name: a class with quote(order), pay(quote, method, key), look(key), and if the shop shows its orders record(order). None is in the app
FRESH = 120        # seconds that a yes is good for
LATE = 'Your yes was too long ago. Look at the order once more.'
UNITS = dict(USD=2, EUR=2, GBP=2, CHF=2, CAD=2, AUD=2, NZD=2, SEK=2, NOK=2, DKK=2, PLN=2, CZK=2, INR=2, JPY=0, KRW=0, CLP=0, ISK=0, KWD=3, BHD=3, OMR=3, JOD=3, TND=3)   # ISO 4217: digits after the point
ENDS = ('authorized', 'captured', 'declined', 'cancelled')   # what a provider can be sure of
OPEN = ('pending', 'unknown')
HAD = ('authorized', 'captured', 'ordered')   # there is an order. ordered: the shop confirms it and does not say that it is paid
SAYS = dict(captured='Paid', authorized='The amount is reserved, and not charged yet', declined='The payment was declined. Nothing was charged', cancelled='The payment was cancelled. Nothing was charged',
            pending='The payment is still being worked on', unknown='I couldn’t confirm whether you were charged. I won’t retry', ordered='The shop confirms your order')
EXTRAS = dict(subscription=('Subscription', 'It starts a subscription: %s.'), membership=('Paid membership', 'It signs you up for a paid membership: %s.'), warranty=('Warranty', 'A warranty is in it: %s.'), recurring=('Comes again', 'It is charged again later: %s.'), fee=('Fee', ''))
UNREAD = 'The record of earlier orders cannot be read, so nothing is paid: it could be the second time.'
DOUBT = 'I can’t tell whether this was already paid. A part of my record of orders is damaged or missing.'
UNKEPT = 'The order could not be written down on this computer, so nothing was paid.'
AGAIN = ('subscription', 'membership', 'recurring')   # these must say what they cost later
ADDRESS = re.compile(r'\d{4}|\b\d+\s?[a-z]?\s+(?:[^\W\d]+\.?\s+){1,4}(?:street|st|road|rd|avenue|ave|lane|ln|drive|dr|boulevard|blvd|way|court|ct|place|pl|square|sq)\b|(?:straße|strasse|str\.|weg|platz|allee|gasse)\s*\d', re.I)


class No(Exception):
    """Not paid, and nothing was sent. The words are for the person."""


class Doubt(No):
    """The records of orders do not agree, or one cannot be read. Nothing is paid before the person has looked and says so for this very order: Orders.settle()."""


class Unsettled(No):
    """An earlier order of the same things is open, so there is no second one. name, row: which one, in Orders."""
    def __init__(self, says, name, row): super().__init__(says); self.name, self.row = name, row


class Changed(No):
    """The offer is another one now. `quote`: the new one, to be looked at. `what`: every change in words."""
    def __init__(self, says, quote=None, what=()): super().__init__(says); self.quote, self.what = quote, list(what)


def steady():
    """Seconds that only go forward: nobody can set them back, and they go on while the computer sleeps (time.monotonic stands still then on a Mac and on Linux)."""
    if sys.platform == 'win32': return time.monotonic()
    return time.clock_gettime(time.CLOCK_MONOTONIC_RAW if sys.platform == 'darwin' else time.CLOCK_BOOTTIME)


def date(iso):
    d = datetime.date.fromisoformat(iso); return '%s, %s %d, %d' % (d.strftime('%A'), d.strftime('%B'), d.day, d.year)


@dataclasses.dataclass(frozen=True)
class Quote:
    """lines: ((name, how many, price of one), …). extras: ((kind of EXTRAS, name, what it costs now, what it costs later in words), …). delivery: what bringing it costs. method and destination: short labels, never
    a card number or an address. promise and by: the words of the shop and the last day in them, as 2027-01-01. member: what a discount rests on. What the shop does not say stays '' and is shown as not said."""
    order: str; merchant: str; host: str; recipient: str; lines: tuple; currency: str; tax: int; delivery: int; tip: int; total: int; handover: str; cancel: str; recurring: str; until: float
    method: str = ''; destination: str = ''; promise: str = ''; by: str = ''; returns: str = ''; member: str = ''; extras: tuple = ()

    def __post_init__(self):
        words = ('order', 'merchant', 'host', 'recipient', 'handover', 'cancel'); more = ('recurring', 'method', 'destination', 'promise', 'by', 'returns', 'member')
        if any(not isinstance(getattr(self, k), str) or not getattr(self, k).strip() for k in words) or any(not isinstance(getattr(self, k), str) for k in more): raise No('The offer is not complete, so it cannot be paid here.')
        if self.currency not in UNITS: raise No('DENBOX does not know the currency of this offer.')
        if type(self.extras) is not tuple or any(type(x) is not tuple or len(x) != 4 or x[0] not in EXTRAS or not isinstance(x[1], str) or not x[1].strip() or not isinstance(x[3], str) or x[0] in AGAIN and not x[3].strip() for x in self.extras): raise No('The offer does not say completely what else it adds.')
        whole = [self.tax, self.delivery, self.tip, self.total, *(x for l in self.lines for x in (l[1], l[2])), *(x[2] for x in self.extras)]
        if not self.lines or any(type(x) is not int or x < 0 for x in whole) or any(l[1] < 1 for l in self.lines) or self.total <= 0: raise No('The amounts of this offer are not complete.')
        if sum(n * each for _, n, each in self.lines) + sum(x[2] for x in self.extras) + self.tax + self.delivery + self.tip != self.total: raise No('The parts of this offer do not add up to its total.')
        texts = [getattr(self, k) for k in (*words, *more)] + [l[0] for l in self.lines] + [t for x in self.extras for t in (x[1], x[3])]
        if any(not isinstance(t, str) or len(t) > 300 or any(unicodedata.category(c) in ('Cc', 'Cf', 'Cs', 'Zl', 'Zp') for c in t) for t in texts) or max(len(self.merchant), len(self.recipient), len(self.method), len(self.destination)) > 80: raise No('The words of this offer cannot be shown safely.')   # marks that hide or turn text round
        if re.search(r'\d{5}', re.sub(r'\D', '', self.method)): raise No('DENBOX takes only the last four digits of a card.')
        if ADDRESS.search(self.destination): raise No('Only a short name of the place belongs here, not the address.')
        if self.by:
            try: assert re.fullmatch(r'\d{4}-\d\d-\d\d', self.by); date(self.by)
            except Exception: raise No('The delivery date of this offer cannot be read.')

    @classmethod
    def of(cls, kept):
        """The same quote again after dataclasses.asdict and JSON."""
        deep = lambda v: tuple(map(deep, v)) if isinstance(v, (list, tuple)) else v; return cls(**{k: deep(v) for k, v in kept.items()})

    def money(self, n):
        d = UNITS[self.currency]; t = str(n).rjust(d + 1, '0'); return '%s %s' % (t if not d else t[:-d] + '.' + t[-d:], self.currency)

    def said(self, n): return said((self.currency, n))   # as people write it: $284.60

    def digest(self): return hashlib.sha256(json.dumps({k: v for k, v in dataclasses.asdict(self).items() if k != 'until'}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    def basket(self):
        """One mark for each thing in it, without the order number, the shop and the price. Whether two orders are for the same thing is decided by kin(), from the names."""
        return sorted({hashlib.sha256(_bare(l[0]).encode()).hexdigest()[:32] for l in self.lines})

    def arrives(self): return ' · '.join(filter(None, (self.promise, 'by ' + date(self.by) if self.by else ''))) or 'The shop does not say when'

    def shown(self):
        """What the person sees before a yes: all of it."""
        m = self.said
        return [*(('%s%s' % (name, ' × %d' % n if n > 1 else ''), m(n * each)) for name, n, each in self.lines), *(('%s: %s' % (EXTRAS[k][0], name), ', '.join(filter(None, (m(now) + ' now' if now or not later else '', later)))) for k, name, now, later in self.extras),
                ('Tax', m(self.tax)), ('Shipping', m(self.delivery)), *([('Tip', m(self.tip))] if self.tip else []), ('Total', '%s (%s)' % (m(self.total), self.currency)), ('Shop', '%s (%s)' % (self.merchant, self.host)), *([('Paid to', self.recipient)] if self.recipient != self.merchant else []),
                ('Paid with', self.method or 'Not said'), ('Goes to', self.destination or 'Not said'), ('Arrives', self.arrives()), ('Handed over', self.handover), ('Returns', self.returns or 'The shop does not say'), ('Can be cancelled', self.cancel),
                *([('The discount rests on', self.member)] if self.member else []), *([('Comes again', self.recurring)] if self.recurring else [])]


_plus = lambda t: re.sub(r'(?<=\w)\+(?![\w+])', ' Plus', t)   # “S24+” is another thing than “S24”
_bare = lambda t: re.sub(r'[\W_]+', '', _plus(unicodedata.normalize('NFKC', t)).casefold())


_mark = lambda n: hashlib.sha256(_bare(str(n)).encode()).hexdigest()[:16]   # of the number of an order: it can be known again, and not read
_seen = lambda k, r: _mark('|'.join(map(str, (r.get('host'), r.get('order'), r.get('at'), r.get('key') or (k if not r.get('at') else '')))))   # which try it was, also when its row gets another name or another state
_no = lambda r: r.get('number') or 'without a number' if r.get('way') == 'hand' else r.get('order', 'without a number')   # our own name for a cart says nothing to a person


def earlier(r, how):
    """One earlier order as a sentence on the card."""
    what = 'order %s at %s, %s' % (_no(r), r.get('host', 'a shop'), r['total']); names = ', '.join('“%s”' % n for n in (r.get('things') or ())[:3]); day = ', on ' + date(datetime.date.fromtimestamp(r['at']).isoformat()) if r.get('at') else ''
    if r['state'] in HAD: return ('You ordered the same thing before: %s%s%s.' if how == 'same' else 'You ordered something before that can be the same: %s%s%s.') % (what, day, ', ' + names if names else '')
    if r['state'] == 'cancelled': return 'You began this order before and told me that you did not order: %s%s%s. I could not confirm that.' % (what, day, ', ' + names if names else '')
    return 'An earlier order %s is not settled: %s%s%s.%s' % ('for the same thing' if how == 'same' else 'that can be for the same thing', what, day, ', ' + names if names else '', ' You told me that it did not go through. Nothing proves that: if it did, you pay twice.' if r.get('released') else '')


def review(q, hand=False):
    """The card in the message: dict(title, rows, flags, note, yes, no, digest). hand: only the shop itself can take the money, so the button leads to its page and names no payment."""
    if not isinstance(q, Quote): raise No('The offer is not complete, so it cannot be paid here.')
    if not q.method: raise No('It is not known how this order is paid, so I cannot ask you for a yes.')
    if not q.destination: raise No('It is not known where this order goes, so I cannot ask you for a yes.')
    flags = [EXTRAS[k][1] % ', '.join(filter(None, (name, q.said(now) + ' now' if now else '', later))) for k, name, now, later in q.extras if EXTRAS[k][1]] + (['It is charged again later: %s.' % q.recurring.rstrip('.')] if q.recurring else [])
    flags += ['The shop does not say %s.' % ' and '.join(filter(None, ('when it arrives' if not (q.promise or q.by) else '', 'how it can be sent back' if not q.returns else '')))] if not (q.promise or q.by) or not q.returns else []
    return dict(title='Check this order', rows=[list(r) for r in q.shown()], flags=flags, digest=q.digest(), no='Not now', yes='Go to the checkout page of %s' % q.host if hand else 'Pay %s to %s' % (q.said(q.total), q.recipient),
                note='Nothing is ordered yet. The checkout page of the shop is open in the tab that you share, and you pay there yourself. I never press the button that pays.' if hand else 'Nothing is paid before you press the button. Your yes is for exactly this order, for %d minutes. If anything in it changes, I ask again.' % (FRESH // 60))


def changes(a, b):
    """What is different between two quotes, one sentence for each thing."""
    out, m = [], lambda q, n: q.said(n)
    def went(what, x, y): out.append('%s went from %s to %s.' % (what, x, y))
    def words(what, x, y): out.append('%s was “%s” and is “%s” now.' % (what, x, y) if x and y else '%s is new: “%s”.' % (what, y) if y else '%s is gone. It was “%s”.' % (what, x))
    if (a.total, a.currency) != (b.total, b.currency): went('The total', m(a, a.total), m(b, b.total))
    old, new = {}, {}
    for q, side in ((a, old), (b, new)):
        for name, n, each in q.lines: side.setdefault(name, []).append((n, each))
    for name in dict.fromkeys([*old, *new]):
        x, y = old.get(name), new.get(name)
        if not y: out.append('“%s” is not in the order any more.' % name)
        elif not x: out.append('“%s” is new in the order, for %s.' % (name, m(b, sum(n * e for n, e in y))))
        elif x != y:
            if sum(n for n, _ in x) != sum(n for n, _ in y): out.append('The order has %d of “%s” now, not %d.' % (sum(n for n, _ in y), name, sum(n for n, _ in x)))
            if [e for _, e in x] != [e for _, e in y]: went('The price of “%s”' % name, m(a, x[0][1]), m(b, y[0][1]))
    out.sort(key=lambda s: not s.startswith('The total'))
    for k, what in (('tax', 'The tax'), ('delivery', 'Shipping'), ('tip', 'The tip')):
        if getattr(a, k) != getattr(b, k): went(what, m(a, getattr(a, k)), m(b, getattr(b, k)))
    for x in b.extras:
        if x not in a.extras: out.append('New in the order: %s, %s.' % (EXTRAS[x[0]][0].lower(), ', '.join(filter(None, (x[1], m(b, x[2]) + ' now' if x[2] else '', x[3])))))
    for x in a.extras:
        if x not in b.extras: out.append('Not in the order any more as it was: %s, %s.' % (EXTRAS[x[0]][0].lower(), ', '.join(filter(None, (x[1], x[3])))))
    for k, what in (('merchant', 'The shop'), ('host', 'The site of the shop'), ('recipient', 'Who gets the money'), ('method', 'The way to pay'), ('destination', 'Where it goes'), ('promise', 'The delivery promise'), ('handover', 'The handover'), ('returns', 'What the shop says about returns'), ('cancel', 'What the shop says about cancelling'), ('member', 'What the discount rests on'), ('recurring', 'What is charged again later'), ('order', 'The order number')):
        if getattr(a, k) != getattr(b, k): words(what, getattr(a, k), getattr(b, k))
    if a.by != b.by: out.append('The delivery date went from %s to %s.' % (date(a.by), date(b.by)) if a.by and b.by else 'The delivery date is %s.' % ('new: ' + date(b.by) if b.by else 'gone. It was ' + date(a.by)))
    return out or ([] if a.digest() == b.digest() else ['Something in the order has changed.'])


class Orders:
    """orders.json: which order was sent or handed over, for which things, and under which key. No card, no address and no name of a person. Written before anything is sent, and never by two at a time, also not by two programs.
    What became of it is not in here: that says the ledger (ledger.py), under the id in `led`. `how` is only what the shop or the provider called it, and it counts as far as the ledger bears it out."""
    def __init__(self, path, ledger=None): self.path, self.lock, self.deep = pathlib.Path(path), threading.RLock(), 0; self.ledger = ledger or L['Ledger'](self.path.with_name(self.path.stem.replace('orders', 'ledger') + '.jsonl'))

    def rows(self):
        try: v = json.loads(self.path.read_text()); assert isinstance(v, dict) and all(isinstance(x, dict) and (x.pop('sum', None) == self.mark(k, x) if x.get('led') else x['state'] in ENDS + OPEN + HAD) for k, x in v.items()); return v
        except FileNotFoundError: return {}
        except Exception: raise No(UNREAD)

    def mark(self, name, x): return L['digest']([name, x])[:24]   # of a row with its name, so that a changed one is seen

    def all(self):
        """The orders with their state as the ledger has it. One that never went out is none."""
        v = self.rows()
        if any(not x.get('led') for x in v.values()): v = self.adopt()
        try: led = {r['id']: r for r in self.ledger.all()} if v else {}
        except L['Refused']: raise No(UNREAD)
        return {k: dict(x, state=s) for k, x in v.items() if (s := self.state(x, r := led.get(x['led']), led.get((r or {}).get('pair'))))}

    def state(self, row, r, pay=None):
        """The word for a row that the rest of the program uses. '': nothing went out. r, pay: the order and its payment in the ledger. It is paid only when the payment itself is proven."""
        how = row.get('how') or ''
        if not r: return 'unknown'   # its part of the ledger is gone
        s, word = r['state'], r['word']
        if s in ('proposed', 'awaiting', 'authorized'): return ''
        if s == 'confirmed': return 'captured' if pay and pay['state'] == 'confirmed' else 'authorized' if how == 'authorized' else 'ordered'
        if s in ('failed', 'cancelled'): return how if how in ('declined', 'cancelled') else 'declined' if s == 'failed' else 'cancelled' if r['proof'] else ''
        if s in L['LIVE'] or how == 'pending': return 'pending'
        return how if word == 'yes' and how in HAD or word == 'no' and how == 'cancelled' else 'unknown'   # what the person says, and the sentences about it say so

    def adopt(self):
        """Rows from before the ledger. Only what the shop or a provider had confirmed with a number is proven; the rest is unknown."""
        with self.alone():
            v = self.rows()
            for k, x in v.items():
                if x.get('led'): continue
                s = x.pop('state'); hand, proven = x.get('way') == 'hand', s in HAD and x.get('reference') and x.get('word') != 'you'; word = 'yes' if s in HAD and not proven else 'no' if x.get('released') or s == 'cancelled' and hand else ''
                x.update(how=s, led=self.ledger.adopt('order', self.title(x), x.get('digest') if re.fullmatch('[0-9a-f]{16,64}', str(x.get('digest'))) else L['digest'](k), 'confirmed' if proven else 'failed' if s in ('declined', 'cancelled') and not hand else 'unknown', x.get('room'), x.get('at'), word, self.sum(x), 'confirmed' if proven and s == 'captured' else 'failed' if s in ('declined', 'cancelled') and not hand else '')); self.write(v)
            return v

    def print(self):
        try: return hashlib.sha256(self.path.read_bytes()).hexdigest()[:24]
        except FileNotFoundError: return ''

    def whole(self):
        """Whether this file is the one that the ledger noted last, or the one before it, if the program ended between both."""
        noted = self.ledger.papers(); return not noted or self.print() in noted

    def gaps(self):
        try:
            with self.alone(): return self._gaps()
        except (No, OSError, L['Refused']): return True

    def _gaps(self):
        """Whether something shows that an order is missing: the ledger is damaged, this file names an order that the ledger does not have as sent, or the ledger has one that is not in here."""
        try: v = self.rows()
        except No: return True
        try: bad = self.ledger.damaged(); led = {r['id']: r for r in self.ledger.all()}
        except L['Refused']: return True
        if bad or not self.whole() or not all(self.ledger.holds(x['went']) for x in v.values() if isinstance(x.get('went'), str)): return True
        if any(x.get('led') and (x['led'] not in led or x.get('went') and led[x['led']]['state'] in L['BEFORE']) for x in v.values()): return True
        mine = {x.get('led') for x in v.values()}; return any(r['kind'] == 'order' and r['went'] and i not in mine for i, r in led.items())

    def sure(self, q):
        """Stops while an order can be missing in the records, unless the person has looked and said that just this one was not made."""
        if self.gaps() and not self.ledger.fits(q.digest()): raise Doubt(DOUBT)

    def settle(self, q, receipt):
        """The person has looked at the shop or at their bank: this order was not made. A file that cannot be read is put aside and not thrown away. That something is missing stays written down, so another order is asked about again."""
        with self.alone():
            try: self.rows()
            except No:
                for n in range(1, 1000):
                    if not (to := self.path.with_name('%s.damaged-%d.json' % (self.path.stem, n))).exists(): break
                try: self.ledger.doubt(); os.replace(self.path, to)
                except (OSError, L['Refused']): raise No(UNKEPT)
            try: self.ledger.settle(q.digest(), receipt)
            except L['Refused'] as e: raise No(str(e))

    def title(self, x): return '%s at %s' % (', '.join((x.get('things') or ['an order'])[:2])[:110], x.get('host') or 'a shop')

    def sum(self, x): return '%s to %s' % (x.get('total') or 'The payment', x.get('host') or 'a shop')   # the name of the payment

    @contextlib.contextmanager
    def alone(self):
        """Only one at a time, here and in other programs. The system lets go of it when a program ends in any way."""
        with self.lock:
            if self.deep:   # it is this thread that has it
                yield; return
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            try: f = open(self.path.with_name(self.path.name + '.lock'), 'a+b')
            except OSError: raise No(UNKEPT)
            with f:
                try: import fcntl
                except ImportError: import msvcrt; f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
                else: fcntl.flock(f, fcntl.LOCK_EX)
                self.deep = 1
                try: yield
                finally: self.deep = 0

    def put(self, name, **what):
        """Details of an order. Its state is no detail: end()."""
        with self.alone():
            v = self.all(); old = v.get(name) or {}
            if 'state' in what and old: raise ValueError('The ledger says what became of an order.')
            v[name] = dict(old, **what); self.write(v); return self.one(name)

    def end(self, name, how, proof=None, word='', **what):
        """What became of an order that went out. how: one of ENDS, OPEN and HAD. proof: of ledger.proof; without one it stays unknown. word: what the person says, 'yes' or 'no'."""
        with self.alone():
            self.put(name, how=how, **what); g = self.ledger; r = self.of(name); pay = r and g.of(r['pair']); both = [x for x in (r, pay) if x]; WENT, LIVE = L['WENT'], L['LIVE']
            try:
                if proof and how in HAD:   # that there is an order says nothing about the money
                    if r and r['state'] in WENT + ('failed',): g.confirm(r['id'], proof)
                    if pay and how == 'captured' and pay['state'] in WENT + ('failed',): g.confirm(pay['id'], proof)
                    elif pay and how == 'authorized' and pay['state'] == 'executing': g.submit(pay['id'])   # it is reserved, and will be charged later
                    elif pay and pay['state'] in LIVE and (how, pay['state']) != ('authorized', 'submitted'): g.lose(pay['id'])
                elif proof and how in ('declined', 'cancelled'): [g.fail(x['id'], proof) if x['state'] in WENT else g.undo(x['id'], proof) if x['state'] == 'confirmed' else None for x in both]
                else:
                    if how == 'pending' and r and r['state'] == 'executing': g.submit(r['id'])
                    elif r and r['state'] in LIVE and not (how == 'pending' and r['state'] == 'submitted'): g.lose(r['id'])
                    if word and r and r['state'] in WENT: g.word(r['id'], word)
            except L['Unwritten'] as e: raise OSError(str(e)) from e
            return self.one(name)

    def of(self, name): return self.ledger.of((self.rows().get(name) or {}).get('led'))

    def one(self, name):
        """One order as all() has it. If a part of the records is gone meanwhile, nobody knows what became of it."""
        r = self.all().get(name) or dict(self.rows().get(name) or {}, state='unknown'); return r if r.get('order') is not None else dict(dict(order=name.split('|')[1] if '|' in name else '', host=name.split('|')[0], total='an unknown amount', key='', at=0, things=[]), **r)

    def looks(self, name, on=True):
        """on: the program looks now for the proof of what became of an order. Otherwise it has looked, and what is still not proven is unknown. A disk that takes nothing changes no answer: then no proof counts either."""
        with self.alone(), contextlib.suppress(L['Refused']):
            r = self.of(name)
            for x in filter(None, (r, r and self.ledger.of(r['pair']))):
                s = (self.ledger.of(x['id']) or x)['state']   # the payment may have gone the same step with its order
                if on and s in ('executing', 'submitted', 'unknown'): self.ledger.verify(x['id'])
                elif not on and s == 'verifying': self.ledger.lose(x['id'])

    def write(self, v):
        v = {k: {a: b for a, b in x.items() if a != 'state' or not x.get('led')} for k, x in v.items()}; v = {k: dict(x, sum=self.mark(k, json.loads(json.dumps(x)))) if x.get('led') else x for k, x in v.items()}
        data = json.dumps(v).encode()
        try:
            if not self.whole(): self.ledger.doubt()   # somebody else's file, or an older one: that stays known
            self.ledger.papers(hashlib.sha256(data).hexdigest()[:24], self.print())
        except L['Refused'] as e: raise OSError(str(e)) from e
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix='.orders-')
        try:
            with open(fd, 'wb') as f: f.write(data); f.flush(); os.fsync(f.fileno())
            for n in range(20):
                try: os.replace(tmp, self.path); break
                except PermissionError:   # Windows, while somebody reads it
                    if n == 19: raise
                    time.sleep(.02)
        except BaseException:
            pathlib.Path(tmp).unlink(missing_ok=True); raise

    def shown(self, q, hand=False, room=None, task=None):
        """The order stands before the person now, exactly as its digest says. Returns the id in the ledger, or '' if that cannot be written: then begin() starts one of its own."""
        try: led = self.ledger.propose('order', self.title(dict(things=[l[0] for l in q.lines], host=q.host)), q.digest(), room, task, self.sum(dict(total=q.said(q.total), host=q.host))); self.ledger.show(led, q.digest()); return led
        except L['Refused']: return ''

    def drop(self, led):
        """The review is gone without a yes that was used."""
        with contextlib.suppress(L['Refused']):
            if led and (r := self.ledger.of(led)) and r['state'] in ('proposed', 'awaiting', 'authorized'): self.ledger.cancel(led)

    def identifier(self, q):
        """The identifier of exactly this order, made at the press of the button. Of a try that the person has looked for and not found it is the same one: a shop or a provider that knows it then takes it once, also if the person was wrong."""
        return next((r['tx'] for r in reversed(self.ledger.all()) if r['kind'] == 'order' and r['digest'] == q.digest() and r['tx'] and r['state'] in L['WENT'] and r['word'] == 'no'), '') or secrets.token_hex(16)

    def begin(self, name, q, receipt, led='', room=None, task=None, tx='', **what):
        """A new try, written down before anything goes out. receipt: the press of the button, “button:…”. led: of shown(). An earlier one that was refused keeps its own row: a late word about it can still come. Call it inside alone()."""
        v = self.all(); old = v.pop(name, None)
        if old: v['%s|%s' % (name, (old.get('led') or secrets.token_hex(4))[:8])] = old
        r = self.ledger.of(led) if led else None
        if not r or r['state'] != 'awaiting' or r['digest'] != q.digest(): led = self.shown(q, room=room, task=task)
        if not led: raise No(UNKEPT)
        tx = tx or self.identifier(q); what = dict(what, key=L['pays_tx'](tx))
        v[name] = dict(dict(led=led, how='', digest=q.digest(), basket=q.basket(), things=[l[0][:160] for l in q.lines], total=q.money(q.total), host=q.host, order=q.order, tax=q.money(q.tax), delivery=q.money(q.delivery), by=q.by,
                            **{k: '' if ADDRESS.search(re.sub(r'\b20\d\d\b', '', getattr(q, k))) else getattr(q, k)[:160] for k in ('promise', 'returns', 'cancel', 'member')}), **what)   # what the shop said then, for a question about it later (orders.py)
        try: self.write(v); self.ledger.authorize(led, receipt, q.digest(), tx=tx); self.ledger.execute(led, q.digest())
        except (OSError, L['Unwritten']): raise No(UNKEPT)
        except L['Doubt']: raise Doubt(DOUBT)
        except L['Refused'] as e: raise No(str(e))
        try: v[name]['went'] = self.ledger.head(); self.write(v)   # if the ledger does not know of it one day, this file does
        except (OSError, L['Refused']):
            with contextlib.suppress(L['Refused']): self.ledger.fail(led, L['proof']('unsent', 'not written down'))
            raise No(UNKEPT)
        return self.one(name)

    def before(self, q):
        """Earlier orders that a person has to know of before a yes: [(name, row, 'same' or 'near')], the latest last. Refused ones are not among them; one of which the person only said that it was not sent is."""
        out, mine = [], set(q.basket())
        for k, r in self.all().items():
            if r['state'] not in HAD + OPEN and not (r['state'] == 'cancelled' and r.get('way') == 'hand'): continue
            names = r.get('things'); ways = {kin(a, l[0]) for a in names for l in q.lines} if names else {'same' if mine & set(r.get('basket') or ()) else 'near'}   # a row without names is from an older version
            if ways & {'same', 'near'}: out.append((k, r, 'same' if 'same' in ways else 'near'))
        return sorted(out, key=lambda x: x[1].get('at') or 0)

    def card(self, q, hand=False, more=()):
        """review() with the earlier orders of the same things on it. seen: marks of all that stand there; only they are covered by a yes. more: sentences about orders from elsewhere, such as the list of the shop."""
        self.sure(q); rows = self.before(q); self.settled(rows); card = review(q, hand); near = [x for x in rows if x[2] == 'near']; show = [x for x in rows if x[2] == 'same'] + near[-5:]
        return dict(card, flags=[*dict.fromkeys(more), *(['A part of my record of orders is damaged or missing. You told me that you looked, and that this was not ordered. Nothing proves that: if it was, you pay twice.'] if self.gaps() else []), *(earlier(r, how) for _, r, how in show), *(['%d more of my earlier orders can be for the same thing.' % len(near[5:])] if near[5:] else []), *card['flags']], seen=[_seen(k, r) for k, r, _ in rows])

    def settled(self, rows):
        """Stops a second order for the same things while the first is not settled."""
        for k, r, how in rows:
            if how == 'same' and r['state'] in OPEN and not r.get('released'): raise Unsettled('An earlier %s for the same things is not settled yet: order %s at %s, %s. I do not go on with a second one before that is clear.' % ('order' if r.get('way') == 'hand' else 'payment', _no(r), r.get('host', 'the shop'), r['total']), k, r)

    def free(self, q, seen=()):
        """The last look before an order goes out, inside alone(). seen: of the card that the person agreed to. An earlier order that did not stand there makes the yes void."""
        self.sure(q); rows = self.before(q); self.settled(rows)
        if new := [r for k, r, _ in rows if _seen(k, r) not in seen]: r = new[-1]; raise Changed('The same things were ordered after I showed you this order: order %s at %s, %s. Nothing was paid now. Look at this order once more.' % (_no(r), r.get('host', 'a shop'), r['total']), q)

    def numbers(self, but=''):
        """The numbers that shops and providers gave to the orders in here, without the one named `but`."""
        return {str(r[k]) for n, r in self.all().items() if n != but for k in ('number', 'reference') if r.get(k)}

    def release(self, name, at):
        """After the person has looked at the shop or their bank and said that nothing was charged. The same things can be ordered again. The old order itself is never sent again, and is still asked about."""
        with self.alone():
            r = self.all().get(name)
            if not r or r['state'] not in OPEN: raise No('There is no open payment like that.')
            return self.end(name, r.get('how') or 'unknown', word='no', released=at)


class Checkout:
    """adapter: one of a provider. task: whose yes it is. method: the reference of a way to pay (folder.py), never a card."""
    def __init__(self, adapter, orders, task, clock=time.time, steady=steady):
        self.adapter, self.orders, self.task, self.clock, self.steady, self.grants, self.lock = adapter, orders, task, clock, steady, {}, threading.Lock()
        self.via, self.stops, self.sending = str(getattr(adapter, 'name', '')), 0, 0

    def quote(self, order):
        q = self.adapter.quote(order)
        if not isinstance(q, Quote): raise No('The offer is not complete, so it cannot be paid here.')
        if self.clock() >= q.until: raise No('This offer is no longer valid.')
        return q

    def review(self, q, more=()):
        """review() with what this computer knows about earlier orders of the same things."""
        more = [*more, *self.others(q)]
        try: return dict(self.orders.card(q, more=more), others=more)
        except Unsettled as e:   # first the provider is asked, by the identifier. Only what it says itself ends that try; no answer, and one that does not know it, leave it open
            if e.row.get('way') == 'hand' or e.row.get('via', '') != self.via or not self.look(): raise
            return dict(self.orders.card(q, more=more), others=more)

    def others(self, q):
        """Orders of the same things that the provider has and this computer does not know of, as sentences for the card: an older copy of all records together cannot be seen in the records. Only where the provider can be asked (alike)."""
        if not hasattr(self.adapter, 'alike'): return []
        try: rows = self.adapter.alike(q); assert isinstance(rows, list)
        except Exception: return ['I could not ask %s whether there is an order of the same things already.' % q.host]
        v = self.orders.all().values(); known = {x.get('key') for x in v} | {str(x.get('order')) for x in v}
        return ['%s has an order of the same things that my record does not have: %s, %s. If you go on, you pay for a second one.' % (q.host, r.get('order') or 'without a number', r.get('total') or 'an unknown amount') for r in rows[:5] if isinstance(r, dict) and r.get('key') not in known and str(r.get('order')) not in known]

    def allow(self, q, method, revision, card=None):
        """After the person has pressed the button below the review, and only then. The one place where a yes is made. card: the review that they saw; it has to be the one of this quote. The yes covers
        the earlier orders that stood on it and no others, so without a card it covers none."""
        if not method: raise No('There is no way to pay for this order.')
        if _card(method): raise No('DENBOX never takes a card number.')
        if card is not None and (card.get('digest') != q.digest() or card.get('yes') != review(q)['yes']): raise No('Your yes was for another order. Look at this one once more.')
        g, tx = secrets.token_hex(16), self.orders.identifier(q)
        with self.lock: self.grants = {g: dict(tx=tx, others=tuple((card or {}).get('others') or ()), order=q.order, quote=q, seen=tuple((card or {}).get('seen') or ()), led=(card or {}).get('led') or '', digest=q.digest(), method=method, revision=revision, task=self.task, until=min(self.clock() + FRESH, q.until), end=self.steady() + FRESH)}   # one yes at a time
        return g

    def cancel(self):
        """Every yes is void. True: a payment has gone out already and cannot be called back; its end is said as always."""
        with self.lock: self.grants = {}; self.stops += 1; return bool(self.sending)

    def pay(self, grant, revision):
        """Sends one order, once. Returns its record."""
        with self.lock: g, stops = self.grants.pop(grant, None), self.stops   # used up, whatever comes now
        if not g or g['task'] != self.task: raise No('There is no yes for this payment, or it was used already.')
        if g['revision'] != revision: raise No('Your yes was for an earlier state of this order. Look at it once more.')
        late = lambda: self.clock() >= g['until'] or self.steady() >= g['end']   # the clock of the computer can be set back, the other one cannot
        if late(): raise No(LATE)
        q = self.quote(g['order'])   # what it costs at this moment
        if q.digest() != g['digest']: raise Changed('The offer has changed. Nothing was paid.', q, changes(g['quote'], q))
        if late(): raise No(LATE)   # the shop took its time
        if [x for x in self.others(q) if x not in g['others']]: raise Changed('There is an order of the same things at %s that did not stand on this card. Nothing was paid now. Look at it once more.' % q.host, q)
        name = '%s|%s' % (q.host, q.order)
        with self.orders.alone():
            old = self.orders.all().get(name)
            if old and old['state'] not in ('declined', 'cancelled'): raise No('This order was sent before: %s. It is not sent again.' % re.sub(r'^(?!I )\w', lambda m: m[0].lower(), SAYS[old['state']]))
            self.orders.free(q, g['seen']); tx = g['tx']; key = L['pays_tx'](tx); led = g['led']
            with self.lock:   # a Stop is either before this line, and nothing goes out, or after it, and hears that it is too late
                if self.stops != stops: raise No('You stopped it. Nothing was paid.')
                self.sending += 1
            try: self.orders.begin(name, q, 'button:' + grant, led, tx=tx, at=self.clock(), via=self.via)
            except BaseException:
                with self.lock: self.sending -= 1
                raise
        try: r = self.adapter.pay(q, g['method'], key)
        except Exception: r = None   # sent or not: nobody here can know
        finally:
            with self.lock: self.sending -= 1
        try: self.take(name, r, key); return self.shop(name)
        except (OSError, No): return dict(order=q.order, host=q.host, total=q.money(q.total), things=[l[0] for l in q.lines], key=key, at=self.clock(), via=self.via, state='unknown')   # it went out, and its end could not be written down: open until it is asked about again

    def take(self, name, r, key=None):
        """What a provider said, as far as it can be believed: about this order, this key, this amount. What is settled is not made open again by a late or repeated word."""
        with self.orders.alone():
            row = self.orders.one(name); state = r.get('state') if isinstance(r, dict) else None
            if key and row.get('key') != key: return row   # another try has begun meanwhile
            mine = isinstance(r, dict) and r.get('key') == row['key'] and r.get('order', row.get('order')) == row.get('order')
            good = mine and state in ENDS and (state in ('declined', 'cancelled') or r.get('total') == row['total'] and number(r.get('reference')))
            if row['state'] not in OPEN and not (good and (state == 'captured' != row['state'] or (row['state'], state) == ('authorized', 'cancelled'))): return row
            if good: return self.orders.end(name, state, L['proof']('provider', json.dumps([r.get(k) for k in ('key', 'order', 'state', 'total', 'reference')], default=str)), reference=r.get('reference') or '', done=self.clock())
            return self.orders.end(name, 'pending' if state == 'pending' and mine else 'unknown')

    def heard(self, r):
        """A word of the provider that comes by itself, once, twice or late. Returns the name of the order, or None if it is about none of ours."""
        key = r.get('key') if isinstance(r, dict) else None
        name = next((k for k, x in reversed(self.orders.all().items()) if key and x.get('key') == key and x.get('via', '') == self.via), None)
        if name: self.take(name, r, key)
        return name

    def shop(self, name):
        """What the shop's own list says about this order, where it can be asked. It settles a payment only if it says that this order over this amount is paid."""
        row = self.orders.one(name)
        if not hasattr(self.adapter, 'record') or row['state'] in ('declined', 'cancelled') or row.get('number'): return row
        try: r = self.adapter.record(row['order'])
        except Exception: r = None
        good = isinstance(r, dict) and r.get('order') == row['order'] and r.get('total') == row['total'] and number(r.get('number'))
        with self.orders.alone():
            row = self.orders.one(name)
            if not good: return self.orders.put(name, number='')
            if row['state'] in OPEN + ('ordered',) and r.get('paid') is True: self.orders.looks(name); return self.orders.end(name, 'captured', L['proof']('shop', json.dumps([r['order'], r['total'], r['number'], 'paid'])), number=r['number'], reference=r['number'], done=self.clock())
            return self.orders.put(name, number=r['number'])

    def look(self):
        """After a lost answer or a restart: asks what became of open orders. It never pays."""
        out, rows = {}, self.orders.all(); last = {x.get('key'): k for k, x in rows.items()}   # a second try under the same identifier is the same transaction: the last one stands for it
        for name, row in rows.items():
            if last[row.get('key')] != name or row.get('way') == 'hand' or row.get('via', '') != self.via: continue
            if row['state'] in OPEN:
                self.orders.looks(name)
                try: r = self.adapter.look(row['key'])
                except Exception: r = None
                self.take(name, r, row['key']); out[name] = self.shop(name)
            elif row.get('number') == '' and self.clock() - row['at'] < 86400: out[name] = self.shop(name)   # paid, and the shop had not shown its order
        return out


def number(t):
    """Whether this can be the number of an order or a payment, and no card number."""
    return isinstance(t, str) and bool(re.fullmatch(r'[\w-]{4,60}', t)) and not _card(t)


def told(row):
    """For the person: what is confirmed, what is not known, and what to do."""
    s, host, hand = row['state'], row.get('host') or 'the shop', row.get('way') == 'hand'
    if s in OPEN:
        look = 'Look at the page of the shop or your bank before you try again.'
        if row.get('released'): look = 'You looked, and told me that it did not go through, so the same things can be ordered again.'
        if hand: return '%s Confirmed: I opened the checkout page of %s for you, for an order over %s. Not known: whether you paid there. %s' % ('I couldn’t confirm whether your order went through. I won’t repeat it.' if s == 'unknown' else 'This order was in your hands.', host, row['total'], row.get('saw') or look) + ('' if not row.get('saw') else ' ' + look)
        return '%s. Confirmed: I sent this payment once, over %s. Not known: whether %s took it. %s' % (SAYS[s], row['total'], host, look)
    if s == 'ordered': return 'The page of %s confirms your order: number %s, %s. %sIt does not say that you have paid. Your bank or the email of the shop shows that.' % (host, row.get('number') or 'not in my record any more', row['total'], 'You told me that this is the new one. ' if row.get('word') == 'you' else '')
    if s == 'cancelled' and hand: return 'You said that you did not pay. I did not look at the page, so I cannot confirm it. If you did press the button there, look at your orders at %s.' % host
    if s not in HAD: return SAYS[s] + '.'
    ref = row.get('reference') or row.get('number') or 'not in my record any more'   # an older copy of the file can lack it
    shop = '' if hand or 'number' not in row or row['number'] == ref else 'The shop has your order, number %s. ' % row['number'] if row['number'] else 'The shop has not shown me its own order yet. Its email should come soon. '
    return '%s: %s, number %s. %s%sTo cancel it, send it back or get money back is a decision of its own.' % (SAYS[s], row['total'], ref, shop, 'You told me that this is the new one. ' if row.get('word') == 'you' else '')


# ---- was it ordered before?
_PART = r'ear ?-?(?:pads?|cushions?|tips?|cups?|muffs?)|cushions?|pads?|foams?|cases?|covers?|pouch|sleeve|bags?|cables?|cords?|charg(?:er|ing \w+)|adapt[eo]rs?|stands?|holders?|mounts?|hooks?|docks?|skins?|stickers?|decals?|straps?|bands?|headbands?|protectors?|batter(?:y|ies)|spare|replacement|parts?|kit|remote|manual|warranty|protection plan|(?:empty |original )?box only|ohrpolster|hülle|tasche|kabel|ladegerät|halter\w*|ersatz\w*'
PART = re.compile(r'\b(?:%s)\b' % _PART, re.I)
FOR = re.compile(r'\b(?:for|fits?|fitting|compatible(?: with)?|suitable for|works with|designed for|für|passend)\b[^,;|()]{0,40}$', re.I)
WITH = re.compile(r'\b(?:with|incl(?:uding|udes|\.)?|plus|and|mit|inkl\.?|und)\b|[+&]', re.I)
OTHER = re.compile(r'(?:\+|[\s-]*(?:pro|max|plus|ultra|mini|lite|air|se|fe|ii|iii|iv|mark \w+|mk ?\w+|(?:gen(?:eration)?|version|v) ?\d|\d(?:st|nd|rd|th) gen\w*)(?!\w))', re.I)   # right behind a model it makes another one of it
CUT = re.compile(r'[,;|()–—:]|\s-\s')
NAMED = re.compile(r'(?<![\w-])(?!(?:usb|mp|bt|gen|v|bluetooth|wi-?fi)[\W_]?\d)[^\W\d_][\w-]*\d[\w-]*', re.I)   # looks like the name of a model
COLOURS = {c: k for k, cs in dict(black='black schwarz midnight', white='white weiß', silver='silver silber platinum', blue='blue blau navy', red='red rot', green='green grün', grey='grey gray grau', pink='pink rose', gold='gold', beige='beige cream', purple='purple violet').items() for c in cs.split()}
KINDS = [re.compile(r'\b(?:%s)' % x, re.I) for x in ('headphone|headset|earphone|(?:over|on)[- ]ear|kopfhörer', 'ear ?buds?|in[- ]ear|earphone|ohrhörer', 'phone|smartphone|handy', 'laptop|notebook|ultrabook', 'tv\\b|television|fernseher', 'watch|uhr\\b', 'speaker|soundbar|lautsprecher', 'kettle|wasserkocher', 'shoe|sneaker|trainer|schuh', 'monitor|display|bildschirm', 'camera|kamera', 'tablet', 'printer|drucker', 'keyboard|tastatur', 'mouse|maus\\b', 'charger|power adapter|ladegerät', 'vacuum|staubsauger', 'coffee|espresso|kaffee')]
MAKERS = re.compile(r'\b(?:acer|adidas|amazon|anker|apple|asus|audio-technica|beats|belkin|beyerdynamic|bose|braun|brother|canon|casio|de\s?longhi|dell|dyson|epson|fitbit|fujifilm|garmin|google|gopro|hisense|hp|huawei|jabra|jbl|kitchenaid|koss|lenovo|lg|logitech|makita|marshall|microsoft|miele|motorola|nike|nikon|nintendo|nothing|oneplus|panasonic|philips|puma|razer|samsung|sennheiser|sharp|shure|skullcandy|sonos|sony|tefal|ugreen|xiaomi)\b', re.I)
NOMODEL = re.compile(r'B0[A-Z0-9]{8}', re.I)   # the number of a shop for its page
OFSHOP = re.compile(r'\b(?:sku|asin|ean|upc|gtin|ref|art|artikel|item|product|part)\W{0,3}(?:no|nr|number|id|code)?\W{0,3}$', re.I)
PLAIN = set('new the and for with from von und mit für neu pack set size pair one two black white wireless bluetooth original genuine edition version series premium brand free inch case box color colour other'.split())
SIZE = re.compile(r'\b(\d+)\s?(gb|tb|ml|l|cm|inch|w|kg|g|m)\b', re.I)
CANCELLED = re.compile(r'\b(?:cancel+ed|storniert)\b|\bcancel+ation (?:complete|confirmed)', re.I)
RETURNED = re.compile(r'\b(?:returned|refunded|zurückgegeben|erstattet)\b|\brefund (?:issued|complete\w*|sent)|\breturn (?:complete\w*|received)', re.I)
NOTYET = re.compile(r"\b(?:not|never|no|n['’]t|nicht|can|cannot|could|may|must|if|until|unless|partly|partial\w*|be|\d+ of \d+|one of|some)\b", re.I)


def _model(model, end=r'(?![^\W_])(?![.,]\d)'):
    """The pattern of a model name however it is spaced: WH-1000XM5, WH1000XM5, wh 1000 xm5. Its ends are ends of the name."""
    runs = re.findall(r'[^\W\d_]+|\d+', unicodedata.normalize('NFKC', model)); sep = r'[\s\-\u2010-\u2015_/.]'
    parts = [re.escape(b) if not a else sep + ('+' if a.isdigit() and b.isdigit() else '*') + re.escape(b) for a, b in zip(['', *runs], runs)]
    return re.compile(r'(?<![^\W_])(?<!\d[.,])' + ''.join(parts) + end, re.I) if runs else None


def same(item, name):
    """Whether a line of a shop is this very thing: 'same', 'other' (another model), 'part' (something for it), or 'unsure'. item: dict(model, brand, kind, colour); only model is needed. Where a wrong 'other' or 'part'
    could hide an order, it is 'unsure'."""
    t, model = ' '.join(unicodedata.normalize('NFKC', str(name)).split()), item.get('model') or ''; m = (rx := _model(model)) and rx.search(t); brand, kind = _bare(item.get('brand') or ''), (item.get('kind') or '').casefold().rstrip('s')
    if not rx or not t: return 'unsure'
    if not m:
        part, runs = PART.search(WITH.split(t)[0]), re.findall(r'[^\W\d_]+|\d+', model); tail = ''.join(runs[-2:]) if len(runs) > 2 else ''
        if part and kind and _bare(kind) in _bare(part[0]): part = None   # a charger is what is wanted
        if _model(model, r'[^\W\d_]{1,3}(?![^\W_])').search(t): return 'unsure'   # letters more: a colour, or another model
        if tail and not part and re.search(r'(?<![^\W_])%s(?![^\W_])' % re.escape(tail), t, re.I): return 'unsure'   # “Sony XM5”: the short name of more than one thing
        if re.search(r'(?:…|\.\.\.)$', t) and (not brand or brand in _bare(t)): return 'unsure'   # cut off
        if part or _names(t) or len(runs) > 1 and runs[0].isalpha() and re.search(r'(?<![^\W_])%s[\s\-]*\d' % re.escape(runs[0]), t, re.I): return 'other'   # a part, or it names another model: iPhone 14, WH-1000XM4
        ours = bool(brand) and brand in _bare(t)
        if not ours and brand and MAKERS.search(t): return 'other'
        return 'unsure' if ours or not (brand or kind) or kind and (kind in t.casefold() or any(k.search(kind) and k.search(t) for k in KINDS)) else 'other'   # it names no model at all
    before, after = t[:m.start()], t[m.end():]
    if OTHER.match(after): return 'other'
    if re.match(r'[\s-]*xl\b', after, re.I): return 'unsure'   # a size, or a bigger model
    about = bool(kind and kind in t.casefold())   # the thing itself is named too
    if FOR.search(before): return 'part' if PART.search(before) or PART.search(after) else 'unsure'
    if p := PART.search(before): return 'unsure' if about or CUT.search(before[p.end():]) or WITH.search(before[:p.start()]) else 'part'
    if p := PART.search(head := WITH.split(after)[0]): return 'unsure' if CUT.search(head[:p.start()]) or about and not re.search(re.escape(kind) + r's?\s*$', head[:p.start()], re.I) else 'part'   # “…, case”: with it, or instead of it?
    return 'same'


def _names(t):
    """What looks like the name of a model in a title."""
    return [m[0] for m in NAMED.finditer(t) if not NOMODEL.fullmatch(m[0]) and not OFSHOP.search(t[:m.start()]) and not SIZE.fullmatch(m[0])]


def kin(a, b):
    """How two titles of shops stand to each other: 'same', 'near' (it can be the same thing, or the same in another colour or size: a person has to look at it) or 'other'."""
    a, b = (' '.join(_plus(unicodedata.normalize('NFKC', str(x))).split()) for x in (a, b))
    if _bare(a) == _bare(b): return 'same'
    ma, mb = _names(a), _names(b); here = lambda m, t: same(dict(model=m, kind='\0'), t); found = {frozenset((here(m, a), here(m, b))) for m in {*ma, *mb}}   # no kind: a title without any model is judged by its words below
    tints = [{COLOURS[c] for c in re.findall(r'[^\W\d_]+', x.casefold()) if c in COLOURS} for x in (a, b)]; sizes = [{(n, u.casefold()) for n, u in SIZE.findall(x)} for x in (a, b)]
    if frozenset(('same',)) in found: return 'near' if any(x and y and not x & y for x, y in (tints, sizes)) else 'same'
    if any('unsure' in f and 'other' not in f or f == {'part'} for f in found): return 'near'
    if ma and mb or any(f == {'same', 'part'} for f in found): return 'other'
    makers = [{m[0].casefold() for m in MAKERS.finditer(x)} for x in (a, b)]
    if makers[0] and makers[1] and not makers[0] & makers[1]: return 'other'
    words = [{w for w in re.findall(r'[^\W\d_]{3,}', x.casefold()) if w not in PLAIN and w not in COLOURS} for x in (a, b)]
    return 'near' if words[0] & words[1] or not all(words) or any(k.search(a) and k.search(b) for k in KINDS) else 'other'


def standing(words):
    """What became of an order, from the shop's own words: 'cancelled', 'returned' or 'ordered'. In doubt it was ordered."""
    for says, rx in (('cancelled', CANCELLED), ('returned', RETURNED)):
        for m in rx.finditer(str(words or '')):
            if not NOTYET.search(re.split(r'[.;!?\n]', str(words)[:m.start()])[-1]): return says
    return 'ordered'


def duplicates(history, item):
    """Whether the person has ordered this before. history: dict(complete=whether all of it was read, since='the last 3 months', orders=[dict(name or items=[names], number, date, state, colour)], empty=the words with which the page
    says that there are none, why=what could not be read). item: as in same(). Returns ('found', the order with standing, colour and words), ('none', in which orders) or ('unknown', why).
    “None” is said only of a list that was read to its end."""
    if not isinstance(history, dict) or not isinstance(history.get('orders'), list): return 'unknown', 'I could not read your orders%s, so I cannot tell whether you have one already.' % (': ' + str(history['why']).rstrip('.') if isinstance(history, dict) and history.get('why') else '')
    if not (item.get('model') or '').strip(): return 'unknown', 'I do not know the exact model, so I cannot compare it with your orders.'
    whole, hits, maybe, bad = history.get('complete') is True, [], [], 0
    for o in history['orders']:
        names = [n for n in (o.get('items') or [o.get('name')]) if isinstance(n, str) and n.strip()] if isinstance(o, dict) else []
        if not names or isinstance(o, dict) and o.get('items') and len(names) != len(o['items']): bad += 1
        for n in names:
            s = same(item, n)
            if s == 'same': hits.append((o, n)); break
            if s == 'unsure': maybe.append((o, n))
    if hits:
        rows = [dict(o, name=n, standing=standing(o.get('state'))) for o, n in hits]; rows.sort(key=lambda r: r['standing'] != 'ordered'); r = rows[0]   # one that still counts comes first
        has = list(dict.fromkeys(COLOURS[c] for c in re.findall(r'[^\W\d_]+', (r['name'] + ' ' + str(r.get('colour') or '')).casefold()) if c in COLOURS)); want = COLOURS.get((item.get('colour') or '').casefold(), (item.get('colour') or '').casefold())
        tint = '' if not want or want in has else ' It is in %s, not in %s.' % (' and '.join(has), want) if has else ' The order does not say in which colour.'
        end = dict(ordered='', cancelled=' That order was cancelled.', returned=' You sent it back or got your money back.')[r['standing']]
        rest = ' There %s of it.' % ('is 1 more order' if len(rows) == 2 else 'are %d more orders' % (len(rows) - 1)) if len(rows) > 1 else ''
        gap = '' if whole and not bad or r['standing'] == 'ordered' else ' I could not read all of your orders, so there can be a later one.'
        return 'found', dict(r, more=len(rows) - 1, colours=has, whole=whole and not bad, words='You have ordered this before: “%s”%s%s.%s%s%s%s' % (r['name'][:160], ' on ' + str(r['date']) if r.get('date') else '', ', order ' + str(r['number']) if r.get('number') else '', end, tint, rest, gap))
    if maybe: o, n = maybe[0]; return 'unknown', 'There is an order of “%s”%s. I cannot tell whether that is the same model.' % (n[:160], ' on ' + str(o['date']) if o.get('date') else '')
    if not whole or bad: return 'unknown', 'I found none in what I could read, and I could not read all of your orders%s. So there can be one.' % (': ' + str(history['why']).rstrip('.') if history.get('why') else '')
    since = history.get('since')
    if not history['orders'] and not history.get('empty'): return 'unknown', 'The page shows no order at all and does not say that there are none, so I cannot tell.'
    if not since: return 'unknown', 'I found none on this page, and it does not say how far back it goes.'
    return 'none', 'There is no order of a %s in %s that this page shows (%d order%s).' % (item['model'], since, len(history['orders']), '' if len(history['orders']) == 1 else 's')


# ---- when only the shop itself can take the money
def at(url, local=False):
    """The site of an address as one word, or ''. Only https; local: also a made-up shop on this computer, for tests."""
    try: u = urllib.parse.urlsplit(str(url)); port = u.port
    except ValueError: return ''
    host = (u.hostname or '').rstrip('.')
    if not host or '@' in u.netloc or not (u.scheme == 'https' or local and u.scheme == 'http' and host == '127.0.0.1'): return ''
    return host.removeprefix('www.') + (':%d' % port if port and port != 443 else '')


PAID = re.compile(r'(?<!postage )(?<!shipping )(?<!orders )\b(?:paid|payment (?:was |is |has been )?(?:received|successful|accepted|complete[d]?|confirmed)|(?:was|were|been|have) charged|bezahlt)\b', re.I)
PUTOFF = re.compile(r"\b(?:not|un(?:til|less|able|paid|successful\w*|confirmed|complete\w*|processed)|will|when|once|if|as soon as|before|after|within|must|should|has to|have to|needs? to|to be|due|pending|awaiting|outstanding|nicht|noch|wenn|sobald|falls|bevor|nachdem|bis|innerhalb|muss|müssen|sollte?|wird|werden|ausstehend|offen)\b|n['’]t\b", re.I)
OWED = re.compile(r"\b(?:amount|balance|payment|total|sum|invoice) (?:is |still )*(?:due|outstanding|pending|open)\b|\b(?:awaiting|waiting for) (?:your |the )?(?:payment|transfer)\b|\b(?:please|must|have to|has to|need to|needs to|to) (?:be paid|pay|transfer|settle)\b|\bpay(?:able)? (?:within|by (?:invoice|bank)|on delivery|later|the invoice)\b|\b(?:invoice|rechnung)\b[^.!?]{0,60}\b(?:paid within|bezahlen|zahlen|begleichen|fällig)\b|\b(?:bitte|muss|müssen|sollte?)\b[^.!?]{0,60}\b(?:überweis\w*|(?:be)?zahl(?:en|t|ung)|begleichen)\b|\bzahlungseingang\b|\bnoch (?:nicht bezahlt|offen)\b|\b(?:zahlung|betrag|rechnung) (?:ist |noch )*(?:offen|ausstehend|fällig)\b", re.I)   # it is still to be paid, wherever on the page that stands
LATER = re.compile(r"\b(?:invoice|rechnung|bank transfer|wire transfer|überweisung|vorkasse|prepayment|cash on delivery|pay on delivery|nachnahme)\b", re.I)   # paid only after the order
FINISH = re.compile(r"\b(?:(?:place|submit|complete|confirm|finish) (?:my |your |the )?(?:order|purchase|payment)|order and pay|confirm and pay|pay(?! ?pal)|bezahlen|zahlungspflichtig\w*|kostenpflichtig\w*|jetzt bestellen)\b", re.I)   # ends this order; “Buy now” or “Subscribe” can stand beside anything
RULE = re.compile(r"\b(?:cannot|can['’]?t|could not|no longer|not|nicht)\b[^.!?]{0,40}\b(?:cancel+ed|returned|changed|refunded|exchanged|combined|merged|modified|edited|amended|applied|redeemed|storniert|geändert|kombiniert|zusammengefasst|umgetauscht|eingelöst)\b", re.I)   # what the shop does not do with orders is no failure of this one
PLACED = re.compile(r"\border\b[^.!?]{0,40}\b(?:placed|confirmed|received|complete)\b|\b(?:thank you|thanks) for your (?:order|purchase)\b|\bwe(?:['’]ve| have)? (?:received|got|confirmed) your order\b|\bdank für (?:ihre|deine) bestellung\b|\bbestellung\b[^.!?]{0,40}\b(?:eingegangen|bestätigt)", re.I)   # a mere “thank you” can stand on every page of a shop
TOTAL = re.compile(r'(?<!sub)(?<!sub-)(?<!sub )\b(?:total(?! (?:savings?|discount|before))|amount (?:paid|charged)|you paid|gesamt\w*|summe)\b', re.I)
MONEYWORD = re.compile(r'\b(?:payment|paid|card|order|charge\w*|transaction|bank)\b', re.I)
KEPT = re.compile(r'\b(?:cancel+ed|returned|changed|refunded|exchanged)\b|\breply\b', re.I)   # “cannot be cancelled any more” is no failure of the order
AWAY = re.compile(r'\b(?:link|button|heading|image|img|menuitem|tab)\b', re.I)   # nothing can be typed into it
LABEL = re.compile(r'(?:your )?(?:order|confirmation|reference|booking)(?: ?(?:number|no\.?|id|code|#))?\s*:?', re.I)
DAY = re.compile(r'\d{4}-\d\d-\d\d|\d{1,2}-\d{1,2}-\d{2,4}')


THANKS = re.compile(r"\b(?:thank you|thanks|danke|dank für)\b|\byour order (?:was|has been|is) (?:placed|received|confirmed|complete)|\bwe(?:['’]ve| have) (?:received|got) your order\b", re.I)
LISTS = re.compile(r'\W*(?:(?:(?:your|my|all|past|previous|recent|open|view|see) )*(?:orders|purchases)(?: (?:&|and) returns)?|returns (?:&|and) orders|(?:your |my )?(?:order|purchase) history|(?:(?:meine|ihre|deine|alle) )?bestellungen|bestellhistorie|bestellübersicht)(?:\W*\(?\d+\)?)?\W*', re.I)
WHEN = re.compile(r'\b(?:placed|ordered|order date|date|purchased|bestellt|bestelldatum|delivered|shipped|dispatched|picked up|returned|refunded|completed|geliefert|versandt)\b', re.I)
DATED = re.compile(r'\b(?:\d{4}-\d\d-\d\d|\d{1,2}[./-]\d{1,2}[./-]\d{2,4}|(?:jan|feb|mar|mär|apr|may|mai|jun|jul|aug|sep|oct|okt|nov|dec|dez)[a-zä]*\.? \d{1,2}(?:st|nd|rd|th)?\b(?:,? \d{4})?|\d{1,2}(?:st|nd|rd|th|\.)? (?:of )?(?:jan|feb|mar|mär|apr|may|mai|jun|jul|aug|sep|oct|okt|nov|dec|dez)[a-zä]*\.?(?:,? \d{4})?)', re.I)


def _days(t, now):
    """Every day that the dates in a line can mean: 03/04/2026 can be two."""
    out, today = set(), now.date()
    for m in DATED.finditer(t):
        if n := re.fullmatch(r'(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})', m[0]):
            y = int(n[3]) + (2000 if len(n[3]) == 2 else 0)
            for mo, d in ((int(n[1]), int(n[2])), (int(n[2]), int(n[1]))):
                with contextlib.suppress(ValueError): out.add(datetime.date(y, mo, d))
            continue
        d = _webforms()['day'](m[0], now)[0]
        if d and not re.search(r'\d{4}', m[0]) and (d - today).days > 180: d = d - datetime.timedelta(365)   # “Nov 29” in December is the one that was
        if d: out.add(d)
    return out


def _age(lines, now):
    """'old' if the page dates its order before `now`, the day of the yes, 'new', or '' if it names no day. A day less is another time zone."""
    days = [d for n, l in enumerate(lines) if WHEN.search(l) for d in [_days(l, now) or (_days(lines[n + 1], now) if n + 1 < len(lines) and len(l) < 30 and not DATED.search(l) else set())] if d]; near = lambda d: (d - now.date()).days >= -1
    return 'old' if any(not any(map(near, d)) for d in days) else 'new' if days else ''


def says_so(rx, sentence, no=()):
    """Whether a sentence states what rx looks for as a fact: nothing before it or right with it puts it off (“once your order is confirmed”). What follows after “and” or a comma is another statement (“… and will email you when it ships”)."""
    for m in rx.finditer(sentence):
        part = sentence[:m.end()] + re.split(r',|;|\s(?:and|und|&)\s', sentence[m.end():])[0]
        if not PUTOFF.search(part) and not any(x.search(part) for x in no): return True
    return False


def confirms(text, q, known=(), title='', links=(), now=None, whole=True):
    """What a page of the shop says about this one order: dict(kind, number, total, paid). kind: 'yes', 'refused', 'unclear' (an order is confirmed, and not surely this one), 'list' (the list of orders, on which an old one stands
    like a new one) or '' (no word of any order). known: numbers of the orders that were there before the yes, or None if nobody could look; then no order is surely the new one. whole: that list was
    read to its end; else the page has to thank for the order or date it, because an older one could be among those that were not read. now: the time of the yes. title, links: of the page;
    links are names, so that a link “Your orders” is not taken for the heading of the list. Nothing else of the page is given back: an address, a name or the end of a card can stand on it."""
    W = _webforms(); lines = [l for l in (E['flat'](x) for x in str(text).split('\n')) if l]
    wrong = [l for l in lines if W['FAILED'].search(l) and not RULE.search(l)]; good = any(says_so(PLACED, s, (W['WENT'],)) for l in lines for s in re.split(r'(?<=[.!?])\s+', l))
    bad = any(MONEYWORD.search(l) and not KEPT.search(l) for l in wrong) if good else bool(wrong)
    seen = [l + ' ' + lines[n + 1] if LABEL.fullmatch(l) and n + 1 < len(lines) else l for n, l in enumerate(lines)]; own = _bare(' '.join(l[0] for l in q.lines))
    numbers = list(dict.fromkeys(m[1] for l in seen for m in W['NUMBER'].finditer(l) if re.search(r'\d', m[1]) and number(m[1]) and not DAY.fullmatch(m[1]) and _bare(m[1]) not in own)); had = {_bare(str(x)) for x in known or ()}; old = [n for n in numbers if _bare(n) in had or _mark(n) in had]; fresh = [n for n in numbers if n not in old]   # “your order: WH-1000XM5” is no number
    totals = set()
    for n, l in enumerate(lines):
        if TOTAL.search(l): totals |= {(c, v) for c, v, _ in moneys(l) or (moneys(lines[n + 1]) if n + 1 < len(lines) else [])}
    leads = {E['flat'](n).casefold() for n in links}; age = _age(lines, now or datetime.datetime.now())
    if any(LISTS.fullmatch(x) for x in re.split(r'\s[|\-–—:·]\s', E['flat'](title))) or any(LISTS.fullmatch(l) and l.casefold() not in leads for l in lines): return dict(kind='list', number='', total='', paid=False)
    if not good or bad: return dict(kind='refused' if bad and not good else 'unclear' if bad else '', number='', total='', paid=False)
    mine = q.order in fresh; pick = q.order if mine else fresh[0] if len(fresh) == 1 else ''; right = totals == {(q.currency, q.total)}
    there = ' '.join(lines).casefold(); named = all(all(w in there for w in ws) for name, *_ in q.lines if (ws := [w for w in re.findall(r'[\w-]{3,}', name.casefold()) if re.search(r'\d', w)] or [name.casefold()]))
    paid = not LATER.search(q.method or '') and not any(OWED.search(l) and not any(v == 0 for _, v, _ in moneys(l)) for l in lines) and any(says_so(PAID, s) for l in lines for s in re.split(r'(?<=[.!?])\s+', l))
    one = next(iter(totals)) if len(totals) == 1 else None
    if age == 'old': return dict(kind='', number='', total='', paid=False)
    sure = pick and right and (mine or named) and not (old and not mine); blind = not mine and (known is None or not whole and age != 'new' and not THANKS.search(' '.join(lines)))
    return dict(kind='yes' if sure and not blind else 'unclear' if fresh or not numbers else '', blind=bool(sure and blind), number=pick, total=said(one) if one else '', paid=paid)


@functools.lru_cache(1)
def _webforms(): return _of('webforms.py')   # how a page says thank you, and how it says no


class Handoff:
    """From a reviewed order to the page of the shop, where the person signs in, types the card and presses the button. Meanwhile nothing is read, and nothing that could be seen there is kept.

    where(): dict(url, private): at which site the tab is, and whether a field for a password, card or code is on it (None: cannot tell). It must bring no words of the page. read(): dict(url, text, controls, private), as
    pages.py gives it; it is called only while the tab is on the shop's own site and nothing private is there. Either may raise when the tab is gone. log(line): gets the steps and the site of the shop, nothing else.
    known: the numbers of the orders that the shop had before the yes, or None if nobody could look. whole: all of them were read. seen: of the card (Orders.card) that the person said yes to; make this right after the yes, which is good for FRESH seconds.
    maybe: (number, total, paid) of an order on the page that is right in all but one thing: nobody could compare it with the orders from before. Only the person can say that it is the new one: mine().
    States: reviewed, yours, confirmed, unclear, stopped. The record is in Orders, so a second try for the same things is stopped, also after a restart."""
    def __init__(self, q, orders, where, read, clock=time.time, known=(), log=lambda line: None, local=False, seen=(), steady=steady, whole=True, led='', room=None, task=None):
        self.task = task
        self.receipt, self.led, self.room = 'button:' + secrets.token_hex(12), led, room   # this is made because the person pressed the button
        self.q, self.orders, self.where, self.read, self.clock, self.log, self.local, self.lock = q, orders, where, read, clock, log, local, threading.RLock()
        self.maybe = None
        self.known, self.whole, self.seen, self.steady, self.end = None if known is None else tuple(map(_mark, known)), bool(whole), tuple(seen), steady, steady() + FRESH
        self.name = '%s|%s' % (q.host, q.order); row = orders.all().get(self.name) or {}
        self.state = 'yours' if row.get('way') == 'hand' and row['state'] in OPEN and row.get('digest') == q.digest() and not row.get('released') else 'reviewed'
        if self.state == 'yours' and 'knew' in row: self.known, self.whole = row['knew'], bool(row.get('whole'))   # what was there before the yes, not what is there now

    def home(self, v): return isinstance(v, dict) and at(v.get('url'), self.local) == self.q.host.casefold().removeprefix('www.')

    def begin(self, now):
        """After the person has pressed the button of review(q, hand=True). now: the order as the shop shows it at this moment. Another one is not handed over."""
        with self.lock:
            if self.state != 'reviewed': raise No('This order is in your hands already.')
            if now.digest() != self.q.digest(): raise Changed('The offer has changed. I did not hand it over.', now, changes(self.q, now))
            if self.clock() >= now.until: raise No('This offer is no longer valid.')
            if self.steady() >= self.end: raise No(LATE)
            try: there = self.home(self.where())
            except Exception: there = False
            if not there: raise No('The page that is open is not the checkout page of %s, so I did not go on.' % self.q.host)
            with self.orders.alone():
                old = self.orders.all().get(self.name)
                if old and (old['state'] in HAD or old['state'] in OPEN and not old.get('released')): raise No('This order was begun before. ' + told(old))
                self.orders.free(self.q, self.seen); self.orders.begin(self.name, self.q, self.receipt, self.led, self.room, self.task, way='hand', at=self.clock(), knew=None if self.known is None else list(self.known), whole=self.whole)
            self.state = 'yours'; self.log('Your turn on the checkout page of %s' % self.q.host); return self.now()

    def now(self, note=''):
        """What the message shows: dict(state, title, says, yes, no)."""
        q = self.q
        if self.state == 'reviewed': return dict(state='reviewed', title='Check this order', says='', yes='', no='')
        if self.state == 'yours': return dict(state='yours', title='Your turn on the checkout page of %s' % q.host, yes='I am done', no='I stopped',
            says=note or 'Sign in, choose your card and type any code there yourself. Check that the total is %s, and press the button of the shop. I do not look at the page while you do that, and DENBOX never sees your card. If the shop sends you to another site to sign in or to pay, sharing ends there, and that is right. When you are back at %s and it shows that it has your order, say so here. If the tab is not shared any more, I ask for it once more.' % (q.said(q.total), q.host))
        return dict(state=self.state, title=dict(confirmed='The shop has your order', unclear='I could not confirm your order', stopped='Stopped')[self.state], says=' '.join(filter(None, (told(self.orders.all()[self.name]), note))), yes='Look again' if self.state == 'unclear' else '', no='')

    def look(self, done=False):
        try: return self._look(done)
        finally:
            if self.state == 'unclear': self.orders.looks(self.name, False)

    def _look(self, done):
        """Looks whether the shop confirms the order. done: the person has said that they are done. Without that it looks only where a private field is surely not there, and an answer that is not clear changes nothing."""
        with self.lock:
            if self.state not in ('yours', 'unclear'): return self.now()
            self.maybe = None
            try: w = self.where()
            except Exception: w = None
            if not isinstance(w, dict) or not w.get('url'): return self.unclear('I could not look at the page any more.') if done else self.now()
            if not self.home(w): return self.now('The page is not at %s now, so I did not look at it. When the shop shows its confirmation, say it once more.' % self.q.host if done else '')
            closed = 'There is still a field for a password, a card or a code on the page, so I did not look at it. When the shop shows its confirmation, say it once more.'
            if w.get('private') or w.get('private') is None and not done: return self.now(closed if done else '')
            try: page = self.read()
            except Exception: page = None
            if not isinstance(page, dict): return self.unclear('I could not read the page any more.') if done else self.now()
            if not self.home(page): return self.now('The page went on to another site, so I did not use what was there. When the shop shows its confirmation, say it once more.' if done else '')
            W = _webforms()
            if page.get('private') or any('private:' in str(c) or W['CARD'].search(str(c)) and not (len(c) > 2 and AWAY.search(str(c[1]))) for c in page.get('controls') or ()): return self.now(closed if done else '')
            pays = [str(c[2]) for c in page.get('controls') or () if len(c) > 2 and re.search(r'\bbutton\b', str(c[1])) and W['PAYS'].search(re.sub(r'\bsubscribe\b(?! and pay)', '', str(c[2]), flags=re.I)) and not re.search(r'\bagain\b', str(c[2]), re.I)]
            if done: self.orders.looks(self.name)   # they say that they are done, so from here on the proof is looked for
            unfinished = lambda: self.now('The page still has a button that pays, so the order is not finished there. When the shop shows its confirmation, say it once more.' if done else '')
            if any(FINISH.search(n) for n in pays): return unfinished()
            knew = None if self.known is None else {*self.known, *self.orders.numbers(self.name)}   # an order that another window has made meanwhile is not this one
            links = [str(c[2]) for c in page.get('controls') or () if len(c) > 2 and re.search(r'\blink\b', str(c[1]))] + [str(l[0]) for l in page.get('links') or ()]
            got = confirms(page.get('text') or '', self.q, knew, str(page.get('title') or ''), links, datetime.datetime.fromtimestamp(self.orders.one(self.name).get('at') or self.clock()), self.whole); mine = self.orders.numbers(self.name); page = None
            if got['number'] and _bare(got['number']) in {_bare(n) for n in mine}: got = dict(kind='', number='', total='', paid=False)
            if got['kind'] == 'yes':
                self.orders.looks(self.name); self.orders.end(self.name, 'captured' if got['paid'] else 'ordered', L['proof']('shop', json.dumps([self.q.host, got], default=str)), number=got['number'], reference=got['number'], done=self.clock()); self.state = 'confirmed'
                self.log('%s confirms the order' % self.q.host); return self.now()
            if not done: return self.now()
            if pays and got['kind'] == '': return unfinished()   # “Buy now” on a page that confirms nothing: it can be the last one before paying
            if got['kind'] == 'refused': return self.now('The page of the shop says that something did not work. I cannot see whether you were charged. Read it, and go on there or stop here.')
            if got['kind'] == 'unclear' and (got['number'] or got['total']):
                over = got['total'] and got['total'] != self.q.said(self.q.total); self.maybe = (got['number'], got['total'], got['paid']) if got.get('blind') and got['number'] else None
                return self.unclear('Its page shows an order%s%s%s' % (' with the number ' + got['number'] if got['number'] else '', ' over ' + got['total'] if got['total'] else '', '. I could not read all orders that you had there before, so I cannot tell that it is the new one. Compare its number and day with your list of orders.' if got.get('blind') else ', and you had looked at %s.' % self.q.said(self.q.total) if over else ', and I cannot tell that it is this one.'))
            if got['kind'] == 'list': return self.unclear('The page is the list of your orders, and an order from before stands there like a new one. Open the new order in it, and let me look again.')
            return self.unclear('The page does not show a confirmation of this order.')

    def mine(self):
        """The person has said that the order in maybe is the one that they placed just now."""
        with self.lock:
            if self.state != 'unclear' or not self.maybe: raise No('There is no order to confirm.')
            n, _, paid = self.maybe; self.orders.end(self.name, 'captured' if paid else 'ordered', word='yes', number=n, reference=n, done=self.clock()); self.orders.put(self.name, word='you'); self.state, self.maybe = 'confirmed', None; self.log('The person knows the order at %s' % self.q.host); return self.now()

    def unclear(self, saw):
        self.orders.end(self.name, 'unknown', saw=saw); self.state = 'unclear'; self.log('No confirmation of %s' % self.q.host); return self.now()

    def stop(self, unpaid=False):
        """unpaid: the person has said that they did not pay. Otherwise that stays open, because nobody looked."""
        with self.lock:
            if self.state in ('yours', 'unclear'): self.orders.end(self.name, 'cancelled' if unpaid else 'unknown', word='no' if unpaid else '', done=self.clock()); self.log('Stopped at %s' % self.q.host); self.state = 'stopped'
            elif self.state == 'reviewed': self.state = 'stopped'; return dict(state='stopped', title='Stopped', says='Nothing was ordered or paid.', yes='', no='')
            return self.now()
