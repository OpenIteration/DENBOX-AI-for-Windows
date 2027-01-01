"""The Python side of the shared cases, and the service as the host sees it: a program with an input and an output.
DENBOX_STORE names another store.py to run the same checks with."""
import json, os, pathlib, re, sqlite3, subprocess, sys, tempfile, threading, unittest, unittest.mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'service'))
import closing, contract

CASES = json.loads((ROOT / 'contracts' / 'cases.json').read_text('utf-8'))
STORE = os.environ.get('DENBOX_STORE') or str(ROOT / 'upstream' / 'store.py')


def outcome(check, *a):
    try: check(*a)
    except contract.Fault as e: return e.code
    return 'ok'


def cancel(number): return contract.line(type='cancel', id=number)


def ask(number, /, **body): return contract.line(type='request', id=number, body=body)


class Contract(unittest.TestCase):
    def test_cases(self):
        for kind, check in (('page', lambda c: outcome(contract.page, c['text'].replace('%PAD%', 'a' * c.get('pad', 0)).encode())),
                            ('request', lambda c: outcome(contract.request, c['line'].encode(), c['last'])),
                            ('answer', lambda c: outcome(contract.answer, c['line'].encode()))):
            for c in CASES[kind]:
                with self.subTest(kind=kind, name=c['name']): self.assertEqual(check(c), c['expect'])

    def test_every_action_has_one_place_and_known_types(self):
        r = contract.RULES
        names = [*r['service'], *r['picked'], *r['host'], *r['native'], *r['unavailable']]
        self.assertEqual(len(names), len(set(names)))
        self.assertLessEqual(set(r['latest']) | set(r['added']), set(r['service']))
        self.assertLessEqual({k.rstrip('?') for f in (*r['service'].values(), *r['picked'].values(), *r['host'].values(), *r['native'].values(), *r['added'].values()) for k in f.values()}, set(contract.TYPES))


    def test_unsaved_changes_are_told_to_the_window(self):
        """The page says so by itself with every change, so the service must not answer it with a notice."""
        self.assertEqual(contract.RULES['host']['edited'], dict(n='int'))
        self.assertNotIn('edited', contract.RULES['unavailable'])

    def test_every_action_of_the_page_is_known(self):
        """An action that the page of the Mac app sends and that stands nowhere here would be refused in the window."""
        said = ''.join(f.read_text('utf-8') for f in [*(ROOT / 'upstream').glob('*.js'), ROOT / 'upstream' / 'studio.html'])
        sent = set(re.findall(r"\b(?:post|toApp)\('(\w+)'", said))
        r = contract.RULES
        self.assertIn('opened', sent)
        self.assertEqual(sent - {*r['service'], *r['picked'], *r['host'], *r['unavailable']}, set())


