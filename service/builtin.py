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
    e.last                               seconds that the last start, the first answer after it and the last answer took. Kept for the next start of the app (TIMES)
    e.limit(), e.patience()              seconds that one decision and one event may take on this PC, from what was measured here
    e.view()                             what the page shows: whether it works in the background, how long a step takes here, or why it does not

It yields. It is not started when memory is short or not known, or while the model of the person is loaded into memory; it goes when that model needs the room (loaded.py), when memory gets
short, before the PC sleeps, and after a while without a question. It runs with a lower priority. That does not make it free: without a graphics card a small model of the person wrote at
about 60 % of its speed while this one was deciding (docs/ENGINES.md). So nothing that the person waits for ever waits for it: while an answer is wanted (`waits`) it is not asked, and what it was
deciding is given up at once.

Its files lie in `builtin` beside the program (enginefile.py). The last ones that worked get a second name in the data folder, so that an update with a damaged file leaves an engine that works."""
import contextlib, hashlib, json, math, os, pathlib, queue, sys, threading, time
from typing import NamedTuple

import backends, brainworker, engine, enginefile, guard, loaded, macparts, memory, places

(FOLDER, KEPT), NOTES, TIMES = backends.OWN, 'notes.json', 'times.json'   # in the app; in the data folder; in KEPT: what a check of the files has found, see Engine.note(), and how long they took on this PC
WINDOW, ANSWER = 4096, 700   # tokens of a request and its answer together; of an answer
IDLE, LOOK = 75, 10          # seconds without a question until it goes. brain.py ends it after 60 by itself; how often this and the memory are looked at while it is loaded
AGAIN = 600                  # seconds after which an engine that was too slow is tried again: the PC may have been busy. Twice as long after each time that it was too slow again, up to a day
SURE, LEAST, LONGEST = 3, 15, 120   # a decision may take three times what it took here before, but at least and at most so many seconds. Nothing measured yet: the most
EVENT, UNKNOWN = (90, 300), 180   # seconds for all decisions about one event, at least (as in brain.py) and at most; while nothing is measured
SHOWN = 1                    # seconds that it works before the page says so. On a fast PC it is done by then
LEAVES = 1 << 30             # bytes that stay free beside it at least, or a sixteenth of the memory if that is more
# brainworker.py knows by the words "not enough memory" that an engine had no room and did not break
SAYS = dict(not_here='The built-in engine is not in this copy of DENBOX AI.', larger='The larger model of the built-in engine is not in this copy of DENBOX AI, or it is damaged.', memory='There is not enough free memory for the built-in engine now.',
            unknown='Windows does not say how much memory is free. That counts as not enough memory for the built-in engine.', person='Your own model is being loaded and goes first, so there is not enough memory for the built-in engine now.', room='There was not enough memory for both, so the built-in engine made room.', broken='The built-in engine does not work now.',
            waits='What you asked for goes first, so the built-in engine was not asked now.', works='DENBOX AI is checking something in the background with its built-in engine. You can go on: what you ask goes first, and the check gives way.',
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
    the engine has to go, so that brain.py knows why (Brain.leave). `waits`: whether the person waits for something of a model now. `told`: gets view() when it works for a while, and when it is done."""

    def __init__(self, data='.', app=None, busy=lambda: False, leaving=lambda: None, waits=lambda: False, told=lambda v: None):
        self.waits, self.told, self.doing, self.shown, self.soon, self.slow = waits, told, 0, False, None, 0   # `slow`: how often in a row it was too slow
        self.app, self.kept, self.busy, self.leaving = pathlib.Path(app or guard.APP / FOLDER), enginefile.Kept(pathlib.Path(data) / KEPT, os.link), busy, leaving
        self.turn, self.lock, self.over = threading.Lock(), threading.RLock(), threading.Event()
        self.model = self.held = self.level = self.checking = None; self.size = self.before = 0; self.used = 0.0; self.count = self.asking = 0; self.fresh, self.noted, self.mind = True, 0.0, None; self.away = self.old = self.settled = False; self.unfit, self.falls, self.last = None, 0, {}   # `asking`: the number of the answer that is being written, 0 for none; `old`: the files are the ones from before; `settled`: there is nothing left to check; `mind`: the last Brain, which reads the files in full before it asks

    # ---- its files

    def found(self):
        """What enginefile.look() says about the files to use, and `kept`: whether they are the ones from before the last update."""
        mark = stamp(self.app); had = 'fails' if self.unfit == mark else self.notes().get(mark)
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
            m = self.mind; kind = 'ok' if m and worked and m.assets == self.app and m.checked() is not None and len(self.found()['models']) == 1 else enginefile.check(self.app, self.over.is_set)['kind']   # brain.py has just read the same files in full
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
            if not short and not old and str(e) not in (guard.NOT_MADE, guard.NOT_OPENED, engine.NO_ENGINE, engine.MISSING):   # those say nothing about the model
                self.falls += 1   # an engine that ended once by itself is no bad one: a virus scanner can do that
                if self.falls > 1 and not self.mind: self.settle(False)   # with a Brain, enginewin.py says when it is enough
            raise Cannot('memory' if short else 'broken') from None
        self.used, self.falls = time.monotonic(), 0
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
        if not self.old and not self.mind: self.settle(True)   # with a Brain only a decision in its form says that it works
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
        s = round(time.perf_counter() - began, 3)   # the other clock of Windows goes in steps of 16 ms
        old = self.know(level).get(what); new = s if whole else max(s, old or 0); least = {*self.last.get('least', ())}
        if whole: least.discard(what)
        elif new != old: least.add(what)   # it takes longer than that, and nobody knows how much
        self.last[what], self.last['least'], self.noted = new, sorted(least), time.monotonic()
        if whole and what != 'load': self.slow = 0
        if old is None or abs(new - old) > old / 4: self.remember()   # small changes are not worth a write

    def mark(self, level):
        """Stands for this model with this version of llama.cpp. '' without its files."""
        try: at = self.found(); return next((hashlib.sha256((x['sha256'] + engine.VERSION).encode()).hexdigest()[:16] for x in at['manifest']['models'] if x['level'] == level), '') if at['ok'] else ''
        except (OSError, KeyError, TypeError): return ''

    def times(self):
        try: v = json.loads((self.kept.folder / TIMES).read_text('utf-8')); return v if isinstance(v, dict) else {}
        except (OSError, ValueError, RecursionError): return {}

    def know(self, level):
        """What is known of this model here, also from the last time the app was open."""
        if self.last.get('level') != level:
            v = self.times().get(self.mark(level)); good = lambda x: type(x) in (int, float) and math.isfinite(x) and 0 <= x <= 3600; v = v if isinstance(v, dict) else {}
            names = ('load', 'first', 'answer'); self.last = dict(level=level) | {k: v[k] for k in names if good(v.get(k))} | dict(least=[k for k in names if k in (v.get('least') if isinstance(v.get('least'), list) else ())]); self.slow = v['slow'] if type(v.get('slow')) is int and 0 <= v['slow'] < 99 else 0
            at = v.get('at'); ago = time.time() - at if type(at) in (int, float) else math.inf; self.noted = time.monotonic() - (ago if ago >= 0 else math.inf)   # a clock that was set back: as if long ago
        return self.last

    def remember(self):
        """Numbers only."""
        level = self.last.get('level'); mark = self.mark(level)
        if not mark: return
        with contextlib.suppress(OSError):
            self.kept.folder.mkdir(parents=True, exist_ok=True); new = self.kept.folder / (TIMES + '.part')
            row = {k: v for k, v in self.last.items() if k != 'level'} | dict(slow=self.slow, at=int(time.time()))
            new.write_text(json.dumps(dict([*((k, v) for k, v in self.times().items() if k != mark), (mark, row)][-4:])), 'utf-8'); places.patient(os.replace, new, self.kept.folder / TIMES)

    def warm(self, level): return self.ready() and self.level == level and not self.fresh   # it has read the words that every request begins with

    def expected(self, level='4b'):
        """Seconds that the next decision takes as far as was measured here, or None. The first one after a start takes longest: the model is loaded, and the words that every request begins with
        are read; later the engine knows them."""
        v = self.sure(level)
        if self.warm(level): return v.get('answer')
        return v['load'] + v['first'] if 'load' in v and 'first' in v else None

    def sure(self, level): v = self.know(level); return {k: v[k] for k in ('load', 'first', 'answer') if k in v and k not in v['least']}   # without what was given up in the middle

    def limit(self, level='4b'):
        s = self.expected(level); return LONGEST if s is None else min(LONGEST, max(LEAST, SURE * s))

    def patience(self, level='4b'):
        """Seconds for all decisions about one event: a first one and five others, and half as much again."""
        v = self.sure(level); few, most = EVENT
        return UNKNOWN if len(v) < 3 else min(most, max(few, 1.5 * (v['load'] + v['first'] + 5 * v['answer'])))

    def timely(self, seconds, level='4b'):
        """Whether a decision can come within so many seconds, as far as is known. A PC that was too slow is tried again after a while."""
        v = self.know(level)
        if time.monotonic() - self.noted > min(86400, AGAIN * 2 ** min(self.slow, 8)): return True
        if self.slow: return False   # the last one had all the time there is
        return (v.get('answer') or 0 if self.warm(level) else (v.get('load') or 0) + (v.get('first') or 0)) * 1.1 <= seconds

    # ---- what the page says

    @contextlib.contextmanager
    def working(self):
        """Around everything that it is asked. The page is told only when it takes a while, and then also that it is over."""
        with self.lock:
            self.doing += 1
            if self.doing == 1: self.soon = threading.Timer(SHOWN, self.show); self.soon.daemon = True; self.soon.start()
        try: yield
        finally:
            with self.lock:
                self.doing -= 1
                if not self.doing:
                    self.soon.cancel(); over, self.shown = self.shown, False
                    if over: self.told(self.view())   # with the lock, so that the page hears it in this order

    def show(self):
        with self.lock:
            if not self.doing or self.shown: return
            self.shown = True; self.told(self.view())

    def view(self):
        """In the form of enginepage.py of the Mac app: state, and why in words for the person. What is not known is None."""
        at, none = self.found(), dict(state='missing', why=None, model=None, bytes=None, memory=None, context=None, deep=None, revision=None)
        if not at['ok']: return dict(none, state='missing' if at['kind'] in ('absent', 'missing') else 'broken', why=at['say'])
        x = at['manifest']['models'][0]; level = x['level']; s = self.expected(level); long = f' One step takes about {round(s)} seconds on this PC.' if s and s >= 5 else ''
        try: need = self.cost(at['models'][level])[0]
        except (OSError, ValueError): return dict(none, state='broken', why=SAYS['broken'])
        can, why = self.enough(need); state, why = ('working', SAYS['works'] + long) if self.doing else ('waiting', SAYS['slow']) if not self.timely(LONGEST, level) else ('waiting', why) if not can else ('checking', None) if self.checking and self.checking.is_alive() else ('resting', None)
        return dict(none, state=state, why=why, model=x['name'], bytes=x['bytes'], memory=need, context=WINDOW, revision=x['source']['revision'])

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

    def damaged(self):
        """The Brain has read these files in full, and they are not what the manifest says. From now on the ones from before are used, if there are any."""
        self.note(stamp(self.app), 'changed')

    def other(self):
        """Whether there is another version to go back to."""
        old = self.kept.look(); return old['ok'] and not same(old['manifest'], enginefile.look(self.app).get('manifest'))

    def fails(self):
        """The files are whole, and nothing usable comes of them. The ones from before the update are used until the app ends. enginewin.py remembers it, and says it again after the next start."""
        self.unfit = stamp(self.app); self.end()

    def brain(self, folder='.', **more):
        """A Brain of brain.py with this engine: it yields, the person goes first, its times are those of this PC, and it is asked only if the answer can come in time. After an update that went
        wrong a new one is needed (found())."""
        B, e = macparts.load('brain.py'), self; real = macparts.its(B, 'brain.py')   # a copy of the module for this Brain alone
        class Timely(B['Brain']):
            def decide(self, request, deadline, stop=None, level='4b'):
                no = lambda kind, why, **took: B['Refusal'](kind, why, **dict(dict(level=level, tokens=0, seconds=0.0, tries=0), **took))
                if e.waits(): return no('busy', SAYS['waits'])
                most, begun = e.limit(level), self.clock(); until = min(deadline, begun + most)
                if not e.timely(until - self.clock(), level): return no('late', SAYS['slow'])
                stop = stop or threading.Event()
                with e.working(): d = super().decide(request, until, Either(stop, e.waits), level)
                if not d and d.kind == 'stopped' and not stop.is_set() and not e.over.is_set(): return no('busy', SAYS['waits'], **d.took)   # the person did not press Stop, but asked for something
                if not d and d.kind == 'late' and self.checked(level) is not None and most >= LONGEST and until - begun > .9 * LONGEST: e.slow += 1; e.remember()   # it had all the time there is. Not while the files are still read in full, which happens once
                if d and not e.old: e.settle(True)
                return d
            def solve(self, *a, **k):
                real['SECONDS'] = round(e.patience())
                with e.working(): return super().solve(*a, **k)
        more.setdefault('pace', self.pace)
        b = self.mind = Timely(folder, self.folder(), start=lambda: self.worker(B['Gone']), **more); self.leaving = b.leave; return b

    def make(self, job, stopped=lambda: False, ended=lambda: False):
        """The model that brainworker.py asks for with {"model", "context", …}, loaded. Only the name of the file counts: where it lies is for the engine to say."""
        name = os.path.basename(str(job.get('model')))
        for folder in (self.folder(), self.app):
            for m in (enginefile.look(folder).get('manifest') or dict(models=[]))['models']:
                if m['file'] == name: return Held(self, m['level'], min(WINDOW, job.get('context') or WINDOW), stopped, ended)
        raise Cannot('not_here')

    def worker(self, gone=EOFError): return Worker(self, gone)


class Either:
    """The stop of the caller, or that the person waits for something. As brain.py asks for it."""
    def __init__(self, stop, more): self.stop, self.more = stop, more
    def is_set(self): return self.stop.is_set() or self.more()
    def wait(self, seconds):
        end = time.monotonic() + seconds
        while not self.is_set() and (left := end - time.monotonic()) > 0: self.stop.wait(min(.1, left))
        return self.is_set()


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
