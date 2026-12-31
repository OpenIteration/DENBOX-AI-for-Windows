"""When the built-in engine, its bigger model, upkeep and training may run beside the person's own model (docs/ENGINE_PACE.md). It decides from numbers that the host gives, and does
nothing itself: it starts, ends and measures no program, reads no file, and knows no system. The clock is passed in. Shared by all systems.

The order: Stop, the person, a running answer, and only then what stands in ORDER. The first three never ask here. The host says what they do (own, see, stop), and gets back
what that means for the jobs of the engine. There is no word in here for ending, slowing or unloading the person's own model, so no plan can say it.

A number that is missing, too old or no number is unknown. Unknown is never taken for good: what needs that number waits, and otherwise the plan names what was not known."""
import math, threading
from typing import NamedTuple

G = 2 ** 30
ORDER = ('timed', 'engine', 'repair', 'research', 'upkeep', 'training')   # a repair that brings the person's answer back comes before all of them (Job.restores)
ASKS = ('timed', 'research', 'training')    # only what the person allowed (allow)
QUIET = dict(upkeep=120, training=600)      # seconds without mouse and keyboard before these start; they also need a power cable
BACK = 30                                   # less than this since the last key: the person is there again
FRESH = dict(free=15, pressure=15, card_free=15)   # seconds a number counts; all others 60
LOST = 60                                   # seconds without a look at the memory after which a model of ours leaves
SURE = dict(memory=10, heat=30, power=30)   # seconds something must be bad before a running job leaves for it. The worst readings count at once
CALM = dict(memory=30, heat=300, power=60)  # seconds it must be good again before something starts; doubled when it comes back within AGAIN, up to MOST
AGAIN, MOST = 1800, 3600
CLAIM = 30                                  # seconds that a more important job, which waits for its turn, keeps the others from starting
QUICK, SOON = 2, 30                         # seconds a job has to go: for Stop, an answer or no memory; and otherwise, so that it can save
LOW, ENOUGH, EMPTY = 20, 30, 5              # percent of the battery, as in perf.py
BUSY = 30                                   # percent of processor or graphics chip that others use: more is not idle
DISK = 5 * G                                # as before every model (resources.py)
STEP = 256                                  # tokens; a context is a multiple of it
STATES = ('none', 'loading', 'idle', 'answering', 'talking')
PRESSURE = ('normal', 'raised', 'critical')
NUMBERS = dict(total=(1, 2**50), free=(0, 2**50), disk=(0, 2**60), limit=(1, 2**50), card_free=(0, 2**50), cpu=(0, 100), gpu=(0, 100), cores=(1, 4096), battery=(0, 100), heat=(0, 3), idle=(0, 1e9), pressure=PRESSURE, plugged=bool, low=bool, graphics=bool)
NAMES = dict(timed='The timed task', engine='The built-in engine', repair='The repair', research='The research', upkeep='The upkeep', training='The training')
SAYS = dict(person='when you start something again', allowed='when you allow it in Preferences', answer='when the answer is finished', own='when your model is no longer in memory', turn='when the other work of DENBOX AI is finished', memory='when enough memory is free',
            pressure='when memory is no longer short', heat='when it has cooled down', power='when it is plugged in', battery='when it is charging or has enough power', low='when the power saving mode is off', idle='when nobody has used it for some minutes', load='when other programs have less to do',
            disk='when there is more free disk space', reading='when its state can be read again', calm='when it has stayed so for a while', limit='when programs may use more graphics memory')


class Job(NamedTuple):
    """What wants to run. Sizes in bytes. fixed: what it takes whatever the context (file and working space). each: for each token. context, least: tokens it would like, and the
    fewest it can work with (0: it has none). model: it computes with a model; without one it is a small thing of plain code. restores: a repair without which the person gets no
    answer. read, write: measured tokens per second here, or None. patience: seconds in which it must be done, or None. graphics: it cannot work without a graphics chip."""
    kind: str
    model: bool = True
    fixed: int = 0
    each: int = 0
    context: int = 0
    least: int = 0
    restores: bool = False
    read: float | None = None
    write: float | None = None
    answer: int = 200
    patience: float | None = None
    graphics: bool = False
    disk: int = 0
    name: str = ''

    def need(self, context=None): return self.fixed + self.each * (self.context if context is None else context)


