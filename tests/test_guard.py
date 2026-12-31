"""service/guard.py without a container: the record of an opened model and what a start after a crash takes back, and what is believed of what the
go-between says. That the container holds is only tried by engines/fence.py and in the real window, on GitHub's machine."""
import contextlib, io, json, os, pathlib, sys, tempfile, threading, unittest, unittest.mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'service'))
import between, container, engine, guard

SID = b'our sid'


class Record(unittest.TestCase):
    """The rights of files are a dictionary here. An entry is added at the end, and taken out by its name."""
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.addCleanup(os.chdir, os.getcwd()); os.chdir(t.name)
        self.rights, self.closed = {'m': b'first', 'n': b'other'}, set()
        def read(p):
            if p not in self.rights: raise FileNotFoundError(2, 'gone')
            return self.rights[p]
        def put(p, raw):
            if p in self.closed: raise PermissionError(13, 'no')
            self.assertIn(p, guard.written(), 'the record comes before the change')
            self.rights[p] = raw
        p = unittest.mock.patch.multiple(container, rights=read, set_rights=put, with_entry=lambda old, sid, allowed: old + sid, without=lambda old, sid: old.replace(sid, b''), known=lambda name: SID, person=lambda: b'me', create=True); p.start(); self.addCleanup(p.stop)
        self.errors = io.StringIO(); e = contextlib.redirect_stderr(self.errors); e.__enter__(); self.addCleanup(e.__exit__, None, None, None)

    def left(self): return pathlib.Path(guard.OPENED).exists()

    def test_after_use_and_after_a_crash(self):
        guard.open_model('m', SID)
        self.assertEqual((self.rights['m'], list(guard.written())), (b'first' + SID, ['m']))
        guard.take_back()   # the same at the normal end and at the next start
        self.assertEqual((self.rights['m'], self.left()), (b'first', False))
        guard.take_back()   # nothing to do

    def test_what_the_person_changed_stays(self):
        guard.open_model('m', SID); self.rights['m'] = b'new' + SID + b'list'
        guard.take_back()
        self.assertEqual((self.rights['m'], self.left()), (b'newlist', False))

    def test_crash_before_the_change(self):
        guard.write({'m': (b'first', b'first' + SID)})
        with unittest.mock.patch.object(container, 'set_rights', side_effect=AssertionError): guard.take_back()
        self.assertFalse(self.left())

    def test_a_record_from_elsewhere(self):
        """In a copied data folder, or made up: no file gets other rights by it."""
        guard.open_model('m', SID); self.rights['m'] = b'first' + SID
        with unittest.mock.patch.object(container, 'person', lambda: b'somebody else', create=True), unittest.mock.patch.object(container, 'set_rights', side_effect=AssertionError): guard.take_back()
        self.assertFalse(self.left()); self.rights['m'] = b'first'
        for before, ours, now, then in ((b'open to all', b'first', b'first', b'first'), (b'open to all', b'first' + SID, b'first' + SID, b'first'), (b'x', b'y', b'first', b'first')):
            guard.write({'m': (before, ours)}); self.rights['m'] = now; guard.take_back()
            self.assertEqual((self.rights['m'], self.left()), (then, False), 'only our own entry may go')

    def test_opened_again_while_an_old_entry_is_there(self):
        guard.open_model('m', SID); guard.open_model('m', SID)   # a crash in between
        self.assertEqual(self.rights['m'], b'first' + SID); guard.take_back(); self.assertEqual(self.rights['m'], b'first')

    def test_a_file_that_is_gone_or_closed(self):
        guard.open_model('m', SID); guard.open_model('n', SID); del self.rights['m']; self.closed.add('n')
        guard.take_back()
        self.assertEqual(list(guard.written()), ['n']); self.assertNotIn('other', self.errors.getvalue())   # it is tried again
        self.closed.clear(); guard.take_back()
        self.assertEqual((self.rights['n'], self.left()), (b'other', False))

    def test_a_change_that_is_refused(self):
        self.closed.add('m')
        with self.assertRaises(PermissionError): guard.open_model('m', SID)
        guard.take_back(); self.assertFalse(self.left())   # it was not changed, so there is nothing to take back

    def test_a_full_disk(self):
        guard.open_model('m', SID)
        with unittest.mock.patch.object(guard, 'write', side_effect=OSError(28, 'full')): guard.take_back()   # an answer that is there must not be lost by it
        self.assertEqual((self.rights['m'], self.left()), (b'first', True)); guard.take_back(); self.assertFalse(self.left())

    def test_two_containers(self):
        """The model of the person and the built-in engine: the end of one takes nothing away from the other, also when both have the same file."""
        two = b'our other sid'; p = unittest.mock.patch.object(container, 'known', lambda name: SID if name == guard.NAME else two); p.start(); self.addCleanup(p.stop)
        self.noted = guard.written; q = unittest.mock.patch.object(guard, 'written', lambda name=None: self.noted(name) if name else self.noted(guard.NAME) | self.noted(guard.BUILTIN)); q.start(); self.addCleanup(q.stop)   # setUp looks into the record of whoever writes
        guard.open_model('m', SID); guard.open_model('m', two, guard.BUILTIN, ['n']); self.assertEqual((self.rights['m'], self.rights['n']), (b'first' + SID + two, b'other' + two))
        guard.take_back(guard.NAME); self.assertEqual((self.rights['m'], self.left(), list(self.noted(guard.BUILTIN))), (b'first' + two, False, ['m', 'n']))
        guard.open_model('m', SID); guard.take_back(guard.BUILTIN); self.assertEqual((self.rights['m'], self.rights['n'], self.left()), (b'first' + SID, b'other', True))
        guard.open_model('n', two, guard.BUILTIN); guard.take_back(); self.assertEqual((self.rights, os.listdir()), ({'m': b'first', 'n': b'other'}, []))   # the start of the app takes back all

    def test_a_damaged_record(self):
        for raw in (b'{', b'[]', b'{"m":1}', b'{"here":1,"files":{}}', b'\xff'):
            pathlib.Path(guard.OPENED).write_bytes(raw); guard.take_back()   # must not keep the app from starting
            self.assertEqual(self.rights['m'], b'first')


