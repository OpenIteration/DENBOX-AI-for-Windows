"""What became of every step that matters: an order, a payment, a message, a booking, a form, a file, a change in an app (docs/CHAT_AGENT.md, “What really happened”). The one place that says it, on every system.

Only the program writes here. No model and no page reaches it: what they say is no proof. Which state may follow which stands in STEPS, and every other step is refused.
    proposed    somebody wants it, and nothing was shown yet
    awaiting    it stands before the person exactly as its digest says
    authorized  they pressed the button for just that (the id of that receipt), or the gate allowed it by its rules
    executing   on the disk before anything goes out
    submitted   it was sent, and there is no answer yet
    verifying   the program looks for the proof
    confirmed   a proof of a listed kind says that it happened
    failed      a proof says that it did not
    cancelled   it was given up before anything went out
    unknown     something went out, or can have gone out, and nothing proves how it ended. It is never repeated by itself
A program that ends in the middle leaves one of these three behind (LIVE). That is read as unknown from that moment on, never as failed, and none of them is ever called done.
An order and its payment are two actions that name each other (pair). One yes covers both, and they go out together; how each of them ended needs a proof of its own, so “ordered” never means “paid”. What a person says about it (“it went through”) is kept as their word and changes no state.
The file only grows. Each line carries the checksum of itself and of the line before, so a damaged or missing one is found; it is never read as a success, and what was not ended then is unknown.
A file that was cut off or put away cannot tell that itself. So everything that is sent only once is named in a second file first (ledger.went): the two have to agree. While they do not, or a line is damaged, no order and no payment goes out, until the person has looked at the shop or the bank and says so for that order (settle). No card number, password, address or text of a message is in it."""
import contextlib, hashlib, json, os, pathlib, re, secrets, tempfile, threading, time

KINDS = ('order', 'payment', 'message', 'booking', 'form', 'file', 'app', 'command', 'tool', 'question')   # question: one that was sent to an AI service outside of this computer. command: one shell command of a coding task. tool: one call of a connected tool that can change something
SMALL = ('app', 'file', 'command', 'tool')   # go with the record of Computer use, and by age
STEPS = {'': ('proposed',), 'proposed': ('proposed', 'awaiting', 'cancelled'), 'awaiting': ('proposed', 'authorized', 'cancelled'), 'authorized': ('proposed', 'executing', 'cancelled'),
         'executing': ('submitted', 'verifying', 'confirmed', 'failed', 'unknown'), 'submitted': ('verifying', 'confirmed', 'failed', 'unknown'), 'verifying': ('confirmed', 'failed', 'unknown'), 'unknown': ('verifying', 'confirmed', 'failed'),
         'confirmed': ('cancelled',), 'failed': ('confirmed',), 'cancelled': ()}   # the last two only by a later word of the provider or the shop (undo, _end): it took the order back, or it charged after all
STATES = tuple(s for s in STEPS if s)
BEFORE, LIVE, ENDED = ('proposed', 'awaiting', 'authorized'), ('executing', 'submitted', 'verifying'), ('confirmed', 'failed', 'cancelled'); WENT = LIVE + ('unknown',); OPEN = BEFORE + WENT
# What can prove how something ended, and for what. provider: the answer of the payment or mail service. shop: its confirmation as checkout.confirms reads it. page: the page of a form says that it arrived. file: read back from the disk.
# control: read back in the app. exit: the program ended by itself or the tool answered; that says nothing about what it did. unsent: the program knows that nothing went out, so it proves only a failure. record: proven in a record from before this file (adopt)
PROOF = dict(provider=('order', 'payment', 'message', 'booking', 'form', 'question'), shop=('order', 'payment'), page=('booking', 'form', 'message'), file=('file',), control=('app', 'message', 'booking', 'form', 'file'), exit=('command', 'tool'), unsent=KINDS, record=KINDS)
LOOKED = ('shop', 'page')   # these do not come with the answer to the step itself: somebody has to look for them, so they count only after verify()
ONCE = ('order', 'payment', 'message', 'booking', 'form', 'question')   # the same one is not sent again while the first is open. A file can be written twice without harm, and for the controls of an app gate.py counts
RECEIPT = re.compile(r'(?:button|gate|before):[\w.-]{1,80}')   # pressed by the person, allowed by the rules of gate.py, or in a record from before this file
DOUBT = 'I can’t tell whether this was already paid: a part of my record of what was done is damaged or missing, so nothing is ordered or paid.'
DOUBTS = 'I can’t tell whether this was already sent: a part of my record of what was done is damaged or missing.'
KEEP = 90 * 86400   # ended steps in apps and with files. Orders, payments, messages, bookings and forms stay
_CARD = re.compile(r'(?:\d[ -]?){12,19}')
_SHA = re.compile(r'[0-9a-f]{16,64}')


class Refused(Exception):
    """The step is not allowed, and nothing was written. The words are for the person."""


class Unwritten(Refused):
    """The disk did not take it, so nothing may go out."""


class Doubt(Refused):
    """A part of the record is damaged or missing, so nobody can tell whether this was done already. The person has to look: settle()."""


