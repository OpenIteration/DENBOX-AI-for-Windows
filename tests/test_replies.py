"""What becomes of a message when something on its way breaks: the bridge, the service, the model or the page (tests/replyplay.py). The service is the real one, in a program of its own; the model, the host and the
page are made up. Every question that reaches the model is counted in a file, so “no second answer was made” is counted over all lives of the service."""
import json, pathlib, queue, shutil, sqlite3, subprocess, tempfile, threading, time, types, unittest, unittest.mock, uuid

from replyplay import Watch, Window
import answers, contract, engine, ledgerwin, replies, replywin
import test_enginewin as inside   # the service in this program, with the page of pageplay.py

ROOT, RULES, ANSWER = pathlib.Path(__file__).resolve().parent.parent, contract.RULES, 'You said %s. And more.'
def number(): return 'm' + uuid.uuid4().hex


class Case(unittest.TestCase):
    def window(self, *plan, **more):
        t = tempfile.TemporaryDirectory(prefix='denbox tést ', ignore_cleanup_errors=True); self.addCleanup(t.cleanup)
        w = Window(pathlib.Path(t.name).resolve(), plan, **more); self.addCleanup(w.end); return w.ready()
    def typed(self, w, text):
        """What stands in the message box. The service writes it down when nothing was typed for a second."""
        w.post(action='typing', id=w.room, text=text); w.until(lambda: w.saved('draft', 'rooms') == [(text,)])
    def drafts(self, w): return [r[10] for r in w.rooms if r[0] == w.room]
    def again(self, w, n=1):
        """The service was started for the n-th time again, and the page has the chats from it."""
        w.until(lambda: len(w.restarts) == n and any('restart' == p.get('stay') for p in w.pages) and not w.open and w.pages[-1].get('rows') is not None)


class Before(Case):
    """How it is without anything of the reliable replies. What is safe today has to stay so."""
    def test_a_message_that_the_bridge_lost_leaves_nothing_behind_and_stays_a_draft(self):
        w = self.window(); self.typed(w, 'one'); w.lose('out', lambda b: b['action'] == 'ask'); self.assertIsNone(w.ask('one')); w.post(action='load'); w.until(lambda: not w.open)
        self.assertEqual((w.saved(), w.asked(), self.drafts(w)), ([], [], ['one']))

    def test_a_reply_that_the_bridge_lost_changes_nothing_in_the_chat(self):
        w = self.window(); w.lose('in', lambda p: 'rows' in p, 1); w.ask('one'); self.assertEqual(w.done(), ANSWER % 'one'); self.assertEqual((len(w.asked()), len(w.saved())), (1, 1))

    def test_the_service_ends_before_the_question_is_stored(self):
        w = self.window(['insert', 'before', 'die', 1]); self.typed(w, 'one'); w.ask('one'); self.again(w)
        self.assertEqual((w.saved(), w.asked(), self.drafts(w)), ([], [], ['one']))

    def test_the_service_ends_when_the_question_is_stored(self):
        w = self.window(['ask', 'after', 'die', 1]); w.ask('one'); self.assertEqual(w.done(), 'Interrupted. Send the request again to retry.'); self.assertEqual(len(w.saved()), 1); self.assertLessEqual(len(w.asked()), 1)

    def test_the_service_ends_when_the_answer_is_saved(self):
        """The page never heard of the answer from the first service. The second one shows it, and no model is asked."""
        w = self.window(['save', 'after', 'die', 1]); w.ask('one'); w.until(lambda: len(w.restarts) == 1); self.assertEqual(w.done(), ANSWER % 'one'); self.assertEqual((w.asked(), len(w.saved())), (['one'], 1))

    def test_the_service_that_ends_a_fourth_time_is_not_started_again(self):
        w = self.window(*(['insert', 'before', 'die', 1] for _ in range(4)))
        for n in range(4): w.until(lambda: not w.open and len(w.restarts) == n); w.ask('one'); w.until(lambda: w.failed or len(w.restarts) == n + 1)
        self.assertEqual((w.failed, w.saved()), (True, []))


