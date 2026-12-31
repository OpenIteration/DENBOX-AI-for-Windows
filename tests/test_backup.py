"""Backup and restore (service/backup.py) through the service itself; test_removal.py has the removal, and what else happens meanwhile. Only Windows knows its paths, so elsewhere the
check of the picked place has a stand-in. So has the Recycle Bin, on Windows too: only one test puts something into the real one, and takes it out again."""
import base64, collections, concurrent.futures, contextlib, hashlib, io, itertools, json, os, pathlib, queue, re, shutil, sqlite3, struct, subprocess, sys, tempfile, threading, time, unittest, zipfile
from unittest import mock

from test_service import ROOT, STORE, ask
import backends, backup, contract, denbox_service, download, places, spare

WINDOWS = sys.platform == 'win32'
if not WINDOWS: import fcntl
MADE = json.loads((ROOT / 'upstream/tests/made_by_0.16.0.json').read_text('utf-8'))
BY_MAC = ROOT / 'tests/backup_by_mac.zip'   # written by backup.py of DENBOX AI for Mac (947dab8) from the data above
STAND_INS = '''
import contextlib, os
def recycle(path):
    os.makedirs('../bin', exist_ok=True)
    places.patient(os.rename, path, os.path.join('../bin', os.path.basename(path)))   # a folder that a virus scanner is just looking into
    return True
backup.recycle = recycle
''' + ('' if WINDOWS else '''
def there(path, folder=None, picked=False):
    if not os.path.lexists(os.path.dirname(path)): raise places.Refused('That file or folder is not there.')
    return path
places.allowed, places.held, places.place = there, contextlib.nullcontext, lambda file: file.name
''')
# The service, which ends itself by force right before step number `stop` of what the person has agreed to.
STOPPED = f'''
import os, sys
sys.path.insert(0, {str(ROOT / 'service')!r})
import backup, places, denbox_service
{STAND_INS}
left = int(sys.argv[2])
def counted(what):
    def do(*a, **more):
        global left
        if agreed and not left: os._exit(9)
        left -= agreed
        return what(*a, **more)
    return do
agreed = False
def begin(what):
    def do(*a):
        global agreed
        agreed = True
        what(*a)
    return do
backup.restore, backup.remove, backup.recycle = begin(backup.restore), begin(backup.remove), counted(backup.recycle)
for name in ('rename', 'replace', 'remove'): setattr(os, name, counted(getattr(os, name)))
sys.exit(denbox_service.main(sys.argv[1]))
'''


def digest(path): return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def files(folder='.', but=()): return {p.relative_to(folder).as_posix(): digest(p) for p in sorted(pathlib.Path(folder).rglob('*')) if p.is_file() and not p.name.startswith(but or '\0')}


def content(name='history.db'):
    db = sqlite3.connect(name)
    try: return {t: sorted(map(repr, db.execute(f'select * from "{t}"'))) for t, in db.execute("select name from sqlite_master where type='table'").fetchall()}
    finally: db.close()


def held(folder):
    """The files in this folder that this program still has open. Windows would not remove them; here nobody would notice."""
    out, top = [], os.path.realpath(folder) + os.sep
    for n in os.listdir('/dev/fd'):
        try: path = fcntl.fcntl(int(n), fcntl.F_GETPATH, bytes(1024)).split(b'\0')[0].decode() if sys.platform == 'darwin' else os.readlink(f'/proc/self/fd/{n}')
        except OSError: continue   # the one that lists them
        if path.startswith(top): out.append(path.removeprefix(top))
    return sorted(out)


