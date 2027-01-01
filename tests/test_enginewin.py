"""The built-in engine joined to the service (service/enginewin.py): the real loop of the service, a real history and real threads, with a stand-in for the person's model (test_answers.py) and one for the page,
which draws and answers as page/engine.js and host/adapter.js do (pageplay.py). Each time that a model was asked is counted, so “it came back without a new answer” is counted, not believed. What a real engine decides is in
engines/demos.py; here none is asked."""
import contextlib, io, json, pathlib, sqlite3, threading, time, types, unittest, unittest.mock

import test_answers as base
from test_answers import ROOT, StandIn
import engine, enginewin, health
from pageplay import Page


class Case(base.Answers):
    """The folder and the stand-ins of test_answers.py, with none of its tests."""
    def start(self):
        t = Page(ROOT / 'upstream/store.py'); self.addCleanup(lambda: t.out.closed or t.end()); t.do(action='load'); t.until(lambda: t.room); self.t = t; return t
    def ask(self, q, **more):
        t = self.t; t.do(**(dict(action='ask', q=q, room=t.room, files=[]) | more)); return self.saved('id')[-1][0]
    def whole(self, turn): self.t.until(lambda: turn in self.t.stood); return next(r[2] for r in self.t.rows if r[0] == turn)
    def fast(self, module, **names): p = unittest.mock.patch.multiple(module, **names); p.start(); self.addCleanup(p.stop)

for name in [n for n in dir(Case) if n.startswith('test_')]: setattr(Case, name, None)