class Received(Case):
    """The receipt of a message. A message with its number is taken in once, whatever the bridge does."""
    def test_the_same_message_twice_is_one_message(self):
        w = self.window(); mid = number(); w.twice('out', lambda b: b['action'] == 'ask'); w.ask('one', mid=mid); first, second = w.receipt(mid), w.receipt(mid, 2); w.done()
        self.assertEqual((first['status'], first['room'], first['revision'], second.pop('again')), ('accepted_saved', w.room, 1, True)); self.assertEqual(first, second); self.assertEqual((w.asked(), len(w.saved())), (['one'], 1))
        w.ask('one', mid=mid); self.assertTrue(w.receipt(mid, 3)['again']); self.assertEqual((w.asked(), len(w.saved())), (['one'], 1), 'also after the answer')

    def test_a_number_belongs_to_one_message_and_has_one_form(self):
        w = self.window(); mid = number(); w.ask('one', mid=mid); w.done(); w.ask('two', mid=mid); self.assertEqual({k: w.receipt(mid, 2)[k] for k in ('status', 'why')}, dict(status='rejected', why='other_message'))
        w.ask('three', mid='x1'); self.assertEqual(w.receipt('x1')['why'], 'bad_id'); w.ask('one', mid=number()); w.done(2); self.assertEqual((w.asked(), len(w.saved())), (['one', 'one'], 2), 'the same words with a new number are a new message')

    def test_a_question_about_a_message(self):
        w = self.window(); never, mid = number(), number(); w.post(action='askStatus', mid=never); self.assertEqual(w.receipt(never)['status'], 'unknown')
        w.lose('in', lambda p: 'receipt' in p.get('reply', ())); w.ask('one', mid=mid); w.post(action='askStatus', mid=mid); r = w.receipt(mid); self.assertEqual((r['status'], r['again'], r['turn']), ('accepted_saved', True, w.saved('id')[0][0])); w.done(); self.assertEqual(w.asked(), ['one'])

    def test_the_receipt_is_written_with_the_message(self):
        """The service ends right after the message was stored, so nobody heard of it. The next one knows it, and asks no model by itself."""
        w = self.window(['ask', 'after', 'die', 1]); mid = number(); w.ask('one', mid=mid); self.again(w); w.post(action='askStatus', mid=mid); self.assertEqual(w.receipt(mid)['status'], 'accepted_saved'); w.ask('one', mid=mid)
        self.assertTrue(w.receipt(mid, 2)['again']); self.assertEqual(len(w.saved()), 1); self.assertLessEqual(len(w.asked()), 1)

    def test_what_was_not_stored_is_unknown_and_can_be_sent_again(self):
        w = self.window(['insert', 'before', 'die', 1]); mid = number(); w.ask('one', mid=mid); self.again(w); w.post(action='askStatus', mid=mid); self.assertEqual(w.receipt(mid)['status'], 'unknown')
        w.ask('one', mid=mid); w.done(); self.assertEqual((w.receipt(mid, 2)['status'], w.asked()), ('accepted_saved', ['one']))

    def test_a_refusal_keeps_nothing(self):
        w = self.window(); mid = number(); w.ask('one', mid=mid, room=99); r = w.receipt(mid); self.assertEqual((r['status'], w.saved(), any(p.get('keep') == 'one' for p in w.pages)), ('rejected', [], True)); self.assertIn('another chat', r['why'])

    def test_a_receipt_has_no_words_and_goes_with_its_message(self):
        w = self.window(); mid = number(); w.ask('a very special word', mid=mid); w.done(); kept = lambda: dict(w.saved('k,v', 'settings', 'k'))['replies']; self.assertIn(mid, kept()); self.assertNotIn('special', kept())
        self.assertFalse([p for p in w.pages if 'replies' in p.get('prefs', ())], 'the page does not get the list'); w.post(action='deleteMessage', id=w.rows[-1][0])
        w.until(lambda: not w.saved()); self.assertNotIn(mid, kept()); w.post(action='askStatus', mid=mid); self.assertEqual(w.receipt(mid, 2)['status'], 'unknown')

    def test_the_mark_of_a_message_is_made_from_the_words_that_the_chat_keeps(self):
        """Also after a new start the same message is the same, and other words are another message. What was left out of it does not count: nothing knows it any more."""
        said = 'My card is %s ok'; one, two = said % '4111 1111 1111 1111', said % '5500 0000 0000 0004'; w = self.window(['save', 'after', 'die', 2]); mid = number(); w.ask(one, mid=mid); w.done(); kept = w.saved('question')[0][0]; self.assertNotIn('4111', kept)
        mark = lambda q: replies.digest(dict(room=w.room, q=q, files=[])); held = {r['mid']: r['mark'] for r in json.loads(dict(w.saved('k,v', 'settings', 'k'))['replies'])}; self.assertEqual((held[mid] == mark(kept), held[mid] == mark(one)), (True, False))
        w.ask(one, mid=mid); self.assertTrue(w.receipt(mid, 2)['again']); w.ask('next', mid=number()); self.again(w); w.ask(one, mid=mid); self.assertTrue(w.receipt(mid, 3)['again']); w.ask(two, mid=mid); self.assertTrue(w.receipt(mid, 4)['again'])
        w.ask('other words', mid=mid); self.assertEqual(w.receipt(mid, 5)['why'], 'other_message'); self.assertEqual((len(w.saved()), len(w.asked())), (2, 2))

    def test_a_temporary_chat_leaves_no_receipt_on_the_disk(self):
        w = self.window(); w.post(action='new', temp=True); w.until(lambda: not w.open); mid = number(); w.ask('one', mid=mid); self.assertEqual(w.receipt(mid)['status'], 'accepted_in_memory'); w.done(); w.until(lambda: not w.open); held = dict(w.saved('k,v', 'settings', 'k')); self.assertNotIn(mid, held.get('replies', '')); self.assertFalse([k for k in held if k.startswith('reply:')], 'nor how its answer stood')


class Answered(Case):
    """An answer that does not come to its end, and one that is not seen."""
    def test_a_program_that_ends_is_asked_once_more_and_no_more(self):
        w = self.window(); w.ask('one broken'); self.assertEqual(w.done(), 'You said one broken. And more.\n\nHere is the rest.'); self.assertEqual(len(w.asked()), 2)
        w.ask('broken always'); w.until(lambda: w.line()['text'].startswith('The model ended unexpectedly.') and w.done(2) and not w.open); self.assertEqual((len(w.asked()), len(w.saved())), (4, 2)); line = w.line()
        self.assertEqual([a['do'] for a in line['actions']], ['continue', 'again', 'other_model', 'happened']); w.post(action='replyDo', turn=line['turn'], room=line['room'], gen=line['gen'] - 1, do='again'); w.until(lambda: not w.open); self.assertEqual(len(w.asked()), 4, 'an old button does nothing')
        w.post(action='replyDo', turn=line['turn'], room=line['room'], gen=line['gen'], do='happened'); rows = w.until(lambda: w.heard_of('timeline'))[0]['rows']; self.assertIn('One new try was allowed.', [r[1] for r in rows]); self.assertNotIn('broken', str(rows))
        w.post(action='replyDo', turn=line['turn'], room=line['room'], gen=line['gen'], do='again'); w.until(lambda: len(w.asked()) == 5 and w.done(2) and not w.open); time.sleep(1); self.assertEqual(len(w.asked()), 5, 'a press asks again, and after three failures in a row nothing is asked by itself')

    def test_a_legal_case_is_left_to_the_person(self):
        """What two tries wrote is never joined there. The app for Windows opens no case, but a chat can carry the mark of one."""
        db = sqlite3.connect(':memory:'); self.addCleanup(db.close); db.execute('create table rooms(id,project,local)'); db.executemany('insert into rooms values(?,?,?)', [(1, 'Case: One', None), (2, None, 'case'), (3, 'Garden', None), (4, None, None)])
        k = replywin.Keeper.__new__(replywin.Keeper); k.s = types.SimpleNamespace(store=types.SimpleNamespace(db=db)); self.assertEqual([k.legal(n) for n in (1, 2, 3, 4, 5)], [True, True, False, False, False])

    def test_the_switch_ends_the_second_tries_and_nothing_else(self):
        w = self.window(); w.post(action='replyDo', turn=0, room=w.room, gen=0, do='auto_off'); w.ask('one broken'); w.until(lambda: w.line()['text']); w.until(lambda: not w.open); self.assertEqual(len(w.asked()), 1)
        self.assertFalse(w.heard_of('timeline')[0]['auto']); w.post(action='replyDo', turn=0, room=w.room, gen=0, do='auto_on'); w.ask('two broken'); w.until(lambda: len(w.asked()) == 3); self.assertIn('Here is the rest.', w.done(2))

    def test_an_answer_that_the_page_lost_is_shown_again_without_a_model(self):
        w = self.window(); w.draws = False; w.lose('in', lambda p: 'rows' in p and p['rows'] and p['rows'][-1][2] is not None); w.ask('one'); self.assertEqual(w.done(), ANSWER % 'one'); again = w.until(lambda: [p for p in w.pages if p.get('again')]); self.assertEqual(again[0]['again'], w.rows[-1][0])
        w.until(lambda: [p for p in w.pages if p.get('plain')], 30); self.assertEqual((w.asked(), len(w.saved())), (['one'], 1), 'no second answer was made'); w.until(lambda: 'can’t be shown here' in w.line()['text'], 30); self.assertEqual(w.asked(), ['one'])

    def test_an_answer_that_cannot_be_drawn_comes_as_plain_text(self):
        w = self.window(); w.draws = None; w.ask('one'); w.done(); w.post(action='undrawn', turn=w.rows[-1][0]); w.until(lambda: [p for p in w.pages if p.get('plain') == w.rows[-1][0]]); self.assertEqual(w.asked(), ['one'])

    def test_a_question_about_the_app_is_no_message_of_the_chat(self):
        """Also when nothing is being written. The model gets it only where there is nothing to say, because it can be about a story."""
        w = self.window(); w.ask('What happened?'); self.assertEqual(w.done(), ANSWER % 'What happened?'); mid = number(); w.ask('Why aren’t you answering?', mid=mid); told = w.until(lambda: w.heard_of('told'))[0]
        self.assertEqual((told['mid'], w.receipt(mid)['why'], len(w.saved()), len(w.asked())), (mid, 'told', 1, 1)); w.ask('broken always'); w.until(lambda: w.line()['text'] and w.done(2) and not w.open); n = len(w.asked())
        w.ask('What happened?', mid=number()); rows = w.until(lambda: w.heard_of('timeline'))[0]['rows']; self.assertIn('The model began.', [r[1] for r in rows]); self.assertEqual((len(w.saved()), len(w.asked())), (2, n))
        w.post(action='replyDo', turn=w.line()['turn'], do='forget'); self.assertTrue(w.until(lambda: w.heard_of('timeline')[1:])[0]['gone']); w.post(action='replyDo', turn=w.line()['turn'], do='happened'); self.assertEqual(len(w.until(lambda: w.heard_of('timeline')[2:])[0]['rows']), 1)

    def test_the_open_chat_again(self):
        w = self.window(); w.ask('one'); w.done(); n = sum('rows' in p for p in w.pages); w.post(action='snapshot'); w.until(lambda: sum('rows' in p for p in w.pages) > n); self.assertEqual((w.rows[-1][2], w.asked()), (ANSWER % 'one', ['one']))


