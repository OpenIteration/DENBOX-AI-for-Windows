"""Knowledge through the real loop of the service: the same passages and the same hits as the Mac app (knowledge_by_mac.py), answers with file and page, the source
behind them, and that nothing of it reaches another program. Stand-ins: the model, and on another system than Windows the container of the reader and the Recycle Bin."""
import contextlib, io, json, os, pathlib, re, shutil, sqlite3, sys, threading, time, unittest, unittest.mock, weakref, zipfile

import knowledge_by_mac as reference
import test_answers as base
import test_backup
import test_chats as chats
import test_files as made
import answers, attach, backends, backup, download, files, knowledge, places

HERE = pathlib.Path(__file__).resolve().parent
MAC, ZIP, StandIn = json.loads((HERE / 'knowledge_by_mac.json').read_text('utf-8')), HERE / 'knowledge_by_mac.zip', base.StandIn


def given():
    with zipfile.ZipFile(ZIP) as z: return {n[6:]: z.read(n) for n in z.namelist() if n.startswith('given/')}


class Documents(base.Answers):
    def setUp(self):
        super().setUp()
        self.trash, real = [], knowledge.mac.tidy
        def recycle(path): self.trash.append(pathlib.Path(path).name); os.unlink(path); return True
        for patch in (unittest.mock.patch.object(files, 'Fenced', made.Loose), unittest.mock.patch.object(made.Loose, 'how', 'pictures'), unittest.mock.patch.object(made.Loose, 'began', []), unittest.mock.patch.object(backup, 'recycle', recycle),
                      unittest.mock.patch.object(places, 'read', lambda path, folder=None, picked=False: open(path, 'rb'))):
            patch.start(); self.addCleanup(patch.stop)

    def by_mac(self):
        """The documents of the Mac app are there, as after a restore of its backup."""
        with zipfile.ZipFile(ZIP) as z: z.extractall('.', [n for n in z.namelist() if n.startswith('knowledge/')])
        return self.talk()

    def rpc(self, t, op, **more):
        page = t.do(action='knowledge', op=op, id=7, **more)
        if op == 'search': page = [t.until(lambda p: 'dev' in p)]
        return page[-1]['dev'].get('ok', page[-1]['dev'].get('error'))

    def put(self, *docs):
        out = []
        for name, raw in docs:
            p = self.home / 'papers' / name
            p.parent.mkdir(exist_ok=True); p.write_bytes(raw); out.append(str(p))
        return out

    def add(self, t, *docs):
        """The first file waits until the request is answered. Otherwise a small one is sometimes in the list before the answer that it is being added."""
        gate, real = threading.Event(), knowledge.Shelf.one
        def one(*a): gate.wait(30); return real(*a)
        with unittest.mock.patch.object(knowledge.Shelf, 'one', one):
            try: first = t.do(action='knowledgeAdd', id=8, paths=self.put(*docs))[0]['dev']
            finally: gate.set()
        self.assertTrue(first['ok']['adding'], first)
        return t.until(lambda p: 'view' in p.get('knowledge', {}))['knowledge']

    def on(self, t): self.assertEqual(t.do(action='pref', key='knowledge', value='1')[0]['prefs']['knowledge'], '1')

    def says(self, answer):
        """The model says this from now on."""
        def words(this, q, messages, limit, think):
            StandIn.asked.append(json.loads(json.dumps(messages))); StandIn.room = this.context, limit
            yield base.engine.Step(answer, False, 1, 20.0, 5)
        p = unittest.mock.patch.object(StandIn, 'words', words); p.start(); self.addCleanup(p.stop)

    def told(self):
        with contextlib.closing(knowledge.mac.connect()) as db: return reference.told(knowledge.mac, db)

    # ---- the same as on the Mac

    def test_the_same_passages_and_hits(self):
        """The same files, read and added here: every passage with its page, every note, and every hit in the same order."""
        t = self.talk(); done = self.add(t, *given().items()); t.end()
        self.assertEqual((done['added'], done['failed'], done['stopped']), (list(given()), [], False))
        got = self.told()
        own = {'the text of comments was not read': 'Comments were not read'}   # the same, in the words of the reader here
        for part in MAC:
            with self.subTest(part): self.assertEqual({k: v for k, v in got[part].items() if part != 'docs'}, {k: v for k, v in MAC[part].items() if part != 'docs'})
        for name, (*numbers, note) in MAC['docs'].items():
            *mine, said = got['docs'][name]; self.assertEqual(mine, numbers, name)
            for part in filter(None, note.split('; ')): self.assertIn(own.get(part, part).lower(), said.lower(), name)
        self.assertIn('Footnotes were not read', got['docs']['Letter.docx'][3], 'what only the reader here says')
        self.assertGreater(sum(map(bool, MAC['hits'].values())), 20)

    def test_the_documents_of_the_mac(self):
        """Its database is used as it is."""
        t = self.by_mac(); v = self.rpc(t, 'view')
        self.assertEqual((sorted(d['name'] for d in v['docs']), v['adding'], v['passages']), (sorted(MAC['docs']), False, sum(d[1] for d in MAC['docs'].values())))
        for q, hits in MAC['hits'].items(): self.assertEqual([[p['name'], p['where'], p['words']] for p in self.rpc(t, 'search', text=q)], [[h[0], h[4], h[3]] for h in hits], q)
        t.end(); self.assertEqual(self.told(), MAC)

    # ---- adding

    def test_what_cannot_be_added_is_named(self):
        t = self.talk()
        done = self.add(t, ('a.exe', b'MZ'), ('locked.pdf', (made.SAMPLES / 'locked.pdf').read_bytes()), ('broken.docx', b'PK\x03\x04 no'), ('empty.txt', b' \n'), ('good.txt', b'The tide turns at noon.'), ('scan.pdf', (made.SAMPLES / 'mixed.pdf').read_bytes()))
        self.assertEqual(done['added'], ['good.txt', 'scan.pdf'])
        for name, why in (('a.exe', 'cannot be searched yet'), ('locked.pdf', 'Save a copy without the password and add that.'), ('broken.docx', 'damaged'), ('empty.txt', 'No readable text')):
            line, = [f for f in done['failed'] if f.startswith(name + ': ')]; self.assertIn(why, line)
        note = next(d['note'] for d in done['view']['docs'] if d['name'] == 'scan.pdf')
        self.assertIn('text recognition (OCR) was used on page 2', note); self.assertIn(knowledge.mac.cs.CAREFUL, note)
        self.assertEqual(self.rpc(t, 'search', text='Recognised')[0]['where'], 'scan.pdf, page 2 · read from a picture')
        self.assertEqual((sorted(pathlib.Path('drafts').iterdir()), len(list(pathlib.Path('knowledge/originals').iterdir()))), ([], 2))
        again = self.add(t, ('other name.txt', b'The tide turns at noon.')); self.assertEqual((again['added'], len(again['view']['docs'])), (['other name.txt'], 2))
        t.end()

    def test_pages_that_were_not_read_are_named(self):
        for how, said in (('fail', 'Parts of page 2 could not be read'), ('language', 'Windows has no text recognition for your languages'), ('blank', '1 page(s) have no readable text')):
            with self.subTest(how):
                made.Loose.how = how; t = self.talk()
                done = self.add(t, (how + '.pdf', (made.SAMPLES / 'mixed.pdf').read_bytes() + b'\n%' + how.encode()))
                self.assertIn(said, next(d['note'] for d in done['view']['docs'] if d['name'] == how + '.pdf')); t.end()
        self.assertEqual(knowledge.mac.gaps('Parts of page 2 could not be read; Page 2: could not be read'), [2])

    def test_stopped_and_closed_in_the_middle(self):
        """The file on its way is not there afterwards, not even in part; what was whole before it stays."""
        made.Loose.how = 'hang'
        t = self.talk(); pdf = (made.SAMPLES / 'mixed.pdf').read_bytes()
        t.do(action='knowledgeAdd', id=8, paths=self.put(('first.txt', b'Whole before it.'), ('slow.pdf', pdf), ('never.txt', b'Not reached.')))
        t.until(lambda p: 'Reading slow.pdf (2 of 3)' in str(p.get('knowledge')))
        self.assertIn('Files are still being added', t.do(action='knowledgeAdd', id=9, paths=['C:\\x.txt'])[0]['dev']['error'])
        self.assertFalse(self.rpc(t, 'stop')['adding'])
        done = t.until(lambda p: 'view' in p.get('knowledge', {}))['knowledge']
        self.assertEqual((done['added'], done['stopped'], [d['name'] for d in done['view']['docs']]), (['first.txt'], True, ['first.txt']))
        self.assertEqual((len(list(pathlib.Path('knowledge/originals').iterdir())), list(pathlib.Path('drafts').iterdir())), (1, []))
        t.do(action='knowledgeAdd', id=8, paths=self.put(('slow.pdf', pdf))); t.until(lambda p: 'Reading slow.pdf' in str(p.get('knowledge')))
        began = time.monotonic(); t.end(); self.assertLess(time.monotonic() - began, 10)
        self.assertTrue(all(run.poll() is not None for run in made.Loose.began), 'no reader is left')
        t = self.talk(); self.assertEqual([d['name'] for d in self.rpc(t, 'view')['docs']], ['first.txt']); t.end()

    def test_a_backup_while_files_are_added(self):
        made.Loose.how = 'hang'
        t = self.by_mac(); t.do(action='knowledgeAdd', id=8, paths=self.put(('slow.pdf', (made.SAMPLES / 'mixed.pdf').read_bytes())))
        t.until(lambda p: 'Reading slow.pdf' in str(p.get('knowledge')))
        kept = {}
        def write(path, fill, picked=False):
            out = io.BytesIO(); out.name = 'x.zip'; fill(out); kept['zip'] = out.getvalue()
        with unittest.mock.patch.object(places, 'write', write), unittest.mock.patch.object(places, 'loose', lambda p: open(p, 'rb'), create=True), unittest.mock.patch.object(places, 'written', lambda p: None, create=True):
            t.do(action='backupMake', path='C:\\x.zip'); said = t.until(lambda p: 'backup' in str(p.get('notice')))['notice']
        self.assertIn('Saved a backup', said)
        with zipfile.ZipFile(io.BytesIO(kept['zip'])) as z: z.extract('knowledge/knowledge.db', self.home / 'back')
        with contextlib.closing(sqlite3.connect(self.home / 'back/knowledge/knowledge.db')) as db: self.assertEqual((db.execute('pragma integrity_check').fetchone()[0], db.execute('select count(*) from docs').fetchone()[0]), ('ok', len(MAC['docs'])))
        self.assertFalse(pathlib.Path(backup.SHELF_COPY).exists())
        t.end()

    # ---- answers

    def test_an_answer_names_file_and_page_and_opens_the_source(self):
        t = self.by_mac(); self.on(t); self.says('The rent is 1,250 euros a month [1]. It rises to 1,900 euros [1].')
        self.ask(t, 'How much rent do we pay in euros a month?'); row = t.done()
        about, asked = base.told(StandIn.asked[-1]), StandIn.asked[-1][-1]
        self.assertTrue(asked['content'].startswith("How much rent do we pay in euros a month?\n\nNumbered passages from the owner's own documents")); self.assertIn('[1] Lease.pdf, page 1\nLease of the boathouse', asked['content'])
        self.assertIn(knowledge.mac.RULE, about); self.assertNotIn('You cannot read these documents', about)
        self.assertIn('**Sources**\n\n- [1] Lease.pdf, page 1\n', row[2]); self.assertIn('*Not found in the cited passages: 1,900.', row[2], 'a number that the model made up is named')
        doc = next(d['id'] for d in self.rpc(t, 'view')['docs'] if d['name'] == 'Lease.pdf')
        opened, said = t.do(action='knowledge', op='open', id=3, doc=doc)
        self.assertEqual((pathlib.Path('knowledge/originals', opened['openFile']).read_bytes(), said['dev']['ok']), (given()['Lease.pdf'], True))
        stats = json.loads(row[8]); source, = stats['sources']   # the page makes a button of every [1] with it
        self.assertEqual((source['n'], source['doc'], source['name'], source['page'], source['place'], stats['cited'][1:]), (1, doc, 'Lease.pdf', 1, 'Lease.pdf, page 1', [1, 1])); self.assertIn(source['text'], asked['content'])
        self.assertEqual(self.rpc(t, 'cited', sha256=source['sha256']), dict(state='', doc=doc, newer=[]))
        self.assertIn('does not draw pages', self.rpc(t, 'page', doc=doc, page=1))
        self.rpc(t, 'remove', doc=doc); self.assertEqual(self.rpc(t, 'cited', sha256=source['sha256']), dict(state='removed', doc=None, newer=[]))
        t.end()

    def test_the_next_question_gets_passages_of_its_own(self):
        """The old ones with their numbers would only be mixed up with the new ones, and there is little room."""
        t = self.by_mac(); self.on(t); self.says('Under the blue pot [1].')
        self.ask(t, 'Where is the key to the boathouse?'); t.done()
        self.says('On 30 June 2027 [1].'); self.ask(t, 'when does the lease end'); t.done()
        self.assertEqual([m['content'] for m in StandIn.asked[-1][1:3]], ['Where is the key to the boathouse?', 'Under the blue pot.']); self.assertEqual(StandIn.asked[-1][-1]['content'].count('[1] '), 1)
        self.ask(t, knowledge.AGAIN + ' Do not repeat what you already wrote.'); t.done()
        self.assertIn('[1] Lease.pdf, page 2', StandIn.asked[-1][-1]['content'], 'going on, it has the same passages')
        t.end(); self.assertIn(knowledge.OURS.strip(), self.saved('extract')[0][0], 'kept, as on the Mac')

    def test_nothing_found_asks_no_model(self):
        t = self.talk(); self.on(t); self.ask(t, 'Where is the key?'); row = t.done()
        self.assertIn('Knowledge has no documents yet', row[2]); self.assertNotIn('model', json.loads(row[8] or '{}')); t.end()
        t = self.by_mac(); self.ask(t, 'nowhere-to-be-found'); row = t.done()
        self.assertIn('Nothing was found in your documents', row[2]); self.assertIn('On Windows, Knowledge searches by words only.', row[2]); self.assertNotIn('Mac', row[2])
        self.assertEqual((StandIn.asked, StandIn.loads), ([], 0)); t.end()

    def test_a_copy_that_was_changed_is_not_used(self):
        t = self.by_mac(); self.on(t)
        with contextlib.closing(sqlite3.connect('knowledge/knowledge.db')) as db: name, id = db.execute("select stored,id from docs where name='Letter.docx'").fetchone()
        p = pathlib.Path('knowledge/originals', name); os.chmod(p, 0o600); p.write_bytes(b'x')
        self.ask(t, 'blue pot'); self.assertIn('Not used: “Letter.docx”, because its copy in DENBOX is changed', t.done()[2]); self.assertEqual(StandIn.asked, [])
        self.assertIn('is changed. Add the file again.', t.do(action='knowledge', op='open', id=3, doc=id)[0]['dev']['error'])
        os.chmod(p, 0o400); done = self.add(t, ('Letter.docx', given()['Letter.docx'])); self.assertEqual((done['added'], done['failed']), (['Letter.docx'], []))
        self.ask(t, 'blue pot'); t.done(); self.assertIn('blue pot', StandIn.asked[-1][-1]['content']); t.end()

    def test_what_was_saved_into_our_copy_is_kept(self):
        """Adding the same file again leaves our copy read-only, and a copy that a person has changed is put aside before the file is copied again."""
        t = self.talk(); raw = b'The tide turns at noon.'
        copy = lambda: next(pathlib.Path('knowledge/originals').iterdir())
        self.add(t, ('tide.txt', raw)); self.add(t, ('tide.txt', raw))
        self.assertEqual(os.stat(copy()).st_mode & 0o222, 0)
        os.chmod(copy(), 0o600); copy().write_bytes(raw + b' My own note.')
        done = self.add(t, ('tide.txt', raw))
        self.assertEqual((done['added'], done['failed'], copy().read_bytes(), os.stat(copy()).st_mode & 0o222), (['tide.txt'], [], raw, 0))
        self.assertEqual([p.read_bytes() for p in pathlib.Path('knowledge/aside').iterdir()], [raw + b' My own note.'])
        self.assertTrue(self.rpc(t, 'search', text='tide')); t.end()

    def test_read_the_file_again(self):
        """A backup of the Mac app can bring a document of which a page was not read. It is read once more, from our copy, under its own name."""
        t = self.talk(); self.add(t, ('mixed.pdf', (made.SAMPLES / 'mixed.pdf').read_bytes()))
        with contextlib.closing(sqlite3.connect('knowledge/knowledge.db')) as db:
            db.execute("update docs set note='macOS could not read page 2 just now'"); db.commit(); doc, = db.execute('select id from docs').fetchone()
        d, = self.rpc(t, 'view')['docs']
        self.assertEqual((d['again'], d['note'].endswith('Choose Read the file again in a few minutes.')), (True, True), d['note'])
        first = t.do(action='knowledge', op='again', id=4, doc=doc)[0]['dev']; self.assertIn('ok', first, first)
        done = t.until(lambda p: 'view' in p.get('knowledge', {}))['knowledge']
        d, = done['view']['docs']
        self.assertEqual((done['added'], done['failed'], d['name'], d['again']), (['mixed.pdf'], [], 'mixed.pdf', False)); self.assertIn('OCR', d['note'])
        copy, = pathlib.Path('knowledge/originals').iterdir(); self.assertEqual(os.stat(copy).st_mode & 0o222, 0); t.end()

    def test_documents_without_their_list_are_kept(self):
        """The list is gone or empty, on a damaged disk or in a backup that was made without it. A copy that no list names is otherwise a leftover and is deleted."""
        top = pathlib.Path('knowledge')
        for how, look in (('empty', 'view'), ('no rows', 'view'), ('no rows', 'add'), ('no table', 'view'), ('gone', 'add'), ('gone', 'view')):
            with self.subTest(how=how, look=look):
                t = self.by_mac(); there = {p.name: p.read_bytes() for p in (top / 'originals').iterdir()}; self.assertGreater(len(there), 5)
                if how == 'no rows':
                    with contextlib.closing(sqlite3.connect(top / 'knowledge.db')) as db: db.execute('delete from docs'); db.commit()
                else: [p.unlink() for p in top.glob('knowledge.db*')]
                if how == 'no table':
                    with contextlib.closing(sqlite3.connect(top / 'knowledge.db')) as db: db.execute('create table settings(k text primary key, v blob)'); db.commit()
                if how == 'empty': (top / 'knowledge.db').write_bytes(b'')
                if look == 'add': told = t.do(action='knowledgeAdd', id=8, paths=self.put(('new.txt', b'A new one'))); done = t.until(lambda p: 'view' in p.get('knowledge', {}))['knowledge']; self.assertEqual((done['added'], done['failed']), (['new.txt'], []))
                else: told = t.do(action='knowledge', op='view', id=7)
                kept = [p for p in top.iterdir() if p.name.startswith('aside-')]
                self.assertEqual({p.name: p.read_bytes() for p in kept[0].iterdir()}, there)
                if look == 'view': self.assertIn(kept[0].name, told[-1]['notice']); self.assertNotIn('notice', t.do(action='knowledge', op='view', id=7)[-1])
                t.end(); shutil.rmtree(top, onexc=lambda again, path, _: (os.chmod(path, 0o600), again(path)))   # Windows deletes no file that may only be read, and an added copy is one

    def test_a_look_while_the_first_document_is_added(self):
        """Its copy is there before the list has it. That is no lost list, so the copy stays where it is."""
        t = self.talk(); there, go, real = threading.Event(), threading.Event(), knowledge.mac.add; copy = pathlib.Path('knowledge/originals/new.txt')
        def add(*a): copy.write_bytes(b'x'); there.set(); go.wait(30); copy.unlink(); return real(*a)
        with unittest.mock.patch.object(knowledge.mac, 'add', add):
            try:
                t.do(action='knowledgeAdd', id=8, paths=self.put(('one.txt', b'The first one'))); self.assertTrue(there.wait(30))
                pages = t.do(action='knowledge', op='view', id=7); self.assertEqual((copy.exists(), [p for p in pages if 'notice' in p], pages[-1]['dev']['ok']['adding']), (True, [], True))
            finally: go.set()
            self.assertEqual(t.until(lambda p: 'view' in p.get('knowledge', {}))['knowledge']['added'], ['one.txt'])
        t.end()

    def test_the_last_document_is_removed(self):
        """Its copy could not go to the Recycle Bin. That is no lost list: the person wanted it gone."""
        t = self.talk(); done = self.add(t, ('one.txt', b'The only one'))
        with unittest.mock.patch.object(backup, 'recycle', return_value=False): page = t.do(action='knowledge', op='remove', id=7, doc=done['view']['docs'][0]['id'])
        self.assertEqual((page[-1]['dev']['ok']['docs'], [str(p) for p in pathlib.Path('knowledge').rglob('*.txt')], [p for p in page if 'notice' in p]), ([], [], [])); t.end()

    @contextlib.contextmanager
    def held(self, name):
        """As while Word or Acrobat has that file open on Windows: it is neither moved to the Recycle Bin nor deleted."""
        real, move = pathlib.Path.unlink, os.replace
        def unlink(path, *a, **more):
            if path.name == name: raise PermissionError(13, 'in use')
            return real(path, *a, **more)
        def replace(path, *a, **more):
            if pathlib.Path(path).name == name: raise PermissionError(13, 'in use')
            return move(path, *a, **more)
        with unittest.mock.patch.object(pathlib.Path, 'unlink', unlink), unittest.mock.patch.object(os, 'replace', replace), unittest.mock.patch.object(backup, 'recycle', return_value=False): yield

    def test_a_document_that_another_program_holds_open(self):
        t = self.talk(); done = self.add(t, ('one.txt', b'The only kettle'), ('two.txt', b'The second'))
        ids = {d['name']: d['id'] for d in done['view']['docs']}
        copy, = (p for p in pathlib.Path('knowledge/originals').iterdir() if p.read_bytes() == b'The only kettle')
        with self.held(copy.name):
            self.assertIn('Close this document', self.rpc(t, 'remove', doc=ids['one.txt']))
            self.assertEqual(sorted(d['name'] for d in self.rpc(t, 'view')['docs']), ['one.txt', 'two.txt'])
            self.assertTrue(self.rpc(t, 'search', text='kettle'))
        self.assertEqual([d['name'] for d in self.rpc(t, 'remove', doc=ids['one.txt'])['docs']], ['two.txt'])
        self.assertFalse(copy.exists()); t.end()

    def test_a_leftover_that_another_program_holds_open(self):
        """A copy that belongs to no document and cannot be deleted yet is no reason to show nothing."""
        t = self.talk(); self.add(t, ('one.txt', b'The only kettle'))
        left = pathlib.Path('knowledge/originals') / ('0' * 24 + '.txt'); left.write_bytes(b'left over')
        with self.held(left.name): self.assertEqual([d['name'] for d in self.rpc(t, 'view')['docs']], ['one.txt'])
        self.rpc(t, 'view'); self.assertFalse(left.exists()); t.end()

    def test_a_file_that_is_not_in_the_list_is_set_aside_and_said(self):
        t = self.talk(); self.add(t, ('one.txt', b'The first')); pathlib.Path('knowledge/originals/99.txt').write_bytes(b'found')
        page = t.do(action='knowledge', op='view', id=7)
        self.assertEqual(([p['notice'] for p in page[:-1]], page[-1]['dev']['ok']['docs'][0]['name']), ([knowledge.STRAYS], 'one.txt'))
        self.assertEqual([p.read_bytes() for p in pathlib.Path('knowledge').rglob('99.txt')], [b'found']); self.assertFalse(pathlib.Path('knowledge/originals/99.txt').exists())
        self.assertEqual(len(t.do(action='knowledge', op='view', id=7)), 1); t.end()

    def test_an_assistant_lets_go_of_a_document_it_was_never_given(self):
        """Mac versions before 0.17.0 gave the number of a removed document to the next one, and a backup of such a history can be restored here."""
        t = self.talk(); self.add(t, ('lease.txt', b'The rent starts in May.'), ('other.txt', b'Oars.')); t.end()
        with contextlib.closing(sqlite3.connect('knowledge/knowledge.db')) as db, db:
            ids = dict(db.execute('select name,id from docs')); db.execute("delete from settings where k='docs.seen'")   # no old version knows this note
            db.execute('update docs set added=1000 where id=?', (ids['lease.txt'],)); db.execute('update docs set added=3000 where id=?', (ids['other.txt'],))
        with contextlib.closing(sqlite3.connect('history.db')) as db, db:
            db.execute('insert into assistants(name,docs,updated) values(?,?,?)', ('Lease', json.dumps([ids['lease.txt'], ids['other.txt']]), 2000))   # saved before the second one was added
        self.talk().end()
        with contextlib.closing(sqlite3.connect('history.db')) as db: kept, gone = json.loads(db.execute("select docs from assistants where name='Lease'").fetchone()[0])
        self.assertEqual(kept, ids['lease.txt']); self.assertNotIn(gone, ids.values())
        t = self.talk(); self.add(t, ('new.txt', b'A new one')); self.assertNotIn(gone, [d['id'] for d in self.rpc(t, 'view')['docs']]); t.end()

    def test_a_number_that_leaves_no_room_for_the_next_document(self):
        t = self.by_mac()
        with contextlib.closing(sqlite3.connect('knowledge/knowledge.db')) as db: db.execute("insert or replace into settings(k,v) values('lastdoc',?)", (2 ** 63 - 1,)); db.commit()
        done = self.add(t, ('new.txt', b'A new one')); self.assertEqual((done['added'], done['failed']), (['new.txt'], [])); self.assertLess(max(d['id'] for d in done['view']['docs']), 1000); t.end()

    def test_what_is_left_of_a_document_does_not_fall_to_the_next(self):
        """Passages whose document is not in the list, and an assistant that still names it."""
        t = self.by_mac()
        with contextlib.closing(sqlite3.connect('knowledge/knowledge.db')) as db:
            top, = db.execute('select max(id) from docs').fetchone(); names = [c[1] for c in db.execute('pragma table_info(chunks)') if c[1] not in ('id', 'doc')]
            for n in range(1, 4): db.execute(f"insert into chunks(doc,{','.join(names)}) select ?,{','.join(names)} from chunks where doc=? limit 1", (top + n, top))
            db.execute("delete from settings where k='lastdoc'"); db.commit(); before, = db.execute('select count(*) from chunks').fetchone()
        with contextlib.closing(sqlite3.connect('history.db')) as db: db.execute('insert into assistants(name,docs) values(?,?)', ('Lease', json.dumps([top + 5]))); db.commit()
        done = self.add(t, ('new.txt', b'A new one')); self.assertEqual((done['added'], done['failed']), (['new.txt'], [])); new, = [d for d in done['view']['docs'] if d['name'] == 'new.txt']
        self.assertGreater(new['id'], top + 5)
        with contextlib.closing(sqlite3.connect('knowledge/knowledge.db')) as db: self.assertEqual((db.execute('select count(*) from chunks where doc=?', (new['id'],)).fetchone(), db.execute('select count(*) from chunks').fetchone()), ((1,), (before + 1,)))
        t.end()

    def test_little_room(self):
        """The passages that fit least go first, and what the answer cites is what the model got."""
        t = self.by_mac(); self.on(t)
        def words(this, q, messages, limit, think):
            if len(messages[-1]['content']) > 1500: raise base.engine.TooLong('too long')
            StandIn.asked.append(json.loads(json.dumps(messages))); yield base.engine.Step('Seen near buoys [1] [6].', False, 1, 20.0, 5)
        with unittest.mock.patch.object(StandIn, 'words', words): self.ask(t, 'Heron'); answer = t.done()[2]
        n = StandIn.asked[-1][-1]['content'].count('\nLine ') and max(k for k in range(1, 7) if f'[{k}] ' in StandIn.asked[-1][-1]['content'])
        self.assertLess(n, 6); self.assertIn('[6] does not refer to a passage that was given', answer); self.assertIn('- [1] log.txt', answer); t.end()

    def test_with_an_attached_file(self):
        t = self.by_mac(); self.on(t)
        def send(q):
            token = t.do(action='stage', tokens=[], paths=self.put(('note.txt', b'The spare key hangs in the kitchen.')))[0]['preparing'][0][0]; card = t.until(lambda p: p.get('prepared') == token)['id']
            t.do(action='ask', q=q, room=self.room, files=[card]); t.done(); return base.told(StandIn.asked[-1]), StandIn.asked[-1][-1]
        about, asked = send('Where is the key to the boathouse?')
        for want in ('kitchen', 'blue pot', '[1] Letter.docx'): self.assertIn(want, asked['content'])
        self.assertIn(knowledge.WITH_FILES, about)
        about, asked = send('nowhere-to-be-found'); self.assertIn('kitchen', asked['content']); self.assertNotIn(knowledge.mac.RULE, about); t.end()

        self.assertIn(knowledge.ONLY_FILES, about)

    def test_a_right_answer_from_a_file_gets_no_remark(self):
        found, file = [dict(doc=1, sha256='a', n=1, name='tax.txt', ext='.txt', page=1, text='The tax is 412.30 euros.', gaps=(), pictured=())], '[Attachment 1: invoice.txt] The total is 1,284.50 euros, "payable by the ninth of January".'
        for answer in ('The invoice says 1,284.50 euros.', 'It is "payable by the ninth of January".'): self.assertEqual(knowledge.finished(answer, found, {}, file)[0], answer)
        got = knowledge.finished('The total is 99,000 euros and the tax 412.30 euros [1].', found, {}, file)[0]
        self.assertIn('Not found in the cited passages: 99,000.', got); self.assertIn('- [1] tax.txt', got)
        self.assertIn('This answer cites no passage.', knowledge.finished('It is 1,284.50 euros.', found, {})[0])

    def test_other_ways_to_name_two_sources(self):
        found = [dict(doc=1, sha256='a', n=1, name=f'{n}.txt', ext='.txt', page=1, text=f'{t} lamps', gaps=(), pictured=()) for n, t in zip('abc', (40, 50, 60))]
        for said in ('[1, 3]', '[1,3]', '[1; 3]', '[1][3]', r'\[1\] \[3\]', '[1 and 3]'):
            got = knowledge.finished(f'There are 40 or 60 lamps {said}.', found, {})[0]
            self.assertTrue(got.endswith('**Sources**\n\n- [1] a.txt, passage 1\n- [3] c.txt, passage 1'), got); self.assertNotIn(', 3]', got)
        self.assertIn('- [2] b.txt', knowledge.finished('Lamps [1-3].', found, {})[0])
        self.assertNotIn('Not found', knowledge.finished('1. 40 lamps [1]\n2. 60 lamps [3]\n- 3) 50 lamps [2]', found, {})[0])
        self.assertIn('Not found in the cited passages: 70.', knowledge.finished('1. 70 lamps [1, 3]', found, {})[0])
        self.assertIn('between [0, 1]', knowledge.finished('between [0, 1] [1]', found, {})[0])

    def test_every_passage_of_a_table_has_its_first_row(self):
        t = self.talk(); self.on(t)
        rows = ''.join(f'\nTenant number {n},800,,{n}' for n in range(80))
        self.add(t, ('rent.csv', f'Tenant,January,February,March{rows}'.encode()))
        t.do(action='ask', q='What did tenant number 77 pay?', room=self.room, files=[]); t.done()
        passages = [p.split('\n')[1:] for p in re.split(r'\n\n(?=\[\d\] )', StandIn.asked[-1][-1]['content'])[1:]]
        self.assertTrue(passages)
        for p in passages: self.assertEqual(p[0], 'Tenant,January,February,March')
        self.assertIn('Tenant number 77,800,,77', StandIn.asked[-1][-1]['content']); t.end()

    # ---- only what belongs together

    def test_the_number_of_a_removed_document_is_not_given_again(self):
        """An assistant knows its documents by their numbers, so it would answer from a file that it was never given."""
        t = self.talk(); self.add(t, ('lease.txt', b'The rent starts in May.'), ('other.txt', b'Oars.'))
        ids = {d['name']: d['id'] for d in self.rpc(t, 'view')['docs']}
        page = t.do(action='assistantSave', name='Lease', instructions='', docs=[ids['other.txt']]); self.assertTrue(page)
        self.rpc(t, 'remove', doc=ids['other.txt']); t.end(); t = self.talk()
        self.add(t, ('letter.txt', b'The doctor writes that it starts in May.'))
        new = {d['name']: d['id'] for d in self.rpc(t, 'view')['docs']}
        self.assertGreater(new['letter.txt'], ids['other.txt'])
        self.assertEqual([r['name'] for r in self.rpc(t, 'search', text='doctor')], ['letter.txt'])
        self.rpc(t, 'remove', doc=new['letter.txt']); self.assertEqual(self.rpc(t, 'search', text='doctor'), []); t.end()

    def test_an_assistant_has_only_its_documents(self):
        t = self.by_mac(); ids = {d['name']: d['id'] for d in self.rpc(t, 'view')['docs']}
        t.do(action='assistantSave', id=0, name='Letters', instructions='', docs=[ids['Letter.docx']])
        helper = t.do(action='load')[0]['assistants'][-1][0]
        t.do(action='new', assistant=helper); self.room = t.do(action='load')[0]['current']
        self.ask(t, 'Where is the key to the boathouse?'); t.done(); asked = StandIn.asked[-1][-1]['content']
        self.assertIn('Letter.docx', asked); self.assertNotIn('Lease.pdf', asked)
        n = len(StandIn.asked); self.ask(t, 'rent'); self.assertIn('Nothing was found in this assistant\'s documents', t.done()[2]); self.assertEqual(len(StandIn.asked), n)
        self.rpc(t, 'remove', doc=ids['Letter.docx']); self.ask(t, 'key'); self.assertIn('are no longer in Knowledge', t.done()[2]); self.assertEqual(len(StandIn.asked), n)
        t.end(); self.assertEqual(len(self.trash), 1)

    def test_a_removed_document_is_gone(self):
        t = self.by_mac(); id = next(d['id'] for d in self.rpc(t, 'view')['docs'] if d['name'] == 'Letter.docx')
        self.assertNotIn('Letter.docx', [d['name'] for d in self.rpc(t, 'remove', doc=id)['docs']]); self.assertEqual(self.rpc(t, 'search', text='blue pot'), [])
        self.assertIn('no longer in Knowledge', self.rpc(t, 'open', doc=id)); t.end()
        for p in pathlib.Path('knowledge').glob('knowledge.db*'): self.assertNotIn(b'blue pot', p.read_bytes(), 'not even in what is free in the file')

    def test_names_from_a_foreign_backup_lead_nowhere(self):
        t = self.by_mac(); t.end(); outside = pathlib.Path('outside.txt'); outside.write_text('mine')
        with contextlib.closing(sqlite3.connect('knowledge/knowledge.db')) as db:
            for n, name in ((1, '../../outside.txt'), (2, str(outside.resolve())), (3, 'a.exe')): db.execute('update docs set stored=?,bytes=4,sha256=? where id=?', (name, knowledge.mac.sha256(outside)[:-1] + str(n), n))
            db.execute('update docs set sha256=? where id=1', (knowledge.mac.sha256(outside),)); db.commit()
        t = self.talk()
        for n in (1, 2, 3):
            page, = t.do(action='knowledge', op='open', id=3, doc=n); self.assertIn('is missing', page['dev']['error'])
            self.rpc(t, 'remove', doc=n)
        self.assertEqual((outside.read_text(), self.trash), ('mine', [])); t.end()

    def test_a_damaged_library_is_said_and_kept(self):
        os.makedirs('knowledge'); pathlib.Path('knowledge/knowledge.db').write_bytes(b'no database ' * 500)
        opened, real = [], sqlite3.connect
        class Seen(sqlite3.Connection): pass
        def connect(path, *more, **by_name):
            if not str(path).endswith('knowledge.db'): return real(path, *more, **by_name)
            db = real(path, *more, factory=Seen, **by_name); opened.append(weakref.ref(db)); return db
        p = unittest.mock.patch.object(sqlite3, 'connect', connect); p.start(); self.addCleanup(p.stop)
        t = self.talk(); self.on(t); self.assertEqual(self.rpc(t, 'view'), knowledge.BROKEN); self.ask(t, 'key'); self.assertIn(knowledge.BROKEN, t.done()[2]); self.assertEqual(StandIn.asked, [])
        self.assertEqual({db() for db in opened}, {None}, 'none is open any more, or a restore could not move it on Windows')
        t.end(); self.assertTrue(pathlib.Path('knowledge/knowledge.db').read_bytes().startswith(b'no database'))

    def test_a_temporary_chat_leaves_no_question(self):
        t = self.by_mac(); self.on(t); t.do(action='new', temp=True); self.room = t.do(action='load')[0]['current']
        self.says('Under the blue pot [1].'); self.ask(t, 'Where is the key to the boathouse?'); page = t.done(); self.assertIn('- [1] Letter.docx', page[2])
        self.assertIn('blue pot', json.loads(page[8])['sources'][0]['text'])
        for held in self.saved('question,extract,response,partial,stats'): self.assertNotIn('boathouse', str(held)); self.assertNotIn('blue pot', str(held)); self.assertNotIn('Letter.docx', str(held))
        t.end()


