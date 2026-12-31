"""The built-in engine: a small model that comes with the app and does the thinking of DENBOX AI for itself. It is not the model of the person. It has a process, a container, a key and
records of its own, never reads or writes which model was chosen (active-model.json), and never answers in a chat. What it is asked and what becomes of its answer is decided elsewhere.

    e = Engine()                         nothing is read or started yet
    e.start('4b'), e.start('8b')         loads that model. Another one of its own goes first, so there are never two. Raises Cannot
    e.ask(messages, limit, schema)       one Answer, or Cannot. The engine is held to the form while it writes
    e.stop()                             gives up the answer that is being written. The model stays loaded
    e.leave(), e.close()                 ends it now, so that its memory is free; and for good
    e.make(job)                          the model for serve(make, …) of brainworker.py
    e.worker(gone)                       the same as an object with send, next and close, which speaks the lines of brainworker.py. For Brain(start=…) of brain.py
    e.brain(folder)                      the Brain of brain.py with this engine. It is not asked when its decision could not come in time (timely())
    e.last                               seconds that the last start, the first answer after it and the last answer took

It yields. It is not started when memory is short or not known, or while the model of the person is loaded into memory; it goes when that model needs the room (loaded.py), when memory gets
short, before the PC sleeps, and after a while without a question. It runs with a lower priority. That does not make it free: without a graphics card a small model of the person wrote at
about 60 % of its speed while this one was deciding (docs/ENGINES.md). So it is better asked when no answer is being written.

Its files lie in `builtin` beside the program (enginefile.py). The last ones that worked get a second name in the data folder, so that an update with a damaged file leaves an engine that works."""
import contextlib, hashlib, json, os, pathlib, queue, sys, threading, time
from typing import NamedTuple

import backends, brainworker, engine, enginefile, guard, loaded, macparts, memory, places

(FOLDER, KEPT), NOTES = backends.OWN, 'notes.json'   # in the app; in the data folder; in KEPT: what a check of the files has found, see Engine.note()
WINDOW, ANSWER = 4096, 700   # tokens of a request and its answer together; of an answer
IDLE, LOOK = 75, 10          # seconds without a question until it goes. brain.py ends it after 60 by itself; how often this and the memory are looked at while it is loaded
AGAIN = 600                  # seconds after which an engine that was too slow is tried again: the PC may have been busy
LEAVES = 1 << 30             # bytes that stay free beside it at least, or a sixteenth of the memory if that is more
# brainworker.py knows by the words "not enough memory" that an engine had no room and did not break
SAYS = dict(not_here='The built-in engine is not in this copy of DENBOX AI.', larger='The larger model of the built-in engine is not in this copy of DENBOX AI, or it is damaged.', memory='There is not enough free memory for the built-in engine now.',
            unknown='Windows does not say how much memory is free. That counts as not enough memory for the built-in engine.', person='Your own model is being loaded and goes first, so there is not enough memory for the built-in engine now.', room='There was not enough memory for both, so the built-in engine made room.', broken='The built-in engine does not work now.',
            slow='The built-in engine is too slow on this PC for this, so it was not asked.', stopped='Stopped.', long='There was too much to look at.')


class Cannot(ValueError):
    """kind: not_here, memory, broken, stopped or long. The text is for the person."""
    def __init__(self, kind, says=''): super().__init__(says or SAYS[kind]); self.kind = kind


class Answer(NamedTuple):
    text: str
    cut: bool       # it reached its limit
    tokens: int
    speed: float    # tokens in a second
    read: int       # tokens of the request