class Stuck(Case):
    """The model says nothing and does nothing. Times are much shorter here than in the app; what is decided is the same."""
    FAST = dict(first=.5, gap=1, probe_first=1, probe_every=1, choose=2, stuck=4, queued=.5)
    def test_the_same_model_is_asked_once_more(self):
        w = self.window(['model', 'before', 'hang', 1], policy=self.FAST); w.ask('one'); w.until(lambda: any('You can wait longer or stop' in l['text'] for l in w.heard_of('line'))); self.assertEqual(w.done(), ANSWER % 'one'); self.assertEqual((w.asked(), len(w.saved())), (['one', 'one'], 1))

    def test_stop_wins_at_once_over_everything_that_waits(self):
        w = self.window(['model', 'before', 'hang', 1], policy=self.FAST); w.ask('one'); w.until(lambda: w.asked()); w.post(action='stop'); w.until(lambda: not w.open); time.sleep(6); self.assertEqual((w.asked(), len(w.saved())), (['one'], 1))

    def test_a_question_about_the_app_is_answered_while_the_model_is_stuck(self):
        w = self.window(['model', 'before', 'hang', 1]); w.ask('one'); w.until(lambda: w.asked()); mid = number(); began = time.monotonic(); w.post(action='unsent', text='Why aren’t you answering?', room=w.room, mid=mid); told = w.until(lambda: w.heard_of('told'))[0]
        self.assertLess(time.monotonic() - began, 2); self.assertEqual((told['mid'], told['room'], w.asked()), (mid, w.room, ['one'])); self.assertTrue(told['text'].startswith('Your message arrived.'), told['text'])
        w.post(action='unsent', text='Warum antwortest du nicht?', room=w.room, mid=number()); self.assertIn('Deine Nachricht', w.until(lambda: w.heard_of('told')[1:])[0]['text'])
        w.post(action='unsent', text='Translate “Why aren’t you answering?” into French', room=w.room, mid=number()); w.until(lambda: not w.open); self.assertEqual(len(w.heard_of('told')), 2, 'a sentence about these words is a message as any other')
        w.post(action='unsent', text='stop', room=w.room, mid=number()); w.until(lambda: w.heard_of('told')[2:]); w.until(lambda: w.rows[-1][2] is not None); self.assertEqual(w.asked(), ['one'])


class Waiting(Case):
    def test_an_answer_that_waits_for_the_thread_of_the_model_does_not_end_by_itself(self):
        """The last answer was stopped, and its program needs a while to end."""
        import replywin
        job, made = types.SimpleNamespace(turn=7, gen=1), []; k = replywin.Keeper.__new__(replywin.Keeper); now = [0]
        k.__dict__.update(closed=False, offers={}, at=None, note=lambda t: None, timer=None, clock=lambda: now[0], s=types.SimpleNamespace(answers=types.SimpleNamespace(job=job), engine=types.SimpleNamespace(care=None)), noted={}, policy=lambda turn: {}, arm=lambda: None, speak=lambda *a: None)
        state, _ = replies.reduce(None, dict(kind='accept', mid=number(), room=1, turn=7, revision=1, route='r', receipt='accepted_saved'), None, 0); k.states = {7: state}
        for now[0] in range(0, 400, 10): k.at = now[0]; k.beat(now[0])
        self.assertIsNone(k.states[7]['outcome']); self.assertEqual(k.states[7]['line'][0], 'queued'); k.feed(7, 'begun', gen=1); k.at = 400; k.beat(400); self.assertNotEqual(k.states[7]['phase'], 'queued')
        job.turn = 8   # nobody holds this one any more
        k.states = {7: state}
        for now[0] in range(0, 100, 10): k.at = now[0]; k.beat(now[0])
        self.assertEqual((k.states[7]['outcome'], k.states[7]['why']), ('failed', 'not_begun'))


