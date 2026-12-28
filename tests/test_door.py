"""What a made-up or damaged history may not do. Each case is made with a made-up backup, export or reader; each fails without service/door.py or
the limits in service/files.py. The path that the person picks has a stand-in, as in test_backup.py."""
import contextlib, io, json, os, pathlib, runpy, sqlite3, sys, unittest, unittest.mock, zipfile

import test_backup
import attach, backup, contract, door, files, knowledge, parts, routes, windows

HEX = '0' * 31 + 'a'
NOTICE = '\n\n[DENBOX AI shows only the first %s characters of this text here, because it is too long to show whole. Save the conversation as a file to read all of it.]'
OUTSIDE = ('../../thesis.txt', '..\\..\\thesis.txt', 'C:\\Users\\me\\thesis.txt', 'C:thesis.txt', '\\\\203.0.113.5\\share\\a.png', '//203.0.113.5/share/a.png', '/etc/hosts', 'NUL', 'Harbor-1.txt:hidden', 'Harbor-1.txt\n', 'Harbor-1.', 'Harbor-١.txt', '', 5, None, ['Harbor-1.txt'])


def record(file, **more): return json.dumps(dict(id='a', name='notes.pdf', file=file, kind='pdf', label='1 KB', size=1, sha256='0' * 64, ext='.pdf') | more)


class Made(test_backup.Data):
    """A history of ours, and ways to change it past the app. Also for test_door_kept.py and test_door_long.py: three files, so that they run side by side."""
    def setUp(self):
        super().setUp()
        self.start(); self.end()
        self.good = pathlib.Path('history.db').read_bytes()

    def changed(self, *steps, path='history.db'):
        """The history with these changes, made past the app."""
        with contextlib.closing(sqlite3.connect(path)) as db:
            for s in steps: db.execute(*((s,) if isinstance(s, str) else s))
            db.commit()

    def turn(self, id=1, **more):
        row = dict(id=id, question='q', response='a', files='[]', room=1, slot=id, active=1) | more
        return f'insert into turns({",".join(row)}) values({",".join("?" * len(row))})', tuple(row.values())

    def brought(self, *steps, more=()):
        """What the app says to a backup with a history that was changed like this."""
        path = self.root / 'made.db'
        path.write_bytes(self.good); self.changed(*steps, path=path)
        test_backup.Restore.made_up(self, *more, history=path.read_bytes())
        self.start(); page = self.act('backupRestore', path=self.picked('bad.zip'))[0]
        return page

    def refused(self, *steps, words, more=()):
        before = {p.name: p.read_bytes() for p in pathlib.Path().iterdir() if p.is_file() and p.name != 'history.spare.db'}
        page = self.brought(*steps, more=more)
        self.assertNotIn('restoreCheck', page); self.assertIn(words, page['notice']); self.assertIn('Nothing was changed.', page['notice']); self.assertFalse(os.path.exists(backup.WAITING))
        self.end(); self.assertEqual(before.keys(), {p.name for p in pathlib.Path().iterdir() if p.is_file() and p.name != 'history.spare.db'})


def spoil(name):
    """A name in it that is no text. What SQLite says about that is none either, and Python raises an error of another kind."""
    with contextlib.closing(sqlite3.connect(name)) as db: db.execute('pragma writable_schema=on'); db.execute("insert into sqlite_master values('table',?,'x',0,null)", (b'\xff',)); db.commit()


