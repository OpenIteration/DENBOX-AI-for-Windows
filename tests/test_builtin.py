"""service/builtin.py with a made-up model and a made-up engine: that it is an engine of its own beside the model of the person, that it yields, and that a damaged update leaves one that works.
The real llama.cpp runs beside another one only on GitHub's machine (engines/second.ps1)."""
import contextlib, hashlib, io, json, os, pathlib, queue, shutil, sys, threading, time, types, unittest, unittest.mock

import test_backends, test_download, test_engine
from test_answers import StandIn
from test_guard import SID
from test_memory import SAYS as HEAD
import backends, brainworker, builtin, container, denbox_service, download, engine, enginefile, enginewin, guard, hardware, loaded, memory, places

GB = 1 << 30
sha = lambda data: hashlib.sha256(data).hexdigest()


def manifest(edition='standard', name='engine-1', **files):
    """A true manifest for these made-up files {level: bytes}. The rest is not read by the engine."""
    row = lambda level, data: dict(level=level, name='Made up ' + level, file=f'made-up-{level}.gguf', bytes=len(data), sha256=sha(data), get=['https://example.org/x.gguf'], source=dict(repository='https://example.org/x', revision='1' * 40, file='x.gguf', bytes=len(data), sha256=sha(data)),
                                   base=dict(repository='https://example.org/y', revision='2' * 40), changes=[], made=None, licence=dict(name='Apache-2.0', file='LICENSE', sha256='3' * 64, holder='Nobody'), architecture='qwen3', quantization='Q4_K_M', context=40960,
                                   template=dict(sha256='4' * 64), tokenizer=dict(kind='gpt2', pre='qwen2', tokens=9, sha256='5' * 64), adapter=None, passed=[])
    return dict(v=1, engine=name, least_engine=engine.VERSION, editions=dict(standard=['4b'], extended=[*files]), edition=edition, models=[row(*f) for f in files.items()], items=dict(instructions=None, abilities=None))


def put(folder, m, files):
    folder.mkdir(parents=True, exist_ok=True)
    for x in m['models']:
        if x['level'] in m['editions'][m['edition']]:
            (folder / x['file']).unlink(missing_ok=True); (folder / x['file']).write_bytes(files[x['level']])   # a new file, as the installer makes it
    (folder / 'manifest.json').write_text(json.dumps(m), 'utf-8')


class Small(StandIn):
    """guard.Model of the built-in engine."""
    made, fails, gate = [], None, None
    def __init__(self, path, context, box=guard.NAME, adapter=None, behind=False):
        super().__init__(path, context); self.path, self.box, self.adapter, self.behind = path, box, adapter, behind; Small.made.append(self)
    def __enter__(self):
        if self.gate: self.gate.wait(10)
        if self.closed: raise engine.Stopped()
        if (fails := Small.__dict__['fails']) and (why := fails(self.path)): raise engine.EngineError(why)
        return super().__enter__()
    def stream(self, messages, limit, think=False, **how):
        self.busy = True; self.halt.clear()
        try:
            yield engine.Step('', False, 1, 90.0, 3, False, 9)   # it reads
            while messages[-1]['content'] == 'endless':
                if self.halt.wait(.01): raise engine.Stopped()
            if messages[-1]['content'] == 'broken': self.dead = True; raise engine.EngineError(engine.BROKEN)
            if messages[-1]['content'] == 'too long': raise engine.TooLong('x')
            yield engine.Step('{"a":', False, 2, 20.0, 9); yield engine.Step('1}', False, 3, 20.0, 9); yield engine.Step('', False, 3, 21.26, 9, limit < 5)
        finally: self.busy = False


class Case(unittest.TestCase):
    setUp0, like_windows, patch, folder = (getattr(test_backends.Backends, n) for n in ('setUp', 'like_windows', 'patch', 'folder'))
    ask = [dict(role='user', content='what now')]

    def setUp(self):
        self.setUp0(); Small.made, StandIn.open, StandIn.loads, Small.gate, Small.fails = [], 0, 0, None, None
        self.files = {'4b': HEAD + b'small' * 50, '8b': HEAD + b'larger' * 90}; self.app = self.home / 'app' / builtin.FOLDER
        self.memory(12 * GB); self.patch(guard, Model=Small, APP=self.home / 'app'); self.engines = []

    def tearDown(self):
        for e in self.engines: e.close()

    def memory(self, free, total=16 * GB): self.patch(hardware, memory=lambda: dict(total=total, free=free, commit_free=free))
    def put(self, edition='extended', files=None, name='engine-1'): put(self.app, manifest(edition, name, **self.files), files or self.files)
    def engine(self, **how): e = builtin.Engine(self.home, self.app, **how); self.engines.append(e); return e
    def until(self, true, seconds=10):
        end = time.monotonic() + seconds
        while not true(): self.assertLess(time.monotonic(), end); time.sleep(.01)
    def cannot(self, kind, call, *a, **k):
        with self.assertRaises(builtin.Cannot) as e: call(*a, **k)
        self.assertEqual(e.exception.kind, kind, str(e.exception)); self.assertNotIn(str(self.home), str(e.exception)); return str(e.exception)
    def settled(self, e): self.until(lambda: e.checking and not e.checking.is_alive())


