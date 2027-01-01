"""The repairs that DENBOX may do by itself, each with the look that proves it (docs/ENGINE_EVENTS.md). Shared by all systems: everything that touches the app is a small function that the app gives.

One start of a rule comes as a job (events.Job). The Mender takes the first repair that can be done, looks whether anything is wrong at all, does it, and looks again. Only the look counts, never what
a repair or a model says about itself. A repair whose look is missing is not offered. What cannot be done twice without harm is never done twice when its end is not known.

`host` is any object with some of these functions. One that is missing takes its repairs away, and the rule goes on to what it says then. They are called in a thread of their own, so what belongs to the
main thread has to go there (onmain). parent: the id of the event, for desk.say(…, parent=parent) of what is begun. still(): asked on the main thread right before something is begun; if it is not True,
nothing may begin and the function returns False. That is how Stop and a repair at the same moment cannot both win.

Looks (they change nothing; None: not known)
  message_there(turn)       True if the message is saved
  answer_state(turn)        'none' (no answer, and nobody at it), 'running', 'whole', 'cut', 'failed', 'empty', 'stopped' (by the person), 'replaced' (edited or asked again), 'gone' (deleted)
  is_saved(turn)            True if all that is known of the answer, also what was streamed, is in the database; turn None: if nothing waits to be saved
  on_page(turn)             'shown', 'missing', 'elsewhere' (its chat is not open), 'silent' (the page does not react)
  page_answers()  engine_answers()  engine_idle()  voice_listens()  leftovers()    True or False; engine_answers may take a short test; engine_idle: an engine that nobody uses is loaded; leftovers: a number
  online()                  whether there is a connection and flight mode lets it be used
  can_resume(origin)  resumed(origin)  service_answers(origin)  task_over(origin)    True or False
  download_state(origin)    ('moving', 'whole', 'failed', 'ended', 'paused', 'canceled' or 'gone', bytes). ended: it failed again after our new start
  model_state(origin)  file_state(turn)  workflow_state(origin)    'none' (not begun), 'working', 'ready', 'failed', 'stopped' or 'gone'
  effect_state(origin)      'done', 'not_done', or None. It looks there where the step was to happen, or in the journal of the gate
  can(name, event)          optional: False if a repair cannot be done just now, such as loading the page anew while a file has unsaved changes
Repairs (False: nothing was done; NotDone(why) says the same, and with 'busy' the repair waits until nothing else is written; an int is the turn that was begun)
  redraw(turn)  reload_page()  save_answers(turn)  free_engine()  restart_engine()  restart_voice(origin)  restart_service(origin)  clear_leftovers()
  ask_again(turn, parent, still, shorter)  continue_answer(turn, parent, still)  make_file_again(turn, parent, still)    with the model the person chose, never another one
  end_worker(turn, still)   ends the engine of this answer and returns when finish() has run; False if it could not. That answer has ended as 'ours'
  resume(origin, parent, still)  resume_download(origin, still)  test_model(origin)  stop_task(origin)
  start_workflow(origin, parent, still)    one that the person approved before; every step of it goes through the gate as ever
  settled(origin, turn, choice)    what the person pressed: 0 or 1
  another(old, new)  restarted(old, new)    optional: whether another model wrote the answer `new` than the answer `old`, and whether `new` was to go on from there and began from the start. The sentence says so then
  barred(name, event)       optional: the sentence with which the person forbids this repair, or '' (limits() and MENDS in broker.py). confirm(event, name, mark): their yes at this moment, for a repair that reaches outside
  needed(event)             optional, for rules with wants_model that only say something: names of repairs of the rule that a plain look calls for now, such as reload_page for a window that does not react
  think(job, repairs)       optional, for rules with wants_model: the built-in engine looks at it. repairs: what Mender.offer() gave; it does none of them: it puts what it points to, or the ones it would let the person press, into job.more (events.Job). Returns an outcome, or None for the one that stands"""
import collections, threading, time

CALM = 5                              # seconds that a repair waits for what another one has to bring
OVER, WAIT = 'over', 'wait'            # what a look can say besides True, False and None: it does not matter any more; not yet
Repair = collections.namedtuple('Repair', 'can do proof outside twice')   # can(event), do(event, job), proof: a name in PROOFS, outside: something outside this app can change, twice: doing it twice does no harm


AFTER = dict(another='Another AI model wrote it: the one that is chosen now.', restarted='It began again from the start, so the first part stands there twice.')   # what the host sees of the second answer, and what is said then


