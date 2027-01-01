"""A page and a host that lose messages on purpose, and a service that ends or stands still at set places. Everything here is made up but the service itself, which runs as a program of its own as in the app.

The host does what host/Service.cs and host/MainWindow.cs do: a number for each request, one more start with `load` when the service has ended, three in five minutes at most. It is written after them by hand, so a
test with it says nothing about the C# itself; tests/host/Checks.cs is for that.

Run as a program, this file is the service with a stand-in for the model:   python replyplay.py <store.py> <plan as JSON> <other times for replies.POLICY as JSON>
The plan is a list of [place, 'before' or 'after', 'die' or 'hang', which time]. Each entry happens once for the folder, also over several lives of the service."""
import json, os, pathlib, re, subprocess, sys, threading, time

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / 'service')]
ASKED, HURT, STOOD = 'asked.txt', 'hurt-%d', 'stood.txt'
RESTARTS, WITHIN = 3, 300


# ---------------------------------------------------------------- the service that is hurt
class Plan:
    def __init__(self, entries): self.entries, self.count = entries, {}
    def __call__(self, place, when):
        n = self.count[place, when] = self.count.get((place, when), 0) + 1
        for i, (p, w, how, nth) in enumerate(self.entries):
            if (p, w, nth) != (place, when, n) or os.path.exists(HURT % i): continue
            with open(HURT % i, 'x') as f: f.flush(); os.fsync(f.fileno())
            if how == 'die': os._exit(1)
            if place == 'model': return True   # its program can be ended from outside, as the real one
            threading.Event().wait()
    def around(self, owner, name, place):
        real = getattr(owner, name)
        def do(*a, **k): self(place, 'before'); v = real(*a, **k); self(place, 'after'); return v
        setattr(owner, name, do)


def main(store, plan, policy):
    import contextlib, faulthandler
    stood = open(STOOD, 'w', encoding='utf-8'); faulthandler.dump_traceback_later(15, file=stood)   # where each thread stands, if the service does not begin; a test that waits for it in vain says it
    import answers, backends, denbox_service, engine, enginewin, guard, hardware, places, replies, replywin, windows
    from test_answers import StandIn
    hurt = Plan(plan)
    if policy: replies.POLICY.update(policy); replywin.SETTLE = .3; enginewin.Pulse.read, enginewin.Pulse.moving = lambda *_: 1, lambda *_: False   # a look at the program finds that nothing moves
    words = StandIn.words
    def counted(self, q, messages, limit, think):
        with open(ASKED, 'a', encoding='utf-8') as f: f.write(json.dumps(q) + '\n')
        if hurt('model', 'before'): self.gone.wait(); raise engine.Stopped()
        for s in words(self, q, messages, limit, think): yield s; hurt('model', 'after')
    StandIn.words = counted
    @contextlib.contextmanager
    def still(path):
        with open(path, 'rb') as f: yield f
    pathlib.Path('m.gguf').write_bytes(b'made up')
    guard.Model, guard.take_back, guard.here, places.still, places.ready = StandIn, lambda *a: None, lambda: 'this PC', still, lambda path: path
    hardware.memory = lambda: dict(total=16 << 30, free=8 << 30, commit_free=9 << 30)
    backends.chosen, backends.known = lambda *_: dict(runtime='llama-cpu', path=os.path.abspath('m.gguf'), name=backends.MODELS[0]['name']), lambda f, stopped=None: True
    opened = windows.store
    def made(path): got = opened(path); hurt.around(got[0], 'insert', 'insert'); return got
    windows.store = made
    hurt.around(answers.Answers, 'ask', 'ask'); hurt.around(answers.Answers, 'finish', 'finish'); hurt.around(answers.Answers, 'save', 'save'); hurt.around(answers.Answers, 'stop', 'stop')
    return denbox_service.main(store)


