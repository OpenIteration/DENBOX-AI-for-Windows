"""The only way in which the app runs the model engine: in an AppContainer without any capability (docs/proposals/engine-fence.md). There is no other
way around it: when the container cannot be made or used, nothing is started, and the person is told.

The container may read the app's own program files, which are no secret, and one model file at a time. For that the model file gets one more entry in
its list of rights. What the list was before is written down first, so that also the next start can take the entry back after a crash.

The model of the person and the built-in engine (builtin.py) can run at the same time. Each has a container and a record of its own, so neither can look into the other, and the end
of one takes nothing away from the other, also when both have the same file."""
import contextlib, hashlib, json, os, pathlib, platform, secrets, sys, threading

import container, engine, places

NAME = 'DENBOX.AI.Engine'
OPENED = 'opened-model.json'   # in the data folder, see written(). In no backup
BUILTIN = 'DENBOX.AI.Builtin'   # the container of the built-in engine
BOXES = {NAME: OPENED, BUILTIN: 'opened-builtin.json'}   # {container: its record}
changing = threading.RLock()   # a list of rights is read, changed and written back, so only one thread at a time does that
APP = pathlib.Path(__file__).resolve().parent.parent
NOT_MADE = 'Windows did not let DENBOX AI make the protected place in which models run, so the model was not started.'
NOT_OPENED = 'The model could not be opened for its protected place, so it was not started. Copy the file into a folder of your own on a disk of this PC, for example Documents, and choose it there.'
LINE, WHOLE = 1 << 20, 1 << 18   # the longest line and the longest answer that are believed; what comes out of the container is not trusted


def here():
    """Stands for this user on this PC. It is a number only, so the record names nobody."""
    return hashlib.sha256(platform.node().encode() + b'\0' + container.person()).hexdigest()


def written(name=NAME):
    """{path: (rights before, rights with our entry)}. A record from another PC or user, as in a copied data folder, is about other files and does not count."""
    try:
        with open(BOXES[name], encoding='utf-8') as f: v = json.load(f)
        return {str(p): (bytes.fromhex(e['before']), bytes.fromhex(e['ours'])) for p, e in v['files'].items()} if v['here'] == here() else {}
    except FileNotFoundError: return {}
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as e:
        print('the record of opened models cannot be read:', type(e).__name__, file=sys.stderr, flush=True)
        return {}


def write(all, name=NAME):
    record = BOXES[name]
    if not all: return pathlib.Path(record).unlink(missing_ok=True)
    new = f'{record}.{secrets.token_hex(4)}.tmp'
    with open(new, 'x', encoding='utf-8') as f:
        json.dump(dict(here=here(), files={p: dict(before=a.hex(), ours=b.hex()) for p, (a, b) in all.items()}), f)
        f.flush(); os.fsync(f.fileno())
    os.replace(new, record)


def take_back(*names):
    """Takes back every entry on the records of these containers, or of all: after each use, and at the start for what a crash left. A record cannot do more than that, whoever wrote it:
    the old list comes back only when it differs from the present one by nothing but our own container's entry. Otherwise, as when the person has changed the
    rights in between, that entry is taken out and all others stay."""
    with changing:
        for name in names or BOXES: back(name)


def back(name):
    if not os.path.exists(BOXES[name]): return
    all = left = written(name)
    try:
        sid = container.known(name) if all else b''
        for path, (before, ours) in all.items():
            try:
                now = container.rights(path)
                if now == ours and container.without(ours, sid) == container.without(before, sid): container.set_rights(path, before)
                elif now != before: container.set_rights(path, container.without(now, sid))
            except FileNotFoundError: pass   # the file is gone, or its disk
            except OSError as e:
                print('the rights of a model could not be taken back yet:', type(e).__name__, number(e), file=sys.stderr, flush=True)
                continue
            left = {p: e for p, e in left.items() if p != path}
        if not left or left != all: write(left, name)
    except OSError as e: print('the record of opened models cannot be written:', type(e).__name__, file=sys.stderr, flush=True)   # the next start looks again


def open_model(path, sid, name=NAME, more=()):
    """`more`: files that belong to this model and are opened with it."""
    with changing:
        take_back(name)   # what could not be taken back before; the list from now on must not hold an old entry of ours
        for one in (path, *more):
            before = container.rights(one)
            ours, all = container.with_entry(before, sid, container.READ), written(name)
            write(all | {one: (before, ours)}, name)   # first the record, then the change
            container.set_rights(one, ours)
            if (now := container.rights(one)) != ours: write(all | {one: (before, now)}, name)


def number(e): return getattr(e, 'winerror', None) or getattr(e, 'errno', None) or 0


def open_app(sid, parts=('runtime', 'engine', 'service')):
    """The app's own files, for good: they are its programs, the same on every PC, and they are removed with it. In Program Files, Windows has opened them to all containers already."""
    with changing:
        for part in parts:
            for p in (APP / part, *(APP / part).rglob('*')):
                raw = container.rights(p)
                if sid not in raw and container.EVERY_CONTAINER not in raw: container.set_rights(p, container.with_entry(raw, sid, container.RUN))


