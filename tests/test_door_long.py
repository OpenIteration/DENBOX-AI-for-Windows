"""Very long and very many: what the page gets, and what a reader may send (service/door.py, service/files.py). The base is in test_door.py."""
import contextlib, errno, io, json, pathlib, sqlite3, subprocess, sys, time, unittest, unittest.mock

import test_backup, test_door
import contract, door, files, reader, windows
from test_door import NOTICE


class Long(test_door.Made):
    # ---- texts of any length

    def test_a_very_long_chat_hides_nothing(self):
        for text in ('x' * 9_000_000, 'ж' * 1_600_000, '\U0001f600' * 800_000):
            with self.subTest(text[0]):
                (self.root / 'export.json').write_text(json.dumps(dict(format='denbox-chats', version=1, chats=[dict(title='Recipes', messages=[dict(question='short', answer=text), dict(question='last', answer='whole')])])), 'utf-8')
                self.start(); self.assertIn('Imported 1 chat', self.told(self.act('importChats', path=self.picked('export.json'))))
                room = self.service.store.db.execute('select max(id) from rooms').fetchone()[0]
                for page in (self.act('select', id=room)[0], (self.end(), self.start())[1][0]):
                    self.assertEqual(page['current'], room); self.assertLess(len(json.dumps(page)), 8_000_000)
                    self.assertEqual([r[1] for r in page['rows']], ['short', 'last']); self.assertEqual(page['rows'][1][2], 'whole')
                    said = page['rows'][0][2]; end = door.NOTICE.search(said); self.assertTrue(end); self.assertGreater(len(json.dumps(said)), 800_000); self.assertEqual(said[:end.start()], text[:int(end[1].replace(',', ''))])
                self.act('exportChat', path=self.picked('whole.md')); self.assertIn(text, (self.root / 'whole.md').read_text('utf-8')); self.end()

    def test_many_long_texts_share_the_room(self):
        rows = [(n, 'q', 'x' * (400_000 if n % 2 else 50), '[]') for n in range(36)]
        got = door.shown(dict(rows=rows)); self.assertLess(len(json.dumps(got)), 7_400_000); self.assertEqual(got[0], rows[0]); self.assertEqual(got, rows)
        rows = [(n, 'q', 'x' * (900_000 if n % 2 else 50), '[]') for n in range(36)]; got = door.shown(dict(rows=rows)); self.assertLess(len(json.dumps(got)), 7_500_000); self.assertEqual(got[0], rows[0]); self.assertGreater(len(got[1][2]), 360_000)
        self.assertIn('\n```\n\n[DENBOX AI', door.shown(dict(rows=[(1, 'q', '```\n' + 'x' * 8_000_000, '[]')]))[0][2])

    def test_every_page_fits_into_one_line(self):
        limit, size = contract.LIMITS['answer_bytes'], lambda rows: len(json.dumps(dict(rows=door.shown(dict(rows=rows)))))
        for n in (36, 1008, 3600, 7200): self.assertLess(size([(i, 'q' * 1500, 'x' * 3000, '[]') for i in range(n)]), limit, n)
        for text in ('y', '\U0001f600', '\\', '\0'):
            for each in (50_000, 500_000, 2_000_000):
                with self.subTest(text, each=each): self.assertLess(size([(i, 'q', text * 9_000_000 if not i else 'a', '[]', 0, 1, 1, '', json.dumps(dict(record=text * each)), json.dumps([text * each])) for i in range(3)]), limit)
        for text in ('`', '~', '$', '<pre>', '```\n'): self.assertLess(size([(i, 'q', text * 2_000_000, '[]') for i in range(36)]), limit, text)
        small = dict(tokens=5, speed=1.5); row, = door.shown(dict(rows=[(1, 'q', 'x' * 9_000_000, '["Harbor-1.txt"]', 0, 1, 1, '', json.dumps(small), json.dumps(['y' * 9_000_000]), None)]))
        self.assertEqual((*row[3:8], json.loads(row[8]), *row[9:]), ('["Harbor-1.txt"]', 0, 1, 1, '', small, '[]', None))   # ours stays, and what is too long is an empty one of its kind

    def test_what_is_open_at_the_cut_is_closed(self):
        for start, end in (('```py\n', '\n```'), ('~~~\n', '\n~~~'), ('````\n```\n', '\n````'), ('   ~~~~~ x\n~~~\n', '\n   ~~~~~'), ('$$\n', '\n$$'), ('```\na\n```\n', ''), ('`a` ``` b ', ''), ('$$x$$ ', ''), ('<!-- ', '-->'), ('<pre>', '</pre>'), ('$$\n\nx', '')):
            with self.subTest(start):
                said = door.shown(dict(rows=[(1, 'q', start + 'x' * 3_000_000, '[]')]))[0][2]; at = door.NOTICE.search(said).start()
                self.assertTrue(said[:at].endswith('x' + end) if end else said[:at].endswith('xxx'), said[at - 30:at]); self.assertEqual(int(door.NOTICE.search(said)[1].replace(',', '')), at - len(end))

    def test_what_the_page_sends_back_is_whole(self):
        """The page has only the beginning. A file, and a question that is asked again, get all of it."""
        question, answer = 'Read this. ' + 'q' * 3_000_000 + ' The end.', '~~~\n' + 'ж' * 1_600_000 + ' The end.'
        self.changed(self.turn(1, question=question, response=answer), self.turn(2, question='other', response='ж' * 1_500_000))
        page = self.start()[0]; row = page['rows'][0]; self.assertTrue(door.NOTICE.search(row[1]) and door.NOTICE.search(row[2]))
        self.act('saveText', text=row[2], path=self.picked('answer.md')); self.assertEqual((self.root / 'answer.md').read_text('utf-8').strip(), answer)
        for id in (1, None): self.assertEqual(self.service.whole(row[1], 1, id), question[:12000])
        rows = self.service.store.rows()
        self.assertEqual(door.whole(row[1], rows, 1), question); self.assertEqual(door.whole('Please r' + row[1][1:], rows, 1, 1), 'Please r' + question[1:], 'edited at the beginning')
        self.assertEqual(door.whole('Read' + row[1], rows, 1), 'Read' + question, 'words that the page puts before it'); self.assertEqual(door.whole('Something else' + row[1][20:], rows, 1), 'Something else' + row[1][20:], 'nobody guesses')
        twins = [(1, '', 'a' * 9), (2, '', 'a' * 8)]; said = 'aaaaa' + NOTICE % 5; self.assertEqual(door.whole(said, twins, 2), said, 'two could be meant'); self.assertEqual(door.whole(said, twins, 2, 2), 'a' * 8)
        asked = []
        with unittest.mock.patch.object(self.service.answers, 'ask', lambda x, yes=None: (asked.append(x), [])[1]): self.act('ask', q=row[1], replace=1); self.act('ask', q='short')
        self.assertEqual([x['q'] for x in asked], [question[:12000], 'short'])

    def test_a_chat_with_many_messages_opens_at_once(self):
        with contextlib.closing(sqlite3.connect('history.db')) as db, db:
            db.execute('drop index if exists by_slot'); db.executemany('insert into turns(room,slot,question,response,active,files) values(1,?,?,?,1,?)', [(i, 'q', 'a', '[]') for i in range(20_000)])
        at = time.perf_counter(); self.assertTrue(self.start()[0]['rows']); took = time.perf_counter() - at
        plan = ' '.join(r[3] for r in self.service.store.db.execute('explain query plan select count(*) from turns where room=1 and slot=5')); self.assertIn('by_slot', plan); self.assertLess(took, 8)

    def test_a_message_far_back_comes_at_once(self):
        with contextlib.closing(sqlite3.connect('history.db')) as db, db:
            db.executemany('insert into turns(room,slot,question,response,active,files) values(1,?,?,?,1,?)', [(i, f'q{i}', 'a', '[]') for i in range(10, 2010)]); far = db.execute("select id from turns where question='q500'").fetchone()[0]
        self.assertEqual(len(self.start()[0]['rows']), 36); page = self.act('more', turn=far)[0]; self.assertIn(far, [r[0] for r in page['rows']]); self.assertTrue(page['more']); self.assertEqual(len(self.act('more', turn=far)[0]['rows']), len(page['rows']) + 36)
        self.assertEqual(len(self.act('more', turn=999_999)[0]['rows']), len(page['rows']) + 72, 'one that is gone brings no more than usual')

    def test_a_page_of_the_history_is_lost(self):
        """Only the chat with it cannot be opened, the person hears what to do, and the next start has everything again."""
        with contextlib.closing(sqlite3.connect('history.db')) as db, db:
            for n in range(100, 110): db.execute('insert into rooms(id,title) values(?,?)', (n, f'Chat {n}')); db.execute("insert into turns(room,slot,question,response,active,files) values(?,1,'q',?,1,'[]')", (n, f'{n} ' * 9000))
        self.start(); self.end(); self.start(); raw = pathlib.Path('history.db').read_bytes(); at = raw.index(b'105 105 ', raw.index(b'105 105 ') + 6000) // 4096 * 4096
        with open('history.db', 'r+b') as f: f.seek(at); f.write(bytes(4096))
        self.service.store.db.execute('pragma cache_size=0')
        try: self.act('select', id=105); self.fail('it could be read')
        except sqlite3.DatabaseError as e: said = self.told(self.service.failed(dict(action='select'), e))
        self.assertIn('come back from their spare copy', said); self.end()
        page = self.start(); self.assertIn('taken from the copy of', self.told(page)); self.assertEqual(self.act('select', id=105)[0]['rows'][0][2], '105 ' * 9000)

    def test_a_full_disk_is_named(self):
        """A full disk can still name some free space, and SQLite then only says that it cannot open a file."""
        def error(code): e = sqlite3.OperationalError('unable to open database file'); e.sqlite_errorcode = code; return e
        full = OSError(errno.ENOSPC, 'No space left on device')
        for code, trouble, want in ((sqlite3.SQLITE_CANTOPEN, full, True), (sqlite3.SQLITE_IOERR | 3 << 8, full, True), (sqlite3.SQLITE_CANTOPEN, None, False), (sqlite3.SQLITE_CANTOPEN, PermissionError(13, 'no'), False), (sqlite3.SQLITE_BUSY, full, False)):
            with self.subTest(code=code, trouble=trouble), unittest.mock.patch.object(windows.tempfile, 'TemporaryFile', side_effect=trouble, return_value=io.BytesIO()): self.assertEqual(windows.explain(error(code), False) == windows.FULL, want)

    def test_without_room_for_the_index_it_opens_all_the_same(self):
        with contextlib.closing(sqlite3.connect('history.db')) as db, db: db.execute('drop index by_slot')
        real, refused = sqlite3.connect, []
        class Full(sqlite3.Connection):   # a disk without room for one more index
            def execute(self, sql, *a):
                if sql.startswith('create index if not exists by_slot'): refused.append(sql); raise sqlite3.OperationalError('database or disk is full')
                return super().execute(sql, *a)
        with unittest.mock.patch.object(sqlite3, 'connect', lambda *a, **k: real(*a, **(dict(factory=Full) | k))), contextlib.redirect_stderr(io.StringIO()) as said: made, *_ = windows.store(test_backup.STORE)
        self.assertTrue(refused); self.assertIn('no index', said.getvalue()); self.assertEqual(made.rows(), [])
        self.assertEqual(made.db.execute("select 1 from sqlite_master where name='by_slot'").fetchall(), []); made.db.close()

    def test_too_many_chats_are_not_taken(self):
        made = lambda n: (self.root / 'export.json').write_text(json.dumps(dict(format='denbox-chats', version=1, chats=[dict(title='T', instructions='ж' * 1800, messages=[])] * n)), 'utf-8')
        self.start(); made(1000); self.assertIn('too long to show. Nothing was imported.', self.told(self.act('importChats', path=self.picked('export.json'))))
        self.assertEqual(len(self.act('load')[0]['rooms']), 1); made(400); self.assertIn('Imported 400', self.told(self.act('importChats', path=self.picked('export.json'))))
        self.assertLess(len(json.dumps(self.act('load')[0])), 8_000_000)


