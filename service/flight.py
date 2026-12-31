"""Flight mode on Windows: one switch that keeps DENBOX AI off the internet, the switches for single ways, and what is connected now (docs/CHAT_AGENT.md).

It has the names of the Mac app's flight.py, because the modules that came from there ask it before every connection. Here everything that goes online belongs to one program, the service,
or was started by it, so what is open stands in memory and no lock files are needed. The state is one small file. No file: off. A file that cannot be read: on.

It also counts the bytes, for the sign at the message box: those that the service reads and writes itself, and those that the browser window for pages reports. What Windows sends for it, such as the
question for the number of a name, is not in it. It is a switch for DENBOX AI and changes nothing for other programs or for Windows."""
import contextlib, json, os, pathlib, socket, sys, threading, time, types, urllib.parse

AT = pathlib.Path('flight')
WAYS = dict(D1='a cloud model', D2='the model catalogue', D3='a model download', D4='a web search', D5='a web page', D8='the browser for pages', D15='a link in the browser', D30='Ollama or LM Studio')
HERE = {'D30'}   # another program on this PC that DENBOX AI cannot look into
GROUPS = dict(cloud=('Cloud models', ('D1',)), models=('Models from Hugging Face', ('D2', 'D3')), web=('Web search and pages', ('D4', 'D5')), browser=('Pages in the separate browser', ('D8',)), links=('Links into your browser', ('D15',)))
GROUP = {w: g for g, (_, ways) in GROUPS.items() for w in ways}
STANDING = {'D8'}   # open for long, mostly without a byte
AFTER, KEPT = 3, 12   # seconds that are still counted after the last connection; addresses that are remembered until the app is closed


class Grounded(ValueError):
    """Not done, because flight mode is on or this group is switched off. Nothing was sent, and nobody should try again by itself."""
    def __init__(self, way, text=''):
        self.way = way; v = state()
        if not text and not v['on'] and GROUP.get(way) in v['stopped']: text = '“%s” is switched off in Preferences, Privacy, so DENBOX AI did not use %s.' % (GROUPS[GROUP[way]][0], WAYS[way])
        super().__init__(text or 'Flight mode is on, so DENBOX AI did not use %s. Turn flight mode off to go online.' % WAYS[way])


def state():
    """on, others (programs on this PC that DENBOX AI cannot look into may be used), stopped (the groups that are switched off by themselves), damaged."""
    try: v = json.loads((AT / 'state.json').read_text('utf-8'))
    except (FileNotFoundError, NotADirectoryError): return dict(on=False, others=False, stopped=[], damaged=False)
    except (OSError, ValueError, RecursionError): v = None
    if isinstance(v, dict) and type(v.get('on')) is type(v.get('others')) is bool:
        s = v.get('stopped', [])
        if isinstance(s, list) and all(isinstance(g, str) for g in s): return dict(on=v['on'], others=v['others'], stopped=[g for g in GROUPS if g in s], damaged=False)
    return dict(on=True, others=False, stopped=[], damaged=True)


def refused(way, here=False):
    """Whether flight mode, or the switch of its group, stands in this way. here: it leads to another program on this PC, not to the internet."""
    v = state(); return not (here and way in HERE and v['others']) if v['on'] else not here and GROUP.get(way) in v['stopped']


def ask(way, here=False):
    if refused(way, here): raise Grounded(way, '' if not here else 'Flight mode is on, so DENBOX AI did not use %s: it cannot see what another program on this PC sends on. You can allow that in Preferences, Privacy.' % WAYS[way])


def plain(address):
    """An address as the person may see it: without a login in it and without what stands behind “?” or “#”, which can hold words of theirs or a key. '' for one inside this PC."""
    try: u = urllib.parse.urlsplit(str(address)); host = u.hostname or ''; port = ':%d' % u.port if u.port else ''
    except ValueError: return ''
    return '%s://%s%s%s' % (u.scheme, host, port, u.path[:240]) if host and u.scheme in ('http', 'https') and host not in ('127.0.0.1', '::1', 'localhost') else ''


