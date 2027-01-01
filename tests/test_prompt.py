"""What the engine has to read for a question, and what it still has from the last one. On a slow PC reading takes most of the time, and it reads everything again that stands after the first change.
The model is a stand-in; how long a real one takes is measured by engines/answer.py."""
import contextlib, json, os, pathlib, sqlite3, sys, time, unittest, unittest.mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / 'service'), str(ROOT / 'tests')]
import answers, attach, engine, files, guard, test_answers, turnwin
from test_answers import StandIn, said, told

LONG = 'All of this is made up and says nothing about anybody. ' * 20   # about 250 tokens


class Prompt(test_answers.Answers):
    """Only the tests of this class run here, see the end."""
    def asks(self, t, *questions, **more):
        for q in questions: self.ask(t, q, **more); t.done()

    def same(self, n):
        """How many messages at the beginning are the same as for the question before, and how many there were."""
        a, b = StandIn.asked[n - 1], StandIn.asked[n]
        return next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b))), len(a)

    def test_the_beginning_stays_the_same(self):
        t = self.talk(); t.do(action='memoryAdd', text='I like short words', project=''); t.do(action='update', id=self.room, key='instructions', value='Always say please')
        t.do(action='pref', key='companion.on', value='1')
        for n in range(30): self.asks(t, ('hello', 'I am so sad today', 'write python code to sort a list', 'tell me a joke')[n % 4] + f' {n}', **(dict(style='Shorter') if n % 3 == 1 else {}))
        moved = []
        for n in range(1, 30):
            same, before = self.same(n); now = sum(m['role'] == 'system' for m in StandIn.asked[n - 1][1:])
            self.assertGreaterEqual(same, 1, 'the first words never change')
            if same < before - 1 - now: moved.append(n)   # all but the last question and what stood before it only for that one
        self.assertLessEqual(len(moved), 3, moved)   # the oldest messages go eight at a time, not one with every question
        self.assertLessEqual(max(len(said(a)) for a in StandIn.asked), 2 * answers.MOST + 1); self.assertGreaterEqual(min(len(said(a)) for a in StandIn.asked[10:]), 2 * answers.EARLIER + 1)
        self.assertIn('Always say please', StandIn.asked[-1][0]['content']); self.assertIn('I like short words', StandIn.asked[-1][0]['content'])
        self.assertNotIn('briefly', StandIn.asked[1][0]['content']); self.assertIn('briefly', told(StandIn.asked[1])); self.assertEqual(StandIn.asked[1][-2]['role'], 'system')

    def test_messages_that_are_too_many_are_told(self):
        """The person reads below the answer that it was given without them."""
        t = self.talk(); n = answers.MOST + 1; self.asks(t, *map(str, range(n + 1))); stats = [json.loads(r[8]) for r in t.do(action='load')[0]['rows']]
        self.assertTrue(all('older' not in s for s in stats[:n])); self.assertEqual(stats[n]['older'], n - answers.EARLIER)

    def test_what_the_engine_keeps(self):
        t = self.talk(); self.asks(t, 'one', 'two'); self.assertEqual(StandIn.how, [{}, {}], 'the model was asked what the message wants, so the engine has just read something else')
        StandIn.how.clear(); p = unittest.mock.patch.object(turnwin, 'SLIGHT', 1 << 60); p.start(); self.addCleanup(p.stop)   # from here on it is not asked that
        self.room = t.do(action='new')[0]['current']; self.asks(t, 'one', 'two', 'three')
        self.assertEqual(StandIn.how, [{}, dict(goes_on=True), dict(goes_on=True)])
        t.do(action='memoryAdd', text='A note', project=''); self.asks(t, 'four'); self.assertEqual(StandIn.how[-1], {}, 'the first words are others')
        other = t.do(action='new')[0]['current']; here, self.room = self.room, other; self.asks(t, 'five'); self.assertEqual(StandIn.how[-1], {}, 'another chat')
        t.do(action='select', id=here); self.room = here; self.asks(t, 'six'); self.assertEqual(StandIn.how[-1], {}, 'another chat came between')
        self.asks(t, 'seven'); self.assertEqual(StandIn.how[-1], dict(goes_on=True)); t.do(action='sleep'); self.asks(t, 'eight'); self.assertEqual(StandIn.how[-1], {}, 'a new engine has read nothing')
        last = t.do(action='load')[0]['rows'][-1][0]; self.asks(t, 'eight', replace=last); self.assertEqual(StandIn.how[-1], dict(vary=answers.VARY), 'what is replaced leaves no trace')
        last = t.do(action='load')[0]['rows'][-1][0]; self.asks(t, 'nine', replace=last, edit=1); self.assertEqual(StandIn.how[-1], {})

    def test_room_for_the_answer(self):
        """The engine takes a question that just fits, and then has some words left for the answer."""
        t = self.talk(); t.do(action='pref', key='depth', value='Quick')
        size = lambda n: sum(attach.tokens(m['content']) + 8 for m in StandIn.asked[n])
        self.asks(t, 'hi', *[f'{n} {LONG * 4}' for n in range(8)])
        for n in range(len(StandIn.asked)): self.assertLessEqual(size(n) + 1024, 4096, n)
        t.do(action='pref', key='depth', value='Deep'); self.asks(t, *[f'{n} {LONG * 3}' for n in range(3)]); self.assertLessEqual(size(-1) + 2048, 4096 + 200)
        self.assertTrue(json.loads(t.do(action='load')[0]['rows'][-1][8])['older'])

    def reading(self, *steps):
        """The model reads as in these steps (done, all, already known, tokens per second) and then answers."""
        def words(this, q, messages, limit, think):
            for done, total, known, speed in steps: yield engine.Step('', False, known, speed, done, False, total)
            yield engine.Step('Yes.', False, 1, 20.0, 5); yield engine.Step('', False, 1, 20.0, 5)
        p = unittest.mock.patch.object(StandIn, 'words', words); p.start(); self.addCleanup(p.stop)

    def shown(self, t):
        t.done(); return [p['status'] for p in self.pages if p.get('status', '').startswith('Reading') and '%' in p['status']]

    def test_how_far_it_is(self):
        t = self.talk(); self.pages, own = [], t.until
        def until(what): return own(lambda p: (any(p is x for x in self.pages) or self.pages.append(p)) and False or what(p))   # each page once, although it may be looked at again
        t.until = until
        self.reading((0, 2000, 0, 0.0), (64, 2000, 0, 16.0), (640, 2000, 0, 16.0), (641, 2000, 0, 16.0), (1920, 2000, 0, 16.0))
        self.ask(t, LONG * 8)
        self.assertEqual(self.shown(t), ['Reading your message: 0%', 'Reading your message: 30%, about a minute more', 'Reading your message: 95%'])   # no time before this PC has shown its speed
        self.pages.clear(); self.reading((0, 3200, 0, 0.0), (100, 320, 100, 0.0), (1600, 3200, 0, 20.0)); self.ask(t, 'short')
        self.assertEqual(self.shown(t), ['Reading this chat: 0%, about 3 minutes more', 'Reading your message: 0%, about 10 seconds more', 'Reading this chat: 50%, about a minute more'])   # now it is known, from the last question
        self.pages.clear(); self.reading((100, 220, 100, 0.0)); self.ask(t, 'nearly all is known'); self.assertEqual(self.shown(t), [])
        def rate():   # closed at once: Windows deletes no open file
            with contextlib.closing(sqlite3.connect('history.db')) as db: return db.execute("select v from settings where k='pace'").fetchone()[0].split('|', 2)
        self.assertEqual(rate(), [guard.here()[:16], '20.0', answers.backends.MODELS[0]['name']])
        with unittest.mock.patch.object(guard, 'here', lambda: 'another PC'): self.pages.clear(); self.reading((0, 2000, 0, 0.0)); self.ask(t, LONG); self.assertEqual(self.shown(t), ['Reading this chat: 0%'])   # as after restoring a backup

    def test_stop_while_it_reads(self):
        def words(this, q, messages, limit, think):
            for n in range(0, 100_000, 64):
                if this.halt.wait(.02): raise engine.Stopped()
                yield engine.Step('', False, 0, 16.0, n, False, 100_000)
        t = self.talk()
        with unittest.mock.patch.object(StandIn, 'words', words):
            self.ask(t, LONG); t.until(lambda p: '%' in p.get('status', '')); clock = time.monotonic(); t.do(action='stop'); self.assertEqual(t.done()[2], 'Stopped before it began.'); self.assertLess(time.monotonic() - clock, 2)
        self.asks(t, 'and now'); self.assertEqual(StandIn.loads, 1, 'the model stays')

    def test_a_message_that_waited_for_an_answer_comes_back(self):
        t = self.talk()
        with unittest.mock.patch.object(answers.memory, 'plan', lambda *_: (0, 'Too little memory.')):
            for q, more, back in (('next', {}, True), ('next', dict(room=self.room), True), (answers.knowledge.AGAIN, {}, False)): self.assertEqual(t.do(action='ask', q=q, files=[], **more)[0].get('keep'), q if back else None)

    def test_a_waiting_question_that_cannot_be_stored(self):
        none = unittest.mock.patch.object(answers.backends, 'chosen', side_effect=answers.backends.EngineError('No model.'))
        t = self.talk()
        with none: t.waits('hello', self.room)
        def full(*_, **__): raise sqlite3.OperationalError('database or disk is full')
        with unittest.mock.patch.object(answers.Answers, 'ask', full):
            page = t.do(action='load')[0]; self.assertIn('rooms', page)   # the window opens, whatever is wrong with the question
            page = t.do(action='load')[0]; self.assertEqual((page['waits']['q'], page['waits']['why']), ('hello', answers.UNSENT))
            said = t.do(action='ask', waited=1, room=self.room); self.assertIn('notice', said[-1])   # Send now: words, and the service lives on
        self.assertEqual(t.do(action='load')[0]['waits']['q'], 'hello'); t.do(action='unwait', room=self.room); self.asks(t, 'and now')


for name in [n for n in vars(test_answers.Answers) if n.startswith('test_')]: setattr(Prompt, name, None)
if __name__ == '__main__': unittest.main()
