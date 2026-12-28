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


class Spare(unittest.TestCase):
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

    def torn(self, *copy):
        """A history with many chats, and `copy` as the spare copy. Returns what was in it: {message: (chat, answer)}."""
        self.old(); db = sqlite3.connect(FILE)
        db.executemany("insert into rooms(id,title) values(?,?)", [(100 + n, f'Chat {n} ' + 'x' * 300) for n in range(40)])
        db.executemany("insert into turns(question,response,room,slot,files) values('q',?,?,1,'[]')", [(f'{n} ' * 900, 100 + n % 40) for n in range(120)]); db.commit(); db.close()
        self.talk(dict(action='load')); SPARE.unlink(); [SPARE.write_bytes(c) for c in copy]
        return {i: (r, a) for i, r, a in rows('select id,room,response from turns')}

    def clear(self):
        for p in pathlib.Path('.').glob('history*'): p.unlink()

    def test_without_a_copy_what_can_be_read_comes_back(self):
        """At many pages in turn. Nothing is invented, only what stood on the lost page is missing, and the damaged file is kept as it was."""
        had = self.torn(); whole = FILE.read_bytes(); lost = []; nameless = []; count = len(whole) // 4096
        for page in sorted({whole.index(b'Chat 20 ') // 4096, *range(1, count, max(1, count // 12))}):   # one of them with the records of chats
            self.clear(); raw = bytearray(whole); raw[page * 4096:page * 4096 + 4096] = b'\xff' * 4096; FILE.write_bytes(raw)
            if spare.sound(spare.FILE): continue   # a page that is not in use
            with self.subTest(page=page):
                said = self.notice(); now = {i: (r, a) for i, r, a in rows('select id,room,response from turns')}
                self.assertIn('there was no good spare copy', said); self.assertEqual(rows('pragma integrity_check'), [('ok',)])
                self.assertEqual({i: v for i, v in now.items() if had.get(i) != v}, {}); self.assertGreater(len(now), len(had) * 3 // 4)
                self.assertEqual(rows('select count(*) from turns where room not in (select id from rooms)'), [(0,)])
                kept, = pathlib.Path('.').glob('history.damaged-*.db'); self.assertIn(kept.name, said); self.assertEqual(kept.read_bytes(), raw); self.assertEqual(self.notice(), '')
                lost.append(len(had) - len(now)); nameless += rows(f"select local from rooms where title='{spare.NAMELESS}'")
        self.assertGreater(len(lost), 6); self.assertGreater(max(lost), 0); self.assertEqual(set(nameless), {('mended lost',)})

    def test_a_copy_that_is_damaged_too(self):
        had = self.torn(b'This is not a database. ' * 500)
        with FILE.open('r+b') as f: f.seek(FILE.stat().st_size // 2 // 4096 * 4096); f.write(bytes(4096))
        self.assertIn('there was no good spare copy', self.notice()); self.assertGreater(counts()[1], len(had) * 3 // 4); self.assertEqual(counts(SPARE), counts())

    def test_nothing_can_be_read(self):
        """The first page is lost, or it is no database at all. The app opens with an empty history, and the file is named."""
        for harm in (bytes(4096), b'broken' * 1000):
            with self.subTest(harm[:4]):
                self.torn(); raw = harm + FILE.read_bytes()[len(harm):]; FILE.write_bytes(raw)
                said = self.notice().strip(); self.assertIn('history.damaged-', said); self.assertEqual((pathlib.Path(said).read_bytes(), counts()), (raw, (1, 0))); self.assertEqual(self.notice(), ''); self.clear()

    def test_all_messages_are_lost(self):
        """The names of the chats and everything else stay."""
        self.torn(); page, = rows("select rootpage from sqlite_master where name='turns'")[0]; before = rows('select id,title from rooms'), rows('select title,text from prompts')
        with FILE.open('r+b') as f: f.seek((page - 1) * 4096); f.write(bytes(4096))
        self.assertIn(f'{len(before[0])} chat(s) with 0 message(s)', self.notice()); self.assertEqual((rows('select id,title from rooms'), rows('select title,text from prompts')), before); self.assertGreater(len(before[1]), 0)

    def test_the_disk_does_not_give_back_the_first_page(self):
        """Then SQLite cannot even begin with the file. A stand-in, for no disk here has such a part."""
        self.torn(); raw, real = FILE.read_bytes(), sqlite3.connect; bad = os.stat(FILE).st_ino
        def connect(name, *a, **more):
            if os.path.exists(name) and os.stat(name).st_ino == bad: e = sqlite3.OperationalError('disk I/O error'); e.sqlite_errorcode = sqlite3.SQLITE_IOERR_READ; raise e
            return real(name, *a, **more)
        with mock.patch.object(spare.sqlite3, 'connect', connect): made, name, since = windows.store(ROOT / 'upstream/store.py')
        made.db.close(); self.assertIsNone(since); self.assertEqual((pathlib.Path(name).read_bytes(), counts()), (raw, (1, 0)))

    def test_a_consent_does_not_come_back_from_a_damaged_history(self):
        """A damaged file can give back an older page, so the person is asked about cloud answers again."""
        self.torn(); db = sqlite3.connect(FILE); db.execute("insert or replace into settings values('cloud.consent','1')"); db.commit(); db.close()
        raw = bytearray(FILE.read_bytes()); at = len(raw) // 2 // 4096 * 4096; raw[at:at + 4096] = bytes(4096); FILE.write_bytes(raw)
        self.assertIn('there was no good spare copy', self.notice())
        self.assertEqual(rows("select v from settings where k='cloud.consent'"), [('0',)])

    def test_a_project_and_a_scene_of_a_damaged_history_can_be_opened(self):
        """Whose chat or name was lost would be erased at the next start, as the rest of a chat that was deleted."""
        self.torn(); db = sqlite3.connect(FILE)
        db.executescript("""insert into linked_revisions(id,project,at,kind,state) values(1,7,1,'made','{}'),(2,7,2,'edit','{}'); update linked_revisions set parent=1 where id=2;
                            insert into linked(id,room,schema,title,branch,updated) values(8,999,1,'Boat',3,1); insert into linked_branches(id,project,name,head) values(3,8,'Main',55); insert into linked_revisions(id,project,at,kind,state) values(5,8,1,'made','{}');
                            insert into scenes(id,room,schema,title,head,updated) values(4,100,1,'Pier',77,1); insert into scene_revisions(id,scene,at,kind,state) values(6,4,1,'made','{}')"""); db.commit(); db.close()
        self.damage_in_the_middle(); self.notice()
        self.assertEqual(rows('select l.id,b.head from linked l join linked_branches b on b.id=l.branch order by l.id'), [(7, 2), (8, 5)]); self.assertEqual(rows('select id,head from scenes'), [(4, 6)])
        self.assertEqual(rows("select count(*) from linked where room in (select id from rooms where local like 'mended lost%')"), [(2,)])
        self.talk(dict(action='load')); self.assertEqual(rows('select count(*) from linked'), [(2,)])

    def damage_in_the_middle(self):
        raw = bytearray(FILE.read_bytes()); at = len(raw) // 2 // 4096 * 4096; raw[at:at + 4096] = bytes(4096); FILE.write_bytes(raw)

    def why_kept(self, room):
        """What keeps this chat from another program and from a cloud model."""
        db = sqlite3.connect(FILE)
        try: return servers.stays(db, room), cloud.refused(db, room)
        finally: db.close()

    def test_a_chat_of_a_damaged_history_is_held_until_the_person_allows_it(self):
        """A damaged file can give back an older page, and what kept a chat on this PC can be what was lost."""
        self.torn(); db = sqlite3.connect(FILE)
        db.execute("update turns set known=1"); db.execute("update rooms set local='knowledge' where id=101"); db.commit(); db.close()
        self.damage_in_the_middle()
        said = self.notice()
        for word in ('there was no good spare copy', 'stand in the wrong message', 'deleted can be back', 'until you allow it'): self.assertIn(word, said)
        self.assertEqual(rows("select count(*) from rooms where local not like 'mended%'"), [(0,)])
        self.assertEqual(rows('select local from rooms where id in (100,101) order by id'), [('mended',), ('mended knowledge',)])
        for why in self.why_kept(100): self.assertIn('comes from a damaged history', why); self.assertIn('Allow this chat', why)
        for why in self.why_kept(101): self.assertIn('Knowledge', why); self.assertNotIn('legal case', why)
        for room in (100, 101): self.talk(dict(action='allowChat', id=room))
        self.assertEqual(self.why_kept(100), ('', ''))
        for why in self.why_kept(101): self.assertIn('Knowledge', why)
        self.assertEqual(rows('select local from rooms where id in (100,101,102) order by id'), [('',), ('knowledge',), ('mended',)])
        self.assertEqual(self.notice(), ''); self.assertEqual(rows('select local from rooms where id=100'), [('',)])

    def test_the_list_of_chats_is_lost_as_a_whole(self):
        self.torn(); db = sqlite3.connect(FILE); db.execute('drop table rooms'); db.commit(); db.close()
        self.damage_in_the_middle()
        self.assertIn('there was no good spare copy', self.notice())
        self.assertGreater(counts()[0], 30); self.assertEqual(set(rows('select local from rooms where id>=100')), {('mended lost',)})

    def test_stopped_while_the_rest_is_saved(self):
        """Killed at each step. The next start goes on, and says it."""
        had = self.torn(); raw = bytearray(FILE.read_bytes()); at = len(raw) // 2 // 4096 * 4096; raw[at:at + 4096] = bytes(4096)
        for step, after in (('gathered', False), ('gathered', True), ('aside', True)):
            with self.subTest(step=step, after=after):
                self.clear(); FILE.write_bytes(raw)
                stop = f"import os, sys; sys.path.insert(0, {str(ROOT / 'service')!r}); import spare, windows\nreal = spare.{step}\nspare.{step} = lambda *a: (real(*a) if {after} else None, os._exit(7))\nwindows.store({str(ROOT / 'upstream/store.py')!r})"
                self.assertEqual(subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', '-c', stop], timeout=60).returncode, 7)
                said = self.notice(); kept, = pathlib.Path('.').glob('history.damaged-*.db'); self.assertIn('there was no good spare copy', said); self.assertIn(kept.name, said)
                self.assertGreater(counts()[1], len(had) * 3 // 4); self.assertEqual((kept.read_bytes(), [p.name for p in pathlib.Path('.').glob('*.new*')]), (bytes(raw), []))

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
