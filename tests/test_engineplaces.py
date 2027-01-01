"""Every rule that the page of the built-in engine lists on Windows can begin in this app, from the place that sends its event. The real loop of the service runs with a real history and real threads. Made up: the person's model
(test_answers.py), the page (pageplay.py), and how much memory and disk is free. Moved: some clocks, by minutes. Where a model outside the PC is meant, the answer of the stand-in counts as one of it."""
import contextlib, io, json, pathlib, sqlite3, time, types, unittest, unittest.mock

import test_enginewin as base
from test_answers import StandIn
import engine, enginewin, replies, replywin

SEEN = set()


class Places(base.Case):
    def test_both_lists_of_these_rules_say_the_same(self):
        """What replywin.py carries out is what the engine leaves to it. An answer of a model that runs elsewhere, and its sentences, count here too."""
        self.assertEqual(replywin.BOOKED, enginewin.H['OWNED'])

    def comes(self, *rules, sooner=0):
        """These rules begin. sooner: their pause is so many seconds shorter."""
        t, end = self.t, time.monotonic() + 25; d = t.care.desk
        for rule in rules:
            while not t.fired(rule)[0]:
                self.assertLess(time.monotonic(), end, (rule, d.counts, dict(d.left), t.says))
                if sooner and (w := next((w for (i, o), w in list(d.waits.items()) if i == rule), None)): w[0] -= sooner; sooner = 0; t.care.onmain(t.care.arm); t.care.onmain(lambda: d.tick(False))
                time.sleep(.05)
            SEEN.add(rule)

    def plays(self, *words, **last):
        """The next answer is these words, or an error."""
        def said(this, q, messages, limit, think):
            StandIn.asked.append(1)
            for n, w in enumerate(words, 1):
                if isinstance(w, Exception): raise w
                if w is None:
                    while not this.halt.wait(.02): pass
                    raise engine.Stopped()
                yield engine.Step(w, False, n, last.get('speed', 20.0), 5)
            yield engine.Step('', last.get('thought', False), 9, last.get('speed', 20.0), 5, last.get('cut', False))
        self.fast(StandIn, words=said)

    def whole_ask(self, q): turn = self.ask(q); self.t.until(lambda: not self.t.service.answers.job); return turn
    def new(self): self.t.room = self.t.do(action='new')[0]['current']

    def test_how_an_answer_ends(self):
        self.start(); gone = engine.EngineError(engine.BROKEN)
        self.plays('Bread needs flour. ', gone); self.whole_ask('one'); self.comes('cut')
        self.new(); self.t.service.engine.app['breaker'].worked(); self.plays(gone); self.whole_ask('two'); self.comes('nothing_came')
        self.new(); self.t.service.engine.app['breaker'].worked(); self.plays('A long answer that reached', cut=True); self.whole_ask('three'); self.comes('at_the_limit')
        self.new(); self.plays('Here it is:\n```py\nx = 1\n'); self.whole_ask('four'); self.comes('odd_end')
        self.new(); self.plays('Bread \ufffd\ufffd needs \ufffd flour.'); self.whole_ask('five'); self.comes('odd_letters')
        self.new(); self.plays('The same words come for every question, whatever it is about, and that is more than eighty letters long.'); self.whole_ask('six'); self.whole_ask('seven'); self.comes('same_answer')
        self.t.end()

    def test_little_memory_and_too_much_thinking(self):
        t = self.start(); self.plays('It begins. ', engine.EngineError(engine.BROKEN)); self.fast(enginewin.Side, sense=lambda s: dict(pressure=4, heat=None)); self.whole_ask('one'); self.comes('no_room')
        self.new(); t.service.engine.app['breaker'].worked(); self.plays(thought=True, cut=True); self.whole_ask('two'); self.comes('endless_thinking')
        t.end()

    def test_after_failures_nothing_is_asked_by_itself(self):
        t = self.start(); self.plays(engine.EngineError(engine.BROKEN))
        for n in range(3): self.whole_ask('question %d' % n)
        self.comes('engine_down'); t.end()

    def test_a_model_outside_the_pc(self):
        t = self.start(); real = enginewin.Side.begins
        def outside(side, job): side.away.append(job.turn); real(side, job)
        self.fast(enginewin.Side, begins=outside); gone = engine.EngineError(engine.BROKEN); self.plays('Half of it. ', gone); self.whole_ask('one'); self.comes('cut_by_hand'); self.new(); self.plays(gone); self.whole_ask('two'); self.comes('nothing_by_hand'); self.assertEqual(len(StandIn.asked), 2, 'nothing was asked a second time')
        self.new(); self.plays(None); self.ask('three'); self.silent(1900, 'stuck_away'); self.assertEqual(len(StandIn.asked), 3)
        near = dict(why='', model=dict(runtime='ollama')); self.assertEqual(t.care.whose(1), 'far')
        with unittest.mock.patch.object(enginewin.routes, 'decide', lambda *a: near): self.assertEqual(t.care.whose(t.rows[-1][0]), 'near')   # Ollama and LM Studio, which servers.py asks only on this PC
        t.do(action='stop'); t.end()

    def seconds(self, n): time.sleep(n)

    def silent(self, seconds, rule, spent=None, stage=None, wait=True):
        t = self.t; job = t.until(lambda: t.service.answers.job); t.until(lambda: job.turn in t.care.turns); n = [0.0]
        def used(this): n[0] += 0 if spent is None else spent; return n[0]
        StandIn.spent = used; self.addCleanup(lambda: StandIn.__dict__.get('spent') and delattr(StandIn, 'spent'))
        k = t.service.keeper; t.until(lambda: k.states.get(job.turn, {}).get('attempt'))
        def moved():
            """replywin.py measures the silence, and its clock is what is moved here. Its next beat looks at the model, and some seconds later once more."""
            s = k.states[job.turn]; k.states[job.turn] = dict(s, **{c: s[c] - seconds for c in replies.CLOCKS if s[c] is not None}); turn = t.care.turns[job.turn]; turn.stage = stage or turn.stage or 'writing'; k.feed(job.turn, 'tick')
        t.care.onmain(moved); wait and self.comes(rule); return job

    def test_silence(self):
        t = self.start(); self.plays('A word. ', None); self.ask('one'); t.until(lambda: t.service.answers.job and t.service.answers.job.text); self.silent(100, 'silent_note'); t.do(action='stop'); t.until(lambda: not t.service.answers.job)
        self.new(); self.plays(None); self.ask('two'); self.silent(70, 'long_reading', 5, 'reading'); t.do(action='stop'); t.until(lambda: not t.service.answers.job)
        self.new(); self.plays('A word. ', None); self.ask('three'); t.until(lambda: t.service.answers.job and t.service.answers.job.text); self.silent(300, 'stuck'); t.until(lambda: len(StandIn.asked) == 4); t.do(action='stop'); t.until(lambda: not t.service.answers.job); self.assertEqual((len(StandIn.asked), t.fired('stuck')[0]), (4, 1)); t.end()

    def test_an_answer_that_goes_round(self):
        """With enough words before the circle it goes on from there, otherwise it is asked anew."""
        self.start(); before = 'Bread needs flour, water, salt and a little time. The flour can be wheat or rye, as you like it. The dough rests in a bowl under a cloth until it has grown, and then it goes into the oven for most of an hour. '
        self.plays(before, *['It is done when it sounds hollow. '] * 60); self.whole_ask('one'); self.comes('repeats')
        self.new(); self.t.service.engine.app['breaker'].worked(); self.plays(*['on and on and '] * 200); self.whole_ask('two'); self.comes('repeats_at_once'); self.t.end()

    def test_a_rule_that_is_switched_off_says_nothing_and_does_nothing(self):
        """Each by its own switch. With the one for a model that hangs the answer is ended all the same, but not asked again."""
        t = self.start(); k = t.service.keeper; self.plays('A word. ', None); t.care.desk.paused.add('silent_note'); turn = self.ask('one'); t.until(lambda: t.service.answers.job and t.service.answers.job.text); self.silent(70, 'silent_note', wait=False); self.seconds(8)
        self.assertEqual((k.states[turn]['line'][0], k.said(t.room)['text'], t.fired('silent_note')[0]), ('quiet_still', '', 0)); t.do(action='stop'); t.until(lambda: not t.service.answers.job)
        t.care.desk.paused.add('stuck'); self.new(); turn = self.ask('two'); t.until(lambda: t.service.answers.job and t.service.answers.job.text); self.silent(300, 'stuck', wait=False); t.until(lambda: not t.service.answers.job); self.assertEqual((len(StandIn.asked), k.states[turn]['why'], t.fired('stuck')[0]), (2, 'stalled', 0)); t.end()

    def test_a_second_try_that_works_is_counted_for_its_rule(self):
        t = self.start(); gone = engine.EngineError(engine.BROKEN)
        for first, rule in ((['Bread needs flour. ', gone], 'cut'), ([gone], 'nothing_came')):
            left = [first, ['And water.']]; self.plays(); self.new()
            def said(this, q, messages, limit, think):
                StandIn.asked.append(1)
                for w in left.pop(0):
                    if isinstance(w, Exception): raise w
                    yield engine.Step(w, False, 1, 20.0, 5)
                yield engine.Step('', False, 9, 20.0, 5, False)
            self.fast(StandIn, words=said); self.whole(self.ask('two')); self.assertEqual(tuple(t.fired(rule)[:2]), (1, 1), rule)
        t.end()

    def test_no_sign_at_all(self):
        t = self.start(); self.fast(enginewin.Side, step=lambda *a: None); self.plays(None); self.ask('one'); self.comes('no_sign', sooner=60); t.do(action='stop'); t.end()

    def test_what_the_page_shows(self):
        t = self.start(); real = enginewin.page.Drawn.look; self.whole(self.ask('one')); room = t.room
        with unittest.mock.patch.object(enginewin.page.Drawn, 'look', lambda this, where: (setattr(this, 'late', 2), real(this, where))[1]): t.draws = False; self.ask('two'); self.comes('not_shown'); t.quiet()
        t.draws = True; self.new(); t.until(lambda: t.room != room); t.rows = []; t.breaks = True; t.do(action='select', id=room); self.comes('page_refused'); t.quiet()
        t.do(action='select', id=room); send = t.send; t.send = lambda **b: send(**(b | dict(room=room + 100)) if b['action'] == 'seen' and 'ask' in b else b); self.ask('three'); self.comes('wrong_chat'); t.end()

    def test_what_cannot_be_written(self):
        t = self.start(); real, why = t.service.store.db, ['database is locked']
        class Db:
            def __getattr__(self, n): return getattr(real, n)
            def __enter__(self): real.__enter__(); return self
            def __exit__(self, *a): return real.__exit__(*a)
            def execute(self, sql, *a):
                if why[0] and sql.startswith(('update turns set partial=null,response', 'update rooms set draft')): raise (sqlite3.DatabaseError if 'malformed' in why[0] else sqlite3.OperationalError)(why[0])
                return real.execute(sql, *a)
        t.service.store.db = Db()
        with contextlib.redirect_stderr(io.StringIO()):
            self.ask('one'); self.comes('unsaved', sooner=15); t.service.store.db = real; t.until(lambda: self.saved()[-1][1]); t.quiet(); t.service.store.db = Db(); why[0] = 'database disk image is malformed'; self.ask('two'); self.comes('unsaved_damaged'); why[0] = ''
            t.quiet(); keep = t.service.keep
            def locked(): t.service.fresh = None; t.service.keep = keep; raise sqlite3.OperationalError('database is locked')
            t.service.keep = locked; t.send(action='draft', room=t.room, text='typed'); self.comes('typed_unsaved')
            manage = t.service.store.manage
            def broken(x):
                if x['action'] == 'select': raise sqlite3.OperationalError('database is locked')
                if x['action'] == 'feedback': raise OSError('made up')
                return manage(x)
            t.service.store.manage = broken; t.do(action='select', id=t.room); self.comes('database_locked', sooner=10)
            for n in range(5): t.do(action='feedback', id=t.rows[-1][0], value='helpful')
            self.comes('errors'); t.service.store.manage = manage
        t.service.store.db = real; t.end()

    def test_the_pc(self):
        level = [1]; self.fast(enginewin.Side, sense=lambda s: dict(pressure=level[0], heat=None)); t = self.start(); self.whole(self.ask('one')); t.quiet(); level[0] = 2; look = lambda: t.care.onmain(t.care.look); look(); self.comes('memory_short'); t.quiet()
        level[0] = 1; look(); t.until(lambda: not t.service.answers.loaded.held); self.plays('A word. ', None); self.new(); self.ask('two'); level[0] = 4; look(); self.comes('memory_critical'); t.do(action='stop'); t.until(lambda: not t.service.answers.job)
        t.care.disk = 0
        with unittest.mock.patch.object(enginewin.shutil, 'disk_usage', lambda p: types.SimpleNamespace(free=3e9, total=1e12, used=9e11)): look(); self.comes('disk_full')
        t.end()

    def test_often_and_slow(self):
        t = self.start()
        for n in range(4): self.whole(self.ask('What does a sourdough need?'))
        self.comes('asked_often'); self.new()
        for n in range(2): self.whole(self.ask('ordinary %d' % n))
        self.plays('A slow answer. ', speed=5.0)
        for n in range(3): self.whole(self.ask('slow %d' % n))
        self.comes('slow'); t.end()

    def test_a_message_that_is_looked_up(self):
        t = self.start(); e = t.service.engine; turn = self.ask('one'); self.whole(turn); agent = t.service.chat.agent; job = types.SimpleNamespace(); run = dict(id=7, turn=turn, steps=[dict(n=1, name='chat_step', target='', state='done', detail='read')], mode='Chat', waiting=dict(ask=3))
        t.on = False; t.send(action='seen', on=False); t.until(lambda: not e.on); self.fast(enginewin, OFTEN=.2)
        with unittest.mock.patch.object(agent, 'run', run):
            t.service.answers.job = job; t.care.onmain(lambda: e.follow(job)); t.until(lambda: t.care.waited); t.care.waited = (t.care.waited[0], t.care.waited[1] - 130); self.comes('approval_waits'); t.service.answers.job = None; time.sleep(.5)
        t.care.onmain(lambda: e.task(run, 'Bread \ufffd\ufffd needs \ufffd flour.')); self.comes('letters_by_hand'); t.end()

    def test_what_the_last_time_left(self):
        t = self.start(); self.ask('one'); self.saved(); t.quiet(); room = t.room; t.end()
        with contextlib.closing(sqlite3.connect('history.db')) as db: db.execute("update turns set response=null,partial='The first half' where room=?", (room,)); db.commit()
        self.start(); self.comes('left_open'); self.t.end()

    def test_the_engine_itself(self):
        t = self.start(); mind = t.care.mind or t.until(lambda: t.care.mind); at = lambda kind: t.care.onmain(lambda: mind.take(dict(ok=False, kind=kind, say='', kept=False))); at('changed'); self.comes('inner_damaged'); at('fails'); self.comes('inner_fails'); t.end()

    def test_z_the_page_lists_these_rules_and_no_other(self):
        t = self.start(); listed = {r['id'] for r in t.engine_does('view')['ok']['rules']}; t.end(); self.assertEqual(listed, set(enginewin.WATCHED))
        if len(SEEN) > 20: self.assertEqual(SEEN & enginewin.WATCHED, enginewin.WATCHED, 'every one of them began in the tests above')   # when only this test runs, none did


if __name__ == '__main__': unittest.main()
