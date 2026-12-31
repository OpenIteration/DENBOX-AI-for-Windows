"""Chats, branches, versions, search, projects, assistants, prompts and notes, through the real loop of the service. The reference is a made-up history written by the
code of the Mac app, with what that app says about it (chats_by_mac.py). A stand-in speaks for the model."""
import contextlib, json, os, pathlib, sqlite3, unittest, unittest.mock, zipfile

import test_answers, test_backup
from test_answers import StandIn
import answers, backends, backup, door, download, places, servers, spare

HERE = pathlib.Path(__file__).resolve().parent
MAC, ZIP = json.loads((HERE / 'chats_by_mac.json').read_text('utf-8')), HERE / 'chats_by_mac.zip'
IDS = MAC['ids']
OWN = ('current', 'lastturn', 'local.seen', 'last.rooms', 'last.assistants', 'last.schedules')   # settings that only say where the app was, and which numbers were given out


class Chats(test_answers.Answers):
    def setUp(self):
        super().setUp()
        before = [(m, n, getattr(m, n)) for m, n in ((places, 'allowed'), (places, 'held'), (places, 'place'), (backup, 'recycle'))]
        self.addCleanup(lambda: [setattr(*b) for b in before])
        exec(test_backup.STAND_INS, dict(places=places, backup=backup))

    def by_mac(self):
        """The data folder of the Mac app on this PC, and the service on it."""
        with zipfile.ZipFile(ZIP) as z: z.extractall('.', [n for n in z.namelist() if n != 'manifest.json'])
        return self.talk()

    def go(self, t, name): self.room = IDS[name]; return t.do(action='select', id=self.room)[0]
    def again(self, t): t.end(); return self.talk()

    def written(self, t, **x):
        """What a file would hold that the person saves."""
        kept = []
        with unittest.mock.patch.object(places, 'write', lambda path, data, picked: kept.append(data)): self.assertTrue(t.do(path='C:\\x', **x))
        return kept[0].decode()

    def restored(self, t, path):
        t.do(action='backupRestore', path=str(path)); check = t.until(lambda p: 'restoreCheck' in p)['restoreCheck']
        self.assertEqual(t.do(action='restoreConfirm'), [dict(reopen=True)]); t.do(action='load')
        return check


# Only what is said here is tested here; the tests of Answers run in their own file.
for name in [n for n in dir(test_answers.Answers) if n.startswith('test_')]: setattr(Chats, name, None)