class Program(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(prefix='denbox tést ')   # a space and a letter outside ASCII, as in real user names
        self.addCleanup(self.folder.cleanup)

    def talk(self, *lines, end=b'\n', store=STORE):
        """Sends lines, closes the input, and returns the answers after `ready`, each checked as the host checks it."""
        p = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(ROOT / 'service' / 'denbox_service.py'), store], cwd=self.folder.name,
                           input=b'\n'.join(lines) + end, capture_output=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr.decode())
        self.errors = p.stderr.decode()
        out = [contract.answer(l) for l in p.stdout.splitlines()]
        self.assertEqual(out[0]['type'], 'ready')
        return out[1:]

    def test_trips(self):
        """With DENBOX_NO_NET, because the message in these trips would otherwise download a real model where the engine is there."""
        with unittest.mock.patch.dict(os.environ, DENBOX_NO_NET='1'): said = self.talk(*(t['request'].encode() for t in CASES['trips']))
        for trip, got in zip(CASES['trips'], said, strict=True):
            with self.subTest(trip['name']): self.assertEqual(got, json.loads(trip['answer']))

    def test_first_load_and_draft_after_restart(self):
        first, _ = self.talk(ask(1, action='load'), ask(2, action='typing', id=1, text='not saved yet 🙂'))
        packet = first['pages'][0]
        self.assertEqual((packet['rows'], packet['current'], len(packet['rooms'])), ([], 1, 1))
        self.assertIn('not saved yet 🙂', json.dumps(self.talk(ask(1, action='load')), ensure_ascii=False))
        db = pathlib.Path(self.folder.name) / 'history.db'
        with sqlite3.connect(db) as c: self.assertEqual(c.execute('pragma integrity_check').fetchone()[0], 'ok')
        c.close()

    def test_start_of_the_page(self):
        """What the page asks at every start. It must not greet people with an error, and nothing may look as if it were there."""
        got = self.talk(ask(1, action='tools', op='view', id=2, args={}), ask(2, action='tools', op='add', id=3, args={}))
        view = got[0]['pages'][0]['dev']['ok']
        self.assertFalse(any(view.values()))
        self.assertIn('error', got[1]['pages'][0]['dev'])

    def test_bad_lines_leave_it_usable(self):
        big = b'{"v":2,"type":"request","id":2,"body":{"action":"load","x":"' + b'a' * 3_000_000 + b'"}}'
        got = self.talk(b'nonsense', big, ask(3, action='eval'), ask(4, action='load'), ask(4, action='load'), ask(5, action='load'))
        self.assertEqual([g.get('code', g['type']) for g in got], ['not_json', 'too_large', 'unknown_action', 'reply', 'replayed', 'reply'])

    def test_cancelling(self):
        """A search at work stops, a waiting one is not begun, and whatever may write is never stopped. Each request gets one answer."""
        slow = pathlib.Path(self.folder.name) / 'slow.py'
        slow.write_text(f"""import runpy, sys
def opened():
    store, name = runpy.run_path({STORE!r})['opened']()
    real = store.manage
    def manage(x):
        if x['action'] != 'find': return real(x)
        print('searching', x['term'], file=sys.stderr, flush=True)
        store.db.execute('with recursive n(i) as (select 1 union all select i+1 from n) select count(*) from n').fetchone()   # never ends
    store.manage = manage
    return store, name
""", encoding='utf-8')
        with subprocess.Popen([sys.executable, '-I', '-B', '-X', 'utf8', str(ROOT / 'service' / 'denbox_service.py'), str(slow)], cwd=self.folder.name,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as p:
            guard = threading.Timer(20, p.kill)
            guard.start()
            try:
                p.stdin.write(ask(1, action='find', term='first') + b'\n')
                p.stdin.flush()
                self.assertEqual(p.stderr.readline().split(), [b'searching', b'first'])
                out, errors = p.communicate(b'\n'.join([ask(2, action='find', term='second'), ask(3, action='new'), cancel(3), cancel(2), cancel(1), cancel(1), ask(4, action='load')]) + b'\n')
            finally: guard.cancel()
        got = [contract.answer(l) for l in out.splitlines()][1:]
        self.assertEqual([(g['id'], g.get('code', g['type'])) for g in got], [(1, 'cancelled'), (2, 'cancelled'), (3, 'reply'), (4, 'reply')])
        self.assertEqual((p.returncode, errors.strip()), (0, b''))

    def test_an_error_is_answered_and_not_logged_with_text(self):
        broken = pathlib.Path(self.folder.name) / 'broken.py'
        broken.write_text(f"""import runpy
def opened():
    store, name = runpy.run_path({STORE!r})['opened']()
    def manage(x): raise ValueError(x['term'])
    store.manage = manage
    return store, name
""", encoding='utf-8')
        got = self.talk(ask(1, action='find', term='secret words'), ask(2, action='load'), store=str(broken))
        self.assertEqual((got[0]['pages'], got[1]['type']), ([{'notice': 'That did not work (ValueError).'}], 'reply'))
        self.assertIn('find: ValueError at broken.py:4', self.errors)
        self.assertNotIn('secret', self.errors)

    def test_an_answer_that_is_no_line(self):
        """The host ends a service that sends what it does not take. What can be mended is, and otherwise only this request fails."""
        odd = pathlib.Path(self.folder.name) / 'odd.py'
        odd.write_text(f"""import runpy
def opened():
    store, name = runpy.run_path({STORE!r})['opened']()
    real = store.manage
    odd = dict(number=float('nan'), half='a\\ud83d', pair='\\ud83d\\ude42', bytes=b'x', none=object())
    store.manage = lambda x: dict(library=odd[x['term']]) if x['action'] == 'find' else real(x)
    return store, name
""", encoding='utf-8')
        words = 'number', 'half', 'pair', 'bytes', 'none'
        got = self.talk(*(ask(n, action='find', term=w) for n, w in enumerate(words, 1)), ask(6, action='load'), store=str(odd))
        self.assertEqual([g['pages'][0]['library'] if g['type'] == 'reply' else g['code'] for g in got[:5]], [None, 'a\ufffd', '\U0001f642', 'x', 'failed']); self.assertIn('rooms', got[5]['pages'][0])

    def test_host_gone_in_the_middle_of_a_line(self):
        self.assertEqual(len(self.talk(ask(1, action='load'), b'{"v":2,"type":"requ', end=b'')), 1)

    def test_a_store_that_cannot_open(self):
        os.mkdir(pathlib.Path(self.folder.name) / 'artifacts')
        os.mkdir(pathlib.Path(self.folder.name) / 'history.db')
        p = subprocess.run([sys.executable, '-I', '-B', str(ROOT / 'service' / 'denbox_service.py'), STORE], cwd=self.folder.name, input=b'', capture_output=True, timeout=30)
        self.assertEqual((p.returncode, contract.answer(p.stdout.strip())), (1, dict(v=2, type='fault', id=None, code='store')))

    def test_a_line_for_the_log_that_is_being_written_at_the_end(self):
        """A thread of the service may be writing a line for the log while the service ends. It ends in order all the same. tests/closing.py shows what happens otherwise."""
        codes, _, lines = closing.many(12, 'busy', 'now'); self.assertEqual((codes, lines), ({0: 12}, []))

    def test_work_that_is_still_to_be_done_at_the_end(self):
        """The service ends itself, so it has to wait for what Python would have waited for: a thread that is not only there to listen, and what is to be done at the end."""
        slow = pathlib.Path(self.folder.name) / 'slow.py'; slow.write_text('''import atexit, runpy, sys, threading, time
def work(): time.sleep(.5); print('worked', file=sys.stderr, flush=True)
def opened():
    made = runpy.run_path(%r)['opened'](); atexit.register(lambda: print('tidied', file=sys.stderr, flush=True)); real = made[0].drop_temporary
    def last(): threading.Thread(target=work).start(); return real()   # while the service closes
    made[0].drop_temporary = last
    return made
''' % STORE, encoding='utf-8')
        self.talk(ask(1, action='load'), store=str(slow)); self.assertEqual(self.errors.split(), ['worked', 'tidied'])


if __name__ == '__main__': unittest.main()
