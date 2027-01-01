"""The hands of replies.py on Windows. replies.py is the same file as in the Mac app and decides about every answer: what is said while nothing comes, whether the model is asked once more, whether a saved answer is
shown again. Here is what it needs to see, and what is done when it says so. docs/REPLIES.md has the whole way of a message.

Everything but verdict() and follow() runs on the first thread of the service, which also hears Stop. So nothing that was decided is begun after a Stop. No model is ever asked about any of this, and no words of a chat are
kept here: only the marks of messages, their numbers and times. One timer runs, and only while an answer is on its way or is not yet drawn.

Two things that are easily taken for one: a receipt says what became of a message on its way in. What a step outside came to, such as a form that was sent, is never in it. That comes only from the record of the gate that
let the step out (follow), and from the ledger of the app where there is one (known_steps). Either of them is enough for nothing to be tried again. It is only read here, and nothing that a model writes is asked about it. Neither number is ever used for the other."""
import collections, contextlib, hashlib, json, queue, re, sqlite3, sys, threading, time

import answers, enginewin, folder, ledgerwin, replies as R

KEPT, KEY = 30, 'replies'   # so many receipts are remembered, in this row of the settings. A receipt has no words, only a mark of them
SWITCH = 'replies.repair'   # 'Off', as in the Mac app: nothing is asked again by itself. What is said, Stop and showing a saved answer stay
SETTLE = 6                  # seconds between two looks at the processor time of the model
STATE, STATES = 'reply:', 50   # a row of the settings for each of the last answers: how it stands, without a word of the chat
DONE = dict(verified='confirmed', confirmed='confirmed', canceled='rejected', cancelled='rejected', declined='rejected', failed='rejected')   # what the gate says of a step. Everything else is not known
# The rules of the built-in engine that are carried out here, as replyhost.py of the Mac app has them: why a try ended -> the rule where words were there, and where none were.
OWNED = dict(stalled=('stuck', 'stuck'), exit=('cut', 'nothing_came'), broke=('cut', 'nothing_came'), late=('cut', 'nothing_came'), empty=('nothing_came',) * 2, reasoning=('endless_thinking',) * 2, memory=('no_room',) * 2, context_full=('no_room',) * 2, loop=('repeats', 'repeats_at_once'))
SHOWN = 'not_shown'
NOTES = dict(quiet='silent_note', quiet_still='silent_note', quiet_moving='silent_note', reading='long_reading', reading_part='long_reading')   # a sentence of the line -> its rule, whose switch turns this sentence off and not the looking after
HAND = ('stuck_away', 'cut_by_hand', 'nothing_by_hand')   # the person is asked instead of a second try
BOOKED = frozenset((*(r for pair in OWNED.values() for r in pair), SHOWN, *NOTES.values(), *HAND))   # OWNED of enginehost.py is the same
WHOLE = re.compile(r'.*(?:(?<![.!?…।])[.!?…।]+["”’»*_)\]]*(?=\s|\Z)|[。！？][”」』）]*)', re.S)   # up to the end of the last whole sentence, as in replyhost.py
FAULTS = ('exit', 'broke', 'late', 'memory', 'stalled')   # what counts for the breaker


def sound(s):
    """Whether this is a state of this version. A row can come out of anywhere."""
    try:
        return set(R._new({}, 0)) <= set(s) and s['v'] == R.VERSION and all(type(s[k]) is int for k in ('turn', 'gen', 'room')) and s['phase'] in R.PHASES and s['outcome'] in (None, *R.OUTCOMES) and isinstance(s['effects'], dict) and all(
            isinstance(r, list) and len(r) == 3 and type(r[0]) is int and isinstance(r[1], str) and isinstance(r[2], dict) and all(type(v) in (int, str, type(None), bool) for v in r[2].values()) for r in s['log'])
    except (KeyError, TypeError): return False


def resting(s):
    """A state as it is written down. Its times count from the start of this PC and say nothing after the next one, so only whether there was one is kept; the line is made anew, and the mark of the model's place is for a second try, which never begins after a new start."""
    return dict(s, line=None, route=None, last=0, **{k: None if s[k] is None else 0 for k in R.CLOCKS})


def awake(s, now):
    """The same state after a new start: every time that was set begins now, and the list of what happened goes on behind its last time."""
    return dict(s, last=now, lead=max([r[0] for r in s['log']] + [s['lead']]), **{k: None if s[k] is None else now for k in R.CLOCKS})


def noted(e): print('replies:', type(e).__name__, file=sys.stderr, flush=True)


