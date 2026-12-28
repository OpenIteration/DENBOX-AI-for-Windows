"""The chats survive a stop in the middle of writing, a damaged file and an upgrade, and what was deleted for good does not come back."""
import base64, contextlib, json, os, pathlib, sqlite3, subprocess, sys, tempfile, time, unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'service'))
import cloud, contract, servers, spare, windows

MADE = json.loads((ROOT / 'upstream/tests/made_by_0.16.0.json').read_text('utf-8'))
RUN = [sys.executable, '-I', '-B', '-X', 'utf8', str(ROOT / 'service/denbox_service.py'), str(ROOT / 'upstream/store.py')]
FILE, SPARE = pathlib.Path(spare.FILE), pathlib.Path(spare.SPARE)


def ask(n, body): return contract.line(type='request', id=n, body=body) + b'\n'


def rows(sql, name=FILE):
    db = sqlite3.connect(name)
    try: return db.execute(sql).fetchall()
    finally: db.close()


def counts(name=FILE): return rows('select (select count(*) from rooms), (select count(*) from turns)', name)[0]


class Made(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='denbox tést ')
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder.name)

    def old(self):
        """The data of DENBOX AI 0.16.0, which this version has to bring up to date."""
        db = sqlite3.connect(FILE)
        db.executescript(MADE['databases']['history.db'])
        db.close()

    def talk(self, *bodies):
        p = subprocess.run(RUN, input=b''.join(ask(n, b) for n, b in enumerate(bodies, 1)), capture_output=True, timeout=60)
        self.assertEqual((p.returncode, p.stderr), (0, b''))
        return [contract.answer(l)['pages'] for l in p.stdout.splitlines()[1:]]

    def notice(self): return ' '.join(p.get('notice', p.get('setAside', '')) for p in self.talk(dict(action='load'))[0])