class Reader(unittest.TestCase):
    """A reader that was taken over and says what it likes."""
    def read(self, *lines):
        ended, heard = [], [0]
        def said():
            yield b'{"inside":"S-1"}\n'
            for l in lines: heard[0] += 1; yield l
            while True: yield b''
        class Fake:
            inside = 'S-1'
            def __init__(self): at = said(); self.stdin, self.stdout = io.BytesIO(), unittest.mock.Mock(readline=lambda most: next(at))
            def end(self): ended.append(1)
            gone = lambda self: None
        with unittest.mock.patch.object(files, 'Fenced', Fake), self.assertRaises(files.Refused) as e: files.Reader().read(b'a', '.txt')
        self.assertEqual((str(e.exception), bool(ended)), (files.REFUSED['broken'], True)); return heard[0]

    def test_a_flood_ends_it(self):
        page = b'{"unit":"","total":1}\n', b'{"text":"read"}\n', b'{"page":1,"name":"","seen":false,"missing":""}\n'
        self.assertEqual(self.read(*page, *[b'{"text":"' + b'x' * 1_000_000 + b'"}\n'] * 1500), 7)   # the fourth million is one too many, since something was said before
        self.assertLess(self.read(*page, *[b'noise ' * 100_000 + b'\n'] * 1500), 120)
        self.assertEqual((files.SAID, files.SAID * 12 < files.ALL, reader.PIECE * 12 + 1000 < files.LINE), (reader.WHOLE, True, True))   # what a sound one may say, and as long as it can get

    def test_a_sound_text_full_of_emoji(self):
        """The real reader as a program, without its container. An emoji takes twelve bytes in a line."""
        boot = """import sys,json;sys.path.insert(0,sys.argv[1]);import reader
o=sys.stdout.buffer;o.write(b'{"inside":"S-1"}\\n');o.flush();h=json.loads(sys.stdin.buffer.readline());raw=sys.stdin.buffer.read(h['size']);out=reader.Out(o);n=reader.plain(raw,out);out.say(end=True,notes=n)"""
        class Fenced:
            inside = 'S-1'
            def __init__(self): self.p = subprocess.Popen([sys.executable, '-I', '-B', '-c', boot, str(pathlib.Path(reader.__file__).parent)], stdin=-1, stdout=-1); self.stdin, self.stdout = self.p.stdin, self.p.stdout
            def end(self): self.p.kill()
            def gone(self): self.p.wait(); self.stdin.close(); self.stdout.close()
        with unittest.mock.patch.object(files, 'Fenced', Fenced):
            for n in (100_000, 3_990_000):
                with self.subTest(n): self.assertEqual(sum(len(p.text) for p in files.Reader().read(('\U0001f600' * n).encode(), '.txt').pages), n)

    def test_no_number_of_pages(self):
        for n in (b'Infinity', b'1e999', b'-1e999'):
            with self.subTest(n): self.read(b'{"unit":"Page","total":' + n + b'}\n')


if __name__ == '__main__': unittest.main()