class Model:
    """One model in the container, to be used with `with`. One thread asks. Any thread may stop() an answer, or close(), from the first moment on, and that ends everything in the container.
    `box`: the name of the container. `behind`: with a lower priority."""

    def __init__(self, path, context, box=NAME, adapter=None, behind=False):
        self.path, self.context, self.box, self.adapter, self.behind = path, context, box, adapter, behind
        self.lock, self.closed, self.run, self.job = threading.Lock(), False, None, None
        self.writing, self.number, self.answer = threading.Lock(), 0, 0   # `answer`: the number of the one that is being written, 0 for none

    def __enter__(self):
        try: self.start()
        except BaseException: self.__exit__(); raise
        return self

    def __exit__(self, *_):
        self.close()
        with self.lock: run, self.run = self.run, None
        if run:
            for pipe in (run.stdin, run.stdout):
                with contextlib.suppress(OSError): pipe.close()
            container.kernel.CloseHandle(run.handle)
        take_back(self.box)

    def python(self): return [sys.executable, '-I', '-S', '-B', '-X', 'utf8', str(APP / 'service' / 'between.py')]

    def start(self):
        """Returns when the model can answer."""
        made = False
        try:
            box = container.Container(self.box)
            sid = container.raw(box.sid)
            open_app(sid)
            made = True
            open_model(places.ready(self.path), sid, self.box, [places.ready(self.adapter)] if self.adapter else [])
            made = False
            own = os.path.join(box.folder, 'Temp')
            # Windows wants LOCALAPPDATA here and gives the program the container's own folder instead.
            env = {k: os.environ[k] for k in engine.KEPT if k in os.environ} | dict(LOCALAPPDATA=os.environ['LOCALAPPDATA'], TEMP=own, TMP=own)
            job = container.job()
            with self.lock:
                self.job = job
                if self.closed: raise engine.Stopped()
                self.run = container.Process(self.python(), env, APP / 'service', box, job, **(dict(behind=True) if self.behind else {}))
            try: where = self.hear().get('container')
            except engine.EngineError: raise PermissionError('the go-between does not start') from None
            if where != box.text: raise PermissionError('the go-between is not inside')
        except (OSError, KeyError) as e:
            print('the rights of a model could not be changed:' if made else 'the container:', type(e).__name__, number(e) or e.args[0], file=sys.stderr, flush=True)
            raise engine.EngineError(NOT_OPENED if made else NOT_MADE) from None
        self.tell(engine=str(APP / 'engine'), model=self.path, context=self.context, **(dict(adapter=self.adapter) if self.adapter else {}))
        self.ended(self.hear())

    def tell(self, **x):
        try:
            with self.writing: self.run.stdin.write(json.dumps(x).encode() + b'\n'); self.run.stdin.flush()
        except (OSError, ValueError, AttributeError): pass   # it is gone; hear() says why

    def hear(self):
        """The next thing the go-between says. Everything else that comes through the pipe is passed over."""
        try:
            while line := self.run.stdout.readline(LINE):
                if not line.startswith(b'{'): continue
                v = json.loads(line)
                if isinstance(v, dict): return v
        except (OSError, ValueError, RecursionError): pass
        if self.closed: raise engine.Stopped()
        raise engine.EngineError(engine.BROKEN)

    def ended(self, v):
        why = v.get('end')
        if self.closed or v.get('stopped') is True: raise engine.Stopped()
        if why == '': return
        if not isinstance(why, str): raise engine.EngineError(engine.BROKEN)
        raise (engine.TooLong if v.get('long') is True else engine.EngineError)(' '.join(why.split())[:300])

    def stream(self, messages, limit, think=False, vary=0.0, goes_on=False, schema=None):
        """The answer, step by step, as engine.Model gives it."""
        self.number += 1
        try: yield from self.steps(messages, limit, think, vary, goes_on, schema)
        finally: self.answer = 0

    def steps(self, messages, limit, think, vary=0.0, goes_on=False, schema=None):
        self.tell(answer=self.number, messages=messages, limit=limit, think=think, vary=vary, goes_on=goes_on, **({} if schema is None else dict(schema=schema)))
        self.answer = self.number   # not before: a stop for an answer that the go-between does not know yet would be lost
        size = 0
        while 'step' in (v := self.hear()):
            try: s = engine.Step(*v['step'])
            except TypeError: raise engine.EngineError(engine.BROKEN) from None
            if [type(x) for x in s] not in ([str, bool, int, float, int, bool, int], [str, bool, int, int, int, bool, int]): raise engine.EngineError(engine.BROKEN)
            size += len(s.text)
            if size > WHOLE: raise engine.EngineError(engine.BROKEN)
            yield s
        self.ended(v)

    def stop(self):
        """Ends the answer that is being written; the model stays loaded. False when there is none, as while it loads."""
        n = self.answer
        if n: self.tell(stop=n)
        return bool(n)

    def alive(self):
        run = self.run
        return bool(run) and not self.closed and run.poll() is None

    def spent(self):
        """Seconds of processor time that the engine has used so far, or None."""
        with self.lock:
            try: return container.spent(self.job) if self.job else None
            except OSError: return None

    def close(self):
        """Ends the engine and the go-between. Their memory is free when this returns."""
        with self.lock:
            self.closed, job, self.job = True, self.job, None
            if job: container.kernel.CloseHandle(job)   # and with it everything in the job
            if self.run: self.run.wait(10)