class Engine(Case):
    def test_start_ask_stop(self):
        self.put(); e = self.engine(); self.assertEqual((Small.made, e.holds()), ([], 0), 'nothing is started by itself')
        e.start(); m = Small.made[0]; self.assertEqual((m.box, m.behind, m.context, m.adapter, os.path.basename(m.path)), (guard.BUILTIN, True, 4096, None, 'made-up-4b.gguf'))
        self.assertEqual(e.ask(self.ask, schema=dict(type='object')), ('{"a":1}', False, 3, 21.3, 9)); self.assertTrue(e.ask(self.ask, 3).cut)
        e.start(); self.assertEqual(len(Small.made), 1, 'it stays loaded'); self.assertGreater(e.holds(), 0); self.assertFalse(e.stop(), 'nothing is being written')
        got = []; t = threading.Thread(target=lambda: got.append(self.cannot('stopped', e.ask, [dict(role='user', content='endless')]))); t.start(); self.until(lambda: m.busy); self.assertTrue(e.stop()); t.join(10)
        self.assertEqual((len(got), e.ready()), (1, True)); self.assertEqual(e.ask(self.ask).text, '{"a":1}'); self.cannot('long', e.ask, [dict(role='user', content='too long')])
        e.close(); self.assertEqual((StandIn.open, e.holds()), (0, 0)); self.cannot('stopped', e.start)
        self.assertFalse(os.path.exists(backends.ACTIVE), 'the choice of the person is not touched')

    def test_the_larger_one(self):
        """One after the other, never both; and only when it is in this edition and there is room."""
        self.put(); e = self.engine(); e.start(); e.start('8b'); self.assertEqual((StandIn.open, Small.made[0].closed, e.level), (1, True, '8b')); e.start(); self.assertEqual((StandIn.open, e.level), (1, '4b'))
        self.patch(e, enough=lambda need: (False, 'no')); self.cannot('memory', e.start, '8b'); self.assertEqual((e.level, e.ready()), ('4b', True), 'what is loaded stays when there is no room for the other one')
        e.close(); self.put('standard'); e = self.engine(); self.assertIn('larger', self.cannot('not_here', e.start, '8b')); e.start(); self.assertEqual(e.level, '4b')

    def test_memory(self):
        self.put(); e = self.engine(); need = e.cost(e.found()['models']['4b'])[0]
        for free, total, may in ((need + GB, 8 * GB, True), (need + GB - 1, 8 * GB, False), (need + 2 * GB, 32 * GB, True), (need + 2 * GB - 1, 32 * GB, False), (0, 8 * GB, False)):
            self.memory(free, total); self.assertEqual(e.pace('4b')[0], may, (free, total))
        self.cannot('memory', e.start); self.patch(hardware, memory=unittest.mock.Mock(side_effect=OSError)); self.assertIn('does not say', self.cannot('memory', e.start)); self.assertEqual(Small.made, [])
        self.memory(12 * GB); Small.fails = lambda path: engine.why(['failed to allocate buffer'], 1); self.cannot('memory', e.start); self.assertIsNone(e.checking, 'that says nothing about the files')

    def test_it_ends_by_itself(self):
        self.put(); e = self.engine()
        with unittest.mock.patch.multiple(builtin, LOOK=.02, IDLE=.1): e.start(); self.until(lambda: not StandIn.open); self.assertEqual((e.model, e.holds()), (None, 0))
        with unittest.mock.patch.multiple(builtin, LOOK=.02): e.start(); time.sleep(.1); self.assertTrue(e.ready()); self.memory(GB // 2); self.until(lambda: not StandIn.open)   # memory is short
        self.assertIn('made room', self.cannot('memory', e.ask, self.ask))

    def test_leave_at_every_moment(self):
        self.put(); told = []; e = self.engine(leaving=lambda: told.append(1)); e.leave(); self.assertEqual(told, [])
        Small.gate = threading.Event(); got = []; t = threading.Thread(target=lambda: got.append(self.cannot('memory', e.start))); t.start(); self.until(lambda: Small.made)   # while it loads
        threading.Timer(.1, Small.gate.set).start(); e.leave(); t.join(10); self.assertEqual((len(got), StandIn.open, told), (1, 0, [1]))
        e.start(); t = threading.Thread(target=lambda: got.append(self.cannot('memory', e.ask, [dict(role='user', content='endless')]))); t.start(); self.until(lambda: Small.made[-1].busy); e.leave(); t.join(10); self.assertEqual((len(got), StandIn.open), (2, 0))
        e.start(); self.assertEqual(e.ask(self.ask).text, '{"a":1}')   # it may come back

    def test_it_breaks(self):
        self.put(); e = self.engine(); self.cannot('broken', e.ask, self.ask); e.start(); self.cannot('broken', e.ask, [dict(role='user', content='broken')]); self.assertEqual((e.model, StandIn.open), (None, 0)); e.start(); self.assertTrue(e.ready())
        self.app = self.home / 'nothing'; e = self.engine(); self.cannot('not_here', e.start); self.assertEqual((e.folder(), e.pace('4b')[0]), (self.app, False))


class Update(Case):
    """What an update and a damaged file do."""
    def worked(self): e = self.engine(); e.start(); e.ask(self.ask); self.settled(e); return e
    def used(self, e): return pathlib.Path(Small.made[-1].path).read_bytes()

    def test_a_damaged_update_leaves_the_one_before(self):
        self.put('standard'); e = self.worked(); self.assertFalse(e.found()['kept']); e.close(); before = self.files['4b']
        self.assertTrue(e.kept.look()['ok'])
        self.files = {'4b': HEAD + b'newer' * 50, '8b': self.files['8b']}
        for wrong in ({'4b': self.files['4b'][:-1]}, {'4b': self.files['4b'][:-1] + b'x'}):   # half a file is seen at once, a changed one by the check of the whole file
            self.put('standard', wrong, 'engine-2')
            with contextlib.redirect_stderr(io.StringIO()): e = self.engine(); e.start(); e.ask(self.ask); self.until(lambda: e.found()['kept']) ; e.start(); e.ask(self.ask)
            self.assertEqual(self.used(e), before); self.assertIn('kept when it last worked', e.found()['say']); self.assertNotEqual(e.folder(), self.app); e.close()
        self.put('standard', name='engine-2'); e = self.worked(); self.assertEqual((e.found()['kept'], self.used(e)), (False, self.files['4b'])); e.close()   # repaired
        self.assertEqual(e.kept.look()['manifest']['engine'], 'engine-2'); self.assertEqual(len([p for p in e.kept.folder.iterdir() if p.is_dir()]), 1, 'the old one is gone')

    def test_the_same_file_damaged(self):
        """An update with the same model, whose file came out wrong: the good one is the second name in the data folder."""
        self.put('standard'); self.worked().close(); self.put('standard', {'4b': self.files['4b'][:-1] + b'x'})
        with contextlib.redirect_stderr(io.StringIO()): e = self.engine(); e.start(); e.ask(self.ask); self.until(lambda: e.found()['kept'])
        e.start(); self.assertEqual(self.used(e), self.files['4b'])

    def test_a_new_one_that_does_not_work_here(self):
        self.put('standard'); self.worked().close(); old = self.files; self.files = {'4b': HEAD + b'newer' * 50}; self.put('standard', name='engine-2')
        Small.fails = lambda path: 'no' if path.startswith(str(self.app)) else None; e = self.engine()
        self.cannot('broken', e.start); self.assertIsNone(e.checking); Small.fails, fails = None, Small.fails; e.start(); self.assertEqual(self.used(e), self.files['4b'], 'one end while it loads rejects nothing'); e.leave(); Small.fails = fails
        with contextlib.redirect_stderr(io.StringIO()): self.cannot('broken', e.start); self.cannot('broken', e.start); self.until(lambda: e.found()['kept'])
        e.start(); self.assertEqual(self.used(e), old['4b'])

    def test_alone_it_is_tried_again(self):
        self.put('standard'); Small.fails = lambda path: 'no'; e = self.engine(); self.cannot('broken', e.start); self.cannot('broken', e.start); self.settled(e); self.assertEqual(e.notes(), {}); Small.fails = None; e.start(); self.assertTrue(e.ready())

    def test_damaged_without_another(self):
        self.put('standard', {'4b': self.files['4b'][:-1] + b'x'})
        with contextlib.redirect_stderr(io.StringIO()): e = self.engine(); e.start(); e.ask(self.ask); self.until(lambda: not e.found()['ok']); self.until(lambda: not StandIn.open)
        self.assertIn('damaged', self.cannot('broken', e.start)); e.close(); self.assertIn('damaged', self.cannot('broken', self.engine().start), 'also after the next start')

    def test_a_damaged_larger_one(self):
        self.put(files=self.files | {'8b': self.files['8b'][:-1] + b'x'}); e = self.worked(); self.assertEqual(e.found()['kind'], 'part'); self.cannot('not_here', e.start, '8b'); e.start(); self.assertEqual(e.ask(self.ask).tokens, 3)

    def test_the_whole_files_are_read_once(self):
        self.put(); self.worked().close()
        with unittest.mock.patch.object(enginefile, 'digest', side_effect=AssertionError): e = self.worked(); self.assertFalse(e.found()['kept'])

    def test_no_second_name_on_this_disk(self):
        """As on a stick with exFAT: it works, and there is only nothing to go back to."""
        with unittest.mock.patch.object(os, 'link', side_effect=OSError): self.put(); e = self.worked()
        self.assertEqual((e.found()['kept'], e.kept.look()['ok'], e.ask(self.ask).tokens), (False, False, 3))


class Beside(Case):
    """Beside the model of the person."""
    def setUp(self):
        super().setUp(); self.put('standard'); self.e = self.engine(); self.l = loaded.Loaded(); self.l.beside = self.e; self.addCleanup(self.l.end); self.addCleanup(self.l.unload)
        own = self.home / 'own.gguf'; own.write_bytes(HEAD + b'own'); self.own = str(own); self.patch(backends, known=lambda file, stopped: True)

    def get(self):
        with unittest.mock.patch.object(places, 'still', places.read): return self.l.get(self.own, 4096, lambda text: None, Small(self.own, 4096))

    def test_both_when_there_is_room(self):
        self.e.start(); one = self.e.holds(); self.assertEqual(self.l.holds(), one); self.get(); self.assertEqual((StandIn.open, self.e.ready()), (2, True)); self.assertGreater(self.l.holds(), one)

    def test_it_makes_room(self):
        self.e.start(); self.memory(GB // 10); self.get(); self.assertEqual((StandIn.open, self.e.model, self.l.ready(self.own)), (1, None, True))
        self.memory(12 * GB); self.e.start(); self.l.unload(); self.patch(memory, free=lambda: (None, None)); self.get(); self.assertIsNone(self.e.model, 'when the memory is not known')

    def test_it_does_not_start_meanwhile(self):
        e = self.engine(busy=lambda: self.l.coming); said = []
        with unittest.mock.patch.object(places, 'still', places.read): self.l.get(self.own, 4096, lambda text: said.append(self.cannot('memory', e.start)), Small(self.own, 4096))
        self.assertIn('Your own model', said[0]); self.assertFalse(self.l.coming); e.start()

    def test_it_goes_first_when_memory_is_short(self):
        self.e.start(); self.get(); self.l.do(lambda: None); self.memory(GB // 2)
        with unittest.mock.patch.multiple(loaded, LOOK=.02): self.l.do(lambda: self.memory(12 * GB)); self.l.do(lambda: self.memory(GB // 2)); self.until(lambda: self.e.model is None)
        self.assertIsNone(self.e.model)


class Service(test_download.Site):
    """The whole service with a built-in engine in the app."""
    def app(self, damaged=False):
        files = {'4b': HEAD + b'small'}; put(self.home / 'app' / builtin.FOLDER, manifest('standard', **files), {'4b': files['4b'][:-1]} if damaged else files); self.patch(guard, APP=self.home / 'app')

    def test_no_download_by_itself_beside_it(self):
        """As on the Mac: with the built-in engine DENBOX works, so a question waits and a model for the chat is chosen by a press. The press works as ever."""
        self.app(); made, real = [], denbox_service.Service; self.patch(denbox_service, Service=lambda *a: made.append(real(*a)) or made[-1]); t = self.talk(); s = made[0]
        v = t.waits('hello', self.room); self.assertEqual((v['auto']['why'], v['easy']['careful'], v['easy']['soon'], self.asked, s.look), ('room', download.PRESS, False, [], None))
        self.assertEqual(s.fetch.against(s.fetch.offer()), 'engine'); self.assertFalse(s.fetch.alone()); self.assertFalse(s.fetch.may_change(), 'so nothing looks again and again')
        self.press(t); self.comes(t, 'READY'); self.assertEqual(json.loads((self.home / backends.ACTIVE).read_text())['runtime'], 'llama-cpu')

    def test_the_download_of_the_person_is_as_without_it(self):
        """A copy without the built-in engine, or with a damaged one, gets the first model by itself as before."""
        for n, how in enumerate((None, dict(damaged=True))):
            with self.subTest(how):
                if how is not None: self.app(**how)
                t = self.talk(); self.assertEqual((self.models(t, 'list')['auto']['why'], len(self.asked)), ('', n), 'nothing begins without a question')
                t.waits(f'hello {n}', self.room); self.comes(t, 'READY'); self.assertEqual(len(self.asked), n + 1); self.assertEqual(json.loads((self.home / backends.ACTIVE).read_text())['runtime'], 'llama-cpu'); t.end()
                self.assertFalse((self.home / builtin.KEPT).exists(), 'the service alone starts and reads nothing of it')
                for f in (self.home / test_download.FILE, self.home / backends.ACTIVE, self.home / download.RECORD): f.unlink(missing_ok=True)

    def test_what_is_asked_goes_first_and_the_page_hears_of_a_check(self):
        self.app(); made, real = [], denbox_service.Service; self.patch(denbox_service, Service=lambda *a: made.append(real(*a)) or made[-1]); t = self.talk(); s = made[0]; l = s.answers.loaded
        self.assertFalse(s.builtin.waits()); s.answers.job = 1; self.assertTrue(s.builtin.waits()); s.answers.job = None; go = threading.Event(); l.do(lambda: go.wait(9)); l.do(lambda: None); self.assertTrue(s.builtin.waits()); go.set(); end = time.monotonic() + 9
        while s.builtin.waits(): self.assertLess(time.monotonic(), end); time.sleep(.01)
        self.patch(builtin, SHOWN=0)
        said = lambda: t.until(lambda p: 'ownEngine' in p)['ownEngine']['state']
        with s.builtin.working(): self.assertEqual(said(), 'working')
        self.assertEqual(said(), 'resting')

    def test_its_file_is_no_model_for_the_chat(self):
        self.app(); file = self.home / 'app' / builtin.FOLDER / 'made-up-4b.gguf'; self.assertTrue(backends.own(str(file))); self.assertFalse(backends.own(str(self.home / 'app/builtin.gguf')))
        with self.assertRaisesRegex(backends.EngineError, 'belongs to the built-in engine'): backends.choose(str(file))
        self.assertFalse((self.home / backends.ACTIVE).exists())

    def test_sleep_and_the_end(self):
        self.app(); went = []
        with unittest.mock.patch.object(builtin.Engine, 'leave', lambda e: went.append('leave')), unittest.mock.patch.object(builtin.Engine, 'close', lambda e: went.append('close')):
            t = self.talk(); t.do(action='sleep'); self.assertEqual(went, ['leave']); t.end(); self.assertEqual(went, ['leave', 'close'])


class Lines(Case):
    """The worker for brain.py."""
    class Gone(Exception): pass

    def worker(self, e): w = e.worker(self.Gone); self.addCleanup(w.close); return w
    def next(self, w):
        for _ in range(200):
            if v := w.next(.05): return v
        self.fail('it says nothing')
    def ask1(self, i, text='what now', most=3000): return dict(id=i, messages=[dict(role='user', content=text)], form=dict(type='object'), limit=700, most=most)

    def test_a_talk(self):
        self.put(); e = self.engine(); w = self.worker(e); job = dict(model=str(e.folder() / 'made-up-8b.gguf'), bytes=1, context=4096, adapter=None)
        w.send(job); v = self.next(w)['ready']; self.assertEqual((v['context'], e.level), (4096, '8b')); w.send(self.ask1(1)); v = self.next(w); self.assertEqual({k: v[k] for k in ('id', 'said', 'cut', 'tokens', 'speed', 'read')}, dict(id=1, said='{"a":1}', cut=False, tokens=3, speed=21.3, read=9))
        w.send(self.ask1(2, 'x' * 999, 300)); self.assertEqual(self.next(w), dict(id=2, long=333)); w.send(self.ask1(3, 'too long')); self.assertEqual(self.next(w), dict(id=3, error='format'), 'the engine is not at fault and goes on')
        w.send(self.ask1(4, 'endless')); self.until(lambda: Small.made[-1].busy); w.send(dict(stop=4)); self.assertEqual(self.next(w), dict(id=4, stopped=True))
        w.send(dict(stop=5)); w.send(self.ask1(5)); self.assertEqual(self.next(w), dict(id=5, stopped=True)); self.assertIsNone(w.next(.01))
        e.end(); w.send(self.ask1(6)); self.assertEqual(self.next(w)['said'], '{"a":1}', 'it had gone after a while and comes back'); w.send(self.ask1(7, 'broken')); self.assertEqual(self.next(w), dict(id=7, error='broken'))
        w.close(); self.assertEqual(StandIn.open, 0); self.assertRaises(self.Gone, w.send, self.ask1(8)); self.assertRaises(self.Gone, w.next, .01)

    def test_no_start(self):
        self.put(); self.memory(GB // 4); w = self.worker(self.engine()); w.send(dict(model='made-up-4b.gguf')); v = self.next(w); self.assertEqual((v['error'], v['says']), ('memory', builtin.SAYS['memory'])); self.assertRaises(self.Gone, w.next, .5)
        w = self.worker(self.engine()); w.send(dict(model='another.gguf')); self.assertEqual(self.next(w)['error'], 'broken')
        for k in ('memory', 'unknown', 'person', 'room'): self.assertEqual(brainworker.kind(builtin.Cannot('memory', builtin.SAYS[k])), 'memory', 'no room is no fault of the engine')
        for k in ('not_here', 'broken', 'larger'): self.assertEqual(brainworker.kind(builtin.Cannot('broken', builtin.SAYS[k])), 'broken')

    def test_it_goes_while_it_answers(self):
        self.put(); e = self.engine(); w = self.worker(e); w.send(dict(model='made-up-4b.gguf')); self.next(w); w.send(self.ask1(1, 'endless')); self.until(lambda: Small.made[-1].busy); e.leave(); self.assertEqual(self.next(w), dict(id=1, error='memory')); self.assertRaises(self.Gone, w.next, .5)

    def test_how_much_a_request_is(self):
        """Never far too little, for what does not fit ends the event; the real number is known only to the engine."""
        self.put(); m = self.engine().make(dict(model='made-up-4b.gguf')); n = lambda text: m.count([dict(role='user', content=text)])
        self.assertEqual((n('the word ' * 100), n('2026' * 50), n('\u4e2d' * 100), n('\u00fc' * 30)), (300, 200, 150, 30)); m.close(); self.assertEqual(StandIn.open, 0)

    def test_closed_while_it_loads(self):
        self.put(); Small.gate = threading.Event(); w = self.worker(self.engine()); w.send(dict(model='made-up-4b.gguf')); self.until(lambda: Small.made); threading.Timer(.1, Small.gate.set).start(); w.close(); self.assertEqual(StandIn.open, 0)


class Thinking(Case):
    """The Brain of brain.py with this engine and a made-up model."""
    asked = dict(goal='x', event=dict(kind='x', revision=1, seen=1), left=dict(steps=1, seconds=9))

    def setUp(self):
        super().setUp(); self.put('standard'); self.slow = slow = dict(load=0, answer=0)
        class Says(Small):
            def __enter__(self): time.sleep(slow['load']); return super().__enter__()
            def stream(self, messages, limit, think=False, schema=None):
                self.busy = True; self.halt.clear(); end = time.monotonic() + slow['answer']
                try:
                    while time.monotonic() < end:
                        if self.halt.wait(.01): raise engine.Stopped()
                    yield engine.Step('{"v":2,"do":"stop","reason":"not_needed","say":"Nothing to do."}', False, 9, 20.0, 9)
                finally: self.busy = False
        self.patch(guard, Model=Says); self.e = self.engine(); self.b = self.e.brain(self.home); self.addCleanup(self.b.close)

    def decide(self, seconds): return self.b.decide(self.asked, self.b.clock() + seconds)

    def test_a_decision(self):
        d = self.decide(20); self.assertEqual((d['do'], d.took['tokens'], d.took['read']), ('stop', 9, 9)); self.assertIs(self.e.leaving.__self__, self.b); self.assertEqual(json.loads((self.home / 'system-engine.json').read_text())['file'], 'made-up-4b.gguf'); self.assertFalse((self.home / backends.ACTIVE).exists())
        self.e.leave(); self.assertEqual(StandIn.open, 0); self.assertEqual(self.decide(20)['do'], 'stop', 'and it comes back')

    def test_too_slow(self):
        self.slow['answer'] = 9; d = self.decide(2); self.assertEqual(d.kind, 'late'); self.assertGreater(self.e.last['first'], .8); n = len(Small.made)
        began = time.monotonic(); d = self.decide(.8); self.assertEqual((d.kind, d.says, d.took['tokens'], len(Small.made)), ('late', builtin.SAYS['slow'], 0, n)); self.assertLess(time.monotonic() - began, .5, 'it was not even asked')
        self.slow['answer'] = 0; self.assertEqual(self.decide(20)['do'], 'stop', 'with more time it is'); self.e.leave(); self.assertTrue(self.e.timely(.8), 'and what it needs now counts')
        self.decide(20); self.e.last.update(answer=99); self.assertEqual(self.decide(9).kind, 'late'); self.e.noted -= builtin.AGAIN + 1; self.assertEqual(self.decide(9)['do'], 'stop', 'after a while it is tried again')

    def test_what_a_start_takes(self):
        self.slow['load'] = .3; self.decide(20); self.assertTrue(self.e.timely(.2), 'loaded, and the beginning is read'); self.e.leave(); self.assertFalse(self.e.timely(.2)); self.assertTrue(self.e.timely(5)); self.assertTrue(self.e.timely(.1, '8b'), 'nothing is known about that one')

    def test_the_limits_are_those_of_this_pc(self):
        e = self.e; self.assertEqual((e.limit(), e.patience()), (builtin.LONGEST, builtin.UNKNOWN), 'nothing is known yet')
        for (load, first, answer), warm, limit, patience in (((3, 37.8, 9.9), False, 120, 135.45), ((3, 37.8, 9.9), True, 29.7, 135.45), ((.5, 1, .6), True, 15, 90), ((9, 100, 60), False, 120, 300)):   # the first two are those of GitHub's machine
            e.last = dict(level='4b', load=load, first=first, answer=answer, least=[]); e.noted = time.monotonic()
            with self.subTest(load=load, warm=warm), unittest.mock.patch.object(e, 'warm', lambda level: warm): self.assertAlmostEqual(e.limit(), limit); self.assertAlmostEqual(e.patience(), patience)
        e.last['least'] = ['first']; self.assertEqual((e.limit(), e.patience()), (builtin.LONGEST, builtin.UNKNOWN), 'one that was given up in the middle says only how long it took at least')

    def test_a_decision_gets_the_time_that_it_takes_here(self):
        """And one event the time of its decisions, which brain.py takes for a fast computer to be 90 seconds."""
        until, B = [], type(self.b).__mro__[1]; self.patch(self.e, limit=lambda level='4b': 3)
        with unittest.mock.patch.object(B, 'decide', lambda b, request, deadline, stop, level: until.append(deadline - b.clock()) or dict(do='stop')): self.decide(20); self.decide(2)
        self.assertAlmostEqual(until[0], 3, delta=.2); self.assertAlmostEqual(until[1], 2, delta=.2)
        self.patch(self.e, patience=lambda level='4b': 135.4); left, real = [], B.solve.__globals__
        with unittest.mock.patch.object(B, 'solve', lambda b, *a: left.append(real['SECONDS'])): self.b.solve({}, 'x', [], None)
        self.assertEqual(left, [135])

    def test_what_was_measured_is_kept(self):
        self.slow.update(load=.2, answer=.1); self.decide(20); self.decide(20); self.e.leave(); v = json.loads((self.home / builtin.KEPT / builtin.TIMES).read_text()); (mark, row), = v.items()
        self.assertEqual({*row}, {'load', 'first', 'answer', 'least', 'slow', 'at'}); self.assertGreater(row['load'], .15); self.assertRegex(mark, '^[0-9a-f]{16}$')
        again = self.engine(); self.assertAlmostEqual(again.expected(), row['load'] + row['first']); self.assertFalse(again.timely(.1)); self.assertTrue(again.timely(9)); self.assertEqual(again.limit(), builtin.LEAST)
        file = self.home / builtin.KEPT / builtin.TIMES
        for bad in ('', '[]', '{"%s": 3}' % mark, json.dumps({mark: dict(row, load='x', first=-1, answer=1e999, least=7, slow=True, at='now')}), json.dumps({'0' * 16: row})):
            with self.subTest(bad): file.write_text(bad); e = self.engine(); self.assertEqual((e.expected(), e.limit(), e.timely(.1)), (None, builtin.LONGEST, True))
        file.write_text(json.dumps({mark: dict(row, at=time.time() + 9e9)})); self.assertTrue(self.engine().timely(.1), 'a clock that was set back')
        self.files['4b'] = HEAD + b'other' * 50; self.put('standard', name='engine-2'); self.assertNotEqual(self.engine().mark('4b'), mark); self.assertIsNone(self.engine().expected(), 'another model')

    def updates(self):
        """enginewin.Mind without the parts that write a request; new(name, how, times): an update whose engine fails in this way so many times."""
        side = types.SimpleNamespace(pressure=1, sense=lambda: dict(pressure=side.pressure))
        class Mind(enginewin.Mind):
            def __init__(this, e):
                this.said = []; this.s, this.B, this.F, this.X, this.now, this.guard = types.SimpleNamespace(builtin=e), types.SimpleNamespace(**enginewin.macparts.load('brain.py')), types.SimpleNamespace(digest=enginefile.digest), None, None, threading.RLock()
                this.aside_, this.rest, this.care = set(), 0, types.SimpleNamespace(side=side, say=lambda *a, **k: this.said.append(k.get('whole'))); this.open()
            def open(this):
                at = this.s.builtin.found()
                try: super().take(at)
                except AttributeError: this.brain, this.at = this.s.builtin.brain('.'), this.s.builtin.found()   # the parts that write a request are not in this test
        good, old = guard.Model, self.files['4b']
        def new(name, how, times=99):
            for e in self.engines: e.close()   # as Setup closes the app before it writes
            self.files = {'4b': HEAD + name.encode() * 50}; self.put('standard', name=name); asked = []
            class Other(good):
                def stream(this, *a, **k):
                    if not this.path.startswith(str(self.app)) or len(asked) >= times: yield from super().stream(*a, **k); return
                    asked.append(1)
                    if how == 'form': yield engine.Step('yes yes yes', False, 3, 20.0, 9); return
                    this.dead = True; raise engine.EngineError(engine.BROKEN)
            self.patch(guard, Model=Other); return asked
        def runs(m, want, kept=True):
            with contextlib.redirect_stderr(io.StringIO()): self.assertEqual(m.proven(), want)
            if want: self.assertEqual((m.at['kept'], pathlib.Path(m.at['models']['4b']['path']).read_bytes()), (kept, old if kept else self.files['4b']))
            self.assertTrue(m.s.builtin.kept.look()['ok']); self.settled(m.s.builtin) if m.s.builtin.checking else None
        return Mind, new, runs, side

    def test_an_update_that_is_whole_and_does_not_work(self):
        """The test that enginewin.py makes before it trusts an engine, with the real engine-kept folder and a made-up model. One that answers no decision or breaks off gives way at once to the one from before the
        update, which stays. A wrong form counts for good, an end only if it happens again later, and none while memory is short."""
        Mind, new, runs, side = self.updates()
        m = Mind(self.e); self.assertTrue(m.proven()); self.settled(self.e); self.e.close()
        asked = new('rubbish', 'form'); m = Mind(self.engine()); self.assertFalse(m.at['kept']); runs(m, True); self.assertEqual(len(asked), 4, 'two tries, each with one correction'); self.assertTrue(Mind(self.engine()).at['kept'], 'also after a new start')
        asked = new('breaks', 'end'); m = Mind(self.engine()); side.pressure = 4; runs(m, False); self.assertFalse(m.at['kept'], 'memory is short'); side.pressure = 1; m = Mind(self.engine()); runs(m, True); m = Mind(self.engine()); self.assertFalse(m.at['kept'], 'it gets another chance')
        record = json.loads(pathlib.Path('system-engine.json').read_text()); record['doubts'][-1]['at'] -= 700; pathlib.Path('system-engine.json').write_text(json.dumps(record)); runs(m, True); self.assertTrue(Mind(self.engine()).at['kept'], 'it ended again after some minutes')
        new('once', 'end', 1); m = Mind(self.engine()); runs(m, True, False); self.assertEqual(self.engine().kept.look()['manifest']['engine'], 'once', 'and now it is the one to go back to')

    def test_one_that_does_not_work_and_has_no_other(self):
        """It rests, and is tried again: after some minutes when it only ended, after a week or a repair when it gave no usable answer."""
        Mind, new, runs, side = self.updates(); new('breaks', 'end', 2); self.e.close(); shutil.rmtree('engine-kept', ignore_errors=True); m = Mind(self.engine())
        with contextlib.redirect_stderr(io.StringIO()): self.assertFalse(m.proven())
        self.assertEqual((m.at['ok'], m.said), (True, [])); n = len(Small.made); self.assertFalse(m.proven()); self.assertEqual(len(Small.made), n, 'not before some minutes'); m.rest = 0; self.assertTrue(m.proven())
        new('rubbish', 'form'); shutil.rmtree('engine-kept', ignore_errors=True); m = Mind(self.engine()); self.assertFalse(m.proven()); self.assertEqual((m.at['kind'], m.brain, m.said), ('fails', None, [True]), 'the person reads it once')
        self.assertEqual(Mind(self.engine()).said, [True]); new('repaired', 'end', 0); self.assertTrue(Mind(self.engine()).proven(), 'other files begin anew')
    def test_a_pc_that_is_too_slow(self):
        """It is not asked again and again: each time that it was too slow again, twice as much time goes by."""
        self.patch(builtin, LONGEST=.6, LEAST=.1); self.slow['answer'] = 9; self.assertEqual(self.decide(20).kind, 'late'); self.assertEqual(self.e.slow, 1); n = len(Small.made); began = time.monotonic()
        self.assertEqual((self.decide(20).says, len(Small.made)), (builtin.SAYS['slow'], n)); self.assertLess(time.monotonic() - began, .4); self.assertEqual((self.e.view()['state'], self.e.view()['why']), ('waiting', builtin.SAYS['slow']))
        self.e.noted -= builtin.AGAIN + 1; self.assertFalse(self.e.timely(.6)); self.e.noted -= builtin.AGAIN; self.assertTrue(self.e.timely(.6)); self.assertEqual(self.decide(20).kind, 'late'); self.assertEqual(self.e.slow, 2)
        e = self.engine(); e.know('4b'); self.assertEqual(e.slow, 2, 'also after a new start')
        self.e.noted -= 9e5; self.assertEqual(self.decide(.6).kind, 'late'); self.assertEqual(self.e.slow, 3, 'also when the one who asked gives exactly the longest time')
        self.e.noted -= 9e5; self.slow['answer'] = 0; self.assertEqual(self.decide(20)['do'], 'stop'); self.assertEqual(self.e.slow, 0)

    def test_the_person_goes_first(self):
        """Nothing begins while the person waits for an answer, and what is going on is given up at once. That is not a Stop of the person, and it says nothing about how fast the PC is."""
        wants = threading.Event(); self.e.waits = wants.is_set; wants.set(); d = self.decide(20); self.assertEqual((d.kind, d.says, len(Small.made)), ('busy', builtin.SAYS['waits'], 0)); wants.clear()
        for what in ('answer', 'load'):
            self.slow.update(load=0, answer=0); self.slow[what] = 1.5 if what == 'load' else 9; self.e.leave(); n = len(Small.made); got = []; t = threading.Thread(target=lambda: got.append(self.decide(20))); t.start()
            self.until(lambda: len(Small.made) > n); time.sleep(.2); began = time.monotonic(); wants.set(); t.join(5)
            with self.subTest(what): self.assertLess(time.monotonic() - began, 1.6); self.assertEqual((got[0].kind, got[0].says), ('busy', builtin.SAYS['waits'])); self.assertEqual(self.e.slow, 0); self.assertIsNone(self.e.expected())
            wants.clear()
        self.slow.update(load=0, answer=0); self.assertEqual(self.decide(20)['do'], 'stop', 'and later it is asked again')
        self.slow['answer'] = 9; stop = threading.Event(); threading.Timer(.2, stop.set).start(); self.assertEqual(self.b.decide(self.asked, self.b.clock() + 9, stop).kind, 'stopped', 'the Stop of the caller stays one')

    def test_the_page_hears_of_what_takes_long(self):
        self.decide(20)   # the first one also reads the lists of the engine, which takes longer on a busy PC and is not what is looked at here
        said = []; self.e.told = said.append; self.patch(builtin, SHOWN=.3); self.assertEqual(self.decide(20)['do'], 'stop'); time.sleep(.4); self.assertEqual(said, [], 'it was done before anybody could read it')
        self.slow['answer'] = .8; self.decide(20); self.assertEqual([v['state'] for v in said], ['working', 'resting']); self.assertTrue(said[0]['why'].startswith(builtin.SAYS['works'])); self.assertIsNone(said[1]['why'])
        self.assertEqual({*said[0]}, {'state', 'why', 'model', 'bytes', 'memory', 'context', 'deep', 'revision'}); self.assertNotIn(str(self.home), json.dumps(said)); self.assertNotIn('seconds', said[0]['why'])
        self.e.last.update(answer=9.9)
        with self.e.working(): self.assertIn('One step takes about 10 seconds on this PC.', self.e.view()['why'])
        self.memory(1 * GB); self.assertEqual((self.e.view()['state'], self.e.view()['why']), ('waiting', builtin.SAYS['memory'])); self.assertEqual(builtin.Engine(self.home / 'other', self.home / 'nowhere').view()['state'], 'missing')


class Server(Case):
    """make() for brainworker.py with everything but the container: engine.py starts a made-up llama-server as a process, with a port and a key of its own, and speaks HTTP with it."""
    def setUp(self):
        super().setUp(); (self.home / 'engine').mkdir(); folder = self.home / 'engine'; (folder / engine.PROGRAM).write_text(test_engine.STAND_IN, 'utf-8')
        class Direct(engine.Model):
            made = []
            def __init__(self, path, context, box=guard.NAME, adapter=None, behind=False): super().__init__(folder, path, context, adapter); self.box, self.now = box, None; Direct.made.append(self)
            def command(self): return [sys.executable, '-I', '-B', '-X', 'utf8', *super().command()]
            def stream(self, messages, limit, schema=None):
                self.now = threading.Event()
                try: yield from super().stream(messages, limit, self.now, schema=schema)
                finally: self.now = None
            def stop(self, answer=None):
                now = self.now
                if now: super().stop(now)
                return bool(now)
            def alive(self): return bool(self.server) and self.server.poll() is None
        self.patch(guard, Model=Direct); self.made, self.notes = Direct.made, lambda: [json.loads(l) for l in (folder / 'notes.txt').read_text('utf-8').splitlines()]

    def test_a_talk_in_lines(self):
        self.put(); e = self.engine(); todo, said, form = queue.Queue(), queue.Queue(), dict(type='object', properties=dict(do=dict(const='wait')))
        ask = lambda i, text: todo.put(json.dumps(dict(id=i, messages=[dict(role='user', content=text)], form=form, limit=700, most=3000)))
        todo.put(json.dumps(dict(model=str(e.folder() / 'made-up-4b.gguf'), bytes=1, context=4096, adapter=None)))
        t = threading.Thread(target=brainworker.serve, args=(e.make, iter(todo.get, None), lambda v: said.put(json.dumps(v)))); t.start(); hear = lambda: json.loads(said.get(timeout=20))
        self.assertEqual(hear()['ready']['context'], 4096); ask(1, 'hello'); v = hear(); self.assertEqual((v['id'], v['said'], v['cut'], v['tokens'], v['speed'], v['read']), (1, 'Grüße 🙂 end', False, 4, 20.0, 7))
        ask(2, 'long'); self.assertEqual(hear(), dict(id=2, error='format')); ask(3, 'hello'); self.assertEqual(hear()['id'], 3); ask(4, 'crash'); self.assertEqual(hear(), dict(id=4, error='broken')); t.join(20); self.assertFalse(t.is_alive()); self.assertFalse(self.made[0].alive()); todo.put(None)
        start, *asked = self.notes(); self.assertEqual((self.made[0].box, len(self.made)), (guard.BUILTIN, 1)); a = start['arguments']; self.assertEqual((a[a.index('--model') + 1], a[a.index('--ctx-size') + 1], a[a.index('--host') + 1], a[a.index('--port') + 1]), (str((self.app / 'made-up-4b.gguf').resolve()), '4096', '127.0.0.1', '0'))
        self.assertGreater(len(start['key']), 30); self.assertNotIn(start['key'], ' '.join(a)); self.assertTrue(all(x['allowed'] for x in asked))
        b = asked[0]['body']; self.assertEqual((b['response_format'], b['temperature'], b['chat_template_kwargs'], b['max_tokens']), (dict(type='json_schema', json_schema=dict(schema=form)), 0.0, dict(enable_thinking=False), 700)); self.assertGreater(e.last['load'], 0); self.assertGreater(e.last['first'], 0); self.assertGreater(e.last['answer'], 0)

    def test_stop_and_the_model_of_the_person(self):
        self.put(); e = self.engine(); w = e.worker(EOFError); self.addCleanup(w.close); hear = lambda: next(v for _ in range(400) if (v := w.next(.05)))
        w.send(dict(model='made-up-4b.gguf')); hear(); w.send(dict(id=1, messages=[dict(role='user', content='endless')], form=dict(type='object'), limit=700, most=3000)); self.until(lambda: self.made[0].now); w.send(dict(stop=1)); self.assertEqual(hear(), dict(id=1, stopped=True)); self.assertTrue(e.ready())
        other = guard.Model(self.app / 'made-up-4b.gguf', 512); other.start(); self.addCleanup(other.close); a, b = [x for x in self.notes() if 'key' in x]; self.assertNotEqual(a['key'], b['key']); self.assertNotEqual(self.made[0].port, other.port); w.close(); self.assertFalse(self.made[0].alive()); self.assertTrue(other.alive())


if __name__ == '__main__': unittest.main()