class Lookup(unittest.TestCase):
    def test_all_steps_of_a_lookup_together_have_one_second_try(self):
        import engine, replywin, turnwin
        tried, left = [], [True]
        class Dead:
            def alive(self): return False
            def stream(self, *_, **k): tried.append(1); raise engine.EngineError(engine.BROKEN)
        job = types.SimpleNamespace(turn=7, stopped=False); keeper = replywin.Keeper.__new__(replywin.Keeper); keeper.__dict__.update(s=types.SimpleNamespace(answers=types.SimpleNamespace(job=job)), states={7: dict(repairs=0, effects={})}, spent=set(), steps=queue.SimpleQueue(), policy=lambda turn: dict(auto=left[0], degraded=False))
        loaded = types.SimpleNamespace(get=lambda *a: (Dead(), False), unload=lambda: None, model=None); mind = turnwin.Mind(types.SimpleNamespace(loaded=loaded, keeper=keeper), 'm', 4096, threading.Event())
        mind.said([dict(role='user', content='x')], 100, None); self.assertEqual(len(tried), 2); mind.said([dict(role='user', content='x')], 100, None); self.assertEqual(len(tried), 3, 'the next step has none any more')
        keeper.spent.clear(); left[0] = False; mind.said([dict(role='user', content='x')], 100, None); self.assertEqual(len(tried), 4, 'and none when the person switched it off')
        keeper.states[7]['repairs'], left[0] = 1, True; mind.said([dict(role='user', content='x')], 100, None); self.assertEqual(len(tried), 5, 'nor after one that the answer itself had')
        for n, how in enumerate(('dispatch_started', 'outcome_unknown'), 6): keeper.states[7] = dict(repairs=0, effects={'900-1': how}); mind.said([dict(role='user', content='x')], 100, None); self.assertEqual(len(tried), n, 'nor while nobody knows what became of a step')
        keeper.states[7] = dict(repairs=0, effects={'900-1': 'confirmed'}); mind.said([dict(role='user', content='x')], 100, None); self.assertEqual(len(tried), 9, 'a step that is known to be done stands in the way of nothing')


def settled(t):
    """Every answer has ended and is saved. The job is gone a moment before that."""
    t.until(lambda: not t.service.answers.job and all(v['persistence'] in ('saved', 'memory') for v in list(t.service.keeper.states.values())))