class Repairs(Case):
    def test_an_answer_that_is_not_on_the_page_comes_back_without_a_new_one(self):
        t = self.start(); real = enginewin.page.Drawn.look; self.fast(enginewin.page.Drawn, look=lambda this, where: (setattr(this, 'late', 2), real(this, where))[1])
        t.draws = False; turn = self.ask('one'); t.until(lambda: t.fired('not_shown')[1], 25); t.quiet()
        self.assertEqual(self.whole(turn), 'You said one. And more.'); self.assertEqual((len(StandIn.asked), len(self.saved())), (1, 1)); self.assertEqual(t.fired('not_shown'), (1, 1)); self.assertEqual(t.says, [])
        got = t.care.made(turn, t.room); self.assertEqual([v['state'] for v in got['did']], ['done'], got); t.end()

    def test_an_answer_that_was_drawn_fires_nothing(self):
        t = self.start(); turn = self.ask('one'); self.whole(turn); t.quiet(); time.sleep(1.5); self.assertEqual((t.care.desk.counts, t.says, len(StandIn.asked)), ({}, [], 1)); t.end()

    def test_a_hidden_window_is_no_fault(self):
        """The person sees nothing there, so nothing is late, and nothing is drawn again."""
        t = self.start(); t.on = False; t.send(action='seen', on=False); t.draws = False; turn = self.ask('one'); t.until(lambda: not t.service.answers.job); time.sleep(1.5)
        self.assertEqual((t.service.engine.drawings.open[turn]['waited'], t.care.desk.counts), (0, {})); t.end()

    def test_a_model_that_broke_off_is_loaded_anew_and_goes_on_once(self):
        """It is one answer to one message: what was there stays, and the same model writes the rest."""
        t = self.start(); turn = self.ask('one broken'); self.assertEqual(self.whole(turn), 'You said one broken. And more.\n\nHere is the rest.'); t.quiet()
        self.assertEqual((StandIn.loads, len(StandIn.asked), len(self.saved()), t.says), (2, 2, 1, [])); self.assertIn('Asked the same model once more', str(t.care.made(turn, t.room))); t.end()

    def test_a_failure_that_comes_again_is_not_tried_for_ever(self):
        """The same model is asked once more for a message, whatever else goes wrong, and the person hears of it once, in the line."""
        t = self.start()
        with unittest.mock.patch.object(StandIn, 'words', lambda this, *a: (StandIn.asked.append(1), (_ for _ in ()).throw(engine.EngineError(engine.BROKEN)))[1]):
            line = lambda: [r['line'] for r in t.steps_of('reply') if 'line' in r][-1:]
            self.ask('one'); t.until(lambda: line() and line()[0]['text'].startswith('The model ended unexpectedly.') and not t.service.answers.job); t.quiet(); self.assertEqual(len(StandIn.asked), 2); time.sleep(4)
            self.assertEqual((len(StandIn.asked), len(self.saved()), t.says, [a['do'] for a in line()[0]['actions']]), (2, 1, [], ['again', 'other_model', 'happened']))
        t.end()

    def test_stop_of_the_person_is_never_repaired(self):
        t = self.start(); self.ask('endless'); t.until(lambda: any('on ' in p.get('stream', '') for p in t.steps)); t.do(action='stop'); t.until(lambda: not t.service.answers.job); time.sleep(1)
        self.assertEqual((len(StandIn.asked), len(self.saved()), t.care.desk.counts), (1, 1, {})); t.end()

    def test_a_circle_keeps_what_was_said_and_the_model_is_asked_once_more(self):
        """answers.py itself ends such an answer; the engine only knows of it. The second one goes round, too, and that is the end."""
        t = self.start(); turn = self.ask('endless circles'); t.until(lambda: not t.service.answers.job, 60); t.quiet(); text = self.whole(turn)
        self.assertIn('You said endless circles.', text); self.assertEqual((len(StandIn.asked), t.fired('repeats'), t.fired('repeats_at_once')), (2, (0, 0), (1, 0)))
        self.assertIn('Ended an answer that repeated itself', str(t.care.made(turn, t.room))); t.end()

    def test_a_chat_that_the_page_cannot_draw_is_sent_again(self):
        t = self.start(); turn = self.ask('one'); self.whole(turn); t.quiet(); t.rows = []; t.breaks = True; t.do(action='select', id=t.room); t.until(lambda: t.fired('page_refused')[0]); t.until(lambda: t.rows, 15)
        self.assertEqual(len(StandIn.asked), 1); t.end()

    def test_a_text_that_could_not_be_saved_is_saved_later(self):
        t = self.start(); real, full = t.service.store.db, [True]
        class Db:
            def __getattr__(self, n): return getattr(real, n)
            def __enter__(self): real.__enter__(); return self
            def __exit__(self, *a): return real.__exit__(*a)
            def execute(self, sql, *a):
                if full[0] and sql.startswith('update turns set partial=null,response'): raise sqlite3.OperationalError('database is locked')
                return real.execute(sql, *a)
        t.service.store.db = Db(); turn = self.ask('one'); t.until(lambda: t.fired('unsaved')[0]); full[0] = False; t.until(lambda: self.saved()[-1][1]); t.quiet()
        self.assertEqual((self.whole(turn), len(StandIn.asked)), ('You said one. And more.', 1)); t.service.store.db = real; t.end()

    def test_what_windows_does_not_have_is_not_offered(self):
        t = self.start(); care = t.care; have = set(care.mender.all)
        for name in ('reload_page', 'restart_voice', 'restart_service', 'safe_mode', 'make_file_again', 'resume_download', 'test_model'): self.assertIsNone(getattr(care, name)); self.assertNotIn(name, have)
        for name in ('show_again', 'save_again', 'continue_once', 'ask_again', 'restart_engine'): self.assertIn(name, have)
        for r in t.engine_does('view')['ok']['rules']: self.assertIn(r['group'], 'ABCDEF')
        t.end()

    def test_the_engine_is_told_everything_that_it_may_choose_from(self):
        """With the short list of what this app can do, too, no fact and no repair is left out of a request as too long."""
        t = self.start(); t.until(lambda: t.care.mind); mind, care = t.care.mind, t.care; build = mind.X.Context(self.book(mind), lambda: dict(system='windows', online=False, off=[], also=[])).build; facts = [dict(v, n=n) for n, v in enumerate(mind.look(), 1)]
        for rule in care.desk.all.values():
            if not rule['wants_model']: continue
            mends = [dict(n=300 + n, name=n_, about=care.M.ABOUT[n_]) for n, n_ in enumerate(('free_engine', 'show_again', 'save_again', 'restart_engine'), 1)]
            r = build(dict(goal=enginewin.H['GOALS'][True] % rule['title'], limits=list(enginewin.H['LIMITS']), event=dict(kind=rule['on'], revision=0, seen=dict(place='other')), observations=facts, tools=[], repairs=mends,
                           checks=[dict(n=201, what='The last step did what it was for, as the app itself sees it.')], left=dict(steps=6, seconds=180), may=list(mind.B.KINDS)))
            self.assertEqual((len(r['observations']), len(r['repairs']), r.left_out), (len(facts), 4, []), rule['id'])
        t.end()

    def book(self, mind): book = mind.X.Book(ROOT / 'engine/abilities.json'); book.known |= enginewin.ordinary(); return book

    def test_a_rule_that_is_off_does_nothing_after_the_next_start_too(self):
        t = self.start(); self.assertIn('ok', t.engine_does('rule', id='cut', do='off')); t.end(); t = self.start()
        self.assertEqual(next(r['state'] for r in t.engine_does('view')['ok']['rules'] if r['id'] == 'cut'), 'off'); self.ask('one broken'); t.quiet(); time.sleep(1); self.assertEqual((len(StandIn.asked), t.fired('cut')), (1, (0, 0))); t.end()

    def test_a_copy_without_the_rules_answers_as_before(self):
        real = pathlib.Path.is_file
        with unittest.mock.patch.object(pathlib.Path, 'is_file', lambda p: p.name != 'triggers.json' and real(p)): t = self.start()
        turn = self.ask('one'); self.assertEqual(self.whole(turn), 'You said one. And more.'); v = t.engine_does('view')['ok']; self.assertEqual((v['engine']['state'], v['rules']), ('off', None)); t.end()