class NotDone(Exception):
    """For the functions of the host: nothing was done. Any other error means that nobody knows. say: a sentence for the person about the reason, after the one of the rule."""
    def __init__(self, why='', say=''): super().__init__(why); self.say = say


# ------------------------------------------------------------------ where an answer was lost
def where(host, turn):
    """The first thing that is missing, asked in this order: did the message arrive, was the answer made, was it saved, was it drawn?
    'not_arrived', 'being_made', 'not_made', 'broken_off', 'not_saved', 'not_drawn', 'page_silent', 'elsewhere' (saved, its chat is not open), 'there', 'over', or None."""
    if host.message_there(turn) is False: return 'not_arrived'
    s = host.answer_state(turn)
    if s in ('stopped', 'replaced', 'gone'): return 'over'
    if s in ('running', 'none', 'empty', 'failed'): return 'being_made' if s == 'running' else 'not_made'
    if s not in ('whole', 'cut'): return None
    if host.is_saved(turn) is False: return 'not_saved'
    if s == 'cut': return 'broken_off'
    return {'shown': 'there', 'missing': 'not_drawn', 'elsewhere': 'elsewhere', 'silent': 'page_silent'}.get(host.on_page(turn))


def _turn(v): return isinstance(v, int) and not isinstance(v, bool)   # the id of a turn that a repair began


def _found(h, e, got, was):
    at = where(h, got if _turn(got) else e['turn'])
    if at == 'being_made': return True if was is None else WAIT   # somebody is at it: other rules look after that
    return {'there': True, 'elsewhere': True, 'over': OVER, 'broken_off': False, 'not_made': False, None: None}.get(at, WAIT)


def _whole(h, e, got, was):
    s = h.answer_state(got if _turn(got) else e['turn'])
    if was is None and s in ('whole', 'cut', 'failed', 'empty', 'none', 'running'):   # before: somebody else mended it already? Where an answer is whole and still wrong, only the event knows
        return s == 'whole' and e['kind'] in ('answer.silent', 'answer.thinking', 'answer.ended') or s == 'running' and e['kind'] in ('answer.ended', 'answer.left', 'answer.odd')
    return {'whole': True, 'running': WAIT, 'cut': False, 'failed': False, 'empty': False, 'none': False, 'stopped': OVER, 'replaced': OVER, 'gone': OVER}.get(s)


def _moves(h, e, got, was):
    s, n = h.download_state(e['origin'])
    if s in ('paused', 'canceled', 'gone'): return OVER
    if s == 'whole': return True
    if was is None: return ('bytes', n)
    if s == 'ended': return False   # it failed again after the new start, so nobody need wait for it
    return True if s == 'moving' and n > was[1] else WAIT


def _state(f, by):
    def look(h, e, got, was):
        turn = got if _turn(got) else e['turn']; s = getattr(h, f)(turn if by == 'turn' else e['origin'])
        return {'ready': True, 'working': was is None or WAIT, 'none': WAIT, 'failed': WAIT if was is None else False, 'stopped': OVER, 'gone': OVER}.get(s)
    return look


def _yes(f, *by):
    """A look that says yes or no. Before the repair a no is what is expected; after it, not yet."""
    def look(h, e, got, was): v = getattr(h, f)(*(e[b] for b in by)); return True if v is True else None if v is None else WAIT
    return look


def _page(h, e, got, was): s = h.on_page(e['turn']); return True if s == 'shown' else WAIT if s == 'missing' else (OVER if e['turn'] is not None else True) if s == 'elsewhere' else None
def _light(h, e, got, was): v = h.engine_idle(); return None if v is None else WAIT if v else True
def _tidy(h, e, got, was): v = h.leftovers(); return None if v is None else WAIT if v else True


# a name in triggers.json → (the look, the functions of the host that it needs, whether it is looked at before the repair too)
PROOFS = dict(on_page=(_page, ('on_page',), True), page_answers=(_yes('page_answers'), ('page_answers',), True), found=(_found, ('message_there', 'answer_state', 'is_saved', 'on_page'), True),
              saved=(_yes('is_saved', 'turn'), ('is_saved',), True), whole=(_whole, ('answer_state',), True), engine_answers=(_yes('engine_answers'), ('engine_answers',), False),
              lighter=(_light, ('engine_idle',), True), resumed=(_yes('resumed', 'origin'), ('resumed',), True),
              download_moves=(_moves, ('download_state',), True), model_ready=(_state('model_state', 'origin'), ('model_state',), True), file_whole=(_state('file_state', 'turn'), ('file_state',), True),
              service_answers=(_yes('service_answers', 'origin'), ('service_answers',), True),
              voice_listens=(_yes('voice_listens'), ('voice_listens',), True), tidy=(_tidy, ('leftovers',), True),
              known=(lambda h, e, got, was: {'done': True, 'not_done': True}.get(h.effect_state(e['origin'])), ('effect_state',), True),
              task_over=(_yes('task_over', 'origin'), ('task_over',), True), workflow_done=(_state('workflow_state', 'origin'), ('workflow_state',), True), heard=(lambda h, e, got, was: True, (), False))


