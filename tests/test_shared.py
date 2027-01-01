"""The same chats and settings as the Mac app's own tests, on this system, through the files and the service that the app uses.
Data written by DENBOX AI 0.16.0 for Mac must come out the same here, to the last byte of every field."""
import ast, base64, contextlib, hashlib, json, os, pathlib, runpy, sqlite3, subprocess, sys, tempfile, unittest, unittest.mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
UP = ROOT / 'upstream'
sys.path.insert(0, str(ROOT / 'service'))
import contract, windows

WORLD = runpy.run_path(str(UP / 'shared/fixtures/make.py'))['world']()
MADE = json.loads((UP / 'tests/made_by_0.16.0.json').read_text('utf-8'))
AFTER = '6f7ec97a6becdd8c2445ba98f9b0958797b72d87d4d66bfd8f67b6fc9124c7c4'   # of everything in the database of 0.16.0 after one start. The same number on the Mac (0.17.1) and on Windows
SHIPPED = [*sorted((ROOT / 'service').glob('*.py')), *(UP / n for n in ('store.py', 'own.py', 'rescue.py', 'backends.py', 'characters.py', 'agent.py', 'linked.py', 'linked_core.py', 'linked_export.py', 'linked_extract.py', 'linked_formula.py', 'linked_store.py', 'scene_store.py'))]


def content():
    """Every table with its columns and rows, without what only the version of SQLite decides."""
    db = sqlite3.connect('history.db')
    try: return {t: [[c[1] for c in db.execute(f'pragma table_info("{t}")')], sorted((list(r) for r in db.execute(f'select * from "{t}"')), key=repr)]
                 for t, in db.execute("select name from sqlite_master where type='table' order by name").fetchall()}
    finally: db.close()


def files(): return {p.as_posix(): p.read_bytes() for p in pathlib.Path('.').rglob('*') if p.is_file() and p.suffix != '.db' and p.name not in ('system-events.json', 'system-events.copy.json')}   # in these two the built-in engine counts its starts