class Outside(inside.Case):
    """Steps that reach beyond this PC. What became of one is known only from the record that the gate writes; no form is sent here, the lines are written as gate.py writes them."""
    def words(self, *steps, breaks=True):
        """The model says something, the lines are written meanwhile on its thread, and then its program ends."""
        def say(this, q, messages, limit, think):
            inside.StandIn.asked.append(q); yield engine.Step('I sent it. All is done. ', False, 1, 20.0, 5); chat = self.t.service.chat; chat.agent.run = dict(id=900, turn=chat.answers.job.turn)
            for v in steps: chat.agent.journal.write(900, **v)
            chat.agent.run = None
            if breaks: raise engine.EngineError(engine.BROKEN)
            yield engine.Step('', False, 1, 20.0, 5)
        self.fast(inside.StandIn, words=say)
    SENT = dict(what='intent', key='900-1', op='click', title='Send', where='a form', risk='grave', engine='DENBOX'); CAME = dict(what='result', key='900-1', title='Send', state='verified', evidence='The page says so.', moved=True, took=1)
    def line(self): return [p.get('line') or p['reply']['line'] for p in self.t.steps if 'line' in p or 'line' in p.get('reply', ())][-1]
    def on(self, do):
        """On the first thread of the service."""
        done = threading.Event(); self.t.service.later(lambda: [do(), done.set()] and []); self.assertTrue(done.wait(10))

    def test_after_a_step_outside_nothing_is_tried_again(self):
        t = self.start(); self.words(self.SENT); turn = self.ask('one', mid=number()); settled(t); t.until(lambda: self.line()['text']); s = t.service.keeper.states[turn]
        self.assertEqual((len(inside.StandIn.asked), s['outcome'], s['effects'], self.line()['text'], [a['do'] for a in self.line()['actions']]), (1, 'external_unknown', {'900-1': 'outcome_unknown'}, replies.words('effect_unknown'), ['happened']))
        self.on(lambda: t.service.chat.agent.__dict__.update(run=dict(id=900, turn=turn))); t.service.chat.agent.journal.write(900, **self.CAME); t.until(lambda: self.line()['text'] == replies.words('effect_confirmed'))
        self.assertEqual((s['turn'], len(inside.StandIn.asked), t.service.keeper.states[turn]['effects']), (turn, 1, {'900-1': 'confirmed'})); self.on(lambda: t.service.chat.agent.__dict__.update(run=None)); t.end()

    def test_a_receipt_says_nothing_about_a_step_outside(self):
        """And what the model says about the step changes nothing in what is known."""
        t = self.start(); self.words(self.SENT, breaks=False); mid = number(); turn = self.ask('one', mid=mid); settled(t); k = t.service.keeper; t.until(lambda: k.states[turn]['persistence'] == 'saved')
        t.do(action='askStatus', mid=mid); got = [p['reply']['receipt'] for p in t.steps if 'receipt' in p.get('reply', ())]; self.assertEqual({r['status'] for r in got}, {'accepted_saved'}); self.assertEqual({frozenset(r) for r in got} - {frozenset(('mid', 'status', 'turn', 'room', 'revision', 'why')), frozenset(('mid', 'status', 'turn', 'room', 'revision', 'why', 'again'))}, set())
        self.assertEqual(k.states[turn]['effects'], {'900-1': 'outcome_unknown'}); self.assertNotIn('effect', json.dumps([k.receipts[mid], *got])); t.end()

    def test_an_ordinary_step_and_a_known_end_stand_in_the_way_of_nothing(self):
        t = self.start(); real = inside.StandIn.words; self.words(dict(self.SENT, key='900-1', risk='ordinary'), dict(self.SENT, key='900-2'), dict(self.CAME, key='900-2', state='canceled')); turn = self.ask('one'); settled(t)
        self.assertEqual((len(inside.StandIn.asked), t.service.keeper.states[turn]['effects']), (2, {'900-2': 'rejected'})); t.end()

    def test_where_there_is_a_ledger_a_step_counts_from_either_record(self):
        """The line of the gate says that the step was done, and the ledger does not know how another one ended. A made-up ledger, with the one question that is asked of it."""
        rows, asked = [dict(id=3, kind='form', state='executing'), dict(id=4, kind='file', state='executing')], []
        def task(which): asked.append(which); return rows if which == 'turn:%d' % turn_[0] else []
        t = self.start(); t.service.book = types.SimpleNamespace(close=lambda: None, task=task); turn_ = [self.saved('coalesce(max(id),0)')[0][0] + 1]; self.words(self.SENT, self.CAME); turn = self.ask('one'); self.assertEqual(turn, turn_[0]); settled(t); k = t.service.keeper
        self.assertEqual((k.states[turn]['effects'], k.states[turn]['outcome'], len(inside.StandIn.asked)), ({'900-1': 'confirmed', 'led-3': 'outcome_unknown'}, 'external_unknown', 1)); self.assertIn('turn:%d' % turn, asked)
        rows[0]['state'] = 'confirmed'; self.on(lambda: k.asks_ledger(turn)); self.assertEqual(k.states[turn]['effects'], {'900-1': 'confirmed', 'led-3': 'confirmed'}); t.until(lambda: self.line()['text'] == replies.words('effect_confirmed')); self.assertEqual(len(inside.StandIn.asked), 1); t.end()

    def test_with_the_real_ledger_a_form_that_only_the_gate_knows_is_not_sent_twice(self):
        """ledgerwin.py and ledger.py as they are, first without a file of the ledger and then with one that has a step of another program."""
        t = self.start(); book = t.service.book; self.assertEqual(type(book).__name__, 'Ledger'); self.words(self.SENT); turn = self.ask('one'); settled(t); k = t.service.keeper
        self.assertEqual((k.states[turn]['effects'], k.states[turn]['outcome'], len(inside.StandIn.asked)), ({'900-1': 'outcome_unknown'}, 'external_unknown', 1)); self.assertFalse(book.path.parent.exists(), 'looking makes no file')
        self.on(lambda: ledgerwin.Step(book, 'press', 'Notes', 'button:0123456789abcdef', room=t.service.store.current, task='task-1').ends('verified', 'done')); self.assertTrue(book.path.exists())
        turn = self.ask('two'); settled(t); self.assertEqual((k.states[turn]['effects'], len(inside.StandIn.asked)), ({'900-1': 'outcome_unknown'}, 2)); t.end()

    def test_a_real_ledger_that_cannot_be_read_stops_no_answer_that_took_no_step(self):
        t = self.start(); book, k = t.service.book, t.service.keeper; book.path.mkdir(parents=True)   # a folder stands where the file should be
        with self.assertRaises(Exception): book.task('turn:1')
        turn = self.ask('one broken'); settled(t); self.assertEqual((k.states[turn]['effects'], k.states[turn]['outcome'], len(inside.StandIn.asked)), ({}, 'complete', 2))
        self.words(self.SENT, self.CAME); turn = self.ask('two'); settled(t); self.assertEqual((k.states[turn]['effects'], k.states[turn]['outcome'], len(inside.StandIn.asked)), ({'900-1': 'confirmed', 'led-unread': 'outcome_unknown'}, 'external_unknown', 3)); t.end()

    def test_a_step_that_only_the_gate_knows_counts_beside_an_empty_ledger(self):
        t = self.start(); t.service.book = types.SimpleNamespace(close=lambda: None, task=lambda which: []); self.words(self.SENT); turn = self.ask('one'); settled(t)
        self.assertEqual((t.service.keeper.states[turn]['effects'], t.service.keeper.states[turn]['outcome'], len(inside.StandIn.asked)), ({'900-1': 'outcome_unknown'}, 'external_unknown', 1)); t.end()

    def test_the_ledger_is_asked_before_a_second_try_also_when_the_gate_wrote_nothing(self):
        t = self.start(); turn_ = self.saved('coalesce(max(id),0)')[0][0] + 1; t.service.book = types.SimpleNamespace(close=lambda: None, task=lambda which: [dict(id=3, kind='form', state='executing')] if which == 'turn:%d' % turn_ else [])
        turn = self.ask('one broken'); self.assertEqual(turn, turn_); settled(t); self.assertEqual((len(inside.StandIn.asked), t.service.keeper.states[turn]['effects']), (1, {'led-3': 'outcome_unknown'})); t.end()

    def test_a_ledger_that_cannot_be_read_stops_only_who_took_a_step(self):
        def task(which): raise ValueError('damaged')
        t = self.start(); t.service.book = types.SimpleNamespace(close=lambda: None, task=task); turn = self.ask('one broken'); settled(t); self.assertEqual((len(inside.StandIn.asked), t.service.keeper.states[turn]['effects']), (2, {}))
        k, got = t.service.keeper, []; self.on(lambda: got.append(k.known_steps(turn, dict(k.states[turn], child='handed')))); self.assertEqual(got, [{'led-unread': 'outcome_unknown'}]); t.end()

    def test_a_message_that_waits_for_a_model_keeps_its_receipt_when_another_one_is_stored(self):
        """Such as an older one that is asked again by a button. The first of both inserts is the other message, the second the one that waited."""
        t = self.start(); k, store, mid, got = t.service.keeper, t.service.store, number(), []
        def do():
            k.taken = dict(mid=mid, mark='x', room=store.current); store.wait('later', []); k.taken = None; got.append(dict(k.receipts[mid])); store.insert('another one'); got.append(dict(k.receipts[mid])); turn = store.insert('later'); got.append(dict(k.receipts[mid])); store.unwait(); got.append(turn)
            with store.db as db: db.execute('update turns set response=? where response is null', ('-',))
        self.on(do); self.assertEqual([(r['status'], r['turn']) for r in got[:3]], [('waiting_for_model', None), ('waiting_for_model', None), ('accepted_saved', got[3])]); t.end()

    def test_a_chat_in_the_trash_gets_no_more_of_an_answer(self):
        t = self.start(); turn = self.ask('endless'); t.until(lambda: self.saved('partial')[-1][0]); t.do(action='trash', ids=[t.room]); t.until(lambda: not t.service.answers.job and self.saved('response')[0][0], 15)
        self.assertEqual((self.saved('response')[0][0].endswith(answers.CUT), t.service.keeper.states[turn]['outcome'], len(inside.StandIn.asked)), (True, 'cancelled', 1)); t.end()

    def test_after_a_new_start_it_is_said_what_is_not_known(self):
        t = self.start(); self.words(self.SENT); turn = self.ask('a secret word'); settled(t); t.end(); asked = len(inside.StandIn.asked)
        db = sqlite3.connect('history.db'); rows = db.execute("select v from settings where k glob 'reply:*'").fetchall(); self.assertEqual(len(rows), 1); self.assertNotIn('secret', str(rows)); self.assertNotIn('I sent it', str(rows)); db.close()
        t = self.start(); t.until(lambda: self.line()['text']); self.assertEqual((self.line()['text'], self.line()['turn'], len(inside.StandIn.asked)), (replies.words('effect_unknown'), turn, asked)); self.assertFalse([p for p in t.steps if any(k.startswith('reply:') for k in p.get('prefs', ()))], 'the page does not get the rows')
        t.do(action='replyDo', turn=turn, do='happened'); rows = [p['reply']['timeline']['rows'] for p in t.steps if 'timeline' in p.get('reply', ())][-1]; self.assertIn('The step was sent.', [r[1] for r in rows])
        t.do(action='replyDo', turn=turn, do='forget'); t.do(action='deleteMessage', id=turn); t.end(); db = sqlite3.connect('history.db'); self.assertEqual(db.execute("select count(*) from settings where k glob 'reply:*'").fetchone(), (0,)); db.close()

    def test_no_time_of_this_start_is_written_down(self):
        """The clock counts from the start of the PC. A state that comes back begins its times anew, and no answer is asked for again because of that."""
        t = self.start(); turn = self.ask('one'); self.whole(turn); t.end(); asked = len(inside.StandIn.asked); db = sqlite3.connect('history.db'); v = json.loads(db.execute('select v from settings where k=?', ('reply:%d' % turn,)).fetchone()[0])['state']; db.close()
        self.assertEqual(({v[k] for k in (*replies.CLOCKS, 'last')} <= {0, None}, v['began'], v['route']), (True, 0, None)); before = time.monotonic()
        t = self.start(); s = t.service.keeper.states[turn]; self.assertEqual((s['began'] >= before, s['last'] >= before, s['outcome'], s['tried_at']), (True, True, 'complete', None)); time.sleep(1); self.assertEqual(len(inside.StandIn.asked), asked); t.end()

    def test_a_half_answer_can_go_on_after_a_new_start(self):
        t = self.start(); turn = self.ask('endless'); t.until(lambda: self.saved('partial')[-1][0]); t.end(); asked = len(inside.StandIn.asked); db = sqlite3.connect('history.db')
        raw = json.loads(db.execute("select v from settings where k=?", ('reply:%d' % turn,)).fetchone()[0]); raw['state'].update(outcome=None, why='', phase='streaming'); part = 'You said endless.'   # as after an end by force
        db.execute('update settings set v=? where k=?', (json.dumps(raw), 'reply:%d' % turn)); db.execute('update turns set response=null,partial=? where id=?', (part, turn)); db.commit(); db.close()
        t = self.start(); v = self.line(); self.assertEqual((v['text'], [a['do'] for a in v['actions']], len(inside.StandIn.asked)), (replies.words('gave_up_interrupted', dict(words=1)), ['continue', 'again', 'other_model', 'happened'], asked)); self.assertEqual(t.service.keeper.states[turn]['text'], len(part)); t.end()

    def test_an_answer_that_only_seems_to_repeat_itself_is_not_ended(self):
        """A quiet line says it, with Stop beside it, and goes as soon as something new comes. Every word of the answer stays."""
        t = self.start(); words = [f'The captain wrote on day {n} that the ship sailed on. ' for n in range(1, 41)] + [f'Then {a} {b} came. ' for a in ('a red', 'an old', 'a tall', 'one quiet', 'some other', 'this strange', 'that small', 'no') for b in ('lamp', 'river', 'market', 'engine', 'winter', 'garden', 'letter', 'copper', 'valley')]
        def say(this, q, messages, limit, think):
            inside.StandIn.asked.append(q)
            for w in words: yield engine.Step(w, False, 4, 20.0, 5)
            yield engine.Step('', False, 9, 20.0, 5, False)
        self.fast(inside.StandIn, words=say); turn = self.ask('one'); settled(t); lines = [p['reply']['line'] for p in t.steps if 'line' in p.get('reply', ())]
        self.assertEqual([[a['do'] for a in l['actions']] for l in lines if l['text'] == replies.words('repeats')], [['stop']]); self.assertNotEqual(self.line()['text'], replies.words('repeats'))
        s = t.service.keeper.states[turn]; self.assertEqual((len(inside.StandIn.asked), s['outcome'], s['repeats'], self.saved('response')[-1][0]), (1, 'complete', False, ''.join(words).strip())); t.end()

    def test_a_row_that_is_no_state_is_thrown_away(self):
        t = self.start(); turn = self.ask('one'); self.whole(turn); t.end(); db = sqlite3.connect('history.db')
        for k, v in (('reply:%d' % turn, '{"state":{"v":1}}'), ('reply:77', 'x'), ('reply:x', '[]'), ('reply:78', '{}')): db.execute('insert or replace into settings values(?,?)', (k, v))
        db.commit(); db.close(); t = self.start(); self.assertEqual((dict(t.service.keeper.states), self.line()['text']), ({}, '')); t.end(); db = sqlite3.connect('history.db'); self.assertEqual(db.execute("select count(*) from settings where k glob 'reply:*'").fetchone(), (0,)); db.close()