class Engine:
    """start() and ask() block and take turns; all others may be called by any thread at any time. `busy`: whether the model of the person is being loaded. `leaving`: called first when
    the engine has to go, so that brain.py knows why (Brain.leave)."""

    def __init__(self, data='.', app=None, busy=lambda: False, leaving=lambda: None):
        self.app, self.kept, self.busy, self.leaving = pathlib.Path(app or guard.APP / FOLDER), enginefile.Kept(pathlib.Path(data) / KEPT, os.link), busy, leaving
        self.turn, self.lock, self.over = threading.Lock(), threading.RLock(), threading.Event()
        self.model = self.held = self.level = self.checking = None; self.size = self.before = 0; self.used = 0.0; self.count = self.asking = 0; self.fresh, self.noted = True, 0.0; self.away = self.old = self.settled = False; self.last = {}   # `asking`: the number of the answer that is being written, 0 for none; `old`: the files are the ones from before; `settled`: there is nothing left to check

    # ---- its files

    def found(self):
        """What enginefile.look() says about the files to use, and `kept`: whether they are the ones from before the last update."""
        had = self.notes().get(stamp(self.app))
        if had not in (None, 'ok', 'part'):
            old = self.kept.use(self.kept.folder / 'none', engine.VERSION)
            return old if old['ok'] else dict(ok=False, kind=had, say=enginefile.SAYS.get(had, SAYS['broken']), kept=False)
        at = self.kept.use(self.app, engine.VERSION)
        if had == 'part' and at['ok'] and not at['kept']:   # the larger one has the right size and is damaged all the same
            first = at['manifest']['models'][0]['level']; at = dict(at, kind='part', say=enginefile.SAYS['part'], models={first: at['models'][first]})
        return at

    def folder(self):
        """The folder with the manifest and the files that are used now. For brain.py (assets)."""
        at = self.found(); return pathlib.Path(at['path']).parent if at['ok'] else self.app

    def notes(self):
        try: v = json.loads((self.kept.folder / NOTES).read_text('utf-8')); return v if isinstance(v, dict) else {}
        except (OSError, ValueError, RecursionError): return {}

    def note(self, mark, kind):
        """What a check of the whole files has found: 'ok', 'part', or what is wrong. It counts for exactly these files with this version of llama.cpp (stamp), so a repair begins anew."""
        with contextlib.suppress(OSError):
            self.kept.folder.mkdir(parents=True, exist_ok=True); new = self.kept.folder / (NOTES + '.part')
            new.write_text(json.dumps(dict([*((k, v) for k, v in self.notes().items() if k != mark), (mark, kind)][-8:])), 'utf-8'); places.patient(os.replace, new, self.kept.folder / NOTES)

    def settle(self, worked):
        """After the first answer, or when the model does not start: reads the whole files of this version once, beside the work. If they are whole and it worked, they are the ones to go back
        to. If not, the ones from before are used from now on."""
        with self.lock:
            if self.settled or self.checking and self.checking.is_alive() or self.over.is_set(): return
            self.checking = threading.Thread(target=self.check, args=(worked,), daemon=True); self.checking.start()

    def check(self, worked):
        mark = stamp(self.app); kind = self.notes().get(mark); old = self.kept.look()
        if kind is None:
            kind = enginefile.check(self.app, self.over.is_set)['kind']
            if kind == 'stopped' or stamp(self.app) != mark: return   # another time
            if not worked and kind in ('ok', 'part'):   # the files are whole, and it does not work all the same. Without another one it is tried again, for it may have been something else
                if not old['ok'] or same(old['manifest'], enginefile.look(self.app).get('manifest')): return
                kind = 'fails'
            self.note(mark, kind)
            if kind not in ('ok', 'part'): print('the built-in engine:', kind, file=sys.stderr, flush=True); self.end()
        if worked and kind == 'ok': self.kept.keep(self.app)
        self.settled = worked

    # ---- its memory

    def cost(self, files):
        """Bytes that it takes, at most and at least, worked out as for every model."""
        m = memory.look(files['path']); more = os.path.getsize(files['adapter']) if files['adapter'] else 0
        return memory.need(m, WINDOW) + more, memory.fit(m, WINDOW, 0)['low'] + more

    def enough(self, need):
        """(whether it may take that much now, why not). What it has itself counts as free."""
        now, total = memory.free()
        if self.busy(): return False, SAYS['person']
        if now is None or not total: return False, SAYS['unknown']
        return now + self.holds() - need >= max(LEAVES, total / 16), SAYS['memory']

    def pace(self, level, gb=None):
        """The same for Brain(pace=…)."""
        try: at = self.found(); return self.enough(self.cost(at['models'][level])[0])
        except (OSError, KeyError, ValueError): return False, SAYS['larger' if level != '4b' else 'not_here']

    def holds(self):
        """Bytes that would be free again without it, at least. While it loads: what is gone since then."""
        size, before = self.size, self.before
        if not self.model or self.held: return size
        now = memory.free()[0]; return 0 if now is None else max(0, min(size, before - now))

    def room(self, need):
        """The model of the person is about to be loaded and needs so many bytes. Unless it is sure that there is room for both, the engine goes."""
        if self.model and (not self.held or (now := memory.free()[0]) is None or now < need): self.leave()

    # ---- start, ask, stop

    def ready(self): return bool(self.held) and self.model.alive()

    def start(self, level='4b', context=WINDOW):
        """Returns when this model can be asked."""
        with self.turn:
            if self.over.is_set(): raise Cannot('stopped')
            if self.ready() and self.level == level and self.model.context == context: self.used = time.monotonic(); return
            at = self.found()
            if not at['ok']: raise Cannot('not_here' if at['kind'] in ('absent', 'missing') else 'broken', at['say'])
            files = at['models'].get(level)
            if not files: raise Cannot('not_here', SAYS['larger'])
            try: need, size = self.cost(files)
            except (OSError, ValueError): raise Cannot('broken') from None
            can, why = self.enough(need)
            if not can: raise Cannot('memory', why)
            self.drop(); began = time.perf_counter()
            self.load(level, files, context, size, at['kept']); self.took(level, 'load', began); self.fresh = True

    def load(self, level, files, context, size, old):
        self.before, self.size, self.old, self.away, began = memory.free()[0] or 0, size, old, False, time.perf_counter()
        self.model, self.level = guard.Model(files['path'], context, guard.BUILTIN, files['adapter'], True), level
        try:
            with contextlib.ExitStack() as held:
                for f in files.values():
                    if f: held.enter_context(places.still(f))   # nobody can change them while this is open
                if self.over.is_set() or self.busy(): self.away = True; raise engine.Stopped()
                held.enter_context(self.model); self.held = held.pop_all()
        except engine.Stopped: self.took(level, 'load', began, False); self.drop(); raise Cannot(*self.gone()) from None
        except (engine.EngineError, places.Refused, OSError) as e:
            self.drop(); short = 'not enough free memory' in str(e)
            if not short and not old and str(e) not in (guard.NOT_MADE, guard.NOT_OPENED, engine.NO_ENGINE, engine.MISSING): self.settle(False)   # those say nothing about the model
            raise Cannot('memory' if short else 'broken') from None
        self.used = time.monotonic()
        threading.Thread(target=self.watch, args=(self.model,), daemon=True).start()

    def ask(self, messages, limit=ANSWER, schema=None, stopped=lambda: False):
        """One answer without reasoning before it; the same request gets the same answer. `stopped`: whether it was given up before it began. After that there is stop()."""
        with self.turn:
            if not self.ready(): self.drop(); raise Cannot(*self.gone())
            said, last, began = [], None, time.perf_counter(); run = self.model.stream(messages, limit, schema=schema); self.count += 1; self.asking = self.count
            try:
                if stopped(): raise Cannot('stopped')
                for last in run:
                    if not last.thought: said.append(last.text)
            except engine.Stopped:
                self.took(self.level, 'first' if self.fresh else 'answer', began, False); raise Cannot('stopped') if self.model.alive() else Cannot(*self.gone()) from None
            except engine.TooLong: raise Cannot('long') from None
            except engine.EngineError:
                self.drop(); raise Cannot('broken') from None
            finally:
                self.asking = 0; run.close(); self.used = time.monotonic()
                if self.model and not self.model.alive(): self.drop()
            if last is None: raise Cannot('broken')
            self.took(self.level, 'first' if self.fresh else 'answer', began); self.fresh = False
        if not self.old: self.settle(True)
        return Answer(''.join(said), last.cut, last.tokens, round(last.speed, 1), last.prompt)

    def stop(self, number=None):
        """Gives up the answer that is being written now, or the one with this number. True when an answer was being written. A moment after it was asked, the go-between may not know of it yet; then this waits for that moment."""
        was, number = False, number or self.asking
        for _ in range(100):
            m = self.model
            if not number or self.asking != number or not m: return was
            was = True
            if m.stop(): return True
            time.sleep(.01)
        return was

    def took(self, level, what, began, whole=True):
        """Notes how long it took. What was given up in the middle took at least so long."""
        s, now = round(time.perf_counter() - began, 3), time.monotonic()   # the other clock of Windows goes in steps of 16 ms
        if self.last.get('level') != level: self.last = dict(level=level)
        self.last[what] = s if whole else max(s, self.last.get(what) or 0); self.noted = now

    def timely(self, seconds, level='4b'):
        """Whether a decision can come within so many seconds, as far as is known. The first one after a start takes longest: the model is loaded, and the words that every request begins with
        are read; later the engine knows them. A PC that was too slow is tried again after a while."""
        v = self.last
        if v.get('level') != level or time.monotonic() - self.noted > AGAIN: return True
        if self.ready() and self.level == level and not self.fresh: return (v.get('answer') or 0) * 1.1 <= seconds
        return ((v.get('load') or 0) + (v.get('first') or 0)) * 1.1 <= seconds

    # ---- its end

    def gone(self): return ('stopped',) if self.over.is_set() else ('memory', SAYS['room']) if self.away else ('broken',)

    def drop(self):
        """Only with the turn. Afterwards its memory is free, and its files are not held and have the rights they had."""
        with self.lock: held, m, self.held, self.model, self.level, self.size = self.held, self.model, None, None, None, 0
        if m: m.close()
        if held: held.close()

    def end(self):
        end = time.monotonic() + 15
        while True:
            m = self.model
            if m: m.close()   # whoever has the turn now is through at once
            if self.turn.acquire(timeout=.1): break
            if time.monotonic() > end: return
        try: self.drop()
        finally: self.turn.release()

    def leave(self):
        """Ends it now, whatever it is doing; it may be started again later. When this returns, its memory is free."""
        if not self.model: return
        self.away = True
        try: self.leaving()
        finally: self.end()

    def close(self):
        """For good: at the end of the app, before a restore and before a removal."""
        self.over.set(); self.end()
        t = self.checking
        if t and t is not threading.current_thread(): t.join(15)

    def watch(self, model):
        """Runs only while this model is loaded."""
        while not self.over.wait(LOOK):
            if self.model is not model: return
            if loaded.short(): return self.leave()
            if not self.asking and time.monotonic() - self.used > IDLE and self.turn.acquire(blocking=False):
                try:
                    if self.model is model and time.monotonic() - self.used > IDLE: return self.drop()
                finally: self.turn.release()

    # ---- for brain.py

    def brain(self, folder='.', **more):
        """A Brain of brain.py with this engine: it yields and it is asked only if the answer can come in time. After an update that went wrong a new one is needed (found())."""
        B, e = macparts.load('brain.py'), self
        class Timely(B['Brain']):
            def decide(self, request, deadline, stop=None, level='4b'):
                return super().decide(request, deadline, stop, level) if e.timely(deadline - self.clock(), level) else B['Refusal']('late', SAYS['slow'], level=level, tokens=0, seconds=0.0, tries=0)
        b = Timely(folder, self.folder(), start=lambda: self.worker(B['Gone']), pace=self.pace, **more); self.leaving = b.leave; return b

    def make(self, job, stopped=lambda: False, ended=lambda: False):
        """The model that brainworker.py asks for with {"model", "context", …}, loaded. Only the name of the file counts: where it lies is for the engine to say."""
        name = os.path.basename(str(job.get('model')))
        for folder in (self.folder(), self.app):
            for m in (enginefile.look(folder).get('manifest') or dict(models=[]))['models']:
                if m['file'] == name: return Held(self, m['level'], min(WINDOW, job.get('context') or WINDOW), stopped, ended)
        raise Cannot('not_here')

    def worker(self, gone=EOFError): return Worker(self, gone)