class Elsewhere(Documents):
    """Nothing of Knowledge reaches another program, whoever chooses it. The other program is a stand-in."""
    def refused(self, t, **more):
        before = len(StandIn.asked), self.saved()
        *_, back = t.do(**dict(action='ask', q='Where is the key?', room=self.room, files=[]) | more); self.assertEqual((back.get('keep'), (len(StandIn.asked), self.saved())), (more.get('q', 'Where is the key?'), before), back); return back['notice']

    def test_no_other_program(self):
        chats.Documents.elsewhere(self); t = self.by_mac(); away = t.do(action='models', op='list', id=1)[0]['dev']['ok']['active']['key']
        self.on(t)
        for more in ({}, dict(model=away), dict(model=away, shown=away), dict(model='')): self.assertEqual(self.refused(t, **more), answers.KNOWLEDGE)
        for scope in ('Haus', ''):
            t.do(action='update', id=self.room, key='project', value='Haus')
            with contextlib.closing(sqlite3.connect('history.db')) as db:
                db.execute('create table if not exists routes(scope text,task text,key text,name text,primary key(scope,task))'); db.execute('delete from routes'); db.execute("insert into routes values(?,'chat',?,'m')", (scope, away)); db.commit()
            self.assertEqual(self.refused(t), answers.KNOWLEDGE)
        t.do(action='pref', key='knowledge', value='0'); ids = [d['id'] for d in self.rpc(t, 'view')['docs']]
        t.do(action='assistantSave', id=0, name='Letters', instructions='', docs=ids[:1]); t.do(action='new', assistant=t.do(action='load')[0]['assistants'][-1][0]); self.room = t.do(action='load')[0]['current']
        self.assertEqual(self.refused(t), answers.KNOWLEDGE); t.end()

    def test_what_was_answered_stays_here(self):
        """With Knowledge switched off again, and also after nothing was found: the chat, a copy, a branch and an edited question do not go out."""
        t = self.by_mac(); self.on(t); self.ask(t, 'nowhere-to-be-found'); t.done(); self.ask(t, 'Where is the key to the boathouse?'); row = t.done(); t.do(action='pref', key='knowledge', value='0'); t.end()
        chats.Documents.elsewhere(self); t = self.talk(); first = self.room
        rooms = [first, t.do(action='branch', id=row[0])[0]['current'], *(t.do(action='select', id=first), t.do(action='duplicate', id=first)[0]['current'])[1:]]
        self.assertEqual(len(set(rooms)), 3)
        for self.room in rooms:
            rows = (t.do(action='select', id=self.room) or t.do(action='load'))[0]['rows']   # the open chat is not opened again
            for more in ({}, *(m for r in rows[-1:] for m in (dict(q='x', replace=r[0]), dict(q='x', replace=r[0], edit=1)))): self.refused(t, **more)
        t.end()

    def test_a_document_added_and_removed_again(self):
        """A file is attached, added to Knowledge, removed there, and its message is deleted."""
        t = self.talk(); note = ('note.txt', b'The spare key hangs in the kitchen.')
        token = t.do(action='stage', tokens=[], paths=self.put(note))[0]['preparing'][0][0]; card = t.until(lambda p: p.get('prepared') == token)['id']
        t.do(action='ask', q='Where is the key?', room=self.room, files=[card]); first = t.done()[0]
        self.ask(t, 'Say it again.'); t.done()
        self.add(t, note); doc, = self.rpc(t, 'view')['docs']; self.assertEqual(self.rpc(t, 'remove', doc=doc['id'])['docs'], [])
        t.do(action='deleteMessage', id=first); t.end()
        self.assertEqual(len(self.saved()), 1, 'only the later message is left')
        chats.Documents.elsewhere(self); t = self.talk(); t.do(action='select', id=self.room)
        self.assertIn('Knowledge', self.refused(t)); t.end()

    def test_the_requests_about_whole_legal_cases_are_refused(self):
        """The page of the Mac app 0.18.1 has them. Here there is no legal case to open or delete, and nothing is changed."""
        t = self.talk(); os.makedirs('cases', exist_ok=True); kept = pathlib.Path('cases/cases.db'); kept.write_bytes(b'a case that a restore brought')
        for op in ('casehas', 'casedelete'): self.assertEqual(self.rpc(t, op, name='Muster'), 'Unknown request')
        t.end(); self.assertEqual(kept.read_bytes(), b'a case that a restore brought')

    def test_a_legal_case_finds_nothing_in_knowledge(self):
        """And Knowledge nothing in it: a case is not answered at all, also while Knowledge is on."""
        with zipfile.ZipFile(chats.ZIP) as z: z.extractall('.', [n for n in z.namelist() if n != 'manifest.json'])
        t = self.by_mac(); self.room = chats.IDS['case']; t.do(action='select', id=self.room); self.on(t)
        self.assertIn('Legal cases are not available', self.refused(t, q='blue pot')); self.assertEqual(self.rpc(t, 'search', text='Widersprüche'), []); t.end()