class OneWayOut(inside.Case):
    """The words of a model come to the page and to the disk only through answers.out()."""
    RAW, SEEN = ('You said', 'Here is', 'on 1 '), 'OUT '
    def setUp(self):
        super().setUp(); real = self.real = answers.out; self.ends = []
        def out(text, see=None, end=True, quiet=False):
            self.ends.append(end); text = real(text, see, end, quiet)
            for w in self.RAW: text = text.replace(w, self.SEEN)
            return text
        self.fast(answers, out=out)

    def clean(self, t):
        """Nothing that a page got and nothing in the history has the words as the model wrote them."""
        db = sqlite3.connect('history.db'); held = json.dumps(t.steps) + str(db.execute('select response,partial,stats from turns').fetchall()) + str(db.execute('select * from settings').fetchall()); db.close()
        for w in self.RAW: self.assertNotIn(w, held)
        self.assertIn(self.SEEN, held); self.assertEqual({True, False} - set(self.ends), set())

    def test_an_answer_one_that_goes_on_and_one_that_is_stopped(self):
        t = self.start(); self.whole(self.ask('one')); self.whole(self.ask('two broken')); self.assertEqual(len(inside.StandIn.asked), 3)
        self.ask('endless'); t.until(lambda: any('on 5 ' in p.get('stream', '') for p in t.steps)); t.until(lambda: self.saved('partial')[-1][0]); self.clean(t); t.do(action='stop'); settled(t); t.do(action='load'); self.clean(t); t.end()   # once while a half answer is kept, and once after the end

    def test_one_that_is_shown_again_and_one_of_a_temporary_chat(self):
        t = self.start(); t.draws = False; turn = self.ask('one'); t.until(lambda: any(p.get('again') == turn for p in t.steps)); t.draws = True; t.do(action='new', temp=True); self.ask('two'); settled(t); self.clean(t); t.end()

    def test_what_was_saved_before_goes_through_once_more_and_stays_on_the_disk(self):
        t = self.start(); t.draws = False; now, keeper = answers.out, t.service.keeper   # until it is saved the text goes out as it came, as with an older version. It may be shown again in the moment after that
        def older(text, see=None, end=True, quiet=False): return now(text, see, end, quiet) if keeper.states[max(keeper.states)]['persistence'] == 'saved' else text
        self.fast(answers, out=older); turn = self.ask('one'); settled(t)
        got = t.until(lambda: [p for p in t.steps if p.get('again') == turn]); self.assertEqual([r[2] for r in got[0]['rows']], ['OUT  one. And more.']); self.assertEqual(self.saved('response')[0][0], 'You said one. And more.'); t.end()

    def test_the_built_in_engine_shows_a_saved_answer_on_the_same_way(self):
        """It sends a chat again, too, for example when the page could not draw it."""
        t = self.start(); now = answers.out; self.fast(answers, out=lambda text, see=None, end=True, quiet=False: text); turn = self.ask('one'); settled(t); self.fast(answers, out=now); n = len(t.steps); t.service.engine.again(turn)
        got = t.until(lambda: [p for p in t.steps[n:] if p.get('again')]); self.assertEqual([r[2] for r in got[0]['rows']], ['OUT  one. And more.']); self.assertEqual(self.saved('response')[0][0], 'You said one. And more.'); t.end()

    def test_the_built_in_engine_has_no_second_way_to_show_an_answer(self):
        """The keeper holds still here, so whatever is shown or counted would come from the other one."""
        t = self.start(); t.draws = False; k = t.service.keeper
        with unittest.mock.patch.object(k, 'do_show', lambda c: None): self.ask('one'); settled(t); time.sleep(5); self.assertEqual(([p for p in t.steps if p.get('again')], t.fired('not_shown')), ([], (0, 0)))
        t.end()

    def test_a_lost_answer_is_shown_by_one_alone_and_not_when_the_rule_is_switched_off(self):
        t = self.start(); t.draws = False; turn = self.ask('one'); t.until(lambda: t.fired('not_shown') == (1, 1)); self.assertEqual((len([p for p in t.steps if p.get('again')]), len(inside.StandIn.asked), t.says), (1, 1, []))
        t.care.desk.paused.add('not_shown'); n = len(t.steps); self.ask('two'); settled(t); time.sleep(4.5); self.assertEqual(([p for p in t.steps[n:] if p.get('again')], t.fired('not_shown')), ([], (1, 1))); t.end()

    def test_while_nothing_may_go_out_the_page_gets_nothing_and_the_model_goes_on(self):
        with unittest.mock.patch.object(answers, 'out', lambda text, see=None, end=True, quiet=False: text if end else ''):
            t = self.start(); turn = self.ask('one'); self.assertEqual(self.whole(turn), 'You said one. And more.'); self.assertFalse([p for p in t.steps if 'stream' in p]); self.assertIn('The first text came.', [r[1] for r in replies.timeline(t.service.keeper.states[turn])]); t.end()

    def test_a_sentence_that_is_held_back_is_shown_when_nothing_more_comes(self):
        """After a message that reads as an order the last sentence waits for the next one. The model falls silent: what it wrote is judged as at the end of an answer. Half a sentence still waits."""
        said, mill = {'one': 'The first part stands here.', 'two': 'I have ordered your shoes.', 'three': 'The first part stands here. I have orde', 'four': 'It is a mill. It stands at the river.'}, 'It is a mill. It stands at the river.'
        def words(this, q, *a):
            yield engine.Step(said[q.split()[-1]], False, 1, 20.0, 5)
            if this.halt.wait(3.5): raise engine.Stopped()
            if 'three' not in q: yield engine.Step('\n', False, 2, 20.0, 5)   # the end of a line is the end of a sentence, also of half a one
            this.halt.wait(20); raise engine.Stopped()
        self.fast(answers, out=self.real); t = self.start(); self.fast(replies, _gap=lambda p: 2); self.fast(inside.StandIn, words=words)
        for q, first, then in (('one', [], 'The first part stands here.'), ('two', [], 'The AI model wrote'), ('three', ['The first part stands here.'], ''), ('four', ['It is a mill.'], mill)):
            with self.subTest(q):
                n = len(t.steps); self.ask('And Stop ' + q); got = lambda: [p['stream'].strip() for p in t.steps[n:] if p.get('stream')]; time.sleep(1); self.assertEqual(got(), first); time.sleep(3.5); new = {*got()} - {*first}   # the space that comes after it takes nothing away again
                self.assertEqual(len(new), bool(then), got()); self.assertIn(then, ''.join(new)); self.assertIn(then, got()[-1]); self.assertNotIn('ordered your', str(got())); t.do(action='stop'); settled(t); self.assertIn(then or first[0], self.saved('response')[-1][0])
        t.end()

    def test_a_number_in_the_question_ends_no_answer_and_takes_no_text_away(self):
        """Three were asked for, and forty come, each of them another one."""
        whole = 'Here you are.' + ''.join('\n%d. Town %s lies at the river %s and has a market.' % (n, 'abcdefgh'[n % 8] * 3 + str(n * 7), 'klmnopqr'[n % 7] * 3 + str(n * 13)) for n in range(1, 41))
        def say(this, q, messages, limit, think):
            inside.StandIn.asked.append(q)
            for part in whole.splitlines(True): yield engine.Step(part, False, 1, 20.0, 5)
            yield engine.Step('', False, 1, 20.0, 5)
        self.fast(inside.StandIn, words=say); t = self.start(); turn = self.ask('Name 3 towns.'); settled(t); self.assertEqual((self.saved('response')[0][0], len(inside.StandIn.asked), t.service.keeper.states[turn]['outcome']), (whole.replace('Here is', 'OUT '), 1, 'complete')); t.end()

    def test_the_answer_of_a_lookup(self):
        t = self.start(); turn = self.ask('one'); self.whole(turn); s = t.service; run = dict(id=900, turn=turn, mode='Turn', steps=[], saved=[]); done = threading.Event()
        def ends():
            with s.store.db as db: db.execute('update turns set response=null where id=?', (turn,))
            with unittest.mock.patch.multiple(s.chat.agent, finish=lambda *a: None): s.chat.over.put((run, 'You said two.', 'done')); pages = s.chat.ends_now()
            done.set(); return pages
        s.later(ends); self.assertTrue(done.wait(10)); self.assertEqual(self.saved('response')[-1][0], 'OUT  two.'); self.clean(t); t.end()