class Reference(Chats):
    """What the Mac says about its history is what Windows says about it."""
    def says(self, t):
        do, rooms = lambda a, **x: t.do(action=a, **x)[0], {}
        for name, id in IDS.items():
            if name not in MAC['rooms']: self.assertEqual(t.do(action='select', id=id), [], name); continue
            p = whole = do('select', id=id)
            while whole['more']: whole = do('more')
            rooms[name] = dict({k: p[k] for k in ('current', 'parent', 'branches', 'rows', 'votes', 'more')}, all=[r[0] for r in whole['rows']], versions=[do('versions', id=r[0])['versions'] for r in p['rows'] if r[6] > 1],
                               markdown=self.written(t, action='exportChat', id=id), html=self.written(t, action='exportChat', id=id, format='html'))
        p = do('select', id=IDS['garden']); self.assertEqual(p['prefs'].get('knowledge', '0'), '0')
        return dict(rooms=rooms, list=p['rooms'], assistants=p['assistants'], prefs={k: v for k, v in p['prefs'].items() if k not in OWN}, prompts=do('prompts')['prompts'],
                    history=[do('promptHistory', id=n)['promptHistory'] for n in (1, 2)], memory=[r[:4] for r in do('memory')['memory'] if r[4:] == [0]], export=json.loads(self.written(t, action='exportChats')), library=[f[:6] for f in do('library')['library']],
                    found={k: do('find', term=k.split('|')[0], archive=k.endswith('True')) for k in MAC['found']})

    def same(self, t, restored=False):
        """After a restore, one thing is not the same, on purpose: nothing says any more where the messages came from, so an export does not claim it (door.checked)."""
        got = self.says(t)
        for part, want in MAC.items():
            if part in ('about', 'ids'): continue
            if part == 'export' and restored: want = want | dict(chats=[{k: v for k, v in c.items() if k != 'known' or not c['messages']} for c in want['chats']])
            if part != 'rooms': self.assertEqual(got[part], want, part); continue
            self.assertEqual(got['rooms'].keys(), want.keys())
            for name, room in want.items(): self.assertEqual(got['rooms'][name], {k: v for k, v in room.items() if k in got['rooms'][name]}, name)

    def test_the_same_and_again_after_a_new_start(self):
        t = self.by_mac(); self.same(t)
        self.same(self.again(t))

    def test_after_a_backup_and_a_restore(self):
        """There, removed, and back; and the Mac's own backup into an app that is new."""
        t = self.by_mac(); mine = self.home.parent / (self.home.name + ' mine.zip'); self.addCleanup(mine.unlink)
        t.do(action='backupMake', path=str(mine)); t.until(lambda p: 'Saved a backup' in p.get('notice', ''))
        t.do(action='trashAll'); t.do(action='emptyTrash'); t.do(action='memoryClear'); t.do(action='assistantDelete', id=1); t.do(action='promptDelete', id=1)
        self.assertEqual(self.restored(t, mine)['chats'], len(IDS) + 1); self.same(t, True)
        self.same(self.again(t), True)

    def test_the_backup_of_the_mac(self):
        t = self.talk(); self.restored(t, ZIP); self.same(t, True); self.same(self.again(t), True)

    def test_what_the_model_is_told(self):
        """The instructions, the notes and the messages before are those that the Mac gives its model."""
        t = self.by_mac()
        for name, room in MAC['rooms'].items():
            if name in ('documents', 'knowledge', 'case', 'once') or room['more']: continue
            with self.subTest(name):
                self.go(t, name); self.ask(t, 'And now?'); t.done()
                about, *talk = StandIn.asked[-1]
                self.assertEqual([m['content'] for m in talk], [w for q, a, _ in room['past'] for w in (q, a)] + ['And now?'])
                self.assertEqual([l[2:] for l in about['content'].split('\n') if l.startswith('- ')], room['notes'])
                wish = next(r[5] for r in MAC['list'] if r[0] == IDS[name]); self.assertIn(wish, about['content'])
                helper = room['assistant']; self.assertEqual(f'You are the assistant named “{helper["name"]}”' in about['content'] and helper['instructions'] in about['content'] if helper else 'the assistant named' in about['content'], bool(helper))