class Temporary(Case):
    def test_no_way_through_a_temporary_chat_leaves_words(self):
        """After each way, and in the middle of it, the bytes of all files are read, as after a crash at that moment."""
        t = self.start(); word = 'Zimtstern'; none = lambda why: self.assertEqual(self.holding(word), [], why); real = enginewin.page.Drawn.look
        t.room = t.do(action='new', temp=True)[0]['current']; self.whole(self.ask(f'one {word}')); t.quiet(); none('an ordinary answer')
        turn = self.ask(f'{word} broken'); t.until(lambda: turn in t.stood and not t.service.answers.job); t.quiet(); time.sleep(1.5); t.quiet(); none('it broke off')
        self.assertNotIn('text_lost', t.care.desk.counts); self.assertTrue(all(r[2].count(f'You said {word} broken.') < 2 for r in t.rows if r[2]), t.rows); self.assertIn(f'You said {word} broken.', next(r[2] for r in t.rows if r[0] == turn))
        turn = self.ask(f'endless {word}'); t.until(lambda: 'on 3 ' in t.service.answers.job.text); time.sleep(1.2); none('while it is written'); t.do(action='stop'); self.whole(turn); t.quiet(); none('stopped')
        with unittest.mock.patch.object(enginewin.page.Drawn, 'look', lambda this, where: (setattr(this, 'late', 2), real(this, where))[1]):
            t.draws = False; turn = self.ask(f'two {word}'); t.until(lambda: t.fired('not_shown')[1], 25); t.quiet(); none('drawn once more')
        t.draws = True; self.assertIn(word, self.whole(turn))
        for n in range(4): self.whole(self.ask(f'the same {word}'))
        t.quiet(); none('asked again and again'); self.assertEqual(t.care.mind.asked(t.room) if t.care.mind else [], [])
        t.care.onmain(lambda: t.service.engine.write(turn, (f'put back {word}', None, None))); t.until(lambda: any('put back' in (r[2] or '') for r in t.rows)); none('put back')
        t.end(); none('closed'); t = self.start(); t.quiet(); none('after a new start'); t.end()

    def test_what_the_service_wrote_itself_is_never_lost(self):
        """answers.py keeps the whole text of an answer that broke off, also when it writes its sources in another form."""
        t = self.start(); turn = self.ask('one broken'); self.assertEqual(self.whole(turn), 'You said one broken. And more.\n\nHere is the rest.'); t.quiet(); self.assertEqual((len(self.saved()), t.care.lost), (1, {})); self.assertNotIn('text_lost', t.care.desk.counts); t.end()