class Keeper:
    """One for the open data folder."""
    def __init__(self, service):
        self.s, self.clock, self.states, self.names, self.opened, self.offers, self.auto = service, time.monotonic, collections.OrderedDict(), {}, {}, {}, {}
        self.deciding, self.rule, self.taken, self.at, self.timer, self.looks, self.plain, self.line, self.closed = False, 'stuck', None, None, None, {}, set(), (None, ''), False
        self.fetched = set()   # answers that were missing on the page and were shown again from here
        self.trying, self.noted, self.hand = {}, {}, {}   # answer -> the rule of its second try, until it is known how that ended; answer -> the rules whose sentence it had; chat -> (answer, rule) where the person was asked instead
        self.spent, self.kept, self.steps = set(), {}, queue.SimpleQueue()   # messages whose one second try was made for a lookup; what stands on the disk of each state; steps outside that were not looked at yet
        store = service.store; self.receipts = collections.OrderedDict(); store.prefs.pop(KEY, None)
        with contextlib.suppress(sqlite3.Error, ValueError, TypeError, AttributeError):
            row = store.db.execute('select v from settings where k=?', (KEY,)).fetchone()
            for r in json.loads(row[0]) if row else (): self.receipts[r['mid']] = r | dict(saved=True)
        insert, wait, unwait = store.insert, store.wait, store.unwait
        def inserted(*a, commit=True, **k):
            """The receipt is written in the same step as the message, so there is never one without the other."""
            turn = insert(*a, commit=False, **k); self.stored(turn, k.get('room') or (a[3] if len(a) > 3 else None) or store.current, a[0])
            if commit: store.db.commit()
            return turn
        def waited(q, files, skill='', room=None, why=''):
            if self.taken and not why: self.write('waiting_for_model', None, room or store.current)
            return wait(q, files, skill, room, why)
        def unwaited(room=None):
            for mid in [m for m, r in self.receipts.items() if r['status'] == 'waiting_for_model' and r['room'] == (room or store.current)]: del self.receipts[mid]
            self.persist(); return unwait(room)
        store.insert, store.wait, store.unwait = inserted, waited, unwaited
        self.follow(service.chat.agent.journal)

    @property
    def side(self): return self.s.engine
    @property
    def care(self): c = self.side.care; return c if isinstance(c, enginewin.Care) else None   # the built-in engine, if it is there
    @property
    def job(self): return self.s.answers.job

    # ---------------------------------------------------------------- the receipt of a message
    @contextlib.contextmanager
    def taking(self, x):
        """While this message is taken in."""
        self.taken = dict(mid=x['mid'], mark=R.digest(self.kept_words(x)), room=x.get('room')) if x.get('mid') else None
        try: yield
        finally: self.taken = None

    @staticmethod
    def kept_words(x):
        """The message with the words that the chat keeps of it. Its mark is made from them, and so is the mark of the same message when it comes again, also after a new start."""
        return dict(x, q=folder.out(x.get('q') or '')[0])

    def known(self, x):
        """Pages, if this very message came before, or if its number is none. None: it is a new one."""
        if x.get('mid') is None: return None
        had = self.receipt(x['mid'])
        if not had and R.MID.fullmatch(x['mid']): return None
        got, _ = R.admit(had, self.kept_words(x), 'rejected')
        return [self.told(got)] + ([self.s.store.packet()] if got['status'] != 'rejected' else [])

    def receipt(self, mid):
        """What was said to this message, or None. A receipt for a message that is not there after all counts for nothing."""
        r = self.receipts.get(mid)
        if r and r['turn'] is not None and not self.s.store.db.execute('select 1 from turns where id=?', (r['turn'],)).fetchone(): del self.receipts[mid]; return None
        return r

    def stored(self, turn, room, q):
        if self.taken: return self.write('accepted_in_memory' if self.s.answers.temporary(room) else 'accepted_saved', turn, room)
        r = next((r for r in self.receipts.values() if r['status'] == 'waiting_for_model' and r['room'] == room), None)
        w = r and self.s.store.waits(room)   # it stops waiting in this same step, before or after. Another message of this chat, such as one that is asked again, does not take its place
        if r and (not w or w['q'].strip()[:12000] in (q, '')): r.update(status='accepted_saved', turn=turn); self.persist()

    def write(self, status, turn, room):
        t = self.taken; self.receipts[t['mid']] = dict(mid=t['mid'], mark=t['mark'], status=status, room=room, turn=turn, revision=self.revision(turn), saved=status != 'accepted_in_memory'); self.receipts.move_to_end(t['mid'])
        while len(self.receipts) > KEPT: self.receipts.popitem(last=False)
        self.persist()

    def persist(self):
        """In the step that is open. A receipt from a temporary chat stays in memory."""
        self.s.store.db.execute('insert or replace into settings values(?,?)', (KEY, json.dumps([{k: v for k, v in r.items() if k != 'saved'} for r in self.receipts.values() if r['saved']])))

    def revision(self, turn):
        r = turn is not None and self.s.store.db.execute('select count(*) from turns v join turns t on v.room=t.room and v.slot=t.slot where t.id=? and v.id<=t.id', (turn,)).fetchone(); return r[0] if r else 1

    def answer(self, x, pages):
        """The receipt for the message that was just taken in, by what has become of it."""
        if x.get('mid') is None: return []
        r = self.receipt(x['mid'])
        if not r: r = dict(mid=x['mid'], status='awaiting_consent' if any('cloudAsk' in p for p in pages) else 'rejected', room=x.get('room'), turn=None, revision=None, why=next((p['notice'] for p in pages if p.get('notice')), ''))
        return [self.told(r)]

    def told(self, r): return dict(reply=dict(receipt={k: r.get(k) for k in ('mid', 'status', 'turn', 'room', 'revision', 'why')} | (dict(again=True) if r.get('again') else {})))

    def status(self, mid):
        """askStatus. All that came before it has been done by now, so what is not known never came."""
        try: r = self.receipt(mid)
        except sqlite3.Error as e: noted(e); return [self.told(dict(mid=mid, status='cannot_tell'))]
        return [self.told(r | dict(again=True) if r else dict(mid=mid, status='unknown'))] + ([self.s.store.packet()] if r and r['room'] == self.s.store.current else [])

    # ---------------------------------------------------------------- what is seen goes in, what is to be done comes out
    def policy(self, turn):
        own = self.auto.get(turn, False)   # whether DENBOX AI runs this model itself: another program and the cloud are never asked a second time
        return dict(auto=own and self.s.store.prefs.get(SWITCH) != 'Off' and not self.off(self.rule), degraded=self.side.app['breaker'].state == 'DEGRADED', look=False)

    def off(self, rule):
        """Whether the person switched this rule of the built-in engine off, or took it away. It counts here, too."""
        care = self.care; return bool(care) and (rule in care.desk.paused or rule in care.desk.removed)

    def book(self, rule, turn, what):
        """What was done here for an answer, for the counts of the rule and “How this answer was made”. what: 'fired', 'mended', 'failed' or 'stopped'."""
        if rule and self.care: self.care.booked(rule, turn, what)

    def by_hand(self, turn, cause, asked):
        """No second try, because the model runs outside or steps or a legal case are part of it: the person is asked. What they press then is booked for the same rule (begins)."""
        if not asked or cause not in ('stalled', 'exit', 'broke', 'late', 'empty'): return
        s = self.states[turn]; rule = 'stuck_away' if cause == 'stalled' and not self.auto.get(turn) else 'cut_by_hand' if s['base'] + s['text'] else 'nothing_by_hand'
        self.hand[s['room']] = turn, rule; self.book(rule, turn, 'fired')

    def feed(self, turn, kind, **k):
        """Reports an event. What replies.py wants done is done before this returns."""
        if self.closed or kind != 'accept' and turn not in self.states: return []
        s, out = R.reduce(self.states.get(turn), dict(k, kind=kind, turn=turn), self.policy(turn), self.clock())
        self.states[turn] = s
        for c in out:
            try: getattr(self, 'do_' + c['do'], self.nothing)(c)
            except Exception as e: noted(e)   # what cannot be shown or looked at costs no answer
        self.note(turn); self.speak(s['room'], any(c.get('fresh') for c in out)); self.arm(); return out

    def arm(self):
        """One timer, for the next moment at which something is due."""
        now = self.clock(); wait = min((d for t, s in self.states.items() if (d := R.due(s, self.policy(t), now)) is not None), default=None)
        if wait is None or self.closed or not self.s.later: return
        at = now + max(.05, wait)
        if self.at is not None and self.at <= at + .05: return
        if self.timer: self.timer.cancel()
        def go(): self.s.later(lambda: self.beat(at))
        self.at, self.timer = at, threading.Timer(at - now, go); self.timer.daemon = True; self.timer.start()

    def beat(self, at):
        if self.at != at or self.closed: return []
        self.at = self.timer = None
        if self.job: self.queues(self.job)
        if self.job: self.rest(self.job)
        for t in list(self.states):
            if R.due(self.states[t], self.policy(t), self.clock()) is not None: self.feed(t, 'tick')
        self.arm(); return []

    def rest(self, job):
        """Nothing new has come for a while. truth.py holds the last sentence back after a message that reads as an order, because what comes next can change what it means. Nothing comes: so it is judged as if the answer ended there, and shown. If more comes after all, answers.progress() judges it again together with that."""
        s = self.states.get(job.turn)
        if not s or not s['text'] or not R.active(s) or job.see is None or job.linked or job.stopped or job.rested == (text := job.words()) or R._quiet(s, self.clock()) < R._gap({**R.POLICY, **self.policy(job.turn)}): return
        job.rested = text; m = WHOLE.match(text)
        if not m or text.count('```') % 2 or job.room != self.s.store.current: return   # only up to the end of the last whole sentence
        now, there = answers.out(m[0], job.see, True).strip(), answers.out(text, job.see, False).strip()
        if there.startswith(now): return
        def show():
            if self.job is not job or job.stopped or job.words() != text: return []
            job.stood = text.rstrip(), now; return [dict(stream=now)]
        self.side.emits(show)

    # ---------------------------------------------------------------- the life of an answer
    def begins(self, job, x):
        """The message is stored, and its answer is on its way."""
        if x.get('replace'): self.feed(x['replace'], 'edited')
        last, rule = self.hand.pop(job.room, (None, None))
        if rule and (x.get('replace') == last or x.get('made') and (x.get('q') or '').startswith(enginewin.H['CONTINUE'])): self.trying[job.turn] = rule   # the person pressed what the line offered
        self.names[job.turn], self.auto[job.turn] = job.entry.get('name', ''), self.side.ours(job.turn); store = self.s.store
        self.feed(job.turn, 'accept', mid=x.get('mid'), room=job.room, revision=self.revision(job.turn), route=hashlib.sha256(repr((job.key, job.path, job.context)).encode()).hexdigest()[:16], away=bool(job.yes), temp=job.temp,
                  voice=x.get('style') == 'Spoken', wanted=not job.circles, case=self.legal(job.room), deep=store.prefs.get('depth') == 'Deep', mounted=job.room == store.current and self.side.on); self.queues(job)
        while len(self.states) > STATES: self.drop(next(iter(self.states)))

    def legal(self, room):
        """Whether this chat belongs to a legal case. There nothing is repeated or put together by itself."""
        r = self.s.store.db.execute('select project,local from rooms where id=?', (room,)).fetchone(); return bool(r) and ((r[0] or '').startswith('Case: ') or 'case' in (r[1] or ''))

    def queues(self, job):
        """The thread of the model may still be with something else, as the end of the last answer or the test of a downloaded model. That is said again with every beat, for as long as it is so."""
        s = self.states.get(job.turn)
        if self.closed or job is not self.job or not s or s['attempt'] or s['outcome'] is not None: return
        self.feed(job.turn, 'queued', gen=job.gen)

    def runs(self, job): self.feed(job.turn, 'begun', gen=1, phase='loading' if job.path else 'thinking'); return []

    def step(self, v, job):
        """What the page is told of an answer: its words so far, or what the model does."""
        if v.get('stream') is not None and job.text: self.feed(job.turn, 'text', gen=job.gen, start=0, end=len(job.text), useful=len(''.join(job.text.split())))
        elif text := v.get('status'):
            phase = next((p for p, w in (('preparing', ('Reading the attached', 'Reading the files of', 'Searching')), ('loading', ('Loading', 'Checking the model', 'Starting')), ('reading', ('Reading',)), ('thinking', ('Thinking', 'Waiting'))) if text.startswith(w)), None)
            if phase: self.feed(job.turn, 'phase', gen=job.gen, phase=phase)

    def read(self, job, done, gen): self.feed(job.turn, 'work', gen=gen, done=done, unit='prompt_tokens'); return []

    def repeats(self, job, seems):
        """Whether the answer seems to repeat itself. Only a line says it: nothing is ended and nothing goes."""
        self.feed(job.turn, 'loop', gen=job.gen, how='likely', sure=False, seems=seems); return []

    def verdict(self, job, how, keep=None):
        """On the thread of the model, whose try has just ended without its end: the command with which it goes on, or None. Whoever pressed Stop meanwhile has the last word."""
        done = queue.SimpleQueue()
        def go():
            try: done.put(self.decide(job, how, keep))
            except Exception as e: noted(e); done.put(None)
            return []
        self.s.later(go)
        while True:
            try: return done.get(timeout=.05)
            except queue.Empty:
                if job.stopped: return None

    def decide(self, job, how, keep):
        if job is not self.job or job.stopped or job.turn not in self.states or job.turn in self.spent: return None
        self.effects(); self.asks_ledger(job.turn); self.deciding = True   # its program has ended already
        self.rule = {'loop': 'repeats' if (keep or 0) >= R.POLICY['least'] else 'repeats_at_once', 'memory': 'no_room', 'reasoning': 'endless_thinking', 'exit': 'cut' if job.text.strip() else 'nothing_came', 'cut': 'stuck'}.get(how, 'nothing_came')
        try:
            if how == 'loop': self.feed(job.turn, 'loop', gen=job.gen, how='suffix', keep=keep, sure=True)
            elif how != 'cut': self.feed(job.turn, 'ended', gen=job.gen, how=how, chars=len(job.text))
            c, s = self.opened.pop(job.turn, None), self.states[job.turn]
            if not c or not R.valid(s, c): return None
            if c['cause'] in FAULTS: self.side.app['breaker'].failed()   # a try that failed counts, also when the next one works
            self.feed(job.turn, 'begun', gen=c['gen'], command=c['id'], phase='loading'); self.trying[job.turn] = self.rule; self.book(self.rule, job.turn, 'fired'); job.gen, job.cut, job.repaired = c['gen'], False, True
            job.turned.set(); job.turned = threading.Event(); return c
        finally: self.deciding, self.rule = False, 'stuck'

    def spend(self):
        """A lookup asks the model in several steps (turnwin.Mind). On its thread: whether the one second try of this message is still there. It is used up with this."""
        job = self.job; s = job and self.states.get(job.turn)
        if not s or job.stopped or s['repairs'] or job.turn in self.spent or not self.steps.empty() or any(v in ('dispatch_started', 'outcome_unknown') for v in s['effects'].values()) or not (p := self.policy(job.turn))['auto'] or p['degraded']: return False
        self.spent.add(job.turn); return True

    def may_repair(self, turn):
        """For the other repairs of mend.py: they share the one try of a message."""
        s = self.states.get(turn); return not s or turn not in self.spent and not s['repairs'] and s['outcome'] not in ('cancelled', 'external_unknown') and self.policy(turn)['auto']

    def over(self, job):
        """answers.finish(): nothing more comes from the model."""
        s = self.states.get(job.turn)
        if not s or s['outcome'] is not None: return
        how = 'stopped' if job.stopped else 'handed' if job.handed not in ('', 'answer') and not job.why else 'exit' if job.broke else 'whole' if job.whole and not job.stats.get('cut') else 'limit' if job.whole else 'empty' if job.empty else 'invalid'
        self.deciding = True
        try: self.feed(job.turn, 'ended', gen=job.gen, how=how, chars=len(job.text), files=False)
        finally: self.deciding = False
        if c := self.opened.pop(job.turn, None): self.feed(job.turn, 'repair_failed', command=c['id'], why='not_begun')   # nobody is there any more who could begin it

    def saved(self, turn, text): self.effects(); self.asks_ledger(turn); self.feed(turn, 'saved', chars=len(text))
    def cannot(self, turn, why): self.feed(turn, 'save_failed', why=why)
    def shown(self, turn):
        self.feed(turn, 'shown', plain=turn in self.plain); self.plain.discard(turn)
        if turn in self.fetched: self.fetched.discard(turn); self.book(SHOWN, turn, 'mended')

    def stop(self):
        """First of all, so that nothing that waits begins any more."""
        self.effects(); self.deciding = True
        try:
            for t in [t for t, s in self.states.items() if R.active(s)]: self.asks_ledger(t); self.feed(t, 'stop')
        finally: self.deciding = False
        self.opened.clear()

    def withdrawn(self):
        for t in [t for t, s in self.states.items() if R.active(s) and s['away']]: self.feed(t, 'revoked', what='outbound')

    def gone(self, turns):
        """These messages were deleted, and what is noted about them goes with them."""
        for t in turns:
            self.deciding = True   # answers.after() ends the answer whose message is gone
            try: self.feed(t, 'deleted')
            finally: self.deciding = False
            self.drop(t)
        if lost := [m for m, r in self.receipts.items() if r['turn'] in set(turns)]:
            for m in lost: del self.receipts[m]
            self.persist()

    # ---------------------------------------------------------------- steps outside, such as a form that is sent
    def follow(self, journal):
        """Hears every line that the gate writes, on the thread of the task. It is on the disk before the step is sent; if it cannot be written, nothing is sent and nothing is heard here."""
        write = journal.write
        def also(run, **line):
            write(run, **line); r = self.s.chat.agent.run
            if self.closed or not isinstance(r, dict) or r.get('id') != run or type(r.get('turn')) is not int: return
            self.steps.put((r['turn'], line))
            if self.s.later: self.s.later(self.effects)
        journal.write = also

    def effects(self):
        """What the gate has written since. Only steps that reach beyond the page count: “grave” in labels.py."""
        while True:
            try: turn, line = self.steps.get_nowait()
            except queue.Empty: return []
            self.asks_ledger(turn)   # something has changed
            key = str(line.get('key'))
            if line.get('what') == 'intent' and line.get('risk') == 'grave':
                for to in ('prepared', 'dispatch_started'): self.feed(turn, 'effect', effect=key, to=to)
            elif line.get('what') == 'result' and key in (self.states.get(turn) or dict(effects=()))['effects']: self.feed(turn, 'effect', effect=key, to=DONE.get(line.get('state'), 'outcome_unknown'))

    @property
    def ledger(self): return getattr(self.s, 'book', None)   # ledgerwin.py, the one record of this app. The gate writes its steps there and into its own list, and takes from it how they ended; a step in a window of another program stands only there

    def known_steps(self, turn, s):
        """The steps outside of this message, {mark: state}: from the record of the gate and from the ledger, if there is one. Both are written before a step goes out, and a step that stands in only one of them counts as well."""
        run = next((r for r, t in self.s.store.runs().items() if t == turn), None)
        gate = {v['key']: DONE.get(v['state'], 'outcome_unknown') for v in self.s.chat.agent.journal.steps(run) if v.get('risk') == 'grave'} if run is not None else {}
        if not self.ledger: return gate
        try:
            with contextlib.suppress(AttributeError): self.ledger.path.stat()
            return gate | ({'led-unread': 'rejected'} if 'led-unread' in s['effects'] else {}) | R.ledger([*self.ledger.task('turn:%d' % turn), *self.ledger.task(ledgerwin.task(turn)), *(self.ledger.task(run) if run is not None else ())])
        except FileNotFoundError: return gate   # nothing was ever written into it, and looking would make files
        except Exception as e: noted(e); return gate | {'led-unread': 'outcome_unknown'} if s['child'] or s['effects'] or run is not None else gate   # it cannot be read. For an answer that took a step nobody knows, and then nothing is tried again

    def asks_ledger(self, turn):
        """In every moment in which something is decided: before a second try, when the answer is saved, at Stop."""
        s = self.states.get(turn)
        if not s or not self.ledger: return
        for k, to in self.known_steps(turn, s).items():
            if s['effects'].get(k) != to: self.feed(turn, 'effect', effect=k, to=to)

    # ---------------------------------------------------------------- what stays after a new start
    def note(self, t):
        """How an answer stands, written when something changed that must not be forgotten. Of a temporary chat nothing is."""
        s = self.states[t]
        if s['temp'] or s['why'] == 'deleted': return
        mark = s['gen'], s['attempt'], s['outcome'], s['persistence'], s['delivery'], json.dumps(s['effects'])
        if self.kept.get(t) == mark: return
        self.put(t, 'insert or replace into settings select ?,? from turns where id=?', STATE + str(t), json.dumps(dict(state=resting(s), name=self.names.get(t, ''), auto=self.auto.get(t, False), offers=list(self.offers.get(t, ())))), t); self.kept[t] = mark

    def put(self, t, what, *values):
        db = self.s.store.db; clean = not db.in_transaction
        try:
            db.execute(what, values)
            if clean: db.commit()
        except sqlite3.Error as e:   # a full disk. The answer itself has its own way
            if clean: db.rollback()
            noted(e)

    def drop(self, t):
        for d in (self.states, self.names, self.offers, self.auto, self.opened, self.kept, self.trying, self.noted): d.pop(t, None)
        self.spent.discard(t); self.put(t, 'delete from settings where k=?', STATE + str(t))

    def left_open(self):
        """At the start: what was going on when the service ended. Nothing is asked and nothing is sent again by itself. Of a step outside the record of the gate knows how it ended; without its end nobody does, and that is said."""
        store = self.s.store; found = {}
        for k in [k for k in store.prefs if k.startswith(STATE)]: store.prefs.pop(k)
        for k, raw in store.db.execute('select k,v from settings where k glob ?', (STATE + '*',)).fetchall():
            try: v = json.loads(raw); s = v['state']; t = int(k[len(STATE):]); good = sound(s) and s['turn'] == t and isinstance(v['offers'], list) and set(v['offers']) <= set(R.BUTTONS['en'])
            except (ValueError, TypeError, KeyError): good = False
            if good and store.db.execute('select 1 from turns where id=?', (t,)).fetchone(): found[t] = v
            else: self.put(None, 'delete from settings where k=?', k)
        for t in sorted(found):
            v = found[t]; s = awake(v['state'], self.clock()); self.states[t], self.names[t], self.auto[t], self.offers[t] = s, str(v.get('name') or ''), v.get('auto') is True, v['offers']
            s['effects'] |= self.known_steps(t, s)
            if s['outcome'] is None and (row := store.db.execute('select response from turns where id=?', (t,)).fetchone()) and (row[0] or '').endswith(answers.CUT): s['base'], s['text'] = 0, len(row[0].removesuffix(answers.CUT).rstrip())   # what was written until then is in the chat
            if s['outcome'] is None or any(x in ('dispatch_started', 'outcome_unknown') for x in s['effects'].values()):
                self.states[t], out = R.reduce(s, dict(kind='restart', turn=t), self.policy(t), self.clock())
                for c in out:
                    if c['do'] == 'offer': self.offers[t] = c['choices']
            self.note(t)
        while len(self.states) > STATES: self.drop(next(iter(self.states)))

    def look(self):
        """After every page with chats, and when the window is hidden or seen again: which answers somebody waits to see."""
        here = self.s.store.current if self.side.on and not self.s.gone else None
        for t, s in list(self.states.items()):
            if (R.active(s) or s['delivery'] in ('due', 'missing', 'away', 'lost')) and s['mounted'] != (on := s['room'] == here): self.feed(t, 'mounted', on=on)

    def tracks(self, turn): return turn in self.states

    # ---------------------------------------------------------------- what is to be done
    def nothing(self, c): pass   # receipt, save, save_again, release, recheck: answers.py does these on its own way, at the same moment

    def do_start(self, c):
        self.opened[c['turn']] = c; t = self.care and self.care.turns.get(c['turn'])
        if t: t.did.append(dict(text='Asked the same model once more, because the answer did not come to its end', by='code', state='done', at=time.time()))

    def do_cancel(self, c):
        """The program of this try is to end, with what it has written so far. It gets a moment to do so by itself."""
        job = self.job
        if self.deciding or not job or job.turn != c['turn'] or job.linked or job.over.is_set(): return
        job.cut, model, turned = True, job.model, job.turned; job.reader.stop()
        if model.stop(): threading.Thread(target=lambda: turned.wait(3) or job.over.is_set() or model.close(), daemon=True).start()
        else: model.close()

    def do_finish(self, c):
        job = self.job; self.book(self.trying.pop(c['turn'], None), c['turn'], 'mended' if c['outcome'] == 'complete' or c['why'] == 'limit' else 'stopped' if c['outcome'] == 'cancelled' else 'failed')
        self.by_hand(c['turn'], c['why'], c['outcome'] == 'external_unknown')
        if not job or job.turn != c['turn'] or job.linked: return
        job.use = c['use']
        if c['outcome'] in ('partial', 'failed') and not job.why and c['why'] in ('stalled', 'long', 'not_begun'): job.why = R.words('gave_up_' + c['why'])

    def do_probe(self, c):
        job, gen, turn = self.job, c['gen'], c['turn']
        if not job or job.turn != turn or job.linked or not self.auto.get(turn): return   # nobody can look at a program that DENBOX AI does not run
        pulse = self.care and self.care.pulse; was = self.clock(), pulse and pulse.read(job.model)
        def then():
            if self.job is not job or job.gen != gen: return
            self.feed(turn, 'probed', gen=gen, alive=True if job.model.alive() else None, moving=pulse.moving(was[1], pulse.read(job.model), self.clock() - was[0]) if pulse else None)
        self.side.later(SETTLE, then)

    def do_snapshot(self, c):
        job = self.job
        if job and job.turn == c['turn'] and not job.linked and job.text: self.feed(c['turn'], 'text', gen=c['gen'], start=0, end=len(job.text))

    def do_show(self, c):
        """The saved answer once more. No model has to do with it."""
        s = self.states[c['turn']]
        if c.get('plain'): self.plain.add(c['turn'])
        elif s['outcome'] is not None and self.off(SHOWN): return   # the person has switched this rule off
        if s['outcome'] is not None and s['shows'] == 1 and self.care: self.fetched.add(c['turn']); self.book(SHOWN, c['turn'], 'fired')
        self.side.emits(lambda: [self.packet(c['turn']) | dict(again=c['turn']) | (dict(plain=c['turn']) if c.get('plain') else {})])

    def packet(self, turn=None):
        """The open chat. An answer that is shown once more goes through answers.out() again, whoever asks for it; what is saved stays as it is."""
        v = self.s.store.packet(); v['rows'] = [(*r[:2], answers.out(r[2]), *r[3:]) if r[0] == turn and r[2] else r for r in v['rows']]; return v

    def do_quarantine(self, c): self.side.again()
    def do_tell(self, c):
        s = self.states[c['turn']]
        if s['room'] == self.s.store.current: self.line = None, ''; self.side.emit(dict(reply=dict(line=dict(turn=c['turn'], room=s['room'], gen=s['gen'], text=R.words(c['code'], c['args']), actions=[], fresh=True, passing=True))))
    def do_offer(self, c): self.offers[c['turn']] = c['choices']; self.by_hand(c['turn'], c['cause'], c['barred'] in ('away', 'case') or not self.auto.get(c['turn']))
    def do_status(self, c):
        rule = NOTES.get(c['code'])
        if rule and not self.off(rule) and rule not in self.noted.setdefault(c['turn'], set()): self.noted[c['turn']].add(rule); self.book(rule, c['turn'], 'fired')
        # speak() looks at the line after every event, because its buttons carry the number of the try, which grows without a new sentence, too

    def speak(self, room, fresh):
        """The line, if it is another one than the page has."""
        if room != self.s.store.current or self.s.gone: return
        was, v = self.line, self.said(room)
        if self.line != was and (v['text'] or was[1]): self.side.emit(dict(reply=dict(line=v | dict(fresh=fresh))))

    def newest_of(self, room): return next((t for t, s in reversed(self.states.items()) if s['room'] == room and s['why'] not in ('edited', 'deleted')), None)

    def said(self, room):
        """The line of now for a chat, as it also goes along with the chat itself."""
        t = self.newest_of(room); s = self.states.get(t); code, args = s['line'] or ('', {}) if s else ('', {})
        if code.startswith('gave_up') and not self.auto.get(t): code = ''   # what another program or the cloud said about a failure stands in the answer
        if self.off(NOTES.get(code)): code = ''
        text = R.words(code, args); do = [*(R.actions(s, code) if s else ()), *(self.offers.get(t, ()) if code.startswith('gave_up') else ()), *(('happened',) if code.startswith(('gave_up', 'repair', 'still', 'lost', 'effect')) else ())]
        self.line = (room, text, *((t, s['gen'], *do) if text else ()))
        return dict(turn=t, room=room, gen=s['gen'] if s else 0, text=text, actions=[dict(do=d, label=R.BUTTONS['en'][d]) for d in dict.fromkeys(do)] if text else [])

    # ---------------------------------------------------------------- what the person asks and presses
    def about(self):
        """The answer that a question about the app is about: the one on its way, otherwise the last one of the open chat."""
        return self.job.turn if self.job else self.newest_of(self.s.store.current)

    def meant(self, text):
        """What a question about the app asks, if there is something to say to it. “What happened?” can be about a story, and then the model gets it."""
        kind = R.asked(text)
        if not kind or self.job: return kind
        s = self.states.get(self.about()); trouble = self.s.store.waits() or s and (s['line'] or s['outcome'] in ('partial', 'failed', 'blocked', 'external_unknown') or s['persistence'] == 'unsaved' or s['delivery'] == 'missing')
        return kind if kind != 'stop' and trouble else 'why' if kind == 'why' else ''

    def asked(self, x):
        """A message that waits because an answer is being written, or one that is sent. A question about the app itself is answered at once, from what was measured; the model is not asked. And “Stop” is Stop."""
        text = x.get('text') if 'text' in x else x.get('q'); kind = self.meant(text)
        if not kind: return []
        lang, job, room, t, mid = R.language(text), self.job, self.s.store.current, self.about(), x.get('mid'); s = self.states.get(t)
        if kind == 'past': return self.timeline(t, room, mid)
        if kind == 'stop': say = R.words('now_stopped' if job else 'now_none', lang=lang); self.s.answers.stop()
        elif not job and self.s.store.waits(): say = R.words('waits_model', lang=lang)
        elif job and (not s or not R.active(s)): say = R.words('tool', lang=lang)   # something is looked up for it, or a task runs
        else: say = R.told(s, self.policy(t), self.clock(), lang)
        return [dict(reply=dict(told=dict(mid=mid or '', room=room, turn=t, text=say, happened=dict(do='happened', label=R.BUTTONS[lang]['happened']) if s else None, **(dict(stop=True) if kind == 'stop' else {}))))]

    def itself(self, x):
        """A question about the app that was sent while nothing is being written. It gets its receipt and its answer, and is no message of the chat."""
        if any(x.get(k) for k in ('files', 'replace', 'made', 'skill', 'waited')) or self.job or x.get('room') not in (None, self.s.store.current) or not (pages := self.asked(x)): return None
        if not x.get('mid'): return pages
        self.receipts[x['mid']] = r = dict(mid=x['mid'], mark=R.digest(self.kept_words(x)), status='accepted_in_memory', room=self.s.store.current, turn=None, revision=None, why='told', saved=False); return [self.told(r)] + pages

    def press(self, x):
        """A button of the line. One that belongs to something older does nothing."""
        t, do, s, s_ = x.get('turn'), x['do'], self.states.get(x.get('turn')), self.s; room = s['room'] if s else s_.store.current
        if do in ('auto_on', 'auto_off'): s_.store.setting(SWITCH, 'On' if do == 'auto_on' else 'Off'); return self.timeline(t, room)
        if do == 'happened': return self.timeline(t, room)
        if do == 'forget':
            if s: self.states[t] = dict(s, log=[]); self.put(t, 'delete from settings where k=?', STATE + str(t))
            return [dict(reply=dict(timeline=dict(turn=t, room=room, rows=[], gone=True)))]
        if not s or x.get('room', room) != room or s['gen'] != x.get('gen'): return []
        if do == 'wait': self.feed(t, 'extend'); return []
        if do == 'stop': return s_.answers.stop() or []
        if do in ('again', 'continue'):
            row = self.newest(t)
            if not row or row[1] != s_.store.current: return [dict(notice='That message changed. Open the version you want and try again.')]
            return s_.question(dict(action='ask', q=s_.words.show(row[2]), replace=t) if do == 'again' else dict(action='ask', q=enginewin.H['CONTINUE'], made=1))
        return []

    def newest(self, turn):
        """(id, room, question) if this is the message that its chat ends with."""
        return self.s.store.db.execute('select t.id,t.room,t.question from turns t join rooms r on r.id=t.room where t.id=? and t.active=1 and not coalesce(r.trashed,0) and t.slot=(select max(slot) from turns where room=t.room and active=1)', (turn,)).fetchone()

    def timeline(self, t, room, mid=None):
        s = self.states.get(t)
        return [dict(reply=dict(timeline=dict(turn=t, room=room, mid=mid, rows=[[a, b] for a, b in R.timeline(s, model=self.names.get(t, ''))], can_forget=bool(s and s['log']), auto=self.s.store.prefs.get(SWITCH) != 'Off')))]

    def close(self):
        self.closed = True
        if self.timer: self.timer.cancel()