# ------------------------------------------------------------------ the repairs
def _find(h, e, j):
    """Does only what is missing, one thing after the other, and each at most once."""
    new, did = None, set()
    for _ in range(20):
        at = where(h, new or e['turn'])
        if not j.alive() or at in ('not_arrived', 'over', 'page_silent', None): return new or 'saved' in did
        if at in ('there', 'elsewhere', 'being_made', 'broken_off') or at == 'not_made' and new: return new or True
        if at in did:   # it takes a moment
            if not j.sleep(.5): return False
            continue
        did.add(at)
        if at == 'not_made':
            new = h.ask_again(e['turn'], e['id'], j.alive, False)
            if not _turn(new): return False
        elif at == 'not_saved': h.save_answers(e['turn']); did.add('saved')
        else: h.redraw(new or e['turn'])
    return new or True


def _ended(h, e, j):
    """Whether nobody writes this answer any more. What still writes is ended first, so that there are never two."""
    return h.answer_state(e['turn']) != 'running' or callable(getattr(h, 'end_worker', None)) and h.end_worker(e['turn'], j.alive) is not False and h.answer_state(e['turn']) != 'running'


def _again(shorter):
    def do(h, e, j): return _ended(h, e, j) and j.alive() and h.ask_again(e['turn'], e['id'], j.alive, shorter)
    return do


def _go_on(h, e, j):
    if not (_ended(h, e, j) and j.alive()): return False
    if h.answer_state(e['turn']) == 'whole' and e['kind'] != 'answer.odd' and e['seen'].get('how') != 'limit': return 'there'   # it came to its end meanwhile: there is nothing to go on with
    return h.continue_answer(e['turn'], e['id'], j.alive)


def _restart(h, e, j):
    if h.end_worker(e['turn'], j.alive) is False: return False
    if not j.alive(): return False
    return h.continue_answer(e['turn'], e['id'], j.alive) if e['seen'].get('chars') else h.ask_again(e['turn'], e['id'], j.alive, False)


def _shorter(h, e, j):
    if callable(getattr(h, 'free_engine', None)): h.free_engine()
    return _again(True)(h, e, j)


def _resume(h, e, j): return h.resume(e['origin'], e['id'], j.alive) if h.can_resume(e['origin']) is True else 'later'
def _download(h, e, j): return 'later' if h.online() is not True else h.resume_download(e['origin'], j.alive)
def _origin(f, *more): return lambda h, e, j: getattr(h, f)(e['origin'], *(j.alive if m == 'still' else e['id'] for m in more))


_ = lambda f: lambda h, e, j: getattr(h, f)()
# name → (what it does, the functions of the host that it needs, its proof, outside, twice)
TABLE = dict(
    show_again=(lambda h, e, j: h.redraw(e['turn']), ('redraw',), 'on_page', False, True), reload_page=(_('reload_page'), ('reload_page',), 'page_answers', False, True),
    find_answer=(_find, ('ask_again', 'save_answers', 'redraw'), 'found', False, False), save_again=(lambda h, e, j: h.save_answers(e['turn']), ('save_answers',), 'saved', False, True),
    continue_once=(_go_on, ('continue_answer',), 'whole', False, False), ask_again=(_again(False), ('ask_again',), 'whole', False, False),
    shrink_context=(_shorter, ('ask_again',), 'whole', False, False), restart_worker=(_restart, ('end_worker', 'ask_again', 'continue_answer'), 'whole', False, False),
    restart_engine=(_('restart_engine'), ('restart_engine',), 'engine_answers', False, True), free_engine=(_('free_engine'), ('free_engine',), 'lighter', False, True),
    wait_and_resume=(_resume, ('can_resume', 'resume'), 'resumed', False, False),
    retry_download=(_download, ('online', 'resume_download'), 'download_moves', False, True), test_again=(_origin('test_model'), ('test_model',), 'model_ready', False, True),
    retry_file=(lambda h, e, j: h.make_file_again(e['turn'], e['id'], j.alive), ('make_file_again',), 'file_whole', False, False),
    restart_service=(_origin('restart_service'), ('restart_service',), 'service_answers', False, True),
    restart_voice=(_origin('restart_voice'), ('restart_voice',), 'voice_listens', False, True), clear_leftovers=(_('clear_leftovers'), ('clear_leftovers',), 'tidy', False, True),
    look_again=(lambda h, e, j: True, ('effect_state',), 'known', False, True), settled=(lambda h, e, j: h.settled(e['origin'], e['turn'], j.choice), ('settled',), 'heard', False, True),
    stop_task=(_origin('stop_task'), ('stop_task',), 'task_over', False, True),
    start_workflow=(_origin('start_workflow', 'parent', 'still'), ('start_workflow',), 'workflow_done', True, False),   # no rule of the app uses it today: the tests prove with it what holds for a repair that reaches outside
    tell=(None, (), 'heard', False, True), ask=(None, (), 'heard', False, True))