class Held:
    """The model as brainworker.py wants it from make(job). If it has rested meanwhile, it is loaded again. `stopped`: whether the request was given up; `ended`: whether nobody waits any more."""
    pid = None   # there is no process here that could be ended from outside; the go-between and llama-server.exe are in the container and its job (guard.py)

    def __init__(self, engine, level, context, stopped, ended):
        self.engine, self.level, self.context, self.stopped, self.ended = engine, level, context, stopped, ended; self.load()

    def load(self):
        if not self.ended(): self.engine.start(self.level, self.context)
        if self.ended(): self.close(); raise Cannot('stopped')   # it was closed while the start began

    def count(self, messages):
        """About how many tokens these are, rather too many: a digit is one, three other letters of English are one, and other writing takes more. The engine itself counts in the end."""
        text = ''.join(m['content'] for m in messages); digits = sum(c in '0123456789' for c in text); plain = sum(c < '\x80' for c in text) - digits
        return digits + plain // 3 + (len(text.encode('utf-8', 'replace')) - plain - digits) // 2

    def stream(self, messages, limit, schema=None):
        """The whole answer in one step."""
        self.load()
        try: a = self.engine.ask(messages, limit, schema, self.stopped)
        except Cannot as e:
            if e.kind == 'long': raise Schema(e.kind) from None
            if e.kind != 'stopped' or not self.stopped(): raise
            a = Answer('', False, 0, 0.0, 0)   # brainworker.py knows itself that it was given up
        yield engine.Step(a.text, False, a.tokens, a.speed, a.read, a.cut)

    def close(self): self.engine.end()