_gate, _open, _told, meter = threading.RLock(), [], [], None


class Pass:
    """The right to be connected, until close()."""
    fd = -1   # the Mac hands a lock on to programs that it starts; here nothing has to be
    def __init__(self, way, here): self.way, self.here, self.to, self.cut, self._ends, self._over = way, here, '', False, [], False

    def at(self, address=''):
        """Says which address it is connected with now, for the sign at the message box."""
        self.to = plain(address); _changed(); return self

    def ends(self, how):
        """What closes the connection when flight mode is turned on. If that has happened already, it is done now."""
        self._ends.append(how)
        if self.cut: self._end(how)
        return self

    def _end(self, how):
        with contextlib.suppress(Exception): how()

    def ground(self):
        self.cut = True
        for how in list(self._ends): self._end(how)

    def check(self):
        """After waiting for an answer: whether it may still be used."""
        if self.cut or refused(self.way, self.here): raise Grounded(self.way)

    def close(self):
        with _gate:
            if self._over: return
            self._over = True; _open.remove(self)
        self._ends = []; _changed()

    def __enter__(self): return self
    def __exit__(self, *e): self.close()


def _changed():
    if meter: meter.changed()


def out(way, here=False, to=''):
    """Before a connection is made. Raises Grounded if flight mode is on. to: the address, for the person to see."""
    ask(way, here); p = Pass(way, here); p.to = plain(to or '')
    with _gate: _open.append(p)
    if refused(way, here): p.ground()   # turned on in this moment
    _changed(); return p


def count(down=0, up=0):
    """Bytes that came in and went out just now."""
    if meter: meter.count(down, up)


def tell(f): _told.append(f)


def shut(v):
    """The ways that nobody may use in this state."""
    return set(WAYS) if v['on'] else {w for g in v['stopped'] for w in GROUPS[g][1]}


def left(ways):
    with _gate: return [w for w in WAYS if w in ways and any(p.way == w and refused(w, p.here) for p in _open)]


def turn(on=None, others=None, wait=6, group=None):
    """The person's press. Written whole or not at all. Returns the state and, in `left`, what could not be ended yet: until that is empty, nobody may say that flight mode is on."""
    if on is others is group is None or any(v is not None and type(v) is not bool for v in (on, others)): raise ValueError('Flight mode is on or off.')
    if group and (len(group) != 2 or group[0] not in GROUPS or type(group[1]) is not bool): raise ValueError('There is no such switch.')
    with _gate:
        AT.mkdir(exist_ok=True); was, new = state(), AT / '.state.tmp'
        with open(new, 'w', encoding='utf-8') as f:
            json.dump(dict(on=was['on'] if on is None else on, others=was['others'] if others is None else others, stopped=[g for g in GROUPS if (not group[1] if group and g == group[0] else g in was['stopped'])], since=time.time()), f)
            f.flush(); os.fsync(f.fileno())
        os.replace(new, AT / 'state.json'); them = [p for p in _open if not p.cut and refused(p.way, p.here)]
    for p in them: threading.Thread(target=p.ground, daemon=True).start()   # one that hangs does not hold up the others
    end = time.monotonic() + wait
    while them and left(shut(state())) and time.monotonic() < end: time.sleep(.02)
    v = look()
    for f in list(_told): f(v)
    return v


def look():
    """For the page: the state, what is still connected although it should not be, and the names of the groups."""
    v = state(); return dict(v, left=left(shut(v)), groups=[[g, name] for g, (name, _) in GROUPS.items()])