class Files(Made):
    """Windows neither moves nor deletes a file that is open. On the Mac test_backup.held() looks for such files, also at every removal of an unpacked backup."""
    def still_there(self, name):
        """Whether Windows would refuse to remove it now."""
        if not test_backup.WINDOWS: return name in test_backup.held('.')
        try: os.rename(name, name + '.moved'); os.rename(name + '.moved', name)
        except PermissionError: return True
        return False

    def test_a_closed_database_is_closed(self):
        self.changed(self.turn(1), self.turn(2), self.turn(3))
        def failed(open_):
            with open_('history.db') as db:
                found = db.execute('select id from turns'); found.fetchone(); raise ValueError('in the middle of a search')   # the traceback keeps `found`
        for open_, there in ((lambda name: contextlib.closing(sqlite3.connect(name)), True), (door.spare.opened, False)):
            try: failed(open_)
            except ValueError as e: self.assertEqual((self.still_there('history.db'), str(e)), (there, 'in the middle of a search'))   # the first shows that this test can see one
            self.assertFalse(self.still_there('history.db'))
        spoil('history.db')
        with self.assertRaises(sqlite3.DatabaseError) as e, door.spare.opened('history.db') as db: db.execute('select * from turns')
        self.assertIs(type(e.exception), sqlite3.DatabaseError); self.assertFalse(self.still_there('history.db')); self.assertFalse(door.spare.sound('history.db'))

    def test_a_history_with_a_name_that_is_no_text(self):
        """The app opens all the same: with the spare copy, or without one with the damaged file kept."""
        self.changed(self.turn(1, response='kept')); self.start(); self.end()
        for copy in (True, False):
            with self.subTest(copy=copy):
                if not copy: os.remove('history.spare.db')
                spoil('history.db'); os.utime('history.db', (1, 1) if copy else None)   # older than the copy: so the store is the first to meet it
                pages = self.start(); self.assertTrue('could not be read' in self.told(pages) if copy else any(str(p.get('setAside')).startswith('history.damaged-') for p in pages), pages[1:])
                self.assertEqual(self.service.store.db.execute('select response from turns').fetchall(), [('kept',)] if copy else [])
                self.assertEqual(len(list(pathlib.Path().glob('history.damaged-*.db'))), 1 if copy else 2); self.end()

    def test_knowledge_with_a_name_that_is_no_text(self):
        os.makedirs('knowledge', exist_ok=True); knowledge.mac.connect().close(); spoil('knowledge/knowledge.db')
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaisesRegex(knowledge.Refused, 'could not be opened'), knowledge.Shelf(None).opened(): pass
        self.assertFalse(self.still_there('knowledge/knowledge.db'))

    def test_an_unpacked_backup_without_a_yes(self):
        """The next start removes it and says nothing: neither one that was checked and not wanted, nor what is left of one that was refused."""
        self.changed(self.turn(1, response='mine'))
        for what in ('checked', 'refused'):
            with self.subTest(what):
                if what == 'checked': self.assertIn('restoreCheck', self.brought(self.turn(1, response='of the backup')))
                else: os.makedirs(backup.NEW); self.changed('create table more(x)', path=os.path.join(backup.NEW, 'history.db'))
                self.assertTrue(os.path.exists(os.path.join(backup.NEW, 'history.db'))); self.service, _ = None, self.service.close() if self.service else None
                self.assertEqual(self.told(self.start()), ''); self.assertFalse(os.path.exists(backup.WAITING))
                self.assertEqual(self.service.store.db.execute('select response from turns').fetchall(), [('mine',)]); self.end()

    def test_a_leftover_that_cannot_be_removed(self):
        """Another program holds a file in it. The app opens as always, never takes anything from there, and says why no other backup can be checked."""
        self.changed(self.turn(1, response='mine')); os.makedirs(backup.NEW); self.changed('create table more(x)', path=os.path.join(backup.NEW, 'history.db'))
        test_backup.Restore.made_up(self, history=self.good)
        with unittest.mock.patch.object(backup, 'drop', lambda: None):
            self.start(); self.assertEqual(self.service.store.db.execute('select response from turns').fetchall(), [('mine',)])
            page = self.act('backupRestore', path=self.picked('bad.zip'))[0]; self.assertNotIn('restoreCheck', page); self.assertIn('What an earlier check has left could not be removed', page['notice'])
            self.assertIn('not ready any more', self.told(self.act('restoreConfirm'))); self.end()
        self.start(); self.assertIn('restoreCheck', self.act('backupRestore', path=self.picked('bad.zip'))[0]); self.end()