class Pointing(Case):
    """What the engine decided is made up here. It does nothing by itself: a button, or a text with its source, and a press begins the repair."""
    passed = tuple(r['id'] for r in json.loads((ROOT / 'service/triggers.json').read_text('utf-8'))['rules'] if r['wants_model'] and r['id'] in enginewin.WATCHED); asks, points = 1, False   # as if it had shown for each that it helps. points: see enginehost.Mind
    def after(self, **decided):
        """Five times the same error, and this decision about it."""
        t = self.start(); t.until(lambda: t.care.mind); m = t.care.mind; self.whole(self.ask('one')); t.quiet(); self.assertIsNotNone(t.service.answers.loaded.held); now = lambda: dict(system='windows', online=False, off=[], also=[])
        m.at = dict(ok=True, kept=False, items=dict(abilities=ROOT / 'engine/abilities.json')); m.book = m.X.Context(m.helps(m.at), now); m.passed, m.points = self.passed, self.points; m.proven, m.settle, self.told = lambda: True, lambda: None, []
        def solve(event, goal, limits, broker, stop, **more): self.told.append(dict(event=event, goal=goal, offered=sorted(m.repairs(event)), helps=m.context(event, goal), **more)); return dict(dict(state='left', proven=None, trace=[], used={}, refs=[], does=[]), **decided)
        m.brain = types.SimpleNamespace(solve=solve, state=lambda: dict(state='resting', checking=False), known={'4b': dict(sha256='1' * 64, engine='made up', quant='')}, bad={}, leave=lambda: None, tick=lambda: False, close=lambda: None); real = t.service.store.manage
        def broken(x):
            if x['action'] in ('feedback', 'select'): raise OSError('[WinError 1455] The paging file is too small for this operation to complete')
            return real(x)
        with unittest.mock.patch.object(t.service.store, 'manage', broken), contextlib.redirect_stderr(io.StringIO()):
            for n in range(5): t.do(**(dict(action='select', id=t.room) if n % 2 else dict(action='feedback', id=t.rows[-1][0], value='helpful')))
        t.until(lambda: t.says); t.quiet(); self.assertEqual(len(self.told), self.asks); return t

    def test_a_repair_is_a_button_and_begins_with_a_press(self):
        t = self.after(state='ask', does=['free_engine', 'reload_page', 'erase']); v = t.says[-1]; self.assertEqual((v['options'], v['offer']), ([[0, 'Let go of the unused model']], True)); self.assertEqual(self.told[0]['offered'], ['free_engine'])
        self.assertIsNotNone(t.service.answers.loaded.held, 'nothing happened by itself'); t.press(0); t.until(lambda: t.fired('errors')[1]); self.assertIsNone(t.service.answers.loaded.held); t.until(lambda: t.says[-1] != v); self.assertIn('I let go of an AI model that nobody used', [s for s in t.says if s][-1]['text']); t.end()

    TEXT = dict(state='evidence', refs=[dict(n=1, text='Without free space DENBOX cannot save chats.', **{'from': 'the help, “The disk is full”'})], say='My own words')
    def test_a_text_that_it_points_to_does_not_count(self):
        """Not in this version, for no rule, as on the Mac. What the rule itself offers stands there."""
        t = self.after(**self.TEXT); v = t.says[-1]; self.assertNotIn('Without free space', v['text']); self.assertNotIn('My own words', v['text']); self.assertEqual(v['options'], [[0, 'Let go of the unused model']]); self.assertEqual(t.care.desk.left['pointed'], 1); t.end()

    def test_a_text_is_shown_with_its_source_and_nothing_else_of_the_engine(self):
        """What would be shown if it counted. Nothing in the app switches it on."""
        self.points = True; t = self.after(**self.TEXT); v = t.says[-1]
        self.assertIn('This may help. From the help, “The disk is full”: “Without free space DENBOX cannot save chats.”', v['text']); self.assertNotIn('My own words', v['text']); self.assertEqual(v['options'], [[0, 'Let go of the unused model']], 'what the rule itself offers stands below it'); t.end()

    def test_an_engine_that_has_not_shown_that_it_helps_is_not_asked(self):
        """What may help stands there as a button of the rule, and the press is the person's."""
        self.passed, self.asks = (), 0; t = self.after(state='ask', does=['free_engine']); v = t.says[-1]; self.assertEqual((v['options'], v['offer']), ([[0, 'Let go of the unused model']], True)); self.assertIsNotNone(t.service.answers.loaded.held, 'nothing happened by itself'); t.end()

    def test_what_a_press_repaired_is_offered_at_once_the_next_time(self):
        self.asks = 1; t = self.after(state='ask', does=['free_engine']); t.press(0); t.until(lambda: t.fired('errors')[1]); ways = lambda: t.engine_does('view')['ok']['procedures']; t.until(ways); t.quiet()
        self.assertEqual([(w['name'], w['worked'], w['on']) for w in ways()], [('The same error comes back', 1, True)]); job = types.SimpleNamespace(rule=t.care.desk.all['errors']); known = lambda can: t.care.mind.known(job, can)
        self.assertEqual(known({'free_engine'})[1][0], ('Let go of the unused model', 'free_engine')); self.assertIsNone(known(set()), 'only what can be done now')
        m = t.care.mind; m.repairing, m.offered = job, [dict(name='free_engine')]; e = dict(id='e-1', kind='app.error', origin='app', revision=0, room=None, turn=None, seen={})   # the engine is not told of it: it did not help it
        self.assertEqual([r for r in m.context(e, 'x') if r.get('own') or 'Let go of the unused model' in r['text']], []); m.repairing = None
        t.engine_does('procedure', id=ways()[0]['id'], do='off'); self.assertIsNone(known({'free_engine'})); t.engine_does('procedure', id=ways()[0]['id'], do='forget'); self.assertEqual(ways(), []); t.end()

    def test_a_sentence_without_a_repair_has_one_button(self):
        """The text of the help for the cause that the program wrote, or the page of Preferences that the sentence names. Each is there in this app."""
        t = self.after(); t.care.onmain(lambda: t.care.told(dict(state='told', say='The same error came back several times.', rule='errors', origin=self.told[0]['event']['origin'], room=None, turn=None, more=0, ask=None, options=[]))); t.until(lambda: t.says[-1] and t.says[-1].get('help')); self.assertEqual((t.says[-1]['options'], t.says[-1]['help']), ([], 'which-model')); say = lambda rule, text, state='told': t.care.way(dict(rule=rule, origin='app', state=state, say=text)); pages = enginewin.H['PAGES'].values()
        t.care.texts.clear(); self.assertEqual(say('errors', 'Preferences, Diagnostics can write a report.'), dict(page='Diagnostics')); self.assertEqual(say('errors', 'Nothing more.'), {}); have = {a['id'] for a in json.loads((ROOT / 'page/help.json').read_text('utf-8'))['articles']}
        for r in t.care.desk.all.values():
            v = say(r['id'], r['then']['say']); self.assertTrue(not v or v.get('help') in have or v.get('page') in pages, (r['id'], v))
        t.end()

    def test_what_it_reads(self):
        """What the program wrote, and the help in the words of this app: never the lines that say what was tried on Windows."""
        t = self.after(); got = self.told[0]; self.assertEqual([q['from'] for q in got['here']], ['the message of the error']); self.assertIn('paging file', got['here'][0]['text'])
        self.assertTrue(got['helps']); self.assertEqual({r['kind'] for r in got['helps']}, {'help'})
        for r in got['helps']: self.assertTrue(r['from'].startswith('the help, “'), r); self.assertNotRegex(r['text'], r'\b5\d{10}\b|commit')
        t.end()

    def test_what_is_switched_off_is_not_told_as_if_it_were_there(self):
        t = self.after(); m = t.care.mind; off = lambda: set(t.care.onmain(m.off)); self.assertEqual(off(), set(), 'what was never set up is not switched off'); t.care.onmain(lambda: t.service.store.prefs.update({'chat.web': 'Never', 'comporder': 'Off'}))
        self.assertEqual(off(), {'feature.web_search', 'feature.web_page', 'feature.browse', 'feature.compcontrol'}); self.assertIs(t.engine_does('view')['ok']['asks'], False, 'no rule of this app asks an outside AI by itself'); t.end()

    def test_documents_only_when_the_person_uses_them(self):
        t = self.after(); m, event = t.care.mind, dict(room=t.room); self.assertIsNone(m.documents(dict(room=None))); self.assertIsNone(m.documents(event)); t.do(action='pref', key='knowledge', value='1'); found = [dict(name='Plan.pdf', page=3, text='words', added=1.0, doc=7)] * 5
        with unittest.mock.patch.object(t.service.shelf, 'find', lambda q, docs=None: (found, {})): self.assertEqual(m.documents(event)('plan', 2), [dict(name='Plan.pdf', page=3, text='words', added=1.0)] * 2)
        t.end()