class Host(Case):
    """What the window does about a service that is there and does not answer."""
    def test_both_copies_of_the_rules_say_the_same(self):
        for c in json.loads((ROOT / 'contracts/cases.json').read_text('utf-8'))['watch']:
            watch = Watch()
            with self.subTest(c['name']): self.assertEqual([watch.next(*l[:4]) for l in c['looks']], [l[4] for l in c['looks']])

    def test_a_service_that_stands_still_is_ended_and_the_text_is_not_lost(self):
        w = self.window(['insert', 'before', 'hang', 1], watch=20); self.typed(w, 'one'); mid = number(); w.ask('one', mid=mid); self.again(w); self.assertEqual((w.ends, w.saved(), self.drafts(w)), (1, [], ['one']))
        w.post(action='askStatus', mid=mid); self.assertEqual(w.receipt(mid)['status'], 'unknown'); w.ask('one', mid=mid); w.done(); self.assertEqual((w.asked(), len(w.restarts)), (['one'], 1))

    def test_a_model_that_is_stuck_is_no_fault_of_the_service(self):
        """The window ends the service for its own silence alone, so the two never do the same."""
        w = self.window(['model', 'before', 'hang', 1], watch=20); w.ask('one'); w.until(lambda: w.asked()); time.sleep(6); self.assertEqual((w.ends, len(w.restarts)), (0, 0)); w.post(action='stop'); w.until(lambda: not w.open)

    def test_what_may_take_long_is_quick_nowhere(self):
        known = {*RULES['service'], *RULES['native'], ''}; self.assertLessEqual(Watch.QUICK, known)
        for name in ('load', 'exportChats', 'importChats', 'backupMake', 'backupRestore'): self.assertNotIn(name, Watch.QUICK); self.assertIn(name, {**RULES['service'], **RULES['picked']})