# ---------------------------------------------------------------- the host and the page
class Watch:
    """host/Watch.cs once more, with its own numbers. contracts/cases.json has what both must say, and tests/host/Checks.cs asks the other one."""
    CODE = (HERE.parent / 'host/Watch.cs').read_text('utf-8')
    N = {k: int(v.replace('_', '')) for k, v in re.findall(r'(\w+) = ([\d_]+)', re.search(r'const int (.*);', CODE)[1])}; QUICK = set(re.findall(r'"(\w*)"', re.search(r'Quick = \[(.*)\];', CODE)[1]))
    def __init__(self): self.looked, self.since, self.told = -1, 0, False
    def next(self, now, heard, open, answering):
        n = self.N
        if not open and not answering: self.looked, self.told = -1, False; return 'rest'
        if self.looked < 0 or now - self.looked > 5 * n['Every']: self.since = now
        self.looked = now
        if heard > self.since: self.since, self.told = heard, False
        quiet = now - self.since
        if 'beat' not in open: return 'ask' if quiet >= n['Every'] else 'nothing'
        if quiet >= n['Long' if not set(open) <= self.QUICK else 'Stop' if 'stop' in open else 'Gone']: self.looked = -1; return 'end'
        if quiet < n['Slow'] or self.told: return 'nothing'
        self.told = True; return 'tell'