class Work(Chats):
    """What a person does with chats, on the history of the Mac."""
    def test_an_earlier_message_goes_on_in_a_branch(self):
        """Asked again or edited, it leaves the chat it came from as it was, also after a new start."""
        t = self.by_mac(); before = self.go(t, 'garden'); first = before['rows'][0]
        for q, more in ((first[1], {}), ('Und auf dem Balkon?', dict(edit=1))):
            self.go(t, 'garden'); row = self.ask(t, q, replace=first[0], **more); said = t.done(); page = t.do(action='load')[0]
            self.assertEqual((page['parent'], said[1], said[2].split(answers.INSTEAD)[0], len(page['rows'])), (IDS['garden'], q, f'You said {q}. And more.', 1)); self.assertNotEqual(page['current'], IDS['garden'])
            self.assertEqual([m['content'] for m in StandIn.asked[-1][1:]], [q], 'nothing that came later is told')
            after = self.go(t, 'garden'); self.assertEqual(after['rows'], before['rows']); self.assertIn(page['current'], after['branches'])
        links = after['branches']; t = self.again(t); self.assertEqual((self.go(t, 'garden')['branches'], len(links)), (links, 5))

    def test_the_last_message_gets_a_version(self):
        t = self.by_mac(); last = self.go(t, 'garden')['rows'][-1]; self.assertEqual(last[5:7], [2, 3])
        self.ask(t, last[1], replace=last[0]); new = t.done(); self.assertEqual(new[4:7], [last[4], 4, 4])
        self.assertEqual([m['content'] for m in StandIn.asked[-1][1:]], [*MAC['rooms']['garden']['past'][0][:2], last[1]], 'the answer that is replaced is not told')
        got = t.do(action='versions', id=new[0])[0]['versions']['answers']; self.assertEqual([a[1] for a in got][:3], ['Das ist die erste Fassung.', last[2], 'Das ist die dritte Fassung.']); self.assertEqual([a[2]['model'] for a in got][:2], ['Qwen4-35B', 'Gemma5-9B'])
        page = t.do(action='version', id=got[0][0], target=got[0][0])[0]; self.assertEqual(page['rows'][-1][2], 'Das ist die erste Fassung.')
        self.assertEqual(self.go(self.again(t), 'garden')['rows'], page['rows'])

    def test_search_archive_and_trash(self):
        t = self.by_mac(); hits = lambda term, archive=False: [m[0] for m in t.do(action='find', term=term, archive=archive, request=7)[0]['matches']]
        self.ask(t, 'Quittenbaum'); t.done(); self.assertEqual(hits('quittenBAUM'), [self.room])
        t.do(action='update', id=self.room, key='archive', value=True); self.assertEqual((hits('Quittenbaum'), hits('Quittenbaum', True)), ([], [self.room]))
        t.do(action='trash', ids=[self.room]); t = self.again(t); self.assertEqual((hits('Quittenbaum'), hits('Quittenbaum', True)), ([], []))
        gone = next(i for n, i in IDS.items() if n == 'garden'); self.assertTrue(next(r for r in t.do(action='load')[0]['rooms'] if r[0] == gone)[8])
        t.do(action='restore', ids=[gone]); self.assertEqual(hits('Quittenbaum', True), [gone])
        t.do(action='trash', ids=[gone]); self.assertTrue(os.path.exists(spare.SPARE)); t.do(action='purge', ids=[gone]); self.assertFalse(os.path.exists(spare.SPARE), 'the copy goes at once'); t.end(); self.assertEqual(self.holding('Quittenbaum'), [], 'neither in the history nor in its spare copy')

    def test_projects_and_notes(self):
        t = self.by_mac(); new = t.do(action='new', project='Haus')[0]; self.room = new['current']
        self.ask(t, 'one'); t.done(); self.assertIn('Das Haus ist alt.', test_answers.told(StandIn.asked[-1])); self.assertNotIn('Schatten', test_answers.told(StandIn.asked[-1])); self.assertNotIn('Abgeschaltet', test_answers.told(StandIn.asked[-1]))
        t.do(action='update', id=self.room, key='project', value='Garten'); t.do(action='memoryUpdate', id=1, text='Ich mag lange Antworten.', on=True); t = self.talk_again(t)
        self.ask(t, 'two'); t.done(); told = test_answers.told(StandIn.asked[-1]); self.assertIn('Schatten', told); self.assertIn('lange Antworten', told); self.assertNotIn('Haus ist alt', told)

    def talk_again(self, t): room = self.room; t = self.again(t); self.room = room; t.do(action='select', id=room); return t

    def test_assistants(self):
        t = self.by_mac(); p = t.do(action='assistantSave', id=None, name='Lektor', instructions='Verbessere nur die Rechtschreibung.', docs=[])[0]
        self.room = t.do(action='new', assistant=p['assistantSaved'])[0]['current']; self.ask(t, 'one'); t.done(); self.assertIn('Verbessere nur', test_answers.told(StandIn.asked[-1]))
        t.do(action='assistantSave', id=p['assistantSaved'], name='Lektor', instructions='Kürze.', docs=[]); t = self.talk_again(t); self.ask(t, 'two'); t.done()
        self.assertIn('Kürze.', test_answers.told(StandIn.asked[-1])); self.assertNotIn('Verbessere nur', test_answers.told(StandIn.asked[-1]))
        self.assertEqual(t.do(action='assistantSave', id=None, name=' ', instructions='', docs=[])[0], dict(assistantError='Give the assistant a name.'))
        page = t.do(action='assistantDelete', id=p['assistantSaved'])[0]; self.assertEqual(len(page['rows']), 2, 'its chat stays'); self.ask(t, 'three'); t.done(); self.assertNotIn('Kürze.', test_answers.told(StandIn.asked[-1]))

    def test_prompts(self):
        t = self.by_mac(); was = MAC['history'][0]['revisions']
        t.do(action='promptSave', id=1, title='Kurz', text='Zwei Punkte.', request=4); got = t.do(action='promptRestore', id=1, revision=was[-1][0])[0]
        self.assertIn([1, 'Zusammenfassen', 'Fasse zusammen: {Text}'], got['prompts']); self.assertEqual([r[2] for r in got['promptHistory']['revisions']][:2], ['Zwei Punkte.', 'Drei Punkte.'])
        t = self.again(t); self.assertEqual(t.do(action='promptHistory', id=1)[0]['promptHistory'], got['promptHistory'])