@unittest.skipUnless(shutil.which('node'), 'needs Node')
class ThePage(unittest.TestCase):
    """page/reply.js, the Mac's own file, which looks after a message from Send to the receipt: the part that decides, with a made-up clock and no window."""
    PLAY = '''
const run = script => {
  let state = null; const out = [], feed = (now, e) => { let did; [state, did] = replyPage(state, e, now); for (const c of did) { if (c.do === 'ask' || c.do === 'restore') out.push([now, c.do, '']); if (c.do === 'line') out.push([now, 'line', c.code]) } }
  feed(0, {kind: 'send', mid: 'm', room: 1}); feed(0, {kind: 'typed', empty: true})
  for (let now = 1; now < 13; now++) { for (const [at, what] of script) if (at === now) feed(now, what === 'back' ? {kind: 'back'} : {kind: 'receipt', mid: 'm', status: what}); feed(now, {kind: 'tick'}) }
  return out
}
console.log(JSON.stringify({runs: SCRIPTS.map(run), says: REPLY_SAY, number: replyMid()}))'''

    def test_the_page_and_the_service_decide_the_same(self):
        script = (ROOT / 'page/reply.js').read_text('utf-8'); part = script[:script.index('const reply={')]
        scripts = [[], [[1, 'accepted_saved']], [[3, 'accepted_saved']], [[1, 'rejected']], [[3, 'unknown']], [[9, 'unknown']], [[3, 'cannot_tell'], [9, 'waiting_for_model']], [[9, 'awaiting_consent']], [[1, 'accepted_in_memory'], [2, 'rejected']], [[1, 'back']], [[7, 'back'], [9, 'unknown']]]
        p = subprocess.run([shutil.which('node'), '-'], input=part + 'const SCRIPTS = ' + json.dumps(scripts) + self.PLAY, capture_output=True, text=True, encoding='utf-8', timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr[-2000:]); got = json.loads(p.stdout); self.assertRegex(got['number'], replies.MID)
        for one, seen in zip(scripts, got['runs'], strict=True): self.assertEqual(seen, self.shared(one), one)
        for code, text in got['says'].items(): self.assertEqual(text, replies.words(code))

    def test_what_the_page_posts_is_taken(self):
        """Every form of message that reply.js sends by itself is one of contracts/bridge.json."""
        for m in (dict(action='askStatus', mid=number()), dict(action='undrawn', turn=1), dict(action='snapshot'), dict(action='draft', id=1, text='x'), *(dict(action='replyDo', do=d, turn=1, room=1, gen=1) for d in ('stop', 'wait')), dict(action='replyDo', do='happened', turn=1), dict(action='replyDo', do='forget', turn=1), dict(action='unsent', text='x', mid=number(), room=1)):
            with self.subTest(m['action']): contract.page(json.dumps(m).encode())

    def shared(self, script):
        """The same with page() of replies.py, which the page of the Mac app uses."""
        state, out = None, []
        def feed(now, **event):
            nonlocal state
            state, commands = replies.page(state, event, None, now)
            for c in commands:
                if c['do'] in ('ask', 'restore'): out.append([now, c['do'], ''])
                if c['do'] == 'line': out.append([now, 'line', c['code']])
        feed(0, kind='send', mid='m', room=1); feed(0, kind='typed', empty=True)
        for now in range(1, 13):
            for at, status in script:
                if at == now: feed(now, kind='back') if status == 'back' else feed(now, kind='receipt', mid='m', status=status)
            feed(now, kind='tick')
        return out


if __name__ == '__main__': unittest.main()