class Plan(NamedTuple):
    """do: now | smaller (now, with `context` tokens) | after (not beside what runs: one after the other) | wait | never (not on this computer). why: for the person.
    until: the words of SAYS that must come true, all of them; again: the same as a sentence. after: seconds before which asking again is useless, if that is known.
    threads: the most processor threads it should take, or None where the graphics chip works. unknown: numbers that were not there. leave: our own jobs that go first."""
    do: str
    why: str
    until: tuple = ()
    after: float | None = None
    context: int = 0
    threads: int | None = None
    need: int = 0
    unknown: tuple = ()
    leave: tuple = ()

    @property
    def ok(self): return self.do in ('now', 'smaller')

    @property
    def again(self): return '' if self.ok else 'This does not change on this computer.' if self.do == 'never' else 'It can go on ' + ' and '.join(SAYS[u] for u in self.until) + '.'


class Order(NamedTuple):
    """For a job that runs. do: go | rest (compute nothing, the model may stay loaded) | leave (save, end and free the memory) | end (the time to leave is over: end its process)."""
    do: str
    why: str = ''
    within: float = 0


def gb(n): return '%.1f GB' % (n / G)
def less(n): return '%.1f GB' % (math.floor(n / G * 10) / 10)       # what is free never reads as more than it is
def keep(total, sure=True): return max(G, total / (16 if sure else 8))   # what stays free beside a job. Without a word of the system about pressure, twice of what counts as short
def room(total): return total - max(4 * G, total / 4)                # the most that all models together may take while one of ours is there
def rank(job): return 0 if job.restores else 1 + ORDER.index(job.kind)


def proper(name, v):
    """The value, or None when it cannot be one. True is no number, and neither is NaN."""
    kind = NUMBERS[name]
    if kind is bool: return v if type(v) is bool else None
    if kind is PRESSURE: return v if isinstance(v, str) and v in PRESSURE else None
    return v if type(v) in (int, float) and math.isfinite(v) and kind[0] <= v <= kind[1] else None


class _Run:
    def __init__(self, job, need, context, at): self.job, self.need, self.context, self.at, self.ready, self.held, self.busy, self.told, self.rest = job, need, context, at, None, 0, True, None, None


