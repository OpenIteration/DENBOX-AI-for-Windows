"""Removal of data, and what else happens while a backup is made or checked (service/backup.py). The data and the programs that are ended by force are those of test_backup.py; they are
two files so that both can run side by side."""
import contextlib, itertools, json, os, pathlib, shutil, subprocess, sys, threading, time, unittest, zipfile
from unittest import mock

from test_service import ROOT, STORE, ask
import test_backup
import backends, backup, contract, denbox_service, download, spare

files, content, digest, WINDOWS = test_backup.files, test_backup.content, test_backup.digest, test_backup.WINDOWS


class Meanwhile(test_backup.Data):
    """A backup is made or checked while the person goes on."""
    def setUp(self):
        super().setUp()
        self.fill()
        self.start()

    @contextlib.contextmanager
    def held(self, what):
        """Inside, the work stands still in the middle: at the large file, after its first piece. A stop ends that, too."""
        at, on, real = threading.Event(), threading.Event(), backup.Work.step
        def step(work, more=0, **about):
            if more == 1 << 20 and not at.is_set():
                at.set()
                while not work.stop and not on.wait(.01): pass
            real(work, more, **about)
        with mock.patch.object(backup.Work, 'step', step):
            first = self.ask(*what[:1], **what[1])
            self.assertEqual([p.get('backupBusy') for p in first], [True, None])
            self.assertTrue(at.wait(60))
            try: yield
            finally: on.set()

    def test_other_requests_while_it_is_made(self):
        """They are done at once. The backup holds the chats as they were when it was asked for, and says which files were gone."""
        pathlib.Path('artifacts/c after it.txt').write_text('x')
        rows = len(content()['turns'])
        with self.held(('backupMake', dict(path=self.picked()))):
            self.say('newer words')
            os.remove('artifacts/big.bin')   # is being read
            os.remove('artifacts/c after it.txt')
            spare.drop()                       # as when something is deleted for good
            self.assertTrue(os.path.exists(backup.COPY), 'the backup may still need it')
            self.assertIn('rows', self.ask('load')[0])
            self.assertEqual([p for p in self.ask('load') if 'backupBusy' in p or 'working' in p][0], dict(backupBusy=True), 'a page that is loaded again knows it')
            before = files()
            for action, more in (('backupMake', dict(path=self.picked('b.zip'))), ('backupRestore', dict(path=str(test_backup.BY_MAC))), ('restoreConfirm', {}), ('removeConfirm', dict(groups=['backups', 'chats']))):
                self.assertIn('Wait until it is finished', self.told(self.ask(action, **more)))
            self.assertEqual((self.ask('restoreCancel'), files()), ([], before))
        said = self.told(self.rest())
        self.assertIn('1 file(s) were removed while', said)
        self.assertIn(f'with {rows} message(s)', said)
        self.assertFalse(os.path.exists(backup.COPY))
        with zipfile.ZipFile(self.picked()) as z: self.assertEqual((z.testzip(), z.getinfo('artifacts/big.bin').file_size, 'artifacts/c after it.txt' in z.namelist()), (None, 3_000_000, False))
        self.assertEqual({v['working']['saving'] for v in self.ask('backupMake', path=self.picked('c.zip')) + self.rest() if v.get('working')}, {True}); os.remove(self.picked('c.zip'))   # the window asks before it closes
        with self.held(('backupRestore', dict(path=self.picked()))):
            before = files()
            self.assertEqual((self.ask('restoreCancel'), files()), ([], before), 'an answer to an older question')
        self.assertEqual(self.rest()[-1]['restoreCheck']['messages'], rows)
        self.act('restoreConfirm')
        self.act('load')
        self.assertNotIn('newer words', str(content()['turns']))

    def test_cancelled(self):
        """Nothing is left of it, neither where the person wanted it nor in the data."""
        path = self.backed_up()
        good, before = digest(path), files(but=('history',))
        for action, said in (('backupMake', 'No file was saved'), ('backupRestore', 'Nothing was changed')):
            with self.subTest(action):
                with self.held((action, dict(path=path))): self.assertEqual(self.ask('backupStop'), [])
                pages = self.rest()
                self.assertIn('cancelled', self.told(pages))
                self.assertIn(said, self.told(pages))
                self.assertTrue({'working', 'backupBusy'} <= {k for p in pages[-3:] for k, v in p.items() if not v}, 'the page is told that it is over')
                self.assertEqual((digest(path), files(but=('history',)), sorted(p.name for p in self.root.iterdir())), (good, before, ['a b.zip', 'data', 'host.log']))
                self.assertFalse(os.path.exists(backup.COPY) or os.path.exists(backup.WAITING))
        self.assertIn('not ready any more', self.told(self.act('restoreConfirm')))
        self.assertEqual(self.ask('backupStop'), [], 'too late, or pressed twice')
        self.backed_up()

    def test_the_app_is_closed_meanwhile(self):
        """It ends soon, and the next start says that there is no backup. A check leaves nothing to tell."""
        path = self.backed_up()
        for action, name, said in (('backupMake', 'b.zip', 'was not saved'), ('backupRestore', 'a b.zip', '')):
            with self.subTest(action):
                with self.held((action, dict(path=self.picked(name)))):
                    work, start = self.service.work, time.monotonic()
                    self.end()
                self.assertLess(time.monotonic() - start, 3)
                self.assertFalse(work.thread.is_alive())
                self.assertFalse((self.root / 'b.zip').exists())
                told = self.told(self.start())
                self.assertEqual((said in told, bool(told)), (True, bool(said)))
                self.assertFalse(os.path.exists(backup.COPY) or os.path.exists(backup.WAITING) or os.path.exists(backup.HALF))

    def test_how_far_it_is(self):
        path = self.picked()
        def at_once(say):   # the app reads the number when the page is told, and on a busy PC several steps would then show the same one
            if getattr(say, '__name__', '') == 'page': say = (lambda told: lambda: told)(say())
            self.todo.put(say)
        self.service.later = at_once
        for action, words in (('backupMake', ['Saving the backup…']), ('backupRestore', ['Checking the backup…', 'Trying the chats of the backup…'])):
            with self.subTest(action), mock.patch.object(backup.time, 'monotonic', itertools.count(1).__next__):   # every step is shown
                self.assertTrue(any(p.get('working') for p in self.ask(action, path=path)))   # the first page is made while the work runs already, so it may be ahead of the first step
                steps = [p['working'] for p in self.rest() if p.get('working')]
                self.assertEqual(list(dict.fromkeys(s['text'] for s in steps)), words)
                done, total = [s['done'] for s in steps], steps[-1]['total']
                self.assertEqual((done, done[-1]), (sorted(done), total))
                self.assertGreater(len(set(done)), 5)
                self.assertGreater(total, 3_000_000)

    def test_the_check_leaves_the_folder_of_the_app(self):
        """Other parts use names in the current folder at the same time. The history is tried by a program of its own, which cannot speak to the host."""
        path, here, real = self.backed_up(), os.getcwd(), subprocess.Popen
        seen = []
        def started(*a, **more): seen.append(more); return real(*a, **more)
        with mock.patch.object(backup.subprocess, 'Popen', started), mock.patch.object(os, 'chdir', side_effect=AssertionError): self.assertIn('restoreCheck', self.act('backupRestore', path=path)[0])
        self.assertEqual((os.getcwd(), [[m[k] for k in ('stdin', 'stdout', 'stderr')] for m in seen]), (here, [[subprocess.DEVNULL] * 3]))