class Other(StandIn):
    """A model in another program, which gets what it is asked from this PC."""
    def __init__(self, entry, room): super().__init__(None, 0); self.room = room
    def stream(self, *a, **k):
        if why := servers.private(self.room): raise servers.Trouble(why)
        return super().stream(*a, **k)


class Held(Chats):
    """Chats read out of a damaged history. Nothing of one goes into a file before the person allows it."""
    def test_no_export_before_the_person_allows_it(self):
        t = self.talk(); kept = []
        first = self.room; self.ask(t, 'one of the first'); t.done()
        second = self.room = t.do(action='new')[0]['current']; self.ask(t, 'one of the second'); t.done()
        with contextlib.closing(sqlite3.connect('history.db')) as db:
            with db: db.execute("update rooms set local='mended' where id=?", (first,))
        def save(action, **x):
            with unittest.mock.patch.object(places, 'write', lambda path, data, picked: kept.append(data.decode())): return t.do(action=action, path='C:\\x', **x)[0]
        self.room = t.do(action='select', id=first)[0]['current']
        for action, x in (('exportChat', dict(id=first)), ('exportChat', dict(format='html')), ('exportChats', dict(ids=[first])), ('saveText', dict(text='You said one of the first.'))):
            with self.subTest(action, **x):
                said = save(action, **x)
                self.assertEqual((said['allow'], kept), (first, [])); self.assertIn('Nothing was saved', said['notice']); self.assertIn('damaged history', said['notice'])
        for x in (dict(), dict(ids=[first, second])):
            self.assertIn('1 chat(s) from a damaged history were left out', save('exportChats', **x)['notice'])
            self.assertNotIn('of the first', kept[-1]); self.assertIn('of the second', kept[-1])
        self.assertNotIn('allow', save('exportChat', id=second))
        t.do(action='allowChat', id=first); save('exportChats'); self.assertIn('of the first', kept[-1])
        save('exportChat', id=first); self.assertIn('of the first', kept[-1])


