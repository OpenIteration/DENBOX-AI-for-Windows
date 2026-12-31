"""What became of every step that matters: an order, a payment, a message, a booking, a form, a file, a change in an app (docs/CHAT_AGENT.md, “What really happened”). The one place that says it, on every system.

Only the program writes here. No model and no page reaches it: what they say is no proof. Which state may follow which stands in STEPS, and every other step is refused.
    proposed    somebody wants it, and nothing was shown yet
    awaiting    it stands before the person exactly as its digest says
    authorized  they pressed the button for just that (the id of that receipt), or the gate allowed it by its rules
    executing   on the disk before anything goes out
    confirmed   a proof of a listed kind says that it happened
    failed      a proof says that it did not
    cancelled   it was given up before anything went out
    unknown     something went out, or can have gone out, and nothing proves how it ended. It is never repeated by itself
A program that ends in the middle leaves `executing` behind. That is read as unknown from that moment on, never as failed. What a person says about it (“it went through”) is kept as their word and changes no state.
The file only grows. Each line carries the checksum of itself and of the line before, so a damaged or missing one is found; it is never read as a success, and what was not ended then is unknown. No card number, password, address or text of a message is in it."""
import contextlib, hashlib, json, os, pathlib, re, secrets, tempfile, threading, time

KINDS = ('order', 'payment', 'message', 'booking', 'form', 'file', 'app', 'command', 'tool', 'question')   # question: one that was sent to an AI service outside of this computer. command: one shell command of a coding task. tool: one call of a connected tool that can change something
SMALL = ('app', 'file', 'command', 'tool')   # go with the record of Computer use, and by age
STEPS = {'': ('proposed',), 'proposed': ('proposed', 'awaiting', 'cancelled'), 'awaiting': ('proposed', 'authorized', 'cancelled'), 'authorized': ('proposed', 'executing', 'cancelled'),
         'executing': ('confirmed', 'failed', 'unknown'), 'unknown': ('confirmed', 'failed'),
         'confirmed': ('cancelled',), 'failed': ('confirmed',), 'cancelled': ()}   # the last two only by a later word of the provider or the shop (undo, _end): it took the order back, or it charged after all
STATES = tuple(s for s in STEPS if s)
OPEN, WENT, ENDED = ('proposed', 'awaiting', 'authorized', 'executing', 'unknown'), ('executing', 'unknown'), ('confirmed', 'failed', 'cancelled')
# What can prove how something ended, and for what. provider: the answer of the payment or mail service. shop: its confirmation as checkout.confirms reads it. page: the page of a form says that it arrived. file: read back from the disk.
# control: read back in the app. exit: the program ended by itself or the tool answered; that says nothing about what it did. unsent: the program knows that nothing went out, so it proves only a failure. record: proven in a record from before this file (adopt)
PROOF = dict(provider=('order', 'payment', 'message', 'booking', 'form', 'question'), shop=('order', 'payment'), page=('booking', 'form', 'message'), file=('file',), control=('app', 'message', 'booking', 'form', 'file'), exit=('command', 'tool'), unsent=KINDS, record=KINDS)
ONCE = ('order', 'payment', 'message', 'booking', 'form', 'question')   # the same one is not sent again while the first is open. A file can be written twice without harm, and for the controls of an app gate.py counts
RECEIPT = re.compile(r'(?:button|gate|before):[\w.-]{1,80}')   # pressed by the person, allowed by the rules of gate.py, or in a record from before this file
KEEP = 90 * 86400   # ended steps in apps and with files. Orders, payments, messages, bookings and forms stay
_CARD = re.compile(r'(?:\d[ -]?){12,19}')
_SHA = re.compile(r'[0-9a-f]{16,64}')


class Refused(Exception):
    """The step is not allowed, and nothing was written. The words are for the person."""


class Unwritten(Refused):
    """The disk did not take it, so nothing may go out."""


class Twice(Refused):
    """The same thing is open already. first: the action that is."""
    def __init__(self, says, first): super().__init__(says); self.first = first


