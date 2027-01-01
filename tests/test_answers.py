"""service/answers.py with a stand-in for the model, through the real loop of the service and a real database. What a real model does is only
tried where one runs; a pass here says nothing about that."""
import contextlib, json, os, pathlib, shutil, sqlite3, sys, tempfile, threading, time, unittest, unittest.mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'service'))
import nokeys
import answers, backends, backup, contract, denbox_service, engine, guard, hardware, loaded, memory, places, turnwin

SECRET = 'zimtstern'


def wants(form, way):
    """What a model says when it is asked what a message wants (intent.py), for one of the ways there."""
    can = form['properties']['is']['enum']; return json.dumps({'is': next((x for x in ('prepare-' + way, 'question-' + way, way, 'talk') if x in can)), 'of': 'none'})


class StandIn:
    """Speaks as guard.Model does. What it says depends on the last question."""
    asked, how, open, loads, last = [], [], 0, 0, None   # `how`: what else the engine was told, see engine.Model.stream()
    needs, first = 'answer', []
    pace = None   # a semaphore: every word waits for it, so that a test can look at one step after the other, however slow the machine is

    def __init__(self, path, context): self.gone, self.halt, self.closed, self.context, self.dead, self.busy = threading.Event(), threading.Event(), False, context, False, False
    def __enter__(self):
        if self.closed: raise engine.Stopped()
        StandIn.open += 1; StandIn.loads += 1; StandIn.last = self
        return self
    def __exit__(self, *_): self.close(); StandIn.open -= 1
    def close(self): self.closed = True; self.gone.set(); self.halt.set()
    def alive(self): return not self.closed and not self.dead
    def stop(self):
        if self.busy: self.halt.set()
        return self.busy

    def stream(self, messages, limit, think=False, **how):
        q, self.busy = messages[-1]['content'], True
        if 'schema' in how and self.needs is not None:   # what a message needs (turnwin.py) is asked first, and only for some messages
            StandIn.first.append(messages); form = how['schema']; yield engine.Step(wants(form, self.needs) if 'is' in form['properties'] else json.dumps(dict.fromkeys(form['properties'], self.needs)), False, 1, 20.0, 5); self.busy = False; return
        StandIn.how.append(how)
        self.halt.clear()
        try: yield from self.words(q, messages, limit, think)
        finally: self.busy = False

    def words(self, q, messages, limit, think):
        if self.dead: raise engine.EngineError(engine.BROKEN)
        StandIn.asked.append(json.loads(json.dumps(messages))); StandIn.room = (self.context, limit)
        if 'long' in q and sum(m['role'] != 'system' for m in messages) > 3: raise engine.TooLong('too long')
        rest = len(messages) > 3 and q.startswith('The answer above was interrupted')
        if rest: q = messages[-3]['content']   # the second try (replies.py): the question, what is kept of the answer, and this
        if 'silent' in q: return
        if rest and 'broken always' not in q: yield engine.Step('Here is the rest.', False, 1, 20.0, 5); yield engine.Step('', False, 3, 20.0, 5); return
        if think: yield engine.Step('hm', True, 1, 20.0, 5)
        for n, word in enumerate((f'You said {q}. ', 'And ', 'more. '), 1):
            if self.pace: self.pace.acquire(timeout=10)
            time.sleep(.1)
            yield engine.Step(word, False, n, 20.0, 5)
        if 'broken' in q: raise engine.EngineError(engine.BROKEN)
        further = 0   # new words each time: one that goes round in circles is ended by the app (said.py), and then the next question that waits gets its turn
        while 'endless' in q:
            if self.halt.wait(.02): raise engine.Stopped()
            further += 1; yield engine.Step(f'on {further} ' if 'circles' not in q else 'on ', False, 4, 20.0, 5)
        yield engine.Step('', False, 3, 20.0, 5, 'cut' in q)


def told(messages): return '\n'.join(m['content'] for m in messages if m['role'] == 'system')   # what a model is told beside the chat: the same for every question first, what holds for this one right before it
def said(messages): return [m['content'] for m in messages if m['role'] != 'system']