class Schema(Cannot):
    """brainworker.py knows this name: the request is at fault, and the engine can go on."""


class Worker:
    """What brain.py wants from start(): send(v), next(seconds), close() and pid. The talk itself is that of brainworker.py, the same file as in the Mac app; it runs here on a thread, because
    what it guards against on the Mac, a harmful model file, is in the container here. `gone`: what is raised when it has ended (brain.Gone)."""
    pid = None

    def __init__(self, engine, gone):
        self.engine, self.gone, self.todo, self.said, self.ended, self.asked, self.stops = engine, gone, queue.Queue(), queue.Queue(), False, [], set()
        threading.Thread(target=self.run, daemon=True).start()

    def send(self, v):
        if self.ended: raise self.gone()
        self.todo.put(v)

    def next(self, wait):
        """What it says next, or None if nothing came in this time."""
        try: v = self.said.get(timeout=wait)
        except queue.Empty: v = None
        if v is None and self.ended and self.said.empty(): raise self.gone()
        return v

    def close(self):
        """When this returns, the memory is free."""
        if self.ended: return
        self.ended = True; self.todo.put(None); self.engine.end()

    def lines(self):
        while (v := self.todo.get()) is not None:
            if 'id' in v: self.asked.append(v['id'])
            if 'stop' in v: self.stops.add(v['stop'])
            yield json.dumps(v)
            if 'stop' in v and self.asked[:1] == [v['stop']]: self.engine.stop()   # it is being answered now

    def say(self, v):
        if v.get('id') in self.asked: self.asked.remove(v['id'])
        self.said.put(v)

    def run(self):
        try: brainworker.serve(lambda job: self.engine.make(job, lambda: bool(self.asked) and self.asked[0] in self.stops, lambda: self.ended), self.lines(), self.say, None)   # it needs no end by itself: the engine rests, see watch()
        except Exception as e: print('the built-in engine:', type(e).__name__, file=sys.stderr, flush=True)
        self.ended = True; self.todo.put(None)


def same(a, b): return bool(a and b) and [m['sha256'] for m in a['models']] == [m['sha256'] for m in b['models']] and a['engine'] == b['engine']


def stamp(folder):
    """Stands for the files in this folder as they are now, with this version of llama.cpp: names, sizes, times and numbers on the disk. No content is read but that of the manifest."""
    h = hashlib.sha256(engine.VERSION.encode())
    try:
        raw = (folder / enginefile.NAME).read_bytes(); h.update(raw)
        for f in enginefile.files(enginefile.read(raw)): s = (folder / f['file']).stat(); h.update(f'{f["file"]} {s.st_size} {s.st_mtime_ns} {s.st_ino}\n'.encode())
    except (OSError, ValueError): h.update(b'-')
    return h.hexdigest()[:32]