class Spare(Made):
    def test_upgrade_and_back(self):
        """The upgraded data is damaged later: everything of the last clean end comes back, and the damaged file is kept."""
        self.old()
        kept = counts()[0] - rows('select count(*) from rooms where temp=1')[0][0]
        self.assertEqual(self.notice(), '')
        self.assertEqual((counts()[0], counts()), (kept, counts(SPARE)))
        good, size = counts(), FILE.stat().st_size
        for name, harm in (('the start', lambda f: f.write(b'x' * 200)), ('the middle', lambda f: (f.seek(4096), f.write(b'\xff' * (size - 8192)))), ('cut off', lambda f: f.truncate(size // 2))):
            with self.subTest(name):
                with FILE.open('r+b') as f: harm(f)
                os.utime(FILE, (time.time() + 5,) * 2)   # written after the copy, as in real use
                harmed = FILE.read_bytes()
                said = self.notice()
                self.assertIn('taken from the copy of', said)
                self.assertEqual(pathlib.Path(said.split()[-1].rstrip('.')).read_bytes(), harmed)
                self.assertEqual((counts(), self.notice()), (good, ''))

    def test_damage_that_does_not_stop_the_start(self):
        """One broken page in the middle of a long answer: the store opens such a file, and the person would find the hole later."""
        self.old()
        db = sqlite3.connect(FILE)
        db.executemany("insert into turns(question,response,room,slot) values('q',?,1,1)", [(f'{n} ' * 9000,) for n in range(60)])
        db.commit()
        db.close()
        self.talk(dict(action='load'))
        good = counts()
        with FILE.open('r+b') as f:
            f.seek(FILE.stat().st_size * 3 // 4 // 4096 * 4096)
            f.write(b'\xff' * 4096)
        os.utime(FILE, (time.time() + 5,) * 2)
        self.assertIn('taken from the copy of', self.notice())
        self.assertEqual((counts(), rows('pragma integrity_check')), (good, [('ok',)]))

    def test_damage_while_the_app_was_closed(self):
        """The disk lost a page, and the file still has its old time. No chat could be listed, so the copy takes its place at this start and not at the next one."""
        self.old(); db = sqlite3.connect(FILE)
        db.executemany("insert into rooms(id,title) values(?,?)", [(100 + n, f'Chat {n}') for n in range(20)])
        db.executemany("insert into turns(question,response,room,slot,files) values('q',?,?,1,'[]')", [(f'{n} ' * 9000, 100 + n) for n in range(20)]); db.commit(); db.close()
        self.talk(dict(action='load')); good, at = counts(), FILE.stat().st_mtime; raw = bytearray(FILE.read_bytes())
        page = raw.index(b'13 13 13 ', raw.index(b'13 13 13 ') + 6000) // 4096 * 4096; raw[page:page + 4096] = bytes(4096); FILE.write_bytes(raw); os.utime(FILE, (at - 5,) * 2)
        with self.assertRaises(sqlite3.DatabaseError): rows("select length(files) from turns where room=113")
        said = self.notice(); self.assertIn('taken from the copy of', said); self.assertEqual((counts(), rows('pragma integrity_check')), (good, [('ok',)])); self.assertEqual(self.notice(), '')

    def test_damage_that_shows_only_later(self):
        """The file has its old time, and all chats are listed. What the person writes now would be lost at the next start, so the copy comes back before that."""
        self.old(); db = sqlite3.connect(FILE)
        db.executemany("insert into turns(question,response,room,slot) values('q',?,1,1)", [(f'{n} ' * 9000,) for n in range(60)]); db.commit(); db.close()
        self.talk(dict(action='load')); good, size, at = counts(), FILE.stat().st_size, FILE.stat().st_mtime
        with FILE.open('r+b') as f: f.seek(size * 3 // 4 // 4096 * 4096); f.write(b'\xff' * 4096)
        os.utime(FILE, (at - 5,) * 2)
        self.assertIn('taken from the copy of', self.notice()); self.assertEqual((counts(), rows('pragma integrity_check')), (good, [('ok',)]))
        self.talk(dict(action='promptSave', title='new', text='new')); self.assertEqual(self.notice(), ''); self.assertIn(('new',), rows('select title from prompts'))

    def test_a_part_of_the_disk_that_cannot_be_read(self):
        """SQLite calls this an error of the disk and not a damaged file. A stand-in, for no disk here has such a part."""
        self.old(); self.talk(dict(action='load')); real = spare.ok
        def broken(code, name):
            e = sqlite3.OperationalError('disk I/O error'); e.sqlite_errorcode = code
            def ok(db):
                if db.execute('pragma database_list').fetchone()[2].endswith(name): raise e
                return real(db)
            return mock.patch.object(spare, 'ok', ok)
        with broken(sqlite3.SQLITE_IOERR_READ, spare.FILE): self.assertTrue(spare.needed())
        with broken(sqlite3.SQLITE_IOERR_READ, spare.SPARE): self.assertFalse(spare.needed())
        for other in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_FULL, sqlite3.SQLITE_CANTOPEN, sqlite3.SQLITE_IOERR_WRITE):
            with self.subTest(other), broken(other, spare.FILE), self.assertRaises(sqlite3.OperationalError): spare.needed()

    def test_what_belongs_to_nobody_gets_no_chat(self):
        """door.apart() gives a message without a chat a number below zero. What is read of a damaged history makes no chat of it."""
        self.old()
        with contextlib.closing(sqlite3.connect(FILE)) as db, db: db.executemany("insert into turns(question,response,room,slot) values('q','a',?,1)", [(-7,), (77,)])
        spare.gathered()
        with contextlib.closing(sqlite3.connect(spare.RESCUED)) as db: self.assertEqual(db.execute('select id from rooms where title=?', (spare.NAMELESS,)).fetchall(), [(77,)])

    def big(self):
        """0.16.0 data with so much text that writing the copy takes a while."""
        self.old()
        db = sqlite3.connect(FILE)
        db.executemany("insert into turns(question,response,room,slot) values('q',?,1,1)", [('made up ' * 50_000,) for _ in range(150)])
        db.commit()
        db.close()

    def killed_while_copying(self, *bodies):
        """Runs the service and ends it by force, as the host does after five seconds, in the moment the unfinished copy is there."""
        with subprocess.Popen(RUN, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) as p:
            p.stdin.write(b''.join(ask(n, b) for n, b in enumerate(bodies, 1)))
            p.stdin.close()
            part, end = pathlib.Path(spare.PART), time.time() + 60
            while time.time() < end and not (part.exists() and part.stat().st_size): pass
            p.kill()
            p.stdin = None
        self.assertTrue(part.exists(), 'the service was too fast to be stopped in the middle, so this shows nothing')

    def test_stopped_while_copying_at_the_first_start(self):
        """The old history still holds a temporary chat. It must not stay behind outside of it."""
        self.big()
        temp = MADE['ids']['temp']
        words = rows(f'select question from turns where room={temp}')[0][0].encode()
        self.assertIn(words, FILE.read_bytes())
        self.killed_while_copying(dict(action='load'))
        self.assertFalse(SPARE.exists())
        self.assertEqual(self.notice(), '')
        self.assertEqual([p.name for p in pathlib.Path('.').glob('*.new*')], [])
        self.assertEqual((rows('select count(*) from rooms where temp=1', SPARE), counts(SPARE)), ([(0,)], counts()))
        for f in pathlib.Path('.').glob('history.*'):
            with self.subTest(f.name): self.assertNotIn(words, f.read_bytes())

    def test_stopped_while_copying_at_the_end(self):
        """The copy before stays as it was, and it still brings the chats back."""
        self.big()
        self.talk(dict(action='load'))
        before, good = SPARE.read_bytes(), counts()
        self.killed_while_copying(dict(action='promptSave', title='new', text='new'))
        self.assertEqual(SPARE.read_bytes(), before)
        self.assertEqual((counts(), rows('pragma integrity_check')), (good, [('ok',)]))
        FILE.write_bytes(b'broken' * 1000)
        os.utime(FILE, (time.time() + 5,) * 2)
        self.assertIn('taken from the copy of', self.notice())
        self.assertEqual((counts(), [p.name for p in pathlib.Path('.').glob('*.new*')]), (good, []))

    def test_no_temporary_chat_in_the_copy(self):
        self.old()
        with subprocess.Popen(RUN, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as p:
            p.stdout.readline()
            p.kill()
        self.assertGreater(MADE['ids']['temp'], 0)
        self.assertEqual(rows('select count(*) from rooms where temp=1', SPARE), [(0,)])

    def test_a_missing_history_comes_back(self):
        self.old()
        self.talk(dict(action='load'))
        good = counts()
        FILE.unlink()
        self.assertIn('taken from the copy of', self.notice())
        self.assertEqual(counts(), good)

    def test_an_emptied_history_comes_back(self):
        """SQLite takes a file of 0 bytes for a new database without a fault, and the next normal end would write it over the copy."""
        self.old(); self.talk(dict(action='load')); good = counts()
        for age in (5, -5):
            with self.subTest(age):
                FILE.write_bytes(b''); os.utime(FILE, (time.time() + age,) * 2)
                self.assertIn('taken from the copy of', self.notice()); self.assertEqual((counts(), counts(SPARE), self.notice()), (good, good, ''))

    def test_stopped_while_the_chats_come_back(self):
        """Killed at each step on the way back from the copy. The next start goes on, and the copy stays whole."""
        self.old(); self.talk(dict(action='load')); good = counts()
        for step in ('aside', 'restore', 'agreed_anew'):
            with self.subTest(step):
                FILE.write_bytes(b'broken' * 1000); os.utime(FILE, (time.time() - 60,) * 2)   # damaged after a normal end
                stop = f"import os, sys; sys.path.insert(0, {str(ROOT / 'service')!r}); import spare, windows\nreal = spare.{step}\nspare.{step} = lambda *a: (real(*a) if {step == 'aside'} else None, os._exit(7))\nwindows.store({str(ROOT / 'upstream/store.py')!r})"
                self.assertEqual(subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', '-c', stop], timeout=60).returncode, 7)
                self.assertEqual(counts(SPARE), good)
                self.assertIn('taken from the copy of', self.notice()); self.assertEqual((counts(), counts(SPARE)), (good, good))

    def test_a_damaged_copy_does_no_harm(self):
        self.old()
        self.talk(dict(action='load'))
        good = counts()
        SPARE.write_bytes(b'This is not a database. ' * 500)
        self.assertEqual((self.notice(), counts(), counts(SPARE)), ('', good, good))

    def test_stopped_at_any_moment(self):
        """The service is killed while it makes chats. Every chat it has confirmed is there afterwards, and at most the one it was making."""
        self.old()
        self.talk(dict(action='load'))
        room = rows('select id from rooms where trashed=0 limit 1')[0][0]
        for stop in range(1, 13):
            before = counts()[0]
            with subprocess.Popen(RUN, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as p:
                p.stdout.readline()
                p.stdin.write(b''.join(ask(n, dict(action='duplicate', id=room)) for n in range(1, 41)))
                p.stdin.flush()
                for _ in range(stop): self.assertEqual(contract.answer(p.stdout.readline())['type'], 'reply')
                time.sleep(stop % 4 / 700)   # another moment of the next write each time
                p.kill()
                done = stop + len(p.stdout.read().splitlines())
            self.assertEqual(rows('pragma integrity_check'), [('ok',)])
            self.assertIn(counts()[0] - before, (done, done + 1))
        good = counts()
        self.assertEqual((self.notice(), counts()), ('', good))

    def test_typed_text_survives_a_crash(self):
        with subprocess.Popen(RUN, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as p:
            p.stdout.readline()
            p.stdin.write(ask(1, dict(action='typing', id=1, text='not sent yet')))
            p.stdin.flush()
            end = time.time() + 20
            while time.time() < end and rows('select draft from rooms') != [('not sent yet',)]: time.sleep(.1)
            p.kill()
        self.assertEqual(rows('select draft from rooms'), [('not sent yet',)])

    def test_stopped_while_upgrading(self):
        """Killed in the first moments of the first start with old data, again and again. In the end nothing is missing."""
        self.old()
        kept = counts()[0] - rows('select count(*) from rooms where temp=1')[0][0]
        for n in range(12):
            with subprocess.Popen(RUN, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as p:
                time.sleep(.02 + n * .01)
                p.kill()
            self.assertEqual(rows('pragma integrity_check'), [('ok',)])
        self.assertEqual((self.notice(), counts()[0]), ('', kept))

    def test_deleted_for_good(self):
        """Not in the copy while the app still runs, not in the copy made at the end, and not back after damage."""
        self.talk(dict(action='promptSave', title='t', text='forget these words'), dict(action='load'))
        self.assertIn(b'forget these words', SPARE.read_bytes())
        prompt = rows('select id from prompts')[0][0]
        with subprocess.Popen(RUN, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as p:
            p.stdout.readline()
            p.stdin.write(ask(1, dict(action='promptDelete', id=prompt)))
            p.stdin.flush()
            p.stdout.readline()
            self.assertFalse(SPARE.exists())
            p.communicate()
        for name in (FILE, SPARE): self.assertNotIn(b'forget these words', name.read_bytes())

    def test_a_deleted_project_is_gone_from_the_copy(self):
        """A project and a scene are deleted by an operation of their action, not by an action of their own."""
        for action in ('linked', 'scene'):
            with self.subTest(action):
                self.talk(dict(action='load'))
                self.assertTrue(SPARE.exists())
                with subprocess.Popen(RUN, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as p:
                    p.stdout.readline()
                    for n, (op, there) in enumerate((('list', True), ('delete', False)), 1):
                        p.stdin.write(ask(n, dict(action=action, op=op, id=1)))
                        p.stdin.flush()
                        p.stdout.readline()
                        self.assertEqual(SPARE.exists(), there, op)
                    p.communicate()

    def test_the_copy_leaves_room_to_open(self):
        """On a nearly full disk no copy is begun, and one that fails half way leaves nothing behind. The copy before stays."""
        self.talk(dict(action='promptSave', title='t', text='words'))
        before, size = SPARE.read_bytes(), FILE.stat().st_size
        with contextlib.closing(sqlite3.connect(FILE)) as db:
            for free, made in ((size, False), (size + spare.ROOM - 1, False), (size + spare.ROOM, True)):
                with self.subTest(free=free), mock.patch.object(spare.shutil, 'disk_usage', return_value=mock.Mock(free=free)), mock.patch.object(spare, 'copy', side_effect=spare.copy) as copy:
                    spare.save(db)
                    self.assertEqual(copy.called, made)
            before = SPARE.read_bytes()
            def full(db, name):
                for n in (name, name + '-journal'): pathlib.Path(n).write_bytes(b'half')
                raise sqlite3.OperationalError('database or disk is full')
            with mock.patch.object(spare, 'copy', full), contextlib.redirect_stderr(None): spare.save(db)
        self.assertEqual(SPARE.read_bytes(), before)
        self.assertEqual([p.name for p in pathlib.Path().iterdir() if p.name.startswith(spare.PART)], [])

    def test_every_kind_of_deleting_is_known(self):
        self.assertLessEqual(spare.FOR_GOOD, set(contract.RULES['service']))
        for name in contract.RULES['service']:
            if any(w in name for w in ('elete', 'purge', 'empty', 'Clear', 'Reset')): self.assertIn(name, spare.FOR_GOOD)


if __name__ == '__main__': unittest.main()