class Distrusted(Chats):
    """Legal cases cannot be worked on here, but their chats come along from the Mac, with what an older version of it called checked."""
    RESULT = '**Quotation check · 1 found, 0 discrepancies**\n\nMade up.'

    def with_a_case(self, known):
        """A history with a result in a legal case and one in an ordinary chat. `known`: what the messages say, or None for a history of 0.16, which has no such column."""
        t = self.talk(); t.end()
        with contextlib.closing(sqlite3.connect('history.db')) as db:
            with db:
                db.executemany('insert into rooms(id,title,project) values(?,?,?)', [(50, 'case', 'Case: made up'), (51, 'other', '')])
                db.executemany('insert into turns(id,question,response,room,slot,known) values(?,?,?,?,?,?)', [(900, 'q', self.RESULT, 50, 1, known or 0), (901, 'q', self.RESULT, 51, 2, known or 0), (902, 'q', 'An ordinary answer.', 50, 3, known or 0)])
                if known is None: db.execute('alter table turns drop column known'); db.execute("delete from settings where k='local.seen'")

    def answers(self, name='history.db'):
        with contextlib.closing(sqlite3.connect(name)) as db: return [r for r, in db.execute('select response from turns where id>=900 order by id')]

    def test_a_history_of_an_old_version(self):
        self.with_a_case(None); want = [door.DISTRUST + self.RESULT, self.RESULT, 'An ordinary answer.']
        self.talk().end(); self.assertEqual(self.answers(), want)
        self.talk().end(); self.assertEqual(self.answers(), want, 'said once')

    def test_what_the_Mac_wrote_since_Windows_never_had_it(self):
        """A history from the Mac, where 0.16 wrote after 0.17 had looked."""
        self.with_a_case(0)
        with contextlib.closing(sqlite3.connect('history.db')) as db:
            db.execute('pragma user_version=0')   # as the Mac makes it
            with db: db.execute("insert or replace into settings values('local.seen','899')")
        self.talk().end(); self.assertEqual(self.answers(), [door.DISTRUST + self.RESULT, self.RESULT, 'An ordinary answer.'])

    def test_a_restored_backup(self):
        """What the Mac vouches for stays as it is: it has marked its older results itself."""
        for known, want in ((0, door.DISTRUST + self.RESULT), (1, self.RESULT), (None, door.DISTRUST + self.RESULT)):
            with self.subTest(known=known):
                for p in pathlib.Path('.').glob('history*'): p.unlink()
                self.with_a_case(known); door.checked('history.db'); self.assertEqual(self.answers(), [want, self.RESULT, 'An ordinary answer.'])

    def test_an_imported_chat(self):
        t = self.talk(); chat = lambda title, project, **more: dict(title=title, project=project, instructions='', messages=[dict(question='q', answer=self.RESULT, files=[])], **more)
        data = dict(format='denbox-chats', version=1, chats=[chat('old', 'Case: made up'), chat('new', 'Case: made up', known=True), chat('other', '')])
        pathlib.Path('in.json').write_text(json.dumps(data), 'utf-8')
        with unittest.mock.patch.object(places, 'read', lambda path, picked: open('in.json', 'rb')): self.assertIn('Imported 3', t.do(action='importChats', path='C:\\x')[1]['notice'])
        with contextlib.closing(sqlite3.connect('history.db')) as db: got = dict(db.execute('select r.title,t.response from turns t join rooms r on r.id=t.room'))
        self.assertEqual(got, dict(old=door.DISTRUST + self.RESULT, new=self.RESULT, other=self.RESULT))
        t.end(); self.talk().end()
        with contextlib.closing(sqlite3.connect('history.db')) as db: later = dict(db.execute('select r.title,t.response from turns t join rooms r on r.id=t.room'))
        self.assertEqual(later, got, 'the next start adds no warning to what the newer version vouches for')