class Learning(Case):
    def switches(self): return self.t.engine_does('view')['ok']['allowed']

    def test_the_two_switches_are_off_at_the_start_and_none_stands_for_another(self):
        t = self.start(); self.assertEqual(self.switches(), dict(research=False, outside=False))
        for what in ('research', 'outside'):
            self.assertEqual(t.engine_does('allow', what=what, on=True)['ok']['allowed'], dict(research=False, outside=False) | {what: True}); t.engine_does('allow', what=what, on=False)
        t.engine_does('allow', what='research', on=True); t.end(); t = self.start(); self.assertEqual(self.switches(), dict(research=True, outside=False)); t.end()

    def test_what_is_remembered_reaches_the_next_question_and_goes_with_its_chat(self):
        t = self.start(); turn = self.ask('Remember that my dog is called Zimtstern.', typed=True); self.whole(turn); t.until(lambda: any('learn' in p for p in t.steps)); view = t.engine_does('view')['ok']['memory']; self.assertEqual(len(view), 1); self.assertIn('Zimtstern', view[0]['text'])
        self.whole(self.ask('What is my dog called?')); self.assertIn('Zimtstern', base.told(StandIn.asked[-1]))
        room = t.room; t.do(action='new'); t.do(action='trash', ids=[room]); t.do(action='purge', ids=[room]); self.assertEqual(t.engine_does('view')['ok']['memory'], []); self.assertEqual([f for f in self.holding('Zimtstern') if f.startswith(('m', 'c', 'e'))], []); t.end()

    def test_what_leaves_the_pc_with_and_without_the_parts_for_cloud_answers(self):
        """The app that is given out has no cloud answers. A question to the web is possible there all the same, and what has to stay stays."""
        t = self.start(); side, turn = t.service.engine, self.ask('one'); t.quiet(); t.engine_does('allow', what='research', on=True); event = dict(kind='app.error', origin='turn:%d' % turn, turn=turn, revision=0); missing = unittest.mock.patch.object(enginewin.cloud, 'shared', side_effect=enginewin.cloud.Trouble('not in this copy'))
        def looks():
            with unittest.mock.patch.object(side.learn.research, 'connected', lambda: True): return t.care.onmain(lambda: side.learn.looks(event))
        def change(sql): t.care.onmain(lambda: (t.service.store.db.execute(sql), t.service.store.db.commit()))
        for kept in (contextlib.nullcontext(), missing):
            with kept:
                self.assertTrue(looks())
                for do, undo in (("update rooms set temp=1", "update rooms set temp=0"), ("update rooms set local='case'", "update rooms set local=''"), ("update turns set kind='import'", "update turns set kind=''"), ("update turns set known=0", "update turns set known=1")): change(do); self.assertFalse(looks(), do); change(undo)
        t.end()

    def test_a_question_that_waited_is_looked_up_once_and_only_if_somebody_still_wants_it(self):
        """In flight mode nothing goes out. Afterwards only the words of the question do, and what comes back has its source, its time and an end. The web is made up."""
        t, asked = self.start(), []; place = lambda *a, **k: [(0, 0, 0, '', ('93.184.216.34', 443))]; web = enginewin.turnwin.PUBLIC['Web']; page = b'<html><title>Canberra, the capital city of Australia</title><p>Canberra is the capital city of Australia since the year 1913.</p></html>'
        found = lambda q: (asked.append(q), [('Canberra', 'x', 'https://en.wikipedia.org/wiki/Canberra')])[1]
        made = lambda: web(services=[('Made up', found)], fetch=lambda *a: (200, {'content-type': 'text/html'}, page), resolve=place)
        class Shut:
            def __init__(self, *a, **k): pass
            def ask(self, *a, **k): raise enginewin.turnwin.BROWSE['Trouble']('The browser could not be started.')
            def close(self): pass
        old = dict(enginewin.turnwin.PUBLIC), dict(enginewin.turnwin.BROWSE); self.addCleanup(lambda: (enginewin.turnwin.PUBLIC.update(old[0]), enginewin.turnwin.BROWSE.update(old[1]), enginewin.flight.turn(on=False))); enginewin.turnwin.PUBLIC['Web'], enginewin.turnwin.BROWSE['Window'] = made, Shut
        load = enginewin.macparts.load; free = lambda n: (v := load(n)) and (v if n != 'robots.py' else dict(v, Robots=lambda: v['Robots'](fetch=lambda *a: (404, {}, b''), resolve=place))); self.fast(enginewin.macparts, load=free)   # nothing real is asked
        learn = t.service.engine.learn; t.engine_does('allow', what='research', on=True); enginewin.flight.turn(on=True); rooms = []
        for q in ('capital city of Australia', 'highest mountain of Austria', 'longest river of France'): learn.wait(q, self.ask(q)); t.quiet(); rooms.append(t.room); t.do(action='new'); t.until(lambda: t.room not in rooms)
        t.do(action='trash', ids=rooms[1:]); t.do(action='purge', ids=rooms[2:]); self.assertEqual([q['question'] for q in t.engine_does('view')['ok']['waiting']], ['capital city of Australia', 'highest mountain of Austria']); self.assertEqual((learn.resume(), asked), ([], []))
        enginewin.flight.turn(on=False)
        with unittest.mock.patch.object(learn.research, 'connected', lambda: True), unittest.mock.patch('socket.create_connection', side_effect=AssertionError('something was contacted')): got = learn.resume()
        self.assertEqual([r['state'] for r in got], ['found', 'dropped'], got);  self.assertEqual(asked, ['capital city of Australia']); v = t.engine_does('view')['ok']; self.assertEqual(v['waiting'], [])
        self.assertEqual([k['source'] for k in v['knowledge']], ['https://en.wikipedia.org/wiki/Canberra'], v['knowledge']); self.assertTrue(all(k['fetched'] < k['until'] for k in v['knowledge'])); self.assertEqual(learn.resume(), []); t.end()

    def test_pages_are_read_one_after_the_other(self):
        """Nobody waits for them. A site that says it is too busy is asked once more after a longer pause, and never a third time; any other no stays one."""
        seen, inside, stop = [], [], threading.Event()
        class Refused(Exception): busy = False
        class Pages:
            def __init__(self, stop): self.stop = stop
            def search(self, text): return [text]
            def read(self, address):
                inside.append(address); seen.append((address, time.monotonic(), len(inside))); time.sleep(.02); inside.remove(address); n = sum(a == address for a, *_ in seen)
                if address == 'gone' or address == 'always busy' or address == 'busy' and n == 1: e = Refused(address); e.busy = address != 'gone'; raise e
                return address
        self.fast(enginewin, PAUSE=.1, BUSY=.3); web = enginewin.calm(dict(Pages=Pages, Refused=Refused))['Pages'](stop); self.assertEqual(web.search('x'), ['x']); began, got = time.monotonic(), {}
        def read(a):
            try: got[a] = web.read(a)
            except Refused as e: got[a] = e
        all_ = [threading.Thread(target=read, args=(a,)) for a in ('one', 'busy', 'always busy', 'gone')]; [x.start() for x in all_]; [x.join(20) for x in all_]
        self.assertEqual((got['one'], got['busy']), ('one', 'busy')); self.assertTrue(isinstance(got['always busy'], Refused) and isinstance(got['gone'], Refused)); self.assertEqual(sorted(a for a, *_ in seen), ['always busy'] * 2 + ['busy'] * 2 + ['gone', 'one'])
        self.assertEqual({n for *_, n in seen}, {1}); self.assertGreater(seen[0][1] - began, .09); self.assertTrue(all(b[1] - a[1] > (.3 if a[0] == b[0] else .1) for a, b in zip(seen, seen[1:])), seen)
        stop.set(); self.fast(enginewin, PAUSE=60); began = time.monotonic(); web.read('one'); self.assertLess(time.monotonic() - began, 5, 'Stop ends the pause')

    def test_what_was_looked_up_goes_with_the_same_question_without_a_connection(self):
        t = self.start(); side = t.service.engine; found = unittest.mock.patch.object(side.learn, 'found', lambda: True)
        for line, again, want in ((False, None, True), (True, None, False), (True, 7, True)):
            with found, unittest.mock.patch.dict(enginewin.turnwin.TURN['ONLINE'], connected=lambda line=line: line): self.assertEqual(side.known(dict(replace=again) if again else {}), want)
        self.assertFalse(side.known(dict(replace=7)), 'nothing was looked up'); t.end()

    def test_words_that_were_put_in_are_not_the_person(self):
        """Only what was typed by hand counts as said by the person; what was pasted does not switch anything on or stay by itself."""
        t = self.start(); self.whole(self.ask('Remember that my dog is called Zimtstern.', typed=False)); t.quiet(); self.assertEqual(t.engine_does('view')['ok']['memory'], []); self.assertEqual(self.switches(), dict(research=False, outside=False)); t.end()

    def test_the_file_of_what_is_remembered(self):
        """Its place comes from the host, which asked for it in a window of Windows. The page can name none."""
        self.fast(enginewin.places, write=lambda path, data, picked=False: pathlib.Path(path).write_bytes(data)); t = self.start(); self.assertEqual(t.engine_does('export')['ok'], dict(saved=False)); at = self.home / 'kept.json'; t.send(action='engineSave', id=7, path=str(at)); t.until(lambda: 7 in t.dev); self.assertEqual(t.dev[7].get('ok'), dict(saved=True), t.dev[7]); json.loads(at.read_text('utf-8')); t.end()

    def test_a_message_that_is_not_understood_changes_nothing(self):
        t = self.start()
        for op, data in (('view', '[1]'), ('view', '{'), ('allow', '{"what":"all","on":true}'), ('allow', '{"what":"research","on":1}'), ('nothing', '{}'), ('__class__', '{}'), ('drawn', '{"turn":1}')):
            t.send(action='engine', op=op, id=9, data=data); t.until(lambda: 9 in t.dev); self.assertIn('error', t.dev.pop(9), (op, data))
        self.assertEqual(self.switches(), dict(research=False, outside=False)); t.end()