class Window:
    """`lose(way, what, times)`: way 'out' for messages of the page, 'in' for what comes to it; what(body or page) says which. `twice` is the same for messages that come two times."""
    def __init__(self, folder, plan=(), store=HERE.parent / 'upstream' / 'store.py', policy=None, watch=0):
        """policy: other times for the service. watch: so many times faster the host looks after it; 0: not at all."""
        self.policy, self.draws, self.ends, self.first = json.dumps(policy or {}), True, 0, time.monotonic()
        self.folder, self.plan, self.store = pathlib.Path(folder), json.dumps(list(plan)), str(store)
        self.losses, self.doubles, self.lost, self.pages, self.notices, self.replies = [], [], [], [], [], {}
        self.rows, self.room, self.rooms, self.restarts, self.failed, self.closing, self.lock = [], None, [], [], False, False, threading.RLock()
        self.answering, self.last = False, 0; self.start()
        if watch: self.fast = watch; threading.Thread(target=self.look, daemon=True).start()

    # ---- as host/MainWindow.LookAfter
    def look(self):
        w = Watch(); now = lambda: int((time.monotonic() - self.first) * 1000 * self.fast)
        while not self.closing and not self.failed:
            time.sleep(w.N['Every'] / 1000 / self.fast)
            with self.lock: open = list(self.open.values())
            what = w.next(now(), int((self.last - self.first) * 1000 * self.fast) if self.last else 0, open, self.answering)
            if what == 'ask': self.send(dict(action='beat'))
            if what == 'tell': self.to_page(dict(notice='DENBOX AI does not answer at the moment.'))
            if what == 'end': self.ends += 1; self.p.kill()

    # ---- as host/Service.cs
    def start(self):
        self.number, self.open = 0, {}
        self.p = p = subprocess.Popen([sys.executable, '-X', 'utf8', '-B', str(HERE / 'replyplay.py'), self.store, self.plan, self.policy], cwd=self.folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.reader = threading.Thread(target=self.read, args=(p,), daemon=True); self.reader.start(); self.send(dict(action='load'))

    def send(self, body):
        import contract
        with self.lock:
            self.number += 1; n = self.number; self.open[n] = body['action']
            try: self.p.stdin.write(contract.line(type='request', id=n, body=body) + b'\n'); self.p.stdin.flush()
            except (OSError, ValueError): pass   # the reader notices that it is gone, or has closed it already
        return n

    def read(self, p):
        import contract
        for raw in p.stdout:
            v = contract.answer(raw.rstrip()); self.last = time.monotonic()
            if v['type'] == 'ready': continue
            if v['type'] != 'step': self.open.pop(v['id'], None); self.replies[self.p.pid, v['id']] = v.get('pages', v.get('code'))
            for page in v.get('pages', ()): self.to_page(page)
        if not self.closing: self.ended()

    def ended(self):
        """MainWindow.Ended."""
        now = time.monotonic(); self.p.wait(10); self.restarts = [t for t in self.restarts if now - t <= WITHIN]
        if len(self.restarts) == RESTARTS: self.failed = True; return
        self.restarts.append(now)
        with self.lock: self.p.stdin.close() if not self.p.stdin.closed else None; self.p.stdout.close(); self.start()
        self.to_page(dict(notice='A part of DENBOX AI stopped and was started again. Check your last step, and do it again if it is missing.', stay='restart'))

    # ---- the page
    def lose(self, way, what=lambda x: True, times=1): self.losses.append([way, what, times])
    def twice(self, way, what=lambda x: True, times=1): self.doubles.append([way, what, times])
    @staticmethod
    def hit(rules, way, x):
        for r in rules:
            if r[0] == way and r[2] and r[1](x): r[2] -= 1; return True
        return False

    def to_page(self, page):
        if self.hit(self.losses, 'in', page): self.lost.append(page); return
        for _ in range(1 + self.hit(self.doubles, 'in', page)): self.heard(page)

    def heard(self, page):
        self.pages.append(page)
        if 'rows' in page or 'stream' in page or 'status' in page: self.answering = 'rows' not in page
        if 'notice' in page: self.notices.append(page['notice'])
        if 'rows' in page: 
            self.rows, self.room, self.rooms = page['rows'], page['current'], page['rooms']; texts = {r[0]: r[2] for r in self.rows}
            for turn, revision in page.get('awaits') or () if self.draws or page.get('plain') and self.draws is None else ():
                if texts.get(turn) is not None: self.send(dict(action='engine', op='drawn', id=1, data=json.dumps(dict(turn=turn, revision=revision, chars=len(texts[turn])))))

    def post(self, **body):
        """A message of the page. The number of the request, or None when it went lost."""
        if self.hit(self.losses, 'out', body): self.lost.append(body); return None
        for _ in range(1 + self.hit(self.doubles, 'out', body)): n = self.send(body)
        return n

    def ask(self, q, **more): return self.post(**(dict(action='ask', q=q, room=self.room, files=[]) | more))

    # ---- for the tests
    def until(self, what, seconds=20):
        end = time.monotonic() + seconds
        while not (v := what()):
            if time.monotonic() > end: raise AssertionError('it did not happen: %s' % dict(rows=[r[:3] for r in self.rows], notices=self.notices, open=self.open, restarts=len(self.restarts)))
            time.sleep(.02)
        return v
    def heard_of(self, kind): return [p[kind] if kind in p else p['reply'][kind] for p in list(self.pages) if kind in p or kind in p.get('reply', ())]
    def receipt(self, mid, n=1): return self.until(lambda: [r for r in self.heard_of('receipt') if r['mid'] == mid][n - 1:])[0]
    def line(self): return (self.heard_of('line') or [dict(text='')])[-1]
    def ready(self):
        try: self.until(lambda: self.room)
        except AssertionError as e: raise AssertionError('%s The service: %s, and it stood at: %s' % (e, 'ended' if self.p.poll() is not None else 'runs', (self.folder / STOOD).read_text('utf-8') if (self.folder / STOOD).exists() else 'nothing of it had begun')) from None
        return self
    def done(self, n=1): return self.until(lambda: len(self.rows) >= n and self.rows[-1][2] is not None and self.rows[-1][2])
    def asked(self):
        """Every question that reached the model, over all lives of the service."""
        try: return [json.loads(l) for l in (self.folder / ASKED).read_text('utf-8').splitlines()]
        except FileNotFoundError: return []
    def saved(self, what="question,response,partial", table="turns", order="id"):
        import sqlite3
        db = sqlite3.connect(self.folder / 'history.db')
        try: return db.execute(f'select {what} from {table} order by {order}').fetchall()
        finally: db.close()
    def end(self):
        """Closes as the host does. One that hangs is ended by force, by its own number."""
        self.closing = True
        try: self.p.stdin.close()
        except OSError: pass
        try: self.p.wait(8)
        except subprocess.TimeoutExpired: self.p.kill(); self.p.wait(10)
        self.reader.join(10); self.p.stdout.close()


if __name__ == '__main__': sys.exit(main(sys.argv[1], json.loads(sys.argv[2]), json.loads(sys.argv[3])))