class Data(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='denbox tést ')
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(os.path.realpath(folder.name))   # the app's own folder: data beside the log
        (self.root / 'data').mkdir()
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.root / 'data')
        before = {(m, n): getattr(m, n) for m, n in ((places, 'allowed'), (places, 'held'), (places, 'place'), (backup, 'recycle'))}
        self.addCleanup(lambda: [setattr(m, n, v) for (m, n), v in before.items()])
        exec(STAND_INS, dict(places=places, backup=backup))
        self.service = None
        self.addCleanup(self.end)
        self.left, real = [], backup.drop   # what was still open or still there each time the unpacked files of a backup were removed
        def drop():
            if not WINDOWS: self.left += held(backup.WAITING)
            real()
            if os.path.lexists(backup.WAITING): self.left.append(backup.WAITING)
        self.addCleanup(setattr, backup, 'drop', real)
        backup.drop = drop
        self.addCleanup(lambda: self.assertEqual(self.left, [], 'open or left when the unpacked files were removed'))

    def fill(self):
        """The shared data of 0.16.0, and one file of every kind that a person could have."""
        db = sqlite3.connect('history.db')
        db.executescript(MADE['databases']['history.db'])
        db.close()
        os.mkdir('cases')
        db = sqlite3.connect('cases/cases.db')
        db.execute('create table cases(id integer primary key, name text unique not null, created real)')
        db.close()
        more = {'knowledge/a/Notizen zu Tee 茶.txt': 'Grün'.encode(), 'artifacts/big.bin': os.urandom(1_500_000) + b'PK\1\2' + os.urandom(1_499_996), 'artifacts/empty.txt': b''}
        for name, data in ({n: base64.b64decode(d) for n, d in MADE['files'].items()} | more).items():
            path = pathlib.Path(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        (self.root / 'host.log').write_text('2026-12-23T10:00:00Z    100 ms  end\n')

    def start(self):
        self.service, self.todo = denbox_service.Service(STORE), queue.SimpleQueue()
        self.service.later = self.todo.put
        return self.act('load')

    def end(self):
        if self.service: self.service.close()
        self.service = None

    def ask(self, action, **more): return self.service.act(dict(action=action, **more))

    def rest(self):
        """What the page gets until the work on a backup is at its end."""
        pages = []
        while self.service.work: pages += self.todo.get(timeout=60)()
        return pages

    def act(self, action, **more): return [p for p in self.ask(action, **more) + self.rest() if not p.keys() & {'working', 'backupBusy'}]

    def told(self, pages): return ' '.join(p.get('notice', '') for p in pages)

    def picked(self, name='a b.zip'): return str(self.root / name)

    def backed_up(self):
        said = self.told(self.act('backupMake', path=self.picked()))
        self.assertIn('Saved a backup of', said)
        self.assertRegex(said, 'not encrypted.*Keys and passwords are not in it')
        return self.picked()

    def say(self, words):
        store = self.service.store
        store.db.execute('update turns set response=? where id=?', (words, store.insert(words)))
        store.db.commit()


class Restore(Data):
    def test_there_and_back(self):
        """Every file and every row is the same afterwards, and what was there in between is kept."""
        self.fill()
        self.start()
        path = self.backed_up()
        self.end()
        good, rows = files(but=('history', 'active')), content()
        cases = content('cases/cases.db')
        self.start()
        self.say('newer words')
        pathlib.Path('artifacts/Harbor-30.md').write_text('changed')
        pathlib.Path('artifacts/new.txt').write_text('newer file')
        shutil.rmtree('knowledge')
        check = self.act('backupRestore', path=path)[0]['restoreCheck']
        self.assertEqual((check['chats'], check['messages']), (len(rows['rooms']), len(rows['turns'])))
        self.assertEqual(pathlib.Path('artifacts/Harbor-30.md').read_text(), 'changed', 'nothing changes before the yes')
        self.assertEqual(self.act('restoreConfirm'), [dict(reopen=True)])
        self.assertEqual(self.act('typing', id=self.service.store.current, text='of the old page'), [])
        packet, said = self.act('load')
        self.assertIn('Restored the backup of 20', said['notice'])
        self.assertFalse(any(room[10] == 'of the old page' for room in packet['rooms']))
        self.end()
        kept, = pathlib.Path('Backups').iterdir()
        self.assertIn(str(kept.resolve()), said['notice'])
        apart = 'Backups/', 'models/', 'plugins/', 'cases/cases.db'   # the last one gets its indexes made again, so its rows are compared
        self.assertEqual({n: d for n, d in files(but=('history', 'active')).items() if not n.startswith(apart)}, {n: d for n, d in good.items() if not n.startswith(apart)})
        self.assertEqual(content('cases/cases.db'), cases)
        now = content()
        self.assertEqual({t: now[t] for t in now if t != 'settings'}, {t: rows[t] for t in rows if t != 'settings'})
        self.assertIn('newer words', str(content(kept / 'history.db')['turns']))
        self.assertEqual((kept / 'artifacts/new.txt').read_text(), 'newer file')
        self.assertNotIn(b'newer words', pathlib.Path(spare.SPARE).read_bytes())   # it belongs to the history that is there now
        self.assertFalse(os.path.exists(backup.WAITING))

    def test_files_keep_their_day(self):
        """The list of all files goes by it, the newest first."""
        self.fill(); self.start()
        days = {p: 1_760_000_000 + 86_400 * n for n, p in enumerate(sorted(p for p in pathlib.Path('artifacts').iterdir() if p.is_file()))}
        for p, t in days.items(): os.utime(p, (t, t))
        order = [f[0] for f in self.service.store.library()]; path = self.backed_up()
        self.act('backupRestore', path=path); self.act('restoreConfirm'); self.end(); self.start()
        for p, t in days.items(): self.assertLess(abs(p.stat().st_mtime - t), 3, p)   # a ZIP counts in steps of two seconds
        self.assertEqual([f[0] for f in self.service.store.library()], order)

    def test_a_day_that_is_none(self):
        self.fill(); self.start(); path = self.backed_up()
        raw = pathlib.Path(path).read_bytes(); out = bytearray(raw)
        with zipfile.ZipFile(path) as z:   # month 0, day 0
            for i in z.infolist(): out[i.header_offset + 12:i.header_offset + 14] = bytes(2)
            at = z.start_dir   # the list at the end. The same four bytes can stand in a file before it, too
        while (at := raw.find(b'PK\1\2', at)) >= 0: out[at + 14:at + 16] = bytes(2); at += 4
        pathlib.Path(path).write_bytes(out)
        self.assertIn('restoreCheck', self.act('backupRestore', path=path)[0])
        self.assertLess(abs(os.path.getmtime(os.path.join(backup.NEW, 'artifacts/big.bin')) - time.time()), 600)

    def test_a_number_that_a_file_has_already(self):
        """The chats came back from an older copy, and the files of the days after it are still there."""
        self.fill(); self.start(); store = self.service.store; n = store.next_turn(); self.end()
        for more in range(1, 6): pathlib.Path(f'artifacts/Harbor-{n + more}.txt').write_text('newer')
        self.start(); self.assertGreater(self.service.store.next_turn(), n + 5)

    def test_a_backup_of_the_mac(self):
        self.start()
        check = self.act('backupRestore', path=str(BY_MAC))[0]['restoreCheck']
        self.assertEqual((check['version'], check['chats'], check['messages'], check['files']), ('0.16.3', 19, 33, 9))
        self.act('restoreConfirm')
        self.assertIn('19 chat(s), 33 message(s)', self.told(self.act('load')))
        with zipfile.ZipFile(BY_MAC) as z: want = {f['name']: f['sha256'] for f in json.loads(z.read('manifest.json'))['files'] if f['name'] != 'history.db'}
        self.end()
        self.assertEqual({n: d for n, d in files(but=('history',)).items() if not n.startswith('Backups/')}, want)
        self.assertEqual(len(content()['turns']), 33)

    def test_what_is_not_in_a_backup(self):
        """Only the known places get in: no keys that some part may keep beside them, no temporary chat, no older copies of the chats."""
        self.fill()
        self.start()
        for name in ('opened-model.json', 'active-model.json', 'servers.json', 'vault.json', 'token.txt', '.env', 'tooldata/key', 'history.damaged-20260101-000000.db'):
            pathlib.Path(name).parent.mkdir(exist_ok=True)
            pathlib.Path(name).write_text('hf_SECRETSECRETSECRETSECRET')
        self.act('new', temp=True)
        turn = self.service.store.insert('SECRET question')
        self.service.store.db.execute("update turns set files='[\"Harbor-900.txt\"]' where id=?", (turn,))
        self.service.store.db.commit()
        pathlib.Path('artifacts/Harbor-900.txt').write_text('SECRET file')
        self.act('typing', id=self.service.store.current, text='SECRET draft')
        with zipfile.ZipFile(self.backed_up()) as z:
            self.assertLessEqual({n.split('/')[0] for n in z.namelist()}, {'manifest.json', 'history.db', *backup.FOLDERS})
            for name in z.namelist(): self.assertNotIn(b'SECRET', z.read(name), name)
        self.assertFalse(backup.fits('opened-model.json'))   # nor can a backup bring one: the next start would change rights by it
        self.assertEqual([p.name for p in self.root.iterdir() if p.name.startswith('.denbox')] + [p for p in os.listdir() if p in (backup.COPY, backup.HALF)], [])

    def test_links_are_not_followed(self):
        self.fill()
        self.start()
        outside = self.root / 'outside'
        outside.mkdir()
        (outside / 'private.txt').write_text('SECRET')
        if WINDOWS:
            import _winapi
            _winapi.CreateJunction(str(outside), str(pathlib.Path('artifacts/out').resolve()))
        else: os.symlink(outside, 'artifacts/out')
        self.assertTrue(pathlib.Path('artifacts/out/private.txt').exists(), 'the link does not work, so this shows nothing')
        with zipfile.ZipFile(self.backed_up()) as z: self.assertFalse([n for n in z.namelist() if 'out' in n])

    def refused(self, name, words='Nothing was changed'):
        """This file is not taken, and the data is the same to the last byte."""
        before = files()
        pages = self.act('backupRestore', path=self.picked(name))
        self.assertIn(words, self.told(pages))
        self.assertNotIn('restoreCheck', pages[0])
        self.assertEqual((files(), os.path.exists(backup.WAITING)), (before, False))
        self.assertIn('not ready any more', self.told(self.act('restoreConfirm')))
        self.assertEqual(files(), before)

    def test_damaged(self):
        self.fill()
        self.start()
        raw = pathlib.Path(self.backed_up()).read_bytes()
        middle, end = len(raw) // 2, raw.rindex(b'PK\5\6')
        for n, bad in enumerate((b'', b'no zip', raw[:middle], raw[:-30], raw[:middle] + bytes([raw[middle] ^ 1]) + raw[middle + 1:], raw[:200] + b'\xff' * 50 + raw[250:],
                                 raw[:end + 16] + b'\xff\xff\xff\x7f' + raw[end + 20:])):
            (self.root / f'{n}.zip').write_bytes(bad)
            with self.subTest(n): self.refused(f'{n}.zip')
        self.refused('gone.zip')

    def made_up(self, *more, change=lambda about: None, history=None, name='bad.zip'):
        """A backup in the right form, with these files added: (name, data) or (ZipInfo, data)."""
        db = io.BytesIO(history or pathlib.Path('good.db').read_bytes()).getvalue()
        about = dict(format=1, app='DENBOX AI', version='1', created='2026-12-23T10:00:00', files=[])
        with zipfile.ZipFile(self.root / name, 'w') as z:
            for info, data in [('history.db', db), *more]:
                z.writestr(info, data)
                about['files'].append(dict(name=getattr(info, 'filename', info), size=len(data), sha256=hashlib.sha256(data).hexdigest()))
            change(about)
            z.writestr('manifest.json', json.dumps(about))

    def test_what_the_mac_left_out_is_said(self):
        """The list of an incomplete backup of the Mac app says which parts are missing. The person reads it before the restore."""
        self.start(); self.end(); shutil.copy('history.db', self.root / 'good.db'); shutil.copy('history.db', 'good.db'); self.start()
        for without, words in ((['history', 'nameless', 'files', 'made up', 7], ('history was damaged', 'stay on this PC', 'could not be read and are not in it')), ('history', ()), (None, ())):
            with self.subTest(without=without):
                self.made_up(change=lambda about: about.update(without=without) if without else None)
                said = self.act('backupRestore', path=self.picked('bad.zip'))[0]['restoreCheck'].get('without')
                if not words: self.assertIsNone(said)
                for part in words: self.assertIn(part, said)
                self.assertNotIn('made up', said or ''); self.act('restoreCancel')

    def ready(self):
        """An empty history for made_up(), and the service that runs."""
        self.start(); self.end(); shutil.copy('history.db', 'good.db'); self.start()

    def test_a_file_that_ends_like_one_beside_a_database(self):
        """Only what stands beside one of our databases is left out. An earlier version refuses such a name, and the number of the form makes it say that a newer one made the backup."""
        self.start(); [pathlib.Path(n).write_text('mine') for n in ('artifacts/report.db-wal', 'artifacts/plan-JOURNAL')]
        with zipfile.ZipFile(self.backed_up()) as z: about = json.loads(z.read('manifest.json')); names = z.namelist()
        self.assertEqual((about['format'], {'artifacts/report.db-wal', 'artifacts/plan-JOURNAL'} <= set(names)), (3, True))
        self.end(); shutil.copy('history.db', 'good.db'); self.start()
        self.made_up(('artifacts/x.db-shm', b'a'), change=lambda about: about.update(format=3))
        self.assertEqual(self.act('backupRestore', path=self.picked('bad.zip'))[0]['restoreCheck']['files'], 2); self.act('restoreCancel')

    def test_a_name_that_windows_does_not_have_costs_only_its_file(self):
        """The Mac takes more names and longer paths. Such a file is left out and named, and all else comes back."""
        self.ready()
        for name in ('skills/brief/Why now?.md', 'skills/a "b" <c>|*.md', 'skills/' + 'a folder with a name/' * 9 + 'x.md'):
            with self.subTest(name):
                self.made_up((name, b'a'), ('skills/brief/good.md', b'b'))
                check = self.act('backupRestore', path=self.picked('bad.zip'))[0]['restoreCheck']
                self.assertEqual(check['files'], 2)
                self.assertIn('1 file(s)', check['without']); self.assertIn(name[:30], check['without'])
                self.assertEqual(sorted(files(backup.NEW)), ['history.db', 'skills/brief/good.md'])
                self.act('restoreCancel')
        self.made_up(('skills/con?.md', b'a'), ('skills/COM1.md', b'b'))   # what Windows reads as something else is refused as before, and the person learns which file it is
        self.refused('bad.zip', '“skills/COM1.md”')
        self.made_up(('skills/\u202etxt\n.', b'a'))
        self.refused('bad.zip', '“skills/?txt?.”')

    def test_documents_without_their_list_are_where_it_says(self):
        """As stage() of the Mac app does it."""
        self.ready(); paper, note = 'cases/1/originals/D1-0123456789ab.pdf', 'knowledge/originals/' + 'a' * 24 + '.pdf'
        self.made_up((paper, b'p'), (note, b'n'), change=lambda about: about.update(without=['cases', 'knowledge']))
        said = self.act('backupRestore', path=self.picked('bad.zip'))[0]['restoreCheck']['without']
        for part in ('cases', 'knowledge'): self.assertIn(f'“{part}\\aside”', said)
        self.act('restoreConfirm'); self.end()
        self.assertEqual({n for n in files() if n.startswith(('cases', 'knowledge'))}, {'cases/aside/1/originals/D1-0123456789ab.pdf', 'knowledge/aside/' + 'a' * 24 + '.pdf'})

    def test_restored_originals_are_guarded_as_before(self):
        """Read only, and with the mark of the internet, for nobody knows any more where a document came from. An unpacked backup can be removed all the same."""
        self.ready(); paper, note, other = 'cases/1/originals/D1-0123456789ab.pdf', 'knowledge/originals/' + 'a' * 24 + '.pdf', 'artifacts/a.txt'
        db = sqlite3.connect('cases.db'); db.execute('create table cases(id integer primary key, name text unique not null, created real)'); db.commit(); db.close()
        self.made_up((paper, b'p'), (note, b'n'), (other, b'o'), ('cases/cases.db', pathlib.Path('cases.db').read_bytes()))
        with mock.patch.object(places, 'mark', side_effect=lambda file: self.assertTrue(os.access(file, os.W_OK))) as mark:
            for _ in range(2): self.assertIn('restoreCheck', self.act('backupRestore', path=self.picked('bad.zip'))[0])   # the second one removes what the first one has unpacked
        self.assertEqual([pathlib.Path(c.args[0]).name for c in mark.call_args_list], ['a' * 24 + '.pdf'] * 2)
        self.act('restoreConfirm'); self.end()
        self.assertEqual({n: os.stat(n).st_mode & 0o200 for n in (paper, 'knowledge/aside/' + 'a' * 24 + '.pdf', other)}, {paper: 0, 'knowledge/aside/' + 'a' * 24 + '.pdf': 0, other: 0o200})

    def test_too_little_space_to_try_the_chats(self):
        """The trial needs no more than was asked for, for it makes no spare copy, and a full disk is not called a bad backup."""
        self.ready(); self.made_up(); history = os.path.getsize('good.db')
        for free, words in ((2 * history + backup.SPACE - 1, 'not enough free space'), (2 * history + backup.SPACE, '')):
            with self.subTest(free=free), mock.patch.object(shutil, 'disk_usage', return_value=mock.Mock(free=free)):
                pages = self.act('backupRestore', path=self.picked('bad.zip'))
                self.assertIn(words, self.told(pages)); self.assertEqual('restoreCheck' in pages[0], not words)
        self.act('restoreCancel')
        for more, words in (('import spare, sqlite3\ndef full(db):\n    e = sqlite3.OperationalError("full"); e.sqlite_errorcode = sqlite3.SQLITE_FULL; raise e\nspare.clean = lambda: full(0)\n', 'free space'),
                            ('import spare\nspare.clean = lambda: 1 / 0\n', backup.CLOSED)):
            at = 'sys.path.insert(0, sys.argv[1])\n'; self.assertIn(at, backup.TRY)
            with self.subTest(words), mock.patch.object(backup, 'TRY', backup.TRY.replace(at, at + more)): self.refused('bad.zip', words)
        real, seen = shutil.rmtree, []
        def rmtree(path, *a, **more):
            if path == backup.TRIAL: seen.extend(os.listdir(path))
            real(path, *a, **more)
        with mock.patch.object(shutil, 'rmtree', rmtree): self.act('backupRestore', path=self.picked('bad.zip'))
        self.assertIn('history.db', seen); self.assertNotIn(spare.SPARE, seen)

    def test_hostile(self):
        """Archives that fit their own list, but would write somewhere else, fill the disk, or are no history."""
        self.start()
        self.end()
        shutil.copy('history.db', self.root / 'good.db')
        shutil.copy('history.db', 'good.db')
        self.start()
        self.made_up(('artifacts/a.txt', b'a'))
        self.assertEqual(self.act('backupRestore', path=self.picked('bad.zip'))[0]['restoreCheck']['files'], 2, 'the made-up backup itself is good')
        self.assertEqual((self.act('restoreCancel'), os.path.exists(backup.WAITING)), ([], False))
        for name in ('../a.txt', 'artifacts/../../a.txt', '/a.txt', 'C:/a.txt', 'C:a.txt', 'artifacts/C:a.txt', 'artifacts\\..\\..\\a.txt', '//server/share/a.txt', 'artifacts/a.txt:hidden', 'artifacts/NUL', 'artifacts/con.txt',
                     'artifacts/COM1.log', 'artifacts/a.', 'artifacts/a ', 'artifacts//a', 'artifacts/./a', 'artifacts/a\n', 'artifacts/' + 'a' * 200, 'a.txt', 'artifacts', 'models/a', 'Artifacts/a', 'history.spare.db', 'cases/cases.db-wal', 'knowledge/knowledge.db-SHM', 'knowledge/knowledge.db-journal',
                     'restore-pending/plan.json', 'remove-pending.json', 'host.log'):
            with self.subTest(name):
                self.made_up((name, b'a'))
                self.refused('bad.zip')
        shortcut = zipfile.ZipInfo('artifacts/link')
        shortcut.external_attr = 0o120777 << 16
        def size(n): return lambda about: about['files'][-1].update(size=n)
        for what, make in {
                'a link': lambda: self.made_up((shortcut, b'../../a.txt')),
                'two names that are one for Windows': lambda: self.made_up(('artifacts/a', b'1'), ('artifacts/A', b'2')),
                'a file that is also a folder': lambda: self.made_up(('artifacts/a', b'1'), ('artifacts/a/b', b'2')),
                'a file that is not in the list': lambda: self.made_up(('artifacts/a', b'1'), change=lambda about: about['files'].pop()),
                'a file that is only in the list': lambda: self.made_up(change=lambda about: about['files'].append(dict(name='artifacts/b', size=0, sha256='0' * 64))),
                'another hash': lambda: self.made_up(('artifacts/a', b'1'), change=lambda about: about['files'][-1].update(sha256='0' * 64)),
                'a wrong size': lambda: self.made_up(('artifacts/a', b'1'), change=size(2)), 'a size below nothing': lambda: self.made_up(('artifacts/a', b'1'), change=size(-1)),
                'a size that is no number': lambda: self.made_up(('artifacts/a', b'1'), change=size(True)),
                'no history': lambda: self.made_up(('artifacts/a', b'1'), change=lambda about: about['files'].pop(0)),
                'another program': lambda: self.made_up(change=lambda about: about.update(app='x')), 'a newer version': lambda: self.made_up(change=lambda about: about.update(format=4)),
                'a list that is a number': lambda: self.made_up(change=lambda about: about.update(files=5)), 'an entry that is a number': lambda: self.made_up(change=lambda about: about.update(files=[5])),
                'a name that is a number': lambda: self.made_up(change=lambda about: about['files'][0].update(name=5)),
                'a history that is none': lambda: self.made_up(history=b'This is not a database. ' * 400), 'a history without chats': lambda: self.made_up(history=self.other_database()),
        }.items():
            with self.subTest(what), warnings_off():
                make()
                self.refused('bad.zip', 'This file is damaged' if what.startswith('two names') else 'Nothing was changed')   # Windows itself would stop the second name, too, but only while unpacking
        self.made_up(('artifacts/a', b'1'), change=size(0xfffffff0))
        huge = bytearray((self.root / 'bad.zip').read_bytes())
        at = huge.index(b'PK\1\2', huge.index(b'PK\1\2') + 1)   # the entry of artifacts/a in the table at the end
        huge[at + 24:at + 28] = struct.pack('<I', 0xfffffff0)
        (self.root / 'bad.zip').write_bytes(huge)
        with self.subTest('a huge size, claimed twice'): self.refused('bad.zip')
        self.made_up(('artifacts/a', b'1'))
        with self.subTest('a full disk'), mock.patch.object(shutil, 'disk_usage', return_value=mock.Mock(free=1000)): self.refused('bad.zip', 'not enough free space')
        self.assertEqual(files(self.root / 'data').keys() - {'good.db'}, {'history.db', 'history.spare.db'})   # without messages there is no copy from before an upgrade
        self.assertFalse((self.root / 'a.txt').exists())

    def other_database(self):
        path = self.root / 'other.db'
        path.unlink(missing_ok=True)
        db = sqlite3.connect(path)
        db.execute('create table rooms(x)')
        db.execute('create table turns(room text, slot blob, files integer)')
        db.commit()
        db.close()
        return path.read_bytes()

    def test_a_file_that_is_open(self):
        """One file cannot be moved: everything goes back, and the person is told."""
        self.fill()
        self.start()
        path = self.backed_up()
        self.say('newer words')
        self.act('backupRestore', path=path)
        real = os.rename
        def rename(a, b):
            if a == os.path.join(backup.NEW, 'drafts'): raise PermissionError(13, 'open in another program')   # late: the present data is already aside, and the history is exchanged
            real(a, b)
        with contextlib.ExitStack() as stack:
            if WINDOWS: stack.enter_context(open(next(pathlib.Path('drafts').iterdir()), 'rb'))   # an open file in it keeps a folder in its place
            else: stack.enter_context(mock.patch.object(os, 'rename', rename))
            before = {n: d for n, d in files(but=('history',)).items() if not n.startswith(backup.WAITING)}
            self.assertEqual(self.act('restoreConfirm'), [dict(reopen=True)])
        self.assertIn('Your data is as it was before', self.told(self.act('load')))
        self.assertIn('newer words', str(content()['turns']))
        self.assertEqual(files(but=('history',)), before)
        self.assertFalse(os.path.exists('Backups'))

    def test_a_folder_that_is_held_for_a_moment(self):
        """A virus scanner opens what was just unpacked, and Windows does not move the folder in that moment. The backup is restored all the same."""
        self.fill(); self.start(); path = self.backed_up(); self.say('newer words'); self.act('backupRestore', path=path)
        real, left = os.rename, collections.Counter(knowledge=2, artifacts=1)
        def rename(a, b):
            if left[os.path.basename(a)] > 0: left[os.path.basename(a)] -= 1; raise PermissionError(13, 'open in another program')
            real(a, b)
        with mock.patch.object(os, 'rename', rename): self.assertEqual(self.act('restoreConfirm'), [dict(reopen=True)]); said = self.told(self.act('load'))
        self.assertIn('Restored the backup of', said); self.assertEqual(sum(left.values()), 0); self.assertNotIn('newer words', str(content()['turns']))

    def test_a_backup_that_cannot_be_saved(self):
        self.fill()
        self.start()
        (self.root / 'a b.zip').write_text('older')
        with mock.patch.object(backup.zipfile.ZipFile, 'writestr', side_effect=OSError(28, 'full')): said = self.told(self.act('backupMake', path=self.picked()))
        self.assertIn('could not be saved', said)
        with mock.patch.object(backup.zipfile.ZipFile, 'writestr', side_effect=OSError(28, 'full')): self.assertEqual([p['stay'] for p in self.act('backupMake', path=self.picked()) if 'notice' in p], ['data'], 'it stays until it is read')
        self.assertEqual(((self.root / 'a b.zip').read_text(), sorted(p.name for p in self.root.iterdir())), ('older', ['a b.zip', 'data', 'host.log']))
        self.assertIsNone(backup.resume())


@contextlib.contextmanager
def warnings_off():
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')   # zipfile speaks about names that are there twice
        yield


class Ended(Data):
    """The service is ended by force before each step of the change, one after the other. The next start brings it to its end."""
    def talk(self, *bodies, stop=None, folder=None):
        program = ['-c', STOPPED, STORE, str(10 ** 6 if stop is None else stop)]
        return self.program(program, *bodies, folder=folder)

    def program(self, program, *bodies, folder=None):
        """Sends one request after the other, each when the one before is done, as a person does. Work on a backup is done with the step that says so."""
        got, end = [], threading.Timer(60, lambda: p.kill())
        with subprocess.Popen([sys.executable, '-B', '-X', 'utf8', *program], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=folder) as p:
            end.start()
            try:
                p.stdout.readline()
                for n, body in enumerate(bodies, 1):
                    try: p.stdin.write(ask(n, **body) + b'\n'); p.stdin.flush()
                    except OSError: break   # it has ended itself
                    pages, busy = [], True
                    while busy and (line := p.stdout.readline()):
                        now = contract.answer(line.rstrip()).get('pages', [])
                        pages += now
                        busy = not any('working' in page and not page['working'] for page in now) and any(page.get('backupBusy') or 'working' in page for page in pages)
                    got.append(pages)
                with contextlib.suppress(OSError): p.stdin.close()
                p.stdout.read()
                self.assertEqual(p.stderr.read(), b'')
            finally: end.cancel()
        return p.returncode, got

    def every_stop(self, *bodies):
        """After each stop and the next start: (what the service says, what is in the folder). Two are ended side by side, each in folders of its own. The next start is the
        service itself in this program: it goes on with the work as it opens."""
        def ended(stop):
            home = self.root / f'stop {stop}'
            shutil.copytree(self.root / 'data', home / 'data')
            (home / 'host.log').write_text('')
            code, _ = self.talk(*bodies, stop=stop, folder=home / 'data')
            return home, code
        with concurrent.futures.ThreadPoolExecutor(2) as two:
            began = [two.submit(ended, n) for n in (0, 1)]
            for stop in itertools.count():
                home, code = began[stop].result()
                if code == 0: break   # it came to its end before this step
                self.assertEqual(code, 9)
                began.append(two.submit(ended, stop + 2))
                os.chdir(home / 'data')
                said = self.told(self.start())
                self.end()
                yield said, files(but=('history',))
                os.chdir(self.root / 'data')
                shutil.rmtree(home, ignore_errors=True)
        self.assertGreater(stop, 3, 'there were not enough steps to stop at')


class Plan(Data):
    def test_a_plan_that_cannot_be_read(self):
        """Nothing was moved yet, so the app opens with the data that is there, and says it."""
        self.fill(); self.start(); path = self.backed_up(); self.say('newer words'); rows = content()['turns']
        for raw in (b'', b'{', b'[]', b'{}', b'"x"', b'\xff\xfe', b'[' * 100_000, b'{"kept":"../x","move":["history.db"],"place":["history.db"]}'):
            with self.subTest(raw[:20]):
                self.assertIn('restoreCheck', self.act('backupRestore', path=path)[0]); backup.restore(self.service.unpacked); self.end()
                pathlib.Path(backup.PLAN).write_bytes(raw); there = {n: d for n, d in files(but=('history', 'active')).items() if not n.startswith('restore-pending')}
                said = self.told(self.start()); self.assertIn('was not restored', said); self.assertIn('as it was before', said)
                self.assertEqual((content()['turns'], files(but=('history', 'active')), os.path.exists(backup.WAITING), os.path.exists('../x')), (rows, there, False, False))

    def test_a_plan_that_is_damaged_at_any_moment(self):
        """Ended right before each move, and then the note is damaged. The app says that the data is as it was only when it is; otherwise it stays closed, and everything is still there."""
        opened = closed = 0
        for stop, path, mine in self.moments():
            there = files(but=('active',))
            with self.subTest(stop=stop):
                try: said = self.told(self.start())
                except ValueError:
                    closed += 1; self.assertGreater(stop, 1); self.assertEqual({n: d for n, d in files(but=('active',)).items() if n != 'restore-pending/plan.json'}, {n: d for n, d in there.items() if n != 'restore-pending/plan.json'})
                    self.assertTrue(os.path.exists(backup.PLAN))
                else:
                    opened += 1; self.assertIn('as it was before', said); self.assertIn('newer words', str(content()['turns'])); self.assertEqual(files(but=('history', 'active')), mine); self.end()
        self.assertEqual((opened, closed), (1, stop - 1)); self.assertGreater(closed, 5)

    def moments(self):
        """A restore that is ended right before each of its moves, and whose note is then damaged: the number of the move, the backup, and the files as they were."""
        self.fill(); self.start(); path = self.backed_up(); self.say('newer words'); pathlib.Path('artifacts/big.bin').write_bytes(b'newer'); self.end(); keep = self.root / 'keep'; shutil.copytree('.', keep)
        class Ended(BaseException): pass
        real = os.rename
        for stop in range(1, 40):
            os.chdir(self.root); shutil.rmtree('data'); shutil.copytree(keep, 'data'); os.chdir('data')
            self.start(); mine = files(but=('history', 'active')); self.act('backupRestore', path=path); backup.restore(self.service.unpacked); self.end(); count = itertools.count(1)
            def rename(*a):
                if next(count) == stop: raise Ended
                real(*a)
            with mock.patch.object(backup.os, 'rename', rename):
                try: backup.resume(); return   # there are no more moves
                except Ended: pass
            pathlib.Path(backup.PLAN).write_bytes(b'{')
            yield stop, path, mine

    def test_the_message_after_a_restore_that_was_cut_off(self):
        """Whenever the app stays closed, the window says where everything is and what to do. The test does what it says: then the data is as it was, and the backup can be restored again."""
        host = (pathlib.Path(backup.__file__).parents[1] / 'host' / 'MainWindow.cs').read_text('utf-8')
        said = ''.join(json.loads(t) for t in re.findall(r'"(?:[^"\\]|\\.)*"', host.split('const string CutOff =')[1].split(';\n')[0]))
        self.assertIn('CutOff.Replace("{data}", paths.Data)', host); self.assertIn('Nothing was deleted.', said); self.assertEqual(re.findall(r'\{.*?\}[^\n]*', said), ['{data}', '{data}\\Backups'])
        for name in ('restore-pending', 'before-restore', 'replace', 'restore the backup again'): self.assertIn(name, said)
        closed = 0
        for stop, path, mine in self.moments():
            if stop == 1: continue   # the app opens, see above
            with self.subTest(stop=stop):
                p = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(pathlib.Path(backup.__file__).with_name('denbox_service.py')), STORE], input=b'', capture_output=True, timeout=60)
                self.assertEqual((p.returncode, [contract.answer(l) for l in p.stdout.splitlines()]), (1, [dict(v=2, type='fault', id=None, code='restore')]), p.stderr[-300:]); closed += 1
                away = self.root / f'away-{stop}'; os.rename('restore-pending', away)
                kept = max(n for n in os.listdir('Backups') if n.startswith('before-restore')); shutil.copytree(os.path.join('Backups', kept), '.', dirs_exist_ok=True); shutil.rmtree(os.path.join('Backups', kept))
                self.start(); self.assertIn('newer words', str(content()['turns'])); now = files(but=('history', 'active')); self.assertEqual({n: now.get(n) for n in mine}, mine)
                self.assertIn('restoreCheck', self.act('backupRestore', path=path)[0]); backup.restore(self.service.unpacked); self.end()
                self.assertIn('Restored the backup', self.told(self.start())); self.assertNotIn('newer words', str(content()['turns'])); self.end()
        self.assertEqual(closed, stop - 1); self.assertGreater(closed, 5)

    def test_a_plan_that_cannot_be_read_and_was_begun(self):
        """Some of the data is in Backups already. Opening now would show an empty app, so it stays closed, as before."""
        self.fill(); self.start(); path = self.backed_up(); self.act('backupRestore', path=path); backup.restore(self.service.unpacked); self.end()
        kept = json.loads(pathlib.Path(backup.PLAN).read_text('utf-8'))['kept']; os.makedirs(kept); os.rename('artifacts', os.path.join(kept, 'artifacts'))
        pathlib.Path(backup.PLAN).write_bytes(b'{')
        with self.assertRaises(ValueError): self.start()
        self.assertTrue(os.path.exists(os.path.join(kept, 'artifacts/big.bin')) and os.path.exists(backup.PLAN))


