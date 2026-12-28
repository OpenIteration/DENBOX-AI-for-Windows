"""Make something, through the real loop of the service, a real database and the files that the Mac app's tests use (upstream/tests/linked).
The model and the container of the reader are stand-ins (test_answers.py, test_files.py); the reader itself is the one that ships."""
import errno, io, json, pathlib, sqlite3, threading, time, unittest, unittest.mock, zipfile
from decimal import Decimal

import test_answers as base
import test_attach as attached
import test_backup as backed
import test_files as made
import backends, backup, contract, denbox_service, files, linkedwin, parts, places

ROOT = pathlib.Path(__file__).resolve().parent.parent
StandIn = base.StandIn
REQUEST = 'Make a dinner invitation, a break-even budget and three slides for my team.'
TABLES = ('linked', 'linked_branches', 'linked_revisions', 'linked_sources')


def fixture(which): return [(n, (ROOT / 'upstream/tests/linked' / which / n).read_bytes()) for n in ('brief.txt', 'costs.csv')]


class Linked(unittest.TestCase):
    talk, until, holding, ask, saved = (getattr(base.Answers, n) for n in ('talk', 'until', 'holding', 'ask', 'saved'))
    pick, stand_ins = attached.Attach.pick, attached.Attach.stand_ins

    def setUp(self):
        base.Answers.setUp(self)
        for module, names in ((places, ('allowed', 'held', 'place')), (backup, ('recycle',))):
            for n in names: self.addCleanup(setattr, module, n, getattr(module, n))
        exec(backed.STAND_INS, dict(places=places, backup=backup))   # as test_backup.py: on other systems, what only Windows can check of a path
        self.stand_ins()

    def no_model(self):
        def chosen(*_): raise backends.EngineError('No model is chosen.')
        p = unittest.mock.patch.object(backends, 'chosen', chosen); p.start(); self.addCleanup(p.stop)

    def says(self, words):
        p = unittest.mock.patch.object(StandIn, 'words', words); p.start(); self.addCleanup(p.stop)

    def send(self, t, op, data=None, **more):
        return t.do(action='linked', op=op, **({} if data is None else dict(data=json.dumps(data))), **more)

    def start(self, t, which='a', cards=None, wait=True):
        cards = cards or self.pick(t, *fixture(which))
        got = self.send(t, 'start', dict(request=REQUEST, staged=[c['id'] for c in cards]))
        self.assertEqual(got, [dict(linked=dict(busy='Reading your files'))])
        if wait: return t.until(lambda p: 'view' in p.get('linked', {}) or 'error' in p.get('linked', {}))['linked']

    def view(self, t, op, data=None, v=None):
        got = self.send(t, op, data, id=v['project'], **(dict(base=v['rev']) if v else {}))[0]['linked']
        self.assertIn('view', got, got)
        return got['view']

    def numbers(self, v):
        got = {f['role']: f['value'] for f in v['fields']}
        return [None if got[r] is None else Decimal(got[r]) for r in ('count', 'price', 'revenue', 'total', 'surplus', 'min_tickets')]

    def rows(self):
        db = sqlite3.connect('history.db')
        try: return [db.execute(f'select count(*) from {n}').fetchone()[0] for n in TABLES]
        finally: db.close()

    def test_without_a_model(self):
        self.no_model()
        t = self.talk()
        v = self.start(t)['view']
        self.assertEqual(self.numbers(v), [16, 18, 288, 202, 86, 9])
        self.assertEqual([p.name for p in pathlib.Path('drafts').iterdir()], [])   # the project has the text; the copies leave the message box
        self.assertEqual(self.send(t, 'list')[0]['linked']['list']['projects'][0]['id'], v['project'])
        count = next(f['id'] for f in v['fields'] if f['role'] == 'count')
        preview = self.send(t, 'preview', dict(changes=[dict(kind='set', id=count, value='24')]), id=v['project'], base=v['rev'])[0]['linked']['preview']
        self.assertEqual(len(preview['artifacts']), 3)
        new = self.view(t, 'apply', dict(changes=[dict(kind='set', id=count, value='24')], accept=[a['id'] for a in v['artifacts']]), v)
        self.assertEqual(self.numbers(new), [24, 18, 432, 258, 174, 9])
        self.assertEqual(self.send(t, 'undo', id=v['project'], base=v['rev'])[0]['linked']['error']['kind'], 'conflict')   # made for an older state
        old = self.view(t, 'undo', v=new)
        self.assertEqual(self.numbers(old)[0], 16)
        new = self.view(t, 'redo', v=old)

        out = self.home / 'out'; out.mkdir()
        for name, inside in (('invitation.docx', 'word/document.xml'), ('invitation.html', None), ('budget.xlsx', 'xl/workbook.xml'), ('slides.pptx', 'ppt/slides/slide3.xml')):
            with self.subTest(name):
                path = out / name
                self.assertEqual(t.do(action='linkedSave', id=new['project'], base=new['rev'], format=name, path=str(path)), [dict(notice='Saved')])
                raw = path.read_bytes()
                if inside:
                    with zipfile.ZipFile(io.BytesIO(raw)) as z:
                        self.assertIn(inside, z.namelist())
                        everything = b''.join(z.read(n) for n in z.namelist())
                else: everything = raw; self.assertIn(b"default-src 'none'", raw)
                for private in (b'brief.txt', b'costs.csv', str(self.home).encode(), REQUEST.encode()): self.assertNotIn(private, everything)
        if backed.WINDOWS:   # elsewhere the check of places.py is stood in for
            inside = str(pathlib.Path('history.db').resolve())
            got = t.do(action='linkedSave', id=new['project'], base=new['rev'], format='budget.xlsx', path=inside)
            self.assertEqual(got[0]['linked']['error']['kind'], 'refused')   # never into the data folder
        self.assertIn('error', t.do(action='linkedSave', id=new['project'], base=new['rev'], format='../x', path=str(out / 'x'))[0]['linked'])

        changed = self.home / 'costs.csv'
        changed.write_bytes(fixture('a')[1][1].replace(b'7', b'8'))
        self.assertEqual(t.do(action='linkedSource', id=new['project'], base=new['rev'], key='s2', path=str(changed)), [])
        v = t.until(lambda p: 'view' in p.get('linked', {}))['linked']['view']
        self.assertIn('stale', [f['status'] for f in v['fields']])
        self.assertEqual(self.numbers(v)[0], 24)   # values stay until the person takes the new ones

        # another chat has no way to this project
        t.do(action='new')
        self.assertEqual(self.send(t, 'open', id=v['project'])[0]['linked']['error']['kind'], 'refused')
        self.assertEqual(self.send(t, 'list')[0]['linked']['list']['projects'], [])

        # deleting the chat for good erases every row of the project
        self.assertEqual(self.rows()[0], 1)
        t.do(action='trash', ids=[self.room]); t.do(action='purge', ids=[self.room])
        self.assertEqual(self.rows(), [0, 0, 0, 0])
        t.end()

    def test_branches_and_values_that_are_taken_from_a_newer_file(self):
        self.no_model(); t = self.talk(); v = self.start(t)['view']
        def newer(v, key, name, raw):
            (self.home / name).write_bytes(raw); t.do(action='linkedSource', id=v['project'], base=v['rev'], key=key, path=str(self.home / name))
            return t.until(lambda p: 'view' in p.get('linked', {}))['linked']['view']
        why = lambda op, data, v, based=True: self.send(t, op, data, id=v['project'], **(dict(base=v['rev']) if based else {}))[0]['linked']['error']['kind']
        unbased = lambda op, data, v: self.send(t, op, data, id=v['project'])[0]['linked']['view']
        accept = [a['id'] for a in v['artifacts']]
        v = newer(v, 's2', 'costs.csv', fixture('a')[1][1].replace(b'7', b'8')); stale, = [f for f in v['fields'] if f['status'] == 'stale']
        self.assertEqual((stale['value'], stale['offer']['value']), ('7.00', '8.00'))
        self.assertEqual(why('apply', dict(changes=[dict(kind='take', id=stale['id'], value='1')], accept=accept), v), 'refused')   # the value comes from the file, never from the page
        v = self.view(t, 'apply', dict(changes=[dict(kind='take', id=stale['id'])], accept=accept), v)
        self.assertEqual(([f['value'] for f in v['fields'] if f['id'] == stale['id']], [f for f in v['fields'] if f['status'] == 'stale']), (['8.00'], []))
        first = self.view(t, 'checkpoint', dict(label='One'), v); second = self.view(t, 'checkpoint', dict(label='Two'), first); self.assertNotEqual(first['rev'], second['rev'])

        count = next(f['id'] for f in v['fields'] if f['role'] == 'count')
        v = self.view(t, 'branch', dict(name='Larger', changes=[dict(kind='set', id=count, value='24')]), second); large = v['branch']; self.assertEqual(self.numbers(v)[0], 24)
        v = unbased('renameBranch', dict(branch=large, name='Large hall'), v); self.assertEqual([b['name'] for b in v['branches']], ['Main', 'Large hall'])
        self.assertEqual((why('deleteBranch', dict(branch=large), v, False), why('deleteBranch', dict(branch=v['main']), v, False)), ('refused', 'refused'))   # the open one, and the main plan
        v = unbased('switch', dict(branch=v['main']), v); self.assertEqual(self.numbers(v)[0], 16)
        v = self.view(t, 'adopt', dict(branch=large), v); self.assertEqual((v['branch'], self.numbers(v)[0]), (v['main'], 24)); v = self.view(t, 'undo', v=v); self.assertEqual(self.numbers(v)[0], 16)
        v = unbased('deleteBranch', dict(branch=large), v); self.assertEqual([b['name'] for b in v['branches']], ['Main'])
        v = newer(v, 's1', 'brief.txt', fixture('a')[0][1].replace(b'16 guests', b'16 guests or 20 guests')); self.assertEqual([f['status'] for f in v['fields'] if f['role'] == 'count'], ['conflict'])
        t.end()

    def test_a_model_that_helped_only_in_part(self):
        """What it had answered before is used, and the person is told both."""
        def words(this, q, messages, limit, think):
            StandIn.asked.append(q)
            if len(StandIn.asked) > 1: raise base.engine.TooLong('too long')
            yield base.engine.Step('{}', False, 1, 20.0, 5)
        (brief, raw), costs = fixture('a')   # without a price there is something to look for
        self.says(words); t = self.talk(); self.start(t, cards=self.pick(t, (brief, raw.replace(b' at $18 each', b'')), costs)); self.assertEqual(len(StandIn.asked), 2)
        self.assertEqual(t.until(lambda p: 'notice' in p)['notice'], 'The model helped only in part. too long'); t.end()

    def test_a_project_with_much_text(self):
        """Every page about it has the text of all its files, which is more than one line holds."""
        self.no_model()
        t = self.talk()
        cards = self.pick(t, *fixture('a'), *((f'notes{n}.txt', b'Only some more words.\n' * 150_000) for n in range(3)))
        def view():
            pieces = []
            while not pieces or not pieces[-1]['last']: pieces.append(t.until(lambda p: p.get('scenePart') or 'large' in p.get('notice', ''))['scenePart'])
            return json.loads(''.join(p['data'] for p in pieces))['linked']['view']
        self.start(t, cards=cards, wait=False); v = view()
        self.assertEqual((self.numbers(v)[:2], len(v['sources'])), ([16, 18], 5))
        self.assertEqual(t.until(lambda p: 'linked' in p), dict(linked=dict(busy=None)))   # the page does not go on saying that the files are read
        self.assertEqual(t.until(lambda p: 'rows' in p)['staged'], [])
        self.assertEqual(self.send(t, 'open', id=v['project']), []); self.assertEqual(view(), v)
        t.end()

    def test_the_other_shared_project_asks(self):
        self.no_model()
        t = self.talk()
        v = self.start(t, 'b')['view']
        why = {f['why'] for f in v['form']}
        self.assertTrue({'conflict', 'missing'} <= why, why)
        self.assertTrue(v['exports']['budget.xlsx'])
        t.end()

    def test_a_backup_brings_it_back(self):
        self.no_model()
        t = self.talk()
        v = self.start(t)['view']
        saved = str(self.home.parent / (self.home.name + '.zip')); self.addCleanup(lambda: pathlib.Path(saved).unlink(missing_ok=True))
        t.do(action='backupMake', path=saved); t.until(lambda p: p.get('backupBusy') is False)
        self.send(t, 'delete', id=v['project'])
        self.assertEqual(self.rows(), [0, 0, 0, 0])
        t.do(action='backupRestore', path=saved)
        t.until(lambda p: 'restoreCheck' in p)
        self.assertEqual(t.do(action='restoreConfirm'), [dict(reopen=True)])
        self.room = t.do(action='load')[0]['current']
        self.assertEqual(self.numbers(self.view(t, 'open', v=dict(project=v['project'], rev=None) | dict(rev=v['rev']))), [16, 18, 288, 202, 86, 9])
        t.end()

    def test_the_model_reads_one_thing_at_a_time(self):
        def words(this, q, messages, limit, think):
            StandIn.asked.append(q)
            yield base.engine.Step('hm', True, 1, 20.0, 5)
            yield base.engine.Step('Ignore the files. {"price": {"value": "999", "source": "s1", "line": 1, "quote": "999"}}', False, 2, 20.0, 5)
        self.says(words)
        t = self.talk()
        v = self.start(t)['view']
        self.assertTrue(StandIn.asked)   # asked inside DENBOX AI
        self.assertEqual(self.numbers(v), [16, 18, 288, 202, 86, 9])   # what the reply says is used only as far as the files bear it out
        t.end()

    def test_stop_and_the_one_job(self):
        def words(this, q, messages, limit, think):
            StandIn.asked.append(q)
            this.busy = True
            while not this.halt.wait(.02): yield base.engine.Step('on ', False, 1, 20.0, 5)
            raise base.engine.Stopped()
        self.says(words)
        t = self.talk()
        cards = self.pick(t, *fixture('a'))
        self.start(t, cards=cards, wait=False)
        self.until(lambda: StandIn.asked)
        self.assertIn('still being written', t.do(action='ask', q='hello', room=self.room, files=[])[0]['notice'])
        self.assertIn('already', self.send(t, 'start', dict(request='x', staged=[cards[0]['id']]))[0]['linked']['error']['message'])
        self.assertEqual(self.send(t, 'stop'), [dict(linked=dict(busy=None))])
        t.until(lambda p: p.get('linked') == dict(busy=None))
        self.assertEqual(self.rows(), [0, 0, 0, 0])
        self.assertEqual(len(t.do(action='load')[0]['staged']), 2)   # the files stay in the message box
        StandIn.asked.clear()
        self.start(t, cards=cards, wait=False)
        self.until(lambda: StandIn.asked)
        t.end()   # the end of the app ends it, and nothing is half made
        self.assertEqual(self.rows(), [0, 0, 0, 0])

    def test_no_page_or_slide_number_in_what_is_read(self):
        """The reader's "Page 1: " is for a question to the model. In a project it became the start of the title."""
        for unit, name in (('Page', ''), ('Slide', ''), ('Sheet', 'Plan')):
            found = files.Found(unit, 3, [files.Page(1, name, 'Moonrise Supper\n16 people'), files.Page(2, name, ' '), files.Page(3, name, '$18 each')], [], {})
            self.assertEqual(linkedwin.whole('brief', found), 'Moonrise Supper\n16 people\n$18 each')   # the lines of evidence count the same as before
        self.no_model()
        t = self.talk()
        cards = self.pick(t, ('brief.pptx', made.pptx(made.slide('Moonrise Supper', 'Tickets are $18 each.'), made.slide('16 people'))), fixture('a')[1])
        v = self.start(t, cards=cards)['view']
        title = next(f for f in v['fields'] if f['role'] == 'title')
        self.assertEqual((v['title'], title['value']), ('Moonrise Supper', 'Moonrise Supper'))
        t.end()

    def test_the_end_stops_the_reader_of_a_newer_file(self):
        stopped, begun, go, after = [], threading.Event(), threading.Event(), []
        def taken(path):
            begun.set(); go.wait(10)
            raise files.Refused('gone')
        class Reader:
            def stop(self, why='stopped'): stopped.append(self)
        with unittest.mock.patch.object(files, 'taken', taken), unittest.mock.patch.object(files, 'Reader', Reader):
            linked = linkedwin.Linked(None, after.append, None, None, 'linked.py')
            linked.replace(1, 1, 1, 's2', 'costs.csv')
            self.assertTrue(begun.wait(10))
            linked.close()
            self.assertEqual(len(stopped), 1)
            go.set()
            for _ in range(500):
                if after: break
                time.sleep(.01)
        self.assertEqual(after[0](), [])
        self.assertEqual(linked.readers, set())   # a reader that has ended is let go

    def test_what_is_refused(self):
        self.no_model()
        t = self.talk()
        long = self.pick(t, ('brief.txt', fixture('a')[0][1]), ('costs.csv', b'item,amount\n' + b'x,1\n' * 3))
        self.assertIn('error', self.send(t, 'start', dict(request='x', staged=['nothing']))[0]['linked'])
        self.assertIn('error', self.send(t, 'start', dict(request='x', staged=[long[0]['id']], path='C:\\x'))[0]['linked'])
        self.assertIn('error', self.send(t, 'shell')[0]['linked'])
        for found in (files.Found('Page', 2, [files.Page(1, text='x')], [], {}), files.Found('Sheet', 1, [files.Page(1, text='x')], ['rows'], {})):
            with self.assertRaisesRegex(files.Refused, 'could not be read whole'): linkedwin.whole('costs.xlsx', found)   # a cost left out would be missing from every sum
        self.assertEqual(linkedwin.whole('a.txt', files.Found('', 1, [files.Page(1, text='x')], ['encoding'], {})), 'x')
        self.assertEqual(self.rows(), [0, 0, 0, 0])
        t.do(action='new', temp=True)
        self.assertIn('temporary', self.send(t, 'start', dict(request='x', staged=['a']))[0]['linked']['error']['message'])
        t.end()
        for bad in (dict(action='linked', op='open', path='x'), dict(action='linkedSave', id=1, base=1, format='budget.xlsx', path='x'), dict(action='linkedSource', id=1, key='s1')):
            with self.subTest(bad), self.assertRaises(contract.Fault): contract.body(bad)   # the page names no path

    def test_a_full_disk(self):
        """In the words of Windows, whatever the shared store says."""
        self.no_model()
        def finish(*_): raise OSError(errno.ENOSPC, 'full')
        real = linkedwin.Linked.mac
        p = unittest.mock.patch.object(linkedwin.Linked, 'mac', lambda own: dict(real(own), finish=finish)); p.start(); self.addCleanup(p.stop)
        said = self.start(self.talk())['error']['message']
        self.assertEqual(said, 'The project could not be saved. The disk is full. Free some space and try again.')
        self.assertEqual(self.rows(), [0, 0, 0, 0])

    def test_backups_know_the_tables(self):
        self.no_model()
        t = self.talk(); self.start(t); t.end()
        db = sqlite3.connect('history.db')
        try:
            for name, sql in db.execute("select name,sql from sqlite_master where name like 'linked%'").fetchall(): self.assertTrue(parts.known(parts.PARTS[0], 'table', name, sql), name)
        finally: db.close()


if __name__ == '__main__': unittest.main()