class Talk:
    """The service on a thread of its own, with pipes as from the host."""
    def __init__(self):
        theirs, ours = os.pipe(); back, out = os.pipe()
        self.out, self.back, self.number, self.steps, self.late = os.fdopen(ours, 'wb'), os.fdopen(back, 'rb'), 0, [], []
        def run():
            with os.fdopen(theirs, 'rb') as i, os.fdopen(out, 'wb') as o:
                service = denbox_service.Service(str(ROOT / 'upstream/store.py'))
                try: denbox_service.serve(service, i, o)
                finally: service.close()
        self.thread = threading.Thread(target=run); self.thread.start()
        assert contract.answer(self.back.readline())['type'] == 'ready'

    def do(self, **body):
        """Sends a request and returns what the page gets for it. Steps that come before are kept."""
        self.number += 1
        self.out.write(contract.line(type='request', id=self.number, body=body) + b'\n'); self.out.flush()
        while (v := contract.answer(self.back.readline().rstrip()))['type'] == 'step': self.steps += v['pages']
        assert v['type'] == 'reply' and v['id'] == self.number, v
        return v['pages']

    def until(self, what):
        """Waits for a page that fits, and returns it."""
        while True:
            for n, p in enumerate(self.steps):
                if what(p): del self.steps[:n + 1]; return p
            v = contract.answer(self.back.readline().rstrip()); assert v['type'] == 'step', v
            self.steps += v['pages']

    def done(self): return self.until(lambda p: p.get('rows') and p['rows'][-1][2] is not None and not p.get('again'))['rows'][-1]   # `again`: this page never says that it has drawn an answer, so the service sends it once more after some seconds
    def more(self, text='on '): return self.until(lambda p: text in p.get('stream', ''))

    def waits(self, q, room):
        """Sends a question that no model can answer. It must wait in its chat, and nothing else may be written there. Returns the list of models, which says why and what happens now."""
        page = self.do(action='ask', q=q, room=room, files=[])[0]
        assert page['waits'] == dict(q=q, files=[], skill='', why='') and 'keep' not in page and q not in [r[1] for r in page['rows']], page
        return self.listed()
    def listed(self):
        said = self.do(action='models', id=77, op='list')
        return (said[0] if said and 'dev' in said[0] else self.until(lambda p: p.get('dev', {}).get('id') == 77))['dev']['ok']

    def end(self):
        """The host reads until the service has ended, so here, too: a service that has much to say would wait for ever for somebody who takes it."""
        rest = threading.Thread(target=self.back.read, daemon=True); self.out.close(); rest.start(); self.thread.join(30); assert not self.thread.is_alive(); rest.join(10); self.back.close()