class Stopped(test_backup.Ended):
    def test_remove(self):
        """Above all the spare copy: alone, it would bring the chats back."""
        self.fill()
        self.start()
        self.say('newer words')
        self.end()
        theirs, done = ('artifacts/', 'drafts/', 'cases/', 'knowledge/', 'skills/', 'active-model'), 0
        all_ = [n for n in files() if n.startswith(theirs)]
        for said, there in self.every_stop(dict(action='removeConfirm', groups=['chats'])):
            left = [n for n in there if n.startswith(theirs)]
            if left: self.assertEqual((left, 'newer words' in str(content()['turns'])), (all_, True))   # stopped before the yes was written down
            else:
                done += 1
                self.assertEqual((len(content()['rooms']), content()['turns'], left), (1, [], []))
            self.assertIn('models/registry.json', there)
        self.assertGreater(done, 5)


class Remove(test_backup.Data):
    def setUp(self):
        super().setUp()
        self.fill()
        for name in ('my own.txt', '../my own too.txt', 'history.txt', 'Backups/before-restore-x/history.db', 'checkpoints/1/turn.json', 'agent-journal/1.jsonl', 'ledger/ledger.jsonl', 'secure/folder.bin', 'shared-tab/orders.json', 'history.damaged-20260101-000000.db', 'history.before-v2.db', download.file(backends.MODELS[0]), download.part(backends.MODELS[0]), 'download.json'):
            pathlib.Path(name).parent.mkdir(parents=True, exist_ok=True)
            pathlib.Path(name).write_text('x')
        self.start()

    def test_the_choice_of_a_model_goes_with_the_model(self):
        """The record of a downloaded model stays when only the chats are removed, or nothing would answer although the model is still there."""
        there = lambda group: 'active-model.json' in next(g['items'] for g in backup.removable() if g['group'] == group)
        for record, chats in ((dict(runtime='llama-cpu', path=os.path.abspath(download.file(backends.MODELS[0]))), False), (dict(runtime='llama-cpu', path='C:\\mine.gguf'), True), (dict(runtime='cloud', model='a/b:c'), True), (dict(runtime='ollama', model='x'), True), ('x', True)):
            with self.subTest(record): pathlib.Path('active-model.json').write_text(json.dumps(record)); self.assertEqual(there('chats'), chats)

    def test_the_way_of_a_browser_goes_with_the_chats(self):
        """Its entry names a file in the folder that is moved. An entry of another copy of DENBOX AI stays."""
        import registry, tabwin
        real = tabwin.Browsers
        key = lambda name: 'Software\\' + name + '\\NativeMessagingHosts\\local.denbox.tab'
        with registry.made() as reg, unittest.mock.patch.object(tabwin, 'Browsers', lambda folder, _=None: real(folder, reg)):
            registry.told(reg, reg.HKEY_CURRENT_USER, key('Google\\Chrome'), str(pathlib.Path('shared-tab/local.denbox.tab.json').resolve())); registry.told(reg, reg.HKEY_CURRENT_USER, key('Microsoft\\Edge'), 'C:\\elsewhere\\local.denbox.tab.json')
            self.act('removeConfirm', groups=['logs']); self.assertIsNotNone(registry.read(reg, reg.HKEY_CURRENT_USER, key('Google\\Chrome')))
            self.act('removeConfirm', groups=['chats']); self.act('load')
            self.assertEqual([registry.read(reg, reg.HKEY_CURRENT_USER, key(n)) for n in ('Google\\Chrome', 'Microsoft\\Edge')], [None, 'C:\\elsewhere\\local.denbox.tab.json']); self.assertFalse(os.path.exists('shared-tab'))

    def test_only_what_was_chosen(self):
        """Each choice alone, and all together, on the same data. What belongs to nobody's choice always stays."""
        groups = {'chats': ('artifacts/big.bin', 'cases/cases.db', 'history.damaged-20260101-000000.db', 'active-model.json', 'checkpoints/1/turn.json', 'agent-journal/1.jsonl', 'ledger/ledger.jsonl', 'shared-tab/orders.json'), 'secure': ('secure/folder.bin',), 'backups': ('Backups/before-restore-x/history.db',), 'models': (download.file(backends.MODELS[0]), download.part(backends.MODELS[0]), 'download.json'), 'logs': ('../host.log',)}
        others = ('my own.txt', '../my own too.txt', 'history.txt', 'models/registry.json', 'plugins/beispiel/denbox-plugin.json')
        shown = {g['group']: g for g in self.act('removeInfo')[0]['removeInfo']}
        self.assertEqual({g: bool(v['items']) and v['bytes'] > 0 for g, v in shown.items()}, dict.fromkeys(groups, True))
        self.end()
        shutil.copytree(self.root, self.root.parent / (self.root.name + ' copy'))
        copy = self.root.parent / (self.root.name + ' copy')
        self.addCleanup(shutil.rmtree, copy, True)
        for chosen in (['chats'], ['backups'], ['models'], ['logs'], ['secure'], ['chats', 'secure', 'backups', 'models', 'logs']):
            with self.subTest(chosen):
                self.start()
                pages = self.act('removeConfirm', groups=chosen)
                said = self.told(self.act('load') if {'chats', 'models'} & set(chosen) else pages)
                self.assertIn('Moved to the Recycle Bin', said)
                self.assertNotIn('could not be moved', said)
                self.assertEqual({n: os.path.exists(n) for g in groups for n in groups[g]}, {n: g not in chosen for g in groups for n in groups[g]} | ({'download.json': True} if 'models' in chosen else {}))
                if 'models' in chosen: self.assertEqual((download.record()['state'], download.record()['deleted']), ('CANCELED', True))   # so that no question brings the model back by itself
                self.assertEqual([n for n in others if not os.path.exists(n)], [])
                self.assertEqual((content()['turns'] == [], not os.path.exists('history.before-v2.db')), ('chats' in chosen,) * 2)   # an empty new history makes no copy of itself
                self.end()
                os.chdir(self.root.parent)
                shutil.rmtree(self.root)
                shutil.copytree(copy, self.root)
                os.chdir(self.root / 'data')

    def test_nothing_without_a_clear_choice(self):
        before = files(self.root)
        for groups in ([], ['everything'], ['chats', '../my own too.txt']):
            with self.subTest(groups):
                pages = self.act('removeConfirm', groups=groups)
                self.assertIn('Choose at least one', self.told(self.act('load') if pages == [dict(reopen=True)] else pages))
        self.end()
        self.assertEqual({n: d for n, d in files(self.root).items() if 'history' not in n}, {n: d for n, d in before.items() if 'history' not in n})
        self.assertNotEqual(content()['turns'], [])

    def test_a_link_stays(self):
        outside = self.root / 'outside'
        outside.mkdir()
        (outside / 'private.txt').write_text('mine')
        shutil.rmtree('Backups')
        if WINDOWS:
            import _winapi
            _winapi.CreateJunction(str(outside), str(pathlib.Path('Backups').resolve()))
        else: os.symlink(outside, 'Backups')
        self.assertEqual(next(g for g in self.act('removeInfo')[0]['removeInfo'] if g['group'] == 'backups')['items'], [])
        self.act('removeConfirm', groups=['backups'])
        self.assertTrue((outside / 'private.txt').exists() and backup.link('Backups'))

    def test_what_could_not_be_moved_is_named(self):
        real = backup.recycle
        with mock.patch.object(backup, 'recycle', lambda path: False if path == 'cases' else real(path)): self.act('removeConfirm', groups=['chats'])
        self.assertRegex(self.told(self.act('load')), 'could not be moved and is still there: cases')
        self.assertTrue(os.path.exists('cases/cases.db'))

    @unittest.skipUnless(WINDOWS, 'needs Windows')
    def test_the_recycle_bin(self):
        """With only the environment that the host passes on. The folder is in the Bin afterwards, with its old place written down, and the test takes it out again."""
        mark = pathlib.Path('Backups').resolve()
        self.end()
        kept = 'SystemRoot SystemDrive TEMP TMP USERPROFILE LOCALAPPDATA APPDATA NUMBER_OF_PROCESSORS'.split()
        p = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(ROOT / 'service/denbox_service.py'), STORE], input=ask(1, action='removeConfirm', groups=['backups']) + b'\n', capture_output=True, timeout=60,
                           env={k: os.environ[k] for k in kept if k in os.environ})
        self.assertIn('Moved to the Recycle Bin', self.told(contract.answer(p.stdout.splitlines()[1])['pages']), p.stderr)
        self.assertFalse(mark.exists())
        found = []
        for info in pathlib.Path(mark.drive + '\\$Recycle.Bin').glob('S-*/$I*'):
            with contextlib.suppress(OSError):
                if str(mark).encode('utf-16-le').lower() in info.read_bytes().lower(): found.append(info)
        self.assertEqual(len(found), 1)
        thing = found[0].with_name('$R' + found[0].name[2:])
        self.assertTrue((thing / 'before-restore-x/history.db').exists())
        shutil.rmtree(thing)
        found[0].unlink()


if __name__ == '__main__': unittest.main()