@unittest.skipUnless(sys.platform == 'win32', 'changes the rights of its own files on Windows')
class Real(unittest.TestCase):
    def test_rights_come_back(self):
        """With the real lists of Windows and the real name of the container, which is not made for this."""
        sid = container.known(guard.NAME)
        with tempfile.TemporaryDirectory(prefix='denbox tést ') as t:
            self.addCleanup(os.chdir, os.getcwd()); os.chdir(t)
            try:
                model = pathlib.Path(t) / 'model 模型.gguf'; model.write_bytes(b'x'); path = guard.places.ready(str(model)); first = container.rights(path)
                guard.open_model(path, sid); self.assertIn(sid, container.rights(path)); guard.open_model(path, sid); guard.take_back()
                self.assertEqual((container.rights(path), os.path.exists(guard.OPENED)), (first, False))
                guard.open_model(path, sid); other = container.with_entry(container.rights(path), container.EVERY_CONTAINER, container.READ); container.set_rights(path, other); guard.take_back()   # the person allows somebody else
                now = container.rights(path); self.assertNotIn(sid, now); self.assertIn(container.EVERY_CONTAINER, now)
                self.assertNotIn(os.environ.get('USERNAME', 'no name'), guard.here()); self.assertEqual(guard.here(), guard.here())
            finally: os.chdir(ROOT)