def hold(p, thing, sock=lambda c: c.flight_line):
    """Ties a pass to a connection, or to an answer that is read bit by bit: closing one closes both, and flight mode cuts the line, so that a read that waits comes back at once."""
    shut = thing.close; thing.flight_line = None
    if hasattr(thing, 'connect'):   # kept here: http.client lets go of its socket while the answer is still being read
        join = thing.connect
        def connect():
            join(); thing.flight_line = thing.sock
            if p.cut: thing.sock.close(); raise ConnectionAbortedError('flight mode')
        get = thing.getresponse
        def getresponse():
            inside[0] = True   # it closes the connection by itself when the answer is the last one, and the answer is read after that
            try: return get()
            finally: inside[0] = False
        thing.connect, thing.getresponse = connect, getresponse
    inside = [False]
    def close():
        try: shut()
        finally: inside[0] or p.close()
    def cut():
        s = sock(thing); s and socket.socket.shutdown(s, socket.SHUT_RDWR)   # not that of an SSL socket: after it, a read would give the bytes as they came
    thing.close = close; thing.flight = p; p.ends(cut); return thing


def was_cut(thing):
    """Whether flight mode ended this connection, for the words of the error."""
    p = getattr(thing, 'flight', None); return bool(p and p.cut)


class Counted:
    """A connection or an answer whose bytes are counted while it is read; closing it gives the pass back."""
    def __init__(self, thing, go): self._thing, self._go = thing, go
    def __getattr__(self, name): return getattr(self._thing, name)
    def __iter__(self):
        for line in self._thing: count(down=len(line)); yield line
    def __enter__(self): return self
    def __exit__(self, *e): self.close()

    def _took(self, data): count(down=len(data)); return data
    def read(self, *a): return self._took(self._thing.read(*a))
    def read1(self, *a): return self._took(self._thing.read1(*a))
    def readline(self, *a): return self._took(self._thing.readline(*a))

    def close(self):
        try: self._thing.close()
        finally: self._go.close()


class Meter:
    """tell(view) whenever there is something new. view: on [dict(way, to)], down and up in bits per second (None: nothing is measured), total [down, up] in bytes, before [dict(to, way, at)]."""
    def __init__(self, tell, clock=time.time, pace=1):
        self.tell, self.clock, self.pace, self.lock = tell, clock, pace, threading.Lock()
        self.now, self.total, self.rate, self.before, self.said, self.thread, self.over = [0, 0], [0, 0], None, [], None, None, threading.Event()

    def view(self):
        with _gate: on = [dict(way=p.way, to=p.to) for p in _open if not p.here]
        return dict(on=on, down=self.rate and self.rate[0], up=self.rate and self.rate[1], total=list(self.total), before=self.before[::-1])

    def say(self):
        v = self.view()
        with self.lock:
            if v == self.said or self.over.is_set(): return
            self.said = v
        self.tell(v)

    def changed(self):
        with _gate: on = [p for p in _open if not p.here]
        for p in on:
            if p.to and (not self.before or self.before[-1]['to'] != p.to): self.before = [b for b in self.before if b['to'] != p.to][-KEPT + 1:] + [dict(to=p.to, way=p.way, at=self.clock())]
        with self.lock:
            if on and not (self.thread and self.thread.is_alive()) and not self.over.is_set(): self.thread = threading.Thread(target=self.run, daemon=True); self.thread.start()   # only while something is open
        self.say()

    def count(self, down, up):
        with self.lock: self.now[0] += max(0, int(down)); self.now[1] += max(0, int(up))

    def run(self):
        last, quiet = time.monotonic(), None
        while not self.over.wait(self.pace):
            at = time.monotonic()
            with self.lock: got, self.now = self.now, [0, 0]
            self.total = [a + b for a, b in zip(self.total, got)]; self.rate = [round(b * 8 / max(at - last, .001)) for b in got]; last = at
            with _gate: busy = any(not p.here for p in _open)
            quiet = None if busy else quiet or at
            if quiet and at - quiet >= AFTER * self.pace:
                self.rate = None
                with self.lock: self.thread = None
                self.say(); return
            self.say()

    def close(self): self.over.set()


def shared():
    """The one copy of this module in the program: the modules from the Mac load each other as separate copies, and all have to know the same open connections."""
    return sys.modules.setdefault('denbox_flight', sys.modules.get('flight') or types.SimpleNamespace(**globals()))