class Shared(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='denbox tést ')
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder.name)

    def talk(self, *bodies, log=''):
        """One run of the service, from start to end. `log`: the pattern of all that it may write to its log."""
        p = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(ROOT / 'service/denbox_service.py'), str(UP / 'store.py')], timeout=60, capture_output=True,
                           input=b''.join(contract.line(type='request', id=n, body=b) + b'\n' for n, b in enumerate(bodies, 1)))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertRegex(p.stderr.decode(), rf'\A{log}\Z')
        out = [contract.answer(l) for l in p.stdout.splitlines()][1:]
        self.assertEqual([a['type'] for a in out], ['reply'] * len(bodies))
        return [a['pages'] for a in out]

    def test_the_test_data(self):
        for name in ('check.py', 'test.py'):
            p = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(UP / 'shared/fixtures' / name)], capture_output=True, timeout=60)
            self.assertEqual(p.returncode, 0, p.stderr.decode())

    def test_chats(self):
        store, *_ = windows.store(UP / 'store.py')   # as the service opens it
        self.addCleanup(store.db.close)
        rooms = lambda: store.db.execute('select count(*) from rooms').fetchone()[0]
        for c in WORLD['chats']:
            before = rooms()
            try: got = store.load(json.loads(c['raw']) if 'raw' in c else c['data'])
            except ValueError: got = 'refused'
            with self.subTest(c['id']): self.assertEqual((got, rooms()), (c['expect'], before + (0 if got == 'refused' else got)))
        back = store.export()['chats']
        given = next(c for c in WORLD['chats'] if c['id'] == 'good')['data']['chats']
        first = len(back) - len(given)
        for want, chat in zip(given, back[first:], strict=True):
            if 'parentIndex' in chat: chat['parentIndex'] -= first
            self.assertEqual(want, chat)

    def test_settings_after_a_new_start(self):
        kept, ignored = WORLD['settings']['kept'], WORLD['settings']['ignored']
        old = self.talk(dict(action='load'))[0][0]['prefs']
        self.talk(*(dict(action='pref', key=k, value=v) for k, v in {**kept, **ignored}.items()))
        new = self.talk(dict(action='load'))[0][0]['prefs']
        self.assertEqual({k: new.get(k) for k in kept}, kept)
        self.assertEqual({k: new.get(k) for k in ignored}, {k: old.get(k) for k in ignored})

    def test_data_of_0_16_0(self):
        for name, raw in MADE['files'].items():
            pathlib.Path(name).parent.mkdir(parents=True, exist_ok=True)
            pathlib.Path(name).write_bytes(base64.b64decode(raw))
        db = sqlite3.connect('history.db')
        db.executescript(MADE['databases']['history.db'])
        db.close()
        was, had = content(), files()
        self.talk(dict(action='load'))
        now, have = content(), files()
        added = {t: now.pop(t)[1] for t in ('linked', 'linked_branches', 'linked_revisions', 'linked_sources', 'scenes', 'scene_revisions', 'scene_assets')}
        self.assertEqual(added, dict.fromkeys(added, []))   # the tables of the projects and the scenes are new, and empty. AFTER is of everything else
        temporary = json.loads(next(r[was['turns'][0].index('files')] for r in was['turns'][1] if r[was['turns'][0].index('room')] == MADE['ids']['temp']))
        self.assertEqual(have, {k: v for k, v in had.items() if k not in {'artifacts/' + n for n in temporary}})   # only the temporary chat's file is gone
        for table, (columns, _) in was.items(): self.assertEqual(now[table][0][:len(columns)], columns)              # columns are only added
        columns, runs = now['agent_runs']; self.assertEqual((columns[-1], {r[-1] for r in runs}), ('noted', {0})); older = now | dict(agent_runs=[columns[:-1], [r[:-1] for r in runs]])   # a new column, and empty
        self.assertEqual(hashlib.sha256(json.dumps(older, ensure_ascii=False, sort_keys=True).encode()).hexdigest(), AFTER)
        self.talk(dict(action='load'))
        # A second start changes nothing but the highest message number it has seen: that one was in the temporary chat.
        again = content()
        for t in added: self.assertEqual(again.pop(t)[1], [])
        for c in (now, again): c['settings'][1] = [r for r in c['settings'][1] if r[0] != 'local.seen']
        self.assertEqual((again, files()), (now, have))

    def test_a_damaged_history_is_kept(self):
        pathlib.Path('history.db').write_bytes(b'This is not a database. ' * 500)
        page = self.talk(dict(action='load'))[0]
        kept = next(p['setAside'] for p in page if 'setAside' in p)
        self.assertEqual(pathlib.Path(kept).read_bytes(), b'This is not a database. ' * 500)
        self.assertEqual(self.talk(dict(action='load'))[0][0]['rows'], [])

    def test_a_damaged_history_that_windows_does_not_move(self):
        """What Windows does while the store still has the file open, on every system: the first move is refused."""
        pathlib.Path('history.db').write_bytes(b'This is not a database. ' * 500)
        real, tries = os.replace, []
        def replace(a, b):
            tries.append(a)
            if len(tries) == 1: raise PermissionError(13, 'in use', a, 32, b)
            real(a, b)
        with unittest.mock.patch('os.replace', replace), unittest.mock.patch.object(windows.spare, 'torn', return_value=False): store, name, _ = windows.store(UP / 'store.py')   # damage that only the store notices
        self.addCleanup(store.db.close)
        self.assertEqual(tries[:2], ['history.db'] * 2)
        self.assertEqual(pathlib.Path(name).read_bytes(), b'This is not a database. ' * 500)
        self.assertEqual(store.db.execute('select count(*) from rooms').fetchone(), (1,))

    def test_another_refusal_moves_nothing(self):
        """A good history stays where it is, whatever else Windows refuses."""
        opened = unittest.mock.Mock(side_effect=PermissionError(13, 'in use', 'artifacts/Harbor-1.txt'))
        with contextlib.closing(sqlite3.connect('history.db')) as db: db.execute('create table rooms(id integer primary key)'); db.commit()
        good = pathlib.Path('history.db').read_bytes()
        with unittest.mock.patch('runpy.run_path', return_value=dict(opened=opened)), self.assertRaises(PermissionError): windows.store('store.py')
        self.assertEqual((sorted(p.name for p in pathlib.Path('.').iterdir()), pathlib.Path('history.db').read_bytes()), (sorted(['history.db', windows.spare.SPARE]), good))

    @unittest.skipUnless(os.name == 'nt', 'only Windows refuses to delete an open file')
    def test_a_file_that_is_open_elsewhere(self):
        self.talk(dict(action='load'))
        pathlib.Path('artifacts/Harbor-1.txt').write_text('x')
        db = sqlite3.connect('history.db')
        room = db.execute("insert into rooms(title,trashed) values('old',1)").lastrowid
        db.execute("insert into turns(question,response,files,room,slot) values('q','a','[\"Harbor-1.txt\"]',?,1)", (room,))
        db.commit()
        db.close()
        with open('artifacts/Harbor-1.txt'): got = self.talk(dict(action='purge', ids=[room]), log=r'purge: PermissionError at pathlib\.py:\d+\s+')   # the kind and place, no name
        self.assertIn('open in another program', got[0][0]['notice'])
        self.assertIn(room, [r[0] for r in content()['rooms'][1]])   # nothing half done
        self.talk(dict(action='purge', ids=[room]))
        self.assertNotIn(room, [r[0] for r in content()['rooms'][1]])
        self.assertFalse(pathlib.Path('artifacts/Harbor-1.txt').exists())