class Twice(Refused):
    """The same thing is open already. first: the action that is."""
    def __init__(self, says, first): super().__init__(says); self.first = first


def digest(what):
    """Of exactly what was shown, whatever its shape."""
    return hashlib.sha256(what if isinstance(what, bytes) else (what if isinstance(what, str) else json.dumps(what, sort_keys=True, ensure_ascii=False, default=str)).encode(errors='surrogatepass')).hexdigest()


def _pays(of): return digest('the payment of ' + of)   # so a payment belongs to exactly the order that was shown


def pays_tx(tx): return digest('the payment of ' + tx)[:32]   # an order and its payment have one identifier each, and the second follows from the first


def proof(kind, what, at=None):
    """What the program has read itself as evidence: its kind, a digest of what stood there, and when. Never made from the text of a model."""
    if kind not in PROOF or kind == 'record': raise Refused('That is no proof.')
    if not what: raise Refused('There is nothing in this proof.')
    return dict(kind=kind, digest=digest(what)[:32], at=round(at or time.time(), 3))


def _program(text):
    """Only the program of a command: what stands behind it can be a message, a key or a name."""
    first = next((w for w in str(text or '').split() if '=' not in w), ''); first = first.strip('\'"').replace('\\', '/').split('/')[-1]; return first[:40] if re.fullmatch(r'[\w.+-]+', first) else 'command'


def _name(text): return _CARD.sub('…', ' '.join(str(text or '').split()))[:160]


def _lock(f, wait=True):
    """A lock that the system lets go of when the program ends in any way. False: somebody else has it."""
    try: import fcntl
    except ImportError:
        import msvcrt; f.seek(0)
        while True:
            try: msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1); return True
            except OSError:
                if not wait: return False
                time.sleep(.02)
    try: fcntl.flock(f, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB)); return True
    except OSError: return False