class Documents(Chats):
    """Legal cases, which are not here yet, and answers that came from documents. No model is asked in their place."""
    def refused(self, t, q, *words, **more):
        """Not asked, not stored, and what was typed is back in the message box."""
        before = len(StandIn.asked), StandIn.loads, self.saved()
        *_, page = t.do(action='ask', q=q, room=self.room, files=[], **more)
        for w in words: self.assertIn(w, page['notice'])
        self.assertEqual((page['keep'], page['retryRoom'], page['retryEdit']), (q, self.room, more.get('replace')))
        self.assertEqual((len(StandIn.asked), StandIn.loads, self.saved()), before); return page['notice']

    def elsewhere(self):
        """Ollama answers from now on."""
        for module, new in ((backends, dict(chosen=lambda *_: dict(runtime='ollama', model='m', name='m', address='http://127.0.0.1:1'))), (servers, dict(Model=Other))):
            p = unittest.mock.patch.multiple(module, **new); p.start(); self.addCleanup(p.stop)

    def test_a_legal_case_can_be_read_and_is_not_answered(self):
        for there in (lambda: None, self.elsewhere):
            there(); t = self.by_mac(); row = self.go(t, 'case')['rows'][-1]; self.assertEqual(row[2], 'Zwei Widersprüche.')
            for more in ({}, dict(replace=row[0]), dict(replace=row[0], edit=1), dict(anyway=True)): self.refused(t, 'Vergleiche alles.', 'Legal cases are not available on Windows yet', **more)
            for copy in (dict(action='duplicate', id=self.room), dict(action='branch', id=row[0])):
                self.room = t.do(**copy)[0]['current']; self.refused(t, 'Und jetzt?', 'Legal cases'); self.go(t, 'case')
            t.end(); self.assertEqual(StandIn.asked, []); [p.unlink() for p in self.home.glob('history*')]

    def test_no_new_legal_case(self):
        t = self.by_mac(); before = self.go(t, 'garden')
        for x in (dict(action='new', project='Case: Neu'), dict(action='branch', id=before['rows'][0][0], project='Case: Muster'), dict(action='update', id=self.room, key='project', value='Case: Muster')):
            page, said = t.do(**x); self.assertEqual((page['rooms'], page['current']), (before['rooms'], self.room)); self.assertIn('Legal cases are not available', said['notice'])
        page = t.do(action='new', project='Cases')[0]; self.assertEqual(next(r[2] for r in page['rooms'] if r[0] == page['current']), 'Cases')

    def test_what_was_in_a_case_goes_to_no_other_program(self):
        """Also when the chat is moved out of the case, by itself or as a branch. A model of this PC is told that it has not read the documents."""
        t = self.by_mac(); row = self.go(t, 'case')['rows'][-1]; out = [self.room]
        t.do(action='update', id=self.room, key='project', value=''); out.append(t.do(action='branch', id=row[0], project='Haus')[0]['current']); self.go(t, 'knowledge'); out.append(self.room)
        for room in out:
            t.do(action='select', id=room); self.room = room; self.ask(t, 'Und nun?'); t.done(); self.assertIn('You cannot read these documents', test_answers.told(StandIn.asked[-1]))
        self.go(t, 'garden'); self.ask(t, 'Und nun?'); t.done(); self.assertNotIn('cannot read these documents', test_answers.told(StandIn.asked[-1]))
        t.end(); self.elsewhere(); t = self.talk(); StandIn.asked.clear()
        for room in out: t.do(action='select', id=room); self.room = room; self.refused(t, 'Und nun?', 'another program could keep that')
        self.assertEqual(StandIn.asked, [])

    def test_knowledge_that_was_on_on_the_mac(self):
        """It is on here, too, and what is answered then comes from the documents alone. tests/test_knowledge.py has the rest."""
        t = self.by_mac(); t.end()
        with contextlib.closing(test_answers.sqlite3.connect('history.db')) as db: db.execute("insert or replace into settings values('knowledge','1')"); db.commit()
        t = self.talk(); page = self.go(t, 'garden'); self.assertEqual(page['prefs']['knowledge'], '1')
        self.ask(t, 'Was sagt der Vertrag?'); self.assertIn('Knowledge has no documents yet', t.done()[2]); self.assertEqual(StandIn.asked, [])
        t.do(action='pref', key='knowledge', value='0'); self.ask(t, 'Was sagt der Vertrag?'); t.done(); self.assertEqual(len(StandIn.asked), 1)

    def test_an_answer_from_documents_is_not_written_again(self):
        t = self.by_mac(); row = self.go(t, 'knowledge')['rows'][-1]
        for edit in ({}, dict(edit=1)): self.refused(t, row[1], 'came from your documents', replace=row[0], **edit)
        self.assertEqual(self.go(self.again(t), 'knowledge')['rows'], [row])

    def test_assistants_with_documents(self):
        t = self.by_mac(); self.assertEqual(t.do(action='knowledge', op='view', id=5), [dict(dev=dict(id=5, ok=dict(docs=[], adding=False, passages=0, bytes=0)))])
        self.assertFalse(os.path.exists('knowledge'), 'nothing is made before a document is added')
        self.go(t, 'documents'); self.ask(t, 'Was steht da?'); self.assertIn('This assistant\'s documents are no longer in Knowledge', t.done()[2]); self.assertEqual(StandIn.asked, [])
        t.do(action='assistantSave', id=2, name='Archivar', instructions='Kurz.', docs=[1, 3]); self.assertEqual(next(a for a in t.do(action='load')[0]['assistants'] if a[0] == 2)[3], [1, 3], 'the choice is kept for the Mac')
        t.end()
        with contextlib.closing(test_answers.sqlite3.connect('history.db')) as db: db.execute("update assistants set docs='{' where id=2"); db.commit()
        t = self.talk(); self.go(t, 'documents'); self.refused(t, 'Was steht da?', 'The settings of the assistant “Archivar” are damaged')