def digest(what):
    """Of exactly what was shown, whatever its shape."""
    return hashlib.sha256(what if isinstance(what, bytes) else (what if isinstance(what, str) else json.dumps(what, sort_keys=True, ensure_ascii=False, default=str)).encode(errors='surrogatepass')).hexdigest()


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
    """path: ledger.jsonl. room: the chat, by the number that store.py and turnroom.py use for it (turns.room). An action is a dict(id, kind, name, state, room, digest, at, began, run, receipt, proof, word, why).
    One line is one step, and a step is there as soon as the call comes back."""
    def __init__(self, path, clock=time.time):
        self.path, self.clock, self.lock, self.deep = pathlib.Path(path), clock, threading.RLock(), 0
        self.me, self.mine, self.over = secrets.token_hex(6), None, set()   # this program in this run, the lock that shows that it lives, and what is over although its end could not be written
        self.told = None   # hears of an action that became unknown
        self._start()

    # ---- reading
    def _start(self): self.at, self.file, self.sum, self.rows, self.bad, self.tail, self.end = 0, None, '', {}, 0, False, False

    def _read(self):
        """Takes in what was added since the last look. A line that is damaged changes no state for the better."""
        try: f = open(self.path, 'rb')
        except FileNotFoundError: self._start(); return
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

    def _valid(self, line):
        try: v = json.loads(line); told = v.pop('sum'); return v if told == self._sum(v['prev'], v) else None
        except (ValueError, KeyError, TypeError, AttributeError): return None

    def _line(self, line):
        v = self._valid(line)
        if not v: self.bad += 1; self.sum = hashlib.sha256(line).hexdigest()[:24]; self._doubt(); return
        if v['prev'] != self.sum: self.bad += 1; self._doubt()   # lines are missing in between
        self.sum = json.loads(line)['sum']; self._take(v)

    def _sum(self, prev, v): return hashlib.sha256((prev + json.dumps(v, sort_keys=True, ensure_ascii=False)).encode(errors='surrogatepass')).hexdigest()[:24]

    def _doubt(self):
        """A line is lost: whatever was not ended can have gone out by now."""
        for r in self.rows.values():
            if r['state'] in ('awaiting', 'authorized', 'executing'): r['state'] = 'unknown'; r['why'] = 'damaged'

    def _take(self, v):
        r = self.rows.get(v.get('id'))
        if v.get('what') == 'word' and r: r['word'] = v.get('word'); r['said'] = v.get('at'); return
        if v.get('what') == 'room' : [x.update(room=None, name='') for x in self.rows.values() if x['room'] == v.get('room')]; return
        if v.get('what') == 'bad': self.bad += v.get('n') or 1; return
        if v.get('state') not in STATES or not v.get('id'): return
        if v.get('what') == 'state': self.rows[v['id']] = {k: x for k, x in v.items() if k not in ('what', 'prev')}; return   # the file was written anew
        if r is None: r = self.rows[v['id']] = dict(id=v['id'], kind=v.get('kind'), name='', state='', room=None, task=v.get('task'), digest='', at=0, began=v.get('at'), run='', receipt='', under='', proof=None, word='', why='', went=0, spent=[])
        if v['state'] not in STEPS[r['state']] and v.get('why') != 'damaged':   # the steps before it are lost. Without its beginning nobody knows what it is
            self.bad += not self.bad
            if r['state'] in ENDED: return
            if v['state'] not in ENDED: v = dict(v, state='unknown', why='damaged')
        if not r['kind']: v = dict(v, state='unknown', why='damaged')
        r.update({k: v[k] for k in ('state', 'at', 'name', 'room', 'digest', 'run', 'receipt', 'under', 'proof', 'why') if k in v})
        if v['state'] == 'executing': r['went'] = v['at']
        if v['state'] == 'proposed' and r['receipt']: r['spent'], r['receipt'] = [*r['spent'], r['receipt']], ''   # a yes that became void is not good again

    def _view(self, r):
        r = dict(r)
        if r['state'] == 'executing' and (r['id'] in self.over or not self._lives(r['run'])): r['state'], r['why'] = 'unknown', 'ended'   # the program that did it is gone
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
        """What is not ended in this chat, the newest first."""
        return sorted((r for r in self.all() if r['room'] == room and r['state'] in OPEN), key=lambda r: r['at'], reverse=True)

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
        with self._alone(): return self.bad

    # ---- writing
    @contextlib.contextmanager
    def _alone(self):
        """One at a time, here and in other programs, with everything read that the others wrote."""
        with self.lock:
            if self.deep: yield; return
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with open(self.path.with_name(self.path.name + '.lock'), 'a+b') as f:
                _lock(f); self.deep = 1
                try: self._read(); yield
                finally: self.deep = 0

    alone = _alone

    def _write(self, lines):
        """All of these lines or none of them, on the disk when this comes back."""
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

    def _step(self, id, to, **more):
        r = self.rows.get(id)
        if not r: raise Refused('There is no such action.')
        now = self._view(r)['state']
        if to not in STEPS[now]: raise Refused('This cannot go from “%s” to “%s”.' % (now, to))
        lines = [dict(id=id, state='unknown', why='ended', at=round(self.clock(), 3))] if now == 'unknown' and r['state'] == 'executing' else []
        try: self._write([*lines, dict(id=id, state=to, at=round(self.clock(), 3), **more)])
        except Unwritten:
            if now == 'executing': self.over.add(id)
            raise
        return self._view(self.rows[id])

    def propose(self, kind, name, digest, room=None, task=None):
        """A new action. name: the thing and where, in words that the person may see again: no address, no text of a message. digest: of the thing itself. task: the run of the agent it belongs to. Returns its id."""
        with self._alone(): id = secrets.token_hex(8); self._write([self._new(id, kind, name, digest, room, task=task)]); return id

    def _new(self, id, kind, name, digest, room, at=None, task=None):
        if kind not in KINDS: raise Refused('There is no such kind of action.')
        if not _SHA.fullmatch(str(digest)): raise Refused('It is not said exactly enough what this is.')
        return dict(id=id, state='proposed', kind=kind, name=_program(name) if kind == 'command' else _name(name), digest=digest, room=room, task=task, at=round(at or self.clock(), 3))

    def change(self, id, digest, name=None):
        """The thing is another one now: whatever was agreed to before is void."""
        if not _SHA.fullmatch(str(digest)): raise Refused('It is not said exactly enough what this is.')
        with self._alone(): return self._step(id, 'proposed', digest=digest, name=None if name is None else _program(name) if (self.rows.get(id) or {}).get('kind') == 'command' else _name(name))

    def show(self, id, digest):
        """It stands before the person now, exactly as the digest says."""
        with self._alone(): self._same(id, digest); self._alive(); return self._step(id, 'awaiting', run=self.me)

    def _same(self, id, digest):
        r = self.rows.get(id)
        if r and r['digest'] != digest: raise Refused('This is not what was shown, so it was not done.')

    def authorize(self, id, receipt, digest, under=''):
        """receipt: the id of the press of the button (“button:…”) or of the permission in gate.py (“gate:…”). It is good for one action, and only for what stood there. under: the yes to a
        plan that gate.py made this permission from; that one can stand behind several. An order or a payment needs a button of its own."""
        with self._alone(): self._same(id, digest); self._good(receipt, (self.rows.get(id) or {}).get('kind')); return self._step(id, 'authorized', receipt=receipt, under=str(under)[:90])

    def _good(self, receipt, kind):
        if not RECEIPT.fullmatch(str(receipt)) or receipt.startswith('before:') or kind in ('order', 'payment') and not receipt.startswith('button:'): raise Refused('There is no permission for this, so it was not done.')
        if any(receipt == r['receipt'] or receipt in r['spent'] for r in self.rows.values()): raise Refused('This permission was used already.')

    def execute(self, id, digest):
        """On the disk before anything goes out. Only when this has come back may the step begin."""
        with self._alone():
            self._same(id, digest); r = self.rows.get(id); self._free(r); self._alive(); return self._step(id, 'executing', run=self.me)

    def _free(self, r):
        if not r or r['kind'] not in ONCE: return
        if self.bad and r['kind'] in ('order', 'payment'): raise Refused('A part of the record of what was done is damaged, so nothing is ordered or paid: it could be the second time.')
        if x := self._before(r['kind'], r['digest'], r['id']): raise Twice('The same %s was sent before, and it is not known how that ended. It is not sent a second time.' % r['kind'], x)

    def _before(self, kind, digest, but=''):
        return next((x for x in map(self._view, self.rows.values()) if x['id'] != but and x['kind'] == kind and x['digest'] == digest and x['state'] in WENT and x['word'] != 'no'), None) if kind in ONCE else None

    def before(self, kind, digest):
        """The same thing that was sent before and of which nobody knows how it ended, or None. While there is one, execute() refuses. It ends with a proof, or with the person's word that it did not arrive."""
        with self._alone(): return self._before(kind, digest)

    def _alive(self):
        if self.mine: return
        f = open(os.open(self.path.with_name('%s.%s.on' % (self.path.name, self.me)), os.O_RDWR | os.O_CREAT, 0o600), 'r+b'); _lock(f); self.mine = f

    def begin(self, kind, name, digest, receipt, room=None, task=None, under=''):
        """propose, show, authorize and execute in one line of writing, for a step whose permission is there already. Returns its id."""
        with self._alone():
            id = secrets.token_hex(8); new = self._new(id, kind, name, digest, room, task=task); self._good(receipt, kind); self._free(dict(new)); self._alive(); at = new['at']
            self._write([new, dict(id=id, state='awaiting', run=self.me, at=at), dict(id=id, state='authorized', receipt=receipt, under=str(under)[:90], at=at), dict(id=id, state='executing', run=self.me, at=at)]); return id

    def confirm(self, id, proof, why=''): return self._end(id, 'confirmed', proof, why)
    def fail(self, id, proof, why=''): return self._end(id, 'failed', proof, why)

    def _end(self, id, to, proof, why=''):
        with self._alone():
            r = self.rows.get(id)
            if not isinstance(proof, dict) or proof.get('kind') not in PROOF or not _SHA.fullmatch(str(proof.get('digest'))) or not isinstance(proof.get('at'), (int, float)) or proof['kind'] == 'record' or r and r['kind'] not in PROOF[proof['kind']]: raise Refused('Nothing proves how this ended.')
            if to == 'confirmed' and proof['kind'] == 'unsent' or r and self._view(r)['state'] == 'failed' and proof['kind'] not in ('provider', 'shop'): raise Refused('Nothing proves that this was done.')
            return self._step(id, to, proof={k: proof[k] for k in ('kind', 'digest', 'at')}, why=_name(why)[:60])

    def lose(self, id, why=''):
        """It went out, and nothing says how it ended. told: a function of the app that hears of it, after it was written; what it does wrong is not the fault of the step. Those of a run that ended come from wake()."""
        with self._alone(): r = self._step(id, 'unknown', why=_name(why)[:60])
        if self.told:
            with contextlib.suppress(Exception): self.told(r)
        return r

    def cancel(self, id, why=''):
        """Given up before anything went out. After that moment only a proof ends it."""
        with self._alone():
            if (self.rows.get(id) or {}).get('state') == 'confirmed': raise Refused('This was done already, so it cannot be cancelled here.')
            return self._step(id, 'cancelled', why=_name(why)[:60])

    def undo(self, id, proof):
        """The provider or the shop itself says that it took back what was confirmed."""
        with self._alone():
            r = self.rows.get(id)
            if not r or r['state'] != 'confirmed' or not isinstance(proof, dict) or proof.get('kind') not in ('provider', 'shop') or r['kind'] not in PROOF[proof['kind']]: raise Refused('Nothing proves that this was taken back.')
            return self._step(id, 'cancelled', proof={k: proof[k] for k in ('kind', 'digest', 'at')}, why='taken back')

    def word(self, id, word):
        """What the person says about how it ended: 'yes' or 'no'. It is kept as their word, and the state stays. After a 'no' the same thing may be ordered again."""
        if word not in ('yes', 'no'): raise Refused('That is no answer.')
        with self._alone():
            r = self.rows.get(id)
            if not r or self._view(r)['state'] not in WENT: raise Refused('There is nothing open like that.')
            self._write([dict(what='word', id=id, word=word, at=round(self.clock(), 3))]); return self._view(self.rows[id])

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
            gone = [r for r in self.rows.values() if r['state'] in ('awaiting', 'authorized', 'executing') and not self._lives(r['run'])]; left = [r for r in gone if r['state'] == 'executing']
            if gone: self._write([dict(id=r['id'], state='unknown' if r in left else 'cancelled', why='ended', at=round(self.clock(), 3)) for r in gone])
            for p in self.path.parent.glob(self.path.name + '.*.on'):
                if p.name.split('.')[-2] != self.me and not self._lives(p.name.split('.')[-2]):
                    with contextlib.suppress(OSError): p.unlink()
            return [self._view(r) for r in left]

    def adopt(self, kind, name, digest, state, room=None, at=None, word=''):
        """A row of a record from before this file. state: 'confirmed' or 'failed' only if that record itself holds the proof; everything else is unknown. Returns its id."""
        with self._alone():
            id = secrets.token_hex(8); new = self._new(id, kind, name, digest, room, at); at = new['at']; went = [new, dict(id=id, state='awaiting', at=at), dict(id=id, state='authorized', receipt='before:' + id, at=at), dict(id=id, state='executing', run='before', at=at)]
            self._write([*went, dict(id=id, state=state, proof=dict(kind='record', digest=digest[:32], at=at), at=at) if state in ('confirmed', 'failed') else dict(id=id, state='unknown', why='before', at=at), *([dict(what='word', id=id, word=word, at=at)] if word in ('yes', 'no') else [])]); return id

    def forget(self, room):
        """The chat was deleted: the names of its things go. That something was sent, when, and how it ended stays, because the same thing must not be paid twice."""
        with self._alone():
            if any(r['room'] == room for r in self.rows.values()): self._write([dict(what='room', room=room, at=round(self.clock(), 3))]); self._again()

    def keep(self, rooms):
        """Only these chats are there now, for example after a restore or a chat that was not to be kept: forget() for all others."""
        for room in {r['room'] for r in self.all()} - {None, *rooms}: self.forget(room)

    def wipe(self, kinds=SMALL):
        """The person erases the record of what was done in apps and with files. What is going on right now stays."""
        with self._alone():
            old = [k for k, r in self.rows.items() if r['kind'] in kinds and r['kind'] not in ONCE and self._view(r)['state'] != 'executing']
            if old: [self.rows.pop(k) for k in old]; self._again()

    def tidy(self):
        """Ended steps in apps and with files are dropped after KEEP."""
        with self._alone():
            old = [k for k, r in self.rows.items() if r['kind'] in SMALL and self._view(r)['state'] in ENDED + ('unknown',) and self.clock() - r['at'] > KEEP]
            if old: [self.rows.pop(k) for k in old]; self._again()

    def _again(self):
        """Writes the file anew from what is known, each action with its last state. That a part of it was damaged stays in it."""
        rows, prev, out = [*([dict(what='bad', n=self.bad)] if self.bad else []), *(dict(r, what='state') for r in self.rows.values())], '', b''
        for r in rows:
            v = dict(r, prev=prev); prev = self._sum(prev, v); out += json.dumps(dict(v, sum=prev), ensure_ascii=False).encode(errors='surrogatepass') + b'\n'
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