class Ledger:
    """path: ledger.jsonl. room: the chat, by the number that store.py and turnroom.py use for it (turns.room). An action is a dict(id, kind, name, state, room, digest, at, began, run, receipt, proof, word, why, pair).
    One line is one step, and a step is there as soon as the call comes back."""
    def __init__(self, path, clock=time.time):
        self.path, self.clock, self.lock, self.deep = pathlib.Path(path), clock, threading.RLock(), 0
        self.me, self.mine, self.over = secrets.token_hex(6), None, set()   # this program in this run, the lock that shows that it lives, and what is over although its end could not be written
        self.went, self.known, self.lost, self.blind, self.mark = self.path.with_suffix('.went'), {}, 0, 0, None   # the second file, what it names, how much of the two does not agree, and its state on the disk when it was read
        self.told = None   # hears of an action that became unknown
        self._start()

    # ---- reading
    def _start(self): self.at, self.file, self.sum, self.rows, self.bad, self.tail, self.end, self.fine, self.settled, self.n, self.sums, self.base, self.kept, self.paper, self.blank = 0, None, '', {}, 0, False, False, set(), set(), 0, {}, 0, 0, None, 0

    def _read(self):
        """Takes in what was added since the last look. A line that is damaged changes no state for the better."""
        try: f = open(self.path, 'rb')
        except FileNotFoundError: self._start(); self._agree(); return
        except OSError as e: raise Refused('The record of what was done cannot be read.') from e
        with f:
            s = os.fstat(f.fileno()); same = (s.st_dev, s.st_ino)
            if same != self.file or s.st_size < self.at: self._start(); self.file = same
            f.seek(self.at); data = f.read()
        self.tail = False; lines = data.split(b'\n'); last = lines.pop()
        for line in lines:
            self.at += len(line) + 1
            if line or not self.end: self._line(line)   # the end that was missing at the last look is no line of its own
            self.end = False
        if last:   # cut off by a crash or a full disk before its step began, so it is none. Only when all of it stands there is just the end of the line gone
            whole = next((n for n in (len(last), len(last) - 1) if self._valid(last[:n])), 0)
            if whole: self._line(last[:whole]); self.at += whole; self.end = True
            self.tail = True
        self._agree()

    def _agree(self):
        """Compares both files. What went out by the second one and is missing in the first is unknown, whatever else stands there."""
        try: s = self.went.stat(); mark = (s.st_ino, s.st_size, s.st_mtime_ns)
        except FileNotFoundError: mark = None
        if mark != self.mark or mark is None:
            data = self.went.read_bytes() if mark else b''; self.known, self.blind = {}, 0; self.mark = mark
            for line in data.split(b'\n')[:-1]:   # what stands behind the last end of a line was cut off before its step began
                v = self._valid(line)
                if v and v.get('id') and v.get('kind') in KINDS: self.known[v['id']] = v
                else: self.blind += 1
        lost = self.blind
        for id, v in self.known.items():
            r = self.rows.get(id)
            if r and r.get('gone'): lost += 1; continue
            if r and r['kind'] and r['state'] not in BEFORE: continue
            if r and r['kind'] and r['state'] == 'authorized': r.update(state='unknown', why='ended', gap=True, went=v['at']); continue   # the program ended between the two files: what it was about is known, so only that is open
            lost += 1; self.rows[id] = dict(r or dict(id=id, name='', room=None, task=None, began=v['at'], run='', receipt='', under='', proof=None, word='', spent=[], pair=''), kind=v['kind'], digest=v['digest'], state='unknown', why='damaged', at=v['at'], went=v['at'], gone=True)
        self.lost = lost + sum(1 for r in self.rows.values() if r['kind'] in ONCE and r['went'] and r['id'] not in self.known and r['id'] not in self.fine)

    def _holes(self):
        """How much is missing of which nobody knows what it was. Where only the first file is damaged, the second still names every step that is sent once."""
        return self.blank + self.blind + sum(1 for r in self.rows.values() if r['kind'] in ONCE and r['went'] and r['id'] not in self.known and r['id'] not in self.fine)

    def _unsure(self, kind, digest): return digest not in self.settled and bool(self.bad + self.lost if kind in ('order', 'payment') else kind in ONCE and self._holes())

    def unsure(self, kind, digest):
        """Whether this may have been sent before and the record has lost it. Then execute() refuses until the person has looked: settle()."""
        with self._alone(): return self._unsure(kind, digest)

    def _name_first(self, rows):
        """On the disk in the second file, before the first one says that they go out."""
        rows = [r for r in rows if r['kind'] in ONCE]
        if not rows: return
        out = b''
        for r in rows: v = dict(id=r['id'], kind=r['kind'], digest=r['digest'], at=round(self.clock(), 3), prev=''); out += json.dumps(dict(v, sum=self._sum('', v))).encode() + b'\n'
        fd = None
        try:
            fd = os.open(self.went, os.O_RDWR | os.O_CREAT | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0), 0o600); size = os.fstat(fd).st_size; data = b''
            while len(data) < size and (x := os.read(fd, size - len(data))): data += x
            size = data.rfind(b'\n') + 1; os.ftruncate(fd, size); os.lseek(fd, size, 0); n = 0
            while n < len(out): n += os.write(fd, out[n:])
            os.fsync(fd); return size
        except OSError as e:
            if fd is not None:
                with contextlib.suppress(OSError, UnboundLocalError): os.ftruncate(fd, size)
            raise Unwritten('This could not be written down on this computer, so it was not done.') from e
        finally:
            if fd is not None: os.close(fd)

    def _out(self, lines):
        """Writes that these begin: first into the second file, then into the first. If the first does not take it, the second forgets it."""
        at = self._name_first([self.rows[v['id']] for v in lines if v['state'] == 'executing'])
        try: self._write(lines)
        except Unwritten:
            if at is not None:
                with contextlib.suppress(OSError): os.truncate(self.went, at)
            raise

    def _valid(self, line):
        try: v = json.loads(line); told = v.pop('sum'); return v if told == self._sum(v['prev'], v) else None
        except (ValueError, KeyError, TypeError, AttributeError): return None

    def _line(self, line):
        v = self._valid(line); self.n += 1
        if not v: self.bad += 1; self.sum = self.sums[self.n] = hashlib.sha256(line).hexdigest()[:24]; self._doubt(); return
        if v['prev'] != self.sum: self.bad += 1; self._doubt()   # lines are missing in between
        if v.get('what') == 'from' and self.n == 1 and isinstance(v.get('n'), int): self.base = v['n']; self.n += v['n']   # written anew: it goes on counting
        self.sum = self.sums[self.n] = json.loads(line)['sum']; self._take(v)

    def _sum(self, prev, v): return hashlib.sha256((prev + json.dumps(v, sort_keys=True, ensure_ascii=False)).encode(errors='surrogatepass')).hexdigest()[:24]

    def _doubt(self):
        """A line is lost: whatever was not ended can have gone out by now."""
        for r in self.rows.values():
            if r['state'] in ('awaiting', 'authorized') + LIVE: r['state'] = 'unknown'; r['why'] = 'damaged'

    def _take(self, v):
        r = self.rows.get(v.get('id'))
        if v.get('what') == 'word' and r: r['word'] = v.get('word'); r['said'] = v.get('at'); return
        if v.get('what') == 'room' : [x.update(room=None, name=x['name'] if x['kind'] in ('order', 'payment') and x['went'] else '') for x in self.rows.values() if x['room'] == v.get('room')]; return   # what was ordered stays known, without the talk about it
        if v.get('what') == 'bad': self.bad += v.get('n') or 1; self.blank += v.get('blank') or 0; self.fine |= {r['id'] for r in self.rows.values() if r['went']} if v.get('n') else set(); return
        if v.get('what') == 'settled': self.settled |= {v.get('digest')}; return
        if v.get('what') == 'kept': self.kept = v.get('n') or 0; return
        if v.get('what') == 'paper': self.paper = v.get('of'), v.get('was'); return
        if v.get('state') not in STATES or not v.get('id'): return
        if v.get('what') == 'state': self.rows[v['id']] = {k: x for k, x in v.items() if k not in ('what', 'prev')}; return   # the file was written anew
        if r is None: r = self.rows[v['id']] = dict(id=v['id'], kind=v.get('kind'), name='', state='', room=None, task=v.get('task'), digest='', at=0, began=v.get('at'), run='', receipt='', under='', proof=None, word='', why='', went=0, spent=[], pair='', tx='')
        if v['state'] not in STEPS[r['state']] and v.get('why') != 'damaged':   # the steps before it are lost. Without its beginning nobody knows what it is
            self.bad += not self.bad
            if r['state'] in ENDED: return
            if v['state'] not in ENDED: v = dict(v, state='unknown', why='damaged')
        if not r['kind']: v = dict(v, state='unknown', why='damaged')
        r.update({k: v[k] for k in ('state', 'at', 'name', 'room', 'digest', 'run', 'receipt', 'under', 'proof', 'why', 'pair', 'tx') if k in v})
        if v['state'] == 'executing': r['went'] = v['at']; self.settled.discard(r['digest'])   # good for one time
        if v['state'] == 'proposed' and r['receipt']: r['spent'], r['receipt'] = [*r['spent'], r['receipt']], ''   # a yes that became void is not good again

    def _view(self, r):
        r = dict(r, pair=r.get('pair') or '', tx=r.get('tx') or '')
        if r['state'] in LIVE and (r['id'] in self.over or not self._lives(r['run'])): r['state'], r['why'] = 'unknown', 'ended'   # the program that did it is gone
        return r

    def _lives(self, run):
        if run == self.me: return True
        try: f = open(self.path.with_name('%s.%s.on' % (self.path.name, run)), 'r+b')
        except FileNotFoundError: return False
        except OSError: return True   # it is held so tightly that it cannot even be opened
        with f: return not _lock(f, False)

    def all(self):
        """Every action, the oldest first."""
        with self._alone(): return [self._view(r) for r in self.rows.values()]

    def of(self, id):
        with self._alone(): r = self.rows.get(id); return self._view(r) if r else None

    def by(self, receipt):
        """The action that this press or this permission of gate.py began, or None. So a step of a task finds its own."""
        return next((r for r in self.all() if r['receipt'] == receipt), None)

    def open(self, room):
        """What is not ended in this chat, the newest first. A payment is not named beside its order: while the order is open that one stands for both, and after it `of(order['pair'])` says what is known of the money."""
        rows = {r['id']: r for r in self.all()}; return sorted((r for r in rows.values() if r['room'] == room and r['state'] in OPEN and not (r['kind'] == 'payment' and rows.get(r['pair'], r)['state'] in OPEN + ('confirmed',) and r['pair'])), key=lambda r: r['at'], reverse=True)

    def last(self, room):
        """The last action of this chat that really began, in any state, or None. “Do the same again” means this one."""
        return max((r for r in self.all() if r['room'] == room and r['went']), key=lambda r: r['went'], default=None)

    def done(self, room, kind=''):
        """What is proven in this chat, the oldest first."""
        return [r for r in self.all() if r['room'] == room and r['state'] == 'confirmed' and kind in ('', r['kind'])]

    def task(self, task):
        """The actions of one run of the agent, the oldest first."""
        return [r for r in self.all() if r['task'] == task]

    def damaged(self):
        """How many places of the file cannot be believed."""
        with self._alone(): return self.bad + self.lost

    def sent(self):
        """How many orders and payments ever went out. It only grows, so whoever keeps the number elsewhere can see that a record is gone: expect()."""
        with self._alone(): return sum(1 for r in self.rows.values() if r['kind'] in ('order', 'payment') and r['went'])

    def head(self):
        """How many lines there are and the checksum of the last one, for somebody who keeps it in another place: holds()."""
        with self._alone(): return '%d:%s' % (self.n, self.sum)

    def holds(self, head):
        """Whether the line of an earlier head() still stands at its place. False: the end is gone, or this is an older or another copy. Lines from before the file was written anew (_again) cannot be compared any more."""
        with self._alone():
            try: n, s = str(head).split(':'); n = int(n)
            except ValueError: return False
            return n <= self.base or self.sums.get(n) == s

    def papers(self, of=None, was=''):
        """The other way round: the checksum of the file of orders (checkout.Orders) that is written next, and of the one that is there. Returns both as they were noted last, or None."""
        with self._alone():
            if of is not None: self._write([dict(what='paper', of=of, was=was)])
            return self.paper

    def expect(self, n, head=''):
        """n, head: what sent() and head() said before, kept in another place. If there are fewer now, or that line is not there any more, it is written down as damage."""
        with self._alone():
            if not self.bad + self.lost and (sum(1 for r in self.rows.values() if r['kind'] in ('order', 'payment') and r['went']) < n or head and not self.holds(head)): self.doubt()

    def fits(self, digest):
        """Whether the person has settled the doubt for exactly this."""
        with self._alone(): return digest in self.settled

    def doubt(self):
        """Something outside of this file shows that a part of the record is missing."""
        with self._alone(): self._write([dict(what='bad', blank=1, at=round(self.clock(), 3))])

    def settle(self, digest, receipt):
        """The person has looked at the shop or the bank and says that exactly this was not done: it may go out although a part of the record is damaged. receipt: their press of the button. For anything else the doubt stays."""
        if not str(receipt).startswith('button:') or not RECEIPT.fullmatch(str(receipt)) or not _SHA.fullmatch(str(digest)): raise Refused('There is no permission for this, so it was not done.')
        with self._alone():
            same = [r['id'] for r in self.rows.values() if r['digest'] in (digest, _pays(digest)) and self._view(r)['state'] in WENT and r['word'] != 'no']; at = round(self.clock(), 3)
            self._write([dict(what='settled', digest=digest, receipt=receipt, at=at), *(dict(what='word', id=i, word='no', at=at) for i in same)])

    # ---- writing
    @contextlib.contextmanager
    def _alone(self):
        """One at a time, here and in other programs, with everything read that the others wrote."""
        with self.lock:
            if self.deep: yield; return
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            try: f = open(self.path.with_name(self.path.name + '.lock'), 'a+b')
            except OSError as e: raise Unwritten('This could not be written down on this computer, so it was not done.') from e
            with f:
                _lock(f); self.deep = 1
                try: self._read(); yield
                finally: self.deep = 0

    alone = _alone

    def _write(self, lines):
        """All of these lines or none of them, on the disk when this comes back."""
        if (bad := self.bad + self.lost) > self.kept: self._aside(); lines = [dict(what='kept', n=bad), *lines]
        out, prev = b'\n' if self.end else b'', self.sum
        for v in lines:
            v = dict({k: x for k, x in v.items() if x is not None}, prev=prev); prev = self._sum(prev, v); out += json.dumps(dict(v, sum=prev), ensure_ascii=False).encode(errors='surrogatepass') + b'\n'
        fd = None
        try:
            fd = os.open(self.path, os.O_RDWR | os.O_APPEND | os.O_CREAT | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0), 0o600)
            if self.tail: os.ftruncate(fd, self.at)
            n = 0
            while n < len(out): n += os.write(fd, out[n:])
            os.fsync(fd)
        except OSError as e:
            with contextlib.suppress(OSError, TypeError): os.ftruncate(fd, self.at)   # half a line is no step
            self._start(); raise Unwritten('This could not be written down on this computer, so it was not done.') from e
        finally:
            if fd is not None: os.close(fd)
        self._read()

    def _aside(self):
        """Before anything is written into a damaged record: both files as they were found, beside it."""
        try:
            n = next(n for n in range(1, 10000) if not self.path.with_name('%s.damaged-%d.jsonl' % (self.path.stem, n)).exists())
            for p, end in ((self.path, 'jsonl'), (self.went, 'went')):
                if p.exists():
                    with open(os.open(p.with_name('%s.damaged-%d.%s' % (p.stem, n, end)), os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0), 0o600), 'wb') as f: f.write(p.read_bytes()); f.flush(); os.fsync(f.fileno())
        except OSError as e: raise Unwritten('This could not be written down on this computer, so it was not done.') from e

    def _unnamed(self):
        """In the files that were put aside, no name of a thing stays when a chat is deleted."""
        for p in self.path.parent.glob(self.path.stem + '.damaged-*.jsonl'):
            with contextlib.suppress(OSError): p.write_bytes(re.sub(rb'("name": ")(?:[^"\\]|\\.)*"', rb'\1"', p.read_bytes()))

    def _step(self, id, to, both=False, **more):
        """both: the payment of an order takes the same step, in the same writing."""
        r = self.rows.get(id)
        if not r: raise Refused('There is no such action.')
        now = self._view(r)['state']; at = round(self.clock(), 3); other = self.rows.get(r.get('pair')) if both and r['kind'] == 'order' else None
        if to not in STEPS[now]: raise Refused('This cannot go from “%s” to “%s”.' % (now, to))
        if r['kind'] == 'payment' and r.get('pair') and now in BEFORE: raise Refused('This payment goes together with its order.')
        lines = []; pays = more.pop('pays', None)
        for x in filter(None, (r, other)):
            was = self._view(x)['state']; v = dict(more)
            if to not in STEPS[was]: continue
            if x is other and v.get('tx'): v['tx'] = pays_tx(v['tx'])
            if x is other: v.pop('name', None); v.update(dict(digest=_pays(v['digest'])) if 'digest' in v else {}, **(dict(name=_name(pays)) if pays else {}))
            if x.get('gap'): lines += [dict(id=x['id'], state='executing', run='lost', at=x['went']), dict(id=x['id'], state='unknown', why='ended', at=at)]
            if was == 'unknown' and x['state'] in LIVE: lines.append(dict(id=x['id'], state='unknown', why='ended', at=at))
            lines.append(dict(v, id=x['id'], state=to, at=at))
        try: self._out(lines) if to == 'executing' else self._write(lines)
        except Unwritten:
            if now in LIVE: self.over.update(v['id'] for v in lines)
            raise
        return self._view(self.rows[id])

    def propose(self, kind, name, digest, room=None, task=None, pays=''):
        """A new action. name: the thing and where, in words that the person may see again: no address, no text of a message. digest: of the thing itself. task: the run of the agent it belongs to. Returns its id.
        pays: of an order, the name of its payment (“286.10 USD to Fjord Audio”). Then the payment is an action of its own: of(id)['pair'] is its id. It goes with the order until both are out, and ends by itself."""
        with self._alone(): new = self._news(kind, name, digest, room, task, pays); self._write(new); return new[0]['id']

    def _news(self, kind, name, digest, room, task, pays, at=None):
        if pays and kind != 'order': raise Refused('Only an order has a payment beside it.')
        a, b = secrets.token_hex(8), secrets.token_hex(8); new = [self._new(a, kind, name, digest, room, at, task)]
        return [dict(new[0], pair=b), dict(self._new(b, 'payment', pays, _pays(digest), room, new[0]['at'], task), pair=a)] if pays else new

    def _new(self, id, kind, name, digest, room, at=None, task=None):
        if kind not in KINDS: raise Refused('There is no such kind of action.')
        if not _SHA.fullmatch(str(digest)): raise Refused('It is not said exactly enough what this is.')
        return dict(id=id, state='proposed', kind=kind, name=_program(name) if kind == 'command' else _name(name), digest=digest, room=room, task=task, at=round(at or self.clock(), 3))

    def change(self, id, digest, name=None, pays=None):
        """The thing is another one now: whatever was agreed to before is void. pays: the new name of the payment beside it."""
        if not _SHA.fullmatch(str(digest)): raise Refused('It is not said exactly enough what this is.')
        with self._alone(): return self._step(id, 'proposed', True, digest=digest, pays=pays, name=None if name is None else _program(name) if (self.rows.get(id) or {}).get('kind') == 'command' else _name(name))

    def show(self, id, digest):
        """It stands before the person now, exactly as the digest says."""
        with self._alone(): self._same(id, digest); self._alive(); return self._step(id, 'awaiting', True, run=self.me)

    def _same(self, id, digest):
        r = self.rows.get(id)
        if r and r['digest'] != digest: raise Refused('This is not what was shown, so it was not done.')

    def authorize(self, id, receipt, digest, under='', tx=''):
        """receipt: the id of the press of the button (“button:…”) or of the permission in gate.py (“gate:…”). It is good for one action, and only for what stood there. under: the yes to a
        plan that gate.py made this permission from; that one can stand behind several. An order or a payment needs a button of its own.
        tx: the identifier that goes along to the shop or the provider, made at the press. One belongs to one action. Only after the person's word that the first try did not arrive the very same thing may go out under it again, so that who knows it takes it once."""
        with self._alone():
            self._same(id, digest); self._good(receipt, (self.rows.get(id) or {}).get('kind'))
            if tx and (not re.fullmatch(r'[0-9a-f]{32}', str(tx)) or any(tx == r.get('tx') and i != id and not (r['digest'] == digest and r['word'] == 'no') for i, r in self.rows.items())): raise Refused('This identifier belongs to another order.')
            return self._step(id, 'authorized', True, receipt=receipt, under=str(under)[:90], tx=tx or None)

    def _good(self, receipt, kind):
        if not RECEIPT.fullmatch(str(receipt)) or receipt.startswith('before:') or kind in ('order', 'payment') and not receipt.startswith('button:'): raise Refused('There is no permission for this, so it was not done.')
        if any(receipt == r['receipt'] or receipt in r['spent'] for r in self.rows.values()): raise Refused('This permission was used already.')

    def execute(self, id, digest):
        """On the disk before anything goes out. Only when this has come back may the step begin."""
        with self._alone():
            self._same(id, digest); r = self.rows.get(id); self._free(r); self._alive(); return self._step(id, 'executing', True, run=self.me)

    def submit(self, id):
        """It was sent, and there is no answer yet. Of an order: also its payment."""
        with self._alone(): self._alive(); return self._step(id, 'submitted', True, run=self.me)

    def verify(self, id):
        """The program looks for the proof now, right after the step or later, for one of which nobody knows how it ended. A proof of LOOKED counts only after this. Without a proof: lose(). Of an order: also its payment. It sends nothing."""
        with self._alone():
            self._alive(); r = self.rows.get(id); return self._view(r) if r and self._view(r)['state'] == 'verifying' else self._step(id, 'verifying', True, run=self.me)

    def _free(self, r):
        if not r or r['kind'] not in ONCE: return
        if self._unsure(r['kind'], r['digest']): raise Doubt(DOUBT if r['kind'] in ('order', 'payment') else DOUBTS)
        if x := self._before(r['kind'], r['digest'], r['id']) or r.get('pair') and r['kind'] == 'order' and self._before('payment', _pays(r['digest']), r['pair']): raise Twice('The same %s was sent before, and it is not known how that ended. It is not sent a second time.' % r['kind'], x)

    def _before(self, kind, digest, but=''):
        return next((x for x in map(self._view, self.rows.values()) if x['id'] != but and x['kind'] == kind and x['digest'] == digest and x['state'] in WENT and x['word'] != 'no' and not (kind == 'payment' and x['pair'] and (self.rows.get(x['pair']) or x)['state'] == 'confirmed')), None) if kind in ONCE else None   # an order that is confirmed can be placed once more, also when nothing says that the first one is paid

    def before(self, kind, digest):
        """The same thing that was sent before and of which nobody knows how it ended, or None. While there is one, execute() refuses. It ends with a proof, or with the person's word that it did not arrive."""
        with self._alone(): return self._before(kind, digest)

    def _alive(self):
        if self.mine: return
        f = open(os.open(self.path.with_name('%s.%s.on' % (self.path.name, self.me)), os.O_RDWR | os.O_CREAT, 0o600), 'r+b'); _lock(f); self.mine = f

    def begin(self, kind, name, digest, receipt, room=None, task=None, under='', pays=''):
        """propose, show, authorize and execute in one line of writing, for a step whose permission is there already. Returns its id."""
        with self._alone():
            new = self._news(kind, name, digest, room, task, pays); self._good(receipt, kind); self._free(dict(new[0])); self._alive(); at = new[0]['at']
            self._write([*new, *(dict(v, id=x['id'], at=at) for v in (dict(state='awaiting', run=self.me), dict(state='authorized', receipt=receipt, under=str(under)[:90])) for x in new)]); self._out([dict(id=x['id'], state='executing', run=self.me, at=at) for x in new]); return new[0]['id']

    def confirm(self, id, proof, why=''): return self._end(id, 'confirmed', proof, why)
    def fail(self, id, proof, why=''): return self._end(id, 'failed', proof, why)

    def _end(self, id, to, proof, why=''):
        with self._alone():
            r = self.rows.get(id)
            if not isinstance(proof, dict) or proof.get('kind') not in PROOF or not _SHA.fullmatch(str(proof.get('digest'))) or not isinstance(proof.get('at'), (int, float)) or proof['kind'] == 'record' or r and r['kind'] not in PROOF[proof['kind']]: raise Refused('Nothing proves how this ended.')
            if to == 'confirmed' and proof['kind'] == 'unsent' or r and self._view(r)['state'] == 'failed' and proof['kind'] not in ('provider', 'shop'): raise Refused('Nothing proves that this was done.')
            if r and proof['kind'] in LOOKED and self._view(r)['state'] not in ('verifying', 'failed'): raise Refused('Nobody has looked for this proof.')
            return self._step(id, to, proof['kind'] == 'unsent', proof={k: proof[k] for k in ('kind', 'digest', 'at')}, why=_name(why)[:60])

    def lose(self, id, why=''):
        """It went out, and nothing says how it ended. told: a function of the app that hears of it, after it was written; what it does wrong is not the fault of the step. Those of a run that ended come from wake()."""
        with self._alone(): r = self._step(id, 'unknown', True, why=_name(why)[:60])
        if self.told:
            with contextlib.suppress(Exception): self.told(r)
        return r

    def cancel(self, id, why=''):
        """Given up before anything went out. After that moment only a proof ends it."""
        with self._alone():
            if (self.rows.get(id) or {}).get('state') == 'confirmed': raise Refused('This was done already, so it cannot be cancelled here.')
            return self._step(id, 'cancelled', True, why=_name(why)[:60])

    def undo(self, id, proof):
        """The provider or the shop itself says that it took back what was confirmed. A cancelled order is no word about its money: that has a proof of its own."""
        with self._alone():
            r = self.rows.get(id)
            if not r or r['state'] != 'confirmed' or not isinstance(proof, dict) or proof.get('kind') not in ('provider', 'shop') or r['kind'] not in PROOF[proof['kind']]: raise Refused('Nothing proves that this was taken back.')
            return self._step(id, 'cancelled', proof={k: proof[k] for k in ('kind', 'digest', 'at')}, why='taken back')

    def word(self, id, word):
        """What the person says about how it ended: 'yes' or 'no'. It is kept as their word, and the state stays. Of an order: also about its payment. After a 'no' the same thing may be ordered again."""
        if word not in ('yes', 'no'): raise Refused('That is no answer.')
        with self._alone():
            r = self.rows.get(id); other = self.rows.get(r.get('pair')) if r and r['kind'] == 'order' else None
            if not r or self._view(r)['state'] not in WENT: raise Refused('There is nothing open like that.')
            self._write([dict(what='word', id=x['id'], word=word, at=round(self.clock(), 3)) for x in (r, other) if x and self._view(x)['state'] in WENT]); return self._view(self.rows[id])

    @contextlib.contextmanager
    def doing(self, id, digest):
        """execute(), and an end in every case: with ledger.doing(id, digest) as end: send(); end(proof) or end(proof, False). Without a proof, or after an exception, it is unknown. An exception with nothing=True says that nothing went out."""
        self.execute(id, digest); ended = []
        def end(proof, well=True): ended.append(1); return self._end(id, 'confirmed' if well else 'failed', proof)
        try: yield end
        except BaseException as e:
            if not ended:
                with contextlib.suppress(Refused): self._end(id, 'failed', proof('unsent', str(e) or 'nothing', self.clock())) if getattr(e, 'nothing', False) else self.lose(id, 'cut short')
            raise
        else:
            if not ended:
                with contextlib.suppress(Refused): self.lose(id)   # what cannot be written stays as it is, and is read as unknown later

    # ---- the start of the program, and tidying
    def wake(self):
        """At the start: what another run left in the middle is written down as unknown, and a question that nobody answered is over. Returns the unknown ones, so that they can be asked about. Nothing is repeated."""
        with self._alone():
            gone = [r for r in self.rows.values() if r['state'] in ('awaiting', 'authorized') + LIVE and not self._lives(r['run'])]; left = [r for r in gone if r['state'] in LIVE]
            if gone: self._write([dict(id=r['id'], state='unknown' if r in left else 'cancelled', why='ended', at=round(self.clock(), 3)) for r in gone])
            for p in self.path.parent.glob(self.path.name + '.*.on'):
                if p.name.split('.')[-2] != self.me and not self._lives(p.name.split('.')[-2]):
                    with contextlib.suppress(OSError): p.unlink()
            return [self._view(r) for r in left]

    def adopt(self, kind, name, digest, state, room=None, at=None, word='', pays='', paid=''):
        """A row of a record from before this file. state: 'confirmed' or 'failed' only if that record itself holds the proof; everything else is unknown. pays, paid: of an order, the name and the state of its payment. Returns its id."""
        with self._alone():
            new = self._news(kind, name, digest, room, None, pays, at); at = new[0]['at']; lines = list(new)
            for x, s in zip(new, (state, paid)):
                id = x['id']; lines += [dict(id=id, state='awaiting', at=at), dict(id=id, state='authorized', receipt='before:' + new[0]['id'], at=at), dict(id=id, state='executing', run='before', at=at),
                                        dict(id=id, state=s, proof=dict(kind='record', digest=digest[:32], at=at), at=at) if s in ('confirmed', 'failed') else dict(id=id, state='unknown', why='before', at=at), *([dict(what='word', id=id, word=word, at=at)] if word in ('yes', 'no') and s not in ('confirmed', 'failed') else [])]
            self._write(lines[:len(new)]); self._name_first(new); self._write(lines[len(new):]); return new[0]['id']

    def forget(self, room):
        """The chat was deleted: the names of its things go, without those of orders and payments that went out. That something was sent, when, and how it ended stays, because the same thing must not be paid twice."""
        with self._alone():
            if any(r['room'] == room for r in self.rows.values()): self._write([dict(what='room', room=room, at=round(self.clock(), 3))]); self._again(); self._unnamed()

    def keep(self, rooms):
        """Only these chats are there now, for example after a restore or a chat that was not to be kept: forget() for all others."""
        for room in {r['room'] for r in self.all()} - {None, *rooms}: self.forget(room)

    def wipe(self, kinds=SMALL):
        """The person erases the record of what was done in apps and with files. What is going on right now stays."""
        with self._alone():
            old = [k for k, r in self.rows.items() if r['kind'] in kinds and r['kind'] not in ONCE and self._view(r)['state'] not in LIVE]
            if old: [self.rows.pop(k) for k in old]; self._again(); self._unnamed()

    def tidy(self):
        """Ended steps in apps and with files are dropped after KEEP."""
        with self._alone():
            old = [k for k, r in self.rows.items() if r['kind'] in SMALL and self._view(r)['state'] in ENDED + ('unknown',) and self.clock() - r['at'] > KEEP]
            if old: [self.rows.pop(k) for k in old]; self._again()

    def _again(self):
        """Writes the file anew from what is known, each action with its last state. That a part of it was damaged stays in it."""
        if self.bad + self.lost > self.kept: self._aside()
        rows, prev, out = [dict(what='from', n=self.n, last=self.sum), *(dict({k: v for k, v in r.items() if k not in ('gap', 'gone')}, what='state') for r in self.rows.values()), *([dict(what='bad', n=self.bad + self.lost, blank=self._holes() or None), dict(what='kept', n=self.bad + self.lost)] if self.bad + self.lost else []), *([dict(what='paper', of=self.paper[0], was=self.paper[1])] if self.paper else []), *(dict(what='settled', digest=d) for d in sorted(self.settled))], '', b''
        for r in rows:
            v = dict({k: x for k, x in r.items() if x is not None or r.get('what') == 'state'}, prev=prev); prev = self._sum(prev, v); out += json.dumps(dict(v, sum=prev), ensure_ascii=False).encode(errors='surrogatepass') + b'\n'
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix='.ledger-')
        try:
            with open(fd, 'wb') as f: f.write(out); f.flush(); os.fsync(f.fileno())
            for n in range(20):
                try: os.replace(tmp, self.path); break
                except PermissionError:   # Windows, while somebody reads it
                    if n == 19: raise
                    time.sleep(.02)
        except BaseException:
            with contextlib.suppress(OSError): os.unlink(tmp)
            raise
        self._start(); self._read()