class Models(Chats):
    """Another model for one message, or for a project. The PC has two of its own: a file that was picked and the downloaded one. Both are stand-ins, and so is the other program."""
    MODEL = backends.MODELS[0]
    PICKED, LOADED, FILE = 'local:m.gguf', download.key(MODEL), download.file(MODEL)

    def setUp(self):
        super().setUp(); self.used = []
        os.makedirs(download.FOLDER); pathlib.Path(self.FILE).write_bytes(b'GGUF' + (3).to_bytes(4, 'little'))
        test = self
        class Told(StandIn):
            def __init__(self, path, context): super().__init__(path, context); self.path = path
            def words(self, *a): test.used.append(pathlib.Path(self.path).name); return super().words(*a)
        for module, new in ((test_answers.guard, dict(Model=Told)), (download, dict(size=lambda path, real=download.size: self.MODEL['size'] if path == self.FILE and os.path.exists(path) else real(path)))):
            p = unittest.mock.patch.multiple(module, **new); p.start(); self.addCleanup(p.stop)

    def by(self, row): return json.loads(row[8])['model']
    def pick(self, row): return self.saved('id,pick')[[i for i, _ in self.saved('id,pick')].index(row[0])][1]
    def route(self, t, scope, key): return t.do(action='models', op='route', id=9, scope=scope, task='chat', model=key)[0]['dev']
    def outside(self): Documents.elsewhere(self)

    def test_the_same_question_to_another_model(self):
        """The new version is by the other model, both stay side by side, and the usual model stays the usual one."""
        t = self.talk(); first = self.ask(t, 'one', shown=self.PICKED); first = t.done()
        self.assertEqual([m['key'] for m in t.do(action='models', op='list', id=1)[0]['dev']['ok']['installed']], [self.PICKED, self.LOADED])
        self.ask(t, 'one', replace=first[0], model=self.LOADED, shown=self.LOADED); second = t.done()
        self.assertEqual((self.used, StandIn.open), (['m.gguf', pathlib.Path(self.FILE).name], 1), 'only one of them is in memory')
        got = t.do(action='versions', id=second[0])[0]['versions']['answers']; self.assertEqual(len(got), 2); self.assertNotEqual(got[0][2]['model'], got[1][2]['model']); self.assertNotIn(answers.INSTEAD, second[2])
        self.assertEqual((self.pick(first), self.pick(second)), ('', self.LOADED))
        t = self.again(t); page = t.do(action='load')[0]; route = page['route']; self.assertEqual((route['chat']['key'], route['picks'][str(second[0])]['key'], route['picks'][str(second[0])]['name']), (self.PICKED, self.LOADED, self.by(second)))
        self.ask(t, 'one', replace=second[0]); third = t.done(); self.assertEqual((self.used[-1], self.pick(third)), (pathlib.Path(self.FILE).name, self.LOADED), 'trying it again asks the same model')
        self.ask(t, 'two'); t.done(); self.assertEqual(self.used[-1], 'm.gguf')
        self.ask(t, 'one more', replace=t.do(action='load')[0]['rows'][-1][0], edit=1, model=self.LOADED); t.done(); self.ask(t, 'usual', replace=t.do(action='load')[0]['rows'][-1][0], edit=1, model=''); row = t.done(); self.assertEqual((self.used[-1], self.pick(row)), ('m.gguf', ''))

    def test_a_model_for_a_project(self):
        t = self.by_mac(); ok = self.route(t, 'Haus', self.LOADED)['ok']; self.assertEqual(ok['route']['room'], t.do(action='load')[0]['current'])
        self.go(t, 'house'); self.ask(t, 'one'); t.done(); self.assertEqual(self.used[-1], pathlib.Path(self.FILE).name)
        t = self.again(t); page = self.go(t, 'house'); self.assertEqual((page['route']['chat']['key'], page['route']['chat']['about']), (self.LOADED, 'chosen for the project “Haus”'))
        self.go(t, 'helper'); self.ask(t, 'two'); t.done(); self.assertEqual(self.used[-1], 'm.gguf')
        self.route(t, '', self.LOADED); self.ask(t, 'three'); t.done(); self.assertEqual(self.used[-1], pathlib.Path(self.FILE).name); self.route(t, 'Haus', self.PICKED)
        self.go(t, 'house'); self.ask(t, 'four'); t.done(); self.assertEqual(self.used[-1], 'm.gguf', 'the project goes before the choice for all')
        self.route(t, 'Haus', ''); self.route(t, '', ''); self.go(t, 'helper'); self.ask(t, 'five'); t.done(); self.assertEqual(self.used[-1], 'm.gguf')
        for x in (('Haus', 'gone@1'), (None, self.LOADED)): self.assertIn('Nothing was changed.', self.route(t, *x)['error'])
        self.assertIn('Nothing was changed.', t.do(action='models', op='route', id=9, scope='', task='coding', model=self.LOADED)[0]['dev']['error'])

    def test_the_model_that_the_mac_had_is_not_here(self):
        """The usual one answers, and the answer names both. No model gets to read that remark, and the choice stays for the Mac."""
        t = self.by_mac(); page = self.go(t, 'garden'); self.assertEqual((page['route']['chat']['about'], page['route']['chat']['why'], page['route']['chat']['key']), ('instead of “Garden-4B”', '', self.PICKED))
        self.ask(t, 'one', shown=self.PICKED); row = t.done(); self.assertTrue(row[2].startswith('You said one. And more.\n\n*Another model answered: “') and row[2].endswith('”. “Garden-4B”, chosen for the project “Garten”, is not ready on this PC.*'), row[2]); self.assertIn(self.by(row), row[2])
        self.ask(t, 'two'); t.done(); self.assertNotIn('Another model answered', str(StandIn.asked[-1])); self.assertIn('You said one. And more.', str(StandIn.asked[-1]))
        self.ask(t, 'endless'); t.more(); t.do(action='stop'); self.assertTrue(t.done()[2].endswith('is not ready on this PC.*\n\n' + answers.CUT), 'the page still offers to continue')
        self.assertEqual(t.do(action='models', op='routes', id=3)[0]['dev']['ok']['scopes'][1:3], [dict(id='Garten', name='Project “Garten”', set=dict(chat=dict(key='made-up__Garden-4B@1', name='Garden-4B', bad=True))), dict(id='Haus', name='Project “Haus”', set={})])
        last = self.go(t, 'once')['rows'][-1]; self.ask(t, last[1], replace=last[0], model='made-up__Once-2B@1', shown='made-up__Once-2B@1'); row = t.done(); self.assertIn('“Once-2B”, only for this message, is not ready on this PC.', row[2]); self.assertEqual(self.pick(row), 'made-up__Once-2B@1')
        self.go(t, 'helper'); self.ask(t, 'three'); self.assertNotIn(answers.INSTEAD, t.done()[2])

    def test_nothing_goes_to_another_program_in_its_place(self):
        self.outside(); t = self.by_mac(); before = self.saved()
        row = self.go(t, 'once')['rows'][-1]; page = t.do(action='ask', q='again', room=self.room, replace=row[0], files=[])[0]; self.assertIn('Nothing was sent', page['notice'])
        page = self.go(t, 'garden'); self.assertIn('the usual model is in another program', page['route']['chat']['why'])
        page = t.do(action='ask', q='one', room=self.room, files=[])[0]; self.assertIn('“Garden-4B”, chosen for the project “Garten”, is not ready on this PC, and the usual model is in another program. Nothing was sent.', page['notice']); self.assertEqual((page['keep'], StandIn.asked, self.saved()), ('one', [], before))
        self.route(t, 'Garten', self.LOADED); self.ask(t, 'one'); t.done(); self.assertEqual(self.used, [pathlib.Path(self.FILE).name], 'a model of this PC may be chosen there')
        t.do(action='new'); self.room = t.do(action='load')[0]['current']; self.ask(t, 'two'); self.assertEqual((self.by(t.done()), len(self.used)), ('m', 1), 'without a choice the usual one is asked, as before')

    def test_not_the_model_that_was_shown(self):
        t = self.talk(); page, back = t.do(action='ask', q='one', room=self.room, files=[], shown=self.LOADED); self.assertIn('changed after it was shown', back['notice']); self.assertEqual((back['keep'], self.saved(), page['route']['chat']['key']), ('one', [], self.PICKED))
        back = t.do(action='ask', q='one', room=self.room, files=[], model='gone__Model-1B@1', shown='gone__Model-1B@1')[0]; self.assertEqual((back['notice'], back['retryModel'], self.saved()), ('“Model-1B” is not ready on this PC any more, so nothing was asked.', 'gone__Model-1B@1', []))


if __name__ == '__main__': unittest.main()