class Said(unittest.TestCase):
    def model(self, *lines):
        m = guard.Model('m', 4096)
        m.run = unittest.mock.Mock(stdin=io.BytesIO(), stdout=io.BytesIO(b''.join(l if isinstance(l, bytes) else json.dumps(l).encode() + b'\n' for l in lines)))
        return m

    def test_an_answer(self):
        step = ['Hello', False, 1, 9.5, 3, False, 0]
        m = self.model(b'a stray line\n', dict(step=step), dict(end=''))
        self.assertEqual(list(m.stream([], 9)), [engine.Step(*step)])
        self.assertEqual(json.loads(m.run.stdin.getvalue()), dict(answer=1, messages=[], limit=9, think=False, vary=0.0, goes_on=False))
        self.assertFalse(m.stop())   # none is being written
        m = self.model(dict(end='')); list(m.stream([], 9, schema=dict(type='object')))
        self.assertEqual(json.loads(m.run.stdin.getvalue())['schema'], dict(type='object'))

    def test_stop_leaves_the_model(self):
        step = ['Hello', False, 1, 9.5, 3, False, 0]
        m = self.model(dict(step=step), dict(end='', stopped=True), dict(step=step), dict(end='')); m.run.poll = lambda: None
        answer = m.stream([], 9); next(answer); self.assertTrue(m.stop())
        with self.assertRaises(engine.Stopped): next(answer)
        self.assertEqual((m.stop(), m.alive()), (False, True))
        self.assertEqual(len(list(m.stream([], 9))), 1)
        self.assertEqual([json.loads(l).get('stop') or json.loads(l)['answer'] for l in m.run.stdin.getvalue().splitlines()], [1, 1, 2])
        m.close(); self.assertFalse(m.alive())

    def test_what_is_not_believed(self):
        for lines in ((), (b'{"step":',), (dict(step=5),), (dict(step=[1, False, 1, 1.0, 1, False, 0]),), (dict(step=['a']),), (dict(step=['a', False, 1, 1.0, 1, False, 0, 7]),), (dict(step=['a', False, 1, 1.0, 1, False]),), (dict(step=['', False, 1, 1.0, 1, False, 'x']),), (dict(end=5),), (dict(other=1),),
                      (dict(step=['a' * (guard.WHOLE + 1), False, 1, 1.0, 1, False, 0]),), (b'{' + b'x' * (guard.LINE + 5),), (b'{"a":' * 100000 + b'\n',)):
            with self.subTest(str(lines)[:60]), self.assertRaisesRegex(engine.EngineError, 'stopped in the middle'): list(self.model(*lines).stream([], 9))

    def test_reasons(self):
        for said, kind, words in ((dict(end='No room'), engine.EngineError, 'No room'), (dict(end='too\nlong', long=True), engine.TooLong, 'too long'), (dict(end='x' * 999), engine.EngineError, 'x' * 300)):
            with self.assertRaises(engine.EngineError) as e: list(self.model(said).stream([], 9))
            self.assertEqual((type(e.exception), str(e.exception)), (kind, words))
        m = self.model(); m.close()
        with self.assertRaises(engine.Stopped): list(m.stream([], 9))

    def test_no_container_no_model(self):
        """There is no way around it: when Windows does not make the container, nothing is started."""
        with unittest.mock.patch.object(container, 'Container', side_effect=OSError('no')), unittest.mock.patch.object(container, 'Process', side_effect=AssertionError, create=True), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaisesRegex(engine.EngineError, 'did not let DENBOX AI make the protected place'): guard.Model('m', 4096).start()


class Between(unittest.TestCase):
    def test_a_stop_is_heard_during_an_answer(self):
        """The go-between with a made-up engine: Stop ends one answer, and the next question goes to the same model."""
        made = []
        class Alone:
            def __init__(self, *a): made.append(self)
            def start(self): pass
            def close(self): self.closed = True
            def stop(self, answer): answer.set()
            def stream(self, messages, limit, answer, think, vary, goes_on, schema=None):
                yield engine.Step(messages + (schema or ''), False, 1, 1.0, 1)
                if messages == 'long':
                    if not answer.wait(10): raise AssertionError
                    raise engine.Stopped()
        end, start = os.pipe(); said, more = [], threading.Condition()
        def say(**x):
            with more: said.append(x); more.notify()
        def until(n):
            with more: self.assertTrue(more.wait_for(lambda: len(said) >= n, 10), said)
        with os.fdopen(end) as source, os.fdopen(start, 'w', buffering=1) as to, unittest.mock.patch.multiple(between, Alone=Alone, say=say), unittest.mock.patch.object(container, 'inside', lambda: 'S', create=True), unittest.mock.patch.object(sys, 'stdin', source):
            t = threading.Thread(target=between.main); t.start()
            tell = lambda **x: to.write(json.dumps(x) + '\n')
            tell(engine='e', model='m', context=1); until(2)
            tell(stop=1)   # for an answer that is not there
            tell(answer=1, messages='long', limit=1, think=False, vary=0.0, goes_on=False); until(3); tell(stop=1); until(4)
            tell(answer=2, messages='short', limit=1, think=False, vary=0.0, goes_on=False, schema=' form'); until(6)
            to.close(); t.join(10); self.assertFalse(t.is_alive())
        self.assertEqual([x.get('step', [x])[0] for x in said], [dict(container='S'), dict(end=''), 'long', dict(end='', stopped=True), 'short form', dict(end='')])
        self.assertEqual([m.closed for m in made], [True])


if __name__ == '__main__': unittest.main()