class Imports(unittest.TestCase):
    """Nothing that ships needs a module of the Mac, or one that only Unix has. The one part from elsewhere is pypdf, and only the reader in its container may load it.
    What the shared files load of the Mac stands in MAC: in one function each, which does without it or which nothing here calls."""
    MAC = {'linked_export.py': {'_pdf': {'Foundation', 'Quartz', 'WebKit'}}, 'agent.py': {'ondisk': {'fcntl'}}, 'checkout.py': {'alone': {'fcntl'}}, 'brain.py': {'_check': {'fcntl'}}, 'browse.py': {'_ago': {'Quartz'}, '_front': {'AppKit'}}, 'folder.py': {'person': {'objc'}, '_aes': {'cryptography.hazmat.primitives.ciphers.aead'}},
           'ledger.py': {'_lock': {'fcntl'}}, 'weather.py': {'region': {'Foundation'}}, 'brainworker.py': {'on_mac': {'llamacpp'}}}
    def test_every_import_is_in_python_itself(self):
        own = {p.stem for p in (ROOT / 'service').glob('*.py')}
        for path in SHIPPED:
            tree, macs = ast.parse(path.read_text('utf-8')), self.MAC.get(path.name, {})
            allowed = {id(n) for f in ast.walk(tree) if isinstance(f, ast.FunctionDef) and f.name in macs for n in ast.walk(f) if isinstance(n, (ast.Import, ast.ImportFrom)) and {a.name for a in n.names} | {getattr(n, 'module', None)} & macs[f.name]}
            for node in ast.walk(tree):
                if id(node) in allowed: continue
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ''] if isinstance(node, ast.ImportFrom) else []
                for name in names:
                    with self.subTest(file=path.name, module=name):
                        self.assertIn(name.partition('.')[0], sys.stdlib_module_names | own | ({'pypdf'} if path.name == 'reader.py' else set()))
                        self.assertNotIn(name.partition('.')[0], {'fcntl', 'grp', 'posix', 'pty', 'pwd', 'resource', 'syslog', 'termios', 'tty'})


if __name__ == '__main__': unittest.main()