class Histories(Made):
    # ---- names of files

    def test_a_backup_with_the_name_of_another_file(self):
        self.assertIn('restoreCheck', self.brought(self.turn(files='["Harbor-1.txt","Harbor-2.music.wav"]', attached='[{"file":"Harbor-1.txt","name":"x"}]'), ('insert into staged values(?,1,?,1)', ('a', record(HEX + '.pdf')))), 'one as the app makes it is taken')
        self.end()
        for name in OUTSIDE:
            for step in (self.turn(files=json.dumps([name])), self.turn(files='["Harbor-1.txt"]', attached=json.dumps([dict(file=name, name='x', sha256='0' * 64)])), ('insert into staged values(?,1,?,1)', ('a', record(name)))):
                with self.subTest(name, step=step[0][:20]): self.refused(step, words='the name of an attached file')

    def test_a_waiting_file_somewhere_else_is_not_deleted(self):
        """The history is there already, as after a restore with an earlier version. Neither the X at the file nor the end of its chat reaches anything outside."""
        thesis = self.root / 'thesis.txt'; thesis.write_text('mine')
        for name in ('../../thesis.txt', '../thesis.txt', str(thesis)):
            with self.subTest(name):
                self.changed('delete from staged', ('insert into staged values(?,1,?,1)', ('a', record(name))))
                shown = self.start()[0]['staged']; self.assertEqual([c['name'] for c in shown], ['notes.pdf']); self.assertTrue(door.WAITS.fullmatch(shown[0]['file']))
                self.assertEqual(self.act('unstage', id='a', room=1)[0]['staged'], []); self.assertEqual(thesis.read_text(), 'mine')
                self.service.desk.drop(json.loads(record(name))); self.assertEqual(thesis.read_text(), 'mine'); self.end()
        self.start(); inside = pathlib.Path('drafts', HEX + '.pdf'); inside.write_text('x'); self.service.desk.drop(json.loads(record(inside.name))); self.assertFalse(inside.exists(), 'its own copy goes')

    def test_a_damaged_card_does_not_keep_the_app_from_opening(self):
        for text in ('{}', 'no json', '[]', '5', '', '[' * 200_000, None, record(5), record('x', id=5), b'\xff\xfe'):
            with self.subTest(str(text)[:20]):
                self.changed('delete from staged', ('insert into staged values(?,1,?,1)', ('a', text)))
                self.assertIn('rooms', self.start()[0])
                attach.Desk(self.service.store, None)   # also when nobody has put it right before
                self.end(); self.refused(('insert into staged values(?,1,?,1)', ('a', text)), words='the name of an attached file')

    def test_what_the_host_or_the_page_would_not_read(self):
        """Python takes NaN and half of a character in a record; the host ends the service for it, and the page stops drawing the chat there. Such a history opens, and shows the rest."""
        good = record(HEX + '.pdf')
        for text in (good.replace('"size": 1', '"size": NaN'), good.replace('"size": 1', '"size": 1e999'), good.replace('notes.pdf', '\\ud800.pdf'), good.replace('"size": 1', '"more": ' + '[' * 40 + ']' * 40), record(HEX + '.pdf', label=5)):
            step = 'insert into staged values(?,1,?,1)', ('a', text)
            with self.subTest(text[-60:]):
                self.changed('delete from staged', step); page = self.start()[0]; card, = page['staged']
                contract.answer(contract.line(type='reply', id=1, pages=[page])); self.assertEqual((card['id'], card['file']), ('a', HEX + '.pdf')); self.end()
                self.refused(step, words='the name of an attached file')

    def test_passages_beside_an_answer_that_the_page_could_not_draw(self):
        good = dict(n=1, doc=2, sha256='a' * 64, name='a.pdf', ext='.pdf', page=3, passage=1, line=None, place='a.pdf, page 3', text='words')
        whole = json.dumps(dict(model='m', sources=[good], cited=[6, 1, 0]))
        bad = [whole[:-1], '["sources"]', json.dumps(dict(model='m', noted=dict(sources=[good])))]   # nothing of these can be read
        part = [dict(sources=s) for s in (None, 'x', 5, {}, [None], [good | dict(n='1')], [good | dict(page=True)], [good | dict(text=None)], [{k: v for k, v in good.items() if k != 'place'}])]
        part += [dict(cited=c) for c in (5, [1], [1, 2, 'x'], None)]
        self.changed(*(self.turn(n, stats=s) for n, s in enumerate([whole, *bad, *(json.dumps(dict(model='m') | p) for p in part)], 1)))
        door.checked('history.db')
        with contextlib.closing(sqlite3.connect('history.db')) as db: got = [s for s, in db.execute('select stats from turns order by id')]
        self.assertEqual(got, [whole] + [''] * len(bad) + [json.dumps(dict(model='m'))] * len(part))

    def test_a_record_with_a_number_that_is_none(self):
        """What belongs to a message, or to a question that waits, is emptied or put right, and all else is shown."""
        waits = 'update rooms set waiting=? where id=1', ('{"q":"What \\ud83d is it?","files":[],"skill":"","why":""}',)
        steps = self.turn(1, stats='{"model":"m","speed":NaN}'), self.turn(2, attached='[{"file":"Harbor-1.txt","name":"x","size":-Infinity}]'), self.turn(3, stats='{"model":"NaN"}'), waits
        self.changed(*steps); page = self.start()[0]; contract.answer(contract.line(type='reply', id=1, pages=[page]))
        self.assertEqual([(r[8], r[9]) for r in page['rows']], [('', '[]'), ('', '[]'), ('{"model":"NaN"}', '[]')]); self.assertEqual(page['waits']['q'], 'What \ufffd is it?'); self.end()
        self.assertIn('restoreCheck', self.brought(steps[0], waits)); self.act('restoreConfirm'); page = self.act('load')[0]   # these name no file, so the chats are taken without them
        contract.answer(contract.line(type='reply', id=1, pages=[page])); self.assertEqual((page['rows'][0][8], page['waits']['q']), ('', 'What \ufffd is it?')); self.end()

    def test_the_trial_looks_at_every_chat_in_which_a_file_waits(self):
        steps = "insert into rooms(title) values('another')", ('insert into staged values(?,(select max(id) from rooms),?,1)', ('a', record(HEX + '.pdf', thumb='x' * 9_000_000)))
        with unittest.mock.patch.object(door, 'checked', lambda name: None): self.refused(*steps, words='cannot be opened')

    def test_the_trial_builds_what_the_start_builds(self):
        """Whatever keeps the page from being made is found before anything is replaced."""
        for step in ('create table routes(x)', ('update rooms set instructions=?', ('x' * 9_000_000,)), ("insert into assistants(name,docs) values('a',?)", ('[' * 200_000,))):
            with self.subTest(str(step)[:60]), unittest.mock.patch.object(door, 'checked', lambda name: None): self.refused(step, words='cannot be opened')
        card = 'insert into staged values(?,1,?,1)', ('a', '{}')
        with unittest.mock.patch.object(door, 'checked', lambda name: None), unittest.mock.patch.object(backup, 'TRY', backup.TRY.replace('attach.Desk(', "store.db.execute('drop table staged'); attach.Desk(")): self.refused(card, words='cannot be opened')

    def test_the_list_of_files_asks_only_in_its_own_folder(self):
        self.changed(self.turn(files=json.dumps([n for n in OUTSIDE if n] + ['Harbor-7.txt']), attached=json.dumps([dict(file='//203.0.113.5/share/a.pdf', name='x.pdf', sha256='0' * 64)])))
        self.start(); pathlib.Path('artifacts/Harbor-7.txt').write_text('x')
        asked, real = [], pathlib.Path.is_file
        with unittest.mock.patch.object(pathlib.Path, 'is_file', lambda p: (asked.append(p), real(p))[1]): got = self.act('library')[0]['library']
        self.assertEqual([v[0] for v in got], ['Harbor-7.txt'])
        for p in asked: self.assertTrue(p.parent == pathlib.Path('artifacts') and door.MADE.fullmatch(p.name), p)
        said, = json.loads(self.service.store.db.execute('select attached from turns where id=1').fetchone()[0]); self.assertEqual((said['file'], said['name']), ('Harbor-0.pdf', 'x.pdf'))
        for file in ('Harbor-0.pdf', '//203.0.113.5/share/a.pdf'):
            with unittest.mock.patch.object(pathlib.Path, 'read_bytes', side_effect=AssertionError), self.assertRaises(files.Refused) as e: self.service.desk.again(said | dict(file=file), pathlib.Path('artifacts'), None)
            self.assertIn('is not there any more', str(e.exception))

    def test_a_sound_history_stays_as_it_is(self):
        self.changed(self.turn(files='["Harbor-1.txt"]', attached='[{"file": "Harbor-1.txt", "name": "x"}]'), self.turn(2, files='damaged'), ('insert into staged values(?,1,?,1)', ('a', record(HEX + '.pdf'))))
        before = pathlib.Path('history.db').read_bytes(); door.mended(); self.assertEqual(pathlib.Path('history.db').read_bytes(), before)

    # ---- what runs by itself

    def test_our_own_triggers_are_known(self):
        with contextlib.closing(sqlite3.connect('history.db')) as db:
            self.assertEqual({n: ' '.join(t.split()) for n, t in db.execute("select name,sql from sqlite_master where type='trigger'")}, door.OURS, 'after a change of upstream/store.py, the old texts have to stay in the list, too')
            self.assertEqual(door.strange(db), [])
        with zipfile.ZipFile(test_backup.BY_MAC) as z: (self.root / 'mac.db').write_bytes(z.read('history.db'))
        door.checked(self.root / 'mac.db')

    KEEPS = "create trigger {} before delete on turns begin insert into kept values(old.response); end"

    def test_a_trigger_keeps_nothing_that_was_deleted(self):
        for name in ('k', 'local_new', 'a "b" c'):
            steps = 'create table if not exists kept(t)', 'drop trigger if exists local_new', self.KEEPS.format('"' + name.replace('"', '""') + '"')
            with self.subTest(name):
                self.refused(*steps, words='a command that would run by itself')
                self.changed(*steps); self.changed(self.turn(5, response='my secret')); self.start(); self.act('deleteMessage', id=5); self.end()
                for p in pathlib.Path().glob('history*'): self.assertNotIn(b'my secret', p.read_bytes(), p)
        self.refused('create view v as select * from turns', words='a command that would run by itself')

    def test_a_trigger_under_another_name_of_its_kind(self):
        """SQLite goes by the text, whatever stands beside it."""
        self.refused('create table kept(t)', self.KEEPS.format('k'), 'pragma writable_schema=on', "update sqlite_master set type='table' where name='k'", words='The chats in this backup')
        with unittest.mock.patch.object(parts, 'listed', lambda db: [('texttexttext', 'table', 'k', 'create/**/trigger k'), ('texttextnull', 'index', 'i', None)]): self.assertEqual(door.strange(None), [('table', 'k')])

    def test_knowledge_and_cases_have_none_either(self):
        path = self.root / 'shelf.db'
        for name in ('knowledge/knowledge.db', 'cases/cases.db'):
            path.unlink(missing_ok=True); self.changed(*(p[0] for (kind, n), p in parts.PARTS[1 if 'cases' in name else 2].items() if '_index_' not in n), path=path)
            with self.subTest(name):
                self.assertIn('restoreCheck', self.brought(more=[(name, path.read_bytes())])); self.end()
                self.changed('create trigger k after delete on settings begin select 1; end', path=path); self.refused(words='a command that would run by itself', more=[(name, path.read_bytes())])
        with contextlib.closing(knowledge.mac.connect()) as db: db.execute('create trigger k after delete on docs begin select 1; end')
        with knowledge.Shelf(None).opened() as db: self.assertEqual(tuple(db.execute("select count(*) from sqlite_master where type='trigger'").fetchone()), (0,))

    # ---- only our own parts

    def test_every_part_that_the_app_makes_is_known(self):
        """Whoever adds a table or a column adds it to service/parts.py, too. Otherwise nobody could restore their own backup."""
        self.start(); routes.view(self.service.store.db, 1, dict(installed=[], active=None)); self.end()
        cases = runpy.run_path(str(windows.pathlib.Path(sys.modules['knowledge'].mac.__file__).with_name('casestore.py')))
        for which, made in enumerate((sqlite3.connect('history.db'), cases['connect'](), knowledge.mac.connect())):
            with contextlib.closing(made) as db:
                self.assertEqual(parts.foreign(db, which), [], which); self.assertGreater(db.execute('select count(*) from sqlite_master').fetchone()[0], 10)

    def test_a_history_from_before_is_known(self):
        """The first versions made fewer columns; the later ones were added at an update, in the order in which the updates came."""
        for more in ((), ('room integer default 1',), ("stats text default ''", 'room integer default 1', 'known integer default 0')):
            with self.subTest(more), contextlib.closing(sqlite3.connect(':memory:')) as db:
                db.execute('create table turns(id integer primary key, question text,response text,files text)')
                for c in more: db.execute('alter table turns add column ' + c)
                self.assertEqual(parts.foreign(db), [])
                db.execute('alter table turns add column more text'); self.assertEqual(parts.foreign(db), ['turns'])

    def test_a_table_that_is_not_our_own(self):
        """Each of these has the names of our columns, but not our text."""
        with contextlib.closing(sqlite3.connect('history.db')) as db: ours = db.execute("select sql from sqlite_master where name='turns'").fetchone()[0]
        end = ours.index('('); others = {
            'rule': ours[:-1] + ', unique(room,known) on conflict ignore)', 'capitals': ours.replace('known integer', 'KNOWN integer'), 'name': ours[:end].replace('turns', 'Turns') + ours[end:],
            'default': ours.replace('known integer default 0', 'known integer default 1'), 'check': ours.replace('known integer default 0', 'known integer default 0 check(known)'),
            'twice': ours[:-1] + ', known integer default 0)', 'space': ours.replace('known integer', 'known\u00a0integer'), 'comment': ours.replace('question text', 'question/**/text')}
        with contextlib.closing(sqlite3.connect('history.db')) as db: rows = db.execute('select type,name,sql from sqlite_master').fetchall()
        for name, text in others.items():
            with self.subTest(name):
                self.assertNotEqual(text, ours); self.assertFalse(parts.known(parts.PARTS[0], 'table', 'Turns' if name == 'name' else 'turns', text))
        self.refused('drop table turns', others['rule'], words='a table or another part')
        self.refused('drop table settings', 'create table settings(K text primary key,v text)', words='a table or another part')
        self.assertTrue(parts.known(parts.PARTS[0], 'table', 'turns', ours.replace(',', ' ,\n\t').replace('(', '( ')), 'spaces make no difference')
        self.refused('create table "a ” <b>"(x)', words='(“a????b?”)')
        self.refused('create table more(x)', words='a table or another part')
        self.refused('create index more on turns(question)', words='a table or another part')
        self.refused('pragma writable_schema=on', ("insert into sqlite_master values('table',?,'x',0,null)", (b'\xff',)), words='Nothing was changed.')

    def test_a_space_in_quotes_is_a_letter(self):
        """With a tab in it, the word is another one, and a chat about a legal case would not be kept on this PC."""
        for name, a, b in (('local_new', "'Case: %'", "'Case:\t%'"), ('local_case', "'Case: %'", "'Case:  %'"), ('local_agent', "'agent'", "'agent '")):
            text = door.OURS[name]; self.assertIn(a, text)
            with self.subTest(name):
                self.refused(f'drop trigger {name}', text.replace(a, b), words='a command that would run by itself')
                self.assertFalse(parts.known(parts.PARTS[0], 'trigger', name, text.replace(a, b))); self.assertTrue(parts.known(parts.PARTS[0], 'trigger', name, text.replace(' begin ', '\n\tbegin  ')))
                self.changed(f'drop trigger {name}', text.replace(a, b)); self.start(); self.assertEqual(door.strange(self.service.store.db), [])
                self.assertEqual(parts.plain(self.service.store.db.execute('select sql from sqlite_master where name=?', (name,)).fetchone()[0]), parts.plain(text), 'the start makes ours again'); self.end()

    def test_an_index_that_says_something_else(self):
        """The table says local.seen, its index says something else: a search does not find the row, and the check of SQLite is content."""
        path = self.root / 'made.db'; path.write_bytes(self.good)
        self.changed("delete from settings where k like 'local.%'", "insert into settings values('local.seen','999')", path=path)
        with contextlib.closing(sqlite3.connect(path)) as db: root, size = (db.execute("select rootpage from sqlite_master where name='sqlite_autoindex_settings_1'").fetchone()[0], db.execute('pragma page_size').fetchone()[0])
        raw = bytearray(path.read_bytes()); page = raw[(root - 1) * size:root * size]; self.assertIn(b'local.seen', page); raw[(root - 1) * size:root * size] = page.replace(b'local.seen', b'local.sefn'); path.write_bytes(raw)
        def found(db): return [db.execute(f"select count(*) from settings {way} where k='local.seen'").fetchone()[0] for way in ('', 'not indexed')]
        with contextlib.closing(sqlite3.connect(path)) as db: self.assertEqual((found(db), db.execute('pragma quick_check').fetchall()), ([0, 1], [('ok',)]))
        self.assertTrue(backup.spare.sound(path)); door.checked(path)
        with contextlib.closing(sqlite3.connect(path)) as db: self.assertEqual((found(db), db.execute('pragma integrity_check').fetchall()), ([0, 0], [('ok',)]))

    def test_the_other_two_are_compared_as_well(self):
        path = self.root / 'shelf.db'
        for name in ('knowledge/knowledge.db', 'cases/cases.db'):
            path.unlink(missing_ok=True); self.changed('create table settings(k text primary key on conflict ignore, v blob)', path=path)
            with self.subTest(name): self.refused(words='a table or another part', more=[(name, path.read_bytes())])
