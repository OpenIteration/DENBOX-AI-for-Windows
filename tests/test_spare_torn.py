"""What comes back from a damaged history when there is no good spare copy (service/spare.py). The base is in test_spare.py."""
import os, pathlib, sqlite3, subprocess, sys, unittest
from unittest import mock

import test_spare
import cloud, servers, spare, windows
from test_spare import FILE, ROOT, SPARE, counts, rows


class Torn(test_spare.Made):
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


if __name__ == '__main__': unittest.main()
