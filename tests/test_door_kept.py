"""What a backup, an import and a damaged file keep, and which chats stay on this PC (service/door.py). The base is in test_door.py."""
import contextlib, json, os, pathlib, sqlite3, unittest.mock, zipfile

import test_door
import backup, door, parts, servers, spare
from test_door import record


class Kept(test_door.Made):
    def test_a_backup_of_ours_is_always_taken(self):
        """The data may have gone through another version of the app. The backup holds our own parts and every row, and the data in use stays as it is."""
        with contextlib.closing(sqlite3.connect('history.db')) as db: text = db.execute("select sql from sqlite_master where name='turns'").fetchone()[0]
        again = lambda new: ('drop table turns', new, self.turn(1, response='one'), self.turn(2, response='two'))
        for name, steps in dict(table=('create table later(x)', 'insert into later values(1)', 'create virtual table deep using fts5(x)', self.turn(1, response='one'), self.turn(2, response='two')),
                                column=(self.turn(1, response='one'), self.turn(2, response='two'), 'alter table turns add column later text', 'alter table rooms add column later text'),
                                index=again(text) + ('create index later on turns(question)',), rule=again(text[:-1] + ', unique(id,room) on conflict ignore)'),
                                capitals=again(text.replace('turns', 'TURNS', 1)), fewer=again('create table turns(id integer primary key, response text, question text, files text, room integer, slot integer, active integer, known integer, extra)')).items():
            with self.subTest(name):
                pathlib.Path('history.db').write_bytes(self.good); pathlib.Path('history.spare.db').unlink(missing_ok=True); self.changed(*steps); self.start()
                before = self.service.store.db.execute('select type,name,sql from sqlite_master').fetchall()
                said = self.told(self.act('backupMake', path=self.picked('own.zip'))); self.assertIn('Saved a backup of 1 chat(s) with 2 message(s)', said)
                for names, there in (('deep, later.', 'table'), ('rooms.later, turns.later.', 'column'), ('turns.extra.', 'fewer')): self.assertEqual(' does not know it: ' + names in said, there == name, said)
                self.assertEqual(self.service.store.db.execute('select type,name,sql from sqlite_master').fetchall(), before)
                self.assertIn('restoreCheck', self.act('backupRestore', path=self.picked('own.zip'))[0]); self.act('restoreConfirm'); db = self.service.store.db
                self.assertEqual((parts.foreign(db), db.execute('select id,question,response,room,active from turns order by id').fetchall()), ([], [(1, 'q', 'one', 1, 1), (2, 'q', 'two', 1, 1)]))
                self.assertEqual(db.execute("select count(*) from sqlite_master where type='trigger' or name='by_slot'").fetchone(), (len(door.OURS) + 1,)); self.end()

    def test_the_other_two_and_a_row_that_does_not_fit(self):
        os.makedirs('cases', exist_ok=True); os.makedirs('knowledge', exist_ok=True)
        cases = parts.PARTS[1]['table', 'cases'][0]
        self.changed('drop table if exists cases', cases.replace('name text', 'NAME text'), "insert into cases values(1,'mine',5)", path='cases/cases.db')
        self.changed('create table later(x)', *(p[0] for (kind, n), p in parts.PARTS[2].items() if '_index_' not in n), "insert into chunk_index values('tea')", path='knowledge/knowledge.db')
        self.start(); self.assertIn('Saved a backup', self.told(self.act('backupMake', path=self.picked('own.zip'))))
        self.assertIn('restoreCheck', self.act('backupRestore', path=self.picked('own.zip'))[0]); self.act('restoreConfirm'); self.end(); self.start()
        with contextlib.closing(sqlite3.connect('cases/cases.db')) as db: self.assertEqual((parts.foreign(db, 1), db.execute('select * from cases').fetchall()), ([], [(1, 'mine', 5)]))
        with contextlib.closing(sqlite3.connect('knowledge/knowledge.db')) as db: self.assertEqual((parts.foreign(db, 2), db.execute("select count(*) from chunk_index where chunk_index match 'tea'").fetchone()), ([], (1,)))
        for steps, words in ((('drop table cases', 'create table cases(id integer, name text)', "insert into cases values(1,'a')", "insert into cases values(1,'a')"), 'a row that does not fit'),
                             (('drop table cases', cases, 'create virtual table passage_index using fts5(other)'), 'passage_index')):
            with self.subTest(words):
                self.changed('drop table if exists passage_index', *steps, path='cases/cases.db'); said = self.told(self.act('backupMake', path=self.picked('none.zip')))
                self.assertIn(words, said); self.assertIn('Your data is as it was.', said); self.assertFalse(self.picked('none.zip') and os.path.exists(self.root / 'none.zip')); self.assertFalse(any(os.path.exists(n) for n in backup.COPIES))

    def test_a_text_that_is_no_text_hides_nothing(self):
        """One byte that is not UTF-8, in a remark or in the name: SQLite runs such a trigger all the same."""
        path = self.root / 'shelf.db'
        for name, which in (('knowledge/knowledge.db', 2), ('cases/cases.db', 1)):
            for text in ('create trigger k after delete on settings begin select 1 /* MARK */; end', 'create trigger kMARK after delete on settings begin select 1; end'):
                with self.subTest(name, text=text[:22]):
                    path.unlink(missing_ok=True); self.changed(*(p[0] for (kind, n), p in parts.PARTS[which].items() if '_index_' not in n), text, path=path)
                    path.write_bytes(path.read_bytes().replace(b'MARK', b'\xffARK')); self.refused(words='a command that would run by itself', more=[(name, path.read_bytes())])
        os.makedirs('cases', exist_ok=True); pathlib.Path('cases/cases.db').write_bytes(path.read_bytes()); self.start()
        for other in (None, 'create table kMARK(x)'):
            if other: path.unlink(); self.changed(other, path=path); pathlib.Path('cases/cases.db').write_bytes(path.read_bytes().replace(b'MARK', b'\xffARK'))
            with self.subTest(other): said = self.told(self.act('backupMake', path=self.picked('none.zip'))); self.assertIn('has a form that DENBOX AI does not know (' + ('“k?ARK”' if other else 'a name that cannot be read'), said); self.assertFalse((self.root / 'none.zip').exists())

    def test_a_damaged_one_is_saved_as_it_is_and_named(self):
        os.makedirs('knowledge', exist_ok=True); damaged = b'This is not a database. ' * 400; pathlib.Path('knowledge/knowledge.db').write_bytes(damaged)
        self.start(); said = self.told(self.act('backupMake', path=self.picked('own.zip')))
        self.assertIn('The documents of Knowledge cannot be read, so the file with them was saved as it is; DENBOX AI for Mac does not take such a backup.', said); self.assertNotIn('legal cases', said)
        with zipfile.ZipFile(self.picked('own.zip')) as z: self.assertEqual(z.read('knowledge/knowledge.db'), damaged)
        self.assertIn('restoreCheck', self.act('backupRestore', path=self.picked('own.zip'))[0], 'the chats are not lost with it')

    # ---- what is set back, and folders of Git

    def test_a_mark_that_something_was_looked_at_does_not_count(self):
        """A chat with an answer from documents stays on this PC, also when the history says that nobody has to look at it."""
        steps = self.turn(response='In June [1].\n\n**Sources**\n\n- [1] Lease.pdf, page 1', known=1), "update rooms set local=''", "insert or replace into settings values('local.seen','999')"
        self.assertIn('restoreCheck', self.brought(*steps)); self.act('restoreConfirm'); self.end(); self.start()
        self.assertEqual(self.service.store.db.execute('select local from rooms where id=1').fetchone(), ('knowledge',))

    def test_a_restored_chat_goes_to_no_other_program(self):
        """The history says that the text came from nowhere special. Anybody can write that, so after a restore it does not count; a new chat is free as before."""
        self.assertIn('restoreCheck', self.brought(self.turn(response='Something about a stranger', known=1), "update rooms set local=''")); self.act('restoreConfirm'); self.end(); self.start()
        db = self.service.store.db
        self.assertEqual(db.execute('select local,response from rooms join turns on room=rooms.id').fetchone(), ('', 'Something about a stranger'))
        self.assertIn('a restored backup', servers.stays(db, 1))
        self.act('new'); self.assertEqual(servers.stays(db, self.service.store.current), '')
        self.end(); self.start(); self.assertIn('a restored backup', servers.stays(self.service.store.db, 1))

    def test_a_restored_question_waits_for_a_press(self):
        """On a PC without a model it would begin the download by itself, and with one it would be asked, though nobody pressed anything here."""
        waits = lambda text: ('update rooms set waiting=? where id=1', (text,))
        for text, left in ((json.dumps(dict(q='Made up?', files=[], skill='', why='')), 'Made up?'), ('{"q":"Twice?","files":[],"why":"x","why":""}', 'Twice?'), ('no record', None), ('[1]', None), ('[' * 900 + ']' * 900, None)):
            with self.subTest(text[:40]):
                self.assertIn('restoreCheck', self.brought(waits(text)))
                with unittest.mock.patch.object(self.service.fetch, 'alone', side_effect=AssertionError('a download')):
                    self.act('restoreConfirm'); self.act('load'); self.assertEqual(self.service.need(), [])
                got = self.service.store.waits(1); self.assertEqual(got and got['q'], left)
                if left: self.assertIn('came back with a backup', got['why'])
                else: self.assertEqual(self.service.store.db.execute('select waiting from rooms where id=1').fetchone(), ('',))
                self.end()

    def test_a_number_that_leaves_no_room_for_the_next(self):
        """The counters go on from the rows themselves then. A row with such a number is not from the app."""
        history = "insert into prompts(id,title,text) values(1,'a','b')", "insert into prompt_history(prompt,title,text,saved) values(1,'a','b',1)"
        count = lambda v: f"update sqlite_sequence set seq={v} where name='prompt_history'"
        for step in [("insert or replace into settings values('lastturn',?)", (v,)) for v in (str(2 ** 63 - 1), '9' * 30, '9' * 5000, 'word')] + [count(2 ** 63 - 1), count("'word'")]:
            with self.subTest(str(step)[:70]):
                self.assertIn('restoreCheck', self.brought(*history, step)); self.act('restoreConfirm'); self.end(); self.start()
                self.assertLess(self.service.store.next_turn(), 100)
                self.act('promptSave', id=1, title='a', text='changed'); self.assertEqual(self.service.store.db.execute('select max(id) from prompt_history').fetchone(), (2,)); self.end()
        for step in (self.turn(id=2 ** 63 - 1), "insert into rooms(id,title) values(9007199254740992,'x')"): self.refused(step, words='a number')

    def test_what_is_left_of_a_chat_does_not_fall_to_the_next(self):
        """Rows whose chat, message, prompt or assistant is not in the history. The next new one gets the next number, and that was theirs."""
        made = [f"insert into {t}({c}) values({v})" for n in range(2, 9) for t, c, v in (
            ('staged', 'id,room,card', f"'{n:032x}',{n + 107},'{record(f'{n:032x}.pdf')}'"), ('rooms', 'id,title,parent,assistant', f"{n + 100},'has a parent',{n + 107},{n}"),
            ('feedback', 'turn,vote', f'{n + 50},1'), ('prompt_history', 'prompt,title,text,saved', f"{n},'old','a stranger wrote this',1"))]
        made += [self.turn(id=n, room=n + 59, question='a stranger wrote this') for n in (50, 51)]   # the next chats are 109 and 110
        self.assertIn('restoreCheck', self.brought(*made)); self.act('restoreConfirm'); self.end(); self.start(); store, act = self.service.store, self.act
        for _ in range(3):
            page = act('new')[0]; room = store.current; self.assertGreater(room, 108)
            self.assertEqual(([r[1] for r in page['rows']], store.staged(room), store.db.execute('select count(*) from rooms where parent=?', (room,)).fetchone()), ([], [], (0,)), room)
        for _ in range(3): self.assertEqual(store.db.execute('select count(*) from feedback where turn=?', (store.insert('new'),)).fetchone(), (0,))
        for n in range(4):
            act('promptSave', title=f'p{n}', text='mine'); id, = store.db.execute('select max(id) from prompts').fetchone(); self.assertEqual(store.db.execute('select count(*) from prompt_history where prompt=? and text<>?', (id, 'mine')).fetchone(), (0,))
            store.db.execute("insert into assistants(name) values('mine')"); id, = store.db.execute('select max(id) from assistants').fetchone(); self.assertEqual(store.db.execute('select count(*) from rooms where assistant=?', (id,)).fetchone(), (0,))
        self.assertEqual(store.db.execute("select count(*) from turns where question='a stranger wrote this'").fetchone(), (2,), 'nothing is thrown away')

    def test_a_task_of_a_temporary_chat_is_left_out(self):
        """Its messages go, so its text and its answer go as well: from what is saved, and from what an older Mac app had saved."""
        task = lambda n, chat: f"insert into agent_runs(id,task,state,answer,chat) values({n},'task {n}','done','secret {n}',{chat})"
        said = lambda id, room, run: self.turn(id=id, room=room, kind='agent', stats=json.dumps(dict(run=run)))
        table = (parts.PARTS[0]['table', 'agent_runs'][0][:-1] + ',chat integer default 0)',)
        steps = [*table, "insert into rooms(id,title,temp) values(5,'t',1)", said(10, 1, 1), said(11, 5, 2), said(12, 5, 3), said(13, 1, 3), 'insert into feedback(turn,vote) values(11,1)', *(task(n, int(n < 5)) for n in range(1, 6))]
        kept = [(1,), (3,), (5,)]   # 2: only in the temporary chat; 4: no message names it any more; 5: was not begun in a chat
        steps.insert(0, 'drop table agent_runs'); self.changed(*steps); spare_copy = self.root / 'copy.db'
        with contextlib.closing(sqlite3.connect('history.db')) as db: spare.copy(db, str(spare_copy))
        with contextlib.closing(sqlite3.connect(spare_copy)) as db: self.assertEqual((db.execute('select id from agent_runs order by id').fetchall(), db.execute('select count(*) from feedback where turn=11').fetchone()), (kept, (0,)))
        self.assertNotIn(b'secret 2', spare_copy.read_bytes()); pathlib.Path('history.db').write_bytes(self.good)
        self.assertIn('restoreCheck', self.brought(*steps)); self.act('restoreConfirm'); self.end(); self.start()
        self.assertEqual(self.service.store.db.execute('select id from agent_runs order by id').fetchall(), kept)
        for p in pathlib.Path('.').glob('history.*'): self.assertNotIn(b'secret 2', p.read_bytes(), p)

    def test_an_imported_chat_goes_to_no_other_program(self):
        chat = dict(title='Made up', known=True, messages=[dict(question='q', answer='Something about a stranger')])
        (self.root / 'export.json').write_text(json.dumps(dict(format='denbox-chats', version=1, chats=[chat, chat | dict(messages=[])])), 'utf-8')
        self.start(); self.assertIn('Imported 2 chat(s)', self.told(self.act('importChats', path=self.picked('export.json'))))
        db = self.service.store.db
        room = db.execute("select room from turns where response='Something about a stranger'").fetchone()[0]
        self.assertEqual(db.execute('select local from rooms where id=?', (room,)).fetchone(), ('',))
        self.assertIn('an imported file', servers.stays(db, room))
        self.act('new'); self.assertEqual(servers.stays(db, self.service.store.current), '')

    def test_no_folder_of_git(self):
        for name in ('skills/a/.git/config', 'skills/.GIT/hooks/x', 'skills/a/GIT~1/config', 'artifacts/.git'):
            with self.subTest(name): self.refused(words='a file name that is not allowed', more=[(name, b'x')])
        self.assertTrue(backup.fits('skills/a/.gitignore'))