class Stopped(Ended):
    def test_restore(self):
        self.fill()
        self.start()
        path = self.backed_up()
        self.say('newer words')
        self.end()
        done = 0
        for said, there in self.every_stop(dict(action='backupRestore', path=path), dict(action='restoreConfirm')):
            newer = 'newer words' in str(content()['turns'])
            self.assertEqual(os.path.exists('Backups'), not newer)   # all of one or all of the other
            if newer: self.assertEqual(said, '')
            for name in ('artifacts/big.bin', 'knowledge/a/Notizen zu Tee 茶.txt', 'cases/cases.db', 'skills/mein-ton/SKILL.md'): self.assertIn(name, there)
            if not newer:
                done += 1
                kept, = pathlib.Path('Backups').iterdir()
                self.assertIn('newer words', str(content(kept / 'history.db')['turns']))
                self.assertIn(f'{kept.as_posix()}/artifacts/big.bin', there)
            self.assertFalse(os.path.exists(backup.WAITING))
        self.assertGreater(done, 5)

    def test_a_backup(self):
        """Ended by force while it writes: the next start names the half file and removes the copy of the chats from the data folder."""
        self.fill()
        program = STOPPED.replace('sys.exit(', "backup.zipfile.ZipFile.writestr = lambda *a: os._exit(9)\nsys.exit(")
        code, _ = self.program(['-c', program, STORE, '1000000'], dict(action='backupMake', path=self.picked()))
        half, = [q.name for q in self.root.iterdir() if q.name.startswith('.denbox')]
        self.assertEqual((code, os.path.exists(backup.COPY), os.path.exists(self.picked())), (9, True, False))
        self.assertIn(half, self.told(self.talk(dict(action='load'))[1][0]))
        self.assertFalse(os.path.exists(backup.COPY) or os.path.exists(backup.HALF))
        self.assertEqual(self.told(self.talk(dict(action='load'))[1][0]), '')

    def test_chats_that_do_not_open_again(self):
        """The host then says so and closes the app, instead of going on without the chats."""
        self.fill()
        program = STOPPED.replace('sys.exit(', "real = backup.remove\ndef remove(groups):\n    real(groups)\n    denbox_service.system.store = lambda path: open('gone')\nbackup.remove = remove\nsys.exit(")
        p = subprocess.run([sys.executable, '-B', '-X', 'utf8', '-c', program, STORE, '1000000'], input=ask(1, action='removeConfirm', groups=['chats']) + b'\n' + ask(2, action='load') + b'\n', capture_output=True, timeout=60)
        self.assertEqual((p.returncode, [contract.answer(l) for l in p.stdout.splitlines()][1:], p.stderr.split()), (1, [dict(v=2, type='fault', id=None, code='store')], [b'store:', b'FileNotFoundError']))


if __name__ == '__main__': unittest.main()