class Pace:
    """clock(): seconds that only go up. here: how the texts call the computer. Everything returns at once and may be called from any thread."""
    def __init__(self, clock, here='This computer'):
        self.clock, self.here, self.lock = clock, here, threading.RLock()
        self.numbers, self.allowed, self.jobs, self.claims, self.stopped, self.halted = {}, set(), {}, {}, set(), False
        self.mine = dict(state='none', need=0, local=True, at=None); self.ill = {}

    # ----- what the host tells
    def see(self, **numbers):
        """New numbers, any of NUMBERS. free: bytes a program can get now. idle: seconds since mouse or keyboard were used. limit: bytes the system lets one program use on the graphics chip.
        card_free: only for a card with memory of its own that the model goes to. graphics: whether the model computes on a graphics chip. None: could not be read."""
        with self.lock:
            now = self.clock()
            for k, v in numbers.items():
                if k not in NUMBERS: raise TypeError('unknown number ' + k)
                self.numbers[k] = (proper(k, v), now)
            for cause in SURE: self._feel(cause, now)

    def own(self, state, need=None, local=True):
        """The person's own model. state: none, loading, idle (loaded, writes nothing), answering, talking (voice chat). need: bytes it takes at most, or None. local: it runs on this computer."""
        if state not in STATES: raise ValueError(state)
        with self.lock:
            here = state in ('idle', 'answering', 'talking'); before = self.mine
            self.mine = dict(state=state, need=proper('free', need) if state != 'none' else 0, local=bool(local), at=(before['at'] if before['at'] is not None and before['local'] == bool(local) else self.clock()) if here else None)

    def allow(self, *kinds):
        """Exactly these of ASKS are allowed by the person from now on."""
        with self.lock: self.allowed = {k for k in kinds if k in ASKS}

    def stop(self, id=None):
        """The person pressed Stop: for one job, or for all of them and everything that would come. Holds until go()."""
        with self.lock:
            if id is None: self.halted = True
            else: self.stopped.add(id)

    def go(self, id=None):
        """The person started something again."""
        with self.lock:
            if id is None: self.halted = False; self.stopped.clear()
            else: self.stopped.discard(id)

    # ----- the life of a job
    def ask(self, id, job, instead=None):
        """The Plan for this job now. Changes nothing. instead: a job of ours that ends before this one starts, as the 4B does for the 8B."""
        with self.lock: return self._plan(id, job, instead, self.clock())

    def start(self, id, job, instead=None):
        """The same, and when the plan says yes, the job counts from now on: its place and its memory are taken until over(). A job that rests is woken in the same way."""
        with self.lock:
            now = self.clock(); p = self._plan(id, job, instead, now)
            self.claims = {k: c for k, c in self.claims.items() if c[1] > now and k != id}
            if p.ok:
                old = self.jobs.get(id)
                if old: old.busy, old.rest = True, None
                else: self.jobs[id] = _Run(job, p.need, p.context, now)
            elif 'turn' in p.until and job.model:
                self.claims[id] = (rank(job), now + CLAIM)
                for k in p.leave: self._tell(self.jobs[k], now, SOON, 'Something more important waits.')
            return p

    def ready(self, id, held=0):
        """Its memory is taken now, so the next look at the memory has it in it. held: bytes that will be free again when it ends, if that was measured."""
        with self.lock:
            if id in self.jobs: self.jobs[id].ready, self.jobs[id].held = self.clock(), proper('free', held) or 0

    def rest(self, id):
        """It computes nothing now. Its model is still loaded."""
        with self.lock:
            if id in self.jobs: self.jobs[id].busy = False

    def over(self, id, short=False):
        """It has ended and its memory is free. short: it ended because there was no memory for it, whatever the numbers said."""
        with self.lock:
            self.jobs.pop(id, None)
            if short: self._mark('memory', self.clock(), False)

    def watch(self):
        """{id: Order} for all jobs that run. To be asked every few seconds while there is one, and at once after own() and stop()."""
        with self.lock: now = self.clock(); return {id: self._order(id, r, now) for id, r in self.jobs.items()}

    # ----- numbers
    def _get(self, name, now):
        v, at = self.numbers.get(name, (None, 0)); return v if 0 <= now - at <= FRESH.get(name, 60) else None

    def _free(self, now, instead=None):
        """Bytes that are really left: without what was promised and not taken when they were counted. None when that is not known."""
        free = self._get('free', now)
        if free is None: return None
        at = self.numbers['free'][1]; m = self.mine
        if m['local'] and (m['state'] == 'loading' or m['at'] is not None and m['at'] >= at):
            if m['need'] is None: return None
            free -= m['need']
        for id, r in self.jobs.items():
            there = r.ready is not None and r.ready < at
            if id == instead: free += r.held if there else 0
            elif not there: free -= r.need
        return free

    # ----- what is wrong with the computer
    def _judge(self, cause, now):
        """(is it bad, is it so bad that it counts at once), or None when nobody knows."""
        if cause == 'memory':
            p = self._get('pressure', now)
            if p: return p != 'normal', p == 'critical'
            free, total = self._get('free', now), self._get('total', now)
            return None if free is None or total is None else (free < total / 16, free < total / 32)
        if cause == 'heat': v = self._get('heat', now); return None if v is None else (v >= 2, v >= 3)
        cable, left = self._get('plugged', now), self._get('battery', now)
        if cable: return False, False
        if cable is None or left is None: return None
        return left <= (ENOUGH if self._ill('power', now) else LOW), left <= EMPTY

    def _mark(self, cause, now, urgent):
        i = self.ill.get(cause)
        if i and i['over'] is None: i.update(since=i['since'] if i['good'] is None else now, good=None, urgent=urgent, bad=True, last=now); return
        self.ill[cause] = dict(since=now, last=now, good=None, over=None, urgent=urgent, bad=True, wait=min(MOST, i['wait'] * 2) if i and now - i['over'] < AGAIN else CALM[cause])

    def _feel(self, cause, now):
        v = self._judge(cause, now); i = self.ill.get(cause)
        if v is None: return                                      # not known: starts nothing and ends nothing
        if v[0]:
            if i and i['over'] is None and i['good'] is not None and now - i['good'] >= i['wait']: i['over'] = i['good'] + i['wait']   # it was over, and nobody had looked since
            self._mark(cause, now, v[1])
        elif i and i['over'] is None:
            i['bad'] = i['urgent'] = False
            if i['good'] is None: i['good'] = now if now - i['last'] < max(AGAIN, i['wait']) else i['last']   # nobody looked for that long: what was bad then says nothing about now
            if now - i['good'] >= i['wait']: i['over'] = i['good'] + i['wait']

    def _ill(self, cause, now):
        """Seconds until it counts as over (more than 0), or None when nothing is wrong."""
        i = self.ill.get(cause)
        if not i or i['over'] is not None: return None
        left = i['wait'] - (now - i['good'] if i['good'] is not None else 0); return left if left > 0 else None

    def _wrong(self, job, now):
        """[(cause, still bad or only not yet calm, seconds)] of what keeps this job from starting."""
        out = []
        for cause in SURE:
            left = self._ill(cause, now)
            if left is None or not job.model and not (cause == 'memory' and self.ill[cause]['urgent']): continue
            if job.restores and cause != 'memory' and not self.ill[cause]['urgent']: continue   # the person waits for an answer: a warm computer is no reason to leave it so
            out.append((cause, self.ill[cause]['bad'], left))
        return out

    WRONG = dict(memory=('Memory is short on %s now', 'pressure'), heat=('%s is hot', 'heat'), power=('The battery of %s is nearly empty', 'battery'))

    def _bad(self, cause):
        text, until = self.WRONG[cause]; here = self.here if text.startswith('%') else self.here[0].lower() + self.here[1:]
        return text % here, until

    # ----- the decision
    def _busy(self): return self.mine['local'] and self.mine['state'] in ('loading', 'answering', 'talking')

    def _plan(self, id, job, instead, now):
        r = rank(job); who = job.name or NAMES[job.kind]; here = self.here; low = here[0].lower() + here[1:]; get = lambda k: self._get(k, now)
        wait = lambda why, *until, after=None, do='wait', **more: Plan(do, why, until, after, **more)
        # 1. Stop, and what the person allows
        if self.halted or id in self.stopped: return wait('You stopped it.', 'person')
        if job.kind in ASKS and job.kind not in self.allowed: return wait('%s runs only if you allow it.' % who, 'allowed')
        old = self.jobs.get(id)
        if old and (old.busy or old.told): return wait('%s is already at work.' % who if not old.told else '%s is ending and frees its memory.' % who, 'turn')
        # 2. What this computer can never do
        total = get('total'); graphics = get('graphics'); unknown = []
        if job.graphics and graphics is False: return wait('%s needs a graphics chip that %s does not have.' % (who, low), do='never')
        if job.graphics and graphics is None: return wait('Whether %s has a graphics chip for this is not known now.' % low, 'reading')
        most = job.context
        if job.need() and total is None: return wait('How much memory %s has is not known now.' % low, 'reading')
        if job.model:
            if job.need() and job.need(job.least) > room(total): return wait('%s needs about %s of memory. That is too much for %s with %s.' % (who, gb(job.need(job.least)), low, gb(total)), do='never')
            if job.patience is not None:
                if not (job.read and job.write): unknown.append('speed')
                else:
                    most = min(most, int(job.answer + max(0, job.patience - job.answer / job.write) * job.read) // STEP * STEP)
                    if job.patience * job.write < job.answer or most < job.least: return wait('%s is too slow on %s to help in time.' % (who, low), do='never')
        # 3. What is wrong with the computer now
        for cause, bad, left in self._wrong(job, now):
            text, until = self._bad(cause)
            return wait(text + ', so %s waits.' % (who[0].lower() + who[1:]), until, after=left) if bad else wait('%s has only just recovered, so %s waits a little.' % (here, who[0].lower() + who[1:]), 'calm', after=left)
        if job.model:
            unknown += [k for k, there in (('pressure', get('pressure')), ('heat', get('heat')), ('plugged', get('plugged'))) if there is None]
            disk = get('disk')
            if disk is None: unknown.append('disk')
            elif disk < DISK + job.disk: return wait('Too little disk space is free: %s, and %s should be.' % (less(disk), gb(DISK + job.disk)), 'disk')
        # 4. What is only done when nobody is there
        if job.kind in QUIET:
            p = self._quiet(job, who, low, get, now)
            if p: return p
        # 5. The person's own model. Nothing computes beside it
        if self._busy() and (job.model or job.kind in ('research', *QUIET)): return wait('Your model is at work, and nothing may slow it down.', 'answer', do='after')
        # 6. One at a time, the more important one first
        if job.model:
            others = {k: x for k, x in self.jobs.items() if x.job.model and k not in (id, instead)}
            if others: return wait('DENBOX AI does one thing of this kind at a time.', 'turn', leave=tuple(k for k, x in others.items() if not x.told and (rank(x.job) > r or not x.busy and rank(x.job) >= r)))
            if any(c[0] < r and c[1] > now for k, c in self.claims.items() if k != id): return wait('Something more important comes first.', 'turn', after=max(c[1] for k, c in self.claims.items() if k != id and c[0] < r) - now)
        # 7. Memory
        cores = get('cores'); threads = max(1, cores // 2) if job.model and graphics is False and cores else None
        if old and old.context < job.least: return wait('%s has to be loaded anew for this.' % who, 'turn', leave=(id,))
        if old: return Plan('now' if old.context == job.context else 'smaller', '%s is loaded and can go on.' % who, context=old.context, threads=threads, need=old.need, unknown=tuple(unknown))
        if not job.need(): return Plan('now', 'Nothing speaks against it.', context=most, threads=threads, unknown=tuple(unknown))
        return self._fits(job, who, low, instead, most, total, now, get, threads, tuple(unknown))

    def _quiet(self, job, who, low, get, now):
        wait = lambda why, *until, **more: Plan('wait', why, until, **more); training = job.kind == 'training'
        idle, cable = get('idle'), get('plugged')
        if idle is None: return wait('Whether somebody is using %s is not known, so %s waits.' % (low, who[0].lower() + who[1:]), 'reading')
        if idle < QUIET[job.kind]: return wait('%s waits until nobody uses %s.' % (who, low), 'idle', after=QUIET[job.kind] - idle)
        if cable is None: return wait('Whether %s is plugged in is not known, so %s waits.' % (low, who[0].lower() + who[1:]), 'reading')
        if not cable: return wait('%s runs only with the power cable plugged in.' % who, 'power')
        if get('low'): return wait('The power saving mode is on.', 'low')
        if training and get('low') is None: return wait('Whether the power saving mode is on is not known, so the training waits.', 'reading')
        heat = get('heat')
        if training and heat is None: return wait('The temperature is not known, so the training waits.', 'reading')
        if heat: return wait('%s is warm already.' % self.here, 'heat')
        for k in ('cpu',) + (() if get('graphics') is False else ('gpu',)):
            v = get(k)
            if v is None: return wait('How busy %s is is not known, so %s waits.' % (low, who[0].lower() + who[1:]), 'reading')
            if v > BUSY: return wait('Other programs are at work on %s.' % low, 'load')
        if training and (get('disk') is None or get('pressure') is None): return wait('Not everything about %s is known, so the training waits.' % low, 'reading')

    def _fits(self, job, who, low, instead, most, total, now, get, threads, unknown):
        sure = get('pressure') is not None; stay = keep(total, sure); free = self._free(now, instead); m = self.mine; loaded = m['local'] and m['state'] != 'none'
        wait = lambda why, *until, do='wait', **more: Plan(do, why, until, need=job.need(job.least), unknown=unknown, **more)
        if loaded and m['need'] is None and job.model: return wait('How much memory your model takes is not known, so nothing is loaded beside it.', 'own', do='after')
        if free is None: return wait('How much memory is free is not known now.', 'reading')
        others = sum(x.need for k, x in self.jobs.items() if k != instead)
        def largest(have):
            """The context for which this is enough, or None."""
            if job.need(most) <= have: return most
            n = min(most, int((have - job.fixed) // job.each) // STEP * STEP) if job.each and have >= job.fixed else -1
            return n if job.least <= n and n > 0 else None
        whole = room(total) - others; beside = whole - (m['need'] if loaded else 0) if job.model else math.inf; limit, card = (get('limit'), get('card_free')) if job.model else (None, None)
        if job.model and 'card_free' in self.numbers and card is None: return wait('How much memory the graphics card has free is not known now.', 'reading')
        if limit is not None and largest(limit) is None: return wait('%s needs about %s, and a program may use %s of graphics memory now.' % (who, gb(job.need(job.least)), less(limit)), 'limit')
        if card is not None and largest(card - G / 2) is None: return wait('%s needs about %s, and the graphics card has %s free.' % (who, gb(job.need(job.least)), less(card)), 'memory')
        n = largest(min([free - stay, beside] + ([limit] if limit is not None else []) + ([card - G / 2] if card is not None else [])))
        if n is None:
            if loaded and m['need'] is not None and largest(min(free + m['need'] - stay, whole)) is not None: return wait('There is not enough memory for your model and %s at once, so they take turns.' % (who[0].lower() + who[1:]), 'own', do='after')
            return wait('%s needs about %s of memory, and %s should stay free. %s is free now.' % (who, gb(job.need(job.least)), gb(stay), less(max(0, free))), 'memory')
        if n < job.context: return Plan('smaller', '%s can take in less at once now, because %s.' % (who, 'this is all that it can do in time' if n == most else 'memory is limited'), context=n, threads=threads, need=job.need(n), unknown=unknown)
        return Plan('now', 'Enough memory is free.', context=n, threads=threads, need=job.need(n), unknown=unknown)

    # ----- a job that runs
    def _tell(self, r, now, within, why):
        """To leave is said once and is not taken back; it can only become more urgent."""
        if r.told is None or now + within < r.told[0]: r.told = (now + within, why)

    def _roomy(self, r, now):
        """Whether its model can stay loaded beside a model at work, with twice the reserve free."""
        m = self.mine; total, free = self._get('total', now), self._free(now)
        return total is not None and free is not None and m['need'] is not None and self._get('pressure', now) == 'normal' and self._ill('memory', now) is None and free >= 2 * keep(total) and m['need'] + sum(x.need for x in self.jobs.values()) <= room(total)

    def _order(self, id, r, now):
        job = r.job; tell = lambda within, why: self._tell(r, now, within, why); rest = ''
        if self.halted or id in self.stopped: tell(QUICK, 'You stopped it.')
        if job.kind in ASKS and job.kind not in self.allowed: tell(SOON, 'It is no longer allowed.')
        for cause in SURE:
            i = self.ill.get(cause)
            if not i or i['over'] is not None or not i['bad']: continue
            if not job.model and not (cause == 'memory' and i['urgent']) or job.restores and cause != 'memory' and not i['urgent']: continue
            if i['urgent'] or not r.busy or job.kind in QUIET or now - i['since'] >= SURE[cause]: tell(QUICK if cause == 'memory' and i['urgent'] else SOON, self._bad(cause)[0] + '.')
        if job.kind in QUIET:
            idle = self._get('idle', now)
            if idle is None or idle < BACK: tell(SOON, 'Somebody is using %s again.' % (self.here[0].lower() + self.here[1:]) if idle is not None else 'Whether somebody is there is no longer known.')
            if not self._get('plugged', now): tell(SOON, 'The power cable is not plugged in.')
            if self._get('low', now): tell(SOON, 'The power saving mode is on.')
            if job.kind == 'training' and self._get('heat', now) is None: tell(SOON, 'The temperature is no longer known.')
        if job.model:
            at = max((self.numbers[k][1] for k in ('pressure', 'free') if self.numbers.get(k, (None,))[0] is not None), default=r.at)
            if now - max(at, r.at) > LOST: tell(SOON, 'The state of the memory is no longer known.')
        if self._busy() and (job.model or job.kind in ('research', *QUIET)):
            rest = 'Your model is at work, and nothing may slow it down.'
            if job.kind in QUIET or job.model and (r.told or not self._roomy(r, now)): tell(QUICK, 'Your model needs this computer for itself.')   # one that is leaving anyway goes faster now
        if not rest or not r.busy: r.rest = None
        elif r.rest is None: r.rest = now
        elif now - r.rest >= QUICK: tell(0, rest)                 # it was told to rest and still computes
        if r.told: until, why = r.told; return Order('end', why) if now >= until else Order('leave', why, until - now)
        return Order('rest', rest, QUICK) if rest and r.busy else Order('go')