del _
TURN = ('show_again', 'find_answer', 'continue_once', 'ask_again', 'shrink_context', 'restart_worker', 'retry_file')   # these are about a message, so the event must name one


def repairs(host):
    """{name: Repair} of what this host can do and prove."""
    there = lambda names: all(callable(getattr(host, n, None)) for n in names)
    def one(name, does, proof, outside, twice):
        can = lambda e: not (name in TURN and e.get('turn') is None) and (not callable(getattr(host, 'can', None)) or host.can(name, e) is not False)
        return Repair(can, (lambda e, j: does(host, e, j)) if does else None, proof, outside, twice)
    return {n: one(n, does, proof, outside, twice) for n, (does, needs, proof, outside, twice) in TABLE.items() if there(needs) and there(PROOFS[proof][1])}


class Mender:
    """start(f): runs f in a thread of its own. For the Desk: Desk(folder, clock, mender.act, told)."""
    def __init__(self, host, start=None, clock=time.monotonic):
        self.host, self.all, self.clock = host, repairs(host), clock; self.start = start or (lambda f: threading.Thread(target=f, daemon=True).start())

    def act(self, job): self.work(job) if set(job.names) <= {'tell', 'ask'} and not job.rule['wants_model'] else self.start(lambda: self.work(job))   # a sentence needs no thread

    def work(self, job):
        with job.within():
            try: outcome, by = self.mend(job)
            except Exception: outcome, by = ('unknown' if job.rule['effect'] == 'outside' else 'failed'), ''   # a look that breaks proves nothing
            job.done(outcome, by)

    def mend(self, job):
        """(outcome, name of the repair)."""
        can = [n for n in job.names if n in self.all and self.all[n].can(job.event)]; last = job.n + 1 >= job.rule['most']
        if not can: outcome, by = 'not_offered', ''
        else: by = can[min(job.n, len(can) - 1)]; outcome = self.one(job, by); last = last or outcome == 'unknown'
        if job.rule['wants_model'] and outcome == 'told' and callable(getattr(self.host, 'needed', None)):   # what a plain look settles is no matter for a model
            for n in self.host.needed(job.event):
                if n in job.rule['may'] and n in self.all and self.all[n].can(job.event) and self.one(job, n) == 'mended': return 'mended', n
        if job.rule['wants_model'] and not job.person and (outcome == 'told' or outcome in ('failed', 'not_offered') and last) and job.alive() and callable(getattr(self.host, 'think', None)):
            got = self.host.think(job, self.offer(job.event, [n for n in self.all if n in job.rule['may']])); return (got if got in ('mended', 'not_needed', 'unknown', 'stopped') else outcome), by or 'think'
        return outcome, by

    def one(self, job, name):
        """Looks, does it, looks again."""
        r, e = self.all[name], job.event
        if name in ('tell', 'ask'): return 'told' if name == 'tell' else 'asked'
        own, _, before = PROOFS[r.proof]; goal = PROOFS[job.rule['proof']][0] if job.rule['proof'] not in ('heard', r.proof) and not job.person else None; was = None
        if goal and PROOFS[job.rule['proof']][2] and self.look(goal, e, None, None) is True: return 'not_needed'   # what the rule wants is there already, however it came
        if before:
            was = self.look(own, e, None, None)
            if was is OVER: return 'stopped'
            if was is True and not goal and not job.person: return 'not_needed'
            if was is None and not r.twice: return 'failed'   # nobody knows how it stands, so nothing is begun that must not be there twice
        if not job.alive(): return 'stopped'
        if not job.person and callable(getattr(self.host, 'barred', None)) and self.host.barred(name, e): return 'not_offered'   # the person said that it must not be
        if not job.person and r.outside and not (callable(getattr(self.host, 'confirm', None)) and self.host.confirm(e, 'repair ' + name, name) is True): return 'not_offered'   # it cannot be taken back: a yes of its own at this moment
        if not job.alive(): return 'stopped'
        job.tried = True
        try: got = r.do(e, job)
        except NotDone as x: job.tried = False; job.more = (x.say, []) if x.say else job.more; return 'later' if str(x) == 'busy' and not job.person else 'failed'   # what is written now goes first
        except Exception: return 'failed' if r.twice else 'unknown'
        if got == 'later': job.tried = False; return 'later'
        if got == 'there': job.tried = False; return 'not_needed'
        if got is False: job.tried = False; return 'failed' if job.alive() else 'stopped'
        calm = lambda proof: (lambda: self.idle(job)) if proof == 'model_ready' else None; seen = self.until(own, job, got, was if isinstance(was, tuple) else ('', 0), calm(r.proof))
        if seen is True and goal: seen = self.until(goal, job, got, ('', 0), calm(job.rule['proof'])); seen = seen if seen in (True, OVER) else False
        if seen is True:
            if _turn(got) and (more := [say for name, say in AFTER.items() if callable(f := getattr(self.host, name, None)) and f(e['turn'], got) is True]): job.more = (' '.join(more), [])
            return 'mended'
        if seen is OVER or not job.alive(): return 'unknown' if r.outside else 'stopped'
        return 'failed' if seen is False or r.twice else 'unknown'

    def look(self, f, e, got, was):
        try: return f(self.host, e, got, was)
        except Exception: return None

    def until(self, f, job, got, was, idle=None):
        """Looks until it is decided, more and more seldom, for as long as the rule allows. idle: whether nobody works on it. Then five seconds are enough, and the next repair has its turn."""
        end, pause = self.clock() + job.rule['seconds'], .1; soon = end - job.rule['seconds'] + CALM
        while True:
            v = self.look(f, job.event, got, was)
            if v in (True, False, OVER) or not job.alive(): return v
            if idle and self.clock() >= soon and idle(): return False
            if self.clock() >= end:
                if v != WAIT or not self.writes(got): return v
                end += pause; job.began += pause   # the answer that was begun is still being written: a slow one is no failure, and Stop is the person's
            job.sleep(pause); pause = min(pause * 1.5, 2)

    def idle(self, job):
        """Whether a model that is waited for cannot become ready by itself, because nobody tests it now."""
        try: return self.host.model_state(job.event['origin']) == 'none'
        except Exception: return False

    def writes(self, got):
        try: return _turn(got) and self.host.answer_state(got) == 'running'
        except Exception: return False

    # ------------------------------------------------------------ for the built-in engine
    def offer(self, event, names=None):
        """The repairs that can be done now, with numbers that count only for this request: [dict(n, name, about)], at most 8. Never one that reaches outside."""
        got = [n for n in names or self.all if n in self.all and n not in ('tell', 'ask', 'settled', 'stop_task') and not self.all[n].outside and self.all[n].can(event)][:8]
        return [dict(n=i, name=n, about=ABOUT.get(n, n)) for i, n in enumerate(got, 1)]

    def recover(self, job, offered, n):
        """The engine chose number n of what offer() gave. The outcome comes from the look, as always."""
        name = next((r['name'] for r in offered if r['n'] == n and not isinstance(n, bool)), None)
        if name is None or name not in self.all or self.all[name].outside or not self.all[name].can(job.event): return 'not_offered'
        return self.one(job, name) if job.alive() else 'stopped'


# what stands on a button, when the engine would let the person press it
LABELS = dict(reload_page='Load the window again', free_engine='Let go of the unused model', clear_leftovers='Remove files left half made', test_again='Test the model again', retry_file='Make the file again', retry_download='Try the download again', ask_again='Ask again',
              continue_once='Let it write on', show_again='Show it again', restart_engine='Start the engine again', save_again='Save it again')
ABOUT = dict(show_again='draw the saved answer again', reload_page='load the window of the app again: for a window that does not react', find_answer='find where the answer was lost and do what is missing', save_again='save the answer again', continue_once='let the chosen model write on from where the answer stopped',
             ask_again='ask the chosen model once more', shrink_context='ask once more with a shorter history', restart_worker='end the engine that hangs and ask again', restart_engine='start the engine again', free_engine='let go of a loaded model nobody uses: for short memory',
             wait_and_resume='go on when it is possible', retry_download='go on with the download', test_again='test the model again', retry_file='make the file once more',
             restart_service='start the service again', restart_voice='start the voice again', clear_leftovers='remove files left half made: for a full disk', look_again='look whether the step was done')