class Answers(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix='denbox tést '); self.addCleanup(t.cleanup)
        self.home = pathlib.Path(t.name).resolve()
        self.addCleanup(os.chdir, os.getcwd()); os.chdir(self.home)
        self.model = self.home / 'm.gguf'; self.model.write_bytes(b'made up')
        StandIn.asked, StandIn.how, StandIn.open, StandIn.loads = [], [], 0, 0
        @contextlib.contextmanager
        def still(path):
            with open(path, 'rb') as f: yield f
        for module, new in ((turnwin, dict(SLIGHT=0)),   # the made-up file is a few bytes long and stands for a model of a usual size
                            (guard, dict(Model=StandIn, take_back=lambda: None, here=lambda: 'this PC')), (places, dict(still=still, ready=lambda path: path)), (hardware, dict(memory=lambda: dict(total=16 << 30, free=8 << 30, commit_free=9 << 30))),
                            (backends, dict(chosen=lambda *_: dict(runtime='llama-cpu', path=str(self.model), name=backends.MODELS[0]['name']), known=lambda f, stopped=None: True))):
            p = unittest.mock.patch.multiple(module, **new); p.start(); self.addCleanup(p.stop)

    def talk(self):
        t = Talk(); self.addCleanup(lambda: t.out.closed or t.end())
        self.room = t.do(action='load')[0]['current']
        return t

    def ask(self, t, q, **more):
        p = t.do(action='ask', q=q, room=self.room, files=[], **more)
        self.assertIn('rows', p[0], p); self.assertIsNone(p[0]['rows'][-1][2], 'the page shows it as being answered')
        return p[0]['rows'][-1]

    def until(self, ready):
        end = time.monotonic() + 5
        while not ready(): self.assertLess(time.monotonic(), end); time.sleep(.01)

    def saved(self, what='question,response,partial,stats'):
        db = sqlite3.connect('history.db')
        try: return db.execute(f'select {what} from turns order by id').fetchall()
        finally: db.close()

    def holding(self, word):
        """Every file of the data folder that has this word in it, however it is written."""
        forms = [word.encode(), word.encode('utf-16-le'), word.encode().hex().encode()]
        def raw(p):
            try: return p.read_bytes()
            except PermissionError:   # SQLite locks its index of the -wal file on Windows. It holds numbers of pages, no text
                if not p.name.endswith(('-shm', '.lock')) and not (p.name.endswith('.on') and not p.stat().st_size): raise   # the others: the lock of the record of what was done, and an empty file that says that its program is running (ledger.py)
                return b''
        return [p.name for p in self.home.rglob('*') if p.is_file() and any(f in raw(p) for f in forms)]

    def test_notes_that_do_not_fit(self):
        """What is left out of the notes is counted with the answer, which the page says below it. With room for all nothing is said."""
        t = self.talk(); add = lambda text, project='': t.do(action='memoryAdd', text=text, project=project)
        for n in range(6): add(f'{n} ' + 'x' * 990)
        self.ask(t, 'one'); self.assertNotIn('notesout', json.loads(t.done()[8]))
        add('The seventh.' + 'y' * 100); add('Of another project.', 'Garden'); self.ask(t, 'two'); self.assertEqual(json.loads(t.done()[8])['notesout'], 1)
        self.assertNotIn('The seventh.', told(StandIn.asked[-1])); self.assertIn('5 xxx', told(StandIn.asked[-1]))
        t.do(action='memoryClear'); self.ask(t, 'three'); self.assertNotIn('notesout', json.loads(t.done()[8]))

    def test_step_by_step(self):
        t = self.talk()
        t.do(action='memoryAdd', text='I like short words', project='')
        t.do(action='update', id=self.room, key='instructions', value='Always say please')
        StandIn.pace = pace = threading.Semaphore(0); self.addCleanup(setattr, StandIn, 'pace', None)
        self.ask(t, 'one')
        for so_far in ('You said one. ', 'You said one. And '): pace.release(); self.assertEqual(t.until(lambda p: 'stream' in p)['stream'], so_far)
        StandIn.pace = None; pace.release(); row = t.done()
        self.assertEqual(row[2], 'You said one. And more.')
        stats = json.loads(row[8])
        self.assertEqual((stats['tokens'], stats['speed'], stats['cut'], stats['model']), (3, 20.0, False, backends.MODELS[0]['name'])); self.assertNotIn('at', stats)
        self.ask(t, 'two cut'); row = t.done(); self.assertTrue(json.loads(row[8])['cut'])
        first, second = StandIn.asked
        self.assertIn('Always say please', first[0]['content']); self.assertIn('I like short words', first[0]['content'])
        self.assertEqual([m['content'] for m in second[1:]], ['one', 'You said one. And more.', 'two cut'])
        self.assertEqual((StandIn.open, StandIn.loads, self.saved('question,partial')), (1, 1, [('one', None), ('two cut', None)]))   # the model stays
        self.assertIn('load', stats); self.assertNotIn('load', json.loads(row[8]))

    def test_stop_keeps_what_was_there(self):
        t = self.talk()
        self.ask(t, 'endless'); t.more()
        self.assertEqual(t.do(action='stop'), [])
        said = t.done()[2]
        self.assertTrue(said.startswith('You said endless.') and said.endswith('\n\n' + answers.CUT), said)
        self.assertEqual((StandIn.open, self.saved('partial')), (1, [(None,)]))
        self.assertEqual(t.do(action='stop'), [])   # nothing to stop
        self.ask(t, 'and now'); self.assertEqual((t.done()[2], StandIn.loads), ('You said and now. And more.', 1))   # Stop does not cost a new start

    def test_again_and_edited(self):
        t = self.talk()
        first = self.ask(t, 'one')[0]; t.done()
        self.ask(t, 'one', replace=first, style='Shorter'); row = t.done()
        self.assertEqual(row[5:7], [2, 2]); self.assertEqual(said(StandIn.asked[1]), ['one']); self.assertIn('briefly', told(StandIn.asked[1])); self.assertEqual(StandIn.how, [{}, dict(vary=answers.VARY)])   # otherwise it would say the same again
        self.assertIn('changed', t.do(action='ask', q='x', room=self.room, replace=first)[0]['notice'])   # not the version that is open
        self.ask(t, 'other', replace=row[0], edit=1); self.assertEqual(t.done()[2], 'You said other. And more.')

    def test_continue_goes_on_from_the_end(self):
        """The model needs the end of its answer, and the end of a long question. What is in the message box is another message and stays."""
        t = self.talk(); long = ' '.join('word%d' % n for n in range(900)) + ' the last word'
        with unittest.mock.patch.object(StandIn, 'words', lambda this, q, messages, limit, think: iter([engine.Step(long, False, 1, 20.0, 5)])): self.ask(t, 'start ' + 'x ' * 2500 + 'What does it say?'); t.done()
        t.do(action='typing', id=self.room, text='not sent yet')
        t.do(action='ask', q='Continue exactly where your last answer stopped.'); t.done(); q, a = StandIn.asked[-1][-3:-1]
        self.assertTrue(a['content'].endswith('the last word')); self.assertTrue(q['content'].endswith('What does it say?'))
        self.assertEqual(t.do(action='load')[0]['rooms'][0][10], 'not sent yet'); t.end()

    def test_what_was_typed_stays_beside_a_message_that_waited(self):
        t = self.talk(); self.ask(t, 'first'); t.do(action='draft', id=self.room, text='second'); t.do(action='typing', id=self.room, text='third'); t.done()
        t.do(action='ask', q='second'); t.done(); self.assertEqual(t.do(action='load')[0]['rooms'][0][10], 'third')
        t.do(action='draft', id=self.room, text='fourth'); t.do(action='ask', q='fourth'); t.done(); self.assertEqual(t.do(action='load')[0]['rooms'][0][10], ''); t.end()

    def test_a_draft_longer_than_a_message_keeps_its_end(self):
        """It cannot be sent, but the person can shorten it: nothing of it is lost when another chat was open meanwhile."""
        t, long = self.talk(), 'x' * 15000 + ' the end'; draft = lambda: next(r[10] for r in t.do(action='load')[0]['rooms'] if r[0] == self.room)
        t.do(action='draft', id=self.room, text=long); self.assertEqual(draft(), long); t.do(action='typing', id=self.room, text=long + '.'); self.assertEqual(draft(), long + '.')
        t.do(action='draft', id=self.room, text='y' * 80000); self.assertEqual(len(draft()), 60000); t.end()

    def test_too_long_together(self):
        """The oldest goes first. The newest pair only loses its middle, so that Continue has something to go on from; and the person hears of it."""
        t, real = self.talk(), StandIn.words
        for n in range(2): self.ask(t, f'question {n} ' + 'word ' * 300 + 'end'); t.done()
        def words(this, q, messages, limit, think):
            if sum(len(m['content']) for m in messages[1:]) > 1500: raise engine.TooLong('too long')
            return real(this, q, messages, limit, think)
        with unittest.mock.patch.object(StandIn, 'words', words): self.ask(t, 'and now?'); row = t.done()
        self.assertEqual((json.loads(next(v for v in row if isinstance(v, str) and '"older"' in v))['older'], len(StandIn.asked[-1])), (1, 4)); q = StandIn.asked[-1][1]['content']
        self.assertTrue(q.startswith('question 1 ') and q.endswith(' end') and answers.LEFT in q); self.assertTrue(row[2].endswith(answers.PARTLY)); t.end()

    def test_what_goes_wrong(self):
        t = self.talk()
        self.ask(t, 'broken'); self.assertEqual(t.done()[2], 'You said broken. And more.\n\nHere is the rest.', 'the same model is asked once more, and it is one answer')
        self.ask(t, 'broken always'); said = t.done()[2]
        self.assertTrue(said.startswith('You said broken always. And more.') and engine.BROKEN in said and said.endswith(answers.CUT), said)
        self.ask(t, 'silent'); self.assertIn('Could not finish: The model gave no answer', t.done()[2])
        for _ in range(2): self.ask(t, 'words'); t.done()
        self.ask(t, 'long'); row = t.done()
        self.assertEqual(json.loads(row[8])['older'], 4); self.assertEqual([m['content'] for m in StandIn.asked[-1]][1:], ['words', 'You said words. And more.', 'long'])
        t.do(action='sleep')
        with unittest.mock.patch.object(backends, 'known', lambda *_: False): self.ask(t, 'x'); self.assertEqual(t.done()[2], 'Could not finish: ' + backends.only())
        n = len(self.saved())
        for change, word, more in ((unittest.mock.patch.object(hardware, 'memory', lambda: dict(total=16 << 30, free=1 << 20, commit_free=9 << 30)), 'of free memory, even for a short conversation, and 0.0 GB is free now', {}),
                                   (contextlib.nullcontext(), 'another chat', dict(room=99)), (contextlib.nullcontext(), 'not there any more', dict(files=['a'])), (contextlib.nullcontext(), 'not available', dict(skill='a'))):
            asked = {k: v for k, v in more.items() if k != 'needModel'}
            with change: page = t.do(**dict(action='ask', q='keep me', room=self.room, files=[]) | asked)[-1]
            self.assertIn(word, page['notice']); self.assertEqual((page['keep'], page['retryRoom'], page.get('needModel')), ('keep me', asked.get('room', self.room), more.get('needModel')))
        self.assertEqual((len(self.saved()), StandIn.open), (n, 0))

    def test_a_question_that_waits(self):
        """Without a model the question stays in its chat, over a new start, until it is answered once, edited or taken back."""
        def none(): return unittest.mock.patch.object(backends, 'chosen', side_effect=backends.NoEngine(backends.NONE))
        with none():
            t = self.talk(); t.do(action='typing', id=self.room, text='first question'); t.waits('first question', self.room); rooms = lambda: t.do(action='load')[0]
            self.assertIn('waiting in this chat already', t.do(action='ask', q='second', room=self.room, files=[])[0]['notice'])
            page = t.do(action='unwait', room=self.room, edit=True); self.assertEqual(page[1]['unwaited'], dict(q='first question', files=[], skill='', why='', edit=True)); self.assertIsNone(page[0]['waits'])
            self.assertIn('being answered already', t.do(action='unwait', room=self.room)[0]['notice'])
            t.waits('first question', self.room); one = self.room
            two = t.do(action='new')[0]['current']; t.waits('and hello', two)
            temp = t.do(action='new', temp=True)[0]['current']; said = t.do(action='ask', q=SECRET, room=temp, files=[])[0]; self.assertIn('temporary chat', said['notice']); self.assertEqual(said['keep'], SECRET)
            t.do(action='select', id=two); t.end()
            self.assertNotIn(SECRET.encode(), (self.home / 'history.db').read_bytes())
            t = self.talk(); self.assertEqual((self.room, t.do(action='load')[0]['waits']['q'], StandIn.asked), (two, 'and hello', []))
        t.do(action='load')   # now there is a model
        self.until(lambda: len(StandIn.asked) == 2); self.assertEqual([m[-1]['content'] for m in StandIn.asked], ['first question', 'and hello'])   # the one asked first comes first, although its chat is not open
        self.assertEqual(t.done()[1:3], ['and hello', 'You said and hello. And more.'])
        page = t.do(action='select', id=one)[0]; self.assertEqual(([r[1:3] for r in page['rows']], page['waits']), ([['first question', 'You said first question. And more.']], None))
        t.do(action='load'); t.end(); self.assertEqual(len(StandIn.asked), 2)   # once

    def test_a_waiting_question_that_cannot_be_asked(self):
        with unittest.mock.patch.object(backends, 'chosen', side_effect=backends.NoEngine(backends.NONE)): t = self.talk(); t.waits('hello', self.room)
        with unittest.mock.patch.object(hardware, 'memory', lambda: dict(total=16 << 30, free=1 << 20, commit_free=9 << 30)): why = t.do(action='load')[-1]['waits']['why']
        self.assertIn('of free memory', why); self.assertNotIn('not sent', why); t.do(action='load'); self.assertEqual(StandIn.asked, [])   # said once, then it takes a press
        t.do(action='ask', waited=1, room=self.room); self.assertEqual(t.done()[2], 'You said hello. And more.')
        self.assertEqual(t.do(action='ask', waited=1, room=self.room), [])

    def test_little_memory_makes_the_context_smaller_and_keeps_the_chat(self):
        t = self.talk()
        self.ask(t, 'one'); t.done(); self.assertEqual(StandIn.room, (4096, 1536))
        self.ask(t, 'two'); t.done()
        with unittest.mock.patch.object(memory, 'look', lambda path: dict(weights=600 << 20, each=114688, most=40960)):
            for now, room, said in ((1120, (2048, 768), 1), (1120, (2048, 768), 0), (1230, (3072, 1152), 0), (1400, (4096, 1536), 0), (1230, (3072, 1152), 1)):
                with self.subTest(now), unittest.mock.patch.object(hardware, 'memory', lambda: dict(total=2 << 30, free=now << 20, commit_free=9 << 30)):
                    t.do(action='sleep')   # nothing is loaded, as after some minutes
                    page = t.do(action='ask', q='and this', room=self.room, files=[])
                    self.assertEqual([p['notice'][:24] for p in page[1:]], [f'Only {now / 1024:.1f} GB of memory is '[:24]] * said)
                    self.assertEqual(t.done()[2], 'You said and this. And more.'); self.assertEqual(StandIn.room, room)
            with unittest.mock.patch.object(hardware, 'memory', lambda: dict(total=2 << 30, free=1000 << 20, commit_free=9 << 30)):
                t.do(action='sleep')
                page = t.do(action='ask', q='keep me', room=self.room, files=[])[0]
                self.assertEqual((page['keep'], page['retryRoom']), ('keep me', self.room)); self.assertIn('Your message was not sent.', page['notice'])
        page = t.do(action='load')[0]
        self.assertEqual((page['current'], [r[1] for r in page['rows']]), (self.room, ['one', 'two'] + ['and this'] * 5))   # nothing of the chat is lost

    def test_a_loaded_model_is_not_loaded_again_for_less_memory(self):
        """What the loaded model holds counts as free for it, so a question is not refused because of the model that is to answer it."""
        t = self.talk(); self.ask(t, 'one'); t.done()
        with unittest.mock.patch.object(memory, 'look', lambda path: dict(weights=600 << 20, each=114688, most=40960)):
            for now in (400, 100):
                with unittest.mock.patch.object(hardware, 'memory', lambda: dict(total=2 << 30, free=now << 20, commit_free=9 << 30)):
                    self.assertEqual(len(t.do(action='ask', q='again', room=self.room, files=[])), 1); t.done(); self.assertEqual((StandIn.room, StandIn.loads), ((4096, 1536), 1))
            with unittest.mock.patch.object(hardware, 'memory', lambda: dict(total=2 << 30, free=1120 << 20, commit_free=9 << 30)):
                t.do(action='sleep'); t.do(action='ask', q='small', room=self.room, files=[]); t.done(); self.assertEqual((StandIn.room, StandIn.loads), ((2048, 768), 2))
            t.do(action='ask', q='more room now', room=self.room, files=[]); t.done(); self.assertEqual((StandIn.room, StandIn.loads), ((4096, 1536), 3))

    def test_when_the_model_goes(self):
        t = self.talk()
        with unittest.mock.patch.multiple(loaded, LOOK=.05):
            self.ask(t, 'one'); t.done(); time.sleep(.3); self.assertEqual(StandIn.open, 1)
            with unittest.mock.patch.object(hardware, 'memory', lambda: dict(total=16 << 30, free=1 << 29, commit_free=9 << 30)): self.until(lambda: StandIn.open == 0)   # others need the memory
            self.ask(t, 'two'); self.assertTrue(t.until(lambda p: 'because memory was short' in p.get('status', ''))); t.done()   # the person learns why it takes longer
            now = dict(total=16 << 30, free=8 << 30, commit_free=9 << 30)
            with unittest.mock.patch.object(loaded, 'IDLE', .1), unittest.mock.patch.object(hardware, 'memory', lambda: now):
                time.sleep(.5); self.assertEqual(StandIn.open, 1)   # half of the memory is free, so it stays, with all that it has read
                now['free'] = 3 << 30; self.until(lambda: StandIn.open == 0)   # less than a quarter
            self.ask(t, 'and again'); t.done()
            with unittest.mock.patch.multiple(loaded, IDLE=.1, LONG=.2): self.until(lambda: StandIn.open == 0)
        self.ask(t, 'three'); self.assertEqual(t.until(lambda p: 'Loading' in p.get('status', ''))['status'], 'Loading the model…'); t.done(); self.assertEqual(StandIn.loads, 4)
        with unittest.mock.patch.object(backends, 'forget'): t.do(action='models', op='remove', id=1)
        self.until(lambda: StandIn.open == 0)
        self.ask(t, 'four'); t.done(); StandIn.last.dead = True   # the engine ended while nobody asked it anything
        self.ask(t, 'five'); self.assertEqual((t.done()[2], StandIn.loads, StandIn.open), ('You said five. And more.', 6, 1))
        t.end(); self.assertEqual(StandIn.open, 0)

    def test_before_the_pc_sleeps(self):
        t = self.talk()
        self.assertEqual(t.do(action='sleep'), [])   # nothing is loaded
        self.ask(t, 'endless'); t.more()
        page = t.do(action='sleep')[0]
        self.assertTrue(page['rows'][-1][2].endswith(answers.CUT)); self.assertEqual((StandIn.open, self.saved('partial')), (0, [(None,)]))
        t.steps.clear(); self.ask(t, 'awake'); self.assertEqual((t.done()[2], StandIn.loads), ('You said awake. And more.', 2))

    def test_a_question_that_waits_while_the_pc_goes_to_sleep(self):
        """It would load the model that was just unloaded. It is asked when the PC is awake again."""
        with unittest.mock.patch.object(backends, 'chosen', side_effect=backends.NoEngine(backends.NONE)):
            t = self.talk(); t.waits('endless one', self.room); two = t.do(action='new')[0]['current']; t.waits('endless two', two)
        with unittest.mock.patch.object(denbox_service.download, 'AWAKE', .8):
            t.do(action='load'); self.until(lambda: StandIn.open == 1 and len(StandIn.asked) == 1)   # the page with the question may come with the reply or after it, so nothing is read here
            t.do(action='sleep'); self.assertEqual((StandIn.open, StandIn.loads), (0, 1))
            time.sleep(.3); self.assertEqual((StandIn.open, len(StandIn.asked)), (0, 1), [a[-1]['content'] for a in StandIn.asked])
            self.until(lambda: len(StandIn.asked) == 2); self.assertEqual(StandIn.asked[1][-1]['content'], 'endless two')
        t.end()

    def test_only_the_page_that_is_too_large_is_missing(self):
        t = self.talk(); large = dict(stream='x' * (contract.LIMITS['answer_bytes'] + 1))
        with unittest.mock.patch.object(answers.Answers, 'progress', lambda self, job: [dict(status='before'), large, dict(status='after')]):
            self.ask(t, 'one'); self.assertEqual(t.until(lambda p: p.get('status') == 'before' or 'notice' in p), dict(status='before')); self.assertIn('too large', t.until(lambda p: 'notice' in p)['notice']); t.until(lambda p: p.get('status') == 'after')
            t.done()

    def test_an_engine_that_does_not_stop(self):
        t = self.talk(); self.ask(t, 'endless'); t.more()
        with unittest.mock.patch.object(answers, 'SLOW', .2), unittest.mock.patch.object(StandIn, 'stop', lambda self: True):
            t.do(action='stop'); self.assertTrue(t.done()[2].endswith(answers.CUT)); self.until(lambda: StandIn.open == 0)

    def test_stop_while_it_loads(self):
        t = self.talk(); begun = threading.Event(); enter = StandIn.__enter__
        def slow(model): begun.set(); model.gone.wait(5); return enter(model)
        with unittest.mock.patch.object(StandIn, '__enter__', slow):
            self.ask(t, 'one'); self.assertTrue(begun.wait(5)); t.do(action='stop')
            self.assertEqual((t.done()[2], StandIn.open), ('Stopped before it began.', 0))

    def test_one_at_a_time_also_from_another_chat(self):
        t = self.talk()
        self.ask(t, 'one'); t.done()
        self.ask(t, 'endless'); t.more()
        other = t.do(action='new')[0]['current']
        page = t.do(action='ask', q='me, too', room=other)[0]
        self.assertIn('still being written', page['notice']); self.assertEqual(page['keep'], 'me, too')
        copy = t.do(action='duplicate', id=self.room)[-1]
        self.assertEqual([r[1] for r in copy['rows']], ['one'])   # the one that is being answered stays where its answer will come, so nothing in the copy waits for it
        t.steps.clear(); time.sleep(.3)
        t.do(action='stop')
        self.assertEqual(t.until(lambda p: 'finished' in p)['finished'][0], self.room)
        self.assertFalse(any('stream' in p for p in t.steps))
        row = t.do(action='select', id=self.room)[0]['rows'][-1]
        self.assertTrue(row[2].endswith(answers.CUT))

    def test_a_restore_and_a_removal_end_an_answer(self):
        t = self.talk()
        self.ask(t, 'endless'); t.more()
        kept = []
        with unittest.mock.patch.object(backup, 'recycle', lambda path: kept.append((path, StandIn.open)) or not os.rename(path, self.home.parent / (self.home.name + ' bin ' + os.path.basename(path)))):
            self.addCleanup(lambda: [shutil.rmtree(p, True) if p.is_dir() else p.unlink() for p in self.home.parent.glob(self.home.name + ' bin *')])
            pathlib.Path(guard.OPENED).write_text('{}')
            self.assertEqual(t.do(action='removeConfirm', groups=['chats']), [dict(reopen=True)])
        self.assertIn(guard.OPENED, [k[0] for k in kept]); self.assertEqual({k[1] for k in kept}, {0}, 'the model is closed before anything moves')
        page = t.do(action='load')[0]; self.assertEqual((page['rows'], StandIn.open), ([], 0)); self.assertFalse([p for p in t.steps if 'finished' in p])
        self.room = page['current']; self.ask(t, 'one'); self.assertEqual(t.done()[2], 'You said one. And more.')

    def test_a_question_that_is_deleted_ends_its_answer(self):
        t = self.talk()
        turn = self.ask(t, 'endless')[0]; t.more()
        t.do(action='deleteMessage', id=turn)
        self.assertEqual(t.until(lambda p: 'rows' in p)['rows'], [])
        self.until(lambda: not StandIn.last.busy); self.assertEqual((StandIn.open, self.saved()), (1, []))

    def test_a_deleted_message_does_not_stay_as_the_name_of_the_chat(self):
        """The store names a chat after its first question. Deleting that message takes its words out of the name, too."""
        t = self.talk()
        def name():
            with contextlib.closing(sqlite3.connect('history.db')) as db: return db.execute('select title from rooms where id=?', (self.room,)).fetchone()[0]
        def said(q):
            turn = self.ask(t, q)[0]; t.done(); return turn
        long = 'I am leaving because Priya Sharma does not let me   work in peace'
        first, kept = said(long), said('what now')
        self.assertIn('Priya', name())
        rows = t.do(action='deleteMessage', id=first)[0]['rooms']
        self.assertEqual(name(), 'what now'); self.assertNotIn('Priya', json.dumps(rows))
        second = said('and then'); t.do(action='deleteMessage', id=second); self.assertEqual(name(), 'what now', 'a later message gives no name')
        t.do(action='update', id=self.room, key='title', value='My plans'); t.do(action='deleteMessage', id=kept)
        self.assertEqual(name(), 'My plans', 'a name that a person gave stays')
        t.do(action='new'); self.room = t.do(action='load')[0]['current']
        turn = said(long); self.room = t.do(action='duplicate', id=self.room)[0]['current']
        self.assertTrue(name().startswith('Copy of I am leaving'))
        with contextlib.closing(sqlite3.connect('history.db')) as db: turn = db.execute('select id from turns where room=?', (self.room,)).fetchone()[0]
        t.do(action='deleteMessage', id=turn); self.assertEqual(name(), 'New chat')

    def test_words_about_danger_that_wait_in_the_page(self):
        t = self.talk()
        self.assertEqual(t.do(action='unsent', text='I want to kill myself'), [dict(help=True)])
        self.assertEqual(t.do(action='unsent', text='and then add the two numbers'), [])

    def test_the_end_of_the_app_and_a_crash(self):
        t = self.talk()
        self.ask(t, 'endless'); t.more(); time.sleep(1.2); t.more()
        self.assertIn('You said endless', self.saved('partial')[0][0])
        db = sqlite3.connect('history.db'); crashed = sqlite3.connect(self.home / 'crashed.db'); db.backup(crashed); db.close(); crashed.close()   # what a crash would leave now
        t.end()
        self.assertEqual(StandIn.open, 0)
        said, partial = self.saved('response,partial')[0]
        self.assertTrue(said.endswith(answers.CUT)); self.assertIsNone(partial)
        for tail in ('', '-wal', '-shm'): pathlib.Path('history.db' + tail).unlink(missing_ok=True)
        os.replace('crashed.db', 'history.db')
        t = self.talk()
        said = t.do(action='load')[0]['rows'][-1][2]
        self.assertTrue(said.startswith('You said endless.') and said.endswith(answers.CUT), said)

    def test_a_temporary_chat_never_reaches_the_disk(self):
        t = self.talk()
        self.ask(t, 'kept ' + SECRET[::-1]); t.done()
        self.assertTrue(self.holding(SECRET[::-1]), 'the search finds what is saved')
        self.room = t.do(action='new', temp=True)[0]['current']
        t.do(action='typing', id=self.room, text=SECRET); t.do(action='draft', id=self.room, text=SECRET)
        t.do(action='update', id=self.room, key='title', value=SECRET); t.do(action='update', id=self.room, key='instructions', value=SECRET)
        self.assertEqual([r[1] for r in t.do(action='load')[0]['rooms'] if r[0] == self.room], [SECRET])
        self.ask(t, SECRET); self.assertEqual(self.holding(SECRET), [])
        row = t.done(); self.assertEqual(row[1:3], [SECRET, f'You said {SECRET}. And more.'])
        self.ask(t, f'endless {SECRET}'); t.more(); time.sleep(1.2); t.more()
        self.assertEqual(self.holding(SECRET), [])
        self.assertIn(SECRET, told(StandIn.asked[-1])); self.assertEqual(StandIn.asked[-1][1]['content'], SECRET)   # the model knows the wish and the question before
        t.do(action='stop'); self.assertTrue(t.done()[2].endswith(answers.CUT))
        kept = []
        with unittest.mock.patch.object(places, 'write', lambda path, data, picked: kept.append(data)):   # only when the person saves it
            for kind in ('md', 'html'): t.do(action='exportChat', id=self.room, format=kind, path='C:\\x')
        self.assertTrue(all(SECRET.encode() in k and b'\x02' not in k for k in kept) and len(kept) == 2)
        self.ask(t, f'endless {SECRET}', replace=row[0]); t.more()   # an earlier question again: a new temporary chat
        self.assertEqual(self.holding(SECRET), [])
        back = t.do(action='new')[0]   # leaving it ends the answer and forgets the words
        t.until(lambda p: 'rows' in p)
        self.until(lambda: StandIn.open == 0); self.assertNotIn(SECRET, json.dumps(back))   # the engine remembered them, too
        self.room = t.do(action='new', temp=True)[0]['current']; self.ask(t, f'endless {SECRET}'); t.more()
        t.end()
        self.assertEqual(self.holding(SECRET), []); self.assertEqual(len(self.saved()), 1)

    def test_a_page_that_is_loaded_again_has_what_was_typed(self):
        """Also in a temporary chat, whose words are still nowhere on the disk."""
        t = self.talk(); t.do(action='typing', id=self.room, text='half a thought')
        def draft(): page = t.do(action='load')[0]; return next(r[10] for r in page['rooms'] if r[0] == page['current'])
        self.assertEqual(draft(), 'half a thought'); here = t.do(action='new', temp=True)[0]['current']; t.do(action='typing', id=here, text='pelican thought')
        self.assertEqual((draft(), draft(), self.holding('pelican')), ('pelican thought', 'pelican thought', [])); t.end()

    def test_an_error_in_a_step_does_not_end_the_service(self):
        t = self.talk()
        with contextlib.redirect_stderr(open(os.devnull, 'w')), unittest.mock.patch.object(answers.Answers, 'progress', side_effect=KeyError('x')):
            self.ask(t, 'one'); self.assertIn('did not work', t.until(lambda p: 'notice' in p)['notice']); self.assertEqual(t.done()[2], 'You said one. And more.')

    def test_an_error_before_the_question_leaves_nothing_behind(self):
        t = self.talk()
        with contextlib.redirect_stderr(open(os.devnull, 'w')), unittest.mock.patch.object(answers.Answers, 'told', side_effect=KeyError('x')):
            page = t.do(action='ask', q='keep me', room=self.room)[0]
        self.assertEqual((page['keep'], self.saved()), ('keep me', []))
        self.ask(t, 'one'); self.assertEqual(t.done()[2], 'You said one. And more.')

    def test_words_with_signs_of_html(self):
        t = self.talk(); self.room = t.do(action='new', temp=True)[0]['current']
        self.ask(t, '<b>x</b>'); t.done(); kept = []
        with unittest.mock.patch.object(places, 'write', lambda path, data, picked: kept.append(data)): t.do(action='exportChat', id=self.room, format='html', path='C:\\x')
        self.assertIn(b'&lt;b&gt;x', kept[0]); self.assertNotIn(b'<b>x', kept[0])

    def test_one_answer_that_cannot_be_written_holds_up_no_other(self):
        t = self.talk(); a, b = self.ask(t, 'one')[0], None; t.done(); b = self.ask(t, 'two')[0]; t.done(); t.end()
        store = denbox_service.system.store(str(ROOT / 'upstream/store.py'))[0]
        try:
            made = answers.Answers(store, denbox_service.private.Words(), None, None, None, None, None)
            made.unsaved = {a: ('\ud83d', ''), b: ('new', '')}
            with contextlib.redirect_stderr(open(os.devnull, 'w')): made.save()
            self.assertEqual((list(made.unsaved), store.db.execute('select response from turns where id=?', (b,)).fetchone()), ([a], ('new',)))
        finally: store.db.close()

    def test_an_answer_that_cannot_be_saved(self):
        t = self.talk()
        self.ask(t, 'endless'); t.more()
        db = sqlite3.connect('history.db'); db.execute("create trigger no before update of response on turns begin select raise(abort,'disk is full'); end"); db.commit()
        with contextlib.redirect_stderr(open(os.devnull, 'w')):
            t.do(action='stop')
            row = t.done(); self.assertTrue(row[2].endswith(answers.CUT))   # shown all the same
            self.assertEqual(t.until(lambda p: 'notice' in p)['stay'], 'answer')
            self.assertIsNone(self.saved('response')[0][0])
            db.execute('drop trigger no'); db.commit(); db.close()
            self.assertEqual(t.until(lambda p: 'notice' in p)['notice'], 'The answer is saved now.')
        self.assertEqual(self.saved('response')[0][0], row[2])


if __name__ == '__main__': unittest.main()