class Around(Case):
    def test_the_log_holds_no_text(self):
        """A mistake inside is written down as its kind and its place."""
        said = io.StringIO()
        with contextlib.redirect_stderr(said):
            try: raise ValueError(base.SECRET)
            except ValueError as e: enginewin.noted(e)
        line = said.getvalue().strip(); self.assertNotIn(base.SECRET, line); self.assertRegex(line, r'^engine: ValueError at test_enginewin\.py:\d+$'); self.assertTrue(health.KNOWN.fullmatch('service: ' + line))

    def test_closing_in_the_middle_leaves_no_thread(self):
        t = self.start(); self.ask('endless'); t.until(lambda: any('on ' in p.get('stream', '') for p in t.steps)); t.end(); self.assertTrue(t.service.engine.over.is_set())

    def test_nothing_goes_on_when_nothing_happens(self):
        """No look at a clock and no word to the page while the app stands open."""
        t = self.start(); self.whole(self.ask('one')); t.quiet(); t.until(lambda: not [x for x in threading.enumerate() if isinstance(x, threading.Timer)]); n = len(t.steps); time.sleep(2); self.assertEqual(len(t.steps), n); self.assertFalse([x for x in threading.enumerate() if isinstance(x, threading.Timer)]); t.end()


if __name__ == '__main__': unittest.main()