for name in [n for n in dir(base.Answers) if n.startswith('test_')]: setattr(Documents, name, None)   # they run in their own file
for name in [n for n in vars(Documents) if n.startswith('test_')]: setattr(Elsewhere, name, None)


class Marks(unittest.TestCase):
    def test_the_window_shows_what_can_be_added(self):
        host = (HERE.parent / 'host' / 'MainWindow.cs').read_text('utf-8')
        self.assertIn('"Documents and pictures|' + ';'.join('*' + e for e in knowledge.mac.TYPES) + '"', host)
        self.assertIn('@"\\A' + knowledge.STORED.pattern + '\\z"', host, 'the host opens the same names')

    def test_every_kind_has_its_copy(self):
        for e in knowledge.mac.TYPES: self.assertTrue(knowledge.STORED.fullmatch('0' * 24 + e), e)
        self.assertLessEqual(set(knowledge.mac.TYPES), files.KNOWN)

    @unittest.skipUnless(sys.platform == 'win32', 'the mark is a thing of Windows')
    def test_the_mark_of_the_internet_comes_along(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            a, b = os.path.join(folder, 'a.txt'), os.path.join(folder, 'b.txt')
            for p in (a, b): pathlib.Path(p).write_text('x')
            self.assertFalse(knowledge.foreign(a))
            with open(a + ':Zone.Identifier', 'w') as f: f.write('[ZoneTransfer]\nZoneId=3\nHostUrl=https://made.up/\n')
            self.assertTrue(knowledge.foreign(a)); os.chmod(b, 0o400)
            knowledge.Shelf(None).mark(b); self.assertTrue(knowledge.foreign(b)); self.assertRaises(PermissionError, open, b, 'w'); os.chmod(b, 0o600)


if __name__ == '__main__': unittest.main()
